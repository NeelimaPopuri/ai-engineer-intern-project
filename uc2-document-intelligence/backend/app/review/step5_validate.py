"""STEP 5 - VALIDATE  (Part 2: trust and use the data)
WHAT: check every extracted boring with engineering sanity rules and its confidence scores,
      and put anything doubtful on a review list for an engineer.
WHY:  extracted numbers must never be trusted blindly. A wrong depth or N value that slips
      into a site model is worse than a gap, so the system says exactly what to check and why.

Two kinds of review item:
  error  - a rule says the value is probably wrong (layers overlap, N = 250, water below
           the bottom of the hole, clay description with a sand symbol)
  check  - the value may be right but the extractor was not sure enough (confidence below
           REVIEW_THRESHOLD), or an important field was not found

Validation does not change any extracted value or confidence. Running it again rebuilds the
open review items, so it is safe to repeat; items an engineer has closed are kept."""

import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Boring, ReviewItem

ERROR, CHECK = "error", "check"

# Fields an engineer needs before the boring is usable; missing ones are reviewed.
REQUIRED_FIELDS = ["boring_id", "total_depth_ft", "surface_elev_ft", "date_drilled", "latitude", "longitude"]
# Fields that are often legitimately absent (e.g. no reading after drilling); not reviewed when missing.
OPTIONAL_FIELDS = ["project_no", "drill_method", "water_while_drilling_ft", "water_after_drilling_ft"]

# Terracon works in the US: rough bounding box of the US including Alaska, Hawaii, Puerto Rico
US_LAT = (17.0, 72.0)
US_LONG = (-180.0, -64.0)
ELEV_FT = (-300.0, 15000.0)  # Death Valley to the highest drilled sites
MAX_N = 100  # N above this is almost always a misread (refusal is written like 50/3")
DEPTH_TOLERANCE_FT = 0.05
EARLIEST_YEAR = 1940

# USCS first letter(s) -> word the soil description should contain
USCS_WORDS = {
    "C": "CLAY", "M": "SILT", "O": "ORGANIC", "S": "SAND", "G": "GRAVEL", "P": "PEAT",
}
USCS_MAJOR = {  # the main soil named by each symbol
    "CL": "C", "CH": "C", "CL-ML": "C", "ML": "M", "MH": "M", "OL": "O", "OH": "O", "PT": "P",
    "SW": "S", "SP": "S", "SM": "S", "SC": "S", "SC-SM": "S",
    "GW": "G", "GP": "G", "GM": "G", "GC": "G",
}


def _year(text: str | None) -> int | None:
    if not text:
        return None
    m = re.search(r"(\d{2,4})\s*$", text)
    if not m:
        return None
    y = int(m.group(1))
    return y + (1900 if y >= 40 else 2000) if y < 100 else y


def _main_soil_word(description: str) -> str | None:
    """The soil noun the description is about: the last soil word before the first comma,
    ignoring "with ..." modifiers (ASTM D2488 naming).
    'SANDY LEAN CLAY, tan' -> CLAY; 'CLAYEY SAND, gray' -> SAND; 'SAND with gravel' -> SAND."""
    head = re.split(r"\bWITH\b", description.split(",")[0].upper())[0]
    words = re.findall(r"[A-Z]+", head)
    for word in reversed(words):
        if word in USCS_WORDS.values():
            return word
    return None


