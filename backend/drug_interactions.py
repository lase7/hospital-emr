"""Drug-drug interaction (DDI) decision support (pure, framework & database free).

This module deliberately mirrors :mod:`clinical_safety`: a single pure function,
:func:`check_drug_interactions`, screens a **newly prescribed** medication against
a patient's **active** prescriptions and returns a structured warning for every
high-risk pair it recognises. Each hit carries a ``severity`` (``"major"`` or
``"moderate"``), the clinical ``risk`` and concise prescriber ``guidance`` so the
UI can present a high-contrast alert before the medication is committed.

Nothing here touches SQLAlchemy or FastAPI, which keeps the clinical rules easy
to reason about and to unit test.

Covered high-risk pairs
-----------------------
* Warfarin + NSAID / aspirin                -> major   (major bleeding)
* ACE inhibitor + potassium / spironolactone -> major  (hyperkalaemia)
* SSRI + tramadol / MAOI                    -> major   (serotonin syndrome)
* Metformin + iodinated contrast / loop diuretic -> moderate (lactic acidosis)
* Statin + macrolide                        -> major   (rhabdomyolysis)
* Benzodiazepine + opioid                   -> major   (respiratory depression)
"""
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set

MAJOR = "major"
MODERATE = "moderate"

# Class key -> (display label, lowercase tokens that imply membership).
# Matching is case-insensitive and substring-based on the medication name, so a
# small, readable rule set covers the common brand and generic names a hospital
# formulary uses.
_DRUG_CLASSES: Dict[str, tuple] = {
    "warfarin": (
        "Warfarin",
        ("warfarin", "coumadin", "acenocoumarol", "phenindione"),
    ),
    "nsaid": (
        "NSAID / aspirin",
        (
            "nsaid", "nsaids", "ibuprofen", "aspirin", "naproxen", "diclofenac",
            "celecoxib", "indomethacin", "ketorolac", "piroxicam", "meloxicam",
            "etoricoxib", "motrin", "advil", "brufen", "naprosyn", "voltaren",
        ),
    ),
    "ace_inhibitor": (
        "ACE inhibitor",
        (
            "ace inhibitor", "ace inhibitors", "acei", "lisinopril", "enalapril",
            "ramipril", "captopril", "perindopril", "quinapril", "benazepril",
            "fosinopril", "trandolapril", "zestril", "prinivil",
        ),
    ),
    "potassium": (
        "Potassium supplement",
        (
            "potassium", "potassium chloride", "kcl", "slow-k", "sando-k",
            "kay-ciel", "potassium citrate", "salt substitute",
        ),
    ),
    "potassium_sparing_diuretic": (
        "Potassium-sparing diuretic",
        (
            "spironolactone", "eplerenone", "amiloride", "triamterene",
            "aldactone", "inspra",
        ),
    ),
    "ssri": (
        "SSRI",
        (
            "ssri", "ssris", "sertraline", "fluoxetine", "citalopram",
            "escitalopram", "paroxetine", "fluvoxamine", "zoloft", "prozac",
            "lexapro", "cipramil", "seroxat",
        ),
    ),
    "tramadol": (
        "Tramadol",
        ("tramadol", "tramal", "zydol"),
    ),
    "maoi": (
        "MAOI",
        (
            "maoi", "maois", "monoamine oxidase inhibitor", "phenelzine",
            "tranylcypromine", "isocarboxazid", "moclobemide", "selegiline",
            "nardil", "parnate", "marplan",
        ),
    ),
    "metformin": (
        "Metformin",
        ("metformin", "glucophage", "fortamet", "glumetza"),
    ),
    "iodinated_contrast": (
        "Iodinated contrast media",
        (
            "iodinated contrast", "contrast media", "contrast dye", "contrast",
            "iohexol", "iopamidol", "iodixanol", "ioversol", "gadolinium",
        ),
    ),
    "loop_diuretic": (
        "Loop diuretic",
        (
            "loop diuretic", "furosemide", "frusemide", "bumetanide",
            "torasemide", "lasix", "burinex",
        ),
    ),
    "statin": (
        "Statin",
        (
            "statin", "statins", "atorvastatin", "simvastatin", "rosuvastatin",
            "pravastatin", "lovastatin", "fluvastatin", "lipitor", "crestor",
            "zocor",
        ),
    ),
    "macrolide": (
        "Macrolide antibiotic",
        (
            "macrolide", "erythromycin", "clarithromycin", "azithromycin",
            "roxithromycin", "klaricid", "zithromax",
        ),
    ),
    "benzodiazepine": (
        "Benzodiazepine",
        (
            "benzodiazepine", "benzodiazepines", "diazepam", "lorazepam",
            "alprazolam", "clonazepam", "midazolam", "temazepam",
            "chlordiazepoxide", "nitrazepam", "oxazepam", "valium", "ativan",
            "xanax", "rivotril",
        ),
    ),
    "opioid": (
        "Opioid",
        (
            "opioid", "opioids", "morphine", "oxycodone", "codeine", "fentanyl",
            "hydrocodone", "hydromorphone", "tramadol", "methadone",
            "buprenorphine", "dihydrocodeine", "oxycontin", "oramorph",
        ),
    ),
}


