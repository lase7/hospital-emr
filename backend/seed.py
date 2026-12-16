"""Seed the Hospital EMR database with demo users, patients, encounters, vitals.

Run from the ``backend/`` directory:

    python seed.py            # seed only if the DB looks empty
    python seed.py --force    # wipe existing data first, then seed

Default logins created:
    doctor@hospital.local / password123   (role: doctor)
    admin@hospital.local  / password123   (role: admin)
    nurse@hospital.local  / password123   (role: nurse)
"""
import argparse
from datetime import date, timedelta

from auth import hash_password
from database import Base, SessionLocal, engine
from models import Encounter, Patient, Prescription, User, Vitals, utcnow

DOCTOR_EMAIL = "doctor@hospital.local"
DEFAULT_PASSWORD = "password123"


def _wipe(db) -> None:
    for model in (Vitals, Prescription, Encounter, Patient, User):
        db.query(model).delete()
    db.commit()


def seed(force: bool = False) -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        already_seeded = db.query(User).count() > 0 or db.query(Patient).count() > 0
        if already_seeded and not force:
            print("Database already contains data. Re-run with --force to reseed.")
            return
        if force:
            _wipe(db)

        # ------------------------------------------------------------------ #
        # Users
        # ------------------------------------------------------------------ #
        doctor = User(
            full_name="Dr. Evelyn Stone",
            email=DOCTOR_EMAIL,
            hashed_password=hash_password(DEFAULT_PASSWORD),
            role="doctor",
        )
        admin = User(
            full_name="Alan Reyes",
            email="admin@hospital.local",
            hashed_password=hash_password(DEFAULT_PASSWORD),
            role="admin",
        )
        nurse = User(
            full_name="Nina Patel",
            email="nurse@hospital.local",
            hashed_password=hash_password(DEFAULT_PASSWORD),
            role="nurse",
        )
        db.add_all([doctor, admin, nurse])
        db.commit()
        db.refresh(doctor)

        # ------------------------------------------------------------------ #
        # Patients
        # ------------------------------------------------------------------ #
        patients_data = [
            dict(
                mrn="MRN-100001",
                first_name="James",
                last_name="Carter",
                dob=date(1958, 3, 12),
                gender="male",
                phone="+1-202-555-0143",
                blood_group="O+",
                allergies="Penicillin",
            ),
            dict(
                mrn="MRN-100002",
                first_name="Maria",
                last_name="Gonzalez",
                dob=date(1979, 7, 30),
                gender="female",
                phone="+1-202-555-0187",
                blood_group="A+",
                allergies="None known",
            ),
            dict(
                mrn="MRN-100003",
                first_name="Aisha",
                last_name="Khan",
                dob=date(1992, 11, 5),
                gender="female",
                phone="+1-202-555-0110",
                blood_group="B-",
                allergies="Sulfa drugs",
            ),
            dict(
                mrn="MRN-100004",
                first_name="Thomas",
                last_name="Nguyen",
                dob=date(1965, 1, 22),
                gender="male",
                phone="+1-202-555-0164",
                blood_group="AB+",
                allergies="Latex",
            ),
            dict(
                mrn="MRN-100005",
                first_name="Sofia",
                last_name="Rossi",
                dob=date(2001, 9, 18),
                gender="female",
                phone="+1-202-555-0199",
                blood_group="O-",
                allergies="Aspirin",
            ),
        ]
        patients = [Patient(**data) for data in patients_data]
        db.add_all(patients)
        db.commit()
        for patient in patients:
            db.refresh(patient)

        # ------------------------------------------------------------------ #
        # Encounters + vitals + prescriptions
        # ------------------------------------------------------------------ #
        now = utcnow()

        encounters_spec = [
            # (patient, days_ago, chief_complaint, diagnosis, status, vitals, rxs)
            (
                patients[0],
                0,
                "Chest tightness on exertion",
                "Stable angina",
                "open",
                dict(bp_systolic=148, bp_diastolic=92, heart_rate=88, temp_c=36.8, spo2=97),
                [
                    ("Atorvastatin", "20 mg", "once daily", 30),
                    ("Aspirin", "81 mg", "once daily", 30),
                ],
            ),
            (
                patients[1],
                2,
                "Persistent cough and fever",
                "Community-acquired pneumonia",
                "closed",
                dict(bp_systolic=118, bp_diastolic=76, heart_rate=96, temp_c=38.6, spo2=94),
                [
                    ("Amoxicillin", "500 mg", "three times daily", 7),
                    ("Paracetamol", "1 g", "as needed", 5),
                ],
            ),
            (
                patients[2],
                5,
                "Recurrent headaches",
                "Migraine without aura",
                "open",
                dict(bp_systolic=124, bp_diastolic=80, heart_rate=72, temp_c=36.6, spo2=99),
                [("Sumatriptan", "50 mg", "as needed", 10)],
            ),
            (
                patients[3],
                9,
                "Routine diabetes review",
                "Type 2 diabetes mellitus",
                "closed",
                dict(bp_systolic=138, bp_diastolic=84, heart_rate=78, temp_c=36.7, spo2=98),
                [
                    ("Metformin", "1000 mg", "twice daily", 90),
                    ("Lisinopril", "10 mg", "once daily", 90),
                ],
            ),
            (
                patients[4],
                1,
                "Sore throat and fatigue",
                "Acute viral pharyngitis",
                "open",
                dict(bp_systolic=112, bp_diastolic=70, heart_rate=84, temp_c=37.9, spo2=98),
                [("Ibuprofen", "400 mg", "three times daily", 3)],
            ),
        ]

        for patient, days_ago, complaint, diagnosis, enc_status, vitals_data, rxs in encounters_spec:
            visit_date = now - timedelta(days=days_ago)
            encounter = Encounter(
                patient_id=patient.id,
                doctor_id=doctor.id,
                visit_date=visit_date,
                chief_complaint=complaint,
                diagnosis=diagnosis,
                notes=f"Seen by Dr. Evelyn Stone. Follow-up as needed. ({diagnosis})",
                status=enc_status,
            )
            db.add(encounter)
            db.commit()
            db.refresh(encounter)

            db.add(
                Vitals(
                    encounter_id=encounter.id,
                    recorded_at=visit_date + timedelta(minutes=15),
                    **vitals_data,
                )
            )
            for med, dosage, frequency, days in rxs:
                db.add(
                    Prescription(
                        encounter_id=encounter.id,
                        medication_name=med,
                        dosage=dosage,
                        frequency=frequency,
                        duration_days=days,
                    )
                )
            db.commit()

        print("Seed complete.")
        print(f"  Users:        3  (doctor: {DOCTOR_EMAIL} / {DEFAULT_PASSWORD})")
        print(f"  Patients:     {len(patients)}")
        print(f"  Encounters:   {len(encounters_spec)}")
        print("  Vitals & prescriptions attached to each encounter.")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed the Hospital EMR database.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Delete existing data before seeding.",
    )
    args = parser.parse_args()
    seed(force=args.force)
