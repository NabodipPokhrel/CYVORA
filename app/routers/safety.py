"""Part 5 public emergency and awareness pages; authenticated community safety."""
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.dependencies import AuthContext, get_auth, require_role
from app.security import equal_tokens, rate_limiter
from app.services import safety_service as svc
from app.services.safety_content import GUIDES, LINKS, CHECKED_ON, REPORT_CATEGORIES, SCENARIOS
from app.services.trust_service import PROVINCES
from app.views import render

router=APIRouter()
consumer_auth=require_role("consumer")
consumer_page=require_role("consumer",page=True)
admin_auth=require_role("admin")
admin_page=require_role("admin",page=True)


class StrictInput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)


class ReportInput(StrictInput):
    category: str=Field(max_length=25)
    province: str=Field(max_length=40)
    district: str=Field(max_length=40)
    confirmed: bool=False


class ReportId(StrictInput):
    report_id: int=Field(ge=1)


class ModerateInput(StrictInput):
    report_id: int=Field(ge=1)
    action: Literal["approve","reject"]


class InviteInput(StrictInput):
    kind: Literal["trusted","family"]
    confirmed: bool=False


class PreviewInput(StrictInput):
    code: str=Field(min_length=1,max_length=43)


class JoinInput(PreviewInput):
    confirmed: bool=False


class ConnectionInput(StrictInput):
    connection_id: int=Field(ge=1)


class NoticeInput(ConnectionInput):
    kind: str=Field(max_length=25)


class AcknowledgeInput(StrictInput):
    notice_id: int=Field(ge=1)


class QuizInput(StrictInput):
    answers: dict[str,int]=Field(min_length=6,max_length=6)


async def read_payload(request,model):
    if request.headers.get("content-type","").split(";",1)[0].strip().lower()!="application/json":
        raise HTTPException(415,"Expected JSON.")
    try:
        size=int(request.headers.get("content-length","0"))
    except ValueError:
        raise HTTPException(400,"Invalid content length.") from None
    if size<0 or size>16384:
        raise HTTPException(413,"Request is too large.")
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>16384:
            raise HTTPException(413,"Request is too large.")
        raw.extend(chunk)
    try:
        return model.model_validate(json.loads(raw))
    except (ValidationError,ValueError,UnicodeError,RecursionError):
        raise HTTPException(400,"Invalid data. Check the required fields.") from None


def payload(model,role="consumer",action="safety_write",limit=60):
    required=consumer_auth if role=="consumer" else admin_auth
    async def read(request: Request,auth: AuthContext=Depends(required)):
        if not equal_tokens(request.headers.get("X-CYVORA-CSRF"),auth.csrf_token):
            raise HTTPException(403,"Invalid security token. Refresh the page.")
        rate_limiter.check(request,action,limit)
        return await read_payload(request,model)
    return read


def spec(model,quiz=False):
    return {"requestBody":{"required":True,"content":{"application/json":{"schema":model.model_json_schema()}}},
            "parameters":[{"name":"X-CYVORA-Quiz" if quiz else "X-CYVORA-CSRF","in":"header","required":True,"schema":{"type":"string"}}]}


@router.get("/emergency",name="emergency_center",include_in_schema=False)
def emergency_center(request: Request,auth=Depends(get_auth)):
    return render(request,"safety/emergency.html",page="emergency",auth=auth,guides=GUIDES,links=LINKS,checked_on=CHECKED_ON)


@router.get("/emergency/{topic}",name="emergency_guide",include_in_schema=False)
def emergency_guide(request: Request,topic: str,auth=Depends(get_auth)):
    guide=GUIDES.get(topic)
    if guide is None:
        raise HTTPException(404,"Guide not found.")
    return render(request,"safety/guide.html",page="emergency",auth=auth,guide=guide,links=LINKS,checked_on=CHECKED_ON)


@router.get("/community",name="community_center",include_in_schema=False)
def community_center(request: Request,province: str=Query(default="",max_length=40),
                     mode: Literal["live","demo"]="live",auth=Depends(get_auth)):
    data=svc.aggregate(province,mode=="demo")
    return render(request,"safety/community.html",page="community",auth=auth,data=data,
                  provinces=PROVINCES,selected_province=province,mode=mode)


@router.get("/api/community/statistics",tags=["Community safety"])
def community_statistics(request: Request,province: str=Query(default="",max_length=40),
                         mode: Literal["live","demo"]="live"):
    rate_limiter.check(request,"community_read",90)
    return svc.aggregate(province,mode=="demo")


@router.get("/consumer/reports",name="consumer_reports",include_in_schema=False)
def consumer_reports(request: Request,auth: AuthContext=Depends(consumer_page)):
    return render(request,"safety/reports.html",page="dashboard",auth=auth,
                  reports=svc.own_reports(auth.user_id),categories=REPORT_CATEGORIES,
                  provinces=PROVINCES,local_date=svc.local_date)


