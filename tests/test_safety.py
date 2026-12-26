import time
from fastapi.testclient import TestClient
from sqlalchemy import select,func
from app.config import settings
from app.database import SessionLocal,initialize_database
from app.main import app
from app.models import (AuthSession,CommunityReport,CommunityReportQuota,SafetyConnection,SafetyNotice,AppMetadata,User)
from app.security import create_account,create_session,token_digest,new_token
from app.services.safety_content import GUIDES,LINKS,SCENARIOS
from app.services import safety_service as svc

PASSWORD="test-only password 2026!"
REPORT={"category":"phishing","province":"Koshi","district":"Morang","confirmed":True}


def account(client,role,email=None,name="Demo User"):
    email=email or role+"@example.com"
    user=create_account(email,name,PASSWORD,role,"Demo Business" if role=="business" else "")
    token=create_session(user.id)
    client.cookies.set(settings.session_cookie,token)
    with SessionLocal() as db:
        csrf=db.get(AuthSession,token_digest(token)).csrf_token
    return user.id,csrf


def post(client,path,csrf,data,expected=200):
    r=client.post(path,json=data,headers={"X-CYVORA-CSRF":csrf})
    assert r.status_code==expected,(path,r.status_code,r.text[:1000])
    return r.json()


def invite(client,csrf,kind="trusted"):
    return post(client,"/api/safety/invite",csrf,{"kind":kind,"confirmed":True})["code"]


def join(client,csrf,code):
    return post(client,"/api/safety/invite/accept",csrf,{"code":code,"confirmed":True})["connection_id"]


def test_public_emergency_guides_and_official_links():
    with TestClient(app) as c:
        r=c.get("/emergency")
        assert r.status_code==200 and "Act quickly" in r.text and "cannot freeze accounts" in r.text
        for slug,guide in GUIDES.items():
            r=c.get("/emergency/"+slug)
            assert r.status_code==200 and guide["title"] in r.text and len(guide["steps"])>=4
            for key in guide["links"]: assert LINKS[key][1] in r.text
        assert c.get("/emergency/invalid").status_code==404
        assert c.get("/community").status_code==200
        assert c.get("/awareness").status_code==200


def test_safety_role_controls_and_csrf():
    with TestClient(app,follow_redirects=False) as c:
        for url in ("/consumer/reports","/consumer/safety","/consumer/family","/admin/community"):
            assert c.get(url).status_code==303
        for path in ("/api/community/report","/api/community/report/withdraw","/api/safety/invite","/api/safety/invite/preview","/api/safety/invite/accept","/api/safety/disconnect","/api/safety/alert","/api/safety/acknowledge","/api/admin/community/moderate"):
            assert c.post(path,json={}).status_code==401
        _,csrf=account(c,"business")
        assert c.get("/consumer/safety").status_code==403
        post(c,"/api/community/report",csrf,REPORT,403)
        post(c,"/api/safety/invite",csrf,{"kind":"trusted","confirmed":True},403)
        _,csrf=account(c,"consumer")
        assert c.get("/consumer/reports").status_code==200
        assert c.get("/consumer/safety").status_code==200
        assert c.get("/consumer/family").headers["location"]=="/consumer/safety#family"
        assert c.get("/admin/community").status_code==403
        post(c,"/api/admin/community/moderate",csrf,{"report_id":1,"action":"approve"},403)
        assert c.post("/api/community/report",json=REPORT).status_code==403


def test_structured_reports_and_daily_quota_persists_on_withdrawal():
    with TestClient(app) as c:
        uid,csrf=account(c,"consumer")
        for invalid in ({**REPORT,"province":"Bagmati"},{**REPORT,"category":"fake person"},
                        {**REPORT,"confirmed":False},{**REPORT,"name":"Private Person"}):
            post(c,"/api/community/report",csrf,invalid,400)
        ids=[post(c,"/api/community/report",csrf,REPORT)["report_id"] for _ in range(3)]
        post(c,"/api/community/report/withdraw",csrf,{"report_id":ids[0]})
        post(c,"/api/community/report",csrf,REPORT,429)
        with SessionLocal() as db:
            assert db.get(CommunityReportQuota,uid).count==3
            assert db.scalar(select(func.count(CommunityReport.id)))==2
        view=c.get("/consumer/reports").text
        assert "Pending" in view and "Morang" in view


