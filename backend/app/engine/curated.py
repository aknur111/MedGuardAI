"""Curated starter knowledge for the engine.

This is a small hand-made set that covers the drug groups of the prototype. It lets the
engine run and be tested before the DDInter and label loader (MED-29) exists. Levels,
mechanisms and ranges are well-known label statements, but they are a starting point
and must be checked by a pharmacist before any use beyond the synthetic demonstration.
"""

from datetime import date

from .types import Kind, Level, Rule, Source

SOURCE = Source("MedGuard curated starter set", "0.1", date(2026, 12, 2))

C, R, INFO = Level.CRITICAL, Level.REVIEW, Level.INFORMATIONAL

NSAIDS = ("ibuprofen", "naproxen", "diclofenac")
ACE_AND_ARB = ("lisinopril", "enalapril", "losartan", "valsartan")

# ingredient, other ingredient, level, mechanism, recommendation
_INTERACTIONS: list[tuple[str, str, Level, str, str]] = []

for _nsaid in NSAIDS:
    _INTERACTIONS += [
        (
            "warfarin",
            _nsaid,
            C,
            "An NSAID damages the stomach lining and impairs platelets, so bleeding risk rises sharply.",
            "Replace the NSAID, for example with paracetamol; if unavoidable, add stomach protection and monitor.",
        ),
        (
            "apixaban",
            _nsaid,
            R,
            "An NSAID added to an anticoagulant raises the risk of gastrointestinal and other bleeding.",
            "Use paracetamol if possible; otherwise the shortest course and watch for bleeding.",
        ),
        (
            "rivaroxaban",
            _nsaid,
            R,
            "An NSAID added to an anticoagulant raises the risk of gastrointestinal and other bleeding.",
            "Use paracetamol if possible; otherwise the shortest course and watch for bleeding.",
        ),
        (
            "sertraline",
            _nsaid,
            R,
            "An SSRI and an NSAID both impair platelet function and together raise bleeding risk.",
            "Prefer paracetamol; if an NSAID is needed, add stomach protection.",
        ),
        (
            "ciprofloxacin",
            _nsaid,
            R,
            "A fluoroquinolone with an NSAID can lower the seizure threshold.",
            "Monitor for neurological symptoms or choose another analgesic.",
        ),
    ]
    for _ace in ACE_AND_ARB:
        _INTERACTIONS.append(
            (
                _ace,
                _nsaid,
                R,
                "An NSAID weakens the blood pressure effect and, with an ACE inhibitor or ARB, can harm the kidneys.",
                "Monitor blood pressure and kidney function, or choose another analgesic.",
            )
        )

for _acid in ("lisinopril", "enalapril", "losartan", "valsartan"):
    _INTERACTIONS.append(
        (
            _acid,
            "spironolactone",
            R,
            "Both drugs raise potassium, so the risk of hyperkalaemia increases.",
            "Monitor potassium and kidney function after starting.",
        )
    )

