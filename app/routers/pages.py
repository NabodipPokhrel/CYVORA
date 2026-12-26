from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.database import SessionLocal
from app.config import settings
from app.dependencies import get_auth
from app.views import render

router = APIRouter()


@router.get("/", response_class=HTMLResponse, name="home", include_in_schema=False)
def home(request: Request, auth=Depends(get_auth)):
    return render(request, "index.html", page="home", auth=auth, ai_configured=bool(settings.openai_api_key.strip() and settings.ai_model.strip()))


@router.get("/consumer", response_class=HTMLResponse, name="consumer", include_in_schema=False)
def consumer(request: Request, auth=Depends(get_auth)):
    return render(request, "consumer.html", page="consumer", auth=auth)


@router.get("/business", response_class=HTMLResponse, name="business", include_in_schema=False)
def business(request: Request, auth=Depends(get_auth)):
    return render(request, "business.html", page="business", auth=auth)


@router.get("/health", tags=["System"])
def health():
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "unavailable"})
    return {"status": "ok", "database": "connected", "version": __version__}


@router.get("/status", response_class=HTMLResponse, name="system_status", include_in_schema=False)
def status_page(request: Request):
    # Do not load the current account when database connectivity is degraded.
    health_result = health()
    ready = isinstance(health_result, dict)
    from app.config import APP_DIR
    ocr_models = all((APP_DIR / "data" / "tessdata" / f"{lang}.traineddata").is_file() for lang in ("eng", "nep"))
    return render(request, "system/status.html", status=200 if ready else 503, page="", auth=None,
                  ready=ready, ocr_models=ocr_models,
                  ai_configured=bool(settings.openai_api_key.strip() and settings.ai_model.strip()),
                  cloud=settings.app_env.strip().lower() == "codespaces")


@router.get("/demo", response_class=HTMLResponse, name="demo_hub", include_in_schema=False)
def demo_hub(request: Request, auth=Depends(get_auth)):
    return render(request, "system/demo.html", page="", auth=auth)
