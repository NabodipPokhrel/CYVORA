from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import __version__
from app.config import APP_DIR, settings
from app.database import initialize_database
from app.dependencies import get_auth
from app.routers import admin, auth, business, consumer, pages, scanner, trust, safety, feedback
from app.views import render


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title=settings.app_name,
    description="CYVORA — digital safety, business verification, emergency response and community safety.",
    version=__version__,
    lifespan=lifespan,
    docs_url=None if settings.production else "/docs",
    redoc_url=None if settings.production else "/redoc",
    openapi_url=None if settings.production else "/openapi.json",
)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.hosts)


def protect_response(request, response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    if request.url.path not in {"/docs", "/redoc", "/docs/oauth2-redirect"}:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
    if settings.https_mode:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    # Starlette slash redirects use the incoming URL. Convert same-origin
    # redirects into relative paths so TLS offload never downgrades them.
    location = response.headers.get("location", "")
    if response.status_code in {301, 307, 308} and location.startswith(str(request.base_url)):
        response.headers["location"] = "/" + location[len(str(request.base_url)):].lstrip("/")
    return protect_response(request, response)


def wants_html(request):
    path = request.url.path
    # Standard auth forms are browser navigations even though their actions
    # use /api/auth. Preserve JSON contracts for fetch and API clients.
    if path.startswith("/api/auth/"):
        return "text/html" in request.headers.get("accept", "")
    return not (path.startswith("/api/") or path.startswith("/static/") or path == "/health")


ERRORS = {
    400: ("Check your request", "The supplied information could not be accepted."),
    401: ("Sign in required", "Sign in using the correct account type to continue."),
    403: ("Access restricted", "This request is not permitted. If your form expired, reopen it and try again."),
    404: ("Page not found", "The page or record does not exist. Check the link or return to the home page."),
    405: ("Method not allowed", "Open the relevant page and use its form to continue."),
    413: ("File or request too large", "Reduce the input size and try again."),
    415: ("Unsupported request format", "Open the relevant page and use the expected form or file format."),
    422: ("Check the fields", "One or more fields are invalid. Return to the previous page and correct them."),
    429: ("Please slow down", "Too many requests. Wait for the rate limit to reset, then try again."),
    503: ("Temporarily unavailable", "A service is temporarily unavailable. Try again shortly."),
}


@app.exception_handler(HTTPException)
async def handle_http_exception(request: Request, exc: HTTPException):
    if exc.status_code == 303 and exc.headers and "Location" in exc.headers:
        return RedirectResponse(exc.headers["Location"], status_code=303)
    if exc.status_code in ERRORS and wants_html(request):
        title, message = ERRORS[exc.status_code]
        account = await run_in_threadpool(get_auth, request)
        response = render(request, "error.html", status=exc.status_code, page="", auth=account,
                          error_code=exc.status_code, error_title=title, error_message=message)
        for key, value in (exc.headers or {}).items():
            response.headers[key] = value
        return response
    return await http_exception_handler(request, exc)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError):
    # Never reflect invalid raw input (which may contain sensitive content).
    if wants_html(request):
        title, message = ERRORS[422]
        account = await run_in_threadpool(get_auth, request)
        return render(request, "error.html", status=422, page="", auth=account,
                      error_code=422, error_title=title, error_message=message)
    return JSONResponse({"detail": "Invalid request fields."}, status_code=422)


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception):
    # The server logs failures; the client never sees exception details.
    # Avoid depending on the database while rendering this fallback.
    if wants_html(request):
        response = render(request, "error.html", status=500, page="", auth=None,
                          error_code=500, error_title="Something went wrong",
                          error_message="CYVORA could not complete this request. Try again or check system status.")
    else:
        response = JSONResponse({"detail": "Internal server error. Try again shortly."}, status_code=500)
    return protect_response(request, response)


app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
for router in (pages.router, auth.router, consumer.router, business.router, admin.router, scanner.router, trust.router, safety.router, feedback.router):
    app.include_router(router)
