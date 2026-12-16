"""FastAPI application entrypoint for the Hospital EMR (Phase 1)."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import init_db
from routers import auth, encounters, patients, prescriptions, vitals

# Create tables on import so `uvicorn main:app` works out of the box.
init_db()

app = FastAPI(
    title="Hospital EMR API",
    version="1.0.0",
    description="Phase 1 backend for the Hospital EMR system.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(patients.router)
app.include_router(encounters.router)
app.include_router(vitals.router)
app.include_router(prescriptions.router)


@app.get("/", tags=["health"])
def health() -> dict:
    """Simple health-check endpoint."""
    return {"status": "ok", "service": "Hospital EMR API", "version": app.version}
