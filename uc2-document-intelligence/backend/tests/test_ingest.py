import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.extract.step1_ingest import IngestError, ingest_report
from app.models import Base, Page, Report

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "0_make_sample_report.py"


def _load_generator():
    spec = importlib.util.spec_from_file_location("make_sample", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


@pytest.fixture(scope="module")
def sample_pdf(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("samples") / "sample.pdf"
    return _load_generator().make_sample_report(out)


def test_ingest_counts_pages_and_finds_the_scanned_page(session, sample_pdf):
    report = ingest_report(session, sample_pdf)

    assert report.page_count == 4
    assert [p.page_number for p in report.pages] == [1, 2, 3, 4]
    assert [p.has_text_layer for p in report.pages] == [True, True, True, False]


def test_same_file_twice_is_stored_once(session, sample_pdf):
    first = ingest_report(session, sample_pdf)
    second = ingest_report(session, sample_pdf)

    assert first.id == second.id
    assert session.scalar(select(func.count()).select_from(Report)) == 1
    assert session.scalar(select(func.count()).select_from(Page)) == 4


def test_missing_file_is_rejected(session, tmp_path):
    with pytest.raises(IngestError, match="not found"):
        ingest_report(session, tmp_path / "nope.pdf")


def test_non_pdf_is_rejected(session, tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("hello")
    with pytest.raises(IngestError, match="Only PDF"):
        ingest_report(session, f)


def test_broken_pdf_is_rejected(session, tmp_path):
    f = tmp_path / "broken.pdf"
    f.write_bytes(b"this is not really a pdf")
    with pytest.raises(IngestError, match="Not a readable PDF"):
        ingest_report(session, f)
