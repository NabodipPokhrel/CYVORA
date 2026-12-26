"""Business verification and launchpad. Payments and reviews are local demo workflows."""
from datetime import datetime, timezone
from io import BytesIO
from threading import RLock
import base64
import binascii
import hashlib
import time

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select, func

from app.config import settings
from app.database import SessionLocal
from app.models import (BusinessListing, BusinessProfile, BusinessPromotion,
                        BusinessSubscription, ReviewEvent, TrustApplication, TrustDocument, User)

LOCK = RLock()  # Local single-process prototype; use transactions/row locks in production.
DAY = 86400
MAX_DOCUMENT = 4*1024*1024
PROVINCES = {
    "Koshi": ["Bhojpur","Dhankuta","Ilam","Jhapa","Khotang","Morang","Okhaldhunga","Panchthar","Sankhuwasabha","Solukhumbu","Sunsari","Taplejung","Terhathum","Udayapur"],
    "Madhesh": ["Bara","Dhanusha","Mahottari","Parsa","Rautahat","Saptari","Sarlahi","Siraha"],
    "Bagmati": ["Bhaktapur","Chitwan","Dhading","Dolakha","Kathmandu","Kavrepalanchok","Lalitpur","Makwanpur","Nuwakot","Ramechhap","Rasuwa","Sindhuli","Sindhupalchok"],
    "Gandaki": ["Baglung","Gorkha","Kaski","Lamjung","Manang","Mustang","Myagdi","Nawalpur","Parbat","Syangja","Tanahun"],
    "Lumbini": ["Arghakhanchi","Banke","Bardiya","Dang","Gulmi","Kapilvastu","Palpa","Parasi","Pyuthan","Rolpa","Rukum East","Rupandehi"],
    "Karnali": ["Dailekh","Dolpa","Humla","Jajarkot","Jumla","Kalikot","Mugu","Rukum West","Salyan","Surkhet"],
    "Sudurpashchim": ["Achham","Baitadi","Bajhang","Bajura","Dadeldhura","Darchula","Doti","Kailali","Kanchanpur"],
}
CATEGORIES = ("Retail & shopping","Food & hospitality","Education","Technology","Health & wellness","Professional services","Manufacturing","Agriculture","Other")
STATUS = {"draft":"Not verified","submitted":"Application submitted","under_review":"Under review",
          "identity_verified":"Identity verified","documents_verified":"Documents verified",
          "active":"Active","rejected":"Rejected","suspended":"Suspended","expired":"Expired"}
PENDING = {"submitted","under_review","identity_verified","documents_verified"}
DOCUMENTS = {"identity":"Authorized representative identity","registration":"Business registration proof"}
PLANS = {"basic":"Business Basic","premium":"Trust Passport Premium","growth":"Business Growth Pro"}


def now():
    return int(time.time())


def date_label(value):
    return datetime.fromtimestamp(value, timezone.utc).strftime("%d %b %Y") if value else "—"


def prices():
    return {"basic": 0, "premium":settings.premium_price_npr, "growth":settings.growth_price_npr}


def status_of(application, account_active=True):
    if not application:
        return "draft"
    if application.status == "active":
        if not account_active:
            return "suspended"
        if not application.expires_at or application.expires_at <= now():
            return "expired"
    return application.status


def entitled(subscription):
    return bool(subscription and subscription.plan in {"premium","growth"} and subscription.expires_at > now())


def ensure_draft(db, user_id):
    a=db.get(TrustApplication,user_id)
    if a is None:
        a=TrustApplication(user_id=user_id)
        db.add(a)
        db.flush()
    if a.status not in {"draft","rejected"}:
        raise HTTPException(409,"Documents can only be changed in a draft or rejected application.")
    return a


def note_text(value, minimum=0, maximum=500):
    value=value.strip()
    if not minimum <= len(value) <= maximum or any(ord(c)<32 and c not in "\n\t" or ord(c)==127 for c in value):
        raise HTTPException(400,f"Text must contain {minimum}–{maximum} characters without control characters.")
    return value


def event(db, a, actor_id, action, note=""):
    db.add(ReviewEvent(user_id=a.user_id, actor_id=actor_id, action=action, note=note, created_at=now()))