# Every rule names two classes; the interaction fires when the new medication
# belongs to one class and an active medication belongs to the other.
_DRUG_INTERACTION_RULES: List[Dict[str, Any]] = [
    {
        "key": "warfarin_nsaid",
        "title": "Warfarin + NSAID/aspirin",
        "severity": MAJOR,
        "risk": "Major bleeding",
        "class_a": "warfarin",
        "class_b": "nsaid",
        "guidance": (
            "Concurrent use markedly increases bleeding risk. Prefer paracetamol "
            "for analgesia; if an NSAID/aspirin is unavoidable, add gastro-"
            "protection (PPI) and check the INR within a few days."
        ),
    },
    {
        "key": "ace_potassium",
        "title": "ACE inhibitor + potassium",
        "severity": MAJOR,
        "risk": "Hyperkalaemia (raised potassium)",
        "class_a": "ace_inhibitor",
        "class_b": "potassium",
        "guidance": (
            "Risk of dangerous hyperkalaemia. Avoid potassium supplements and "
            "potassium-based salt substitutes; recheck urea, electrolytes and "
            "creatinine within 1-2 weeks."
        ),
    },
    {
        "key": "ace_spironolactone",
        "title": "ACE inhibitor + potassium-sparing diuretic",
        "severity": MAJOR,
        "risk": "Hyperkalaemia (raised potassium)",
        "class_a": "ace_inhibitor",
        "class_b": "potassium_sparing_diuretic",
        "guidance": (
            "Both drugs raise serum potassium. Monitor potassium and renal "
            "function closely (baseline, 1 week and 4 weeks) and consider a "
            "lower diuretic dose."
        ),
    },
    {
        "key": "ssri_tramadol",
        "title": "SSRI + tramadol",
        "severity": MAJOR,
        "risk": "Serotonin syndrome and seizures",
        "class_a": "ssri",
        "class_b": "tramadol",
        "guidance": (
            "Tramadol is serotonergic and lowers the seizure threshold. Use a "
            "non-serotonergic analgesic where possible and counsel the patient "
            "to report agitation, tremor, fever or muscle rigidity."
        ),
    },
    {
        "key": "ssri_maoi",
        "title": "SSRI + MAOI",
        "severity": MAJOR,
        "risk": "Serotonin syndrome",
        "class_a": "ssri",
        "class_b": "maoi",
        "guidance": (
            "Combining an SSRI with an MAOI can cause life-threatening serotonin "
            "syndrome. These agents are contraindicated together; allow a 2-week "
            "washout (5 weeks after fluoxetine) when switching."
        ),
    },
    {
        "key": "metformin_contrast",
        "title": "Metformin + iodinated contrast",
        "severity": MODERATE,
        "risk": "Lactic acidosis / acute kidney injury",
        "class_a": "metformin",
        "class_b": "iodinated_contrast",
        "guidance": (
            "Withhold metformin at the time of contrast administration and for "
            "48 hours afterwards, and only restart once renal function has been "
            "rechecked and is stable."
        ),
    },
    {
        "key": "metformin_loop",
        "title": "Metformin + loop diuretic",
        "severity": MODERATE,
        "risk": "Lactic acidosis (dehydration / AKI)",
        "class_a": "metformin",
        "class_b": "loop_diuretic",
        "guidance": (
            "Loop diuretics can cause dehydration and renal impairment, "
            "increasing the risk of metformin-associated lactic acidosis. "
            "Monitor renal function and ensure adequate hydration."
        ),
    },
    {
        "key": "statin_macrolide",
        "title": "Statin + macrolide",
        "severity": MAJOR,
        "risk": "Rhabdomyolysis (muscle breakdown)",
        "class_a": "statin",
        "class_b": "macrolide",
        "guidance": (
            "Clarithromycin and erythromycin inhibit statin metabolism and raise "
            "myopathy risk. Temporarily withhold the statin for the course of the "
            "antibiotic, or choose a non-interacting antibiotic (e.g. doxycycline)."
        ),
    },
    {
        "key": "benzo_opioid",
        "title": "Benzodiazepine + opioid",
        "severity": MAJOR,
        "risk": "Respiratory depression and deep sedation",
        "class_a": "benzodiazepine",
        "class_b": "opioid",
        "guidance": (
            "Combined CNS depression can be fatal. Avoid the combination where "
            "possible; if both are essential use the lowest doses, monitor "
            "respiratory rate and consider take-home naloxone."
        ),
    },
]

