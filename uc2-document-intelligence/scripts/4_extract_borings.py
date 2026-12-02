"""Run STEP 4 (extract, rules engine) on every boring-log page and print what was read.

Script 3 is kept free for OCR (pipeline step 3), which comes later.
Usage (from backend/):  .venv/Scripts/python.exe ../scripts/4_extract_borings.py [--redo]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db import SessionLocal, init_db  # noqa: E402
from app.extract.step4_rules import extract_borings  # noqa: E402


def main(redo: bool) -> None:
    init_db()
    with SessionLocal() as session:
        borings = extract_borings(session, redo=redo)
        if not borings:
            print("Nothing new to extract. Run scripts 1 and 2 first, or use --redo.")
            return
        for b in borings:
            missing = [k for k, v in b.field_confidence.items() if v == 0.0]
            print(f"\nBoring {b.boring_id or '?'}  (report {b.report_id}, page id {b.page_id})")
            print(f"  project {b.project_no}  lat/long {b.latitude}, {b.longitude}  "
                  f"elev {b.surface_elev_ft} ft  drilled {b.date_drilled}  method {b.drill_method}")
            print(f"  water: {b.water_while_drilling_ft} ft while drilling, "
                  f"{b.water_after_drilling_ft} ft after  |  total depth {b.total_depth_ft} ft")
            if missing:
                print(f"  NOT FOUND: {', '.join(missing)}")
            print(f"  {'top':>5} {'bottom':>6}  {'USCS':<5} {'sample':<6} {'blows':<9} {'N':>3} {'conf':>4}  description")
            for l in b.layers:
                print(f"  {l.top_ft:>5} {l.bottom_ft:>6}  {l.uscs or '-':<5} {l.sample_id or '-':<6} "
                      f"{l.blows or '-':<9} {l.n_value if l.n_value is not None else '-':>3} "
                      f"{l.confidence:>4.2f}  {l.description}" + (f"   [{l.notes}]" if l.notes else ""))
        session.commit()


if __name__ == "__main__":
    main(redo="--redo" in sys.argv)
