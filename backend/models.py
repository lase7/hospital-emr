"""SQLAlchemy ORM models for the Hospital EMR (Phase 4)."""
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import relationship, synonym

from clinical_safety import evaluate_vitals
from database import Base
from news2 import evaluate_news2, is_escalation


def utcnow() -> datetime:
    """Naive UTC timestamp (SQLite friendly and free of deprecation warnings)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    # role in {"super_admin", "admin", "doctor", "nurse", "pharmacist",
    #          "lab_tech", "storekeeper", "patient"}
    role = Column(String, nullable=False, default="doctor")
    is_active = Column(Boolean, nullable=False, default=True)
    # Onboarding lifecycle for staff & patients:
    # ``"active" | "pending_approval" | "suspended"``.
    account_status = Column(String, nullable=False, default="active")
    phone = Column(String, nullable=True)

    encounters = relationship("Encounter", back_populates="doctor")
    staff_profile = relationship(
        "StaffProfile",
        back_populates="user",
        uselist=False,
        foreign_keys="StaffProfile.user_id",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<User id={self.id} email={self.email!r} role={self.role!r}>"


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    mrn = Column(String, unique=True, index=True, nullable=False)
    first_name = Column(String, nullable=False, index=True)
    last_name = Column(String, nullable=False, index=True)
    dob = Column(Date, nullable=False)
    gender = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    blood_group = Column(String, nullable=True)
    allergies = Column(String, nullable=True)
    # Rich demographics / billing captured during self-registration.
    address = Column(String, nullable=True)
    emergency_contact_name = Column(String, nullable=True)
    emergency_contact_phone = Column(String, nullable=True)
    insurance_provider = Column(String, nullable=True)
    insurance_number = Column(String, nullable=True)
    # Optional 1:1 link to the login (role=patient) that owns this record.
    # Nullable because most patients are registered by staff without an account.
    user_id = Column(
        Integer, ForeignKey("users.id"), unique=True, nullable=True, index=True
    )

    user = relationship("User")
    encounters = relationship(
        "Encounter",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    appointments = relationship(
        "Appointment",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    invoices = relationship(
        "Invoice",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    mood_check_ins = relationship(
        "MoodCheckIn",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    discharge_summaries = relationship(
        "DischargeSummary",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    # Nurse Workspace: eMAR administrations + SBAR handovers are attached to the
    # patient so deleting a chart cleanly cascades them away.
    medication_administrations = relationship(
        "MedicationAdministration",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    nursing_handovers = relationship(
        "NursingHandover",
        back_populates="patient",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Patient id={self.id} mrn={self.mrn!r} name={self.first_name} {self.last_name}>"


class StaffProfile(Base):
    """Extended HR / credential profile for a non-patient staff user.

    One-to-one with :class:`User`. Holds the onboarding details captured at
    self-registration (employee id, licence, department, ward) plus the admin
    verification stamp. Patient users never have one.
    """

    __tablename__ = "staff_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id"), unique=True, nullable=False, index=True
    )
    employee_id = Column(String, unique=True, index=True, nullable=False)
    license_number = Column(String, nullable=True)
    department = Column(String, nullable=False, default="General")
    specialty = Column(String, nullable=True)
    assigned_ward = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    bio = Column(Text, nullable=True)
    # Set when an admin approves a pending staff account.
    verified_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    user = relationship(
        "User", foreign_keys=[user_id], back_populates="staff_profile"
    )
    verified_by = relationship("User", foreign_keys=[verified_by_user_id])

    @property
    def verified_by_name(self) -> "str | None":
        """Full name of the admin who verified this profile (if any)."""
        return self.verified_by.full_name if self.verified_by is not None else None

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<StaffProfile id={self.id} employee_id={self.employee_id!r} "
            f"user_id={self.user_id}>"
        )


class Encounter(Base):
    __tablename__ = "encounters"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    visit_date = Column(DateTime, default=utcnow, nullable=False)
    chief_complaint = Column(String, nullable=True)
    diagnosis = Column(String, nullable=True)
    notes = Column(Text, nullable=True)
    # status in {"open", "closed"}
    status = Column(String, nullable=False, default="open")
    # When True this clinical note is confidential: it is hidden from the
    # patient-facing FHIR export (staff can still toggle it back).
    is_confidential = Column(Boolean, nullable=False, default=False)

    patient = relationship("Patient", back_populates="encounters")
    doctor = relationship("User", back_populates="encounters")
    vitals = relationship(
        "Vitals",
        back_populates="encounter",
        cascade="all, delete-orphan",
    )
    prescriptions = relationship(
        "Prescription",
        back_populates="encounter",
        cascade="all, delete-orphan",
    )
    lab_orders = relationship(
        "LabOrder",
        back_populates="encounter",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Encounter id={self.id} patient_id={self.patient_id} status={self.status!r}>"


class Vitals(Base):
    __tablename__ = "vitals"

    id = Column(Integer, primary_key=True, index=True)
    encounter_id = Column(Integer, ForeignKey("encounters.id"), nullable=False, index=True)
    bp_systolic = Column(Integer, nullable=True)
    bp_diastolic = Column(Integer, nullable=True)
    heart_rate = Column(Integer, nullable=True)
    temp_c = Column(Float, nullable=True)
    spo2 = Column(Integer, nullable=True)
    # NEWS2 physiological parameters (see ``news2.py``). Respiration rate and
    # consciousness (ACVPU) complete the official seven-parameter chart;
    # ``on_supplemental_oxygen`` records whether the reading was taken on air or
    # on supplemental oxygen (``True`` == on oxygen).
    respiratory_rate = Column(Integer, nullable=True)
    on_supplemental_oxygen = Column(Boolean, nullable=True)
    # consciousness in {"alert", "confusion", "voice", "pain", "unresponsive"};
    # ``None``/``alert`` both score 0.
    consciousness = Column(String, nullable=True)
    # The aggregate NEWS2 snapshot is persisted (kept in sync by the mapper
    # events below) so it can be stored/queried alongside the reading. The full
    # breakdown is still returned live via the ``news2`` property.
    news2_score = Column(Integer, nullable=True, index=True)
    news2_risk = Column(String, nullable=True, index=True)
    recorded_at = Column(DateTime, default=utcnow, nullable=False)

    encounter = relationship("Encounter", back_populates="vitals")

    @property
    def flags(self):
        """Clinical-safety flags (``warning`` / ``critical``) for this reading.

        Exposed on every serialised vitals record so the UI can colour-code
        abnormal measurements without re-implementing the clinical rules.
        """
        return evaluate_vitals(self)

    @property
    def news2(self):
        """The full NEWS2 breakdown for this reading (score, risk, parameters).

        Computed live from the stored measurements so it can never drift from
        the values that produced it; also exposed on every serialised reading.
        """
        return evaluate_news2(self)

    @property
    def news2_band(self):
        """The NEWS2 risk band for this reading (``low`` .. ``high``)."""
        return self.news2["risk"]

    @property
    def escalation(self) -> bool:
        """True when this reading warrants more than routine monitoring."""
        return is_escalation(self.news2["risk"])

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Vitals id={self.id} encounter_id={self.encounter_id}>"


@event.listens_for(Vitals, "before_insert")
@event.listens_for(Vitals, "before_update")
def _sync_news2_snapshot(mapper, connection, target) -> None:  # noqa: ARG001
    """Persist the NEWS2 ``score``/``risk`` snapshot on every insert/update.

    Keeping this in a mapper event means every write path (routers, the seed
    script, fixtures) stores a consistent snapshot without duplicating the
    scoring call, while the ``news2`` property still returns the live breakdown.
    """
    result = evaluate_news2(target)
    target.news2_score = result["score"]
    target.news2_risk = result["risk"]


class InventoryItem(Base):
    """Pharmacy / store stock keeping unit (Scan4Safety aligned).

    ``quantity`` is the storefront-facing alias of the legacy
    ``quantity_in_stock`` column: every batch action (receiving stock, issuing a
    dose, quarantining a recalled lot) keeps it in step with the item's active,
    non-quarantined batches so the headline figure can never drift from the
    batch ledger.
    """

    __tablename__ = "inventory_items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    sku = Column(String, unique=True, index=True, nullable=False)
    # category in {"medication", "consumable", "lab_reagent", "equipment"}
    category = Column(String, nullable=True)
    # The unit of issue (e.g. "tablet", "vial", "box", "each").
    unit = Column(String, nullable=True, default="each")
    quantity_in_stock = Column(Integer, nullable=False, default=0)
    # ``quantity`` is the Scan4Safety-facing name for the synced available total.
    quantity = synonym("quantity_in_stock")
    reorder_level = Column(Integer, nullable=False, default=20)
    unit_price = Column(Float, nullable=True)

    batches = relationship(
        "InventoryBatch",
        back_populates="item",
        cascade="all, delete-orphan",
        order_by="InventoryBatch.expiry_date",
    )
    movements = relationship(
        "StockMovement",
        back_populates="item",
        cascade="all, delete-orphan",
        order_by="StockMovement.id",
    )

    @property
    def is_low_stock(self) -> bool:
        """True when stock has reached or fallen below the reorder level."""
        return (self.quantity_in_stock or 0) <= (self.reorder_level or 0)

    @property
    def shortfall(self) -> int:
        """How many units are needed to get back up to the reorder level."""
        return max(0, (self.reorder_level or 0) - (self.quantity_in_stock or 0))

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<InventoryItem id={self.id} sku={self.sku!r} qty={self.quantity_in_stock}>"


class InventoryBatch(Base):
    """A single received batch/lot of an :class:`InventoryItem` (FEFO unit).

    Stock is tracked per batch so it can be issued oldest-expiry-first (FEFO)
    and so a supplier recall can quarantine one lot without disturbing the rest
    of the shelf. ``status`` is one of ``active`` / ``quarantined`` / ``expired``
    / ``depleted``; a batch that is merely *past its expiry date* is treated as
    expired at read time even before its stored status is flipped.
    """

    __tablename__ = "inventory_batches"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(
        Integer, ForeignKey("inventory_items.id"), nullable=False, index=True
    )
    batch_number = Column(String, nullable=False, index=True)
    expiry_date = Column(Date, nullable=False, index=True)
    quantity_remaining = Column(Integer, nullable=False, default=0)
    supplier = Column(String, nullable=True)
    storage_location = Column(String, nullable=True)
    # status in {"active", "quarantined", "expired", "depleted"}
    status = Column(String, nullable=False, default="active", index=True)
    quarantine_reason = Column(Text, nullable=True)
    received_at = Column(DateTime, default=utcnow, nullable=False)
    received_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    item = relationship("InventoryItem", back_populates="batches")
    received_by = relationship("User", foreign_keys=[received_by_user_id])
    movements = relationship(
        "StockMovement",
        back_populates="batch",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<InventoryBatch id={self.id} item_id={self.item_id} "
            f"batch={self.batch_number!r} status={self.status!r}>"
        )


class StockMovement(Base):
    """An immutable stock-ledger entry (receipt / issue / adjustment / …).

    Every quantity change to an item or batch is recorded here, giving the store
    an auditable, replayable transaction history that sits alongside the
    ``AuditLog`` action trail.
    """

    __tablename__ = "stock_movements"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(
        Integer, ForeignKey("inventory_items.id"), nullable=False, index=True
    )
    batch_id = Column(
        Integer, ForeignKey("inventory_batches.id"), nullable=True, index=True
    )
    # movement_type in {"receipt", "issue", "adjustment", "quarantine", "disposal"}
    movement_type = Column(String, nullable=False, index=True)
    quantity_delta = Column(Integer, nullable=False, default=0)
    reason = Column(Text, nullable=True)
    performed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)

    item = relationship("InventoryItem", back_populates="movements")
    batch = relationship("InventoryBatch", back_populates="movements")
    performed_by = relationship("User", foreign_keys=[performed_by_user_id])

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<StockMovement id={self.id} type={self.movement_type!r} "
            f"delta={self.quantity_delta} item_id={self.item_id}>"
        )


class Prescription(Base):
    __tablename__ = "prescriptions"

    id = Column(Integer, primary_key=True, index=True)
    encounter_id = Column(Integer, ForeignKey("encounters.id"), nullable=False, index=True)
    medication_name = Column(String, nullable=False)
    dosage = Column(String, nullable=True)
    frequency = Column(String, nullable=True)
    duration_days = Column(Integer, nullable=True)
    inventory_item_id = Column(
        Integer, ForeignKey("inventory_items.id"), nullable=True, index=True
    )
    quantity = Column(Integer, nullable=False, default=1)
    # status in {"pending", "dispensed"}
    status = Column(String, nullable=False, default="pending")
    # Who dispensed the medication. The spec-named ``dispensed_by_user_id`` is
    # the real column; ``dispensed_by`` is retained as an alias so existing
    # callers/serialisers keep working unchanged.
    dispensed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    dispensed_by = synonym("dispensed_by_user_id")
    dispensed_at = Column(DateTime, nullable=True)
    # A snapshot of exactly what left the dispensary (the quantity actually
    # dispensed may differ from the prescribed quantity) plus the batch number
    # recorded for traceability / recall.
    dispense_quantity = Column(Integer, nullable=True)
    batch_number = Column(String, nullable=True)
    # "To Take Out"/discharge medication: flagged by the prescriber so pharmacy
    # can prioritise its verification before the patient leaves.
    is_tto = Column(Boolean, nullable=False, default=False)
    # Pharmacy screening workflow:
    #   "pending_screen" -> ("verified" | "queried") -> "dispensed"
    # A prescription is only dispensed once a pharmacist has clinically
    # verified it (the safety gate enforced in the pharmacy router).
    pharmacy_status = Column(
        String, nullable=False, default="pending_screen", index=True
    )
    pharmacy_verified_at = Column(DateTime, nullable=True)
    pharmacy_verified_by_user_id = Column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    # The clinical reason a pharmacist flagged the prescription back to the
    # prescriber (set when ``pharmacy_status == "queried"``).
    pharmacy_query_note = Column(Text, nullable=True)
    # Recorded when the prescriber explicitly overrode a drug-drug interaction
    # (DDI) warning, so the clinical decision is retained with the prescription.
    ddi_override_reason = Column(String, nullable=True)

    encounter = relationship("Encounter", back_populates="prescriptions")
    inventory_item = relationship("InventoryItem")
    pharmacy_verified_by = relationship(
        "User", foreign_keys=[pharmacy_verified_by_user_id]
    )
    dispensed_by_user = relationship("User", foreign_keys=[dispensed_by_user_id])
    administrations = relationship(
        "MedicationAdministration",
        back_populates="prescription",
        cascade="all, delete-orphan",
        order_by="MedicationAdministration.administered_at",
    )

    @property
    def patient_name(self):
        if self.encounter is None or self.encounter.patient is None:
            return None
        patient = self.encounter.patient
        return f"{patient.first_name} {patient.last_name}"

    @property
    def patient_mrn(self):
        if self.encounter is None or self.encounter.patient is None:
            return None
        return self.encounter.patient.mrn

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Prescription id={self.id} medication={self.medication_name!r} status={self.status!r}>"


# --------------------------------------------------------------------------- #
# Nurse Workspace
#
# Two ward-facing additions that sit alongside the clinical chart:
#
#   * ``MedicationAdministration`` — the eMAR (electronic Medication
#     Administration Record). Every dose given to (or refused / held / missed
#     for) a patient is one immutable row here, linked to the prescription it
#     was administered against. A refusal or hold must carry a clinical reason
#     in ``notes`` (enforced in the eMAR router).
#   * ``NursingHandover`` — an SBAR (Situation / Background / Assessment /
#     Recommendation) shift handover note. A handover stays "pending" on the
#     ward board until the incoming nurse acknowledges it.
# --------------------------------------------------------------------------- #
class MedicationAdministration(Base):
    """One eMAR entry: a single dose event for a prescription."""

    __tablename__ = "medication_administrations"

    id = Column(Integer, primary_key=True, index=True)
    prescription_id = Column(
        Integer, ForeignKey("prescriptions.id"), nullable=False, index=True
    )
    # Denormalised so the ward board / portal can scope administrations by
    # patient without joining back through the encounter.
    patient_id = Column(
        Integer, ForeignKey("patients.id"), nullable=False, index=True
    )
    administered_by_user_id = Column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    # status in {"given", "refused", "held", "missed"}
    status = Column(String, nullable=False, default="given", index=True)
    # The dose actually administered (may differ from the prescribed dosage).
    dose_given = Column(String, nullable=True)
    # Clinical reason / note. Required for ``refused`` and ``held``.
    notes = Column(Text, nullable=True)
    administered_at = Column(DateTime, default=utcnow, nullable=False, index=True)

    prescription = relationship("Prescription", back_populates="administrations")
    patient = relationship("Patient", back_populates="medication_administrations")
    administered_by = relationship("User", foreign_keys=[administered_by_user_id])

    @property
    def administered_by_name(self):
        return self.administered_by.full_name if self.administered_by is not None else None

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<MedicationAdministration id={self.id} "
            f"prescription_id={self.prescription_id} status={self.status!r}>"
        )


class NursingHandover(Base):
    """An SBAR shift handover note for a patient.

    Written by the outgoing nurse and acknowledged by the incoming shift
    (``acknowledged_at`` / ``acknowledged_by_user_id``); until acknowledged it
    is flagged on the Nursing Ward Board so nothing is lost between shifts.
    """

    __tablename__ = "nursing_handovers"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    author_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # shift in {"day", "evening", "night"}
    shift = Column(String, nullable=False, default="day", index=True)
    situation = Column(Text, nullable=False)
    background = Column(Text, nullable=False)
    assessment = Column(Text, nullable=False)
    recommendation = Column(Text, nullable=False)
    acknowledged_by_user_id = Column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    acknowledged_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)

    patient = relationship("Patient", back_populates="nursing_handovers")
    author = relationship("User", foreign_keys=[author_user_id])
    acknowledged_by = relationship("User", foreign_keys=[acknowledged_by_user_id])

    @property
    def patient_name(self):
        if self.patient is None:
            return None
        return f"{self.patient.first_name} {self.patient.last_name}"

    @property
    def patient_mrn(self):
        return self.patient.mrn if self.patient is not None else None

    @property
    def author_name(self):
        return self.author.full_name if self.author is not None else None

    @property
    def acknowledged_by_name(self):
        return (
            self.acknowledged_by.full_name
            if self.acknowledged_by is not None
            else None
        )

    @property
    def is_acknowledged(self) -> bool:
        return self.acknowledged_at is not None

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<NursingHandover id={self.id} patient_id={self.patient_id} "
            f"shift={self.shift!r} acknowledged={self.is_acknowledged}>"
        )


class DischargeSummary(Base):
    """A structured discharge summary / TTO document (NHS EPR style).

    A summary is drafted by a clinician, then **signed** which locks it against
    further edits (``status == "signed"``) and stamps ``signed_at`` /
    ``signed_by_user_id``. Releasing it to the patient stamps
    ``released_to_patient_at``; only signed *and* released summaries are ever
    visible in the patient portal.

    ``tto_medication_ids`` is a JSON list of :class:`Prescription` ids flagged as
    "To Take Out" (discharge) medications, captured at the moment of discharge so
    the document is a faithful snapshot even if the prescriptions later change.
    """

    __tablename__ = "discharge_summaries"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    # The encounter this discharge follows (nullable: a summary may be written
    # after the encounter itself, or summarise a whole admission).
    encounter_id = Column(
        Integer, ForeignKey("encounters.id"), nullable=True, index=True
    )
    author_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # status in {"draft", "signed"}
    status = Column(String, nullable=False, default="draft", index=True)
    primary_diagnosis = Column(Text, nullable=True)
    clinical_summary = Column(Text, nullable=True)
    procedures_performed = Column(Text, nullable=True)
    follow_up_plan = Column(Text, nullable=True)
    red_flag_advice = Column(Text, nullable=True)
    # JSON list of Prescription ids tagged as TTO (discharge) medications.
    tto_medication_ids = Column(JSON, nullable=False, default=list)
    signed_at = Column(DateTime, nullable=True)
    signed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    # A signed summary is only shown to the patient once it is explicitly
    # released (``released_to_patient_at`` is stamped).
    released_to_patient_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    patient = relationship("Patient", back_populates="discharge_summaries")
    encounter = relationship("Encounter")
    author = relationship("User", foreign_keys=[author_user_id])
    signed_by = relationship("User", foreign_keys=[signed_by_user_id])

    @property
    def patient_name(self):
        if self.patient is None:
            return None
        return f"{self.patient.first_name} {self.patient.last_name}"

    @property
    def patient_mrn(self):
        return self.patient.mrn if self.patient is not None else None

    @property
    def signed_by_name(self):
        return self.signed_by.full_name if self.signed_by is not None else None

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<DischargeSummary id={self.id} patient_id={self.patient_id} "
            f"status={self.status!r}>"
        )


class LabOrder(Base):
    """A laboratory investigation ordered during an encounter."""

    __tablename__ = "lab_orders"

    id = Column(Integer, primary_key=True, index=True)
    encounter_id = Column(Integer, ForeignKey("encounters.id"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    test_name = Column(String, nullable=False)
    # status in {"pending", "completed"}
    status = Column(String, nullable=False, default="pending")
    result_value = Column(String, nullable=True)
    reference_range = Column(String, nullable=True)
    is_abnormal = Column(Boolean, nullable=False, default=False)
    completed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    completed_at = Column(DateTime, nullable=True)
    # A completed result is only visible to the patient once staff have
    # explicitly released it (``released_to_patient_at`` is stamped).
    released_to_patient_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    encounter = relationship("Encounter", back_populates="lab_orders")
    patient = relationship("Patient")

    @property
    def patient_name(self):
        if self.patient is None:
            return None
        return f"{self.patient.first_name} {self.patient.last_name}"

    @property
    def patient_mrn(self):
        return self.patient.mrn if self.patient is not None else None

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<LabOrder id={self.id} test={self.test_name!r} status={self.status!r}>"


class Appointment(Base):
    """A booked visit between a patient and a doctor."""

    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    scheduled_at = Column(DateTime, nullable=False, index=True)
    reason = Column(String, nullable=True)
    # status in {"scheduled", "completed", "cancelled"}
    status = Column(String, nullable=False, default="scheduled")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    patient = relationship("Patient", back_populates="appointments")
    doctor = relationship("User")

    @property
    def patient_name(self):
        if self.patient is None:
            return None
        return f"{self.patient.first_name} {self.patient.last_name}"

    @property
    def doctor_name(self):
        return self.doctor.full_name if self.doctor is not None else None

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Appointment id={self.id} patient_id={self.patient_id} status={self.status!r}>"


class Invoice(Base):
    """A billable charge raised against a patient (Phase 4 billing)."""

    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    description = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    currency = Column(String, nullable=False, default="NGN")
    # status in {"unpaid", "paid"}
    status = Column(String, nullable=False, default="unpaid")
    created_at = Column(DateTime, default=utcnow, nullable=False)
    paid_at = Column(DateTime, nullable=True)

    patient = relationship("Patient", back_populates="invoices")
    payments = relationship(
        "Payment",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )

    @property
    def patient_name(self):
        if self.patient is None:
            return None
        return f"{self.patient.first_name} {self.patient.last_name}"

    @property
    def patient_mrn(self):
        return self.patient.mrn if self.patient is not None else None

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<Invoice id={self.id} patient_id={self.patient_id} "
            f"amount={self.amount} status={self.status!r}>"
        )


class Payment(Base):
    """A payment attempt against an invoice via an external gateway."""

    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id"), nullable=False, index=True)
    # gateway currently always "flutterwave" (kept open for future providers).
    gateway = Column(String, nullable=False, default="flutterwave")
    # Our own unique reference sent to (and echoed by) the gateway.
    tx_ref = Column(String, unique=True, index=True, nullable=False)
    # The gateway's own transaction id, populated once it is known.
    flutterwave_tx_id = Column(String, nullable=True)
    amount = Column(Float, nullable=False)
    currency = Column(String, nullable=False, default="NGN")
    # status in {"pending", "successful", "failed"}
    status = Column(String, nullable=False, default="pending")
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    invoice = relationship("Invoice", back_populates="payments")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<Payment id={self.id} tx_ref={self.tx_ref!r} "
            f"status={self.status!r}>"
        )


class Scripture(Base):
    """A curated verse for the patient "Scriptural Healing" module."""

    __tablename__ = "scriptures"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    reference = Column(String, nullable=False)
    text = Column(Text, nullable=False)
    # category in {"healing", "peace", "strength", "hope", "gratitude"}
    category = Column(String, nullable=False, index=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<Scripture id={self.id} reference={self.reference!r} "
            f"category={self.category!r}>"
        )


class PrayerRequest(Base):
    """A patient-submitted prayer / chaplaincy-support request.

    Requests may be anonymous (``is_anonymous``): staff can still review and
    pray over them, but the patient's identity is withheld from every
    staff-facing serialisation.
    """

    __tablename__ = "prayer_requests"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    request_text = Column(Text, nullable=False)
    is_anonymous = Column(Boolean, nullable=False, default=False)
    # status in {"pending", "prayed_for"}
    status = Column(String, nullable=False, default="pending")
    created_at = Column(DateTime, default=utcnow, nullable=False)
    # Populated when a chaplain/staff member marks the request as prayed for.
    prayed_at = Column(DateTime, nullable=True)
    prayed_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    patient = relationship("Patient")

    @property
    def patient_name(self):
        """Patient's full name, or ``None`` for anonymous requests."""
        if self.is_anonymous or self.patient is None:
            return None
        return f"{self.patient.first_name} {self.patient.last_name}"

    @property
    def patient_mrn(self):
        """Patient's MRN, or ``None`` for anonymous requests."""
        if self.is_anonymous or self.patient is None:
            return None
        return self.patient.mrn

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<PrayerRequest id={self.id} status={self.status!r} "
            f"anonymous={self.is_anonymous}>"
        )


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 1)
#
# Pseudonymous peer-support: a patient's *legal* identity (name, email, MRN)
# never appears in any community payload — only their chosen ``display_handle``
# and ``avatar_color``. ``CommunityProfile`` is the opt-in gate: a patient can
# browse, but may only post / reply / react once they have picked a handle and
# accepted the community guidelines.
# --------------------------------------------------------------------------- #
class CommunityProfile(Base):
    """A patient's pseudonymous community identity (opt-in gate)."""

    __tablename__ = "community_profiles"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        unique=True,
        nullable=False,
        index=True,
    )
    display_handle = Column(String, unique=True, index=True, nullable=False)
    # Named palette key (e.g. "brand", "rose", "sky") used by the UI.
    avatar_color = Column(String, nullable=False, default="brand")
    bio = Column(Text, nullable=True)
    opted_in = Column(Boolean, nullable=False, default=False)
    accepted_guidelines_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    patient = relationship("Patient")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<CommunityProfile id={self.id} handle={self.display_handle!r} "
            f"opted_in={self.opted_in}>"
        )


