import base64
from pathlib import Path
from types import SimpleNamespace

import dns.resolver
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.config import settings
from app.services import risk_engine, url_checker, network_checks, ocr_service, ai_service

HEADERS={"X-CYVORA-Scan":"1"}
FIXTURES=Path(__file__).parent/"fixtures"
SUSPICIOUS="URGENT! Your account will be blocked. Send OTP now. Pay an advance fee."
NEPALI="तुरुन्त ओटीपी पठाउनुहोस्। अग्रिम शुल्क दिनुहोस्।"


def post(client,kind,value,**extra):
    return client.post("/api/scan/"+kind,json={"value":value,**extra},headers=HEADERS)


def test_scan_pages_and_docs():
    with TestClient(app) as client:
        assert "AI Scam Detector" in client.get("/scanner").text
        assert "Website checker" in client.get("/website-checker").text
        assert client.get("/static/js/scanner.js").status_code==200
        assert "requestBody" in client.get("/openapi.json").json()["paths"]["/api/scan/message"]["post"]


def test_message_high_risk_and_safe_warning():
    with TestClient(app) as client:
        high=post(client,"message",SUSPICIOUS).json()
        assert high["kind"]=="message" and high["score"]>=70 and high["verdict"]=="HIGH RISK"
        assert len(high["signals"])>=3 and high["ai"]["status"]=="not_requested"
        low=post(client,"message","Never share your OTP. Let's meet at the library.").json()
        assert low["score"]==0 and low["verdict"]=="NO STRONG RED FLAGS"
        assert "not proof" in low["actions"][0]


def test_nepali_message():
    with TestClient(app) as client:
        report=post(client,"message",NEPALI).json()
        assert report["score"]>=70 and report["verdict"]=="HIGH RISK"


def test_number_format_and_context():
    with TestClient(app) as client:
        valid=post(client,"phone","+977 9841234567").json()
        assert valid["score"]==0 and valid["coverage"]=="Limited"
        assert "Format alone" in valid["observations"][-1]
        invalid=post(client,"phone","123").json()
        assert invalid["score"]>=30
        contextual=post(client,"phone","+977 9841234567",context=SUSPICIOUS).json()
        assert contextual["score"]>=70


def test_email_syntax_dns_and_no_claims(monkeypatch):
    called=[]
    monkeypatch.setattr(network_checks,"lookup_mx",lambda domain: called.append(domain) or {"status":"ok","message":"MX found"})
    with TestClient(app) as client:
        valid=post(client,"email","sender@example.com").json()
        assert valid["score"]==0 and valid["details"]["mail_dns"]["status"]=="ok"
        assert called==["example.com"]
        invalid=post(client,"email","not-an-address").json()
        assert invalid["score"]>=30
        assert called==["example.com"]