# A stable ordering so "major" alerts always surface before "moderate" ones.
_SEVERITY_ORDER = {MAJOR: 0, MODERATE: 1}


def _classes_for(name: str) -> Set[str]:
    """Return the set of drug classes a medication name belongs to."""
    text = (name or "").lower()
    found: Set[str] = set()
    for class_key, (_label, tokens) in _DRUG_CLASSES.items():
        if any(token in text for token in tokens):
            found.add(class_key)
    return found


def _iter_medication_names(active_prescriptions) -> Iterable[str]:
    """Yield medication names from a mixed list of ORM rows, dicts or strings."""
    if not active_prescriptions:
        return
    for item in active_prescriptions:
        if item is None:
            continue
        if isinstance(item, str):
            name: Optional[str] = item
        elif isinstance(item, Mapping):
            name = item.get("medication_name") or item.get("name")
        else:
            name = getattr(item, "medication_name", None)
        if name and str(name).strip():
            yield str(name).strip()


def _interaction(rule: Dict[str, Any], new_drug: str, active_name: str) -> Dict[str, str]:
    return {
        "severity": rule["severity"],
        "risk": rule["risk"],
        "interaction": rule["title"],
        "new_drug": new_drug,
        "interacting_medication": active_name,
        "message": (
            f"Drug-drug interaction ({rule['severity']}): {new_drug} with the "
            f"active medication {active_name} - {rule['risk']}."
        ),
        "guidance": rule["guidance"],
    }


def check_drug_interactions(
    new_drug_name: Optional[str],
    active_prescriptions: Optional[Iterable[Any]],
) -> List[Dict[str, str]]:
    """Screen ``new_drug_name`` against a patient's ``active_prescriptions``.

    ``active_prescriptions`` may be a list of ORM ``Prescription`` rows, plain
    dicts (``{"medication_name": ...}``) or bare medication-name strings. The
    return value is a list of structured interaction dicts, ordered so that
    ``major`` warnings come first; an empty list means no known interaction.
    """
    new_drug = (new_drug_name or "").strip()
    if not new_drug:
        return []

    new_classes = _classes_for(new_drug)
    if not new_classes:
        return []

    interactions: List[Dict[str, str]] = []
    seen: Set[tuple] = set()

    for active_name in _iter_medication_names(active_prescriptions):
        # Never flag a medication against itself (e.g. re-prescribing a drug).
        if active_name.lower() == new_drug.lower():
            continue

        active_classes = _classes_for(active_name)
        if not active_classes:
            continue

        for rule in _DRUG_INTERACTION_RULES:
            class_a, class_b = rule["class_a"], rule["class_b"]
            matched = (class_a in new_classes and class_b in active_classes) or (
                class_b in new_classes and class_a in active_classes
            )
            if not matched:
                continue
            dedupe_key = (rule["key"], active_name.lower())
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            interactions.append(_interaction(rule, new_drug, active_name))

    interactions.sort(key=lambda item: _SEVERITY_ORDER.get(item["severity"], 99))
    return interactions


def has_major_interaction(interactions: Optional[List[Dict[str, str]]]) -> bool:
    """True when any of the supplied interactions is ``major``."""
    return any(item.get("severity") == MAJOR for item in (interactions or []))


def summarize(interactions: Optional[List[Dict[str, str]]]) -> str:
    """A single human-readable line summarising a list of interactions."""
    items = interactions or []
    if not items:
        return "No known drug-drug interactions."
    parts = [
        f"{item['new_drug']} + {item['interacting_medication']} ({item['risk']})"
        for item in items
    ]
    return "Drug-drug interaction warning: " + "; ".join(parts) + "."
