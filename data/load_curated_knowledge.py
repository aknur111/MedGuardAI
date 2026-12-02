"""Load the curated starter rules and dose ranges into the database (MED-20).

Run it once after the drugs exist, for example after the synthetic data generator:

    DATABASE_URL=... backend/.venv/bin/python data/load_curated_knowledge.py

The set is replaced by the DDInter and label loader (MED-29) when that exists.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.safety_data import seed_curated  # noqa: E402


def main() -> None:
    engine = create_engine(os.environ["DATABASE_URL"])
    with Session(engine) as session:
        rules, limits = seed_curated(session)
        session.commit()
    print(f"Added {rules} rules and {limits} dose ranges.")


if __name__ == "__main__":
    main()
