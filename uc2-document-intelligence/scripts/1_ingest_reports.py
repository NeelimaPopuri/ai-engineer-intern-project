"""Run STEP 1 (ingest) on every PDF in a folder (default: data/samples).

Usage (from backend/):  .venv/Scripts/python.exe ../scripts/1_ingest_reports.py [folder]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db import SessionLocal, init_db  # noqa: E402
from app.extract.step1_ingest import IngestError, ingest_report  # noqa: E402

DEFAULT_FOLDER = Path(__file__).resolve().parents[1] / "data" / "samples"


def main(folder: Path) -> None:
    init_db()
    pdfs = sorted(folder.glob("*.pdf"))
    if not pdfs:
        print(f"No PDF files in {folder}")
        return
    with SessionLocal() as session:
        for pdf in pdfs:
            try:
                report = ingest_report(session, pdf)
            except IngestError as exc:
                print(f"SKIP  {pdf.name}: {exc}")
                continue
            scans = [p.page_number for p in report.pages if not p.has_text_layer]
            print(
                f"OK    {report.filename}: {report.page_count} pages, "
                f"report id {report.id}, pages needing OCR: {scans or 'none'}"
            )
        session.commit()


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FOLDER)