def document_data(encoded):
    # Files remain private DB blobs. Images are decoded and re-encoded; PDFs are
    # untrusted opaque downloads (not parsed, rendered or asserted malware-free).
    try:
        raw=base64.b64decode(encoded, validate=True)
    except (ValueError,binascii.Error):
        raise HTTPException(400,"Invalid document encoding.") from None
    if not 1<=len(raw)<=MAX_DOCUMENT:
        raise HTTPException(400,"Document must be no larger than 4 MB.")
    if raw.startswith(b"%PDF-") and b"%%EOF" in raw[-2048:]:
        return raw,"application/pdf"
    try:
        with Image.open(BytesIO(raw)) as im:
            if im.format not in {"PNG","JPEG"} or im.width*im.height>12_000_000 or getattr(im,"n_frames",1)!=1:
                raise ValueError()
            im=ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((2200,2200))
            out=BytesIO()
            im.save(out,format="JPEG",quality=90,optimize=True)
            data=out.getvalue()
            if len(data)>MAX_DOCUMENT: raise ValueError()
            return data,"image/jpeg"
    except (OSError,ValueError,UnidentifiedImageError,Image.DecompressionBombError):
        raise HTTPException(400,"Use a readable PDF, JPEG or PNG document (maximum 4 MB and 12 MP for images).") from None


def application_documents(db, user_id):
    return list(db.scalars(select(TrustDocument).where(TrustDocument.user_id==user_id).order_by(TrustDocument.kind)))


def snapshot(user_id):
    with SessionLocal() as db:
        a=db.get(TrustApplication,user_id)
        profile=db.get(BusinessProfile,user_id)
        account=db.get(User,user_id)
        listing=db.get(BusinessListing,user_id)
        sub=db.get(BusinessSubscription,user_id)
        promotion=db.get(BusinessPromotion,user_id)
        docs=application_documents(db,user_id) if a else []
        history=list(db.scalars(select(ReviewEvent).where(ReviewEvent.user_id==user_id).order_by(ReviewEvent.id.desc()).limit(20))) if a else []
        return dict(application=a, profile=profile, listing=listing, subscription=sub,
                    promotion=promotion, documents=docs, history=history,
                    trust_status=status_of(a,bool(account and account.active)), subscribed=entitled(sub), current_time=now(),
                    can_edit=a is None or a.status in {"draft","rejected"})


def require_revision(a, revision):
    if a.revision != revision:
        raise HTTPException(409,"The application changed. Refresh this page before making another decision.")


def save_profile(user_id,data):
    if data.province not in PROVINCES or data.district not in PROVINCES[data.province]:
        raise HTTPException(400,"Select a district within the selected province.")
    if data.category not in CATEGORIES:
        raise HTTPException(400,"Choose a listed business category.")
    name=note_text(data.name,2,160)
    if "\n" in name or "\t" in name:
        raise HTTPException(400,"Business name must be one line.")
    description=note_text(data.description,10,600)
    offerings=note_text(data.offerings,2,400)
    with LOCK, SessionLocal.begin() as db:
        a=db.get(TrustApplication,user_id)
        business=db.get(BusinessProfile,user_id)
        listing=db.get(BusinessListing,user_id)
        if a and status_of(a) in PENDING|{"active","suspended","expired"}:
            if (name,data.province,data.district,data.category)!=(a.business_name,a.province,a.district,a.category):
                raise HTTPException(409,"Identity fields are locked after submission. The public description and listing visibility can still be edited.")
        business.business_name=name
        if not listing:
            listing=BusinessListing(user_id=user_id,updated_at=now())
            db.add(listing)
        listing.category=data.category; listing.province=data.province; listing.district=data.district
        listing.description=description; listing.offerings=offerings; listing.published=data.published
        if data.published and not listing.first_published_at:
            listing.first_published_at=now()
        listing.updated_at=now()


