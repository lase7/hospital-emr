"""Clinical worklist route — an acuity-sorted early-warning view.

The worklist answers a single clinical question: *given the latest vitals on
file, which patients need attention first?* It rolls every patient's most
recent vitals reading up into one row, scores it with NEWS2 (see
``news2.py``) and orders the result most-acute first, so a clinician can see
who is deteriorating before opening any individual chart.

Read-only and clinical-role only (super admin / admin / doctor / nurse); a
patient, or a non-clinical role such as pharmacist or storekeeper, receives a
``403``.
"""
from typing import Dict, List, Tuple

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

import schemas
from auth import CLINICAL_ROLES, require_roles
from database import get_db
from models import Encounter, Patient, User, Vitals
from news2 import RISK_ORDER

router = APIRouter(prefix="/worklist", tags=["worklist"])

_READ = require_roles(*CLINICAL_ROLES)


def _latest_readings(db: Session) -> List[Tuple[Vitals, Encounter, Patient]]:
    """The most recent vitals reading per patient (newest first).

    Rows are fetched newest-first, so the first time a patient is seen is their
    latest reading across every encounter.
    """
    rows = (
        db.query(Vitals, Encounter, Patient)
        .join(Encounter, Vitals.encounter_id == Encounter.id)
        .join(Patient, Encounter.patient_id == Patient.id)
        .order_by(Vitals.recorded_at.desc(), Vitals.id.desc())
        .all()
    )
    seen = set()
    latest: List[Tuple[Vitals, Encounter, Patient]] = []
    for vitals, encounter, patient in rows:
        if patient.id in seen:
            continue
        seen.add(patient.id)
        latest.append((vitals, encounter, patient))
    return latest


def _to_item(
    vitals: Vitals, encounter: Encounter, patient: Patient
) -> schemas.ClinicalWorklistItemOut:
    news2 = vitals.news2
    return schemas.ClinicalWorklistItemOut(
        patient_id=patient.id,
        patient_name=f"{patient.first_name} {patient.last_name}",
        patient_mrn=patient.mrn,
        encounter_id=encounter.id,
        encounter_status=encounter.status,
        doctor_id=encounter.doctor_id,
        recorded_at=vitals.recorded_at,
        bp_systolic=vitals.bp_systolic,
        bp_diastolic=vitals.bp_diastolic,
        heart_rate=vitals.heart_rate,
        temp_c=vitals.temp_c,
        spo2=vitals.spo2,
        respiratory_rate=vitals.respiratory_rate,
        on_supplemental_oxygen=vitals.on_supplemental_oxygen,
        consciousness=vitals.consciousness,
        news2=schemas.News2Out.model_validate(news2),
        flags=[schemas.VitalFlag(**flag) for flag in vitals.flags],
        escalation=news2["escalation"],
    )


@router.get("/", response_model=List[schemas.ClinicalWorklistItemOut])
def clinical_worklist(
    only_escalations: bool = Query(
        False, description="Return only patients whose NEWS2 warrants escalation"
    ),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """One row per patient, ranked by NEWS2 acuity (most critical first)."""
    items = [_to_item(*triple) for triple in _latest_readings(db)]
    items.sort(
        key=lambda item: (
            RISK_ORDER.get(item.news2.risk, 0),
            item.news2.score,
            item.recorded_at,
        ),
        reverse=True,
    )
    if only_escalations:
        items = [item for item in items if item.escalation]
    return items[:limit]


@router.get("/summary", response_model=schemas.WorklistSummaryOut)
def worklist_summary(
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """Header counts for the worklist: total patients and a per-band breakdown."""
    items = [_to_item(*triple) for triple in _latest_readings(db)]
    by_risk: Dict[str, int] = {band: 0 for band in RISK_ORDER}
    for item in items:
        by_risk[item.news2.risk] = by_risk.get(item.news2.risk, 0) + 1
    return schemas.WorklistSummaryOut(
        total=len(items),
        escalations=sum(1 for item in items if item.escalation),
        by_risk=by_risk,
    )
