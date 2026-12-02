"""Run STEP 2 (classify) on every page that has no label yet, and print what was decided.

Usage (from backend/):  .venv/Scripts/python.exe ../scripts/2_classify_pages.py [--redo]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db import SessionLocal, init_db  # noqa: E402
from app.extract.step2_classify import classify_pages  # noqa: E402


def main(redo: bool) -> None:
    init_db()
    with SessionLocal() as session:
        pages = classify_pages(session, redo=redo)
        if not pages:
            print("Nothing to classify. Run 1_ingest_reports.py first, or use --redo.")
            return
        print(f"{'report':>6} {'page':>4}  {'type':<12} {'conf':>4}  clues")
        for p in pages:
            print(f"{p.report_id:>6} {p.page_number:>4}  {p.page_type:<12} "
                  f"{p.page_type_confidence:>4.2f}  {p.page_type_reasons}")
        session.commit()


if __name__ == "__main__":
    main(redo="--redo" in sys.argv)