def select_plan(user_id,plan,confirmed):
    if plan not in PLANS:
        raise HTTPException(400,"Unknown subscription.")
    if plan!="basic" and not confirmed:
        raise HTTPException(400,"Confirm that this is a simulated payment.")
    with LOCK, SessionLocal.begin() as db:
        a=db.get(TrustApplication,user_id)
        if plan=="basic" and a and status_of(a) in PENDING|{"active"}:
            raise HTTPException(409,"An in-review or active passport requires a premium subscription.")
        row=db.get(BusinessSubscription,user_id)
        if not row:
            row=BusinessSubscription(user_id=user_id)
            db.add(row)
        row.plan=plan; row.amount_npr=prices()[plan]; row.purchased_at=now()
        row.expires_at=now()+settings.demo_subscription_days*DAY if plan!="basic" else 0


def save_document(user_id,kind,encoded):
    if kind not in DOCUMENTS:
        raise HTTPException(400,"Unknown document type.")
    raw,mime=document_data(encoded)
    with LOCK, SessionLocal.begin() as db:
        a=ensure_draft(db,user_id)
        doc=db.scalar(select(TrustDocument).where(TrustDocument.user_id==user_id,TrustDocument.kind==kind))
        if not doc:
            doc=TrustDocument(user_id=user_id,kind=kind)
            db.add(doc)
        doc.content=raw; doc.mime=mime; doc.size_bytes=len(raw); doc.sha256=hashlib.sha256(raw).hexdigest()
        doc.uploaded_at=now()
        a.revision+=1


def remove_document(user_id,kind):
    if kind not in DOCUMENTS:
        raise HTTPException(400,"Unknown document type.")
    with LOCK, SessionLocal.begin() as db:
        a=ensure_draft(db,user_id)
        doc=db.scalar(select(TrustDocument).where(TrustDocument.user_id==user_id,TrustDocument.kind==kind))
        if doc:
            db.delete(doc); a.revision+=1


def submit_application(user_id,confirmed):
    if not confirmed:
        raise HTTPException(400,"Confirm the document and demo declarations.")
    with LOCK, SessionLocal.begin() as db:
        a=ensure_draft(db,user_id)
        profile=db.get(BusinessProfile,user_id)
        listing=db.get(BusinessListing,user_id)
        sub=db.get(BusinessSubscription,user_id)
        if not listing:
            raise HTTPException(409,"Complete your business profile before applying.")
        if not entitled(sub):
            raise HTTPException(409,"Select an active Trust Passport Premium or Business Growth Pro demo subscription.")
        docs=application_documents(db,user_id)
        if {d.kind for d in docs} != set(DOCUMENTS):
            raise HTTPException(409,"Upload both identity and business registration documents.")
        if len({d.sha256 for d in docs}) != len(docs):
            raise HTTPException(400,"Identity and registration proof must be separate documents.")
        a.business_name=profile.business_name; a.province=listing.province; a.district=listing.district; a.category=listing.category
        a.status="submitted"; a.submitted_at=now(); a.review_note=""; a.revision+=1
        event(db,a,user_id,"submitted")


def review(user_id,admin_id,action,revision,note,confirmed):
    from app.security import new_token
    note=note_text(note,0,500)
    with LOCK, SessionLocal.begin() as db:
        a=db.get(TrustApplication,user_id)
        account=db.get(User,user_id)
        if not a or not account or account.role!="business":
            raise HTTPException(404,"Application not found.")
        require_revision(a,revision)
        if action=="reject":
            if a.status not in PENDING or len(note)<5:
                raise HTTPException(409,"A pending application and a rejection reason are required.")
            a.status="rejected"
        elif action=="suspend":
            if status_of(a,account.active)!="active" or len(note)<5:
                raise HTTPException(409,"An active passport and a suspension reason are required.")
            a.status="suspended"
        else:
            transitions={"start":("submitted","under_review"),"identity":("under_review","identity_verified"),
                         "documents":("identity_verified","documents_verified"),"approve":("documents_verified","active")}
            if action not in transitions or a.status!=transitions[action][0]:
                raise HTTPException(409,"This action is not permitted at the current application stage.")
            if not account.active:
                raise HTTPException(409,"The business account is inactive.")
            if action in {"identity","documents","approve"} and not confirmed:
                raise HTTPException(400,"Confirm that the independent review checklist has been completed.")
            if action in {"documents","approve"}:
                docs=application_documents(db,user_id)
                if {d.kind for d in docs}!=set(DOCUMENTS) or len({d.sha256 for d in docs})!=2:
                    raise HTTPException(409,"Required separate documents are missing.")
            if action=="approve":
                sub=db.get(BusinessSubscription,user_id)
                if not entitled(sub):
                    raise HTTPException(409,"Subscription has expired. Ask the business to renew the demo subscription.")
                a.passport_code=new_token()
                a.approved_at=now()
                a.expires_at=min(sub.expires_at,now()+settings.demo_subscription_days*DAY)
            a.status=transitions[action][1]
        a.review_note=note; a.revision+=1
        event(db,a,admin_id,action,note)