def check_boring(boring: Boring, threshold: float | None = None) -> list[ReviewItem]:
    """Return review items for one boring. Pure logic over the loaded objects."""
    threshold = settings.review_threshold if threshold is None else threshold
    items: list[ReviewItem] = []

    def add(field, value, confidence, reason, severity, layer=None):
        items.append(ReviewItem(
            boring_pk=boring.id, layer_id=layer.id if layer is not None else None, field=field,
            value=None if value is None else str(value), confidence=confidence,
            reason=reason, severity=severity,
        ))

    conf = boring.field_confidence or {}

    # 1. Missing or low-confidence header fields
    for name in REQUIRED_FIELDS + OPTIONAL_FIELDS:
        value, c = getattr(boring, name), conf.get(name, 0.0)
        if value is None:
            if name in REQUIRED_FIELDS:
                add(name, None, 0.0, "not found on the page", CHECK)
        elif c < threshold:
            add(name, value, c, f"confidence {c:.2f} is below {threshold:.2f}", CHECK)

    # 2. Header sanity rules
    if boring.latitude is not None and not US_LAT[0] <= boring.latitude <= US_LAT[1]:
        add("latitude", boring.latitude, conf.get("latitude"), "outside the United States", ERROR)
    if boring.longitude is not None and not US_LONG[0] <= boring.longitude <= US_LONG[1]:
        hint = " (sign may be missing: US longitudes are negative)" if boring.longitude > 0 else ""
        add("longitude", boring.longitude, conf.get("longitude"), "outside the United States" + hint, ERROR)
    if boring.surface_elev_ft is not None and not ELEV_FT[0] <= boring.surface_elev_ft <= ELEV_FT[1]:
        add("surface_elev_ft", boring.surface_elev_ft, conf.get("surface_elev_ft"), "not a realistic elevation", ERROR)
    year = _year(boring.date_drilled)
    if boring.date_drilled and (year is None or not EARLIEST_YEAR <= year <= date.today().year):
        add("date_drilled", boring.date_drilled, conf.get("date_drilled"), "year is missing or not realistic", ERROR)
    for name in ("water_while_drilling_ft", "water_after_drilling_ft"):
        level = getattr(boring, name)
        if level is not None and boring.total_depth_ft is not None and not 0 <= level <= boring.total_depth_ft:
            add(name, level, conf.get(name), f"outside the boring (0 to {boring.total_depth_ft} ft)", ERROR)

    # 3. Layers
    layers = sorted(boring.layers, key=lambda l: l.top_ft)
    if not layers:
        add("layers", None, 0.0, "no layer rows were read from this log", ERROR)
    elif layers[0].top_ft > DEPTH_TOLERANCE_FT:
        add("layer.top_ft", layers[0].top_ft, layers[0].confidence,
            "first layer does not start at the surface (0 ft)", CHECK, layers[0])
    for above, below in zip(layers, layers[1:]):
        if below.top_ft < above.bottom_ft - DEPTH_TOLERANCE_FT:
            add("layer.top_ft", below.top_ft, below.confidence,
                f"overlaps the layer above, which ends at {above.bottom_ft} ft", ERROR, below)
        elif below.top_ft > above.bottom_ft + DEPTH_TOLERANCE_FT:
            add("layer.top_ft", below.top_ft, below.confidence,
                f"gap: the layer above ends at {above.bottom_ft} ft", ERROR, below)

    for layer in layers:
        if layer.n_value is not None and not 0 <= layer.n_value <= MAX_N:
            add("layer.n_value", layer.n_value, layer.confidence,
                f"N = {layer.n_value} is not realistic (expected 0 to {MAX_N})", ERROR, layer)
        if layer.uscs:
            expected = USCS_WORDS.get(USCS_MAJOR.get(layer.uscs.upper(), ""), None)
            named = _main_soil_word(layer.description)
            if expected and named and expected != named:
                add("layer.uscs", layer.uscs, layer.confidence,
                    f"symbol {layer.uscs} means {expected} but the description says {named}", ERROR, layer)
        if layer.confidence < threshold:
            reason = f"confidence {layer.confidence:.2f} is below {threshold:.2f}"
            if layer.notes:
                reason += f" ({layer.notes})"
            add("layer", f"{layer.top_ft}-{layer.bottom_ft} ft {layer.description}",
                layer.confidence, reason, CHECK, layer)
    return items


def validate_borings(session: Session, report_id: int | None = None) -> list[Boring]:
    """Rebuild the open review items for every boring and set its review status."""
    query = select(Boring)
    if report_id is not None:
        query = query.where(Boring.report_id == report_id)
    borings = list(session.scalars(query.order_by(Boring.report_id, Boring.id)))
    for boring in borings:
        closed = [i for i in boring.review_items if i.status != "open"]
        closed_keys = {(i.field, i.layer_id, i.reason) for i in closed}
        fresh = [i for i in check_boring(boring) if (i.field, i.layer_id, i.reason) not in closed_keys]
        boring.review_items = closed + fresh
        boring.review_status = "needs_review" if fresh else "auto_ok"
    session.flush()
    return borings
