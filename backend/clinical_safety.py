"""Clinical decision-support helpers (pure, framework & database free).

Two pieces of clinical decision support live here so they can be unit tested
in isolation and reused by the ORM / routers:

* ``evaluate_vitals`` derives colour-coded *flags* (``warning`` / ``critical``)
  from a vitals reading, with a ``metric`` key the UI groups on
  (``blood_pressure``, ``heart_rate``, ``temperature``, ``spo2``).
* ``check_allergy_conflict`` detects an allergy risk when a medication is
  prescribed, including simple cross-reactivity within common drug classes
  (e.g. a *Penicillin* allergy vs. *Amoxicillin*).

Nothing in this module touches SQLAlchemy or FastAPI, which keeps the clinical
rules easy to reason about and test.
"""
import re
from typing import Any, Dict, List, Mapping, Optional

WARNING = "warning"
CRITICAL = "critical"

METRIC_BLOOD_PRESSURE = "blood_pressure"
METRIC_HEART_RATE = "heart_rate"
METRIC_TEMPERATURE = "temperature"
METRIC_SPO2 = "spo2"


# --------------------------------------------------------------------------- #
# Vitals evaluation
# --------------------------------------------------------------------------- #
def _read(vital: Any, field: str) -> Any:
    """Read a field from either an ORM object or a plain mapping."""
    if isinstance(vital, Mapping):
        return vital.get(field)
    return getattr(vital, field, None)


def _flag(metric, field, label, severity, value, message):
    return {
        "metric": metric,
        "field": field,
        "label": label,
        "severity": severity,
        "value": float(value),
        "message": message,
    }


def _evaluate_systolic(value):
    if value is None:
        return None
    if value >= 180:
        return _flag(
            METRIC_BLOOD_PRESSURE, "bp_systolic", "Systolic BP", CRITICAL, value,
            f"Systolic blood pressure {value} mmHg is severely elevated "
            "(hypertensive crisis range).",
        )
    if value >= 140:
        return _flag(
            METRIC_BLOOD_PRESSURE, "bp_systolic", "Systolic BP", WARNING, value,
            f"Systolic blood pressure {value} mmHg is above the normal range "
            "(>= 140 mmHg).",
        )
    if value < 80:
        return _flag(
            METRIC_BLOOD_PRESSURE, "bp_systolic", "Systolic BP", CRITICAL, value,
            f"Systolic blood pressure {value} mmHg is critically low.",
        )
    if value < 90:
        return _flag(
            METRIC_BLOOD_PRESSURE, "bp_systolic", "Systolic BP", WARNING, value,
            f"Systolic blood pressure {value} mmHg is below the normal range "
            "(< 90 mmHg).",
        )
    return None


def _evaluate_diastolic(value):
    if value is None:
        return None
    if value >= 120:
        return _flag(
            METRIC_BLOOD_PRESSURE, "bp_diastolic", "Diastolic BP", CRITICAL, value,
            f"Diastolic blood pressure {value} mmHg is severely elevated "
            "(hypertensive crisis range).",
        )
    if value >= 90:
        return _flag(
            METRIC_BLOOD_PRESSURE, "bp_diastolic", "Diastolic BP", WARNING, value,
            f"Diastolic blood pressure {value} mmHg is above the normal range "
            "(>= 90 mmHg).",
        )
    if value < 50:
        return _flag(
            METRIC_BLOOD_PRESSURE, "bp_diastolic", "Diastolic BP", CRITICAL, value,
            f"Diastolic blood pressure {value} mmHg is critically low.",
        )
    if value < 60:
        return _flag(
            METRIC_BLOOD_PRESSURE, "bp_diastolic", "Diastolic BP", WARNING, value,
            f"Diastolic blood pressure {value} mmHg is below the normal range "
            "(< 60 mmHg).",
        )
    return None


def _evaluate_heart_rate(value):
    if value is None:
        return None
    if value > 130 or value < 40:
        return _flag(
            METRIC_HEART_RATE, "heart_rate", "Heart rate", CRITICAL, value,
            f"Heart rate {value} bpm is critically outside the normal range "
            "(40-130 bpm).",
        )
    if value > 100:
        return _flag(
            METRIC_HEART_RATE, "heart_rate", "Heart rate", WARNING, value,
            f"Heart rate {value} bpm is elevated (tachycardia, > 100 bpm).",
        )
    if value < 60:
        return _flag(
            METRIC_HEART_RATE, "heart_rate", "Heart rate", WARNING, value,
            f"Heart rate {value} bpm is low (bradycardia, < 60 bpm).",
        )
    return None


def _evaluate_temperature(value):
    if value is None:
        return None
    if value >= 39.5 or value < 35.0:
        return _flag(
            METRIC_TEMPERATURE, "temp_c", "Temperature", CRITICAL, value,
            f"Temperature {value} C is critically abnormal (high-grade fever or "
            "hypothermia).",
        )
    if value >= 38.0:
        return _flag(
            METRIC_TEMPERATURE, "temp_c", "Temperature", WARNING, value,
            f"Temperature {value} C indicates a fever (>= 38.0 C).",
        )
    if value < 36.0:
        return _flag(
            METRIC_TEMPERATURE, "temp_c", "Temperature", WARNING, value,
            f"Temperature {value} C is low (< 36.0 C).",
        )
    return None