def test_moderation_aggregation_distinct_accounts_privacy_withdrawal():
    with TestClient(app) as a,TestClient(app) as b,TestClient(app) as c,TestClient(app) as admin,TestClient(app) as public:
        ua,ca=account(a,"consumer","a@example.com","Private Alice")
        ub,cb=account(b,"consumer","b@example.com","Private Bob")
        uc,cc=account(c,"consumer","c@example.com","Private Carol")
        _,ad=account(admin,"admin","admin@example.com")
        ids=[post(a,"/api/community/report",ca,REPORT)["report_id"] for _ in range(3)]
        assert public.get("/api/community/statistics").json()["total"] is None
        for rid in ids: post(admin,"/api/admin/community/moderate",ad,{"report_id":rid,"action":"approve"})
        # Three reports from one account cannot satisfy the k-account threshold.
        stats=public.get("/api/community/statistics").json()
        assert stats["total"] is None and stats["areas"]==[] and stats["categories"]==[]
        r2=post(b,"/api/community/report",cb,REPORT)["report_id"]
        r3=post(c,"/api/community/report",cc,REPORT)["report_id"]
        post(admin,"/api/admin/community/moderate",ad,{"report_id":r2,"action":"approve"})
        post(admin,"/api/admin/community/moderate",ad,{"report_id":r3,"action":"approve"})
        stats=public.get("/api/community/statistics?province=Koshi").json()
        assert stats["total"]==5 and stats["areas"]==[{"label":"Morang","count":5}]
        assert stats["categories"][0]["count"]==5 and not stats["demo"]
        view=public.get("/community?province=Koshi").text
        assert "Private Alice" not in view and "a@example.com" not in view
        mod=admin.get("/admin/community").text
        assert "Private Alice" not in mod and "a@example.com" not in mod
        post(b,"/api/community/report/withdraw",cb,{"report_id":r3},404)
        post(c,"/api/community/report/withdraw",cc,{"report_id":r3})
        assert public.get("/api/community/statistics").json()["total"] is None
        post(admin,"/api/admin/community/moderate",ad,{"report_id":r2,"action":"reject"})
        post(admin,"/api/admin/community/moderate",ad,{"report_id":r2,"action":"approve"},409)


def test_demo_statistics_separate_and_location_validation():
    with TestClient(app) as c:
        live=c.get("/api/community/statistics").json()
        demo=c.get("/api/community/statistics?mode=demo&province=Koshi").json()
        assert live["total"] is None and demo["demo"] and demo["total"]==30
        assert {r["label"] for r in demo["areas"]}=={"Morang","Sunsari","Jhapa"}
        assert "DEMO DATA" in c.get("/community?mode=demo").text
        assert c.get("/api/community/statistics?province=unknown").status_code==400
        assert c.get("/api/community/statistics?mode=fake").status_code==422
        with SessionLocal() as db: assert db.scalar(select(func.count(CommunityReport.id)))==0


def test_invite_consent_preview_and_single_use():
    with TestClient(app) as a,TestClient(app) as b,TestClient(app) as other:
        ua,ca=account(a,"consumer","a@example.com","Alice Demo")
        ub,cb=account(b,"consumer","b@example.com","Bob Demo")
        _,co=account(other,"consumer","other@example.com","Other")
        post(a,"/api/safety/invite",ca,{"kind":"trusted","confirmed":False},400)
        code=invite(a,ca)
        assert len(code)==43
        with SessionLocal() as db:
            link=db.scalar(select(SafetyConnection))
            assert link.invite_digest==token_digest(code) and link.invite_digest!=code
            assert link.member_id is None
            link_id=link.id
        post(a,"/api/safety/invite/preview",ca,{"code":code},400)
        p=post(b,"/api/safety/invite/preview",cb,{"code":code})
        assert p=={"ok":True,"name":"Alice Demo","kind":"trusted"}
        post(b,"/api/safety/invite/accept",cb,{"code":code,"confirmed":False},400)
        post(a,"/api/safety/alert",ca,{"connection_id":link_id,"kind":"incident_account"},409)
        assert join(b,cb,code)==link_id
        post(other,"/api/safety/invite/accept",co,{"code":code,"confirmed":True},404)
        assert "Bob Demo" in a.get("/consumer/safety").text
        assert "Alice Demo" in b.get("/consumer/safety").text
        assert "Alice Demo" not in other.get("/consumer/safety").text
        with SessionLocal() as db:
            assert db.get(SafetyConnection,link_id).invite_digest is None
        second=invite(b,cb)
        post(a,"/api/safety/invite/accept",ca,{"code":second,"confirmed":True},409)


def test_invite_expiry_cancel_and_no_code_leak():
    with TestClient(app) as a,TestClient(app) as b:
        uid,ca=account(a,"consumer","a@example.com")
        _,cb=account(b,"consumer","b@example.com")
        code=invite(a,ca)
        with SessionLocal.begin() as db:
            link=db.scalar(select(SafetyConnection));lid=link.id;link.expires_at=int(time.time())-1
        post(b,"/api/safety/invite/preview",cb,{"code":code},404)
        assert code not in a.get("/consumer/safety").text
        assert "Expired" in a.get("/consumer/safety").text
        post(a,"/api/safety/disconnect",ca,{"connection_id":lid})
        with SessionLocal() as db: assert db.get(SafetyConnection,lid) is None


