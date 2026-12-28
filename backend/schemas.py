"""Pydantic v2 schemas (request/response models) for the Hospital EMR (Phase 4)."""
import re
from datetime import date, datetime
from typing import Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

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
# Pharmacy screening workflow state for a prescription.
PharmacyStatus = Literal["pending_screen", "verified", "queried", "dispensed"]
# Onboarding lifecycle for a user account. Staff who self-register start as
# ``pending_approval`` until an admin verifies them; rejecting sets ``suspended``.
AccountStatus = Literal["active", "pending_approval", "suspended"]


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
    account_status: AccountStatus = "active"
    phone: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: Optional[str] = None
    role: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., description="Email address of the account to reset")


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., description="Signed password-reset token from the email")
    new_password: str = Field(
        ..., description="New plaintext password (min 8 chars, enforced by the router)"
    )


class MessageResponse(BaseModel):
    """A simple human-readable status message (used by the reset flow)."""

    message: str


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
    # Rich demographics / billing details captured at (self-)registration.
    address: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    insurance_provider: Optional[str] = None
    insurance_number: Optional[str] = None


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
    address: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    insurance_provider: Optional[str] = None
    insurance_number: Optional[str] = None


class PatientOut(PatientBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Onboarding (self-service registration + admin verification)
# --------------------------------------------------------------------------- #
# Roles a member of the public may request through the staff sign-up form.
# Privileged admin roles and ``patient`` are deliberately excluded: patients use
# their own self-service form and admins are only created by existing admins.
StaffSignupRole = Literal["doctor", "nurse", "pharmacist", "lab_tech", "storekeeper"]


class StaffProfileOut(BaseModel):
    """HR / credential profile attached to a non-patient staff account."""

    id: int
    user_id: int
    employee_id: str
    license_number: Optional[str] = None
    department: str = "General"
    specialty: Optional[str] = None
    assigned_ward: Optional[str] = None
    phone: Optional[str] = None
    bio: Optional[str] = None
    verified_by_user_id: Optional[int] = None
    verified_by_name: Optional[str] = None
    verified_at: Optional[datetime] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class StaffSignup(BaseModel):
    """A member of staff applying for an account (starts pending admin review)."""

    full_name: str
    email: str
    password: str = Field(..., min_length=6)
    role: StaffSignupRole
    employee_id: str
    department: str = "General"
    license_number: Optional[str] = None
    specialty: Optional[str] = None
    assigned_ward: Optional[str] = None
    phone: Optional[str] = None
    bio: Optional[str] = None


class PatientSignup(BaseModel):
    """A patient self-registering for portal access (auto-approved)."""

    full_name: str
    email: str
    password: str = Field(..., min_length=6)
    first_name: str
    last_name: str
    dob: date
    gender: Gender
    phone: Optional[str] = None
    blood_group: Optional[str] = None
    allergies: Optional[str] = None
    address: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    insurance_provider: Optional[str] = None
    insurance_number: Optional[str] = None


class OnboardingRequestOut(BaseModel):
    """A staff application as shown on the admin verification queue."""

    user_id: int
    full_name: str
    email: str
    role: Role
    account_status: AccountStatus
    is_active: bool = True
    phone: Optional[str] = None
    created_at: Optional[datetime] = None
    staff_profile: Optional[StaffProfileOut] = None


class OnboardingRequestList(BaseModel):
    requests: List[OnboardingRequestOut]
    pending_count: int = 0


class OnboardingDecision(BaseModel):
    """Optional reviewer note attached to an approval / rejection."""

    note: Optional[str] = None


class OnboardingResult(BaseModel):
    """The outcome of a registration or a verification decision."""

    user_id: int
    email: str
    role: Role
    account_status: AccountStatus
    is_active: bool = True
    staff_profile: Optional[StaffProfileOut] = None
    patient_id: Optional[int] = None
    mrn: Optional[str] = None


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
    is_confidential: bool = False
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
    # NEWS2 parameters (see ``news2.py``).
    respiratory_rate: Optional[int] = Field(None, ge=0, le=200)
    on_supplemental_oxygen: Optional[bool] = None
    consciousness: Optional[str] = Field(
        None, description="ACVPU: alert | confusion | voice | pain | unresponsive"
    )

    @field_validator("consciousness")
    @classmethod
    def _normalise_consciousness(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().lower()
        return cleaned or None


class VitalsCreate(VitalsBase):
    recorded_at: Optional[datetime] = None


class VitalsUpdate(BaseModel):
    bp_systolic: Optional[int] = Field(None, ge=0, le=400)
    bp_diastolic: Optional[int] = Field(None, ge=0, le=400)
    heart_rate: Optional[int] = Field(None, ge=0, le=400)
    temp_c: Optional[float] = Field(None, ge=0, le=60)
    spo2: Optional[int] = Field(None, ge=0, le=100)
    respiratory_rate: Optional[int] = Field(None, ge=0, le=200)
    on_supplemental_oxygen: Optional[bool] = None
    consciousness: Optional[str] = None
    recorded_at: Optional[datetime] = None


class VitalFlag(BaseModel):
    """A single clinical-safety flag raised by a vitals reading."""

    metric: str
    field: str
    label: str
    severity: Literal["warning", "critical"]
    value: float
    message: str


News2Risk = Literal["low", "low_medium", "medium", "high"]


class News2ParameterOut(BaseModel):
    """One scored NEWS2 parameter (value + points awarded).

    ``value`` is left loosely typed because the raw measurement can be numeric
    (rate, SpO2, BP, pulse, temperature), boolean (air / oxygen) or a category
    string (ACVPU consciousness).
    """

    key: str
    label: str
    value: Optional[Union[float, str, bool]] = None
    score: int


class News2Out(BaseModel):
    """The official NEWS2 early-warning score for a single vitals reading.

    ``risk`` maps the aggregate to a clinical-risk band (``low`` / 0-4,
    ``low_medium`` when any single parameter scores 3, ``medium`` / 5-6 and
    ``high`` / 7+). ``partial`` is ``True`` when one or more parameters were not
    measured, so an incomplete reading is never mistaken for a reassuring one.
    """

    score: int
    risk: News2Risk
    risk_label: str
    response: str
    max_single: int
    partial: bool = False
    unscored: List[str] = []
    escalation: bool = False
    parameters: List[News2ParameterOut] = []


class VitalsOut(VitalsBase):
    id: int
    recorded_at: datetime
    flags: List[VitalFlag] = []
    news2: Optional[News2Out] = None
    model_config = ConfigDict(from_attributes=True)


class ClinicalWorklistItemOut(BaseModel):
    """A patient's latest vitals summarised for the acuity-sorted worklist.

    One row per patient, ordered most-acute first, so a clinician can see who
    needs attention before opening any individual chart.
    """

    patient_id: int
    patient_name: str
    patient_mrn: str
    encounter_id: int
    encounter_status: Optional[EncounterStatus] = None
    doctor_id: Optional[int] = None
    recorded_at: datetime
    # The latest measured values (so the worklist can show the raw numbers).
    bp_systolic: Optional[int] = None
    bp_diastolic: Optional[int] = None
    heart_rate: Optional[int] = None
    temp_c: Optional[float] = None
    spo2: Optional[int] = None
    respiratory_rate: Optional[int] = None
    on_supplemental_oxygen: Optional[bool] = None
    consciousness: Optional[str] = None
    news2: News2Out
    flags: List[VitalFlag] = []
    escalation: bool = False


class WorklistSummaryOut(BaseModel):
    """Header counts for the clinical worklist."""

    total: int = 0
    escalations: int = 0
    by_risk: Dict[str, int] = {}


# --------------------------------------------------------------------------- #
# Inventory
# --------------------------------------------------------------------------- #
class InventoryItemBase(BaseModel):
    name: str
    sku: str
    # category in {"medication", "consumable", "lab_reagent", "equipment"}
    category: Optional[str] = None
    # The unit of issue (e.g. "tablet", "vial", "box", "each").
    unit: Optional[str] = "each"
    quantity_in_stock: int = Field(0, ge=0)
    reorder_level: int = Field(20, ge=0)
    unit_price: Optional[float] = Field(None, ge=0)


class InventoryItemCreate(InventoryItemBase):
    pass


class InventoryItemUpdate(BaseModel):
    name: Optional[str] = None
    sku: Optional[str] = None
    category: Optional[str] = None
    unit: Optional[str] = None
    quantity_in_stock: Optional[int] = Field(None, ge=0)
    reorder_level: Optional[int] = Field(None, ge=0)
    unit_price: Optional[float] = Field(None, ge=0)


class InventoryItemOut(InventoryItemBase):
    id: int
    # ``quantity`` mirrors ``quantity_in_stock`` (Scan4Safety-facing name).
    quantity: int = 0
    shortfall: int = 0
    is_low_stock: bool = False
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Scan4Safety: batch / lot tracking, FEFO pharmacy alerts & stock ledger
# --------------------------------------------------------------------------- #
BatchStatus = Literal["active", "quarantined", "expired", "depleted"]
StockMovementType = Literal[
    "receipt", "issue", "adjustment", "quarantine", "disposal"
]
# Expiry band for a batch: <=30 days is critical, 31-90 days is a warning.
ExpiryBand = Literal["expired", "critical_30d", "warning_90d", "ok"]


class InventoryBatchOut(BaseModel):
    """A single batch/lot of an item, with derived expiry metadata."""

    id: int
    item_id: int
    item_name: Optional[str] = None
    sku: Optional[str] = None
    batch_number: str
    expiry_date: date
    quantity_remaining: int
    supplier: Optional[str] = None
    storage_location: Optional[str] = None
    status: BatchStatus
    quarantine_reason: Optional[str] = None
    received_at: datetime
    received_by_user_id: Optional[int] = None
    # Derived from ``expiry_date`` at read time.
    days_to_expiry: int = 0
    is_expired: bool = False
    expiry_band: ExpiryBand = "ok"
    model_config = ConfigDict(from_attributes=True)


class InventoryBatchReceive(BaseModel):
    """Receive a new batch of stock against an item."""

    batch_number: str = Field(min_length=1)
    expiry_date: date
    quantity: int = Field(gt=0)
    supplier: Optional[str] = None
    storage_location: Optional[str] = None
    reason: Optional[str] = None


class InventoryBatchIssue(BaseModel):
    """Issue (dispense/consume) a quantity from a batch (FEFO enforced)."""

    quantity: int = Field(gt=0)
    reason: Optional[str] = None


class InventoryBatchQuarantine(BaseModel):
    """Quarantine a recalled / damaged batch (a reason is mandatory)."""

    reason: str


class StockMovementOut(BaseModel):
    """One row of the immutable stock ledger."""

    id: int
    item_id: int
    batch_id: Optional[int] = None
    batch_number: Optional[str] = None
    movement_type: StockMovementType
    quantity_delta: int
    reason: Optional[str] = None
    performed_by_user_id: Optional[int] = None
    performed_by_name: Optional[str] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class InventoryLowStockAlert(BaseModel):
    """An item whose active quantity has fallen to/below its reorder level."""

    item_id: int
    name: str
    sku: str
    category: Optional[str] = None
    unit: Optional[str] = None
    quantity: int
    reorder_level: int
    shortfall: int


class InventoryBatchAlert(BaseModel):
    """A batch surfaced on the pharmacy expiry / quarantine alert rail."""

    batch_id: int
    item_id: int
    item_name: Optional[str] = None
    sku: Optional[str] = None
    batch_number: str
    expiry_date: date
    days_to_expiry: int
    quantity_remaining: int
    status: BatchStatus
    expiry_band: ExpiryBand = "ok"
    supplier: Optional[str] = None
    storage_location: Optional[str] = None
    quarantine_reason: Optional[str] = None


class InventoryAlertCounts(BaseModel):
    """Header totals for the KPI cards on the Inventory console."""

    low_stock: int = 0
    expiring_30d: int = 0
    expiring_90d: int = 0
    quarantined_or_expired: int = 0


class InventoryAlertsOut(BaseModel):
    """The Scan4Safety alert rail: low stock, expiring soon, quarantined."""

    counts: InventoryAlertCounts
    low_stock: List[InventoryLowStockAlert] = []
    expiring_soon: List[InventoryBatchAlert] = []
    expired_or_quarantined: List[InventoryBatchAlert] = []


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
    # "To Take Out"/discharge medication: flag for pharmacy verification before
    # the patient leaves hospital.
    is_tto: bool = False
    # When an allergy conflict is detected the caller must explicitly set this
    # to ``True`` to confirm they are prescribing despite the warning. Without
    # it the API responds ``409 Conflict`` and the UI surfaces the alert.
    override_allergy_warning: bool = False
    # Drug-drug interaction (DDI) override. When the DDI engine flags a high-risk
    # pair, the caller must set ``override_ddi=True`` *and* supply a clinical
    # justification of at least 5 characters in ``override_ddi_reason``. The
    # reason is stored on the prescription and an ``OVERRIDE_DDI_WARNING`` audit
    # event is written.
    override_ddi: bool = False
    override_ddi_reason: Optional[str] = Field(
        None,
        max_length=500,
        description="Clinical justification required to override a DDI warning",
    )

    @field_validator("override_ddi_reason")
    @classmethod
    def _clean_ddi_reason(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class DrugInteraction(BaseModel):
    """One structured drug-drug interaction hit returned in a ``409`` body."""

    severity: Literal["major", "moderate"]
    risk: str
    interaction: str
    new_drug: str
    interacting_medication: str
    message: str
    guidance: str


class DrugInteractionDetail(BaseModel):
    """Body of the ``409`` response when a new prescription triggers a DDI."""

    error: Literal["drug_interaction"] = "drug_interaction"
    message: str
    interactions: List[DrugInteraction] = []


class AllergyConflict(BaseModel):
    """Structured allergy match returned in the ``409`` detail payload."""

    allergy: str
    medication: str
    matched_on: str
    severity: Literal["warning", "critical"]
    message: str


class AllergyConflictDetail(BaseModel):
    """Body of the ``409`` response when a prescription clashes with allergies."""

    error: Literal["allergy_conflict"] = "allergy_conflict"
    message: str
    conflict: AllergyConflict


class PrescriptionUpdate(BaseModel):
    medication_name: Optional[str] = None
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    duration_days: Optional[int] = Field(None, ge=0)
    inventory_item_id: Optional[int] = None
    quantity: Optional[int] = Field(None, ge=1)
    is_tto: Optional[bool] = None


class PrescriptionOut(PrescriptionBase):
    id: int
    status: PrescriptionStatus = "pending"
    # ``dispensed_by`` is retained for backward compatibility; the spec-named
    # ``dispensed_by_user_id`` mirrors it (both resolve to the same column).
    dispensed_by: Optional[int] = None
    dispensed_by_user_id: Optional[int] = None
    dispensed_at: Optional[datetime] = None
    is_tto: bool = False
    # Pharmacy screening workflow.
    pharmacy_status: PharmacyStatus = "pending_screen"
    pharmacy_verified_at: Optional[datetime] = None
    pharmacy_verified_by_user_id: Optional[int] = None
    pharmacy_query_note: Optional[str] = None
    dispense_quantity: Optional[int] = None
    batch_number: Optional[str] = None
    ddi_override_reason: Optional[str] = None
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class PrescriptionQueryIn(BaseModel):
    """A pharmacist's query back to the prescriber (why a script is on hold).

    ``query_note`` is intentionally validated in the router so an empty or
    too-short reason returns ``400 Bad Request`` rather than a schema ``422``.
    """

    query_note: Optional[str] = Field(None, max_length=500)


class PrescriptionDispenseIn(BaseModel):
    """Optional dispensing detail captured as a verified prescription leaves.

    When ``dispense_quantity`` is supplied its stock is reconciled against the
    matching inventory item; ``batch_number`` is recorded for recall traceability.
    """

    dispense_quantity: Optional[int] = Field(None, ge=1)
    batch_number: Optional[str] = Field(None, max_length=100)


class PharmacyQueryRequest(BaseModel):
    """A pharmacist's query back to the prescriber (why a script is on hold).

    The ``query_note`` must be at least 5 characters so the prescriber receives
    a meaningful clinical reason.
    """

    query_note: str = Field(..., min_length=5, max_length=500)


class PharmacyDispenseRequest(BaseModel):
    """Optional dispensing detail captured as a verified prescription leaves.

    When ``dispense_quantity`` is supplied its stock is reconciled against the
    matching inventory item; ``batch_number`` is recorded for recall traceability.
    """

    dispense_quantity: Optional[int] = Field(None, ge=1)
    batch_number: Optional[str] = Field(None, max_length=100)


class PharmacyQueueItemOut(BaseModel):
    """A prescription as it appears on the pharmacist's screening queue.

    Enriched with the clinical context a pharmacist needs to screen safely: the
    patient's name / MRN / recorded allergies, their latest NEWS2 risk band, the
    prescribing doctor, the matching inventory item (with live stock) and the
    full pharmacy workflow state.
    """

    id: int
    encounter_id: int
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None
    allergies: Optional[str] = None
    news2_risk: Optional[News2Risk] = None
    medication_name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    duration_days: Optional[int] = None
    quantity: int = 1
    is_tto: bool = False
    status: PrescriptionStatus = "pending"
    pharmacy_status: PharmacyStatus = "pending_screen"
    prescriber_name: Optional[str] = None
    ddi_override_reason: Optional[str] = None
    pharmacy_query_note: Optional[str] = None
    pharmacy_verified_at: Optional[datetime] = None
    pharmacy_verified_by_user_id: Optional[int] = None
    dispensed_at: Optional[datetime] = None
    dispensed_by_user_id: Optional[int] = None
    dispensed_by_name: Optional[str] = None
    dispense_quantity: Optional[int] = None
    batch_number: Optional[str] = None
    inventory_item_id: Optional[int] = None
    inventory_item_name: Optional[str] = None
    inventory_stock: Optional[int] = None
    inventory_low_stock: Optional[bool] = None


# --------------------------------------------------------------------------- #
# Discharge summary (TTO / discharge workflow)
# --------------------------------------------------------------------------- #
DischargeSummaryStatus = Literal["draft", "signed"]


class TtoMedicationOut(BaseModel):
    """A "To Take Out" (discharge) medication as shown on a discharge summary."""

    id: int
    medication_name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    duration_days: Optional[int] = None
    is_tto: bool = True
    model_config = ConfigDict(from_attributes=True)


class DischargeSummaryBase(BaseModel):
    primary_diagnosis: Optional[str] = None
    clinical_summary: Optional[str] = None
    procedures_performed: Optional[str] = None
    follow_up_plan: Optional[str] = None
    red_flag_advice: Optional[str] = None
    tto_medication_ids: List[int] = []


class DischargeSummaryCreate(DischargeSummaryBase):
    """Create a draft discharge summary.

    Any field left blank is auto-suggested server-side: ``primary_diagnosis``
    from the patient's latest encounter and ``tto_medication_ids`` from their
    active TTO prescriptions. ``encounter_id`` defaults to that latest encounter.
    """

    encounter_id: Optional[int] = None


class DischargeSummaryUpdate(BaseModel):
    primary_diagnosis: Optional[str] = None
    clinical_summary: Optional[str] = None
    procedures_performed: Optional[str] = None
    follow_up_plan: Optional[str] = None
    red_flag_advice: Optional[str] = None
    tto_medication_ids: Optional[List[int]] = None
    encounter_id: Optional[int] = None


class SignDischargeSummaryIn(BaseModel):
    """Sign (& optionally release) a discharge summary.

    Signing locks the summary against further edits; ``release_to_patient``
    (default ``True``) also stamps ``released_to_patient_at`` so it appears in
    the patient portal.
    """

    release_to_patient: bool = True


class DischargeSummaryOut(DischargeSummaryBase):
    id: int
    patient_id: int
    encounter_id: Optional[int] = None
    author_user_id: int
    status: DischargeSummaryStatus = "draft"
    signed_at: Optional[datetime] = None
    signed_by_user_id: Optional[int] = None
    signed_by_name: Optional[str] = None
    released_to_patient_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None
    tto_medications: List[TtoMedicationOut] = []
    model_config = ConfigDict(from_attributes=True)


class PortalDischargeSummaryOut(BaseModel):
    """Patient-facing discharge summary (signed *and* released only).

    The patient identity, author and encounter ids are intentionally omitted:
    the caller *is* the patient.
    """

    id: int
    primary_diagnosis: Optional[str] = None
    clinical_summary: Optional[str] = None
    procedures_performed: Optional[str] = None
    follow_up_plan: Optional[str] = None
    red_flag_advice: Optional[str] = None
    signed_at: Optional[datetime] = None
    released_to_patient_at: Optional[datetime] = None
    created_at: datetime
    tto_medications: List[TtoMedicationOut] = []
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
    released_to_patient_at: Optional[datetime] = None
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
    respiratory_rate: Optional[int] = None
    on_supplemental_oxygen: Optional[bool] = None
    consciousness: Optional[str] = None
    recorded_at: datetime
    flags: List[VitalFlag] = []
    news2: Optional[News2Out] = None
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


# --------------------------------------------------------------------------- #
# Billing & Flutterwave payments (Phase 4)
#
# Staff-facing types (``InvoiceCreate`` / ``StaffInvoiceOut``) are raised from
# the billing desk and therefore *do* carry the patient identity. The
# patient-facing types are self-scoped: the patient id never appears in a
# response because the caller *is* the patient.
# --------------------------------------------------------------------------- #
InvoiceStatus = Literal["unpaid", "paid"]
PaymentStatus = Literal["pending", "successful", "failed"]


class InvoiceCreate(BaseModel):
    """Staff payload for raising a new (unpaid) invoice against a patient."""

    patient_id: int
    description: str = Field(
        ..., min_length=1, max_length=255, description="What is being billed for"
    )
    amount: float = Field(..., gt=0, description="Amount to charge (NGN by default)")
    currency: str = Field(
        "NGN",
        min_length=3,
        max_length=3,
        description="ISO-4217 currency code; defaults to NGN",
    )

    @field_validator("description")
    @classmethod
    def _description_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("description must not be blank")
        return cleaned

    @field_validator("currency")
    @classmethod
    def _normalise_currency(cls, value: str) -> str:
        return value.strip().upper()


class StaffInvoiceOut(BaseModel):
    """Hospital-wide invoice view (staff only) — includes the patient identity."""

    id: int
    patient_id: int
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None
    description: str
    amount: float
    currency: str = "NGN"
    status: InvoiceStatus = "unpaid"
    created_at: datetime
    paid_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


class PortalInvoiceOut(BaseModel):
    id: int
    description: str
    amount: float
    currency: str = "NGN"
    status: InvoiceStatus = "unpaid"
    created_at: datetime
    paid_at: Optional[datetime] = None
    # NOTE: patient_id is intentionally excluded (it is always the caller).
    model_config = ConfigDict(from_attributes=True)


class InvoiceCheckoutOut(BaseModel):
    """Returned when a patient initiates a Flutterwave Standard checkout."""

    invoice_id: int
    tx_ref: str
    checkout_url: str
    amount: float
    currency: str = "NGN"
    status: PaymentStatus = "pending"
    mode: Literal["live", "mock"] = "live"


class PaymentStatusOut(BaseModel):
    """Result of polling a payment (locally, and — when enabled — at Flutterwave)."""

    tx_ref: str
    invoice_id: int
    amount: float
    currency: str = "NGN"
    status: PaymentStatus = "pending"
    invoice_status: InvoiceStatus = "unpaid"
    flutterwave_tx_id: Optional[str] = None


class WebhookAckOut(BaseModel):
    status: str
    message: str


# --------------------------------------------------------------------------- #
# Scriptural healing (spiritual care)
# --------------------------------------------------------------------------- #
ScriptureCategory = Literal["healing", "peace", "strength", "hope", "gratitude"]
PrayerRequestStatus = Literal["pending", "prayed_for"]


class ScriptureOut(BaseModel):
    id: int
    title: str
    reference: str
    text: str
    category: ScriptureCategory
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ScriptureFeedOut(BaseModel):
    """Patient response for ``GET /portal/scriptures``.

    Bundles the (optionally category-filtered) ``scriptures`` list with the
    deterministic ``verse_of_the_day`` so a single request powers the page.
    """

    verse_of_the_day: Optional[ScriptureOut] = None
    count: int
    scriptures: List[ScriptureOut]


class PrayerRequestCreate(BaseModel):
    """Patient payload — the patient/ownership comes from the session."""

    request_text: str = Field(..., min_length=1, max_length=2000)
    is_anonymous: bool = False

    @field_validator("request_text")
    @classmethod
    def _request_text_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("request_text must not be blank")
        return cleaned


class PrayerRequestOut(BaseModel):
    id: int
    request_text: str
    is_anonymous: bool = False
    status: PrayerRequestStatus = "pending"
    created_at: datetime
    # NOTE: patient_id is intentionally excluded (it is always the caller).
    model_config = ConfigDict(from_attributes=True)


class StaffPrayerRequestOut(BaseModel):
    """Chaplaincy/staff view of a prayer request.

    Patient identity fields are ``None`` whenever the request is anonymous so
    that staff can pray over it without ever seeing who sent it.
    """

    id: int
    request_text: str
    is_anonymous: bool = False
    status: PrayerRequestStatus = "pending"
    created_at: datetime
    patient_id: Optional[int] = None
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None
    prayed_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 1)
#
# Pseudonymous peer support. No response here ever carries a patient's real
# name, email, MRN or internal ``patient_id`` — only a ``display_handle`` and
# ``avatar_color``. These schemas power the patient portal's "Community" and
# "The Hope Wall" views.
# --------------------------------------------------------------------------- #
CommunityPostType = Literal["lounge", "hope_milestone"]
ReactionType = Literal["strength", "praying", "celebrating"]
# Named palette keys shared with the frontend avatar picker.
AvatarColor = Literal[
    "brand", "rose", "amber", "emerald", "sky", "violet", "teal", "slate"
]

COMMUNITY_GUIDELINES = (
    "Peer support is for encouragement and shared experience\u2014not medical "
    "advice. For urgent symptoms, contact your care team."
)


class CommunityProfileOut(BaseModel):
    """A patient's own community identity (never exposes their real identity).

    ``id``/``display_handle`` are ``None`` until the patient opts in, so a
    single GET can drive the first-time onboarding gate.
    """

    id: Optional[int] = None
    display_handle: Optional[str] = None
    avatar_color: AvatarColor = "brand"
    bio: Optional[str] = None
    opted_in: bool = False
    accepted_guidelines_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    # NOTE: patient_id is intentionally excluded (it is always the caller).
    model_config = ConfigDict(from_attributes=True)


class CommunityProfileUpsert(BaseModel):
    """Set or update the caller's pseudonymous community profile.

    Opting in requires ``accepted_guidelines=True`` and a unique handle; the
    backend stamps ``accepted_guidelines_at`` the first time guidelines are
    accepted.
    """

    display_handle: str = Field(..., min_length=2, max_length=32)
    avatar_color: AvatarColor = "brand"
    bio: Optional[str] = Field(None, max_length=280)
    opted_in: bool = False
    accepted_guidelines: bool = False

    @field_validator("display_handle")
    @classmethod
    def _clean_handle(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("display_handle must be at least 2 characters")
        if not re.fullmatch(r"[A-Za-z0-9 _.\-]+", cleaned):
            raise ValueError(
                "display_handle may only contain letters, numbers, spaces and . _ -"
            )
        return cleaned

    @field_validator("bio")
    @classmethod
    def _clean_bio(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class LoungeOut(BaseModel):
    id: int
    slug: str
    name: str
    description: Optional[str] = None
    category: Optional[str] = None
    icon: Optional[str] = None
    post_count: int = 0
    model_config = ConfigDict(from_attributes=True)


class CommunityPostCreate(BaseModel):
    """Create a lounge conversation or a Hope Wall milestone."""

    post_type: CommunityPostType = "lounge"
    lounge_id: Optional[int] = None
    title: Optional[str] = Field(None, max_length=120)
    body: str = Field(..., min_length=1, max_length=4000)

    @field_validator("body")
    @classmethod
    def _body_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("body must not be blank")
        return cleaned

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CommunityPostOut(BaseModel):
    """A community post as seen by patients: pseudonymous and tidy."""

    id: int
    post_type: CommunityPostType
    lounge_id: Optional[int] = None
    title: Optional[str] = None
    body: str
    created_at: datetime
    author_handle: str = "Anonymous"
    author_avatar_color: AvatarColor = "slate"
    reaction_counts: Dict[str, int] = {}
    my_reactions: List[ReactionType] = []
    reply_count: int = 0
    is_reported: bool = False
    # NOTE: author_patient_id is intentionally excluded.
    model_config = ConfigDict(from_attributes=True)


class PostReplyCreate(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def _reply_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("body must not be blank")
        return cleaned


class PostReplyOut(BaseModel):
    id: int
    post_id: int
    body: str
    created_at: datetime
    author_handle: str = "Anonymous"
    author_avatar_color: AvatarColor = "slate"
    # NOTE: author_patient_id is intentionally excluded.
    model_config = ConfigDict(from_attributes=True)


class ReactionToggleIn(BaseModel):
    reaction_type: ReactionType


class ReactionSummaryOut(BaseModel):
    """Updated reaction state after a toggle."""

    post_id: int
    reaction_counts: Dict[str, int] = {}
    my_reactions: List[ReactionType] = []


class CommunityReportIn(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def _reason_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("reason must not be blank")
        return cleaned


class CommunityReportOut(BaseModel):
    """Acknowledgement that a post was flagged for staff/chaplaincy review."""

    post_id: int
    is_reported: bool = True
    status: str = "reported"


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 2): Care Team & Peer Buddy messaging.
#
# Privacy contract (enforced in the router, not just the UI):
#
#   * ``care_team`` threads connect a patient with hospital staff and expose the
#     staff member's real name + role.
#   * ``peer_buddy`` threads connect two opted-in patients and expose *only*
#     their ``display_handle`` / ``avatar_color`` — never a name, email or MRN.
#   * Only conversation participants can read or send (403 otherwise).
# --------------------------------------------------------------------------- #
ConversationType = Literal["care_team", "peer_buddy"]


class ConversationCounterpartOut(BaseModel):
    """The "other side" of a conversation, as seen by the viewer.

    For a patient viewing a ``care_team`` thread the counterpart is the staff
    member (``display_name`` + ``role``); for a ``peer_buddy`` thread it is the
    other patient's ``display_handle`` only. Staff viewing a ``care_team``
    thread see the patient (``display_name`` + ``mrn``).
    """

    display_name: str
    is_staff: bool = False
    role: Optional[str] = None
    avatar_color: Optional[AvatarColor] = None
    handle: Optional[str] = None
    mrn: Optional[str] = None


class MessageOut(BaseModel):
    """A single message in a thread.

    ``is_mine`` drives the bubble alignment. Sender identity is
    conversation-type aware: staff/patient names for ``care_team``; handle +
    avatar only for ``peer_buddy``.
    """

    id: int
    conversation_id: int
    body: str
    created_at: datetime
    is_mine: bool = False
    sender_handle: Optional[str] = None
    sender_avatar_color: Optional[AvatarColor] = None
    sender_name: Optional[str] = None
    sender_role: Optional[str] = None


class PortalConversationOut(BaseModel):
    """A conversation as listed in the patient portal inbox."""

    id: int
    conversation_type: ConversationType
    created_at: datetime
    updated_at: datetime
    is_muted: bool = False
    unread_count: int = 0
    last_message_preview: Optional[str] = None
    last_message_at: Optional[datetime] = None
    counterpart: Optional[ConversationCounterpartOut] = None


class ConversationThreadOut(BaseModel):
    """A full message thread (oldest message first)."""

    id: int
    conversation_type: ConversationType
    created_at: datetime
    updated_at: datetime
    is_muted: bool = False
    counterpart: Optional[ConversationCounterpartOut] = None
    messages: List[MessageOut] = []


class StaffConversationOut(BaseModel):
    """A ``care_team`` conversation as listed on the staff messaging desk."""

    id: int
    conversation_type: ConversationType
    created_at: datetime
    updated_at: datetime
    unread_count: int = 0
    last_message_preview: Optional[str] = None
    last_message_at: Optional[datetime] = None
    patient_id: Optional[int] = None
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None


class StaffContactOut(BaseModel):
    """A hospital staff member a patient may start a care-team chat with."""

    id: int
    full_name: str
    role: Role
    model_config = ConfigDict(from_attributes=True)


class PeerContactOut(BaseModel):
    """An opted-in community peer (pseudonymous — handle + avatar only)."""

    display_handle: str
    avatar_color: AvatarColor = "brand"


class PatientContactOut(BaseModel):
    """A patient a staff member may start a care-team chat with.

    Powers the staff desk's "New chat" contact directory. Only patients with a
    linked portal login (i.e. someone who can actually receive messages) are
    returned.
    """

    patient_id: int
    display_name: str
    mrn: str


class ConversationCreate(BaseModel):
    """Start (or reuse) a conversation.

    ``care_team`` requires ``staff_user_id``; ``peer_buddy`` requires
    ``peer_handle`` (the counterpart's community handle).
    """

    conversation_type: ConversationType
    staff_user_id: Optional[int] = None
    peer_handle: Optional[str] = None
    message: Optional[str] = Field(None, max_length=4000)

    @field_validator("message")
    @classmethod
    def _clean_message(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class MessageCreate(BaseModel):
    """Send a message into a conversation."""

    body: str = Field(..., min_length=1, max_length=4000)

    @field_validator("body")
    @classmethod
    def _body_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("body must not be blank")
        return cleaned


class ConversationMuteUpdate(BaseModel):
    """Toggle / set a conversation's mute state for the caller.

    When ``is_muted`` is omitted the current value is flipped.
    """

    is_muted: Optional[bool] = None


class StaffConversationCreate(BaseModel):
    """A staff member opening (or reusing) a care-team thread with a patient.

    Used by the triage rail's "Message Patient" shortcut so a clinician can
    reach out from a mood alert even before the patient has written in.
    """

    patient_id: int
    message: Optional[str] = Field(None, max_length=4000)

    @field_validator("message")
    @classmethod
    def _clean_message(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 3): Daily Mood & Spirit Check-In.
#
# A patient logs how their spirit feels today. Flagged moods (lonely /
# overwhelmed / tired) earn a smart, empathetic ``support_response`` bundling a
# matched scripture and a suggested support lounge. A check-in may be escalated
# to the care team / chaplain, where it surfaces on the staff triage rail until
# acknowledged.
# --------------------------------------------------------------------------- #
MoodType = Literal["peaceful", "hopeful", "tired", "lonely", "overwhelmed"]


class MoodCheckInCreate(BaseModel):
    """Patient payload — the patient/ownership comes from the session."""

    mood: MoodType
    note: Optional[str] = Field(None, max_length=500)
    shared_with_care_team: bool = False

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class MoodCheckInOut(BaseModel):
    id: int
    mood: MoodType
    note: Optional[str] = None
    shared_with_care_team: bool = False
    care_team_acknowledged_at: Optional[datetime] = None
    created_at: datetime
    # NOTE: patient_id is intentionally excluded (it is always the caller).
    model_config = ConfigDict(from_attributes=True)


class SupportResponseOut(BaseModel):
    """Empathetic follow-up returned after a flagged mood check-in.

    Bundles a warm message, a matched comforting scripture and a suggested
    support lounge, plus whether 1-click care-team escalation is available.
    """

    message: str
    scripture: Optional[ScriptureOut] = None
    suggested_lounge: Optional[LoungeOut] = None
    escalation_available: bool = False


class MoodCheckInCreateOut(BaseModel):
    """Response to ``POST /portal/check-ins``: the saved check-in + support."""

    check_in: MoodCheckInOut
    support_response: Optional[SupportResponseOut] = None


class MoodCheckInHistoryOut(BaseModel):
    """The patient's own check-in history with streak/today metadata."""

    checked_in_today: bool = False
    streak: int = 0
    check_ins: List[MoodCheckInOut] = []


class StaffMoodAlertOut(BaseModel):
    """A shared, unacknowledged check-in as surfaced on the staff triage rail.

    Carries the patient identity because clinical roles legitimately need it to
    follow up; the UI still blurs it under Privacy Mode.
    """

    id: int
    mood: MoodType
    note: Optional[str] = None
    shared_with_care_team: bool = True
    created_at: datetime
    patient_id: Optional[int] = None
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 4): Live Healing Circles (real-time).
#
# A healing circle is a themed, real-time peer-support room. Joining requires an
# opted-in ``CommunityProfile`` (so a patient is always pseudonymous inside),
# and only members may read the room. As with every community surface, no
# response here ever carries a real name, email, MRN or internal ``patient_id``
# — only a ``display_handle`` / ``avatar_color``.
# --------------------------------------------------------------------------- #
class HealingCircleOut(BaseModel):
    """A healing circle as listed in the portal, with live room metadata."""

    id: int
    slug: str
    name: str
    description: Optional[str] = None
    topic: Optional[str] = None
    icon: Optional[str] = None
    is_active: bool = True
    member_count: int = 0
    message_count: int = 0
    # Live presence: how many members are connected to the room right now.
    online_count: int = 0
    is_member: bool = False
    last_message_preview: Optional[str] = None
    last_message_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


class CircleMessageCreate(BaseModel):
    """Post a message into a circle over HTTP (the WebSocket alternative)."""

    body: str = Field(..., min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def _body_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("body must not be blank")
        return cleaned


class CircleMessageOut(BaseModel):
    """A single healing-circle message (pseudonymous)."""

    id: int
    circle_id: int
    body: str
    created_at: datetime
    author_handle: str = "Anonymous"
    author_avatar_color: AvatarColor = "slate"
    is_mine: bool = False
    # NOTE: author_patient_id is intentionally excluded.
    model_config = ConfigDict(from_attributes=True)


class CircleTypingIn(BaseModel):
    """Optional client -> server signal that the member is typing.

    Sent over the WebSocket as ``{"type": "typing"}``; modelled here so the
    inbound event shape has a single, documented definition.
    """

    type: Literal["typing"] = "typing"


class CircleSocketEvent(BaseModel):
    """Envelope for every server -> client WebSocket event.

    ``type`` is one of:

    * ``ready``    — sent once, immediately after the socket is accepted
      (carries the member's own handle/avatar and the current online count).
    * ``presence`` — the online count changed (a member joined or left).
    * ``message``  — a new message was posted to the room.
    * ``typing``   — another member is composing a message.
    """

    type: Literal["ready", "presence", "message", "typing"]
    circle_id: int
    online_count: Optional[int] = None
    handle: Optional[str] = None
    avatar_color: Optional[AvatarColor] = None
    message: Optional[CircleMessageOut] = None


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 5): Safe, real-time private messaging.
#
# Two additions on top of Stage 2 messaging:
#
#   * Peer blocking — a patient can block an abusive community peer. A block is
#     stored directionally but enforced mutually: while it stands, neither side
#     can open or continue a ``peer_buddy`` chat. As with every community
#     surface, a block list is pseudonymous (handle + avatar only).
#   * A single, live ``/ws/messages`` socket delivers a user's private messages
#     in real time (care-team and peer-buddy alike).
# --------------------------------------------------------------------------- #
class PeerBlockCreate(BaseModel):
    """Block another community peer, identified by their display handle."""

    handle: str = Field(..., min_length=1, max_length=32)
    reason: Optional[str] = Field(None, max_length=280)

    @field_validator("handle")
    @classmethod
    def _clean_handle(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("handle must not be blank")
        return cleaned

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class PeerBlockOut(BaseModel):
    """A blocked peer, as seen by the blocker (pseudonymous)."""

    id: int
    display_handle: str
    avatar_color: AvatarColor = "brand"
    reason: Optional[str] = None
    created_at: datetime
    # NOTE: patient_id is intentionally excluded (never leak a real identity).
    model_config = ConfigDict(from_attributes=True)


class MessageSocketEvent(BaseModel):
    """Envelope for every server -> client ``/ws/messages`` event.

    ``type`` is one of:

    * ``ready``         — sent once, right after the socket is accepted (carries
      the conversation ids the user currently takes part in).
    * ``new_message``   — a new message arrived in one of the user's
      conversations. ``is_mine`` is per-viewer, so each open tab of a
      participant receives its own copy.
    * ``messages_read`` — a thread the user takes part in was marked read (also
      fanned out to the sender's other tabs/devices).
    * ``typing``        — a participant in one of the user's conversations is
      composing a reply.
    """

    type: Literal["ready", "new_message", "messages_read", "typing"]
    thread_id: Optional[int] = None
    conversation_id: Optional[int] = None
    conversation_ids: Optional[List[int]] = None
    message: Optional[MessageOut] = None
    sender_handle: Optional[str] = None
    sender_avatar_color: Optional[AvatarColor] = None
    sender_name: Optional[str] = None


class UnreadCountOut(BaseModel):
    """Total unread messages badge for the signed-in user (WhatsApp-style).

    Powers the green pill next to the **Messages** navigation item. It is the
    sum, across every conversation the caller takes part in, of messages sent
    by someone else that arrived after the caller's ``last_read_at`` stamp (or
    before the conversation was ever opened). Muted conversations are included:
    muting silences notifications, it never hides unread messages.
    """

    unread_count: int = 0


# --------------------------------------------------------------------------- #
# Security & Compliance: audit trail + staff moderation
#
# Every sensitive action is recorded as an AuditLog. The staff view is
# hospital-wide (with the patient identity attached for follow-up), whereas a
# patient's "Who Accessed My Chart" view is self-scoped and never carries
# another patient's identity.
# --------------------------------------------------------------------------- #
AuditAction = Literal[
    "VIEW_PATIENT_CHART",
    "RELEASE_LAB_RESULT",
    "TOGGLE_CONFIDENTIAL",
    "MODERATE_COMMUNITY_POST",
    "HIDE_CIRCLE_MESSAGE",
        "EXPORT_FHIR",
    "OVERRIDE_DDI_WARNING",
    "SIGN_DISCHARGE_SUMMARY",
    "LOG_EMAR_ADMINISTRATION",
        "VERIFY_PRESCRIPTION",
    "QUERY_PRESCRIPTION",
    "DISPENSE_PRESCRIPTION",
    # Scan4Safety storekeeper workspace.
    "RECEIVE_INVENTORY_BATCH",
    "ISSUE_INVENTORY_BATCH",
    "QUARANTINE_INVENTORY_BATCH",
]


class AuditLogOut(BaseModel):
    """A single audit-trail row (staff view - includes the patient identity)."""

    id: int
    # Spec-named fields (canonical).
    actor_id: Optional[int] = None
    actor_name: Optional[str] = None
    actor_role: Optional[str] = None
    action: str
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    # Legacy aliases retained for existing clients / tests.
    actor_user_id: Optional[int] = None
    target_type: Optional[str] = None
    target_id: Optional[str] = None
    patient_id: Optional[int] = None
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None
    ip_address: Optional[str] = None
    details: Optional[Dict[str, object]] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PortalAccessLogOut(BaseModel):
    """One "who accessed my chart" entry - no other patient's identity."""

    id: int
    actor_name: Optional[str] = None
    actor_role: Optional[str] = None
    action: str
    target_type: Optional[str] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ModeratePostIn(BaseModel):
    """Staff moderation decision for a community post."""

    is_hidden: bool = True
    reason: Optional[str] = Field(None, max_length=500)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ModeratedPostOut(BaseModel):
    """Result of hiding/unhiding a community post."""

    post_id: int
    is_hidden: bool
    action: str = "MODERATE_COMMUNITY_POST"
    status: str = "ok"


class ModeratedCircleMessageOut(BaseModel):
    """Result of hiding a healing-circle message."""

    message_id: int
    circle_id: int
    is_hidden: bool
    action: str = "HIDE_CIRCLE_MESSAGE"
    status: str = "ok"


class EncounterConfidentialityUpdate(BaseModel):
    """Staff toggle for a clinical note's confidentiality."""

    is_confidential: bool


# --------------------------------------------------------------------------- #
# Nurse Workspace (Stage 6)
#
#   * eMAR  — the electronic Medication Administration Record. ``GET`` returns a
#     patient's active prescriptions bundled with their administration history;
#     ``POST`` records one dose event. A refusal / hold must carry a reason.
#   * Nursing handover — SBAR shift notes plus the acuity-sorted Ward Board of
#     admitted (open-encounter) patients, so a nurse's first screen answers "who
#     needs me most?".
#
# Every route is clinical-only (super_admin / admin / doctor / nurse).
# --------------------------------------------------------------------------- #
MedicationStatus = Literal["given", "refused", "held", "missed"]
Shift = Literal["day", "evening", "night"]


class MedicationAdministrationCreate(BaseModel):
    """A nurse logging one dose event against a prescription (eMAR)."""

    prescription_id: int
    status: MedicationStatus = "given"
    dose_given: Optional[str] = Field(None, max_length=100)
    # Required (enforced by the router with a 400) when ``status`` is ``refused``
    # or ``held`` so the clinical reason is always captured.
    notes: Optional[str] = Field(None, max_length=1000)
    administered_at: Optional[datetime] = None

    @field_validator("dose_given", "notes")
    @classmethod
    def _clean_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class MedicationAdministrationOut(BaseModel):
    id: int
    prescription_id: int
    patient_id: int
    administered_by_user_id: int
    administered_by_name: Optional[str] = None
    status: MedicationStatus = "given"
    dose_given: Optional[str] = None
    notes: Optional[str] = None
    administered_at: datetime
    model_config = ConfigDict(from_attributes=True)


class EmarEntryOut(BaseModel):
    """One active prescription on the eMAR, with its recent dose history."""

    prescription: PrescriptionOut
    administrations: List[MedicationAdministrationOut] = []
    last_administered_at: Optional[datetime] = None
    last_status: Optional[MedicationStatus] = None


class NursingHandoverCreate(BaseModel):
    """A nurse writing an SBAR shift handover for a patient."""

    patient_id: int
    shift: Shift = "day"
    situation: str = Field(..., min_length=1, max_length=2000)
    background: str = Field(..., min_length=1, max_length=2000)
    assessment: str = Field(..., min_length=1, max_length=2000)
    recommendation: str = Field(..., min_length=1, max_length=2000)

    @field_validator("situation", "background", "assessment", "recommendation")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("SBAR fields must not be blank")
        return cleaned


class NursingHandoverOut(BaseModel):
    id: int
    patient_id: int
    patient_name: Optional[str] = None
    patient_mrn: Optional[str] = None
    author_user_id: int
    author_name: Optional[str] = None
    shift: Shift = "day"
    situation: str
    background: str
    assessment: str
    recommendation: str
    acknowledged_by_user_id: Optional[int] = None
    acknowledged_by_name: Optional[str] = None
    acknowledged_at: Optional[datetime] = None
    is_acknowledged: bool = False
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class WardBoardRowOut(BaseModel):
    """One admitted/active patient on the Nursing Ward Board.

    Ordered most-acute first (latest NEWS2 score descending) so a nurse's first
    screen answers "who needs me most?". Bundles the head-to-toe picture a ward
    nurse needs at a glance: acuity, allergies, active medication load, last
    medication given, and whether a shift handover is still awaiting sign-off.
    """

    patient_id: int
    patient_name: str
    patient_mrn: str
    encounter_id: Optional[int] = None
    encounter_status: Optional[EncounterStatus] = None
    news2_score: int = 0
    news2_risk: Optional[News2Risk] = None
    news2_risk_label: Optional[str] = None
    news2: Optional[News2Out] = None
    escalation: bool = False
    allergies: Optional[str] = None
    has_allergies: bool = False
    active_medication_count: int = 0
    last_medication_administered_at: Optional[datetime] = None
    has_unacknowledged_handover: bool = False
