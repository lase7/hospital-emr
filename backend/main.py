"""FastAPI application entrypoint for the Hospital EMR (Phase 4)."""
import logging
import os

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from config import ENV, IS_PRODUCTION
from database import get_db, init_db
from rate_limit import limiter
from routers import (
    appointments,
    audit,
    auth,
    check_ins,
    circles,
    community,
    discharge,
    emar,
    encounters,
    inventory,
    invoices,
    lab,
    messaging,
    nursing,
    onboarding,
    patients,
    payments,
    pharmacy,
    portal,
    prescriptions,
    scriptural_healing,
    users,
    vitals,
    worklist,
)

logger = logging.getLogger("hospital.main")

# Create tables on import so `uvicorn main:app` works out of the box.
init_db()


# --------------------------------------------------------------------------- #
# Environment-derived configuration (helpers are pure so they stay testable)
# --------------------------------------------------------------------------- #
def docs_config(production: bool) -> dict:
    """OpenAPI/docs URLs: enabled in dev, disabled entirely in production.

    In production a public schema lets an attacker enumerate every endpoint, so
    ``docs_url`` / ``redoc_url`` / ``openapi_url`` are all turned off.
    """
    if production:
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}


def build_cors_origins(env: str) -> list:
    """Allowed browser origins for the CORS middleware.

    Built from ``FRONTEND_URL`` plus the comma-separated ``ALLOWED_ORIGINS`` /
    ``CORS_ORIGINS`` lists (trailing slashes stripped). The Vite dev origin is
    only allowed outside production. Never ``"*"`` - that is unsafe together
    with ``allow_credentials=True``.
    """
    origins = []

    frontend = (os.getenv("FRONTEND_URL") or "").strip().rstrip("/")
    if frontend:
        origins.append(frontend)

    # ``ALLOWED_ORIGINS`` is the new name; ``CORS_ORIGINS`` (used by the existing
    # Render blueprint) is kept as a legacy alias so deployments don't regress.
    for source in ("ALLOWED_ORIGINS", "CORS_ORIGINS"):
        for raw in (os.getenv(source) or "").split(","):
            origin = raw.strip().rstrip("/")
            if origin:
                origins.append(origin)

    if (env or "").strip().lower() != "production":
        origins.extend(["http://localhost:5173", "http://127.0.0.1:5173"])

    # De-duplicate while preserving order (FRONTEND_URL first).
    deduped = []
    for origin in origins:
        if origin not in deduped:
            deduped.append(origin)
    return deduped


def security_headers(production: bool) -> dict:
    """Defensive response headers applied to every HTTP response."""
    headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    }
    if production:
        headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return headers


app = FastAPI(
    title="Hospital EMR API",
    version="5.0.0",
    description=(
        "Backend for the Hospital EMR system (Billing & Flutterwave payments, "
        "plus the Stage 5 safe real-time patient messaging with peer blocking)."
    ),
    **docs_config(IS_PRODUCTION),
)

# Rate limiting must be wired up BEFORE the routers are included: the per-route
# decorators look the limiter up on ``app.state`` at request time.
app.state.limiter = limiter


def _rate_limit_handler(request: Request, exc: RateLimitExceeded) -> Response:
    """Return a clean 429 with a ``Retry-After`` header on throttled requests."""
    response = JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": "Too many requests. Please slow down and try again shortly."},
    )
    view_rate_limit = getattr(request.state, "view_rate_limit", None)
    if view_rate_limit is not None:
        try:
            response = request.app.state.limiter._inject_headers(
                response, view_rate_limit
            )
        except Exception:  # pragma: no cover - headers are best-effort
            pass
    if "Retry-After" not in response.headers:
        response.headers["Retry-After"] = "60"
    return response


app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)


@app.middleware("http")
async def _add_security_headers(request: Request, call_next):
    """Attach the defensive security headers to every routed response."""
    response = await call_next(request)
    for header, value in security_headers(IS_PRODUCTION).items():
        response.headers[header] = value
    return response


@app.exception_handler(Exception)
async def _unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Log the full traceback server-side and return an opaque 500 to the client.

    Keeps stack traces and SQL internals (which can name tables, columns or a
    connection string) out of responses.
    """
    logger.exception(
        "Unhandled error handling %s %s", request.method, request.url.path
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=build_cors_origins(ENV),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Added last so it wraps the other middleware (outermost user middleware).
app.add_middleware(SlowAPIMiddleware)


@app.get("/health", tags=["health"])
def health_check(db: Session = Depends(get_db)):
    """Unauthenticated liveness/readiness probe (used by Render & UptimeRobot).

    Accepts both ``GET`` and ``HEAD``. Runs a trivial ``SELECT 1`` so the platform
    can tell a live process from one that cannot reach its database, returning
    ``503`` when the DB is down.
    """
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "database": "disconnected"},
        )
    return {"status": "ok", "database": "connected"}


# HEAD probe: reuse the GET handler but keep it out of the OpenAPI schema so the
# generated operation id doesn't collide with the GET route.
app.add_api_route("/health", health_check, methods=["HEAD"], include_in_schema=False)


app.include_router(auth.router)
app.include_router(users.router)
# Self-service staff/patient onboarding + the admin verification queue.
app.include_router(onboarding.router)
app.include_router(patients.router)
app.include_router(encounters.router)
app.include_router(vitals.router)
app.include_router(worklist.router)
app.include_router(prescriptions.router)
app.include_router(discharge.router)
# Nurse Workspace (Stage 6): eMAR + SBAR handover / ward board.
app.include_router(emar.router)
app.include_router(nursing.router)
app.include_router(lab.router)
app.include_router(pharmacy.router)
app.include_router(inventory.router)
app.include_router(portal.router)
app.include_router(community.router)
app.include_router(community.staff_router)
app.include_router(scriptural_healing.portal_router)
app.include_router(scriptural_healing.staff_router)
app.include_router(messaging.portal_router)
app.include_router(messaging.staff_router)
app.include_router(messaging.ws_router)
app.include_router(check_ins.portal_router)
app.include_router(check_ins.staff_router)
app.include_router(circles.portal_router)
app.include_router(circles.staff_router)
app.include_router(appointments.router)
app.include_router(invoices.router)
app.include_router(payments.router)
# Gateway webhook alias at /webhooks/flutterwave (see routers/payments.py).
app.include_router(payments.webhook_router)
app.include_router(audit.router)
