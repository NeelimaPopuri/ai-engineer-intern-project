import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.extract.step1_ingest import ingest_report
from app.extract.step2_classify import classify_pages
from app.extract.step4_rules import extract_boring_log, extract_borings
from app.models import Base, Boring, Layer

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


def test_sample_log_b1_is_read_exactly(session, sample_pdf):
    report = ingest_report(session, sample_pdf)
    classify_pages(session, report.id)
    borings = extract_borings(session, report.id)

    assert len(borings) == 1  # B-2 is a scan: it waits for OCR
    b = borings[0]
    assert (b.boring_id, b.project_no, b.date_drilled) == ("B-1", "EX-0001", "06/14/1998")
    assert (b.latitude, b.longitude, b.surface_elev_ft) == (39.0, -94.0, 905.0)
    assert b.drill_method == "Hollow Stem Auger"
    assert (b.water_while_drilling_ft, b.water_after_drilling_ft, b.total_depth_ft) == (8.5, 7.0, 20.0)
    assert [(l.top_ft, l.bottom_ft, l.uscs, l.sample_id, l.blows, l.n_value) for l in b.layers] == [
        (0.0, 2.5, "CL", "SS-1", "3-4-5", 9),
        (2.5, 8.0, "CL", "SS-2", "5-8-10", 18),
        (8.0, 14.0, "SC", "SS-3", "6-9-12", 21),
        (14.0, 20.0, "SP", "SS-4", "10-16-20", 36),
    ]
    assert all(l.confidence == 1.0 for l in b.layers)


def test_running_twice_does_not_duplicate(session, sample_pdf):
    report = ingest_report(session, sample_pdf)
    classify_pages(session, report.id)
    extract_borings(session, report.id)
    assert extract_borings(session, report.id) == []
    assert session.scalar(select(func.count()).select_from(Boring)) == 1
    assert session.scalar(select(func.count()).select_from(Layer)) == 4


def test_rows_on_one_line_with_uscs_inside_description():
    text = (
        "LOG OF BORING NO. B-7\nProject Number: 14-205  Ground Elevation: 812.5\n"
        "0.0    3.0    SILTY SAND, brown, loose (SM)    SS-1    2-3-4    7\n"
        "3.0    9.5    FAT CLAY, gray, stiff (CH)    ST-2\n"
        "9.5    15.0    LEAN CLAY, brown (CL)    SS-3    4-6-9    15\n"
    )
    d = extract_boring_log(text)
    assert d.fields["boring_id"] == "B-7"
    assert d.fields["project_no"] == "14-205"
    assert d.fields["surface_elev_ft"] == 812.5
    assert [(l.uscs, l.sample_id, l.n_value) for l in d.layers] == [
        ("SM", "SS-1", 7), ("CH", "ST-2", None), ("CL", "SS-3", 15),
    ]
    assert d.layers[0].description == "SILTY SAND, brown, loose"


def test_missing_n_is_computed_and_flagged():
    d = extract_boring_log("BORING B-3\n0.0\n5.0\nLEAN CLAY, brown\nCL\nSS-1\n4-5-6\n5.0\n10.0\nSAND, gray\nSP\n")
    first = d.layers[0]
    assert first.n_value == 11
    assert first.confidence == 0.9
    assert "computed" in first.notes[0]
    assert len(d.layers) == 2


def test_printed_n_that_disagrees_with_blows_is_flagged():
    d = extract_boring_log("BORING B-4\n0.0\n5.0\nLEAN CLAY\nCL\nSS-1\n4-5-6\n17\n")
    layer = d.layers[0]
    assert layer.n_value == 17  # keep what was printed; a person decides
    assert layer.confidence <= 0.6
    assert "!= 11" in layer.notes[0]


def test_missing_header_fields_get_zero_confidence():
    d = extract_boring_log("0.0\n4.0\nCLAY, brown\nCL\n")
    assert d.fields["boring_id"] is None
    assert d.field_confidence["boring_id"] == 0.0
    assert d.field_confidence["surface_elev_ft"] == 0.0
    assert d.fields["total_depth_ft"] == 4.0


def test_layer_without_uscs_is_lower_confidence():
    d = extract_boring_log("BORING B-5\n0.0\n2.0\nTOPSOIL, dark brown\n2.0\n6.0\nLEAN CLAY\nCL\n")
    assert d.layers[0].uscs is None
    assert d.layers[0].confidence == 0.8
    assert d.layers[1].uscs == "CL"


def test_rows_on_one_line_with_single_spaces_like_pypdf_7():
    text = (
        "BORING LOG NO. B-1\nTop (ft) Bottom (ft) Description USCS Sample Blows/6 in N\n"
        "0.0 2.5 LEAN CLAY, brown, moist, stiff CL SS-1 3-4-5 9\n"
        "2.5 8.0 SANDY LEAN CLAY, tan, moist, very stiff CL SS-2 5-8-10 18\n"
        "8.0 14.0 FILL, mixed clay and gravel\n"
        "14.0 20.0 POORLY GRADED SAND, gray, wet, dense SP SS-4 10-16-20 36"
    )
    d = extract_boring_log(text)
    assert [(l.top_ft, l.bottom_ft, l.uscs, l.sample_id, l.blows, l.n_value) for l in d.layers] == [
        (0.0, 2.5, "CL", "SS-1", "3-4-5", 9),
        (2.5, 8.0, "CL", "SS-2", "5-8-10", 18),
        (8.0, 14.0, None, None, None, None),
        (14.0, 20.0, "SP", "SS-4", "10-16-20", 36),
    ]
    assert d.layers[0].description == "LEAN CLAY, brown, moist, stiff"
    assert d.layers[2].description == "FILL, mixed clay and gravel"