class Lounge(Base):
    """A themed peer-support room."""

    __tablename__ = "lounges"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    category = Column(String, nullable=True)
    icon = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Lounge id={self.id} slug={self.slug!r}>"


class CommunityPost(Base):
    """A lounge conversation or a Hope Wall milestone."""

    __tablename__ = "community_posts"

    id = Column(Integer, primary_key=True, index=True)
    # Null for Hope Wall milestones (post_type == "hope_milestone").
    lounge_id = Column(
        Integer, ForeignKey("lounges.id"), nullable=True, index=True
    )
    author_patient_id = Column(
        Integer, ForeignKey("patients.id"), nullable=False, index=True
    )
    # post_type in {"lounge", "hope_milestone"}
    post_type = Column(String, nullable=False, default="lounge", index=True)
    title = Column(String, nullable=True)
    body = Column(Text, nullable=False)
    is_reported = Column(Boolean, nullable=False, default=False)
    report_reason = Column(String, nullable=True)
    is_hidden = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)

    lounge = relationship("Lounge")
    replies = relationship(
        "PostReply",
        back_populates="post",
        cascade="all, delete-orphan",
    )
    reactions = relationship(
        "PostReaction",
        back_populates="post",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<CommunityPost id={self.id} type={self.post_type!r} "
            f"lounge_id={self.lounge_id}>"
        )


