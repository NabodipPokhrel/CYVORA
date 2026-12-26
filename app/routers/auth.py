from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.dependencies import AuthContext, get_auth, public_account, require_authenticated
from app.security import (
    ROLES, authenticate, clear_cookie, create_account, create_session,
    equal_tokens, new_token, rate_limiter, revoke_session, set_form_cookie,
    set_session_cookie, valid_token,
)
from app.views import render

router = APIRouter()
FORM_LIMIT = 16 * 1024


async def read_form(request: Request) -> dict[str, str]:
    """Bounded browser form parsing; validation errors never echo passwords."""
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/x-www-form-urlencoded":
        raise HTTPException(415, "Use a standard URL-encoded form.")
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks) > FORM_LIMIT:
            raise HTTPException(413, "Form is too large.")
    try:
        parsed = parse_qs(chunks.decode("utf-8", errors="strict"), keep_blank_values=True,
                          max_num_fields=12, errors="strict")
    except (ValueError, UnicodeError):
        raise HTTPException(400, "Invalid form data.") from None
    if any(len(values) != 1 for values in parsed.values()):
        raise HTTPException(400, "Duplicate form fields.")
    return {key: values[0] for key, values in parsed.items()}


def dashboard_redirect(auth: AuthContext):
    return RedirectResponse(f"/{auth.role}/dashboard", status_code=303)


def auth_page(request: Request, role: str, mode: str, *, status: int = 200,
              error: str = "", submitted: dict | None = None):
    csrf = request.cookies.get(settings.form_cookie)
    if not valid_token(csrf):
        csrf = new_token()
    context = {key: (submitted or {}).get(key, "")[:254] for key in ("email", "display_name", "business_name")}
    response = render(request, f"auth/{role}_{mode}.html", status=status, page=role,
                      role=role, mode=mode, auth=None, form_csrf=csrf, error=error, values=context,
                      registered=request.query_params.get("registered") == "1" and mode == "login" and not error)
    set_form_cookie(response, csrf)
    return response


def csrf_for_form(request: Request, data: dict) -> None:
    if not equal_tokens(request.cookies.get(settings.form_cookie), data.get("csrf_token")):
        raise HTTPException(403, "Form session expired. Reopen the sign-in or registration page.")


def login_page(request: Request, role: str, auth: AuthContext | None):
    return dashboard_redirect(auth) if auth else auth_page(request, role, "login")


def register_page(request: Request, role: str, auth: AuthContext | None):
    return dashboard_redirect(auth) if auth else auth_page(request, role, "register")


@router.get("/consumer/login", name="consumer_login", response_class=HTMLResponse, include_in_schema=False)
def consumer_login(request: Request, auth=Depends(get_auth)):
    return login_page(request, "consumer", auth)


@router.get("/business/login", name="business_login", response_class=HTMLResponse, include_in_schema=False)
def business_login(request: Request, auth=Depends(get_auth)):
    return login_page(request, "business", auth)


@router.get("/admin/login", name="admin_login", response_class=HTMLResponse, include_in_schema=False)
def admin_login(request: Request, auth=Depends(get_auth)):
    return login_page(request, "admin", auth)


@router.get("/consumer/register", name="consumer_register", response_class=HTMLResponse, include_in_schema=False)
def consumer_register(request: Request, auth=Depends(get_auth)):
    return register_page(request, "consumer", auth)


@router.get("/business/register", name="business_register", response_class=HTMLResponse, include_in_schema=False)
def business_register(request: Request, auth=Depends(get_auth)):
    return register_page(request, "business", auth)


def register(request: Request, role: str, data: dict, auth: AuthContext | None):
    if auth:
        return dashboard_redirect(auth)
    csrf_for_form(request, data)
    rate_limiter.check(request, "registration", 8)
    # Role is hard-coded by the route; any submitted role is ignored.
    password = data.get("password", "")
    if password != data.get("confirm_password", ""):
        return auth_page(request, role, "register", status=400, error="Passwords do not match.", submitted=data)
    try:
        create_account(data.get("email", ""), data.get("display_name", ""), password, role,
                       data.get("business_name", ""))
    except ValueError as exc:
        return auth_page(request, role, "register", status=400, error=str(exc), submitted=data)
    except IntegrityError:
        return auth_page(request, role, "register", status=400,
                         error="Unable to create an account with those details. If already registered, sign in.", submitted=data)
    response = RedirectResponse(f"/{role}/login?registered=1", status_code=303)
    clear_cookie(response, settings.form_cookie)
    return response


@router.post("/api/auth/register/consumer", name="register_consumer", tags=["Authentication"])
def register_consumer(request: Request, data=Depends(read_form), auth=Depends(get_auth)):
    return register(request, "consumer", data, auth)


@router.post("/api/auth/register/business", name="register_business", tags=["Authentication"])
def register_business(request: Request, data=Depends(read_form), auth=Depends(get_auth)):
    return register(request, "business", data, auth)


@router.post("/api/auth/login", name="login", tags=["Authentication"])
def login(request: Request, data=Depends(read_form), auth=Depends(get_auth)):
    if auth:
        return dashboard_redirect(auth)
    csrf_for_form(request, data)
    role = data.get("role", "")
    if role not in ROLES:
        raise HTTPException(400, "Invalid account type.")
    rate_limiter.check(request, "login", 12)
    user = authenticate(data.get("email", ""), data.get("password", ""), role)
    if user is None:
        return auth_page(request, role, "login", status=401,
                         error="Email, password or account type is incorrect.", submitted=data)
    # Create a new session; redirect based on the role from the database.
    token = create_session(user.id, request.cookies.get(settings.session_cookie))
    response = RedirectResponse(f"/{user.role}/dashboard", status_code=303)
    set_session_cookie(response, token)
    clear_cookie(response, settings.form_cookie)
    return response


@router.post("/api/auth/logout", name="logout", tags=["Authentication"])
def logout(data=Depends(read_form), auth: AuthContext = Depends(require_authenticated)):
    if not equal_tokens(auth.csrf_token, data.get("csrf_token")):
        raise HTTPException(403, "Invalid logout request.")
    revoke_session(auth.session_digest)
    response = RedirectResponse("/", status_code=303)
    clear_cookie(response, settings.session_cookie)
    clear_cookie(response, settings.form_cookie)
    return response


@router.get("/api/auth/me", tags=["Authentication"])
def me(auth: AuthContext = Depends(require_authenticated)):
    return public_account(auth)
