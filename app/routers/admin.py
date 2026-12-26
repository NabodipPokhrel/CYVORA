from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from app.database import SessionLocal
from app.dependencies import AuthContext, require_role
from app.models import User
from app.views import render

router = APIRouter()


def account_counts() -> dict:
    with SessionLocal() as db:
        rows = db.execute(select(User.role, func.count(User.id)).where(User.active.is_(True)).group_by(User.role)).all()
    counts = dict(rows)
    return {role: counts.get(role, 0) for role in ("consumer", "business", "admin")}


@router.get("/admin/dashboard", name="admin_dashboard", include_in_schema=False)
def dashboard(request: Request, auth: AuthContext = Depends(require_role("admin", page=True))):
    return render(request, "admin/dashboard.html", page="dashboard", auth=auth, counts=account_counts())


@router.get("/api/admin/summary", tags=["Admin"])
def summary(auth: AuthContext = Depends(require_role("admin"))):
    return {"active_accounts": account_counts()}