def save_promotion(user_id,action,headline="",message="",confirmed=False):
    with LOCK, SessionLocal.begin() as db:
        listing=db.get(BusinessListing,user_id)
        p=db.get(BusinessPromotion,user_id)
        if action=="purchase":
            if not listing or not listing.published:
                raise HTTPException(409,"Publish your profile before starting a sponsored campaign.")
            if not confirmed:
                raise HTTPException(400,"Confirm simulated advertising payment.")
            headline=note_text(headline,2,100); message=note_text(message,5,240)
            sub=db.get(BusinessSubscription,user_id)
            included=bool(entitled(sub) and sub.plan=="growth")
            if not p:
                p=BusinessPromotion(user_id=user_id); db.add(p)
            p.headline=headline; p.message=message; p.amount_npr=0 if included else settings.promotion_price_npr
            p.enabled=True; p.started_at=now()
            p.expires_at=min(sub.expires_at,now()+settings.demo_promotion_days*DAY) if included else now()+settings.demo_promotion_days*DAY
        elif action in {"pause","resume"}:
            if not p or p.expires_at<=now():
                raise HTTPException(409,"No unexpired campaign to manage.")
            if action=="resume" and (not listing or not listing.published):
                raise HTTPException(409,"Publish the profile before resuming.")
            p.enabled=action=="resume"
        else:
            raise HTTPException(400,"Unknown advertising action.")


def public_passport(code):
    with SessionLocal() as db:
        row=db.execute(select(TrustApplication,User.active).join(User,User.id==TrustApplication.user_id)
                       .where(TrustApplication.passport_code==code)).first()
        if not row:
            return None
        a,active=row
        state=status_of(a,active)
        return dict(code=a.passport_code, business_name=a.business_name, category=a.category,
                    district=a.district,province=a.province,status=state,status_label=STATUS[state],
                    issued_on=date_label(a.approved_at),expires_on=date_label(a.expires_at),demo=True)


def directory(province="",district="",search=""):
    with SessionLocal() as db:
        statement=(select(BusinessListing,BusinessProfile.business_name,TrustApplication,BusinessPromotion)
                   .join(BusinessProfile,BusinessProfile.user_id==BusinessListing.user_id)
                   .join(User,User.id==BusinessListing.user_id)
                   .outerjoin(TrustApplication,TrustApplication.user_id==BusinessListing.user_id)
                   .outerjoin(BusinessPromotion,BusinessPromotion.user_id==BusinessListing.user_id)
                   .where(User.active.is_(True),BusinessListing.published.is_(True)))
        if province:
            statement=statement.where(BusinessListing.province==province)
        if district:
            statement=statement.where(BusinessListing.district==district)
        if search:
            statement=statement.where(BusinessProfile.business_name.icontains(search,autoescape=True) |
                                      BusinessListing.offerings.icontains(search,autoescape=True))
        rows=db.execute(statement.order_by(BusinessListing.first_published_at.desc(),BusinessListing.user_id.desc()).limit(100)).all()
        listings=[]
        for listing,name,app,promo in rows:
            status=status_of(app)
            sponsored=bool(promo and promo.enabled and promo.expires_at>now())
            listings.append(dict(listing_id=listing.user_id,name=name,category=listing.category,province=listing.province,district=listing.district,
                                 description=listing.description,offerings=listing.offerings,
                                 verified=status=="active",code=app.passport_code if app and status=="active" else None,
                                 new=bool(listing.first_published_at and listing.first_published_at>now()-30*DAY),
                                 sponsored=sponsored,headline=promo.headline if sponsored else "",message=promo.message if sponsored else ""))
        return listings
