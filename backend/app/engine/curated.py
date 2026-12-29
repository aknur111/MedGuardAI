"""Curated starter knowledge for the engine.

This is a small hand-made set that covers the drug groups of the prototype. It lets the
engine run and be tested before the DDInter and label loader (MED-29) exists. Levels,
mechanisms and ranges are well-known label statements, but they are a starting point
and must be checked by a pharmacist before any use beyond the synthetic demonstration.
"""

from datetime import date

from .types import DoseLimit, Kind, Level, Rule, Source

SOURCE = Source("MedGuard curated starter set", "0.2", date(2026, 12, 6))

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

# class or ingredient, is it a class, ICD-10 code (a category such as K29 covers K29.5),
# level, mechanism, recommendation
_CONTRAINDICATIONS: list[tuple[str, bool, str, Level, str, str]] = [
    (
        "nsaid",
        True,
        "K29",
        R,
        "An NSAID irritates the stomach lining and can worsen gastritis.",
        "Prefer paracetamol; if an NSAID is needed, add stomach protection.",
    ),
    (
        "nsaid",
        True,
        "K25",
        C,
        "An NSAID can cause bleeding or perforation of a stomach ulcer.",
        "Do not prescribe an NSAID; choose another analgesic.",
    ),
    (
        "nsaid",
        True,
        "K26",
        C,
        "An NSAID can cause bleeding or perforation of a duodenal ulcer.",
        "Do not prescribe an NSAID; choose another analgesic.",
    ),
    (
        "nsaid",
        True,
        "I50",
        R,
        "An NSAID retains fluid and can worsen heart failure.",
        "Prefer paracetamol or monitor weight and swelling.",
    ),
    (
        "nsaid",
        True,
        "I10",
        R,
        "An NSAID can raise blood pressure and weaken blood pressure medicines.",
        "Monitor blood pressure or choose another analgesic.",
    ),
    (
        "nsaid",
        True,
        "N18",
        R,
        "An NSAID reduces kidney blood flow and can speed up kidney failure.",
        "Avoid if possible; otherwise the shortest course and check kidney function.",
    ),
    (
        "nsaid",
        True,
        "J45",
        R,
        "An NSAID can trigger bronchospasm in some patients with asthma.",
        "Use with caution or choose paracetamol.",
    ),
    (
        "diclofenac",
        False,
        "I25",
        C,
        "Diclofenac raises the risk of heart attack and stroke and is contraindicated in established ischaemic heart disease.",
        "Do not prescribe diclofenac.",
    ),
    (
        "diclofenac",
        False,
        "I63",
        C,
        "Diclofenac raises the risk of stroke and is contraindicated after a stroke.",
        "Do not prescribe diclofenac.",
    ),
    (
        "diclofenac",
        False,
        "I21",
        C,
        "Diclofenac raises the risk of repeated heart attack.",
        "Do not prescribe diclofenac.",
    ),
    (
        "beta2_agonist",
        True,
        "I48",
        R,
        "Salbutamol speeds the heart and can provoke rhythm disturbances.",
        "Use with caution and monitor the pulse.",
    ),
    (
        "beta2_agonist",
        True,
        "E05",
        R,
        "Salbutamol can worsen the effects of an overactive thyroid on the heart.",
        "Use with caution and monitor the pulse.",
    ),
    (
        "metformin",
        False,
        "N18",
        R,
        "Metformin is cleared by the kidneys; with reduced function it can build up and cause lactic acidosis.",
        "Check the filtration rate; reduce the dose when eGFR is 30 to 45.",
    ),
    (
        "metformin",
        False,
        "K72",
        R,
        "Metformin is cleared less well in liver failure, and lactic acidosis becomes more likely.",
        "Avoid or monitor closely.",
    ),
    (
        "spironolactone",
        False,
        "E87.5",
        C,
        "Spironolactone raises potassium and is contraindicated in hyperkalaemia.",
        "Do not prescribe until potassium is normal.",
    ),
    (
        "ace_inhibitor",
        True,
        "T78.3",
        C,
        "An ACE inhibitor can cause angioedema, and a past episode makes it dangerous.",
        "Do not prescribe; choose another class.",
    ),
    (
        "arb",
        True,
        "T78.3",
        R,
        "An ARB is safer than an ACE inhibitor after angioedema but it can recur.",
        "Use with caution.",
    ),
    (
        "fluoroquinolone",
        True,
        "G40",
        R,
        "A fluoroquinolone can lower the seizure threshold.",
        "Prefer another antibiotic or monitor.",
    ),
    (
        "fluoroquinolone",
        True,
        "G70.0",
        C,
        "A fluoroquinolone can worsen muscle weakness in myasthenia gravis.",
        "Do not prescribe; choose another antibiotic.",
    ),
    (
        "ssri",
        True,
        "G40",
        R,
        "An SSRI can lower the seizure threshold.",
        "Use with caution and monitor.",
    ),
    (
        "ssri",
        True,
        "F31",
        R,
        "An SSRI can trigger mania in bipolar disorder.",
        "Use only with a mood stabiliser and specialist review.",
    ),
    (
        "carbamazepine",
        False,
        "I44",
        C,
        "Carbamazepine slows heart conduction and is contraindicated in atrioventricular block.",
        "Do not prescribe; choose another anticonvulsant.",
    ),
    (
        "levothyroxine",
        False,
        "E05",
        C,
        "Thyroid hormone worsens an untreated overactive thyroid.",
        "Do not prescribe until thyrotoxicosis is treated.",
    ),
    (
        "statin",
        True,
        "K72",
        C,
        "A statin is contraindicated in active liver disease.",
        "Do not prescribe.",
    ),
    (
        "statin",
        True,
        "K74",
        C,
        "A statin is contraindicated in active liver disease such as cirrhosis.",
        "Do not prescribe.",
    ),
    (
        "anticoagulant",
        True,
        "K25",
        C,
        "An anticoagulant can turn a bleeding ulcer into a major bleed.",
        "Do not prescribe while the ulcer is active.",
    ),
    (
        "anticoagulant",
        True,
        "I61",
        C,
        "An anticoagulant is contraindicated after an intracerebral haemorrhage.",
        "Do not prescribe.",
    ),
    (
        "cetirizine",
        False,
        "N18",
        R,
        "Cetirizine is cleared by the kidneys and builds up in kidney failure.",
        "Reduce the dose or choose another antihistamine.",
    ),
    (
        "paracetamol",
        False,
        "K72",
        R,
        "Paracetamol is processed by the liver and is risky in liver failure.",
        "Reduce the dose or avoid.",
    ),
    (
        "paracetamol",
        False,
        "K70",
        R,
        "Paracetamol is processed by the liver and is risky in alcoholic liver disease.",
        "Reduce the dose or avoid.",
    ),
    (
        "amoxicillin",
        False,
        "B27",
        R,
        "Amoxicillin often causes a rash in infectious mononucleosis.",
        "Choose another antibiotic if mononucleosis is likely.",
    ),
    # Advanced kidney disease (eGFR below 30): the narrower codes override the N18 rules
    # above, which stay at "review" for the earlier stages (review of #22).
    (
        "metformin",
        False,
        "N18.4",
        C,
        "Metformin is contraindicated when eGFR is below 30: it builds up and can cause lactic acidosis.",
        "Do not prescribe; choose another glucose-lowering medicine.",
    ),
    (
        "metformin",
        False,
        "N18.5",
        C,
        "Metformin is contraindicated in end-stage kidney disease because of lactic acidosis.",
        "Do not prescribe; choose another glucose-lowering medicine.",
    ),
    (
        "nsaid",
        True,
        "N18.4",
        C,
        "An NSAID is not recommended in advanced kidney disease: it can cause acute kidney failure.",
        "Do not prescribe an NSAID; choose paracetamol.",
    ),
    (
        "nsaid",
        True,
        "N18.5",
        C,
        "An NSAID is not recommended in end-stage kidney disease.",
        "Do not prescribe an NSAID; choose paracetamol.",
    ),
]

