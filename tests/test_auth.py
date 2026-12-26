import re
import time
from html import unescape

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.main import app
from app.models import AppMetadata, AuthSession, BusinessProfile, ConsumerProfile, User
from app.security import create_account, token_digest

PASSWORD = "test-only password 2026!"


def csrf(html):
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match
    return unescape(match.group(1))


def signup(client, account_type, email, **overrides):
    response = client.get(f"/{account_type}/register")
    assert response.status_code == 200, response.text
    data = {"csrf_token": csrf(response.text), "email": email,
            "display_name": "Test User", "password": PASSWORD, "confirm_password": PASSWORD}
    if account_type == "business":
        data["business_name"] = "Example Business"
    data.update(overrides)
    return client.post(f"/api/auth/register/{account_type}", data=data)


def login(client, role, email, password=PASSWORD):
    response = client.get(f"/{role}/login")
    assert response.status_code == 200, response.text
    return client.post("/api/auth/login", data={"csrf_token": csrf(response.text), "role": role,
                                                "email": email, "password": password})


def test_anonymous_pages_and_api_require_login():
    with TestClient(app, follow_redirects=False) as client:
        for role in ("consumer", "business", "admin"):
            response = client.get(f"/{role}/dashboard")
            assert response.status_code == 303
            assert response.headers["location"] == f"/{role}/login"
        for path in ("/api/auth/me", "/api/consumer/profile", "/api/business/profile", "/api/admin/summary"):
            assert client.get(path).status_code == 401


def test_consumer_registration_hash_and_forged_role():
    with TestClient(app, follow_redirects=False) as client:
        response = signup(client, "consumer", "Person@Example.com", role="admin")
        assert response.status_code == 303
        assert response.headers["location"] == "/consumer/login?registered=1"
        with SessionLocal() as db:
            user = db.scalar(select(User))
            assert user.role == "consumer" and user.email == "person@example.com"
            assert user.password_hash.startswith("$argon2id$")
            assert user.password_hash != PASSWORD
            assert db.get(ConsumerProfile, user.id) is not None
            assert db.get(BusinessProfile, user.id) is None
            assert db.scalar(select(AuthSession)) is None
        duplicate = signup(client, "business", "PERSON@example.com")
        assert duplicate.status_code == 400
        assert PASSWORD not in duplicate.text
        with SessionLocal() as db:
            assert len(db.scalars(select(User)).all()) == 1


def test_consumer_login_session_role_isolation_and_safe_api():
    with TestClient(app, follow_redirects=False) as client:
        assert signup(client, "consumer", "consumer@example.com").status_code == 303
        wrong = login(client, "business", "consumer@example.com")
        assert wrong.status_code == 401
        invalid = login(client, "consumer", "consumer@example.com", "incorrect")
        assert invalid.status_code == 401
        assert "Email, password or account type is incorrect." in wrong.text
        assert "Email, password or account type is incorrect." in invalid.text
        response = login(client, "consumer", "consumer@example.com")
        assert response.status_code == 303 and response.headers["location"] == "/consumer/dashboard"
        cookie = response.headers.get_list("set-cookie")[0]
        assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Max-Age=28800" in cookie
        token = client.cookies.get(settings.session_cookie)
        with SessionLocal() as db:
            session = db.scalar(select(AuthSession))
            assert session.token_hash == token_digest(token) and session.token_hash != token
            assert session.expires_at > int(time.time())
        assert client.get("/consumer/dashboard").status_code == 200
        assert client.get("/business/dashboard").status_code == 403
        assert client.get("/admin/dashboard").status_code == 403
        assert client.get("/api/business/profile").status_code == 403
        assert client.get("/api/admin/summary").status_code == 403
        payload = client.get("/api/auth/me").json()
        assert set(payload) == {"id", "email", "display_name", "role"}
        assert payload["role"] == "consumer"
        assert client.get("/api/consumer/profile").json() == payload


def test_business_registration_login_and_own_profile():
    with TestClient(app, follow_redirects=False) as client:
        assert signup(client, "business", "owner@example.com", business_name="Example Trading").status_code == 303
        assert login(client, "business", "owner@example.com").status_code == 303
        dashboard = client.get("/business/dashboard")
        assert dashboard.status_code == 200 and "Example Trading" in dashboard.text
        assert "Not verified" in dashboard.text
        assert client.get("/consumer/dashboard").status_code == 403
        assert client.get("/api/consumer/profile").status_code == 403
        assert client.get("/api/admin/summary").status_code == 403
        payload = client.get("/api/business/profile").json()
        assert payload["business_name"] == "Example Trading" and payload["role"] == "business"


def test_admin_only_cli_provisioning_and_counts(monkeypatch):
    from scripts import create_admin
    with TestClient(app, follow_redirects=False) as client:
        create_account("person@example.com", "Person", PASSWORD, "consumer")
        create_account("company@example.com", "Contact", PASSWORD, "business", "Company")
        monkeypatch.setattr("sys.argv", ["create_admin", "--email", "admin@example.com", "--name", "Administrator"])
        monkeypatch.setattr("getpass.getpass", lambda prompt: PASSWORD)
        create_admin.main()
        assert client.get("/admin/register").status_code == 404
        assert client.post("/api/auth/register/admin", data={}).status_code == 404
        assert login(client, "admin", "admin@example.com").status_code == 303
        assert client.get("/admin/dashboard").status_code == 200
        assert client.get("/consumer/dashboard").status_code == 403
        assert client.get("/business/dashboard").status_code == 403
        assert client.get("/api/admin/summary").json() == {"active_accounts": {"consumer": 1, "business": 1, "admin": 1}}
        assert client.get("/api/business/profile").status_code == 403


