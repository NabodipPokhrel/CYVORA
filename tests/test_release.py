"""Part 6 tests covering final navigation, cloud integration and safe errors."""
from pathlib import Path
import json
import re
import base64

from fastapi.testclient import TestClient
from app.config import settings, Settings
from app.main import app
from app import __version__
from app.security import create_account
from app.routers import pages
from sqlalchemy.exc import OperationalError

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "a-long-test-only-password!"

def token(page):
    return re.search(r'name="csrf_token" value="([A-Za-z0-9_-]+)"', page).group(1)

def test_release_version_and_demo_links():
    with TestClient(app) as client:
        assert client.get("/health").json()["version"] == __version__ == "0.6.0"
        assert client.get("/openapi.json").json()["info"]["version"] == __version__
        for path, expected in (("/demo", "See CYVORA in action."), ("/status", "CYVORA is online.")):
            response = client.get(path)
            assert response.status_code == 200 and expected in response.text
        for name in ("scholarship-sample.png", "representative.png", "registration.png"):
            response = client.get("/static/demo/" + name)
            assert response.status_code == 200 and response.content.startswith(b"\x89PNG")
        assert 'href="/demo"' in client.get("/").text

def test_ocr_demo_sample_has_real_warning_signals():
    with TestClient(app) as client:
        image = base64.b64encode(client.get("/static/demo/scholarship-sample.png").content).decode()
        response = client.post("/api/scan/image", headers={"X-CYVORA-Scan":"1"},
                               json={"image_base64":image,"language":"eng"})
        assert response.status_code == 200
        result = response.json()
        assert "Scholarship" in result["details"]["ocr_text"]
        assert result["score"] >= 70

def test_relative_links_do_not_depend_on_proxy_headers():
    with TestClient(app, base_url="http://testserver", follow_redirects=False) as client:
        response = client.get("/", headers={"X-Forwarded-Host":"evil.example","X-Forwarded-Proto":"https"})
        assert response.status_code == 200
        assert 'href="/static/css/style.css"' in response.text
        assert 'href="/scanner"' in response.text
        assert "evil.example" not in response.text
        form = client.get("/consumer/login").text
        assert 'action="/api/auth/login"' in form
        redirect = client.get("/consumer/")
        assert redirect.status_code == 307
        assert redirect.headers["location"] == "/consumer"

def test_cloud_mode_secure_cookie_auth_and_qr_config(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "codespaces")
    monkeypatch.setattr(settings, "public_base_url", "https://example-8000.app.github.dev")
    cfg = Settings(app_env="codespaces", public_base_url=settings.public_base_url,
                   allowed_hosts="localhost,example-8000.app.github.dev")
    assert cfg.https_mode and not cfg.production
    assert cfg.hosts == ["localhost", "example-8000.app.github.dev"]
    assert cfg.session_cookie.startswith("__Host-")
    with TestClient(app, base_url="https://testserver", follow_redirects=False) as client:
        create_account("cloud@example.com", "Cloud Demo", PASSWORD, "consumer")
        page = client.get("/consumer/login")
        assert "Secure" in page.headers["set-cookie"]
        login = client.post("/api/auth/login", data={"csrf_token":token(page.text),"email":"cloud@example.com",
                                                    "password":PASSWORD,"role":"consumer"})
        assert login.status_code == 303 and login.headers["location"] == "/consumer/dashboard"
        assert "__Host-cyvora_session" in login.headers["set-cookie"] and "Secure" in login.headers["set-cookie"]
        assert client.get("/consumer/dashboard").status_code == 200
        assert client.get("/business/trust").status_code == 403
        assert client.get("/api/auth/me").status_code == 200
        assert "max-age=" in page.headers["strict-transport-security"]

def test_html_errors_and_json_errors_are_clear():
    with TestClient(app) as client:
        page = client.get("/no-such-cyvora-page")
        assert page.status_code == 404 and "Page not found" in page.text and 'href="/"' in page.text
        response = client.get("/directory?province=Bad")
        assert response.status_code == 400 and "Check your request" in response.text
        response = client.get("/api/community/statistics?mode=private-secret-value")
        assert response.status_code == 422 and response.json() == {"detail":"Invalid request fields."}
        assert "private-secret-value" not in response.text
        response = client.post("/api/auth/login", headers={"Accept":"text/html"}, data={"role":"consumer"})
        assert response.status_code == 403 and "Access restricted" in response.text
        response = client.post("/api/auth/login", data={"role":"consumer"})
        assert response.status_code == 403 and isinstance(response.json()["detail"],str)

def test_degraded_status_has_no_sensitive_connection_details(monkeypatch):
    with TestClient(app) as client:
        def broken():
            raise OperationalError("SELECT 1", {}, Exception("private database detail"))
        monkeypatch.setattr(pages, "SessionLocal", broken)
        response = client.get("/status")
        assert response.status_code == 503 and "Service temporarily degraded" in response.text
        assert "private database detail" not in response.text
        response = client.get("/health")
        assert response.status_code == 503 and response.json()["database"] == "unavailable"

def test_unexpected_error_has_generic_response_and_security_headers(monkeypatch):
    with TestClient(app, raise_server_exceptions=False) as client:
        def broken(*args, **kwargs):
            raise RuntimeError("private test exception information")
        monkeypatch.setattr(pages, "render", broken)
        response = client.get("/")
        assert response.status_code == 500 and "Something went wrong" in response.text
        assert "private test exception information" not in response.text
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Cache-Control"] == "no-store"

def test_github_repository_configuration():
    config = json.loads((ROOT/".devcontainer/devcontainer.json").read_text())
    assert config["forwardPorts"] == [8000]
    assert config["postCreateCommand"] == "bash scripts/setup.sh"
    assert config["postStartCommand"] == "bash scripts/codespaces-start.sh"
    assert config["portsAttributes"]["8000"]["onAutoForward"] == "openBrowser"
    workflow = (ROOT/".github/workflows/ci.yml").read_text()
    assert "ubuntu-latest" in workflow and "windows-latest" in workflow
    assert "python -m pytest -q" in workflow and "python -m scripts.smoke --launch" in workflow
    assert (ROOT/".env.example").exists()
    assert ".env" in (ROOT/".gitignore").read_text().splitlines()


def test_qr_origin_in_cloud_comes_from_config_not_browser(monkeypatch):
    from test_trust import account, apply, approve
    from app.routers import trust
    import qrcode
    origin = "https://cyvora-demo-8000.app.github.dev"
    monkeypatch.setattr(settings,"public_base_url",origin)
    actual_make = qrcode.make
    seen = []
    def capture(value,*args,**kwargs):
        seen.append(value)
        return actual_make(value,*args,**kwargs)
    monkeypatch.setattr(trust.qrcode,"make",capture)
    with TestClient(app) as business,TestClient(app) as admin,TestClient(app) as public:
        uid,csrf=account(business,"business");_,ac=account(admin,"admin")
        apply(business,csrf)
        code=approve(admin,ac,uid)
        response=public.get(f"/verify/{code}/qr.png",headers={"X-Forwarded-Host":"evil.example"})
        assert response.status_code==200 and response.content.startswith(b"\x89PNG")
        assert seen==[origin+"/verify/"+code]
        assert origin+"/verify/"+code in business.get("/business/trust").text
