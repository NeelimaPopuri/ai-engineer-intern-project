"""STEP 4 - EXTRACT FIELDS, rules engine  (Part 1: read the report)
WHAT: turn the text of one boring-log page into a boring (ID, project, location, date,
      method, water levels) and its layers (depths, soil description, USCS symbol, sample,
      SPT blow counts, N value). Every value gets a confidence score.
WHY:  this is the data Stage1, Compass and 3D site models need, and it is what engineers
      type by hand today.

Method: free and explainable. Header fields come from labelled patterns such as
"Surface Elev.: 905.0 ft". The table is split into cells (one per line, or separated by
two or more spaces; a whole row on one line with single spaces is split by a row pattern)
and read row by row: top depth, bottom depth, description, USCS, then optional sample,
blows and N. Different pypdf versions lay the same table out in each of these ways. Logs that do not fit these patterns get low
confidence and go to review; the Claude engine (step4_claude.py, later) handles them."""

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Boring, Layer, Page
from .step2_classify import BORING_LOG

USCS = r"(?:CL-ML|SC-SM|GW|GP|GM|GC|SW|SP|SM|SC|ML|CL|OL|MH|CH|OH|PT)"
NUM = r"-?\d+(?:\.\d+)?"

HEADER_PATTERNS: dict[str, str] = {
    "boring_id": r"(?:LOG\s+OF\s+BORING|BORING\s+LOG|BORING)\s*(?:NO\.?|NUMBER)?\s*[:#]?\s*([A-Z]{1,3}-?\d+[A-Z]?)\b",
    "project_no": r"Project\s*(?:No\.?|Number|#)\s*[:#]?\s*([A-Z0-9][A-Z0-9.\-]*)",
    "latitude": rf"\bLat(?:itude)?\.?\s*[:=]?\s*({NUM})",
    "longitude": rf"\bLong(?:itude)?\.?\s*[:=]?\s*({NUM})",
    "surface_elev_ft": rf"(?:Surface|Ground|Grnd\.?)\s*Elev(?:ation|\.)?\s*[:=]?\s*({NUM})",
    "date_drilled": r"Date\s*(?:Drilled|Started|Completed)?\s*[:=]?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
    "drill_method": r"(?:Drill(?:ing)?\s*)?Method\s*[:=]?\s*([A-Za-z][A-Za-z\- ]*?)(?=\s{2,}|\s+Hammer|\n|$)",
    "water_while_drilling_ft": rf"({NUM})\s*(?:ft|feet|')?\s*(?:while|during)\s+drilling",
    "water_after_drilling_ft": rf"({NUM})\s*(?:ft|feet|')?\s*(?:after|upon\s+completion|at\s+completion)",
}
FLOAT_FIELDS = {"latitude", "longitude", "surface_elev_ft", "water_while_drilling_ft", "water_after_drilling_ft"}

RE_NUMBER = re.compile(rf"^{NUM}$")
RE_USCS_ONLY = re.compile(rf"^{USCS}$")
RE_USCS_IN_DESC = re.compile(rf"\(({USCS})\)\s*$")  # "LEAN CLAY, brown (CL)"
RE_SAMPLE = re.compile(r"^(?:SS|ST|AU|CS|RC|HS|BS|S|U)-?\d+[A-Z]?$", re.IGNORECASE)
RE_BLOWS = re.compile(r"^\d+(?:-\d+){1,3}$|^\d+/\d+\"?$")  # 3-4-5, 50/3"
RE_INT = re.compile(r"^\d+$")
RE_DESC = re.compile(r"[A-Za-z]{3,}")
SAMPLE = r"(?:SS|ST|AU|CS|RC|HS|BS|S|U)-?\d+[A-Z]?"
BLOWS = r"(?:\d+(?:-\d+){1,3}|\d+/\d+\"?)"
# A whole layer row on one line, cells separated by single spaces:
# "0.0 2.5 LEAN CLAY, brown, moist, stiff CL SS-1 3-4-5 9"
RE_ROW_LINE = re.compile(
    rf"^\s*({NUM})\s+({NUM})\s+(.*?[A-Za-z].*?)"
    rf"(?:\s+({USCS})|\s*\(({USCS})\))?"
    rf"(?:\s+({SAMPLE}))?"
    rf"(?:\s+({BLOWS})(?:\s+(\d+))?)?\s*$",
    re.IGNORECASE,
)


@dataclass
class LayerData:
    top_ft: float
    bottom_ft: float
    description: str
    uscs: str | None = None
    sample_id: str | None = None
    blows: str | None = None
    n_value: int | None = None
    confidence: float = 1.0
    notes: list[str] = field(default_factory=list)


@dataclass
class BoringData:
    fields: dict[str, object] = field(default_factory=dict)
    field_confidence: dict[str, float] = field(default_factory=dict)
    layers: list[LayerData] = field(default_factory=list)


def _cells(text: str) -> list[str]:
    """Split page text into table cells: one per line, separated by 2+ spaces, or (for a
    whole row on one line with single spaces) split by the row pattern."""
    cells: list[str] = []
    for line in text.splitlines():
        row = RE_ROW_LINE.match(line) if "  " not in line.strip() else None
        if row:
            top, bottom, desc, uscs, uscs_in_brackets, sample, blows, n = row.groups()
            uscs = uscs or uscs_in_brackets
            cells.extend(c for c in (top, bottom, desc.strip(), uscs and uscs.upper(),
                                     sample, blows, n) if c)
            continue
        cells.extend(c.strip() for c in re.split(r"\s{2,}|\t", line) if c.strip())
    return cells


