"""FHIR R4 export for the Hospital EMR.

Maps a patient's chart to a FHIR R4 ``Bundle`` (``type = "collection"``) made of
``Patient``, ``Encounter`` and ``Observation`` resources. It is intentionally
dependency-free: plain dicts are assembled and FastAPI serialises them to JSON.

Two entrypoints share the same builder:

* staff (``GET /patients/{id}/fhir``) get the **full** chart — confidential notes
  and unreleased results included; and
* the patient portal (``GET /portal/fhir``) gets a **strictly filtered** view:
  confidential encounters are dropped and only released lab results appear.

Only standard, stable FHIR R4 fields are emitted so the bundle validates against
the base specification without custom profiles (except one documented extension
that carries the free-text encounter note, which FHIR does not model directly).
"""
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from models import Encounter, LabOrder, Patient, Vitals

NOTE_EXTENSION_URL = "http://emr.local/fhir/StructureDefinition/encounter-note"

# Our three-valued gender maps cleanly onto FHIR's administrative gender.
_GENDER_MAP = {"male": "male", "female": "female", "other": "other"}


def _iso_date(value: Optional[date]) -> Optional[str]:
    return value.isoformat() if value is not None else None


def _iso_datetime(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    # FHIR expects an ISO-8601 instant; naive UTC is emitted with a trailing Z.
    return value.isoformat(timespec="seconds")


def _patient_resource(patient: Patient) -> Dict[str, Any]:
    resource: Dict[str, Any] = {
        "resourceType": "Patient",
        "id": str(patient.id),
        "identifier": [
            {
                "system": "urn:emr:mrn",
                "value": patient.mrn,
            }
        ],
        "name": [
            {
                "use": "official",
                "family": patient.last_name,
                "given": [patient.first_name],
            }
        ],
        "gender": _GENDER_MAP.get(patient.gender, "unknown"),
        "birthDate": _iso_date(patient.dob),
    }
    if patient.phone:
        resource["telecom"] = [
            {"system": "phone", "value": patient.phone, "use": "home"}
        ]
    if patient.allergies and patient.allergies.strip().lower() not in {
        "",
        "none known",
        "none",
    }:
        # Surface allergies as a FHIR AllergyIntolerance-adjacent text note.
        resource["text"] = {
            "status": "generated",
            "div": f"<div xmlns=\"http://www.w3.org/1999/xhtml\">Allergies: {patient.allergies}</div>",
        }
    return resource


def _encounter_resource(encounter: Encounter, patient: Patient) -> Dict[str, Any]:
    resource: Dict[str, Any] = {
        "resourceType": "Encounter",
        "id": str(encounter.id),
        "status": "finished" if encounter.status == "closed" else "in-progress",
        "class": {
            "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
            "code": "AMB",
            "display": "ambulatory",
        },
        "subject": {"reference": f"Patient/{patient.id}"},
        "period": {"start": _iso_datetime(encounter.visit_date)},
    }
    if encounter.chief_complaint:
        resource["reasonCode"] = [{"text": encounter.chief_complaint}]
    if encounter.diagnosis:
        resource["diagnosis"] = [
            {
                "condition": {"display": encounter.diagnosis},
                "rank": 1,
            }
        ]
    if encounter.notes:
        resource["extension"] = [
            {"url": NOTE_EXTENSION_URL, "valueString": encounter.notes}
        ]
    return resource


def _vitals_observation(vital: Vitals, patient: Patient) -> Dict[str, Any]:
    """A panel Observation summarising one vitals reading as components."""
    components: List[Dict[str, Any]] = []
    if vital.bp_systolic is not None and vital.bp_diastolic is not None:
        components.append(
            {
                "code": {"text": "Blood pressure"},
                "valueQuantity": {
                    "value": f"{vital.bp_systolic}/{vital.bp_diastolic}",
                    "unit": "mmHg",
                },
            }
        )
    if vital.heart_rate is not None:
        components.append(
            {
                "code": {"text": "Heart rate"},
                "valueQuantity": {"value": vital.heart_rate, "unit": "beats/min"},
            }
        )
    if vital.temp_c is not None:
        components.append(
            {
                "code": {"text": "Body temperature"},
                "valueQuantity": {"value": vital.temp_c, "unit": "Cel"},
            }
        )
    if vital.spo2 is not None:
        components.append(
            {
                "code": {"text": "Oxygen saturation"},
                "valueQuantity": {"value": vital.spo2, "unit": "%"},
            }
        )
    return {
        "resourceType": "Observation",
        "id": f"vitals-{vital.id}",
        "status": "final",
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                        "code": "vital-signs",
                    }
                ]
            }
        ],
        "code": {"text": "Vital signs panel"},
        "subject": {"reference": f"Patient/{patient.id}"},
        "encounter": {"reference": f"Encounter/{vital.encounter_id}"},
        "effectiveDateTime": _iso_datetime(vital.recorded_at),
        "component": components,
    }


