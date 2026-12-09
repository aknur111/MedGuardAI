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
word of a name must start a word of the text, allowing a changed ending, so "нурофена",
"Нурофен Экспресс" and "ибупрофен 400 мг" all map to ibuprofen; the longest name wins.
After extraction a medicine or allergy without a match keeps its text, gets no substance
and is returned with `mapped: false`, which the screen shows as "не распознано".

## Test set and result

`backend/tests/test_drug_names.py`:

- 107 medicines written as in visit notes (brands and Russian generic names in different
  endings, with doses and forms, Latin and US names), at least two per substance:
  **107 of 107 map to the right substance** (target at least 95 %);
- 20 medicines outside our substances (Но-шпа, Найз, Аспирин, Амлодипин, Цефтриаксон, ...):
  all 20 stay unrecognised;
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
