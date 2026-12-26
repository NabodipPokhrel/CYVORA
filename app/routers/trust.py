"""Part 4 business and public trust routes."""
from io import BytesIO
import json
from typing import Literal

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.dependencies import AuthContext, get_auth, require_role, require_authenticated
from app.models import TrustApplication, TrustDocument, User
from app.security import equal_tokens, rate_limiter, valid_token
from app.services import trust_service as svc
from app.views import render

router=APIRouter()
business_auth=require_role("business")
admin_auth=require_role("admin")
business_page=require_role("business",page=True)
admin_page=require_role("admin",page=True)


class StrictInput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)


class ProfileInput(StrictInput):
    name: str=Field(min_length=2,max_length=160)
    category: str=Field(max_length=80)
    province: str=Field(max_length=40)
    district: str=Field(max_length=40)
    description: str=Field(min_length=10,max_length=600)
    offerings: str=Field(min_length=2,max_length=400)
    published: bool=False


class PlanInput(StrictInput):
    plan: Literal["basic","premium","growth"]
    confirmed: bool=False


class DocumentInput(StrictInput):
    kind: Literal["identity","registration"]
    file_base64: str=Field(min_length=1,max_length=((svc.MAX_DOCUMENT+2)//3)*4)


class KindInput(StrictInput):
    kind: Literal["identity","registration"]


class ConsentInput(StrictInput):
    confirmed: bool=False


class ReviewInput(StrictInput):
    action: Literal["start","identity","documents","approve","reject","suspend"]
    revision: int=Field(ge=0)
    note: str=Field(default="",max_length=500)
    confirmed: bool=False


class PromotionInput(StrictInput):
    action: Literal["purchase","pause","resume"]
    headline: str=Field(default="",max_length=100)
    message: str=Field(default="",max_length=240)
    confirmed: bool=False


def payload(model, role, maximum=32*1024):
    auth_dep=require_role(role)
    async def read(request: Request, auth: AuthContext=Depends(auth_dep)):
        if not equal_tokens(request.headers.get("X-CYVORA-CSRF"),auth.csrf_token):
            raise HTTPException(403,"Invalid CSRF token. Refresh the page.")
        if request.headers.get("content-type","").split(";",1)[0].strip().lower()!="application/json":
            raise HTTPException(415,"Expected JSON.")
        rate_limiter.check(request,"trust_write_"+role,50)
        try:
            length=int(request.headers.get("content-length","0"))
        except ValueError:
            raise HTTPException(400,"Invalid request length.") from None
        if length>maximum:
            raise HTTPException(413,"Request is too large.")
        raw=bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>maximum:
                raise HTTPException(413,"Request is too large.")
            raw.extend(chunk)
        try:
            return model.model_validate(json.loads(raw))
        except (ValidationError,ValueError,UnicodeError,RecursionError):
            raise HTTPException(400,"Invalid input. Check the fields and permitted lengths.") from None
    return read


def doc_spec(model):
    return {"requestBody":{"required":True,"content":{"application/json":{"schema":model.model_json_schema()}}},
            "parameters":[{"name":"X-CYVORA-CSRF","in":"header","required":True,"schema":{"type":"string"}}]}


def template_context():
    return dict(provinces=svc.PROVINCES,categories=svc.CATEGORIES,status_labels=svc.STATUS,
                document_labels=svc.DOCUMENTS,plans=svc.PLANS,prices=svc.prices(),
                subscription_days=settings.demo_subscription_days,promotion_days=settings.demo_promotion_days,
                promotion_price=settings.promotion_price_npr,date_label=svc.date_label,
                public_base_url=settings.public_base_url)


@router.get("/business/trust",name="business_trust",include_in_schema=False)
def business_trust(request: Request,auth: AuthContext=Depends(business_page)):
    return render(request,"business/trust.html",page="dashboard",auth=auth,**svc.snapshot(auth.user_id),**template_context())


@router.get("/business/launchpad",name="business_launchpad",include_in_schema=False)
def business_launchpad(request: Request,auth: AuthContext=Depends(business_page)):
    return render(request,"business/launchpad.html",page="dashboard",auth=auth,**svc.snapshot(auth.user_id),**template_context())


@router.post("/api/business/listing",tags=["Business trust"],openapi_extra=doc_spec(ProfileInput))
def save_listing(data=Depends(payload(ProfileInput,"business")),auth: AuthContext=Depends(business_auth)):
    svc.save_profile(auth.user_id,data)
    return {"ok":True}


@router.post("/api/business/subscription",tags=["Business trust"],openapi_extra=doc_spec(PlanInput))
def subscription(data=Depends(payload(PlanInput,"business")),auth: AuthContext=Depends(business_auth)):
    svc.select_plan(auth.user_id,data.plan,data.confirmed)
    return {"ok":True,"simulated":True}


@router.post("/api/business/documents",tags=["Business trust"],openapi_extra=doc_spec(DocumentInput))
def documents(data=Depends(payload(DocumentInput,"business",6*1024*1024)),auth: AuthContext=Depends(business_auth)):
    svc.save_document(auth.user_id,data.kind,data.file_base64)
    return {"ok":True}


@router.post("/api/business/documents/remove",tags=["Business trust"],openapi_extra=doc_spec(KindInput))
def delete_document(data=Depends(payload(KindInput,"business")),auth: AuthContext=Depends(business_auth)):
    svc.remove_document(auth.user_id,data.kind)
    return {"ok":True}


@router.get("/api/trust/documents/{document_id}",tags=["Business trust"])
def download_document(document_id: int, auth: AuthContext=Depends(require_authenticated)):
    if auth.role not in {"admin","business"}:
        raise HTTPException(403,"Document access restricted.")
    with SessionLocal() as db:
        doc=db.get(TrustDocument,document_id)
        if not doc or (auth.role=="business" and doc.user_id!=auth.user_id):
            raise HTTPException(404,"Document not found.")
        if auth.role=="admin":
            application=db.get(TrustApplication,doc.user_id)
            if not application or application.status=="draft":
                raise HTTPException(404,"Document not found.")
        extension="pdf" if doc.mime=="application/pdf" else "jpg"
        return Response(doc.content,media_type="application/octet-stream",headers={
            "Content-Disposition":f'attachment; filename="{doc.kind}.{extension}"',
            "Cache-Control":"no-store, private","X-Content-Type-Options":"nosniff"})


@router.post("/api/business/trust/submit",tags=["Business trust"],openapi_extra=doc_spec(ConsentInput))
def submit(data=Depends(payload(ConsentInput,"business")),auth: AuthContext=Depends(business_auth)):
    svc.submit_application(auth.user_id,data.confirmed)
    return {"ok":True}


@router.post("/api/business/promotion",tags=["Business trust"],openapi_extra=doc_spec(PromotionInput))
def promotion(data=Depends(payload(PromotionInput,"business")),auth: AuthContext=Depends(business_auth)):
    svc.save_promotion(auth.user_id,data.action,data.headline,data.message,data.confirmed)
    return {"ok":True,"simulated":True}


@router.get("/admin/reviews",name="admin_reviews",include_in_schema=False)
def admin_reviews(request: Request,auth: AuthContext=Depends(admin_page),status: str=Query(default="",max_length=24)):
    with SessionLocal() as db:
        query=select(TrustApplication,User.active).join(User,User.id==TrustApplication.user_id).where(TrustApplication.status!="draft")
        if status in svc.PENDING|{"rejected","suspended"}:
            query=query.where(TrustApplication.status==status)
        rows=db.execute(query.order_by(TrustApplication.submitted_at.desc()).limit(300)).all()
        entries=[{"id":a.user_id,"name":a.business_name,"district":a.district,"status":svc.status_of(a,active),"submitted_at":a.submitted_at}
                 for a,active in rows]
    return render(request,"admin/reviews.html",page="dashboard",auth=auth,entries=entries,selected=status,**template_context())


@router.get("/admin/reviews/{business_id}",name="admin_review",include_in_schema=False)
def admin_review(request: Request,business_id: int,auth: AuthContext=Depends(admin_page)):
    context=svc.snapshot(business_id)
    if not context["application"] or context["application"].status=="draft":
        raise HTTPException(404,"Submitted application not found.")
    return render(request,"admin/review.html",page="dashboard",auth=auth,**context,**template_context())


@router.post("/api/admin/reviews/{business_id}",tags=["Trust administration"],openapi_extra=doc_spec(ReviewInput))
def admin_decision(business_id: int,data=Depends(payload(ReviewInput,"admin")),auth: AuthContext=Depends(admin_auth)):
    svc.review(business_id,auth.user_id,data.action,data.revision,data.note,data.confirmed)
    return {"ok":True}


@router.get("/verify",name="verify_entry",include_in_schema=False)
def verify_entry(request: Request,code: str=Query(default="",max_length=300),auth=Depends(get_auth)):
    if code:
        code=code.strip()
        if not valid_token(code):
            return render(request,"verify.html",page="verify",auth=auth,error="Invalid passport code. Use the exact code printed on the certificate.",passport=None,status=400)
        return RedirectResponse("/verify/"+code,status_code=303)
    return render(request,"verify.html",page="verify",auth=auth,passport=None)


@router.get("/verify/{code}",name="verify_passport",include_in_schema=False)
def verify_passport(request: Request,code: str,auth=Depends(get_auth)):
    rate_limiter.check(request,"verify",100)
    p=svc.public_passport(code) if valid_token(code) else None
    return render(request,"verify.html",page="verify",auth=auth,passport=p,
                  error=None if p else "Passport not found. Check the exact code.",status=200 if p else 404)


@router.get("/api/verify/{code}",tags=["Public verification"])
def verify_json(request: Request,code: str):
    rate_limiter.check(request,"verify",100)
    p=svc.public_passport(code) if valid_token(code) else None
    if not p:
        raise HTTPException(404,"Passport not found.")
    return p


@router.get("/verify/{code}/qr.png",name="passport_qr",include_in_schema=False)
def qr_image(request: Request,code: str):
    rate_limiter.check(request,"verify",100)
    if not valid_token(code) or not svc.public_passport(code):
        raise HTTPException(404,"Passport not found.")
    # The destination is configured by the operator, not copied from an untrusted Host.
    image=qrcode.make(settings.public_base_url+"/verify/"+code,box_size=8,border=4)
    out=BytesIO(); image.save(out,format="PNG")
    return Response(out.getvalue(),media_type="image/png")


@router.get("/directory",name="directory",include_in_schema=False)
def directory(request: Request,province: str=Query(default="",max_length=40),district: str=Query(default="",max_length=40),
              q: str=Query(default="",max_length=100),auth=Depends(get_auth)):
    if province and province not in svc.PROVINCES:
        raise HTTPException(400,"Invalid province.")
    if district and (province and district not in svc.PROVINCES[province] or not any(district in ds for ds in svc.PROVINCES.values())):
        raise HTTPException(400,"Invalid district.")
    listings=svc.directory(province,district,q.strip())
    return render(request,"directory.html",page="directory",auth=auth,entries=listings,
                  selected_province=province,selected_district=district,search=q,**template_context())
