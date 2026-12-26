"""Private structured feedback: consumer author, business response, and owner-only counts."""
from typing import Literal
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import func, select

from app.database import SessionLocal
from app.dependencies import AuthContext, require_role
from app.models import BusinessFeedback, BusinessListing, BusinessProfile, User
from app.routers.trust import StrictInput, doc_spec, payload
from app.services.trust_service import LOCK, date_label
from app.views import render

router = APIRouter()
consumer = require_role("consumer")
consumer_page = require_role("consumer", page=True)
business = require_role("business")
business_page = require_role("business", page=True)
CATEGORIES = {"general":"General experience","delivery":"Delivery","product":"Product or service","billing":"Billing","communication":"Communication"}
RESPONSES = {"pending":"Awaiting response","acknowledged":"Acknowledged by business","reviewing":"Business is reviewing","addressed":"Business reports it addressed the issue"}


class FeedbackInput(StrictInput):
    business_id: int = Field(ge=1)
    rating: int = Field(ge=1, le=5)
    category: Literal["general","delivery","product","billing","communication"]
    confirmed: bool = False


class WithdrawInput(StrictInput):
    feedback_id: int = Field(ge=1)


class RespondInput(WithdrawInput):
    response: Literal["acknowledged","reviewing","addressed"]


@router.get("/consumer/feedback", name="consumer_feedback", include_in_schema=False)
def consumer_feedback(request: Request, auth: AuthContext = Depends(consumer_page)):
    with SessionLocal() as db:
        entries = db.execute(select(BusinessFeedback, BusinessProfile.business_name)
                             .join(BusinessProfile, BusinessProfile.user_id == BusinessFeedback.business_id)
                             .where(BusinessFeedback.consumer_id == auth.user_id)
                             .order_by(BusinessFeedback.updated_at.desc())).all()
    return render(request, "business/feedback_consumer.html", page="dashboard", auth=auth, entries=entries,
                  categories=CATEGORIES,responses=RESPONSES)


@router.get("/consumer/feedback/{business_id}", name="feedback_form", include_in_schema=False)
def feedback_form(request: Request, business_id: int, auth: AuthContext = Depends(consumer_page)):
    with SessionLocal() as db:
        business_name = db.scalar(select(BusinessProfile.business_name)
                                 .join(BusinessListing, BusinessListing.user_id == BusinessProfile.user_id)
                                 .join(User,User.id == BusinessProfile.user_id)
                                 .where(BusinessListing.user_id == business_id, BusinessListing.published.is_(True), User.active.is_(True)))
        if business_name is None:
            raise HTTPException(404, "Published business not found.")
        entry = db.scalar(select(BusinessFeedback).where(BusinessFeedback.consumer_id == auth.user_id, BusinessFeedback.business_id == business_id))
    return render(request, "business/feedback_form.html", page="dashboard", auth=auth, name=business_name,
                  business_id=business_id, entry=entry, categories=CATEGORIES,responses=RESPONSES)


@router.post("/api/consumer/feedback", tags=["Business feedback"], openapi_extra=doc_spec(FeedbackInput))
def submit_feedback(data=Depends(payload(FeedbackInput,"consumer")), auth: AuthContext=Depends(consumer)):
    if not data.confirmed:
        raise HTTPException(400,"Confirm that this fictional experience is yours.")
    with LOCK, SessionLocal.begin() as db:
        listing=db.get(BusinessListing,data.business_id)
        owner=db.get(User,data.business_id)
        if not listing or not listing.published or not owner or not owner.active:
            raise HTTPException(404,"Published business not found.")
        entry=db.scalar(select(BusinessFeedback).where(BusinessFeedback.consumer_id==auth.user_id,BusinessFeedback.business_id==data.business_id))
        now=int(time.time())
        if entry is None:
            if db.scalar(select(func.count()).select_from(BusinessFeedback).where(BusinessFeedback.consumer_id==auth.user_id))>=30:
                raise HTTPException(409,"Maximum 30 retained feedback records. Withdraw an older record first.")
            entry=BusinessFeedback(business_id=data.business_id,consumer_id=auth.user_id,created_at=now)
            db.add(entry)
        entry.rating=data.rating; entry.category=data.category; entry.response="pending"; entry.updated_at=now
    return {"ok":True}


@router.post("/api/consumer/feedback/withdraw", tags=["Business feedback"], openapi_extra=doc_spec(WithdrawInput))
def withdraw_feedback(data=Depends(payload(WithdrawInput,"consumer")),auth: AuthContext=Depends(consumer)):
    with LOCK,SessionLocal.begin() as db:
        entry=db.get(BusinessFeedback,data.feedback_id)
        if not entry or entry.consumer_id!=auth.user_id:
            raise HTTPException(404,"Feedback not found.")
        db.delete(entry)
    return {"ok":True}


@router.get("/business/feedback", name="business_feedback", include_in_schema=False)
def business_feedback(request: Request,auth: AuthContext=Depends(business_page)):
    with SessionLocal() as db:
        entries=list(db.scalars(select(BusinessFeedback).join(User,User.id==BusinessFeedback.consumer_id)
                                .where(BusinessFeedback.business_id==auth.user_id,User.active.is_(True))
                                .order_by(BusinessFeedback.updated_at.desc()).limit(100)))
        count,average,pending=db.execute(select(func.count(BusinessFeedback.id),func.avg(BusinessFeedback.rating),
                                               func.count(BusinessFeedback.id).filter(BusinessFeedback.response=="pending"))
                                        .join(User,User.id==BusinessFeedback.consumer_id)
                                        .where(BusinessFeedback.business_id==auth.user_id,User.active.is_(True))).one()
    return render(request,"business/feedback_owner.html",page="dashboard",auth=auth,entries=entries,
                  count=count,average=f"{average:.1f}" if average is not None else "—",pending=pending,
                  categories=CATEGORIES,responses=RESPONSES,date_label=date_label)


@router.post("/api/business/feedback/respond", tags=["Business feedback"], openapi_extra=doc_spec(RespondInput))
def respond_feedback(data=Depends(payload(RespondInput,"business")),auth: AuthContext=Depends(business)):
    with LOCK,SessionLocal.begin() as db:
        entry=db.get(BusinessFeedback,data.feedback_id)
        if not entry or entry.business_id!=auth.user_id:
            raise HTTPException(404,"Feedback not found.")
        entry.response=data.response; entry.updated_at=int(time.time())
    return {"ok":True}
