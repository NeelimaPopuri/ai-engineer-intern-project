import importlib.util
import shutil
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.extract import step3_read
from app.extract.step1_ingest import ingest_report
from app.extract.step2_classify import BORING_LOG, NEEDS_OCR, classify_pages
from app.extract.step3_read import OcrUnavailable, ocr_pages
from app.extract.step4_rules import extract_borings
from app.models import Base

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "0_make_sample_report.py"


def _tesseract_available() -> bool:
    try:
        step3_read._tesseract()
        return True
    except (OcrUnavailable, ImportError):
        return False


needs_tesseract = pytest.mark.skipif(not _tesseract_available(), reason="Tesseract not installed")


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


@pytest.fixture(scope="module")
def sample_pdf(tmp_path_factory) -> Path:
    spec = importlib.util.spec_from_file_location("make_sample", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.make_sample_report(tmp_path_factory.mktemp("samples") / "sample.pdf")


def test_scanned_page_image_is_found(sample_pdf):
    image = step3_read.page_image(sample_pdf, 4)
    assert image is not None and image.width >= step3_read.MIN_OCR_WIDTH
    assert step3_read.page_image(sample_pdf, 2) is None  # a text page has no picture


def test_ocr_flow_without_tesseract(session, sample_pdf, monkeypatch):
    """The pipeline logic, with Tesseract replaced by a fake that returns known text."""
    fake_text = (
        "BORING LOG NO. B-2\nWater Level: 11.0 ft while drilling\n"
        "0.0 4.0 FAT CLAY, dark brown, moist, firm CH SS-1 2-3-4 7\n"
        "4.0 12.0 LEAN CLAY, brown, moist, stiff CL SS-2 4-6-7 13\n"
    )
    monkeypatch.setattr(step3_read, "ocr_image", lambda image: (fake_text, 0.8))

    report = ingest_report(session, sample_pdf)
    classify_pages(session, report.id)
    pages = ocr_pages(session, report.id)
    classify_pages(session, report.id)

    assert [p.page_number for p in pages] == [4]
    assert pages[0].text_source == "ocr" and pages[0].page_type == BORING_LOG
    b2 = [b for b in extract_borings(session, report.id) if b.boring_id == "B-2"][0]
    assert [l.n_value for l in b2.layers] == [7, 13]
    assert all(l.confidence == 0.8 for l in b2.layers)  # 1.0 x OCR 0.8
    assert "read by OCR" in b2.layers[0].notes
    assert b2.field_confidence["boring_id"] == 0.72  # 0.9 x 0.8


def test_ocr_runs_once_unless_redo(session, sample_pdf, monkeypatch):
    monkeypatch.setattr(step3_read, "ocr_image", lambda image: ("BORING LOG NO. B-2 " * 5, 0.9))
    report = ingest_report(session, sample_pdf)
    assert len(ocr_pages(session, report.id)) == 1
    assert ocr_pages(session, report.id) == []
    assert len(ocr_pages(session, report.id, redo=True)) == 1


def test_blank_ocr_result_stays_needs_ocr(session, sample_pdf, monkeypatch):
    monkeypatch.setattr(step3_read, "ocr_image", lambda image: ("", 0.0))
    report = ingest_report(session, sample_pdf)
    ocr_pages(session, report.id)
    pages = classify_pages(session, report.id)
    assert pages[-1].page_type == NEEDS_OCR and pages[-1].ocr_confidence == 0.0


@needs_tesseract
def test_real_tesseract_reads_scanned_log_b2(session, sample_pdf):
    report = ingest_report(session, sample_pdf)
    classify_pages(session, report.id)
    ocr_pages(session, report.id)
    classify_pages(session, report.id)
    borings = {b.boring_id: b for b in extract_borings(session, report.id)}

    assert set(borings) == {"B-1", "B-2"}
    b2 = borings["B-2"]
    assert b2.water_while_drilling_ft == 11.0
    assert [(l.top_ft, l.bottom_ft, l.uscs, l.n_value) for l in b2.layers] == [
        (0.0, 4.0, "CH", 7), (4.0, 12.0, "CL", 13), (12.0, 15.0, "SM", 8),
    ]
