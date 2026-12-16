"""Pydantic v2 schemas (request/response models) for the Hospital EMR (Phase 3)."""
from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

# ``admin`` is retained as a legacy alias of ``super_admin``.
Role = Literal[
    "super_admin",
    "admin",
    "doctor",
    "nurse",
    "pharmacist",
    "lab_tech",
    "storekeeper",
    "patient",
]
EncounterStatus = Literal["open", "closed"]
Gender = Literal["male", "female", "other"]
LabStatus = Literal["pending", "completed"]
PrescriptionStatus = Literal["pending", "dispensed"]


# --------------------------------------------------------------------------- #
# Auth / User
# --------------------------------------------------------------------------- #
class UserBase(BaseModel):
    full_name: str
    email: str
    role: Role = "doctor"


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, description="Plaintext password (min 6 chars)")


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    role: Optional[Role] = None
    password: Optional[str] = Field(None, min_length=6)
    is_active: Optional[bool] = None


class UserOut(UserBase):
    id: int
    is_active: bool = True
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
# Inventory
# --------------------------------------------------------------------------- #
class InventoryItemBase(BaseModel):
    name: str
    sku: str
    category: Optional[str] = None
    quantity_in_stock: int = Field(0, ge=0)
    reorder_level: int = Field(0, ge=0)
    unit_price: Optional[float] = Field(None, ge=0)


class InventoryItemCreate(InventoryItemBase):
    pass


class InventoryItemUpdate(BaseModel):
    name: Optional[str] = None
    sku: Optional[str] = None
    category: Optional[str] = None
    quantity_in_stock: Optional[int] = Field(None, ge=0)
    reorder_level: Optional[int] = Field(None, ge=0)
    unit_price: Optional[float] = Field(None, ge=0)


class InventoryItemOut(InventoryItemBase):
    id: int
    is_low_stock: bool = False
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
    inventory_item_id: Optional[int] = None
    quantity: int = Field(1, ge=1)


class PrescriptionCreate(PrescriptionBase):
    pass


class PrescriptionUpdate(BaseModel):
    medication_name: Optional[str] = None
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    duration_days: Optional[int] = Field(None, ge=0)
    inventory_item_id: Optional[int] = None
    quantity: Optional[int] = Field(None, ge=1)


class PrescriptionOut(PrescriptionBase):
    id: int
    status: PrescriptionStatus = "pending"
    dispensed_by: Optional[int] = None
    dispensed_at: Optional[datetime] = None
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class DispenseRequest(BaseModel):
    quantity: Optional[int] = Field(None, ge=1)


class DispenseResult(BaseModel):
    prescription: PrescriptionOut
    inventory_item: Optional[InventoryItemOut] = None
    remaining_stock: Optional[int] = None


# --------------------------------------------------------------------------- #
# Lab orders
# --------------------------------------------------------------------------- #
class LabOrderBase(BaseModel):
    encounter_id: int
    test_name: str
    reference_range: Optional[str] = None


class LabOrderCreate(LabOrderBase):
    # patient_id is optional and defaults to the encounter's patient.
    patient_id: Optional[int] = None


class LabOrderUpdate(BaseModel):
    test_name: Optional[str] = None
    reference_range: Optional[str] = None


class LabResultInput(BaseModel):
    result_value: str
    reference_range: Optional[str] = None
    is_abnormal: bool = False


class LabOrderOut(BaseModel):
    id: int
    encounter_id: int
    patient_id: int
    test_name: str
    status: LabStatus = "pending"
    result_value: Optional[str] = None
    reference_range: Optional[str] = None
    is_abnormal: bool = False
    completed_by: Optional[int] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Appointments
# --------------------------------------------------------------------------- #
AppointmentStatus = Literal["scheduled", "completed", "cancelled"]


class AppointmentOut(BaseModel):
    id: int
    patient_id: int
    patient_name: Optional[str] = None
    doctor_id: int
    doctor_name: Optional[str] = None
    scheduled_at: datetime
    reason: Optional[str] = None
    status: AppointmentStatus = "scheduled"
    notes: Optional[str] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Patient portal (self-service, reduced views)
#
# These omit staff-only fields (e.g. Encounter.notes, internal ids) so a
# logged-in patient only ever sees their own, non-sensitive record data.
# --------------------------------------------------------------------------- #
class PortalProfileOut(BaseModel):
    id: int
    mrn: str
    first_name: str
    last_name: str
    dob: date
    gender: Gender
    phone: Optional[str] = None
    blood_group: Optional[str] = None
    allergies: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class PortalEncounterOut(BaseModel):
    id: int
    doctor_id: int
    visit_date: datetime
    chief_complaint: Optional[str] = None
    diagnosis: Optional[str] = None
    status: EncounterStatus = "open"
    # NOTE: Encounter.notes and patient_id are intentionally excluded.
    model_config = ConfigDict(from_attributes=True)


class PortalVitalsOut(BaseModel):
    id: int
    encounter_id: int
    bp_systolic: Optional[int] = None
    bp_diastolic: Optional[int] = None
    heart_rate: Optional[int] = None
    temp_c: Optional[float] = None
    spo2: Optional[int] = None
    recorded_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PortalLabResultOut(BaseModel):
    id: int
    encounter_id: int
    test_name: str
    status: LabStatus = "pending"
    result_value: Optional[str] = None
    reference_range: Optional[str] = None
    is_abnormal: bool = False
    completed_at: Optional[datetime] = None
    created_at: datetime
    # NOTE: patient_id and completed_by are intentionally excluded.
    model_config = ConfigDict(from_attributes=True)


class PortalPrescriptionOut(BaseModel):
    id: int
    encounter_id: int
    medication_name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    duration_days: Optional[int] = None
    quantity: int = 1
    status: PrescriptionStatus = "pending"
    dispensed_at: Optional[datetime] = None
    # NOTE: inventory_item_id, dispensed_by and inventory links are excluded.
    model_config = ConfigDict(from_attributes=True)


class PortalAppointmentCreate(BaseModel):
    """Patient self-booking payload — the patient comes from the session."""
    doctor_id: int
    scheduled_at: datetime
    reason: Optional[str] = None


class PortalAppointmentOut(BaseModel):
    id: int
    doctor_id: int
    doctor_name: Optional[str] = None
    scheduled_at: datetime
    reason: Optional[str] = None
    status: AppointmentStatus = "scheduled"
    notes: Optional[str] = None
    created_at: datetime
    # NOTE: patient_id is intentionally excluded (it is always the caller).
    model_config = ConfigDict(from_attributes=True)


class DoctorOptionOut(BaseModel):
    """Minimal doctor directory entry for the patient booking flow."""
    id: int
    full_name: str
    model_config = ConfigDict(from_attributes=True)


class RoleList(BaseModel):
    roles: List[str]