def _evaluate_spo2(value):
    if value is None:
        return None
    if value < 90:
        return _flag(
            METRIC_SPO2, "spo2", "SpO2", CRITICAL, value,
            f"Oxygen saturation {value} % is critically low (< 90 %).",
        )
    if value < 95:
        return _flag(
            METRIC_SPO2, "spo2", "SpO2", WARNING, value,
            f"Oxygen saturation {value} % is below the normal range (< 95 %).",
        )
    return None


def evaluate_vitals(vital) -> List[Dict[str, Any]]:
    """Return the list of clinical-safety flags for a vitals reading.

    ``vital`` may be an ORM ``Vitals`` instance or a mapping with the same
    field names. Missing (``None``) measurements are simply ignored.
    """
    flags: List[Dict[str, Any]] = []
    for result in (
        _evaluate_systolic(_read(vital, "bp_systolic")),
        _evaluate_diastolic(_read(vital, "bp_diastolic")),
        _evaluate_heart_rate(_read(vital, "heart_rate")),
        _evaluate_temperature(_read(vital, "temp_c")),
        _evaluate_spo2(_read(vital, "spo2")),
    ):
        if result is not None:
            flags.append(result)
    return flags


def vital_severity(vital) -> Optional[str]:
    """Highest severity across a reading's flags (``None`` when all normal)."""
    flags = evaluate_vitals(vital)
    if not flags:
        return None
    if any(flag["severity"] == CRITICAL for flag in flags):
        return CRITICAL
    return WARNING


# --------------------------------------------------------------------------- #
# Allergy cross-reactivity
# --------------------------------------------------------------------------- #
# class key -> (display label, lowercase tokens that imply membership)
ALLERGY_CLASSES = {
    "penicillin": (
        "Penicillin",
        (
            "penicillin", "penicillins", "amoxicillin", "ampicillin", "amoxil",
            "augmentin", "piperacillin", "ticarcillin", "dicloxacillin",
        ),
    ),
    "cephalosporin": (
        "Cephalosporin",
        ("cephalosporin", "cephalexin", "cefazolin", "ceftriaxone", "cefuroxime", "cefixime"),
    ),
    "sulfa": (
        "Sulfa",
        (
            "sulfa", "sulfonamide", "sulfonamides", "sulfamethoxazole",
            "sulfasalazine", "sulfadiazine", "bactrim", "septra", "cotrimoxazole",
        ),
    ),
    "nsaid": (
        "NSAID",
        (
            "nsaid", "nsaids", "ibuprofen", "aspirin", "naproxen", "diclofenac",
            "celecoxib", "indomethacin", "ketorolac", "piroxicam", "motrin", "advil",
        ),
    ),
    "macrolide": (
        "Macrolide",
        ("macrolide", "erythromycin", "azithromycin", "clarithromycin"),
    ),
    "opioid": (
        "Opioid",
        ("opioid", "codeine", "morphine", "tramadol", "oxycodone", "hydrocodone"),
    ),
}

# Allergies that represent *no* allergy and must never trigger a conflict.
_NEGATIONS = {
    "", "none", "none known", "no", "n/a", "na", "n/k", "nk", "nil",
    "no known allergies", "unknown", "no allergies",
}


def _classes_for(term: str) -> set:
    text = term.lower()
    found = set()
    for class_key, (_label, tokens) in ALLERGY_CLASSES.items():
        if any(token in text for token in tokens):
            found.add(class_key)
    return found


def _iter_allergy_terms(allergies):
    if not allergies:
        return
    for chunk in re.split(r"[,;/|]+", allergies):
        term = chunk.strip()
        if not term:
            continue
        if term.lower().strip(" .") in _NEGATIONS:
            continue
        yield term


def _conflict(allergy: str, medication: str, matched_on: str):
    return {
        "allergy": allergy,
        "medication": medication,
        "matched_on": matched_on,
        "severity": CRITICAL,
        "message": (
            f"Allergy conflict: the patient is allergic to {allergy}. "
            f"{medication} may cross-react ({matched_on})."
        ),
    }


def check_allergy_conflict(patient_allergies, medication_name):
    """Return a structured conflict when a medication clashes with an allergy.

    Returns ``None`` when there is no conflict (or no recorded allergies).
    Matching is case-insensitive and understands a handful of common drug
    classes so that e.g. ``Penicillin`` flags ``Amoxicillin``.
    """
    medication = (medication_name or "").strip()
    if not medication:
        return None

    med_lower = medication.lower()
    med_classes = _classes_for(med_lower)

    for allergy in _iter_allergy_terms(patient_allergies):
        allergy_lower = allergy.lower()

        # Direct drug-name match, in either direction.
        if allergy_lower in med_lower or med_lower in allergy_lower:
            return _conflict(allergy, medication, f'direct match on "{allergy}"')

        shared = med_classes & _classes_for(allergy)
        if shared:
            class_key = sorted(shared)[0]
            label = ALLERGY_CLASSES[class_key][0]
            return _conflict(
                allergy, medication, f"cross-reactivity within the {label} class"
            )

    return None
