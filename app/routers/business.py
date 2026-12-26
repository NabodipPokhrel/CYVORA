from fastapi import APIRouter, Depends, Request
from app.dependencies import AuthContext, public_account, require_role
from app.views import render
from app.services.trust_service import snapshot, STATUS

router = APIRouter()


@router.get("/business/dashboard", name="business_dashboard", include_in_schema=False)
def dashboard(request: Request, auth: AuthContext = Depends(require_role("business", page=True))):
    return render(request, "business/dashboard.html", page="dashboard", auth=auth, **snapshot(auth.user_id), status_labels=STATUS)


@router.get("/api/business/profile", tags=["Business"])
def profile(auth: AuthContext = Depends(require_role("business"))):
    return public_account(auth)
