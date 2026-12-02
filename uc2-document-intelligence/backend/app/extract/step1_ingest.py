"""STEP 1 - INGEST  (Part 1: read the report)
WHAT: take one whole report PDF, fingerprint it, count its pages and note which pages
      already carry text and which are scanned images.
WHY:  re-running the same file must never duplicate data, and the next steps need to know
      which pages can be read directly and which need OCR.

Uses pypdf (pure Python). pdfplumber was dropped because it loads the compiled
cryptography package, which Windows Application Control blocks on some company laptops."""

import hashlib
from pathlib import Path

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Page, Report

# A page with fewer real characters than this is treated as a scan (no usable text layer).
MIN_TEXT_CHARS = 40


class IngestError(ValueError):
    """The file cannot be ingested as given."""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def ingest_report(session: Session, path: str | Path) -> Report:
    """Store one report and its pages. The same file content is stored only once."""
    path = Path(path)
    if not path.is_file():
        raise IngestError(f"File not found: {path}")
    if path.suffix.lower() != ".pdf":
        raise IngestError(f"Only PDF files are supported: {path.name}")

    sha = file_sha256(path)
    existing = session.scalars(select(Report).where(Report.sha256 == sha)).first()
    if existing is not None:
        return existing

    try:
        reader = PdfReader(path)
        pages = list(reader.pages)
    except Exception as exc:  # pypdf raises several types for broken files
        raise IngestError(f"Not a readable PDF: {path.name} ({exc})") from exc

    if not pages:
        raise IngestError(f"The PDF has no pages: {path.name}")
    report = Report(
        filename=path.name, sha256=sha, source_path=str(path.resolve()), page_count=len(pages)
    )
    for number, page in enumerate(pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:  # a damaged page: treat it like a scan and let OCR try
            text = ""
        chars = len("".join(text.split()))
        report.pages.append(
            Page(
                page_number=number, has_text_layer=chars >= MIN_TEXT_CHARS,
                char_count=chars, text=text,
            )
        )

    session.add(report)
    session.flush()
    return report