CONTRAINDICATION_RULES: tuple[Rule, ...] = tuple(
    Rule(
        code=f"CI-{number:03d}",
        kind=Kind.CONTRAINDICATION,
        level=level,
        mechanism=mechanism,
        recommendation=recommendation,
        source=SOURCE,
        ingredient=None if is_class else target,
        drug_class=target if is_class else None,
        condition_code=condition,
    )
    for number, (target, is_class, condition, level, mechanism, recommendation) in enumerate(
        _CONTRAINDICATIONS, 1
    )
)

RULES: tuple[Rule, ...] = INTERACTION_RULES + ALLERGY_RULES + CONTRAINDICATION_RULES
# ingredient: (largest single dose, largest daily dose) in milligrams for adults.
# Starting values from common label statements; to be verified by a pharmacist.
_ADULT_LIMITS_MG: dict[str, tuple[float, float]] = {
    "warfarin": (10, 10),
    "apixaban": (10, 20),
    "rivaroxaban": (20, 30),
    "ibuprofen": (800, 2400),
    "naproxen": (500, 1250),
    "diclofenac": (75, 150),
    "lisinopril": (80, 80),
    "enalapril": (40, 40),
    "losartan": (100, 100),
    "valsartan": (320, 320),
    "spironolactone": (100, 400),
    "amoxicillin": (1000, 3000),
    "cefuroxime": (500, 1000),
    "azithromycin": (1000, 1000),  # 1 g once is a standard single-dose regimen
    "clarithromycin": (500, 1000),
    "ciprofloxacin": (750, 1500),
    "levofloxacin": (750, 750),
    "atorvastatin": (80, 80),
    "simvastatin": (40, 40),
    "omeprazole": (40, 40),
    "paracetamol": (1000, 4000),
    "cetirizine": (10, 10),
    "metformin": (1000, 2550),
    "levothyroxine": (0.3, 0.3),
    "carbamazepine": (800, 1600),
    "sertraline": (200, 200),
    "salbutamol": (8, 32),
}

# Only adults are covered for now; a younger patient gets "range not available".
ADULT_AGE = 18

DOSE_LIMITS: tuple[DoseLimit, ...] = tuple(
    DoseLimit(ingredient, ADULT_AGE, None, single, daily, SOURCE)
    for ingredient, (single, daily) in _ADULT_LIMITS_MG.items()
)