_INTERACTIONS += [
    (
        "warfarin",
        "clarithromycin",
        R,
        "Inhibition of liver enzymes raises warfarin levels and INR.",
        "Monitor INR closely or choose another antibiotic.",
    ),
    (
        "warfarin",
        "azithromycin",
        R,
        "A macrolide can raise INR and the risk of bleeding.",
        "Monitor INR during the course.",
    ),
    (
        "warfarin",
        "ciprofloxacin",
        R,
        "A fluoroquinolone can raise INR and the risk of bleeding.",
        "Monitor INR during the course.",
    ),
    (
        "warfarin",
        "levofloxacin",
        R,
        "A fluoroquinolone can raise INR and the risk of bleeding.",
        "Monitor INR during the course.",
    ),
    (
        "warfarin",
        "sertraline",
        R,
        "An SSRI impairs platelets and can add to the bleeding risk.",
        "Monitor for bleeding.",
    ),
    (
        "warfarin",
        "levothyroxine",
        R,
        "Thyroid hormone increases the effect of warfarin.",
        "Monitor INR when the thyroid dose changes.",
    ),
    (
        "warfarin",
        "carbamazepine",
        R,
        "Carbamazepine speeds up the breakdown of warfarin and weakens its effect.",
        "Monitor INR and adjust the dose.",
    ),
    (
        "warfarin",
        "omeprazole",
        INFO,
        "Omeprazole may slightly raise INR.",
        "No action beyond routine INR control.",
    ),
    (
        "apixaban",
        "clarithromycin",
        R,
        "Clarithromycin raises apixaban levels through enzyme and transporter inhibition.",
        "Use with caution or choose another antibiotic.",
    ),
    (
        "rivaroxaban",
        "clarithromycin",
        R,
        "Clarithromycin raises rivaroxaban levels through enzyme and transporter inhibition.",
        "Use with caution or choose another antibiotic.",
    ),
    (
        "apixaban",
        "carbamazepine",
        C,
        "Carbamazepine lowers apixaban levels, so protection against clots may be lost.",
        "Avoid the combination.",
    ),
    (
        "rivaroxaban",
        "carbamazepine",
        C,
        "Carbamazepine lowers rivaroxaban levels, so protection against clots may be lost.",
        "Avoid the combination.",
    ),
    (
        "simvastatin",
        "clarithromycin",
        C,
        "Clarithromycin greatly raises simvastatin levels and the risk of muscle damage.",
        "Do not combine; pause the statin or choose another antibiotic.",
    ),
    (
        "atorvastatin",
        "clarithromycin",
        R,
        "Clarithromycin raises atorvastatin levels and the risk of muscle damage.",
        "Limit the statin dose or choose another antibiotic.",
    ),
    (
        "carbamazepine",
        "clarithromycin",
        C,
        "Clarithromycin raises carbamazepine to toxic levels.",
        "Do not combine; choose another antibiotic.",
    ),
    (
        "carbamazepine",
        "simvastatin",
        R,
        "Carbamazepine lowers statin levels and weakens its effect.",
        "Monitor cholesterol and adjust the dose.",
    ),
    (
        "carbamazepine",
        "atorvastatin",
        R,
        "Carbamazepine lowers statin levels and weakens its effect.",
        "Monitor cholesterol and adjust the dose.",
    ),
    (
        "carbamazepine",
        "sertraline",
        R,
        "Carbamazepine lowers sertraline levels and weakens its effect.",
        "Monitor the response and adjust the dose.",
    ),
    (
        "carbamazepine",
        "levothyroxine",
        R,
        "Carbamazepine speeds up the breakdown of thyroid hormone.",
        "Monitor thyroid hormones.",
    ),
    (
        "metformin",
        "ciprofloxacin",
        R,
        "A fluoroquinolone can cause low or high blood sugar in a patient on metformin.",
        "Monitor blood glucose.",
    ),
    (
        "metformin",
        "levofloxacin",
        R,
        "A fluoroquinolone can cause low or high blood sugar in a patient on metformin.",
        "Monitor blood glucose.",
    ),
    (
        "omeprazole",
        "levothyroxine",
        INFO,
        "Reduced stomach acid can lower the absorption of levothyroxine.",
        "Check thyroid hormones after a long course.",
    ),
]

INTERACTION_RULES: tuple[Rule, ...] = tuple(
    Rule(
        code=f"IX-{number:03d}",
        kind=Kind.INTERACTION,
        level=level,
        mechanism=mechanism,
        recommendation=recommendation,
        source=SOURCE,
        ingredient=first,
        other_ingredient=second,
    )
    for number, (first, second, level, mechanism, recommendation) in enumerate(_INTERACTIONS, 1)
)

# Allergy to one class and a medicine of a different class that is known to cross-react.
ALLERGY_RULES: tuple[Rule, ...] = (
    Rule(
        code="AL-001",
        kind=Kind.ALLERGY,
        level=R,
        mechanism="A small share of patients allergic to penicillins also react to cephalosporins.",
        recommendation="Use a cephalosporin only if needed and under observation, or choose another class.",
        source=SOURCE,
        drug_class="penicillin",
        other_drug_class="cephalosporin",
    ),
    Rule(
        code="AL-002",
        kind=Kind.ALLERGY,
        level=R,
        mechanism="A small share of patients allergic to cephalosporins also react to penicillins.",
        recommendation="Use a penicillin only if needed and under observation, or choose another class.",
        source=SOURCE,
        drug_class="cephalosporin",
        other_drug_class="penicillin",
    ),
)

RULES: tuple[Rule, ...] = INTERACTION_RULES + ALLERGY_RULES
DOSE_LIMITS: tuple = ()