class PostReply(Base):
    """A reply within a community post's thread."""

    __tablename__ = "post_replies"

    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(
        Integer, ForeignKey("community_posts.id"), nullable=False, index=True
    )
    author_patient_id = Column(
        Integer, ForeignKey("patients.id"), nullable=False, index=True
    )
    body = Column(Text, nullable=False)
    is_hidden = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    post = relationship("CommunityPost", back_populates="replies")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<PostReply id={self.id} post_id={self.post_id}>"


class PostReaction(Base):
    """An empathy reaction left on a community post.

    A patient may hold at most one of each reaction type per post (enforced by
    the unique constraint below), so the reactions endpoint is a clean toggle.
    """

    __tablename__ = "post_reactions"
    __table_args__ = (
        UniqueConstraint(
            "post_id", "patient_id", "reaction_type", name="uq_post_reaction"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(
        Integer, ForeignKey("community_posts.id"), nullable=False, index=True
    )
    patient_id = Column(
        Integer, ForeignKey("patients.id"), nullable=False, index=True
    )
    # reaction_type in {"strength", "praying", "celebrating"}
    reaction_type = Column(String, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    post = relationship("CommunityPost", back_populates="reactions")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<PostReaction id={self.id} post_id={self.post_id} "
            f"type={self.reaction_type!r}>"
        )


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 2)
#
# Care Team & Peer Buddy Messaging. A ``Conversation`` is a private 1:1 thread
# between two logged-in users:
#
#   * ``care_team``  — a patient with hospital staff (doctor / nurse / admin);
#                      the staff member's real name + role are shown.
#   * ``peer_buddy`` — two opted-in patients. Both must have a
#                      ``CommunityProfile`` with ``opted_in == True`` and only
#                      their ``display_handle`` / ``avatar_color`` are ever
#                      exposed — never a real name, email or MRN.
#
# Membership is modelled explicitly by ``ConversationParticipant`` (with its own
# per-user ``is_muted`` / ``last_read_at``), and ``Message`` rows hang off the
# conversation. Access is participant-only (enforced in the messaging router).
# --------------------------------------------------------------------------- #
class Conversation(Base):
    """A private 1:1 messaging thread (care team or peer buddy)."""

    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    # conversation_type in {"care_team", "peer_buddy"}
    conversation_type = Column(String, nullable=False, index=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False, index=True
    )

    participants = relationship(
        "ConversationParticipant",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )
    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Conversation id={self.id} type={self.conversation_type!r}>"


class ConversationParticipant(Base):
    """Membership + per-user read/mute state for a conversation."""

    __tablename__ = "conversation_participants"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id", "user_id", name="uq_conversation_participant"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(
        Integer, ForeignKey("conversations.id"), nullable=False, index=True
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    is_muted = Column(Boolean, nullable=False, default=False)
    # When the participant last opened the thread; ``None`` means "never read".
    last_read_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    conversation = relationship("Conversation", back_populates="participants")
    user = relationship("User")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<ConversationParticipant id={self.id} "
            f"conversation_id={self.conversation_id} user_id={self.user_id}>"
        )


