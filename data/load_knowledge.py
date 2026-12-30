"""Build the knowledge base from DDInter 2.0 and openFDA labels (MED-29).

Run from the repository root after the migrations, the synthetic data generator (which
creates the drugs) and with Ollama running for the embeddings:

    set -a; . ./.env; set +a
    backend/.venv/bin/python data/load_knowledge.py

Steps, each can be switched off:
1. bring the curated starter rules and dose ranges up to date (`--no-curated`);
2. download the DDInter 2.0 files and load the rated interactions between our substances
   (`--no-ddinter`; `--ddinter-dir` reads files downloaded earlier);
3. download the newest openFDA label of every substance, cut it into passages and
   embed them with bge-m3 (`--no-labels`; `--no-embed` stores passages without vectors).

Nothing is downloaded at run time of the application: only this script reaches the
internet, and only public reference data, never patient data (NFR-08).
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import drug_names
from app import knowledge as kb
from app import models as m

DDINTER_URL = "https://ddinter2.scbdd.com/static/media/download/ddinter_downloads_code_{}.csv"
# ATC groups of the DDInter download page.
DDINTER_CODES = ["A", "B", "C", "D", "G", "H", "J", "L", "M", "N", "P", "R", "S", "V"]
OPENFDA_URL = "https://api.fda.gov/drug/label.json"


def download_ddinter(client: httpx.Client, folder: Path | None) -> list[kb.Pair]:
    pairs: list[kb.Pair] = []
    for code in DDINTER_CODES:
        name = f"ddinter_downloads_code_{code}.csv"
        if folder is not None:
            text = (folder / name).read_text(encoding="utf-8")
        else:
            response = client.get(DDINTER_URL.format(code))
            response.raise_for_status()
            text = response.text
        # Refuses a file without the DDInter columns or without rows (kb.KnowledgeError).
        pairs += kb.read_ddinter(io.StringIO(text), name)
    return pairs


def single_ingredient(label: dict, name: str) -> bool:
    """True for a label of the plain substance, not a combination product."""
    generic = " ".join(label.get("openfda", {}).get("generic_name", [])).lower()
    return name in generic and " and " not in generic and "," not in generic


# How each substance is given in outpatient care. A label for another route (paracetamol
# for infusion) describes other risks, so it is used only when no label has these.
ROUTES = {"salbutamol": {"RESPIRATORY (INHALATION)", "ORAL"}}
DEFAULT_ROUTES = {"ORAL"}


def outpatient_route(label: dict, ingredient: str) -> bool:
    routes = {route.upper() for route in label.get("openfda", {}).get("route", [])}
    return bool(routes & ROUTES.get(ingredient, DEFAULT_ROUTES))


def newest_label(client: httpx.Client, ingredient: str) -> dict | None:
    """The newest prescription label of the substance alone that has interaction text,
    for the outpatient route when there is one."""
    name = kb.US_NAMES.get(ingredient, ingredient)
    query = (
        f'openfda.generic_name:"{name}" AND openfda.product_type:"HUMAN PRESCRIPTION DRUG" '
        "AND _exists_:drug_interactions"
    )
    # Newest first, so that the 50 results always include the latest label.
    params = {"search": query, "sort": "effective_time:desc", "limit": 50}
    response = client.get(OPENFDA_URL, params=params)
    if response.status_code == 404:  # openFDA answers 404 when nothing matches
        return None
    response.raise_for_status()
    results = [r for r in response.json().get("results", []) if single_ingredient(r, name)]
    results = [r for r in results if outpatient_route(r, ingredient)] or results
    return max(results, key=lambda r: r.get("effective_time", ""), default=None)


def ollama_embedder(url: str, model: str):
    def embed(texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        with httpx.Client(base_url=url, timeout=300) as client:
            for start in range(0, len(texts), 32):
                response = client.post(
                    "/api/embed", json={"model": model, "input": texts[start : start + 32]}
                )
                response.raise_for_status()
                vectors += response.json()["embeddings"]
        return vectors

    return embed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-curated", action="store_true")
    parser.add_argument("--no-ddinter", action="store_true")
    parser.add_argument("--ddinter-dir", type=Path, help="Use downloaded DDInter CSV files")
    parser.add_argument("--include-unknown", action="store_true",
                        help="Also load pairs whose DDInter level is Unknown (informational)")
    parser.add_argument("--allow-mass-deactivation", action="store_true",
                        help="Allow switching off more than 5 rules and 10%% of DDInter rules")
    parser.add_argument("--no-labels", action="store_true")
    parser.add_argument("--no-embed", action="store_true")
    parser.add_argument("--report", type=Path, default=Path("docs/knowledge-base-load.json"))
    args = parser.parse_args(argv)

    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.error("DATABASE_URL must be set")
    ollama = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
    embed_model = os.environ.get("EMBED_MODEL", "bge-m3")
    today = datetime.now(UTC).date()
    summary: dict = {"loaded_at": today.isoformat()}

    engine = create_engine(url)
    with Session(engine) as session, httpx.Client(timeout=60, follow_redirects=True) as http:
        ingredients = list(session.scalars(select(m.Drug.ingredient).order_by(m.Drug.ingredient)))
        if not ingredients:
            parser.error("No drugs in the database. Run data/generate_synthetic.py first.")

        if not args.no_curated:
            kb.sync_curated(session)
            added = drug_names.sync_names(session)
            summary["curated"] = "synchronised"
            summary["drug_names_added"] = added
            print(f"Curated rules and dose ranges synchronised; {added} drug names added.")

        if not args.no_ddinter:
            version = f"download {today.isoformat()}" if args.ddinter_dir is None else "local files"
            try:
                pairs = download_ddinter(http, args.ddinter_dir)
                report = kb.load_ddinter(
                    session,
                    pairs,
                    version=version,
                    released=today,
                    include_unknown=args.include_unknown,
                    allow_mass_deactivation=args.allow_mass_deactivation,
                )
            except kb.KnowledgeError as error:
                print(f"DDInter not loaded, nothing changed: {error}", file=sys.stderr)
                return 2
            summary["ddinter"] = {
                "rows_read": len(pairs),
                "added": report.added,
                "updated": report.updated,
                "switched_off": report.deactivated,
                "by_level": report.by_level,
                "curated_switched_off": report.curated_switched_off,
                "ddinter_kept_off": report.ddinter_kept_off,
            }
            print(f"DDInter: {summary['ddinter']}")

        if not args.no_labels:
            sections: list[kb.LabelSection] = []
            missing = []
            for ingredient in ingredients:
                label = newest_label(http, ingredient)
                time.sleep(0.3)  # stay well below the openFDA rate limit
                if label is None:
                    missing.append(ingredient)
                    continue
                sections += kb.label_sections(ingredient, label)
            embed = None if args.no_embed else ollama_embedder(ollama, embed_model)
            counts = kb.load_labels(session, sections, embed=embed, checked=ingredients)
            summary["labels"] = {
                "passages": counts,
                "without_label": missing,
                "embedded": embed is not None,
            }
            with_passages = sum(1 for count in counts.values() if count)
            print(f"Labels: {sum(counts.values())} passages for {with_passages} substances; "
                  f"no label for {missing or 'none'}")

        session.commit()

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str) + "\n")
    print(f"Written {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