def _n_from_blows(blows: str) -> int | None:
    """SPT N = blows for the 2nd + 3rd 6-inch intervals. Refusal like 50/3" has no N."""
    parts = blows.split("-")
    if len(parts) >= 3 and all(p.isdigit() for p in parts):
        return int(parts[1]) + int(parts[2])
    return None


def _row_starts(cells: list[str], k: int) -> bool:
    """True when cells[k:] look like the start of a layer row: top, bottom (> top), description."""
    if k + 2 >= len(cells):
        return False
    a, b, desc = cells[k], cells[k + 1], cells[k + 2]
    return bool(
        RE_NUMBER.match(a) and RE_NUMBER.match(b) and RE_DESC.search(desc) and float(b) > float(a)
    )


def _read_layers(cells: list[str]) -> list[LayerData]:
    layers: list[LayerData] = []
    i = 0
    while i < len(cells):
        if not _row_starts(cells, i):
            i += 1
            continue
        top, bottom, desc = float(cells[i]), float(cells[i + 1]), cells[i + 2]
        layer = LayerData(top_ft=top, bottom_ft=bottom, description=desc)
        j = i + 3

        embedded = RE_USCS_IN_DESC.search(desc)  # "LEAN CLAY, brown (CL)"
        if embedded:
            layer.uscs = embedded.group(1)
            layer.description = desc[: embedded.start()].rstrip(" ,")
        if j < len(cells) and RE_USCS_ONLY.match(cells[j]):
            layer.uscs = cells[j]
            j += 1
        if j < len(cells) and RE_SAMPLE.match(cells[j]):
            layer.sample_id = cells[j].upper()
            j += 1
        if j < len(cells) and RE_BLOWS.match(cells[j]):
            layer.blows = cells[j]
            j += 1
            # The N value is a whole number after the blows, unless that cell starts the next row
            if j < len(cells) and RE_INT.match(cells[j]) and not _row_starts(cells, j):
                layer.n_value = int(cells[j])
                j += 1

        _score_layer(layer)
        layers.append(layer)
        i = j
    return layers


def _score_layer(layer: LayerData) -> None:
    if layer.uscs is None:
        layer.confidence -= 0.2
        layer.notes.append("no USCS symbol found")
    if layer.blows:
        expected = _n_from_blows(layer.blows)
        if layer.n_value is None and expected is not None:
            layer.n_value = expected
            layer.confidence -= 0.1
            layer.notes.append(f"N not printed; computed {expected} from blows")
        elif layer.n_value is not None and expected is not None and layer.n_value != expected:
            layer.confidence -= 0.4
            layer.notes.append(f"printed N {layer.n_value} != {expected} from blows {layer.blows}")
    layer.confidence = round(max(layer.confidence, 0.0), 2)


def extract_boring_log(text: str) -> BoringData:
    """Read one boring-log page. Pure function: no database, easy to test."""
    data = BoringData()
    for name, pattern in HEADER_PATTERNS.items():
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            data.fields[name] = None
            data.field_confidence[name] = 0.0
            continue
        raw = match.group(1).strip()
        data.fields[name] = float(raw) if name in FLOAT_FIELDS else raw
        data.field_confidence[name] = 0.9  # a labelled match; validation adjusts it later

    if re.search(r"\b(dry|no\s+(free\s+)?water)\b", text, re.IGNORECASE) and data.fields["water_while_drilling_ft"] is None:
        data.field_confidence["water_while_drilling_ft"] = 0.8  # "dry" is an answer, not a gap

    data.layers = _read_layers(_cells(text))
    data.fields["total_depth_ft"] = max((l.bottom_ft for l in data.layers), default=None)
    data.field_confidence["total_depth_ft"] = 0.9 if data.layers else 0.0
    return data


def _apply_ocr_confidence(data: BoringData, ocr_confidence: float) -> None:
    """Values read through OCR can be no surer than the OCR itself."""
    data.field_confidence = {k: round(v * ocr_confidence, 2) for k, v in data.field_confidence.items()}
    for layer in data.layers:
        layer.confidence = round(layer.confidence * ocr_confidence, 2)
        layer.notes.append(f"read by OCR ({ocr_confidence:.0%} sure)")


def extract_borings(session: Session, report_id: int | None = None, redo: bool = False) -> list[Boring]:
    """Run the rules extractor on boring-log pages that have not been extracted yet."""
    query = select(Page).where(Page.page_type == BORING_LOG)
    if report_id is not None:
        query = query.where(Page.report_id == report_id)
    saved: list[Boring] = []
    for page in session.scalars(query.order_by(Page.report_id, Page.page_number)):
        existing = session.scalars(select(Boring).where(Boring.page_id == page.id)).first()
        if existing is not None:
            if not redo:
                continue
            session.delete(existing)
            session.flush()
        data = extract_boring_log(page.text)
        if page.text_source == "ocr":
            _apply_ocr_confidence(data, page.ocr_confidence or 0.0)
        boring = Boring(
            report_id=page.report_id, page_id=page.id, extractor="rules",
            field_confidence=data.field_confidence, **data.fields,
        )
        boring.layers = [
            Layer(
                top_ft=l.top_ft, bottom_ft=l.bottom_ft, description=l.description, uscs=l.uscs,
                sample_id=l.sample_id, blows=l.blows, n_value=l.n_value,
                confidence=l.confidence, notes="; ".join(l.notes) or None,
            )
            for l in data.layers
        ]
        session.add(boring)
        saved.append(boring)
    session.flush()
    return saved
