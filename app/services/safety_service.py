"""Privacy-minimizing local community reports and opt-in in-app contacts."""
from datetime import datetime, timedelta, timezone
from threading import RLock
import time

from fastapi import HTTPException
from sqlalchemy import and_, or_, func, select
from sqlalchemy.orm import aliased

from app.database import SessionLocal
from app.models import CommunityReport, CommunityReportQuota, SafetyConnection, SafetyNotice, User
from app.security import new_token, token_digest, valid_token
from app.services.safety_content import REPORT_CATEGORIES, SCENARIOS
from app.services.trust_service import PROVINCES

LOCK=RLock()
DAY=86400
MIN_GROUP_SIZE=3
MAX_REPORTS_PER_DAY=3
MAX_CONNECTIONS=10
MAX_ALERTS_PER_DAY=12
NEPAL_TZ=timezone(timedelta(hours=5,minutes=45))
NOTICE_LABELS={
    "incident_phishing":"I encountered a suspicious message or link.",
    "incident_payment":"I may have encountered a payment scam.",
    "incident_account":"I may have an account security problem.",
    "incident_other":"I would like help with a digital safety concern.",
    "family_request":"I'd like you to check in when convenient.",
    "family_ok":"I'm checking in; I'm okay right now.",
}
# Never merge this fictional illustrative dataset into local community counts.
DEMO_ROWS=[
    ("Koshi","Morang","payment",15),("Koshi","Sunsari","phishing",9),
    ("Koshi","Jhapa","fake_shop",6),("Madhesh","Dhanusha","fake_job",7),
    ("Madhesh","Parsa","payment",5),("Bagmati","Kathmandu","phishing",18),
    ("Bagmati","Lalitpur","impersonation",7),("Gandaki","Kaski","fake_scholarship",6),
    ("Lumbini","Rupandehi","fake_shop",8),("Karnali","Surkhet","fake_job",4),
    ("Sudurpashchim","Kailali","sim",3),
]


def now():
    return int(time.time())


def local_date(ts):
    return datetime.fromtimestamp(ts,NEPAL_TZ).strftime("%d %b %Y · %H:%M")


def validate_location(province,district):
    if province not in PROVINCES or district not in PROVINCES[province]:
        raise HTTPException(400,"Choose a valid province and its district.")


def report_submit(user_id,category,province,district,confirmed):
    validate_location(province,district)
    if category not in REPORT_CATEGORIES:
        raise HTTPException(400,"Choose a valid scam category.")
    if not confirmed:
        raise HTTPException(400,"Confirm this is your suspected incident and no personal details are included.")
    with LOCK, SessionLocal.begin() as db:
        stamp=now()
        local_day=(stamp+20700)//DAY
        quota=db.get(CommunityReportQuota,user_id)
        if quota is None:
            quota=CommunityReportQuota(user_id=user_id,day=local_day,count=0)
            db.add(quota)
        elif quota.day != local_day:
            quota.day=local_day
            quota.count=0
        if quota.count>=MAX_REPORTS_PER_DAY:
            raise HTTPException(429,"Daily report limit reached. For real help, contact the appropriate official reporting service.")
        total=db.scalar(select(func.count(CommunityReport.id)).where(CommunityReport.user_id==user_id))
        if total>=30:
            raise HTTPException(409,"Your local report history is full. Withdraw an old report first.")
        quota.count+=1
        report=CommunityReport(user_id=user_id,category=category,province=province,district=district,status="pending",created_at=stamp)
        db.add(report)
        db.flush()
        return report.id


def own_reports(user_id):
    with SessionLocal() as db:
        return list(db.scalars(select(CommunityReport).where(CommunityReport.user_id==user_id)
                    .order_by(CommunityReport.created_at.desc(),CommunityReport.id.desc()).limit(30)))


def withdraw_report(user_id,report_id):
    with LOCK,SessionLocal.begin() as db:
        r=db.get(CommunityReport,report_id)
        if not r or r.user_id!=user_id:
            raise HTTPException(404,"Report not found.")
        db.delete(r)


def review_reports():
    # Templates get only coarse, non-identifying review fields.
    with SessionLocal() as db:
        items=db.execute(select(CommunityReport.id,CommunityReport.category,CommunityReport.province,
                                CommunityReport.district,CommunityReport.status)
                         .order_by((CommunityReport.status=="pending").desc(),CommunityReport.id.desc()).limit(150)).all()
        return [dict(row._mapping) for row in items]


def moderate(report_id,action):
    if action not in ("approve","reject"):
        raise HTTPException(400,"Invalid moderation action.")
    with LOCK,SessionLocal.begin() as db:
        report=db.get(CommunityReport,report_id)
        if not report:
            raise HTTPException(404,"Report not found.")
        if report.status!="pending" and not (report.status=="approved" and action=="reject"):
            raise HTTPException(409,"Report is already reviewed.")
        report.status="approved" if action=="approve" else "rejected"
        report.reviewed_at=now()


