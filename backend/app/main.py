import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.admin.router import router as admin_router
from app.analytics.router import router as analytics_router
from app.applications.router import router as applications_router
from app.auth.router import router as auth_router
from app.core.body_limit import BodySizeLimit
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.documents.router import router as documents_router
from app.eligibility.router import router as eligibility_router
from app.mail.sender import deliver_before_responding, delivers_in_request, email_sender
from app.managers.router import router as managers_router
from app.notifications.router import router as notifications_router
from app.quality_check.router import router as qc_router
from app.students.router import router as students_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("edvance.api")
settings = get_settings()

app = FastAPI(
    title="EDVANCE API",
    version="1.0.0",
    description="AI-powered education loan management and quality assurance. A QC PASS is not a loan approval; lending decisions are recorded only by authorised staff.",
    lifespan=email_sender,
    # Interactive API docs are a development aid; they are not published in production.
    docs_url=None if settings.is_production else "/api/docs",
    openapi_url=None if settings.is_production else "/api/openapi.json",
    redoc_url=None if settings.is_production else "/api/redoc",
)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type", "Authorization"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    try:
        response = await call_next(request)
    except Exception:
        # Answer here: letting it reach the server closes the connection, which the web proxy may be reusing for someone else
        logger.exception("%s %s failed", request.method, request.url.path)
        response = JSONResponse(status_code=500, content={"error": {"code": "internal_error", "message": "Something went wrong. Please try again.", "details": {}}})
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if request.url.path.startswith("/api/") and "Cache-Control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    return response


if settings.serverless:
    from vercel.headers import set_headers

    @app.middleware("http")
    async def serverless_request(request, call_next):
        set_headers(request.headers)  # carries the short-lived token that document storage signs in with
        response = await call_next(request)
        # Nothing runs once the response is sent, so email queued by this request goes out first.
        # /forgot-password sends its own, in constant time.
        if request.method != "GET" and delivers_in_request() and request.url.path != "/api/auth/forgot-password":
            await deliver_before_responding()
        return response


# Outermost, so an oversized body is refused before anything reads it
app.add_middleware(BodySizeLimit, max_bytes=settings.max_upload_mb * 1024 * 1024 + 1024 * 1024)
register_error_handlers(app)
for r in (auth_router, students_router, applications_router, documents_router, qc_router, managers_router, eligibility_router, admin_router, analytics_router, notifications_router):
    app.include_router(r, prefix="/api")


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok", "service": "edvance-api"}