def test_alert_privacy_acknowledge_family_and_disconnect():
    with TestClient(app) as a,TestClient(app) as b,TestClient(app) as other,TestClient(app) as admin:
        uid,ca=account(a,"consumer","a@example.com","Alice Demo")
        rid,cb=account(b,"consumer","b@example.com","Bob Demo")
        _,co=account(other,"consumer","other@example.com","Other Demo")
        _,ad=account(admin,"admin","admin@example.com")
        link=join(b,cb,invite(a,ca,"family"))
        post(other,"/api/safety/alert",co,{"connection_id":link,"kind":"family_ok"},404)
        post(admin,"/api/safety/alert",ad,{"connection_id":link,"kind":"family_ok"},403)
        result=post(a,"/api/safety/alert",ca,{"connection_id":link,"kind":"incident_payment"})
        assert result["delivery"]=="in_app_only"
        post(b,"/api/safety/alert",cb,{"connection_id":link,"kind":"family_ok"})
        with SessionLocal() as db:
            alert=db.scalar(select(SafetyNotice).where(SafetyNotice.sender_id==uid))
            assert alert.recipient_id==rid and alert.read_at is None
            notice_id=alert.id
        assert svc.NOTICE_LABELS["incident_payment"] in b.get("/consumer/safety").text
        assert "1 unread" in b.get("/consumer/safety").text
        assert "Alice Demo" not in other.get("/consumer/safety").text
        post(a,"/api/safety/acknowledge",ca,{"notice_id":notice_id},404)
        post(b,"/api/safety/acknowledge",cb,{"notice_id":notice_id})
        assert "Acknowledged" in a.get("/consumer/safety").text
        post(other,"/api/safety/disconnect",co,{"connection_id":link},404)
        post(b,"/api/safety/disconnect",cb,{"connection_id":link})
        with SessionLocal() as db:
            assert db.get(SafetyConnection,link) is None
            assert db.scalar(select(func.count(SafetyNotice.id)))==0
        post(a,"/api/safety/alert",ca,{"connection_id":link,"kind":"incident_account"},404)


def test_trusted_link_cannot_send_family_type_and_inactive_recipient():
    with TestClient(app) as a,TestClient(app) as b:
        uid,ca=account(a,"consumer","a@example.com")
        bid,cb=account(b,"consumer","b@example.com")
        lid=join(b,cb,invite(a,ca))
        post(a,"/api/safety/alert",ca,{"connection_id":lid,"kind":"family_request"},400)
        post(a,"/api/safety/alert",ca,{"connection_id":lid,"kind":"incident_other","message":"untrusted free text"},400)
        with SessionLocal.begin() as db: db.get(User,bid).active=False
        post(a,"/api/safety/alert",ca,{"connection_id":lid,"kind":"incident_other"},409)


def test_awareness_quiz_scoring_and_no_storage():
    with TestClient(app) as c:
        answers={q["id"]:q["answer"] for q in SCENARIOS}
        path="/api/awareness/grade"; data={"answers":answers};headers={"X-CYVORA-Quiz":"1"}
        assert c.post(path,json=data).status_code==403
        response=c.post(path,json=data,headers=headers)
        assert response.status_code==200 and response.json()["score"]==6
        answers[SCENARIOS[0]["id"]]=(SCENARIOS[0]["answer"]+1)%3
        response=c.post(path,json=data,headers=headers)
        assert response.json()["score"]==5 and len(response.json()["results"])==6
        answers[SCENARIOS[0]["id"]]=4
        assert c.post(path,json=data,headers=headers).status_code==400
        answers[SCENARIOS[0]["id"]]=True
        assert c.post(path,json=data,headers=headers).status_code==400
        assert c.post(path,json={"answers":{}},headers=headers).status_code==400
        with SessionLocal() as db:
            assert db.scalar(select(func.count(CommunityReport.id)))==0
            assert db.scalar(select(func.count(SafetyNotice.id)))==0


def test_bounded_request_schema_and_security_headers():
    with TestClient(app) as c:
        _,csrf=account(c,"consumer")
        r=c.post("/api/community/report",content=b" "*17000,headers={"Content-Type":"application/json","X-CYVORA-CSRF":csrf})
        assert r.status_code==413
        r=c.post("/api/community/report",data=REPORT,headers={"X-CYVORA-CSRF":csrf})
        assert r.status_code==415
        r=c.get("/consumer/safety")
        assert r.headers["Cache-Control"]=="no-store" and "script-src 'self'" in r.headers["Content-Security-Policy"]


def test_part4_schema_marker_upgrade_keeps_user():
    with TestClient(app) as c:
        uid,csrf=account(c,"consumer")
        with SessionLocal.begin() as db: db.get(AppMetadata,"schema_version").value="3"
        initialize_database()
        with SessionLocal() as db:
            assert db.get(AppMetadata,"schema_version").value=="5"
            assert db.get(User,uid).email=="consumer@example.com"
