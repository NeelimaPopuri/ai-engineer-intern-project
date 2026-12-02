"""Run STEP 8 (export): write borings.csv, layers.csv and review_items.csv.

Default folder: data/exports (not committed to git).
Usage (from backend/):  .venv/Scripts/python.exe ../scripts/8_export_csv.py [folder]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db import SessionLocal, init_db  # noqa: E402
from app.review.step8_export import export_csv  # noqa: E402

DEFAULT_FOLDER = Path(__file__).resolve().parents[1] / "data" / "exports"


def main(folder: Path) -> None:
    init_db()
    with SessionLocal() as session:
        for name, path in export_csv(session, folder).items():
            rows = sum(1 for _ in path.open(encoding="utf-8-sig")) - 1
            print(f"{name:<13} {rows:>4} rows  ->  {path}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FOLDER)
