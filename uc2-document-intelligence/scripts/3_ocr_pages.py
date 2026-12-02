"""Run STEP 3 (OCR) on every scanned page, then classify those pages again.

Needs Tesseract installed. On Windows set TESSERACT_CMD in .env if it is not in
C:\\Program Files\\Tesseract-OCR.
Usage (from backend/):  .venv/Scripts/python.exe ../scripts/3_ocr_pages.py [--redo]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db import SessionLocal, init_db  # noqa: E402
from app.extract.step2_classify import classify_pages  # noqa: E402
from app.extract.step3_read import OcrUnavailable, ocr_pages  # noqa: E402


def main(redo: bool) -> None:
    init_db()
    with SessionLocal() as session:
        try:
            pages = ocr_pages(session, redo=redo)
        except OcrUnavailable as exc:
            print(f"OCR not available: {exc}")
            return
        if not pages:
            print("No scanned pages waiting for OCR. Run scripts 1 and 2 first, or use --redo.")
            return
        classify_pages(session)
        for p in pages:
            first_lines = " | ".join(line for line in p.text.splitlines() if line.strip())[:90]
            print(f"report {p.report_id} page {p.page_number}: OCR {p.ocr_confidence:.0%} sure, "
                  f"{p.char_count} characters -> classified as {p.page_type}")
            print(f"    {first_lines}...")
        session.commit()


if __name__ == "__main__":
    main(redo="--redo" in sys.argv)