def aggregate(province="",demo=False):
    if province and province not in PROVINCES:
        raise HTTPException(400,"Unknown province.")
    # Use distinct reporting accounts for suppression, not just report counts.
    # The demo creates illustrative distinct account keys, never DB rows.
    if demo:
        rows=[(p,d,c,f"demo-{i}-{n}",1) for i,(p,d,c,count) in enumerate(DEMO_ROWS) for n in range(count)]
    else:
        with SessionLocal() as db:
            rows=db.execute(select(CommunityReport.province,CommunityReport.district,CommunityReport.category,
                                   CommunityReport.user_id,func.count(CommunityReport.id))
                            .join(User,User.id==CommunityReport.user_id)
                            .where(CommunityReport.status=="approved",User.active.is_(True))
                            .group_by(CommunityReport.province,CommunityReport.district,CommunityReport.category,CommunityReport.user_id)).all()
    areas={};categories={};area_accounts={};category_accounts={};accounts=set()
    total=0
    for p,d,c,account,count in rows:
        if province and province!=p:
            continue
        area=d if province else p
        areas[area]=areas.get(area,0)+count
        categories[c]=categories.get(c,0)+count
        area_accounts.setdefault(area,set()).add(account)
        category_accounts.setdefault(c,set()).add(account)
        accounts.add(account)
        total+=count
    def summarize(groups,account_groups,labels=None):
        return [{"label":labels.get(key,key) if labels else key,"count":count}
                for key,count in sorted(groups.items(),key=lambda x:(-x[1],x[0])) if len(account_groups[key])>=MIN_GROUP_SIZE]
    return {"scope":province or "All Nepal","demo":demo,"total":total if len(accounts)>=MIN_GROUP_SIZE else None,
            "areas":summarize(areas,area_accounts),"categories":summarize(categories,category_accounts,REPORT_CATEGORIES),
            "min_group_size":MIN_GROUP_SIZE}


def participant_filter(user_id):
    return or_(SafetyConnection.creator_id==user_id,SafetyConnection.member_id==user_id)


def connection_count(db,user_id):
    return db.scalar(select(func.count(SafetyConnection.id)).where(participant_filter(user_id),
                    or_(SafetyConnection.member_id.is_not(None),SafetyConnection.expires_at>now())))


def invite(user_id,kind,confirmed):
    if kind not in ("trusted","family") or not confirmed:
        raise HTTPException(400,"Select a connection type and confirm you will share the invitation only with a person you know.")
    with LOCK,SessionLocal.begin() as db:
        if connection_count(db,user_id)>=MAX_CONNECTIONS:
            raise HTTPException(409,"Connection limit reached. Disconnect an unused connection.")
        # Delete only this account's expired unaccepted invitations.
        expired=db.scalars(select(SafetyConnection).where(SafetyConnection.creator_id==user_id,
                           SafetyConnection.member_id.is_(None),SafetyConnection.expires_at<=now())).all()
        for row in expired:
            db.delete(row)
        token=new_token()
        db.add(SafetyConnection(creator_id=user_id,kind=kind,invite_digest=token_digest(token),
                                expires_at=now()+2*DAY,created_at=now()))
        return token


def get_invitation(db,user_id,code):
    if not valid_token(code):
        raise HTTPException(400,"Use the complete invitation code.")
    link=db.scalar(select(SafetyConnection).where(SafetyConnection.invite_digest==token_digest(code)))
    if not link or link.member_id is not None or link.expires_at<=now():
        raise HTTPException(404,"Invitation is invalid, expired, or already used.")
    if link.creator_id==user_id:
        raise HTTPException(400,"A different account must accept this invitation.")
    other=db.get(User,link.creator_id)
    if not other or not other.active or other.role!="consumer":
        raise HTTPException(404,"Invitation is no longer available.")
    return link,other


def preview_invite(user_id,code):
    with SessionLocal() as db:
        link,other=get_invitation(db,user_id,code)
        return {"name":other.display_name,"kind":link.kind}


def accept_invite(user_id,code,confirmed):
    if not confirmed:
        raise HTTPException(400,"Consent is required to connect accounts.")
    with LOCK,SessionLocal.begin() as db:
        link,other=get_invitation(db,user_id,code)
        if connection_count(db,user_id)>=MAX_CONNECTIONS or connection_count(db,other.id)>MAX_CONNECTIONS:
            raise HTTPException(409,"Connection limit reached.")
        existing=db.scalar(select(SafetyConnection).where(
            or_(and_(SafetyConnection.creator_id==user_id,SafetyConnection.member_id==other.id),
                and_(SafetyConnection.creator_id==other.id,SafetyConnection.member_id==user_id))))
        if existing:
            raise HTTPException(409,"These accounts are already connected. Disconnect before changing connection type.")
        link.member_id=user_id
        link.accepted_at=now()
        link.invite_digest=None
        return link.id


