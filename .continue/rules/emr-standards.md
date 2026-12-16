---
name: Hospital EMR Standards
alwaysApply: true
---
# Architecture & Stack
- **Backend (`/backend`):** Python, FastAPI, SQLAlchemy (SQLite `emr.db`), Pydantic v2, Uvicorn.
- **Frontend (`/frontend`):** React (Vite), Tailwind CSS, Lucide React icons, Axios.
- **API Base:** Backend runs on `http://localhost:8000` with CORS enabled for `http://localhost:5173`.

# Core Data Models
1. `User`: id, full_name, email, hashed_password, role (`admin`, `doctor`, `nurse`).
2. `Patient`: id, mrn (unique Medical Record Number), first_name, last_name, dob, gender, phone, blood_group, allergies.
3. `Encounter`: id, patient_id, doctor_id, visit_date, chief_complaint, diagnosis, notes, status (`open`, `closed`).
4. `Vitals`: id, encounter_id, bp_systolic, bp_diastolic, heart_rate, temp_c, spo2, recorded_at.
5. `Prescription`: id, encounter_id, medication_name, dosage, frequency, duration_days.

# Agent Guardrails
- Keep code modular: `models.py`, `schemas.py`, `database.py`, `auth.py`, and route files under `backend/routers/`.
- Always include a `seed.py` script with realistic dummy patients, encounters, and a default doctor login (`doctor@hospital.local` / `password123`).
- Write `pytest` tests for every backend router and run them to verify before finishing a phase.