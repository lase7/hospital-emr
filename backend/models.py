"""SQLAlchemy ORM models for the Hospital EMR."""
from datetime import datetime, timezone

from sqlalchemy import (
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
    # role in {"admin", "doctor", "nurse"}
    role = Column(String, nullable=False, default="doctor")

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

    encounters = relationship(
        "Encounter",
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


class Prescription(Base):
    __tablename__ = "prescriptions"

    id = Column(Integer, primary_key=True, index=True)
    encounter_id = Column(Integer, ForeignKey("encounters.id"), nullable=False, index=True)
    medication_name = Column(String, nullable=False)
    dosage = Column(String, nullable=True)
    frequency = Column(String, nullable=True)
    duration_days = Column(Integer, nullable=True)

    encounter = relationship("Encounter", back_populates="prescriptions")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Prescription id={self.id} medication={self.medication_name!r}>"
