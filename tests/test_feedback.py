"""Private customer experience workflow and role/ownership restrictions."""
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import AppMetadata, BusinessFeedback
from sqlalchemy import select
from test_trust import account, post, PROFILE


def test_private_feedback_response_analytics_and_withdraw():
    with TestClient(app) as owner,TestClient(app) as consumer,TestClient(app) as outsider,TestClient(app) as visitor:
        uid,bc=account(owner,"business","feedback-business@example.com")
        consumer_id,cc=account(consumer,"consumer","private-author@example.com")
        _,oc=account(outsider,"business","other-owner@example.com")
        post(owner,"/api/business/listing",bc,PROFILE)
        directory=consumer.get("/directory").text
        assert f'href="/consumer/feedback/{uid}"' in directory
        assert consumer.get(f"/consumer/feedback/{uid}").status_code==200
        data={"business_id":uid,"rating":2,"category":"delivery","confirmed":True}
        post(consumer,"/api/consumer/feedback",cc,data)
        with SessionLocal() as db:
            fid=db.scalar(select(BusinessFeedback.id))
        page=owner.get("/business/feedback")
        assert page.status_code==200 and "2.0" in page.text and "Delivery" in page.text
        assert "private-author@example.com" not in page.text
        assert "Delivery" not in outsider.get("/business/feedback").text
        assert "Awaiting response" not in visitor.get("/directory").text
        post(outsider,"/api/business/feedback/respond",oc,{"feedback_id":fid,"response":"reviewing"},404)
        post(owner,"/api/business/feedback/respond",bc,{"feedback_id":fid,"response":"reviewing"})
        assert "Business is reviewing" in consumer.get("/consumer/feedback").text
        post(consumer,"/api/consumer/feedback",cc,{**data,"rating":4})
        assert "4.0" in owner.get("/business/feedback").text
        assert "Awaiting response" in consumer.get("/consumer/feedback").text
        post(consumer,"/api/consumer/feedback/withdraw",cc,{"feedback_id":fid})
        assert "No private feedback yet" in owner.get("/business/feedback").text


def test_feedback_role_csrf_visibility_and_invalid_input():
    with TestClient(app,follow_redirects=False) as guest,TestClient(app) as owner,TestClient(app) as a,TestClient(app) as other:
        uid,bc=account(owner,"business","private-business@example.com")
        _,ac=account(a,"consumer","feedback-a@example.com")
        _,oc=account(other,"consumer","feedback-b@example.com")
        assert guest.get("/business/feedback").status_code==303
        assert guest.get("/consumer/feedback").status_code==303
        assert a.get("/business/feedback").status_code==403
        assert owner.get("/consumer/feedback").status_code==403
        data={"business_id":uid,"rating":3,"category":"billing","confirmed":True}
        post(a,"/api/consumer/feedback",ac,data,404)
        post(owner,"/api/business/listing",bc,PROFILE)
        assert a.post("/api/consumer/feedback",json=data).status_code==403
        post(a,"/api/consumer/feedback",ac,{**data,"rating":6},400)
        post(a,"/api/consumer/feedback",ac,{**data,"confirmed":False},400)
        post(a,"/api/consumer/feedback",ac,{**data,"note":"private text"},400)
        post(owner,"/api/consumer/feedback",bc,data,403)
        post(a,"/api/consumer/feedback",ac,data)
        with SessionLocal() as db:
            fid=db.scalar(select(BusinessFeedback.id))
        post(other,"/api/consumer/feedback/withdraw",oc,{"feedback_id":fid},404)
        post(a,"/api/business/feedback/respond",ac,{"feedback_id":fid,"response":"reviewing"},403)
        post(owner,"/api/business/listing",bc,{**PROFILE,"published":False})
        post(other,"/api/consumer/feedback",oc,data,404)
        assert a.get("/consumer/feedback").status_code==200


def test_schema_upgrade_from_part5():
    with TestClient(app):
        with SessionLocal.begin() as db: db.get(AppMetadata,"schema_version").value="4"
    with TestClient(app):
        with SessionLocal() as db:
            assert db.get(AppMetadata,"schema_version").value=="5"
            assert db.scalar(select(BusinessFeedback.id)) is None
