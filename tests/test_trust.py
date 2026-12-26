import base64
import re
import time
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from app.config import settings
from app.database import SessionLocal
from app.main import app
from app.models import (TrustApplication,TrustDocument,BusinessSubscription,BusinessPromotion,
                        ReviewEvent,User)
from app.security import create_account,create_session,new_token,token_digest
from app.services import trust_service as svc

PASSWORD="test-only password 2026!"
FIXTURES=Path(__file__).parent/"fixtures"/"trust-demo"
PROFILE={"name":"Demo Himalayan Studio","category":"Professional services","province":"Koshi","district":"Morang",
         "description":"A fictional studio offering design services for the demo.","offerings":"Branding, graphic design","published":True}


def account(client,role,email=None,name=None):
    email=email or role+"@example.com"
    user=create_account(email,"Demo Representative",PASSWORD,role,name or "Demo Himalayan Studio" if role=="business" else "")
    token=create_session(user.id)
    client.cookies.set(settings.session_cookie,token)
    with SessionLocal() as db:
        from app.models import AuthSession
        csrf=db.get(AuthSession,token_digest(token)).csrf_token
    return user.id,csrf


def post(client,path,csrf,payload,expected=200):
    response=client.post(path,json=payload,headers={"X-CYVORA-CSRF":csrf})
    assert response.status_code==expected,(path,response.status_code,response.text[:1000])
    return response


def encode_file(filename):
    return base64.b64encode((FIXTURES/filename).read_bytes()).decode()


def prepare(client,csrf,publish=True):
    post(client,"/api/business/listing",csrf,{**PROFILE,"published":publish})
    post(client,"/api/business/subscription",csrf,{"plan":"premium","confirmed":True})
    post(client,"/api/business/documents",csrf,{"kind":"identity","file_base64":encode_file("representative.png")})
    post(client,"/api/business/documents",csrf,{"kind":"registration","file_base64":encode_file("registration.png")})


def apply(client,csrf):
    prepare(client,csrf)
    post(client,"/api/business/trust/submit",csrf,{"confirmed":True})


def review(admin,csrf,uid,action,expected=200,confirmed=True,note=""):
    with SessionLocal() as db:
        rev=db.get(TrustApplication,uid).revision
    return post(admin,f"/api/admin/reviews/{uid}",csrf,{"action":action,"revision":rev,"confirmed":confirmed,"note":note},expected)


def approve(admin,csrf,uid):
    for action in ("start","identity","documents","approve"):
        review(admin,csrf,uid,action)
    with SessionLocal() as db:
        return db.get(TrustApplication,uid).passport_code


def test_public_pages_and_role_gates():
    with TestClient(app,follow_redirects=False) as client:
        for path in ("/verify","/directory"):
            assert client.get(path).status_code==200
        assert client.get("/business/trust").status_code==303
        assert client.get("/business/launchpad").status_code==303
        assert client.get("/admin/reviews").status_code==303
        assert client.post("/api/business/listing",json=PROFILE).status_code==401
        assert client.post("/api/admin/reviews/1",json={}).status_code==401
        assert client.get("/api/trust/documents/1").status_code==401
        _,csrf=account(client,"consumer")
        for path in ("/business/trust","/business/launchpad","/admin/reviews"):
            assert client.get(path).status_code==403
        for path in ("/api/business/listing","/api/business/subscription","/api/business/documents","/api/business/documents/remove","/api/business/trust/submit","/api/business/promotion","/api/admin/reviews/1"):
            post(client,path,csrf,{},403)
        assert client.get("/api/trust/documents/1").status_code==403


def test_profile_visibility_validation_and_csrf():
    with TestClient(app) as client:
        uid,csrf=account(client,"business")
        assert client.get("/business/launchpad").status_code==200
        assert client.get("/business/trust").status_code==200
        assert client.post("/api/business/listing",json=PROFILE).status_code==403
        post(client,"/api/business/listing",csrf,{**PROFILE,"province":"Bagmati"},400)
        post(client,"/api/business/listing",csrf,{**PROFILE,"published":False})
        assert PROFILE["name"] not in client.get("/directory").text
        post(client,"/api/business/listing",csrf,{**PROFILE,"description":"<script>alert('xss')</script> public demo"})
        page=client.get("/directory?province=Koshi&district=Morang&q=studio").text
        assert PROFILE["name"] in page and "New Business Spotlight" in page
        assert "&lt;script&gt;" in page and "<script>alert('xss')</script>" not in page
        assert PROFILE["name"] not in client.get("/directory?province=Bagmati").text
        assert client.get("/directory?province=Koshi&district=Kathmandu").status_code==400
        assert "Not verified" in page


