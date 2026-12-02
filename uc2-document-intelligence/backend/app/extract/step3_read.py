"""STEP 3 - READ TEXT (OCR)  (Part 1: read the report)
WHAT: for pages with no text layer (scans), take the page image out of the PDF and read it
      with Tesseract OCR. Store the text and how sure Tesseract was (0 to 1).
WHY:  most historical reports are scans. Without OCR, every page from before the PDF era
      is invisible to the extractor.

Why Tesseract: it is free, open source, and runs on the laptop, so report pages never leave
the machine and there is no cost per page. It is strong on typed scans and weak on
handwriting, faint copies and rotated pages; those pages get low OCR confidence, go to
review, and are the pages the Claude engine will handle later."""

from pathlib import Path

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Page, Report
from .step1_ingest import MIN_TEXT_CHARS

# --psm 6: treat the page as one uniform block of text, which keeps table rows on one line
TESSERACT_CONFIG = "--psm 6"
MIN_OCR_WIDTH = 1700  # upscale small scans; Tesseract reads best at about 300 dpi
WINDOWS_DEFAULT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")


class OcrUnavailable(RuntimeError):
    """Tesseract is not installed, not found, or blocked."""


def _tesseract():
    """Return the pytesseract module pointed at the right tesseract.exe, or explain why not."""
    import pytesseract

    if settings.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
    elif WINDOWS_DEFAULT.exists():
        pytesseract.pytesseract.tesseract_cmd = str(WINDOWS_DEFAULT)
    try:
        pytesseract.get_tesseract_version()
    except Exception as exc:  # not installed, wrong path, or blocked by the OS
        raise OcrUnavailable(
            "Tesseract could not be started. Install it (UB Mannheim build on Windows) and set "
            f"TESSERACT_CMD in .env to the full path of tesseract.exe. Details: {exc}"
        ) from exc
    return pytesseract


def page_image(pdf_path: str | Path, page_number: int):
    """The largest picture on the page. A scanned page is one picture covering the page."""
    page = PdfReader(pdf_path).pages[page_number - 1]
    images = list(page.images)
    if not images:
        return None
    best = max(images, key=lambda im: im.image.width * im.image.height)
    image = best.image.convert("L")  # greyscale reads better and faster
    if image.width < MIN_OCR_WIDTH:
        scale = MIN_OCR_WIDTH / image.width
        image = image.resize((MIN_OCR_WIDTH, round(image.height * scale)))
    return image


def ocr_image(image) -> tuple[str, float]:
    """Read one image. Returns the text and Tesseract's mean word confidence (0 to 1)."""
    tess = _tesseract()
    text = tess.image_to_string(image, config=TESSERACT_CONFIG)
    data = tess.image_to_data(image, config=TESSERACT_CONFIG, output_type=tess.Output.DICT)
    confs = [float(c) for c, w in zip(data["conf"], data["text"]) if w.strip() and float(c) >= 0]
    confidence = round(sum(confs) / len(confs) / 100, 2) if confs else 0.0
    return text, confidence


def ocr_pages(session: Session, report_id: int | None = None, redo: bool = False) -> list[Page]:
    """OCR every page without a usable text layer. Afterwards the page is ready to classify."""
    query = select(Page).where(Page.has_text_layer.is_(False))
    if report_id is not None:
        query = query.where(Page.report_id == report_id)
    if not redo:
        query = query.where(Page.text_source != "ocr")
    done: list[Page] = []
    for page in session.scalars(query.order_by(Page.report_id, Page.page_number)):
        report = session.get(Report, page.report_id)
        image = page_image(report.source_path, page.page_number)
        if image is None:
            page.text, page.ocr_confidence = "", 0.0  # nothing to read: leave for review
        else:
            page.text, page.ocr_confidence = ocr_image(image)
        page.text_source = "ocr"
        page.char_count = len("".join(page.text.split()))
        if page.char_count < MIN_TEXT_CHARS:
            page.ocr_confidence = 0.0
        page.page_type = None  # classify again now that there is text
        done.append(page)
    session.flush()
    return done
