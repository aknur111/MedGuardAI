# Drug name normalisation (MED-31)

Doctors write a medicine as a brand ("Нурофен 200 мг"), a Russian generic name
("ибупрофен") or, less often, a Latin name ("Ibuprofen"). The safety engine works with the
active ingredient, so every written name has to be mapped to one of our 27 substances
(FR-19), and a name that cannot be mapped has to be shown as not recognised instead of
being dropped (FR-20).

## Name table

`backend/app/drug_names.py` holds, for each substance, its Russian generic name and the
single-ingredient brands registered in Kazakhstan, plus the Latin name and the US names
openFDA uses (acetaminophen, albuterol): 149 names in all. Combination products ("Нурофен
Плюс" with codeine, "Ко-Диротон" with a diuretic) are left out on purpose: mapped to one of
their substances, they would hide the other one from the safety check.

`sync_names` adds the names a database does not have yet, compared without case, and never
removes one. It runs in `data/generate_synthetic.py` for a new database and in the curated
step of `data/load_knowledge.py` for an existing one.

## Matching

`app.extraction.match_drug` (MED-34) matches a written medicine against the table: every
word of a name must be written in the text as it is or with a Russian case ending, so
"нурофена", "Нурофен Экспресс" and "ибупрофен 400 мг" all map to ibuprofen; the longest
name wins. Only real endings are accepted, so "Аторика" (etoricoxib) is not "Аторис" and
"Тералиджен" is not "Тералив".

A combination product is never mapped to one of its substances: a text with "плюс", "ко",
"Н" and similar words or a "+" ("Нурофен Плюс", "Ко-Диротон", "Энап-Н", "ибупрофен +
парацетамол"), or one that names two different substances, stays not recognised, so the
doctor sees that the check could not cover it.
After extraction a medicine or allergy without a match keeps its text, gets no substance
and is returned with `mapped: false`, which the screen shows as "не распознано".

## Test set and result

`backend/tests/test_drug_names.py`:

- 107 medicines written as in visit notes (brands and Russian generic names in different
  endings, with doses and forms, Latin and US names), at least two per substance:
  **107 of 107 map to the right substance** (target at least 95 %);
- 22 medicines outside our substances (Но-шпа, Найз, Аспирин, Амлодипин, Цефтриаксон, and
  Тералиджен and Аторика, which start like our names): all 22 stay unrecognised;
- 7 combination products (Ко-Диротон, Нурофен Плюс, Лозап плюс, Энап-Н, ...): all stay
  unrecognised;
- every name in the table maps to its own substance, so no two substances clash;
- in the database: names are added once, without case duplicates; through the extraction
  API a generic name and a brand are mapped, and "Найз 100 мг" is kept with `mapped: false`.

The test set was written together with the table, so it shows that the table and the
matching work as intended, not how often real notes use names missing from it. Names the
team meets in real notes or in the usability test should be added to both.

## Not done here

An RxNorm cache (`drugs.rxcui`) is not filled: RxNorm does not know Kazakhstan brands, and
our substances are fixed, so the table above is what maps names. It can be added when the
list of substances grows.

## Search for the prescription screen (MED-36)

`GET /drugs?q=&limit=10` (doctors only) finds a substance by any of its names, so the
doctor can pick the medicine to propose (FR-20). Every word of the query must start a word
of one of the names; case and ё/е do not matter. The whole name ranks first, then names
that start with the query, then the rest; a generic name wins over a brand of the same rank.
Each result has the substance, its Russian generic name, its class, the name that matched
(for example the brand "Нурофен") and the brands. An empty query lists the drugs by name.

`backend/tests/test_drugs.py`: brands, Russian, Latin and US names, the beginning of a name,
several words, an unknown medicine, access for doctors only, an answer under a second, and
the FR-20 acceptance: for 50 queries typed as the beginning of a generic name or a brand,
the intended drug is in the top three for at least 90 %.

The label sections used by the checks (FR-20) are not part of this answer yet; they come
with the knowledge base passages (MED-29).
