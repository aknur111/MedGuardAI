"""Fixed reference lists used by the synthetic data generator.

Brand names are a starting list for the drug groups of the prototype.
The full, verified mapping belongs to MED-31.
"""

# ingredient: (drug class, brand names sold under Russian names)
DRUGS: dict[str, tuple[str, list[str]]] = {
    "warfarin": ("anticoagulant", ["Варфарин"]),
    "apixaban": ("anticoagulant", ["Эликвис"]),
    "rivaroxaban": ("anticoagulant", ["Ксарелто"]),
    "ibuprofen": ("nsaid", ["Нурофен"]),
    "naproxen": ("nsaid", ["Налгезин"]),
    "diclofenac": ("nsaid", ["Вольтарен"]),
    "lisinopril": ("ace_inhibitor", ["Диротон"]),
    "enalapril": ("ace_inhibitor", ["Энап"]),
    "losartan": ("arb", ["Лозап"]),
    "valsartan": ("arb", ["Валсакор"]),
    "spironolactone": ("potassium_sparing_diuretic", ["Верошпирон"]),
    "amoxicillin": ("penicillin", ["Флемоксин"]),
    "cefuroxime": ("cephalosporin", ["Зиннат"]),
    "azithromycin": ("macrolide", ["Сумамед"]),
    "clarithromycin": ("macrolide", ["Клацид"]),
    "ciprofloxacin": ("fluoroquinolone", ["Цифран"]),
    "levofloxacin": ("fluoroquinolone", ["Таваник"]),
    "atorvastatin": ("statin", ["Липримар"]),
    "simvastatin": ("statin", ["Зокор"]),
    "omeprazole": ("proton_pump_inhibitor", ["Омез"]),
    "paracetamol": ("analgesic", ["Панадол"]),
    "cetirizine": ("antihistamine", ["Зиртек"]),
    "metformin": ("biguanide", ["Глюкофаж"]),
    "levothyroxine": ("thyroid_hormone", ["Эутирокс"]),
    "carbamazepine": ("anticonvulsant", ["Финлепсин"]),
    "sertraline": ("ssri", ["Золофт"]),
    "salbutamol": ("beta2_agonist", ["Вентолин"]),
}

# ICD-10 code: (title, usual medicines, age groups it is generated for)
CONDITIONS: dict[str, tuple[str, list[str], tuple[str, ...]]] = {
    "K29.5": ("Хронический гастрит", ["omeprazole"], ("student", "staff")),
    "J30.4": ("Аллергический ринит", ["cetirizine"], ("student", "staff")),
    "J45.9": ("Бронхиальная астма", ["salbutamol"], ("student", "staff")),
    "G40.9": ("Эпилепсия", ["carbamazepine"], ("student", "staff")),
    "F41.1": ("Тревожное расстройство", ["sertraline"], ("student", "staff")),
    "E03.9": ("Гипотиреоз", ["levothyroxine"], ("student", "staff")),
    "I10": (
        "Артериальная гипертензия",
        ["lisinopril", "enalapril", "losartan", "valsartan"],
        ("staff",),
    ),
    "E11.9": ("Сахарный диабет 2 типа", ["metformin"], ("staff",)),
    "E78.5": ("Гиперлипидемия", ["atorvastatin", "simvastatin"], ("staff",)),
    "I48.9": ("Фибрилляция предсердий", ["warfarin", "apixaban", "rivaroxaban"], ("staff",)),
    "M17.9": ("Гонартроз", ["diclofenac", "naproxen"], ("staff",)),
    "I50.9": ("Сердечная недостаточность", ["spironolactone"], ("staff",)),
}

# Medicines people take on their own; they create realistic safety conflicts.
OVER_THE_COUNTER = ["ibuprofen", "paracetamol", "naproxen", "omeprazole", "cetirizine"]

# allergy title: drug or class it refers to
ALLERGIES = {
    "Пенициллины": "amoxicillin",
    "НПВС": "ibuprofen",
    "Макролиды": "azithromycin",
    "Цефалоспорины": "cefuroxime",
}
REACTIONS = ["крапивница", "сыпь", "отёк", "зуд"]

# Invented names: no synthetic patient may look like a patient of a real clinic (NFR-21).
CLINICS = [
    ("Учебная клиника «Альфа»", "Астана"),
    ("Учебная поликлиника «Бета»", "Астана"),
    ("Учебная клиника «Гамма»", "Караганда"),
]
SPECIALTIES = ["Терапевт", "Кардиолог", "Эндокринолог", "Невролог"]

FEMALE_NAMES = [
    "Аружан",
    "Мадина",
    "Айгерим",
    "Динара",
    "Алия",
    "Салтанат",
    "Мерей",
    "Жанна",
    "Асель",
    "Камила",
]
MALE_NAMES = [
    "Ерлан",
    "Данияр",
    "Санжар",
    "Тимур",
    "Марат",
    "Нурлан",
    "Арман",
    "Бауыржан",
    "Айдос",
    "Руслан",
]
SURNAMES = [
    "Тлеубаев",
    "Ахметов",
    "Касымов",
    "Оспанов",
    "Нурпеисов",
    "Сейтов",
    "Омаров",
    "Ермеков",
    "Байтуров",
    "Абенов",
    "Жумабаев",
    "Сарсенов",
]