def test_email_nxdomain_and_dns_error(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(network_checks,"lookup_mx",lambda domain: {"status":"nxdomain","message":"No domain"})
        with TestClient(app) as client:
            assert post(client,"email","test@example.com").json()["score"]>=30
    monkeypatch.setattr(network_checks,"resolve_records",lambda host,kind: (_ for _ in ()).throw(dns.resolver.LifetimeTimeout()))
    assert network_checks.lookup_mx("example.com")["status"]=="unavailable"


def test_url_patterns_and_context():
    with TestClient(app) as client:
        report=post(client,"url","http://bit.ly/abc",context="Act now!").json()
        assert report["score"]>=30
        assert any("Shortened" in s["title"] for s in report["signals"])
        invalid=post(client,"url","file:///C:/secret.txt").json()
        assert invalid["score"]>=30
        low=post(client,"url","https://example.com").json()
        assert low["score"]==0


@pytest.mark.parametrize("value",["http://127.0.0.1","http://[::1]","http://192.168.0.1","http://169.254.169.254","https://localhost","https://service.local","https://user:pass@example.com","https://example.com:8080","http://[::ffff:127.0.0.1]"])
def test_website_refuses_unsafe_destinations(value,monkeypatch):
    def forbidden(*args):
        pytest.fail("Unsafe target must not initiate DNS or network connection.")
    monkeypatch.setattr(network_checks,"query_addresses",forbidden)
    monkeypatch.setattr(network_checks,"check_tls",forbidden)
    monkeypatch.setattr(network_checks,"lookup_rdap",forbidden)
    with TestClient(app) as client:
        response=client.post("/api/website/check",json={"value":value},headers=HEADERS)
        assert response.status_code==200
        assert response.json()["details"]["tls"]["status"]=="not_checked"


def test_dns_blocks_mixed_public_and_private(monkeypatch):
    monkeypatch.setattr(network_checks,"resolve_records",lambda host,kind:[SimpleNamespace(address="93.184.216.34"),SimpleNamespace(address="127.0.0.1")] if kind=="A" else [])
    assert network_checks.query_addresses("example.com")==("blocked",[])


def test_website_evidence_and_registry_age(monkeypatch):
    calls=[]
    monkeypatch.setattr(network_checks,"query_addresses",lambda host:("ok",["93.184.216.34"]))
    def verify(host,ip):
        calls.append((host,ip));return {"status":"valid","message":"Verified","protocol":"TLSv1.3","expires_on":"2028-01-01"}
    monkeypatch.setattr(network_checks,"check_tls",verify)
    monkeypatch.setattr(network_checks,"lookup_rdap",lambda h:{"status":"ok","message":"Registration date found","registered_on":"2026-12-01","age_days":10})
    with TestClient(app) as client:
        report=client.post("/api/website/check",json={"value":"https://example.com/foo?private=1"},headers=HEADERS).json()
        assert report["details"]["tls"]["status"]=="valid"
        assert report["details"]["rdap"]["age_days"]==10 and report["score"]==25
        assert calls==[("example.com","93.184.216.34")]
        assert any("does not establish" in x for x in report["observations"])


def test_website_unavailable_dns_does_not_connect(monkeypatch):
    monkeypatch.setattr(network_checks,"query_addresses",lambda host:("unavailable",[]))
    monkeypatch.setattr(network_checks,"check_tls",lambda *args:pytest.fail("No TLS after failed DNS"))
    monkeypatch.setattr(network_checks,"lookup_rdap",lambda *args:pytest.fail("No registry lookup after failed DNS"))
    result=network_checks.inspect_website("https://example.com")
    assert result["details"]["dns"]["status"]=="unavailable" and result["coverage"]=="Limited"


def test_tls_refuses_private_directly():
    assert network_checks.check_tls("example.com","10.1.1.1")["status"]=="blocked"
    assert network_checks.check_tls("localhost","93.184.216.34")["status"]=="blocked"
    assert network_checks.lookup_rdap("example.com.np")["status"]=="not_supported"


@pytest.mark.parametrize("name,language,expected",[("ocr_english.png","eng","OTP"),("ocr_nepali.png","nep","ओटीपी")])
def test_real_local_ocr(name,language,expected):
    encoded=base64.b64encode((FIXTURES/name).read_bytes()).decode()
    with TestClient(app) as client:
        response=client.post("/api/scan/image",json={"image_base64":encoded,"language":language},headers=HEADERS)
        assert response.status_code==200,response.text
        report=response.json()
        assert expected in report["details"]["ocr_text"] and report["details"]["ocr_confidence"]>50
        assert report["score"]>=70
        assert report["ai"]["status"]=="not_requested"


def test_invalid_image_and_no_readable_text(monkeypatch):
    with TestClient(app) as client:
        assert client.post("/api/scan/image",json={"image_base64":"not base64!"},headers=HEADERS).status_code==400
        monkeypatch.setattr(ocr_service,"ocr_image",lambda *args:("",0))
        report=client.post("/api/scan/image",json={"image_base64":"AAAA"},headers=HEADERS).json()
        assert report["score"] is None and report["verdict"]=="INSUFFICIENT EVIDENCE"


def test_optional_ai_not_configured_and_redaction(monkeypatch):
    monkeypatch.setattr(settings,"openai_api_key","")
    monkeypatch.setattr(settings,"ai_model","")
    with TestClient(app) as client:
        report=post(client,"message",SUSPICIOUS,use_ai=True).json()
        assert report["ai"]["status"]=="not_configured" and report["score"]>=70
    redacted=ai_service.redact("mail test@example.org; +977 9841234567; OTP: 123456; https://example.com/?secret=secret")
    for secret in ("test@example.org","9841234567","123456","https://example.com"):
        assert secret not in redacted


def test_ai_failure_leaves_local_score(monkeypatch):
    monkeypatch.setattr(settings,"openai_api_key","test-only")
    monkeypatch.setattr(settings,"ai_model","test-model")
    class Failed:
        def __init__(self,**kwargs): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def post(self,*args,**kwargs):
            import httpx
            raise httpx.ConnectError("offline")
    monkeypatch.setattr(ai_service.httpx,"Client",Failed)
    report=risk_engine.scan_message(SUSPICIOUS)
    assert ai_service.ai_explain(report,True,SUSPICIOUS)["status"]=="unavailable"
    assert report["score"]>=70


def test_scan_input_validation_and_throttle():
    with TestClient(app) as client:
        assert client.post("/api/scan/message",json={"value":"text"}).status_code==403
        assert post(client,"message","  ").status_code==400
        assert post(client,"message","x"*4001).status_code==400
        assert client.post("/api/scan/message",content="x"*50000,headers={**HEADERS,"Content-Type":"application/json"}).status_code==413
        for _ in range(17):
            assert post(client,"message","Hello").status_code==200
        assert post(client,"message","Hello").status_code==429


def test_ai_success_sends_only_opt_in_redacted_context(monkeypatch):
    monkeypatch.setattr(settings,"openai_api_key","test-only")
    monkeypatch.setattr(settings,"ai_model","test-model")
    sent=[]
    class Success:
        def __init__(self,**kwargs): assert kwargs["follow_redirects"] is False
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def post(self,url,**kwargs):
            assert url=="https://api.openai.com/v1/responses"
            sent.append(kwargs["json"])
            class R:
                def raise_for_status(self): pass
                def json(self):
                    return {"output":[{"type":"message","content":[{"type":"output_text","text":"Verify independently before responding."}]}]}
            return R()
    monkeypatch.setattr(ai_service.httpx,"Client",Success)
    report=risk_engine.scan_message(SUSPICIOUS)
    assert ai_service.ai_explain(report,False,"secret@example.com")["status"]=="not_requested" and not sent
    outcome=ai_service.ai_explain(report,True,"Contact secret@example.com, OTP: 123456, https://example.com")
    assert outcome["status"]=="available" and sent[0]["store"] is False
    assert all(x not in sent[0]["input"] for x in ("secret@example.com","123456","https://example.com"))
    assert report["score"]>=70