def test_csrf_protection_and_logout_revocation():
    with TestClient(app, follow_redirects=False) as client:
        assert client.post("/api/auth/register/consumer", data={"email":"a@example.com"}).status_code == 403
        assert signup(client, "consumer", "a@example.com").status_code == 303
        assert client.post("/api/auth/login", data={"role":"consumer","email":"a@example.com","password":PASSWORD}).status_code == 403
        assert login(client, "consumer", "a@example.com").status_code == 303
        previous_token = client.cookies.get(settings.session_cookie)
        assert client.post("/api/auth/logout", data={"csrf_token":"wrong"}).status_code == 403
        assert client.get("/api/auth/logout").status_code == 405
        assert client.get("/api/auth/me").status_code == 200
        token = csrf(client.get("/consumer/dashboard").text)
        response = client.post("/api/auth/logout", data={"csrf_token": token})
        assert response.status_code == 303
        with SessionLocal() as db:
            assert db.get(AuthSession, token_digest(previous_token)) is None
        assert client.get("/api/auth/me").status_code == 401
        # Explicit replay of the old credential does not restore access.
        client.cookies.set(settings.session_cookie, previous_token)
        assert client.get("/api/auth/me").status_code == 401


def test_expired_tampered_and_inactive_session():
    with TestClient(app, follow_redirects=False) as client:
        assert signup(client, "consumer", "x@example.com").status_code == 303
        assert login(client, "consumer", "x@example.com").status_code == 303
        token = client.cookies.get(settings.session_cookie)
        with SessionLocal.begin() as db:
            row = db.get(AuthSession, token_digest(token))
            row.expires_at = int(time.time()) - 1
        assert client.get("/api/auth/me").status_code == 401
        assert login(client, "consumer", "x@example.com").status_code == 303
        with SessionLocal.begin() as db:
            db.scalar(select(User)).active = False
        assert client.get("/api/auth/me").status_code == 401
        assert login(client, "consumer", "x@example.com").status_code == 401
        client.cookies.clear()
        client.cookies.set(settings.session_cookie, "z" * 43)
        assert client.get("/api/auth/me").status_code == 401


def test_input_validation_and_escape():
    with TestClient(app, follow_redirects=False) as client:
        assert signup(client, "consumer", "test@example.com", password="short", confirm_password="short").status_code == 400
        assert signup(client, "consumer", "invalid").status_code == 400
        bad = signup(client, "consumer", "test@example.com", confirm_password="different")
        assert bad.status_code == 400 and PASSWORD not in bad.text
        markup = '<script>alert("test")</script>'
        assert signup(client, "consumer", "test@example.com", display_name=markup).status_code == 303
        assert login(client, "consumer", "test@example.com").status_code == 303
        page = client.get("/consumer/dashboard").text
        assert markup not in page and "&lt;script&gt;" in page


def test_form_limits_and_rate_limiting():
    with TestClient(app, follow_redirects=False) as client:
        assert client.post("/api/auth/login", json={"foo":"bar"}).status_code == 415
        assert client.post("/api/auth/login", content="email=" + ("a"*17000), headers={"Content-Type":"application/x-www-form-urlencoded"}).status_code == 413
        assert client.post("/api/auth/login", content="role=admin&role=consumer", headers={"Content-Type":"application/x-www-form-urlencoded"}).status_code == 400
        form = client.get("/consumer/login")
        data = {"csrf_token": csrf(form.text), "role": "consumer", "email": "guess@example.com", "password": "m"*129}
        for _ in range(12):
            assert client.post("/api/auth/login", data=data).status_code == 401
        response = client.post("/api/auth/login", data=data)
        assert response.status_code == 429 and response.headers["Retry-After"] == "300"


def test_schema_upgrade_keeps_existing_metadata_and_data():
    with TestClient(app):
        with SessionLocal.begin() as db:
            db.get(AppMetadata, "schema_version").value = "1"
            db.add(AppMetadata(key="old_metadata", value="preserve"))
        create_account("existing@example.com", "Existing", PASSWORD, "consumer")
    with TestClient(app):
        with SessionLocal() as db:
            assert db.get(AppMetadata, "schema_version").value == "5"
            assert db.get(AppMetadata, "old_metadata").value == "preserve"
            assert db.scalar(select(User)).email == "existing@example.com"


def test_security_headers_and_trusted_hosts():
    with TestClient(app) as client:
        response = client.get("/consumer/login")
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
        assert client.get("/", headers={"Host": "untrusted.example"}).status_code == 400


def test_secure_cookie_behavior_in_production(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    with TestClient(app, base_url="https://testserver", follow_redirects=False) as client:
        page = client.get("/consumer/register")
        cookie = page.headers["set-cookie"]
        assert "__Host-cyvora_form=" in cookie
        assert "Secure" in cookie and "HttpOnly" in cookie and "Path=/" in cookie
        assert "SameSite=strict" in cookie
        assert signup(client, "consumer", "secure@example.com").status_code == 303
        response = login(client, "consumer", "secure@example.com")
        assert response.status_code == 303
        cookie = response.headers.get_list("set-cookie")[0]
        assert "__Host-cyvora_session=" in cookie and "Secure" in cookie
        assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Domain=" not in cookie
        assert "max-age=" in response.headers["Strict-Transport-Security"]
        assert client.get("/api/auth/me").status_code == 200
