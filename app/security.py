"""Password hashing, opaque sessions, CSRF and prototype throttling."""
import hashlib
import re
import secrets
import time
from collections import deque
from threading import Lock

from email_validator import EmailNotValidError, validate_email
from fastapi import HTTPException, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import delete, select

from app.config import settings
from app.database import SessionLocal
from app.models import AuthSession, BusinessProfile, ConsumerProfile, User

ROLES = {"consumer", "business", "admin"}
PASSWORD_HASH = PasswordHash.recommended()
DUMMY_HASH = PASSWORD_HASH.hash(secrets.token_urlsafe(32))
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{43}$")
MIN_PASSWORD = 12
MAX_PASSWORD = 128


def new_token() -> str:
    return secrets.token_urlsafe(32)


def valid_token(value: str | None) -> bool:
    return bool(value and TOKEN_RE.fullmatch(value))


def equal_tokens(left: str | None, right: str | None) -> bool:
    return valid_token(left) and valid_token(right) and secrets.compare_digest(left, right)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def normalize_email(value: str) -> str:
    try:
        result = validate_email(value.strip(), check_deliverability=False, allow_smtputf8=False)
        normalized = result.normalized.lower()
        if len(normalized) > 254:
            raise ValueError("Please enter a valid email address.")
        return normalized
    except EmailNotValidError:
        raise ValueError("Please enter a valid email address.") from None


def clean_name(value: str, maximum: int, label: str) -> str:
    value = value.strip()
    if not 2 <= len(value) <= maximum or any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ValueError(f"{label} must contain 2–{maximum} characters.")
    return value


def validate_password(value: str) -> None:
    if not MIN_PASSWORD <= len(value) <= MAX_PASSWORD:
        raise ValueError("Choose a password with 12–128 characters.")


def create_account(email: str, display_name: str, password: str, role: str, business_name: str = "") -> User:
    if role not in ROLES:
        raise ValueError("Invalid account type.")
    email = normalize_email(email)
    display_name = clean_name(display_name, 100, "Name")
    validate_password(password)
    if role == "business":
        business_name = clean_name(business_name, 160, "Business name")

    user = User(email=email, display_name=display_name, password_hash=PASSWORD_HASH.hash(password),
                role=role, active=True, created_at=int(time.time()))
    with SessionLocal.begin() as db:
        db.add(user)
        db.flush()
        if role == "consumer":
            db.add(ConsumerProfile(user_id=user.id, created_at=user.created_at))
        if role == "business":
            db.add(BusinessProfile(user_id=user.id, business_name=business_name, created_at=user.created_at))
    return user


def authenticate(email: str, password: str, expected_role: str) -> User | None:
    if expected_role not in ROLES or not 1 <= len(password) <= MAX_PASSWORD:
        return None
    try:
        normalized = normalize_email(email)
    except ValueError:
        normalized = None
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == normalized)) if normalized else None
    # Do the same expensive password check for nonexistent accounts.
    try:
        verified = PASSWORD_HASH.verify(password, user.password_hash if user else DUMMY_HASH)
    except (ValueError, TypeError):
        verified = False
    if not verified or user is None or not user.active or user.role != expected_role:
        return None
    return user


def create_session(user_id: int, old_cookie: str | None = None) -> str:
    token = new_token()
    now = int(time.time())
    with SessionLocal.begin() as db:
        db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
        if valid_token(old_cookie):
            db.execute(delete(AuthSession).where(AuthSession.token_hash == token_digest(old_cookie)))
        db.add(AuthSession(token_hash=token_digest(token), user_id=user_id, csrf_token=new_token(),
                           created_at=now, expires_at=now + settings.session_hours * 3600))
    return token


def revoke_session(digest: str) -> None:
    with SessionLocal.begin() as db:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == digest))


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(settings.session_cookie, token, max_age=settings.session_hours * 3600,
                        httponly=True, secure=settings.https_mode, samesite="lax", path="/")


def clear_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, path="/", secure=settings.https_mode, httponly=True, samesite="lax")


def set_form_cookie(response: Response, token: str) -> None:
    response.set_cookie(settings.form_cookie, token, max_age=1800,
                        httponly=True, secure=settings.https_mode, samesite="strict", path="/")


class RateLimiter:
    """Bounded, thread-safe, single-process rolling window; use shared storage in production."""
    def __init__(self):
        self._buckets = {}
        self._lock = Lock()

    def check(self, request: Request, action: str, limit: int, seconds: int = 300) -> None:
        # No trust in arbitrary X-Forwarded-For values.
        peer = request.client.host if request.client else "unknown"
        key = (action, peer)
        now = time.monotonic()
        with self._lock:
            # Remove stale entries; avoid unlimited memory allocation.
            for old_key, events in list(self._buckets.items()):
                while events and events[0] <= now - seconds:
                    events.popleft()
                if not events:
                    del self._buckets[old_key]
            if key not in self._buckets and len(self._buckets) >= 2048:
                raise HTTPException(429, "Too many requests. Try again later.", headers={"Retry-After": str(seconds)})
            events = self._buckets.setdefault(key, deque())
            if len(events) >= limit:
                raise HTTPException(429, "Too many attempts. Try again later.", headers={"Retry-After": str(seconds)})
            events.append(now)

    def reset(self) -> None:
        """Used by isolated automated tests."""
        with self._lock:
            self._buckets.clear()


rate_limiter = RateLimiter()
