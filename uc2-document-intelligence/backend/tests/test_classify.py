import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.extract.step1_ingest import ingest_report
from app.extract.step2_classify import (
    BORING_LOG, LAB_RESULTS, NEEDS_OCR, SITE_PLAN, TEXT, classify_pages, classify_text,
)
from app.models import Base

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "0_make_sample_report.py"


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


def test_sample_report_pages_get_the_right_labels(session, sample_pdf):
    report = ingest_report(session, sample_pdf)
    pages = classify_pages(session, report.id)

    assert [p.page_type for p in pages] == [TEXT, BORING_LOG, LAB_RESULTS, NEEDS_OCR]
    assert all(p.page_type_confidence >= 0.7 for p in pages)
    assert "BORING LOG" in pages[1].page_type_reasons


def test_narrative_that_mentions_borings_stays_text():
    text = (
        "Three borings were drilled at the site to depths of about 20 feet. "
        "Groundwater was observed in two of the borings. The soils consist of lean clay "
        "over sand. Recommendations for shallow foundations are presented in Section 5."
    )
    assert classify_text(text).page_type == TEXT


def test_log_of_boring_title_variant_is_a_boring_log():
    text = (
        "LOG OF BORING NO. B-7\nDepth (ft)  Description  Blows/6 in\n"
        "0-3  SILTY SAND, brown  4-5-6\nAuger refusal at 18 ft"
    )
    assert classify_text(text).page_type == BORING_LOG


def test_lab_page_that_names_borings_is_still_lab_results():
    text = (
        "SUMMARY OF LABORATORY RESULTS\nBoring Sample Depth Moisture (%) Dry Density (pcf)\n"
        "Atterberg Limits LL PL PI\nB-1 SS-1 1.0 18 104 38 19 19"
    )
    assert classify_text(text).page_type == LAB_RESULTS


def test_boring_location_plan_is_a_site_plan():
    text = "BORING LOCATION PLAN\nLegend: boring location\nNot to scale\nNorth arrow"
    assert classify_text(text).page_type == SITE_PLAN


def test_empty_or_tiny_text_needs_ocr():
    assert classify_text("").page_type == NEEDS_OCR
    assert classify_text("Page 4").page_type == NEEDS_OCR


def test_running_twice_does_not_change_labels_without_redo(session, sample_pdf):
    report = ingest_report(session, sample_pdf)
    classify_pages(session, report.id)
    again = classify_pages(session, report.id)
    # Only the needs_ocr page is looked at again (it may get text from OCR later)
    assert [p.page_number for p in again] == [4]
