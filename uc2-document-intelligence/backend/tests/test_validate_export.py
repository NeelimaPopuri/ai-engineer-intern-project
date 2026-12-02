import csv
import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.extract.step1_ingest import ingest_report
from app.extract.step2_classify import classify_pages
from app.extract.step4_rules import extract_borings
from app.models import Base, Boring, Layer, Page, Report
from app.review.step5_validate import CHECK, ERROR, _main_soil_word, check_boring, validate_borings
from app.review.step8_export import export_csv

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "0_make_sample_report.py"
GOOD_FIELDS = dict(
    boring_id="B-9", project_no="EX-1", latitude=39.0, longitude=-94.0, surface_elev_ft=900.0,
    date_drilled="06/14/1998", drill_method="Auger", water_while_drilling_ft=8.0,
    water_after_drilling_ft=None, total_depth_ft=20.0,
)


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


def _boring(session, layers, **changes) -> Boring:
    """A boring stored in the database with good values, changed as the test needs."""
    report = Report(filename="t.pdf", sha256=str(id(layers)), source_path="t.pdf", page_count=1)
    page = Page(page_number=1, has_text_layer=True, char_count=100, text="")
    report.pages.append(page)
    session.add(report)
    session.flush()
    fields = {**GOOD_FIELDS, **changes}
    boring = Boring(
        report_id=report.id, page_id=page.id, extractor="rules",
        field_confidence={k: 0.9 for k, v in fields.items() if v is not None}, **fields,
    )
    boring.layers = [
        Layer(top_ft=t, bottom_ft=b, description=d, uscs=u, n_value=n, confidence=c)
        for t, b, d, u, n, c in layers
    ]
    session.add(boring)
    session.flush()
    return boring


GOOD_LAYERS = [
    (0.0, 5.0, "LEAN CLAY, brown", "CL", 9, 1.0),
    (5.0, 12.0, "SANDY LEAN CLAY, tan", "CL", 15, 1.0),
    (12.0, 20.0, "CLAYEY SAND, gray", "SC", 22, 1.0),
]


def _reasons(items, severity=None):
    return [f"{i.field}: {i.reason}" for i in items if severity is None or i.severity == severity]


def test_a_clean_boring_has_nothing_to_review(session):
    assert check_boring(_boring(session, GOOD_LAYERS)) == []


def test_overlap_and_gap_between_layers_are_errors(session):
    layers = [
        (0.0, 5.0, "LEAN CLAY", "CL", 9, 1.0),
        (4.0, 12.0, "LEAN CLAY", "CL", 12, 1.0),  # starts inside the layer above
        (13.0, 20.0, "CLAYEY SAND", "SC", 20, 1.0),  # 1 ft gap
    ]
    reasons = _reasons(check_boring(_boring(session, layers)), ERROR)
    assert any("overlaps" in r for r in reasons)
    assert any("gap" in r for r in reasons)


def test_unrealistic_n_value_is_an_error(session):
    layers = [(0.0, 5.0, "LEAN CLAY", "CL", 250, 1.0)]
    assert any("N = 250" in r for r in _reasons(check_boring(_boring(session, layers, total_depth_ft=5.0)), ERROR))


def test_uscs_symbol_that_contradicts_description_is_an_error(session):
    layers = [(0.0, 5.0, "LEAN CLAY, brown", "SP", 9, 1.0)]  # SP is sand
    reasons = _reasons(check_boring(_boring(session, layers, total_depth_ft=5.0)), ERROR)
    assert any("SP means SAND but the description says CLAY" in r for r in reasons)


def test_main_soil_word_is_the_noun_not_the_adjective():
    assert _main_soil_word("SANDY LEAN CLAY, tan, moist") == "CLAY"
    assert _main_soil_word("CLAYEY SAND, gray, wet") == "SAND"
    assert _main_soil_word("POORLY GRADED SAND with gravel, gray") == "SAND"
    assert _main_soil_word("FILL, mixed") is None


def test_positive_longitude_hints_at_missing_minus_sign(session):
    reasons = _reasons(check_boring(_boring(session, GOOD_LAYERS, longitude=94.0)), ERROR)
    assert any("sign may be missing" in r for r in reasons)


def test_water_below_the_hole_and_bad_year_are_errors(session):
    b = _boring(session, GOOD_LAYERS, water_while_drilling_ft=35.0, date_drilled="06/14/2087")
    reasons = _reasons(check_boring(b), ERROR)
    assert any("water_while_drilling_ft" in r for r in reasons)
    assert any("date_drilled" in r for r in reasons)


def test_missing_required_field_and_low_confidence_layer_are_checks(session):
    layers = [(0.0, 20.0, "LEAN CLAY", "CL", 9, 0.6)]
    items = check_boring(_boring(session, layers, surface_elev_ft=None))
    checks = _reasons(items, CHECK)
    assert any("surface_elev_ft: not found" in r for r in checks)
    assert any(r.startswith("layer: confidence 0.60") for r in checks)
    assert _reasons(items, ERROR) == []


def test_missing_optional_field_is_not_reviewed(session):
    b = _boring(session, GOOD_LAYERS, water_after_drilling_ft=None, drill_method=None)
    assert check_boring(b) == []


def test_validate_is_safe_to_repeat_and_keeps_closed_items(session):
    b = _boring(session, [(0.0, 20.0, "LEAN CLAY", "CL", 9, 0.6)])
    validate_borings(session)
    assert b.review_status == "needs_review" and len(b.review_items) == 1
    b.review_items[0].status = "accepted"  # an engineer checked it
    validate_borings(session)
    validate_borings(session)
    assert len(b.review_items) == 1 and b.review_items[0].status == "accepted"
    assert b.review_status == "auto_ok"


def test_sample_report_validates_and_exports(session, sample_pdf, tmp_path):
    report = ingest_report(session, sample_pdf)
    classify_pages(session, report.id)
    extract_borings(session, report.id)
    borings = validate_borings(session)
    assert [(b.boring_id, b.review_status) for b in borings] == [("B-1", "auto_ok")]

    paths = export_csv(session, tmp_path)
    with paths["borings"].open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["boring_id"] == "B-1" and rows[0]["page"] == "2"
    assert rows[0]["review_status"] == "auto_ok"
    with paths["layers"].open(encoding="utf-8-sig") as f:
        layers = list(csv.DictReader(f))
    assert [l["n_value"] for l in layers] == ["9", "18", "21", "36"]
    assert all(l["report_file"] == sample_pdf.name for l in layers)
    with paths["review_items"].open(encoding="utf-8-sig") as f:
        assert list(csv.DictReader(f)) == []