class Message(Base):
    """A single message within a conversation."""

    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(
        Integer, ForeignKey("conversations.id"), nullable=False, index=True
    )
    sender_user_id = Column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    body = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)

    conversation = relationship("Conversation", back_populates="messages")
    sender = relationship("User")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<Message id={self.id} conversation_id={self.conversation_id} "
            f"sender_user_id={self.sender_user_id}>"
        )


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 3)
#
# Daily Mood & Spirit Check-In with proactive care escalation. A patient logs
# how their spirit feels today (``mood`` in {peaceful, hopeful, tired, lonely,
# overwhelmed}) with an optional short journal ``note``. When they choose to
# ``share_with_care_team`` (or tap "Notify Care Team / Chaplain" on a flagged
# mood), the check-in surfaces on the staff triage rail until a staff member
# ``acknowledge``s it (``care_team_acknowledged_at`` / ``acknowledged_by_user_id``).
# --------------------------------------------------------------------------- #
class MoodCheckIn(Base):
    """A single daily mood / spirit check-in from a patient."""

    __tablename__ = "mood_check_ins"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    # mood in {"peaceful", "hopeful", "tired", "lonely", "overwhelmed"}
    mood = Column(String, nullable=False, index=True)
    note = Column(Text, nullable=True)
    # Whether the patient chose to surface this to their care team / chaplain.
    shared_with_care_team = Column(
        Boolean, nullable=False, default=False, index=True
    )
    # Set when a staff member acknowledges the shared check-in.
    care_team_acknowledged_at = Column(DateTime, nullable=True)
    acknowledged_by_user_id = Column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)

    patient = relationship("Patient", back_populates="mood_check_ins")
    acknowledged_by = relationship("User")

    @property
    def patient_name(self):
        if self.patient is None:
            return None
        return f"{self.patient.first_name} {self.patient.last_name}"

    @property
    def patient_mrn(self):
        return self.patient.mrn if self.patient is not None else None

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<MoodCheckIn id={self.id} patient_id={self.patient_id} "
            f"mood={self.mood!r} shared={self.shared_with_care_team}>"
        )


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 4)
#
# Live "Healing Circles": real-time, pseudonymous group support. A patient joins
# a themed circle (which requires an opted-in ``CommunityProfile``) and then
# talks with the other members in a shared room. Messages are persisted and
# fanned out instantly to every connected member over a WebSocket, and the room
# shows live presence.
#
# As with every community surface, only the pseudonymous ``display_handle`` /
# ``avatar_color`` are ever exposed — never a real name, email or MRN.
# --------------------------------------------------------------------------- #
class HealingCircle(Base):
    """A themed, real-time peer-support room."""

    __tablename__ = "healing_circles"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    topic = Column(String, nullable=True)
    icon = Column(String, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    memberships = relationship(
        "CircleMembership",
        back_populates="circle",
        cascade="all, delete-orphan",
    )
    messages = relationship(
        "CircleMessage",
        back_populates="circle",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<HealingCircle id={self.id} slug={self.slug!r}>"


class CircleMembership(Base):
    """A patient's membership in a healing circle (join gate + read state)."""

    __tablename__ = "circle_memberships"
    __table_args__ = (
        UniqueConstraint("circle_id", "patient_id", name="uq_circle_membership"),
    )

    id = Column(Integer, primary_key=True, index=True)
    circle_id = Column(
        Integer, ForeignKey("healing_circles.id"), nullable=False, index=True
    )
    patient_id = Column(
        Integer, ForeignKey("patients.id"), nullable=False, index=True
    )
    # When the member last read the room; ``None`` means "never opened".
    last_read_at = Column(DateTime, nullable=True)
    joined_at = Column(DateTime, default=utcnow, nullable=False)

    circle = relationship("HealingCircle", back_populates="memberships")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<CircleMembership id={self.id} circle_id={self.circle_id} "
            f"patient_id={self.patient_id}>"
        )


class CircleMessage(Base):
    """A single real-time message posted into a healing circle."""

    __tablename__ = "circle_messages"

    id = Column(Integer, primary_key=True, index=True)
    circle_id = Column(
        Integer, ForeignKey("healing_circles.id"), nullable=False, index=True
    )
    author_patient_id = Column(
        Integer, ForeignKey("patients.id"), nullable=False, index=True
    )
    body = Column(Text, nullable=False)
    is_hidden = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)

    circle = relationship("HealingCircle", back_populates="messages")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<CircleMessage id={self.id} circle_id={self.circle_id} "
            f"author_patient_id={self.author_patient_id}>"
        )


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 5)
#
# Safe, real-time private messaging. Two additions:
#
#   * ``PeerBlock`` — a patient can block another community peer. A block is
#     stored directionally (``blocker`` -> ``blocked``) but enforced *mutually*:
#     once either side blocks the other, neither may open or continue a
#     ``peer_buddy`` chat. Blocking never affects ``care_team`` threads, which
#     connect a patient with hospital staff.
#   * Real-time delivery — private threads are pushed to the browser over a
#     single ``/ws/messages`` socket (see ``routers/messaging.py``), so a reply
#     lands instantly for whichever participant is online.
#
# As with every community surface, a block list only ever exposes a peer's
# pseudonymous ``display_handle`` / ``avatar_color`` — never a real name, email,
# MRN or internal ``patient_id``.
# --------------------------------------------------------------------------- #
class PeerBlock(Base):
    """A patient's block of another community peer (enforced mutually)."""

    __tablename__ = "peer_blocks"
    __table_args__ = (
        UniqueConstraint(
            "blocker_patient_id", "blocked_patient_id", name="uq_peer_block"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    # The patient who created the block.
    blocker_patient_id = Column(
        Integer, ForeignKey("patients.id"), nullable=False, index=True
    )
    # The peer who is blocked from contacting the blocker.
    blocked_patient_id = Column(
        Integer, ForeignKey("patients.id"), nullable=False, index=True
    )
    reason = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    blocker = relationship("Patient", foreign_keys=[blocker_patient_id])
    blocked = relationship("Patient", foreign_keys=[blocked_patient_id])

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<PeerBlock id={self.id} blocker={self.blocker_patient_id} "
            f"blocked={self.blocked_patient_id}>"
        )



# --------------------------------------------------------------------------- #
# Security & Compliance: audit trail
#
# Every sensitive action (viewing a chart, releasing a lab, toggling clinical
# confidentiality, moderating community content, exporting FHIR) is recorded as
# an immutable ``AuditLog`` row. Staff can review the whole trail; a patient can
# see "Who Accessed My Chart" for their own record only.
# --------------------------------------------------------------------------- #
class AuditLog(Base):
    """An immutable record of one sensitive action in the EMR."""

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    # Who performed the action (a user, almost always staff). Nullable so a
    # system / public event (e.g. a self-service sign-up) still has a home.
    actor_id = Column(
        Integer, ForeignKey("users.id"), nullable=True, index=True
    )
    # Denormalised actor identity so the log survives account deletion / renaming.
    actor_name = Column(String, nullable=True)
    actor_role = Column(String, nullable=True, index=True)
    # The action code (e.g. ``USER_APPROVED``, ``PATIENT_UPDATED``).
    action = Column(String, nullable=False, index=True)
    # The affected resource, e.g. ``user`` / ``patient`` / ``encounter``.
    resource_type = Column(String, nullable=True)
    resource_id = Column(String, nullable=True)
    # The chart the action touched (drives the patient "Who Accessed My Chart" view).
    patient_id = Column(
        Integer, ForeignKey("patients.id"), nullable=True, index=True
    )
    ip_address = Column(String, nullable=True)
    # Free-form structured context (never PHI-bearing by convention).
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)

    # Backwards-compatible aliases: the spec-named columns above are canonical,
    # the original names are retained as ORM synonyms so existing callers and
    # serialisers keep working unchanged.
    actor_user_id = synonym("actor_id")
    target_type = synonym("resource_type")
    target_id = synonym("resource_id")

    actor = relationship("User", foreign_keys=[actor_id])
    patient = relationship("Patient")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<AuditLog id={self.id} action={self.action!r} "
            f"actor={self.actor_name!r} patient_id={self.patient_id}>"
        )
