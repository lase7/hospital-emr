"""FastAPI application entrypoint for the Hospital EMR (Phase 3)."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import init_db
from routers import (
    appointments,
    auth,
    encounters,
    inventory,
    lab,
    patients,
    pharmacy,
    portal,
    prescriptions,
    users,
    vitals,
)

# Create tables on import so `uvicorn main:app` works out of the box.
init_db()

app = FastAPI(
    title="Hospital EMR API",
    version="3.0.0",
    description="Phase 3 backend for the Hospital EMR system (RBAC, Lab & Pharmacy).",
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
app.include_router(patients.router)
app.include_router(encounters.router)
app.include_router(vitals.router)
app.include_router(prescriptions.router)
app.include_router(lab.router)
app.include_router(pharmacy.router)
app.include_router(inventory.router)
app.include_router(portal.router)
app.include_router(appointments.router)
