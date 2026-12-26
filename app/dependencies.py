from dataclasses import dataclass
import time

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import AuthSession, BusinessProfile, User
from app.security import token_digest, valid_token


@dataclass(frozen=True)
class AuthContext:
    user_id: int
    email: str
    display_name: str
    role: str
    business_name: str | None
    csrf_token: str
    session_digest: str


def get_auth(request: Request) -> AuthContext | None:
    token = request.cookies.get(settings.session_cookie)
    if not valid_token(token):
        return None
    digest = token_digest(token)
    with SessionLocal() as db:
        row = db.execute(
            select(AuthSession, User).join(User, User.id == AuthSession.user_id)
            .where(AuthSession.token_hash == digest, AuthSession.expires_at > int(time.time()), User.active.is_(True))
        ).first()
        if row is None:
            return None
        auth_session, user = row
        business = db.get(BusinessProfile, user.id) if user.role == "business" else None
        return AuthContext(user.id, user.email, user.display_name, user.role,
                           business.business_name if business else None,
                           auth_session.csrf_token, digest)


def require_authenticated(auth: AuthContext | None = Depends(get_auth)) -> AuthContext:
    if auth is None:
        raise HTTPException(401, "Sign-in required.")
    return auth


def require_role(role: str, *, page: bool = False):
    # The required role is selected by the server route, never by a form field.
    def dependency(auth: AuthContext | None = Depends(get_auth)) -> AuthContext:
        if auth is None:
            if page:
                raise HTTPException(303, "Sign-in required.", headers={"Location": f"/{role}/login"})
            raise HTTPException(401, "Sign-in required.")
        if auth.role != role:
            raise HTTPException(403, "You do not have permission to access this account area.")
        return auth
    return dependency


def public_account(auth: AuthContext) -> dict:
    # Do not serialize AuthContext directly: it includes private session data.
    data = {"id": auth.user_id, "email": auth.email, "display_name": auth.display_name, "role": auth.role}
    if auth.role == "business":
        data["business_name"] = auth.business_name
    return data
