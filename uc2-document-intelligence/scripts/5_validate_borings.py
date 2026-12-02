"""Run STEP 5 (validate) on every boring and print the review list.

Usage (from backend/):  .venv/Scripts/python.exe ../scripts/5_validate_borings.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db import SessionLocal, init_db  # noqa: E402
from app.review.step5_validate import validate_borings  # noqa: E402


def main() -> None:
    init_db()
    with SessionLocal() as session:
        borings = validate_borings(session)
        if not borings:
            print("No borings yet. Run scripts 1 to 4 first.")
            return
        for b in borings:
            open_items = [i for i in b.review_items if i.status == "open"]
            print(f"Boring {b.boring_id or '?'} (report {b.report_id}): {b.review_status}, "
                  f"{len(open_items)} item(s) to review")
            for i in sorted(open_items, key=lambda i: i.severity != "error"):
                print(f"   [{i.severity:<5}] {i.field:<24} {str(i.value or '-')[:40]:<40}  {i.reason}")
        ok = sum(b.review_status == "auto_ok" for b in borings)
        print(f"\n{ok} of {len(borings)} borings passed every check without review.")
        session.commit()


if __name__ == "__main__":
    main()