@router.post("/api/community/report",tags=["Community safety"],openapi_extra=spec(ReportInput))
def submit_report(data=Depends(payload(ReportInput,action="community_submit",limit=8)),auth: AuthContext=Depends(consumer_auth)):
    report_id=svc.report_submit(auth.user_id,data.category,data.province,data.district,data.confirmed)
    return {"ok":True,"report_id":report_id,"status":"pending"}


@router.post("/api/community/report/withdraw",tags=["Community safety"],openapi_extra=spec(ReportId))
def withdraw_report(data=Depends(payload(ReportId)),auth: AuthContext=Depends(consumer_auth)):
    svc.withdraw_report(auth.user_id,data.report_id)
    return {"ok":True}


@router.get("/admin/community",name="admin_community",include_in_schema=False)
def admin_community(request: Request,auth: AuthContext=Depends(admin_page)):
    return render(request,"safety/moderation.html",page="dashboard",auth=auth,
                  reports=svc.review_reports(),categories=REPORT_CATEGORIES)


@router.post("/api/admin/community/moderate",tags=["Community moderation"],openapi_extra=spec(ModerateInput))
def moderate_report(data=Depends(payload(ModerateInput,"admin","community_moderate")),auth: AuthContext=Depends(admin_auth)):
    svc.moderate(data.report_id,data.action)
    return {"ok":True}


@router.get("/consumer/safety",name="consumer_safety",include_in_schema=False)
def consumer_safety(request: Request,auth: AuthContext=Depends(consumer_page)):
    return render(request,"safety/connections.html",page="dashboard",auth=auth,
                  **svc.safety_snapshot(auth.user_id),notice_labels=svc.NOTICE_LABELS)


@router.get("/consumer/family",name="consumer_family",include_in_schema=False)
def consumer_family(auth: AuthContext=Depends(consumer_page)):
    return RedirectResponse("/consumer/safety#family",status_code=303)


@router.post("/api/safety/invite",tags=["Trusted contacts"],openapi_extra=spec(InviteInput))
def invite(data=Depends(payload(InviteInput,action="safety_invites",limit=12)),auth: AuthContext=Depends(consumer_auth)):
    code=svc.invite(auth.user_id,data.kind,data.confirmed)
    return {"ok":True,"code":code,"expires_in_hours":48}


@router.post("/api/safety/invite/preview",tags=["Trusted contacts"],openapi_extra=spec(PreviewInput))
def preview(data=Depends(payload(PreviewInput,action="safety_preview",limit=20)),auth: AuthContext=Depends(consumer_auth)):
    return {"ok":True,**svc.preview_invite(auth.user_id,data.code.strip())}


@router.post("/api/safety/invite/accept",tags=["Trusted contacts"],openapi_extra=spec(JoinInput))
def accept(data=Depends(payload(JoinInput,action="safety_accept",limit=20)),auth: AuthContext=Depends(consumer_auth)):
    connection=svc.accept_invite(auth.user_id,data.code.strip(),data.confirmed)
    return {"ok":True,"connection_id":connection}


@router.post("/api/safety/disconnect",tags=["Trusted contacts"],openapi_extra=spec(ConnectionInput))
def disconnect(data=Depends(payload(ConnectionInput)),auth: AuthContext=Depends(consumer_auth)):
    svc.disconnect(auth.user_id,data.connection_id)
    return {"ok":True}


@router.post("/api/safety/alert",tags=["Trusted contacts"],openapi_extra=spec(NoticeInput))
def send_alert(data=Depends(payload(NoticeInput,action="safety_alert",limit=20)),auth: AuthContext=Depends(consumer_auth)):
    svc.send_notice(auth.user_id,data.connection_id,data.kind)
    return {"ok":True,"delivery":"in_app_only"}


@router.post("/api/safety/acknowledge",tags=["Trusted contacts"],openapi_extra=spec(AcknowledgeInput))
def acknowledge(data=Depends(payload(AcknowledgeInput)),auth: AuthContext=Depends(consumer_auth)):
    svc.acknowledge(auth.user_id,data.notice_id)
    return {"ok":True}


@router.get("/awareness",name="awareness_simulator",include_in_schema=False)
def awareness(request: Request,auth=Depends(get_auth)):
    questions=[{k:v for k,v in q.items() if k not in {"answer","explanation"}} for q in SCENARIOS]
    return render(request,"safety/awareness.html",page="awareness",auth=auth,questions=questions)


@router.post("/api/awareness/grade",tags=["Safety education"],openapi_extra=spec(QuizInput,quiz=True))
async def grade_awareness(request: Request):
    if request.headers.get("X-CYVORA-Quiz")!="1":
        raise HTTPException(403,"Use the awareness form.")
    rate_limiter.check(request,"awareness",30)
    data=await read_payload(request,QuizInput)
    return svc.grade(data.answers)
