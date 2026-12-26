from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.main import app
from app.models import AppMetadata


def test_home():
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "Trust the Digital." in response.text
        assert "AI Scam Detector" in response.text
        assert "Analyze for threats" in response.text


def test_consumer_and_business_entry_points():
    with TestClient(app) as client:
        for route, heading in [("/consumer", "CONSUMER PLATFORM"), ("/business", "BUSINESS PLATFORM")]:
            response = client.get(route)
            assert response.status_code == 200
            assert heading in response.text


def test_static_files():
    with TestClient(app) as client:
        assert client.get("/static/css/style.css").status_code == 200
        assert client.get("/static/js/main.js").status_code == 200


def test_database_startup_and_health():
    with TestClient(app) as client:
        assert client.get("/health").json() == {
            "status": "ok", "database": "connected", "version": "0.6.0"
        }
        with SessionLocal() as session:
            marker = session.scalar(select(AppMetadata).where(AppMetadata.key == "schema_version"))
            assert marker is not None and marker.value == "5"


def test_startup_is_idempotent():
    with TestClient(app):
        pass
    with TestClient(app):
        with SessionLocal() as session:
            markers = session.scalars(select(AppMetadata)).all()
            assert len(markers) == 1


def test_docs_and_invalid_route():
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/missing-page").status_code == 404
