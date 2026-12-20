"""NEWS2 (National Early Warning Score 2) clinical decision support.

Pure, framework- and database-free (mirroring :mod:`clinical_safety`) so the
scoring rules can be unit-tested in isolation and reused by the ORM, the
routers and the patient-chart UI.

NEWS2 aggregates seven physiological parameters into a single 0-20 score and
maps that to a clinical-risk band with a recommended escalation response:

    ====================  =============  ==================================
    Aggregate / trigger   Risk band      Recommended response
    ====================  =============  ==================================
    score 0-4             ``low``        routine ward monitoring
    any single param = 3  ``low_medium`` urgent review by a ward clinician
    5-6 (or above)        ``medium``     key threshold -> urgent response
    7+                    ``high``       emergency -> critical-care team
    ====================  =============  ==================================

The scored parameters line up with the fields captured on
:class:`~models.Vitals`. Two NEWS2 parameters -- respiration rate and
consciousness (ACVPU) -- were added to the vitals model alongside this module.
When a reading is missing any parameter the score is computed from the
measurements that *are* present and the result is flagged ``partial`` so a
caller never mistakes an incomplete reading for a reassuring one.
"""
from typing import Any, Callable, Dict, List, Mapping, Optional

# --- Risk bands (kept in sync with the frontend labels) -------------------- #
RISK_LOW = "low"
RISK_LOW_MEDIUM = "low_medium"
RISK_MEDIUM = "medium"
RISK_HIGH = "high"

#: Ascending clinical acuity, used to sort worklists (highest risk first).
RISK_ORDER = {
    RISK_LOW: 0,
    RISK_LOW_MEDIUM: 1,
    RISK_MEDIUM: 2,
    RISK_HIGH: 3,
}

RISK_LABELS = {
    RISK_LOW: "Low",
    RISK_LOW_MEDIUM: "Low-Medium",
    RISK_MEDIUM: "Medium",
    RISK_HIGH: "High",
}

#: The recommended monitoring/escalation response for each band.
RISK_RESPONSES = {
    RISK_LOW: "Routine ward monitoring.",
    RISK_LOW_MEDIUM: "Urgent review by a ward clinician.",
    RISK_MEDIUM: "Key threshold - urgent response by the clinical team.",
    RISK_HIGH: "Emergency assessment by the critical-care team.",
}

#: A single parameter scoring the maximum (3) forces at least a low-medium
#: escalation even when the aggregate score is otherwise reassuring.
MAX_SINGLE_PARAMETER = 3


# --------------------------------------------------------------------------- #
# Parameter scorers (official NEWS2 chart)
#
# Each scorer returns the points for a value, or ``None`` when the parameter was
# not measured (so it is excluded from the aggregate rather than silently scored
# as normal).
# --------------------------------------------------------------------------- #
def _score_respiratory_rate(value) -> Optional[int]:
    if value is None:
        return None
    if value <= 8:
        return 3
    if value <= 11:
        return 1
    if value <= 20:
        return 0
    if value <= 24:
        return 2
    return 3


def _score_spo2(value) -> Optional[int]:
    if value is None:
        return None
    if value <= 91:
        return 3
    if value <= 93:
        return 2
    if value <= 95:
        return 1
    return 0


def _score_oxygen(value) -> Optional[int]:
    """Air scores 0; any supplemental oxygen scores 2."""
    if value is None:
        return 0
    return 2 if value else 0


def _score_systolic(value) -> Optional[int]:
    if value is None:
        return None
    if value <= 90:
        return 3
    if value <= 100:
        return 2
    if value <= 110:
        return 1
    if value <= 219:
        return 0
    return 3


def _score_pulse(value) -> Optional[int]:
    if value is None:
        return None
    if value <= 40:
        return 3
    if value <= 50:
        return 1
    if value <= 90:
        return 0
    if value <= 110:
        return 1
    if value <= 130:
        return 2
    return 3


def _score_consciousness(value) -> Optional[int]:
    """ACVPU: ``alert`` (or unrecorded) scores 0, any new confusion/CVPU scores 3."""
    if value is None:
        return 0
    return 0 if str(value).strip().lower() == "alert" else 3


