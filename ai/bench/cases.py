"""Invented inputs for the latency measurement of MED-28. No real patient data (NFR-21).

The notes imitate short Russian visit notes of a university clinic, with brand names,
abbreviations and negations, because those make extraction hard. `expect` lists the
medicines and allergies a correct answer must contain; it gives a rough quality signal
next to the timing, not the evaluation of Section 9.
"""

NOTES: list[dict] = [
    {
        "id": "N01",
        "text": "Жалобы на изжогу после еды 2 недели. Хр. гастрит. Принимает омез 20 мг "
        "1 р/д утром. Аллергии отрицает. Живот мягкий, болезненный в эпигастрии.",
        "expect": {"medication": ["омез"], "allergy": []},
    },
    {
        "id": "N02",
        "text": "АГ 2 ст. Лизиноприл 10 мг утром, аторвастатин 20 мг на ночь. АД 150/95. "
        "Аллергия на пенициллины (крапивница). Сам пьёт нурофен при головной боли.",
        "expect": {
            "medication": ["лизиноприл", "аторвастатин", "нурофен"],
            "allergy": ["пенициллин"],
        },
    },
    {
        "id": "N03",
        "text": "ФП, постоянная форма. Варфарин 5 мг вечером, МНО 2,6. Метформин 1000 мг 2 р/д. "
        "СД 2 типа. Жалобы на боль в колене, просит что-то от боли.",
        "expect": {"medication": ["варфарин", "метформин"], "allergy": []},
    },
    {
        "id": "N04",
        "text": "Студентка 19 лет, бронхиальная астма с детства, вентолин по требованию. "
        "ОРВИ 3-й день, t 37,8. Принимала парацетамол 500 мг 3 раза. На НПВС одышка.",
        "expect": {"medication": ["вентолин", "парацетамол"], "allergy": ["нпвс"]},
    },
    {
        "id": "N05",
        "text": "Эпилепсия, финлепсин 200 мг 2 р/д, приступов нет год. Тревожное расстройство, "
        "золофт 50 мг утром. Беспокоит кашель, в легких хрипы справа.",
        "expect": {"medication": ["финлепсин", "золофт"], "allergy": []},
    },
    {
        "id": "N06",
        "text": "Гипотиреоз, эутирокс 75 мкг натощак. Аллергический ринит, зиртек 10 мг на ночь "
        "в сезон. Аллергия на цефалоспорины — отёк Квинке в 2023 г.",
        "expect": {"medication": ["эутирокс", "зиртек"], "allergy": ["цефалоспорин"]},
    },
    {
        "id": "N07",
        "text": "ХСН, верошпирон 25 мг утром, эналаприл 5 мг 2 р/д. Отёки голеней. "
        "Калий 5,4. Диклофенак не принимает, раньше болел желудок.",
        "expect": {"medication": ["верошпирон", "эналаприл"], "allergy": []},
    },
    {
        "id": "N08",
        "text": "Гонартроз, налгезин 275 мг при болях. Гиперлипидемия, зокор 20 мг. "
        "Аллергии на лекарства нет. Назначен курс ЛФК.",
        "expect": {"medication": ["налгезин", "зокор"], "allergy": []},
    },
]

# Alerts as the rule engine produces them, with a label passage for the explanation.
ALERTS: list[dict] = [
    {
        "id": "A01",
        "proposed": "ибупрофен",
        "conflicting": "варфарин",
        "level": "critical",
        "patient_factor": "Пациент принимает варфарин",
        "mechanism": "НПВС повреждают слизистую желудка и нарушают функцию тромбоцитов, "
        "риск кровотечения резко растёт.",
        "recommendation": "Заменить НПВС, например на парацетамол.",
        "source": "DailyMed, warfarin label, 2026",
        "passage": "NSAIDs may increase the risk of bleeding when used with warfarin. "
        "Monitor INR and signs of bleeding.",
    },
    {
        "id": "A02",
        "proposed": "кларитромицин",
        "conflicting": "симвастатин",
        "level": "critical",
        "patient_factor": "Пациент принимает симвастатин",
        "mechanism": "Кларитромицин сильно повышает уровень симвастатина и риск повреждения мышц.",
        "recommendation": "Не сочетать; приостановить статин или выбрать другой антибиотик.",
        "source": "DailyMed, simvastatin label, 2026",
        "passage": "Concomitant use with strong CYP3A4 inhibitors such as clarithromycin "
        "is contraindicated because of the risk of myopathy and rhabdomyolysis.",
    },
    {
        "id": "A03",
        "proposed": "амоксициллин",
        "conflicting": "аллергия на пенициллины",
        "level": "critical",
        "patient_factor": "Аллергия на пенициллины (крапивница)",
        "mechanism": "Пациент аллергичен к этому классу препаратов.",
        "recommendation": "Не назначать; выбрать препарат другого класса.",
        "source": "openFDA, amoxicillin label, 2026",
        "passage": "Amoxicillin is contraindicated in patients with a history of serious "
        "hypersensitivity reactions to beta-lactam antibacterials such as penicillins.",
    },
    {
        "id": "A04",
        "proposed": "диклофенак",
        "conflicting": "Хронический гастрит (K29.5)",
        "level": "review",
        "patient_factor": "Диагноз хронический гастрит",
        "mechanism": "НПВС раздражают слизистую желудка и могут обострить гастрит.",
        "recommendation": "Предпочесть парацетамол или добавить защиту желудка.",
        "source": "DailyMed, diclofenac label, 2026",
        "passage": "NSAIDs can cause serious gastrointestinal adverse events including "
        "inflammation, bleeding, ulceration, and perforation of the stomach.",
    },
]
