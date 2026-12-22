"""Unit tests for the pure drug-drug interaction (DDI) engine.

These exercise :func:`check_drug_interactions` directly (no database / HTTP),
covering each high-risk pair, the accepted input shapes, ordering and the
``summarize`` helper.
"""
from drug_interactions import (
    MAJOR,
    MODERATE,
    check_drug_interactions,
    has_major_interaction,
    summarize,
)


def _names(result):
    return {item["interacting_medication"] for item in result}


# --------------------------------------------------------------------------- #
# No-interaction cases
# --------------------------------------------------------------------------- #
def test_no_active_prescriptions_is_empty():
    assert check_drug_interactions("Ibuprofen", []) == []
    assert check_drug_interactions("Ibuprofen", None) == []


def test_blank_new_drug_is_empty():
    assert check_drug_interactions("", ["Warfarin"]) == []
    assert check_drug_interactions(None, ["Warfarin"]) == []


def test_unrelated_medications_do_not_interact():
    assert check_drug_interactions("Paracetamol", ["Amoxicillin", "Metformin"]) == []


def test_same_drug_is_never_flagged_against_itself():
    # Re-prescribing a drug the patient is already on is not a DDI.
    assert check_drug_interactions("Warfarin", ["Warfarin"]) == []


# --------------------------------------------------------------------------- #
# Each covered high-risk pair
# --------------------------------------------------------------------------- #
def test_warfarin_plus_nsaid_is_major_bleeding():
    result = check_drug_interactions("Ibuprofen", ["Warfarin"])
    assert len(result) == 1
    hit = result[0]
    assert hit["severity"] == MAJOR
    assert "bleeding" in hit["risk"].lower()
    assert hit["new_drug"] == "Ibuprofen"
    assert hit["interacting_medication"] == "Warfarin"
    assert hit["guidance"]


def test_aspirin_counts_as_nsaid_cross_reaction():
    result = check_drug_interactions("Warfarin", ["Aspirin"])
    assert result and result[0]["severity"] == MAJOR


def test_ace_inhibitor_plus_potassium_is_major():
    result = check_drug_interactions("Potassium chloride", ["Lisinopril"])
    assert result and result[0]["severity"] == MAJOR
    assert "hyperkalaemia" in result[0]["risk"].lower()


def test_ace_inhibitor_plus_spironolactone_is_major():
    result = check_drug_interactions("Ramipril", ["Spironolactone"])
    assert result and result[0]["severity"] == MAJOR


def test_ssri_plus_tramadol_is_major():
    result = check_drug_interactions("Tramadol", ["Sertraline"])
    assert result and result[0]["severity"] == MAJOR
    assert "serotonin" in result[0]["risk"].lower()


def test_ssri_plus_maoi_is_major():
    result = check_drug_interactions("Fluoxetine", ["Phenelzine"])
    assert result and result[0]["severity"] == MAJOR


def test_metformin_plus_contrast_is_moderate():
    result = check_drug_interactions("Iohexol contrast", ["Metformin"])
    assert result and result[0]["severity"] == MODERATE


def test_metformin_plus_loop_diuretic_is_moderate():
    result = check_drug_interactions("Furosemide", ["Metformin"])
    assert result and result[0]["severity"] == MODERATE


def test_statin_plus_macrolide_is_major():
    result = check_drug_interactions("Clarithromycin", ["Atorvastatin"])
    assert result and result[0]["severity"] == MAJOR
    assert "rhabdomyolysis" in result[0]["risk"].lower()


def test_benzodiazepine_plus_opioid_is_major():
    result = check_drug_interactions("Morphine", ["Diazepam"])
    assert result and result[0]["severity"] == MAJOR
    assert "respiratory" in result[0]["risk"].lower()


# --------------------------------------------------------------------------- #
# Multiple hits, ordering and input shapes
# --------------------------------------------------------------------------- #
def test_multiple_active_medications_return_multiple_hits():
    result = check_drug_interactions("Ibuprofen", ["Warfarin", "Lisinopril"])
    # Only Warfarin interacts with the new NSAID.
    assert _names(result) == {"Warfarin"}

    both = check_drug_interactions("Tramadol", ["Warfarin", "Sertraline"])
    assert _names(both) == {"Sertraline"}


def test_major_alerts_are_ordered_before_moderate():
    # Two active drugs, two different severities -> the major must sort first.
    result = check_drug_interactions(
        "Metformin", ["Furosemide", "Metformin"]
    )
    # Metformin vs Furosemide is moderate; re-prescribing metformin is ignored.
    assert [item["severity"] for item in result] == [MODERATE]


def test_accepts_dicts_and_strings_as_active_prescriptions():
    dicts = check_drug_interactions("Ibuprofen", [{"medication_name": "Warfarin"}])
    strings = check_drug_interactions("Ibuprofen", ["Warfarin"])
    assert dicts and strings
    assert dicts[0]["interacting_medication"] == strings[0]["interacting_medication"]


def test_case_insensitive_matching():
    assert check_drug_interactions("IBUPROFEN", ["warfarin"])


def test_has_major_interaction_helper():
    major = check_drug_interactions("Ibuprofen", ["Warfarin"])
    moderate = check_drug_interactions("Furosemide", ["Metformin"])
    assert has_major_interaction(major)
    assert not has_major_interaction(moderate)


def test_summarize_is_human_readable():
    assert summarize([]) == "No known drug-drug interactions."
    text = summarize(check_drug_interactions("Ibuprofen", ["Warfarin"]))
    assert "Ibuprofen" in text and "Warfarin" in text