def _score_temperature(value) -> Optional[int]:
    if value is None:
        return None
    if value <= 35.0:
        return 3
    if value <= 36.0:
        return 1
    if value <= 38.0:
        return 0
    if value <= 39.0:
        return 1
    return 2


class _Parameter:
    """One NEWS2 parameter: its field name on ``Vitals`` + how it is scored."""

    __slots__ = ("key", "label", "field", "scorer")

    def __init__(self, key: str, label: str, field: str, scorer: Callable):
        self.key = key
        self.label = label
        self.field = field
        self.scorer = scorer


#: The seven NEWS2 parameters, in the order they appear on the official chart.
#: NOTE: SpO2 uses Scale 1 (the default). A service running Scale 2 for
#: hypercapnic patients would target 88-92% instead.
PARAMETERS: List[_Parameter] = [
    _Parameter(
        "respiratory_rate", "Respiration rate", "respiratory_rate",
        _score_respiratory_rate,
    ),
    _Parameter("spo2", "SpO2", "spo2", _score_spo2),
    _Parameter(
        "on_supplemental_oxygen", "Air / oxygen", "on_supplemental_oxygen",
        _score_oxygen,
    ),
    _Parameter("bp_systolic", "Systolic BP", "bp_systolic", _score_systolic),
    _Parameter("heart_rate", "Pulse", "heart_rate", _score_pulse),
    _Parameter("consciousness", "Consciousness", "consciousness", _score_consciousness),
    _Parameter("temp_c", "Temperature", "temp_c", _score_temperature),
]


def _read(vital: Any, field: str) -> Any:
    """Read a field from either an ORM object or a plain mapping."""
    if isinstance(vital, Mapping):
        return vital.get(field)
    return getattr(vital, field, None)


def _risk_band(total: int, max_single: int) -> str:
    """Map an aggregate score + worst single parameter to a NEWS2 risk band."""
    if total >= 7:
        return RISK_HIGH
    if total >= 5:
        return RISK_MEDIUM
    if max_single >= MAX_SINGLE_PARAMETER:
        return RISK_LOW_MEDIUM
    return RISK_LOW


def evaluate_news2(vital) -> Dict[str, Any]:
    """Return the full NEWS2 breakdown for a vitals reading.

    ``vital`` may be an ORM :class:`~models.Vitals` instance or a mapping with
    the same field names. The result is a JSON-ready dict::

        {
          "score": 7, "risk": "high", "risk_label": "High",
          "response": "Emergency assessment by the critical-care team.",
          "max_single": 3, "partial": False, "unscored": [],
          "parameters": [{"key": ..., "label": ..., "value": ..., "score": ...}, ...],
        }
    """
    parameters: List[Dict[str, Any]] = []
    unscored: List[str] = []

    for spec in PARAMETERS:
        value = _read(vital, spec.field)
        score = spec.scorer(value)
        if score is None:
            unscored.append(spec.key)
            continue
        parameters.append(
            {"key": spec.key, "label": spec.label, "value": value, "score": score}
        )

    total = sum(parameter["score"] for parameter in parameters)
    max_single = max((parameter["score"] for parameter in parameters), default=0)
    risk = _risk_band(total, max_single)

    return {
        "score": total,
        "risk": risk,
        "risk_label": RISK_LABELS[risk],
        "response": RISK_RESPONSES[risk],
        "escalation": risk in (RISK_LOW_MEDIUM, RISK_MEDIUM, RISK_HIGH),
        "max_single": max_single,
        "partial": bool(unscored),
        "unscored": unscored,
        "parameters": parameters,
    }


def news2_score(vital) -> int:
    """Just the aggregate NEWS2 score (0-20, or less for a partial reading)."""
    return evaluate_news2(vital)["score"]


def news2_risk(vital) -> str:
    """Just the NEWS2 risk band for a reading."""
    return evaluate_news2(vital)["risk"]


def is_escalation(risk: Optional[str]) -> bool:
    """True when a risk band warrants more than routine monitoring."""
    return risk in (RISK_LOW_MEDIUM, RISK_MEDIUM, RISK_HIGH)