def test_subscription_and_documents_required_no_payment_guarantee():
    with TestClient(app) as client:
        uid,csrf=account(client,"business")
        post(client,"/api/business/trust/submit",csrf,{"confirmed":False},400)
        post(client,"/api/business/trust/submit",csrf,{"confirmed":True},409)
        post(client,"/api/business/listing",csrf,PROFILE)
        post(client,"/api/business/subscription",csrf,{"plan":"premium","confirmed":False},400)
        post(client,"/api/business/subscription",csrf,{"plan":"premium","confirmed":True,"amount_npr":0},400)
        post(client,"/api/business/subscription",csrf,{"plan":"premium","confirmed":True})
        post(client,"/api/business/trust/submit",csrf,{"confirmed":True},409)
        with SessionLocal() as db:
            assert db.get(BusinessSubscription,uid).amount_npr==settings.premium_price_npr
            assert db.get(TrustApplication,uid) is None


def test_document_encoding_size_type_duplicate_and_removal():
    with TestClient(app) as client:
        uid,csrf=account(client,"business")
        post(client,"/api/business/documents",csrf,{"kind":"identity","file_base64":"not base64"},400)
        post(client,"/api/business/documents",csrf,{"kind":"identity","file_base64":base64.b64encode(b"<html>test</html>").decode()},400)
        prepare(client,csrf)
        post(client,"/api/business/documents",csrf,{"kind":"registration","file_base64":encode_file("representative.png")})
        post(client,"/api/business/trust/submit",csrf,{"confirmed":True},400)
        post(client,"/api/business/documents/remove",csrf,{"kind":"registration"})
        post(client,"/api/business/trust/submit",csrf,{"confirmed":True},409)
        with SessionLocal() as db:
            doc=db.scalar(select(TrustDocument).where(TrustDocument.user_id==uid))
            assert doc.mime=="image/jpeg" and len(doc.sha256)==64 and doc.content.startswith(b"\xff\xd8")
            assert doc.size_bytes<=svc.MAX_DOCUMENT


def test_private_downloads_and_role_isolation():
    with TestClient(app) as business,TestClient(app) as other,TestClient(app) as admin,TestClient(app) as consumer:
        uid,csrf=account(business,"business")
        apply(business,csrf)
        _,other_csrf=account(other,"business","other@example.com","Other Business")
        _,admin_csrf=account(admin,"admin")
        account(consumer,"consumer")
        with SessionLocal() as db:
            ids=[d.id for d in db.scalars(select(TrustDocument))]
        for doc_id in ids:
            url=f"/api/trust/documents/{doc_id}"
            for authorized in (business,admin):
                r=authorized.get(url)
                assert r.status_code==200 and r.headers["content-disposition"].startswith("attachment;")
                assert r.headers["x-content-type-options"]=="nosniff" and "no-store" in r.headers["cache-control"]
            assert other.get(url).status_code==404
            assert consumer.get(url).status_code==403
        post(other,f"/api/admin/reviews/{uid}",other_csrf,{"action":"approve","revision":0},403)
        post(business,"/api/business/documents/remove",csrf,{"kind":"identity"},409)
        post(business,"/api/business/listing",csrf,{**PROFILE,"name":"Other name"},409)


