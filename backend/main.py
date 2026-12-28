"""FastAPI application entrypoint for the Hospital EMR (Phase 4)."""
import os

from fastapi import Depends, FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import get_db, init_db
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

# Create tables on import so `uvicorn main:app` works out of the box.
init_db()

app = FastAPI(
    title="Hospital EMR API",
    version="5.0.0",
    description=(
        "Backend for the Hospital EMR system (Billing & Flutterwave payments, "
        "plus the Stage 5 safe real-time patient messaging with peer blocking)."
    ),
)


def _cors_origins() -> list[str]:
    """Allowed browser origins, read from a comma-separated ``CORS_ORIGINS``.

    Defaults to the Vite dev server so local development keeps working; in
    production set it to the deployed frontend origin(s), e.g.
    ``https://medicore.vercel.app``.
    """
    raw = os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    )
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
def health_check(db: Session = Depends(get_db)):
    """Unauthenticated liveness/readiness probe (used by Render).

    Runs a trivial ``SELECT 1`` so the platform can tell a live process from one
    that cannot reach its database, returning ``503`` when the DB is down.
    """
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "database": "disconnected"},
        )
    return {"status": "ok", "database": "connected"}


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
