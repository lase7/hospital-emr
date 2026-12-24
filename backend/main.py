"""FastAPI application entrypoint for the Hospital EMR (Phase 4)."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import init_db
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
app.include_router(audit.router)