def test_full_passport_workflow_qr_public_privacy_and_suspend():
    with TestClient(app) as business,TestClient(app) as admin,TestClient(app) as public:
        uid,csrf=account(business,"business")
        _,ac=account(admin,"admin")
        apply(business,csrf)
        assert "Application submitted" in business.get("/business/trust").text
        assert PROFILE["name"] in admin.get("/admin/reviews").text
        assert admin.get(f"/admin/reviews/{uid}").status_code==200
        review(admin,ac,uid,"approve",409)
        review(admin,ac,uid,"start")
        review(admin,ac,uid,"identity",400,confirmed=False)
        review(admin,ac,uid,"identity")
        review(admin,ac,uid,"documents")
        review(admin,ac,uid,"approve")
        with SessionLocal() as db:
            a=db.get(TrustApplication,uid)
            code=a.passport_code
            assert a.status=="active" and len(code)==43 and a.expires_at>a.approved_at
            assert len(db.scalars(select(ReviewEvent)).all())==5
        r=public.get(f"/api/verify/{code}")
        assert r.status_code==200 and r.json()["status"]=="active"
        assert set(r.json())=={"code","business_name","category","district","province","status","status_label","issued_on","expires_on","demo"}
        assert public.get(f"/verify/{code}").status_code==200
        assert public.get(f"/verify/{code}/qr.png").headers["content-type"]=="image/png"
        with Image.open(BytesIO(public.get(f"/verify/{code}/qr.png").content)) as im:
            assert im.width==im.height and im.width>200
        assert "Active demo passport" in public.get("/directory").text
        assert code in business.get("/business/trust").text
        assert public.get(f"/api/verify/{new_token()}").status_code==404
        assert public.get("/verify?code=wrong").status_code==400
        review(admin,ac,uid,"suspend",409,note="")
        review(admin,ac,uid,"suspend",note="Evidence requires further investigation.")
        assert public.get(f"/api/verify/{code}").json()["status"]=="suspended"
        assert "Active demo passport" not in public.get("/directory").text
        assert "Evidence requires" not in public.get(f"/verify/{code}").text


def test_rejection_resubmission_and_stale_admin_decision():
    with TestClient(app) as business,TestClient(app) as admin:
        uid,csrf=account(business,"business")
        _,ac=account(admin,"admin")
        apply(business,csrf)
        with SessionLocal() as db: old=db.get(TrustApplication,uid).revision
        review(admin,ac,uid,"start")
        post(admin,f"/api/admin/reviews/{uid}",ac,{"action":"identity","revision":old,"confirmed":True},409)
        review(admin,ac,uid,"reject",note="Fictional test evidence insufficient.")
        assert "Rejected" in business.get("/business/trust").text
        assert "Fictional test evidence insufficient" in business.get("/business/trust").text
        post(business,"/api/business/documents",csrf,{"kind":"identity","file_base64":encode_file("representative.png")})
        post(business,"/api/business/trust/submit",csrf,{"confirmed":True})
        with SessionLocal() as db:
            a=db.get(TrustApplication,uid)
            assert a.status=="submitted" and a.passport_code is None


def test_subscription_expiry_blocks_approval_and_passport_expiry_is_public():
    with TestClient(app) as business,TestClient(app) as admin,TestClient(app) as public:
        uid,csrf=account(business,"business")
        _,ac=account(admin,"admin")
        apply(business,csrf)
        for action in ("start","identity","documents"): review(admin,ac,uid,action)
        with SessionLocal.begin() as db:
            db.get(BusinessSubscription,uid).expires_at=int(time.time())-1
        review(admin,ac,uid,"approve",409)
        post(business,"/api/business/subscription",csrf,{"plan":"growth","confirmed":True})
        review(admin,ac,uid,"approve")
        with SessionLocal.begin() as db:
            a=db.get(TrustApplication,uid); code=a.passport_code;a.expires_at=int(time.time())-1
        assert public.get(f"/api/verify/{code}").json()["status"]=="expired"
        assert "Active demo passport" not in public.get("/directory").text


def test_promotion_independent_of_verification_and_pause():
    with TestClient(app) as business,TestClient(app) as public:
        uid,csrf=account(business,"business")
        promotion={"action":"purchase","headline":"Demo launch","message":"Example sponsored campaign","confirmed":True}
        post(business,"/api/business/promotion",csrf,promotion,409)
        post(business,"/api/business/listing",csrf,PROFILE)
        post(business,"/api/business/promotion",csrf,{**promotion,"confirmed":False},400)
        post(business,"/api/business/promotion",csrf,promotion)
        t=public.get("/directory").text
        assert "SPONSORED" in t and "Example sponsored campaign" in t and "Not verified" in t
        with SessionLocal() as db:
            assert db.get(TrustApplication,uid) is None and db.get(BusinessPromotion,uid).amount_npr==settings.promotion_price_npr
        post(business,"/api/business/promotion",csrf,{"action":"pause"})
        assert "Example sponsored campaign" not in public.get("/directory").text
        post(business,"/api/business/promotion",csrf,{"action":"resume"})
        assert "Example sponsored campaign" in public.get("/directory").text
        post(business,"/api/business/listing",csrf,{**PROFILE,"published":False})
        assert PROFILE["name"] not in public.get("/directory").text
        post(business,"/api/business/promotion",csrf,{"action":"resume"},409)


