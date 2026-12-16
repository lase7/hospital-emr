"""SQLAlchemy ORM models for the Hospital EMR (Phase 3)."""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from database import Base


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

    encounters = relationship("Encounter", back_populates="doctor")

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

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Patient id={self.id} mrn={self.mrn!r} name={self.first_name} {self.last_name}>"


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
    recorded_at = Column(DateTime, default=utcnow, nullable=False)

    encounter = relationship("Encounter", back_populates="vitals")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Vitals id={self.id} encounter_id={self.encounter_id}>"


class InventoryItem(Base):
    """Pharmacy / store stock keeping unit."""

    __tablename__ = "inventory_items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    sku = Column(String, unique=True, index=True, nullable=False)
    category = Column(String, nullable=True)
    quantity_in_stock = Column(Integer, nullable=False, default=0)
    reorder_level = Column(Integer, nullable=False, default=0)
    unit_price = Column(Float, nullable=True)

    @property
    def is_low_stock(self) -> bool:
        """True when stock has reached or fallen below the reorder level."""
        return (self.quantity_in_stock or 0) <= (self.reorder_level or 0)

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<InventoryItem id={self.id} sku={self.sku!r} qty={self.quantity_in_stock}>"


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
    dispensed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    dispensed_at = Column(DateTime, nullable=True)

    encounter = relationship("Encounter", back_populates="prescriptions")
    inventory_item = relationship("InventoryItem")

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
