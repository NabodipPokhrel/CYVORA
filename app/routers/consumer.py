from fastapi import APIRouter, Depends, Request
from app.dependencies import AuthContext, public_account, require_role
from app.views import render

router = APIRouter()


@router.get("/consumer/dashboard", name="consumer_dashboard", include_in_schema=False)
def dashboard(request: Request, auth: AuthContext = Depends(require_role("consumer", page=True))):
    return render(request, "consumer/dashboard.html", page="dashboard", auth=auth)


@router.get("/api/consumer/profile", tags=["Consumer"])
def profile(auth: AuthContext = Depends(require_role("consumer"))):
    return public_account(auth)
