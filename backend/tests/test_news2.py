"""Unit tests for the pure NEWS2 helpers in ``news2.py``.

These exercise the scoring rules directly (no database / HTTP involved),
covering every parameter's boundaries and the aggregate-to-risk-band mapping
that the vitals router, models and the doctor worklist rely on.
"""
import pytest

from news2 import (
    MAX_SINGLE_PARAMETER,
    RISK_HIGH,
    RISK_LOW,
    RISK_LOW_MEDIUM,
    RISK_MEDIUM,
    evaluate_news2,
    is_escalation,
    news2_risk,
    news2_score,
)


def _vitals(**overrides):
    """A fully-measured, entirely normal reading (top-level NEWS2 score 0)."""
    base = {
        "respiratory_rate": 16,
        "spo2": 98,
        "on_supplemental_oxygen": False,
        "bp_systolic": 120,
        "heart_rate": 72,
        "consciousness": "alert",
        "temp_c": 36.6,
    }
    base.update(overrides)
    return base


# --------------------------------------------------------------------------- #
# Aggregate score + risk band
# --------------------------------------------------------------------------- #
def test_normal_reading_scores_zero_and_is_low_risk():
    result = evaluate_news2(_vitals())
    assert result["score"] == 0
    assert result["risk"] == RISK_LOW
    assert result["escalation"] is False
    assert result["partial"] is False
    assert result["max_single"] == 0


def test_seven_or_more_is_high_risk():
    # resp 6 -> 3, SpO2 90 -> 3, on oxygen -> 2  ==  8
    result = evaluate_news2(
        _vitals(respiratory_rate=6, spo2=90, on_supplemental_oxygen=True)
    )
    assert result["score"] == 8
    assert result["risk"] == RISK_HIGH
    assert result["escalation"] is True


@pytest.mark.parametrize("total,expected", [(5, RISK_MEDIUM), (6, RISK_MEDIUM)])
def test_five_or_six_is_medium(total, expected):
    # Drive the total with respiration rate (2) + SpO2 (1) + oxygen (2) = 5,
    # then add one more point via temperature for the 6 case.
    overrides = {"respiratory_rate": 22, "spo2": 94, "on_supplemental_oxygen": True}
    if total == 6:
        overrides["temp_c"] = 38.5
    result = evaluate_news2(_vitals(**overrides))
    assert result["score"] == total
    assert result["risk"] == expected


def test_a_single_parameter_of_three_is_low_medium_even_when_total_is_low():
    result = evaluate_news2(_vitals(spo2=90))
    assert result["score"] == 3
    assert result["max_single"] == MAX_SINGLE_PARAMETER
    assert result["risk"] == RISK_LOW_MEDIUM
    assert result["escalation"] is True


def test_missing_parameters_are_flagged_partial():
    result = evaluate_news2({"spo2": 97})
    assert result["partial"] is True
    assert "respiratory_rate" in result["unscored"]
    assert "bp_systolic" in result["unscored"]
    # Oxygen / consciousness default to 0 rather than counting as "missing".
    assert "on_supplemental_oxygen" not in result["unscored"]
    assert "consciousness" not in result["unscored"]


def test_only_supplied_parameters_appear_in_the_breakdown():
    result = evaluate_news2({"respiratory_rate": 10, "spo2": 99})
    keys = {parameter["key"] for parameter in result["parameters"]}
    # Oxygen + consciousness always score (defaulting to 0); only the supplied
    # vitals otherwise appear.
    assert keys == {
        "respiratory_rate",
        "spo2",
        "on_supplemental_oxygen",
        "consciousness",
    }
    assert "bp_systolic" not in keys
    assert "temp_c" not in keys


def test_helpers_mirror_the_full_evaluation():
    reading = _vitals(respiratory_rate=6, spo2=90, on_supplemental_oxygen=True)
    assert news2_score(reading) == 8
    assert news2_risk(reading) == RISK_HIGH


# --------------------------------------------------------------------------- #
# is_escalation
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "risk,expected",
    [
        (RISK_LOW, False),
        (RISK_LOW_MEDIUM, True),
        (RISK_MEDIUM, True),
        (RISK_HIGH, True),
        (None, False),
    ],
)
def test_is_escalation(risk, expected):
    assert is_escalation(risk) is expected


# --------------------------------------------------------------------------- #
# Per-parameter boundaries (official NEWS2 chart)
# --------------------------------------------------------------------------- #
def test_respiratory_rate_boundaries():
    scores = {rate: evaluate_news2(_vitals(respiratory_rate=rate))["parameters"][0]["score"]
              for rate in (8, 9, 11, 12, 20, 21, 24, 25)}
    assert scores == {8: 3, 9: 1, 11: 1, 12: 0, 20: 0, 21: 2, 24: 2, 25: 3}


def test_spo2_boundaries():
    def spo2_score(value):
        result = evaluate_news2(_vitals(spo2=value))
        return next(p["score"] for p in result["parameters"] if p["key"] == "spo2")

    assert {v: spo2_score(v) for v in (91, 92, 93, 94, 95, 96)} == {
        91: 3, 92: 2, 93: 2, 94: 1, 95: 1, 96: 0,
    }


def test_supplemental_oxygen_scores_two():
    on_air = evaluate_news2(_vitals(on_supplemental_oxygen=False))
    on_oxygen = evaluate_news2(_vitals(on_supplemental_oxygen=True))
    assert on_air["score"] == 0
    assert on_oxygen["score"] == 2


def test_systolic_boundaries():
    def sys_score(value):
        result = evaluate_news2(_vitals(bp_systolic=value))
        return next(p["score"] for p in result["parameters"] if p["key"] == "bp_systolic")

    assert {v: sys_score(v) for v in (90, 91, 100, 101, 110, 111, 219, 220)} == {
        90: 3, 91: 2, 100: 2, 101: 1, 110: 1, 111: 0, 219: 0, 220: 3,
    }


def test_pulse_boundaries():
    def pulse_score(value):
        result = evaluate_news2(_vitals(heart_rate=value))
        return next(p["score"] for p in result["parameters"] if p["key"] == "heart_rate")

    assert {v: pulse_score(v) for v in (40, 41, 50, 51, 90, 91, 110, 111, 130, 131)} == {
        40: 3, 41: 1, 50: 1, 51: 0, 90: 0, 91: 1, 110: 1, 111: 2, 130: 2, 131: 3,
    }


def test_temperature_boundaries():
    def temp_score(value):
        result = evaluate_news2(_vitals(temp_c=value))
        return next(p["score"] for p in result["parameters"] if p["key"] == "temp_c")

    assert {v: temp_score(v) for v in (35.0, 35.1, 36.0, 36.1, 38.0, 38.1, 39.0, 39.1)} == {
        35.0: 3, 35.1: 1, 36.0: 1, 36.1: 0, 38.0: 0, 38.1: 1, 39.0: 1, 39.1: 2,
    }


def test_consciousness_scores_zero_only_when_alert():
    def drop(value):
        result = evaluate_news2(_vitals(consciousness=value))
        return next(p["score"] for p in result["parameters"] if p["key"] == "consciousness")

    assert drop("alert") == 0
    assert drop("Alert") == 0
    assert drop(None) == 0
    for level in ("confusion", "voice", "pain", "unresponsive"):
        assert drop(level) == 3