def test_disabled_business_cannot_show_active_passport():
    with TestClient(app) as business,TestClient(app) as admin,TestClient(app) as public:
        uid,csrf=account(business,"business")
        _,ac=account(admin,"admin")
        apply(business,csrf)
        code=approve(admin,ac,uid)
        with SessionLocal.begin() as db:
            db.get(User,uid).active=False
        assert public.get(f"/api/verify/{code}").json()["status"]=="suspended"
        assert PROFILE["name"] not in public.get("/directory").text
        assert business.get("/api/business/profile").status_code==401


def test_request_bounds_and_host_url_config():
    with TestClient(app) as client:
        uid,csrf=account(client,"business")
        r=client.post("/api/business/listing",content=b" "*33000,headers={"Content-Type":"application/json","X-CYVORA-CSRF":csrf})
        assert r.status_code==413
        assert client.post("/api/business/listing",data=PROFILE,headers={"X-CYVORA-CSRF":csrf}).status_code==415
        assert client.post("/api/business/listing",json={**PROFILE,"role":"admin"},headers={"X-CYVORA-CSRF":csrf}).status_code==400
        from app.config import Settings
        from pydantic import ValidationError
        import pytest
        for invalid in ("javascript:alert(1)","http://user:pass@host","https://host/path","https://host?bad=true"):
            with pytest.raises(ValidationError): Settings(public_base_url=invalid)


def test_growth_included_campaign_and_admin_draft_protection():
    with TestClient(app) as business,TestClient(app) as admin:
        uid,csrf=account(business,"business")
        account(admin,"admin")
        post(business,"/api/business/listing",csrf,PROFILE)
        post(business,"/api/business/subscription",csrf,{"plan":"growth","confirmed":True})
        post(business,"/api/business/documents",csrf,{"kind":"identity","file_base64":encode_file("representative.png")})
        with SessionLocal() as db:
            doc=db.scalar(select(TrustDocument).where(TrustDocument.user_id==uid))
            doc_id=doc.id
        assert admin.get(f"/api/trust/documents/{doc_id}").status_code==404
        assert business.get(f"/api/trust/documents/{doc_id}").status_code==200
        post(business,"/api/business/promotion",csrf,{"action":"purchase","headline":"Growth demo","message":"Included demo campaign","confirmed":True})
        with SessionLocal() as db:
            sub=db.get(BusinessSubscription,uid);p=db.get(BusinessPromotion,uid)
            assert p.amount_npr==0 and p.expires_at<=sub.expires_at


def test_pdf_opaque_download_and_signature_validation():
    with TestClient(app) as client:
        uid,csrf=account(client,"business")
        out=BytesIO()
        Image.new("RGB",(80,80),"white").save(out,format="PDF")
        data=out.getvalue()
        post(client,"/api/business/documents",csrf,{"kind":"identity","file_base64":base64.b64encode(data).decode()})
        with SessionLocal() as db:
            doc=db.scalar(select(TrustDocument).where(TrustDocument.user_id==uid))
            assert doc.mime=="application/pdf"
            doc_id=doc.id
        r=client.get(f"/api/trust/documents/{doc_id}")
        assert r.content==data and r.headers["content-type"]=="application/octet-stream"
        assert "identity.pdf" in r.headers["content-disposition"]
        post(client,"/api/business/documents",csrf,{"kind":"registration","file_base64":base64.b64encode(b"%PDF-1.4\nnot a document").decode()},400)


def test_part3_schema_marker_upgrade_retains_existing_account():
    from app.models import AppMetadata
    from app.database import initialize_database
    with TestClient(app) as client:
        uid,csrf=account(client,"business")
        with SessionLocal.begin() as db:
            db.get(AppMetadata,"schema_version").value="2"
        initialize_database()
        with SessionLocal() as db:
            assert db.get(AppMetadata,"schema_version").value=="5"
            assert db.get(User,uid).email=="business@example.com"
        assert client.get("/business/dashboard").status_code==200
