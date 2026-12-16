"""Pydantic v2 schemas (request/response models) for the Hospital EMR."""
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["admin", "doctor", "nurse"]
EncounterStatus = Literal["open", "closed"]
Gender = Literal["male", "female", "other"]


# --------------------------------------------------------------------------- #
# Auth / User
# --------------------------------------------------------------------------- #
class UserBase(BaseModel):
    full_name: str
    email: str
    role: Role = "doctor"


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, description="Plaintext password (min 6 chars)")


class UserOut(UserBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: Optional[str] = None
    role: Optional[str] = None


# --------------------------------------------------------------------------- #
# Patient
# --------------------------------------------------------------------------- #
class PatientBase(BaseModel):
    mrn: str = Field(..., description="Unique Medical Record Number")
    first_name: str
    last_name: str
    dob: date
    gender: Gender
    phone: Optional[str] = None
    blood_group: Optional[str] = None
    allergies: Optional[str] = None


class PatientCreate(PatientBase):
    pass


class PatientUpdate(BaseModel):
    mrn: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    dob: Optional[date] = None
    gender: Optional[Gender] = None
    phone: Optional[str] = None
    blood_group: Optional[str] = None
    allergies: Optional[str] = None


class PatientOut(PatientBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Encounter
# --------------------------------------------------------------------------- #
class EncounterBase(BaseModel):
    patient_id: int
    chief_complaint: Optional[str] = None
    diagnosis: Optional[str] = None
    notes: Optional[str] = None
    status: EncounterStatus = "open"


class EncounterCreate(EncounterBase):
    # doctor_id / visit_date are optional; defaults are resolved server-side.
    doctor_id: Optional[int] = None
    visit_date: Optional[datetime] = None


class EncounterUpdate(BaseModel):
    chief_complaint: Optional[str] = None
    diagnosis: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[EncounterStatus] = None


class EncounterOut(EncounterBase):
    id: int
    doctor_id: int
    visit_date: datetime
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Vitals
# --------------------------------------------------------------------------- #
class VitalsBase(BaseModel):
    encounter_id: int
    bp_systolic: Optional[int] = Field(None, ge=0, le=400)
    bp_diastolic: Optional[int] = Field(None, ge=0, le=400)
    heart_rate: Optional[int] = Field(None, ge=0, le=400)
    temp_c: Optional[float] = Field(None, ge=0, le=60)
    spo2: Optional[int] = Field(None, ge=0, le=100)


class VitalsCreate(VitalsBase):
    recorded_at: Optional[datetime] = None


class VitalsUpdate(BaseModel):
    bp_systolic: Optional[int] = Field(None, ge=0, le=400)
    bp_diastolic: Optional[int] = Field(None, ge=0, le=400)
    heart_rate: Optional[int] = Field(None, ge=0, le=400)
    temp_c: Optional[float] = Field(None, ge=0, le=60)
    spo2: Optional[int] = Field(None, ge=0, le=100)
    recorded_at: Optional[datetime] = None


class VitalsOut(VitalsBase):
    id: int
    recorded_at: datetime
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Prescription
# --------------------------------------------------------------------------- #
class PrescriptionBase(BaseModel):
    encounter_id: int
    medication_name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    duration_days: Optional[int] = Field(None, ge=0)


class PrescriptionCreate(PrescriptionBase):
    pass


class PrescriptionUpdate(BaseModel):
    medication_name: Optional[str] = None
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    duration_days: Optional[int] = Field(None, ge=0)


class PrescriptionOut(PrescriptionBase):
    id: int
    model_config = ConfigDict(from_attributes=True)