def owned_link(db,user_id,link_id):
    link=db.get(SafetyConnection,link_id)
    if not link or user_id not in (link.creator_id,link.member_id):
        raise HTTPException(404,"Connection not found.")
    return link


def disconnect(user_id,link_id):
    with LOCK,SessionLocal.begin() as db:
        db.delete(owned_link(db,user_id,link_id))


def send_notice(user_id,link_id,kind):
    if kind not in NOTICE_LABELS:
        raise HTTPException(400,"Select a listed safety notification.")
    with LOCK,SessionLocal.begin() as db:
        link=owned_link(db,user_id,link_id)
        if link.member_id is None or not link.accepted_at:
            raise HTTPException(409,"This invitation has not been accepted.")
        if kind.startswith("family_") and link.kind!="family":
            raise HTTPException(400,"Check-ins are only available on a family connection.")
        recipient=link.member_id if link.creator_id==user_id else link.creator_id
        peer=db.get(User,recipient)
        if not peer or not peer.active or peer.role!="consumer":
            raise HTTPException(409,"The other account is not available.")
        count=db.scalar(select(func.count(SafetyNotice.id)).where(SafetyNotice.sender_id==user_id,SafetyNotice.created_at>=now()-DAY))
        if count>=MAX_ALERTS_PER_DAY:
            raise HTTPException(429,"Daily in-app alert limit reached. Contact your trusted person outside CYVORA if urgent.")
        db.add(SafetyNotice(connection_id=link.id,sender_id=user_id,recipient_id=recipient,kind=kind,created_at=now()))


def acknowledge(user_id,notice_id):
    with LOCK,SessionLocal.begin() as db:
        row=db.get(SafetyNotice,notice_id)
        if not row or row.recipient_id!=user_id:
            raise HTTPException(404,"Incoming notification not found.")
        if row.read_at is None:
            row.read_at=now()


def safety_snapshot(user_id):
    with SessionLocal() as db:
        links=db.scalars(select(SafetyConnection).where(participant_filter(user_id)).order_by(SafetyConnection.id.desc()).limit(40)).all()
        connection_views=[]
        for link in links:
            peer_id=link.member_id if link.creator_id==user_id else link.creator_id
            peer=db.get(User,peer_id) if peer_id else None
            active=bool(link.member_id and link.accepted_at and peer and peer.active)
            connection_views.append({"id":link.id,"kind":link.kind,"name":peer.display_name if peer else "Invitation awaiting consent",
                "active":active,"pending":link.member_id is None and link.expires_at>now(),"expired":link.member_id is None and link.expires_at<=now(),
                "expires":local_date(link.expires_at)})
        sender=aliased(User); recipient=aliased(User)
        rows=db.execute(select(SafetyNotice,sender.display_name,recipient.display_name)
                        .join(sender,sender.id==SafetyNotice.sender_id).join(recipient,recipient.id==SafetyNotice.recipient_id)
                        .where(or_(SafetyNotice.sender_id==user_id,SafetyNotice.recipient_id==user_id))
                        .order_by(SafetyNotice.id.desc()).limit(80)).all()
        history=[{"id":notice.id,"message":NOTICE_LABELS.get(notice.kind,"Safety notice"),
                  "incoming":notice.recipient_id==user_id,"peer":sender_name if notice.recipient_id==user_id else recipient_name,
                  "created":local_date(notice.created_at),"acknowledged":notice.read_at is not None}
                 for notice,sender_name,recipient_name in rows]
        unread=db.scalar(select(func.count(SafetyNotice.id)).where(SafetyNotice.recipient_id==user_id,SafetyNotice.read_at.is_(None)))
        return dict(connections=connection_views,history=history,unread=unread)


def grade(answers):
    expected={q["id"] for q in SCENARIOS}
    if set(answers)!=expected:
        raise HTTPException(400,"Answer all six scenarios.")
    result=[]
    for q in SCENARIOS:
        choice=answers[q["id"]]
        if not isinstance(choice,int) or isinstance(choice,bool) or not 0<=choice<len(q["choices"]):
            raise HTTPException(400,"Choose one listed answer for each scenario.")
        result.append({"id":q["id"],"correct":choice==q["answer"],"correct_choice":q["choices"][q["answer"]],
                       "explanation":q["explanation"]})
    return {"score":sum(r["correct"] for r in result),"total":len(result),"results":result}
