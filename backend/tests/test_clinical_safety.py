"""Unit tests for the pure clinical-safety helpers.

These exercise ``evaluate_vitals`` and ``check_allergy_conflict`` directly
(no database / HTTP involved), covering the boundary values the routers and
models rely on.
"""
from clinical_safety import (
    CRITICAL,
    WARNING,
    check_allergy_conflict,
    evaluate_vitals,
    vital_severity,
)


def _vitals(**overrides):
    base = {
        "bp_systolic": 120,
        "bp_diastolic": 80,
        "heart_rate": 72,
        "temp_c": 36.6,
        "spo2": 98,
    }
    base.update(overrides)
    return base


# --------------------------------------------------------------------------- #
# evaluate_vitals
# --------------------------------------------------------------------------- #
def test_normal_vitals_produce_no_flags():
    assert evaluate_vitals(_vitals()) == []
    assert vital_severity(_vitals()) is None


def test_spo2_below_95_is_warning_and_below_90_is_critical():
    warning = evaluate_vitals(_vitals(spo2=93))
    assert [flag["severity"] for flag in warning] == [WARNING]
    assert warning[0]["metric"] == "spo2"

    critical = evaluate_vitals(_vitals(spo2=88))
    assert critical[0]["severity"] == CRITICAL


def test_elevated_systolic_is_warning_and_crisis_is_critical():
    assert vital_severity(_vitals(bp_systolic=150)) == WARNING
    assert vital_severity(_vitals(bp_systolic=190)) == CRITICAL


def test_overall_severity_is_the_highest_flagged():
    # One warning (HR) and one critical (SpO2) -> critical wins.
    reading = _vitals(heart_rate=110, spo2=85)
    flags = evaluate_vitals(reading)
    assert {flag["severity"] for flag in flags} == {WARNING, CRITICAL}
    assert vital_severity(reading) == CRITICAL


def test_flags_only_cover_provided_measurements():
    # A lone low SpO2 must not fabricate flags for the missing vitals.
    flags = evaluate_vitals(
        _vitals(bp_systolic=None, bp_diastolic=None, heart_rate=None, temp_c=None, spo2=90)
    )
    assert [flag["metric"] for flag in flags] == ["spo2"]


def test_flag_shape_is_stable_for_the_ui():
    flags = evaluate_vitals(_vitals(temp_c=39.8))
    assert len(flags) == 1
    flag = flags[0]
    for key in ("metric", "field", "label", "severity", "value", "message"):
        assert key in flag
    assert flag["value"] == 39.8


# --------------------------------------------------------------------------- #
# check_allergy_conflict
# --------------------------------------------------------------------------- #
def test_no_allergy_records_never_conflicts():
    assert check_allergy_conflict(None, "Amoxicillin") is None
    assert check_allergy_conflict("", "Amoxicillin") is None
    assert check_allergy_conflict("None known", "Amoxicillin") is None
    assert check_allergy_conflict("No known allergies", "Amoxicillin") is None


def test_exact_allergy_match_is_flagged():
    conflict = check_allergy_conflict("Aspirin", "Aspirin")
    assert conflict is not None
    assert conflict["severity"] == CRITICAL
    assert conflict["medication"] == "Aspirin"


def test_cross_reactivity_within_a_known_class():
    # Penicillin allergy must flag Amoxicillin (same beta-lactam class).
    conflict = check_allergy_conflict("Penicillin", "Amoxicillin")
    assert conflict is not None
    assert "cross-reactivity" in conflict["matched_on"]


def test_multiple_allergies_checked_individually():
    conflict = check_allergy_conflict("Penicillin, Sulfa", "Amoxicillin")
    assert conflict is not None
    assert conflict["allergy"] == "Penicillin"


def test_unrelated_medication_is_not_flagged():
    assert check_allergy_conflict("Penicillin", "Paracetamol") is None