def _lab_observation(lab: LabOrder, patient: Patient) -> Dict[str, Any]:
    resource: Dict[str, Any] = {
        "resourceType": "Observation",
        "id": f"lab-{lab.id}",
        "status": "final" if lab.status == "completed" else "registered",
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                        "code": "laboratory",
                    }
                ]
            }
        ],
        "code": {"text": lab.test_name},
        "subject": {"reference": f"Patient/{patient.id}"},
        "encounter": {"reference": f"Encounter/{lab.encounter_id}"},
        "issued": _iso_datetime(lab.released_to_patient_at or lab.completed_at),
    }
    if lab.result_value is not None:
        resource["valueString"] = lab.result_value
    if lab.reference_range:
        resource["referenceRange"] = [{"text": lab.reference_range}]
    if lab.is_abnormal:
        resource["interpretation"] = [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                        "code": "A",
                        "display": "Abnormal",
                    }
                ]
            }
        ]
    return resource


def build_patient_bundle(
    db: Session,
    patient: Patient,
    *,
    include_confidential: bool = True,
    only_released: bool = False,
) -> Dict[str, Any]:
    """Assemble a FHIR R4 collection Bundle for one patient's chart.

    * ``include_confidential=False`` drops encounters where
      ``is_confidential`` is true (their notes and observations go too).
    * ``only_released=True`` keeps only completed lab results that staff have
      released to the patient (``released_to_patient_at`` set).
    """
    encounters = (
        db.query(Encounter)
        .filter(Encounter.patient_id == patient.id)
        .order_by(Encounter.visit_date.asc(), Encounter.id.asc())
        .all()
    )
    if not include_confidential:
        encounters = [enc for enc in encounters if not enc.is_confidential]

    # Every observation hangs off an included encounter, so excluding the
    # encounter is enough to exclude its vitals and lab results too.
    allowed_encounter_ids = {enc.id for enc in encounters}

    entries: List[Dict[str, Any]] = [
        _entry(_patient_resource(patient)),
    ]
    for encounter in encounters:
        entries.append(_entry(_encounter_resource(encounter, patient)))

    # Vitals for every included encounter.
    if allowed_encounter_ids:
        vitals = (
            db.query(Vitals)
            .filter(Vitals.encounter_id.in_(allowed_encounter_ids))
            .order_by(Vitals.recorded_at.asc(), Vitals.id.asc())
            .all()
        )
    else:
        vitals = []
    for vital in vitals:
        entries.append(_entry(_vitals_observation(vital, patient)))

    # Lab results.
    lab_query = db.query(LabOrder).filter(LabOrder.patient_id == patient.id)
    if only_released:
        lab_query = lab_query.filter(
            LabOrder.released_to_patient_at.isnot(None),
            LabOrder.status == "completed",
        )
    labs = lab_query.order_by(LabOrder.id.asc()).all()
    for lab in labs:
        # Never leak a result attached to an excluded (confidential) encounter.
        if lab.encounter_id not in allowed_encounter_ids:
            continue
        entries.append(_entry(_lab_observation(lab, patient)))

    return {
        "resourceType": "Bundle",
        "type": "collection",
        "timestamp": _iso_datetime(datetime.utcnow()),
        "total": len(entries),
        "entry": entries,
    }


def _entry(resource: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "fullUrl": f"urn:uuid:emr-{resource['resourceType'].lower()}-{resource['id']}",
        "resource": resource,
    }
