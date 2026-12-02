"""STEP 8 - EXPORT  (Part 2: trust and use the data)
WHAT: write the extracted data to CSV files: one row per boring, one row per layer, and the
      open review list. Every row says which report and page it came from.
WHY:  the data has to reach Terracon's tools. CSV opens in Excel and imports into gINT,
      OpenGround and GIS; DIGGS XML can follow once the fields are agreed.

Step 6 (store) is the database itself (models.py); step 7 (review screen) comes later."""

import csv
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Boring, Page, Report, ReviewItem

BORING_COLUMNS = [
    "report_file", "page", "boring_id", "project_no", "latitude", "longitude", "surface_elev_ft",
    "date_drilled", "drill_method", "water_while_drilling_ft", "water_after_drilling_ft",
    "total_depth_ft", "extractor", "text_source", "min_field_confidence", "review_status",
    "open_review_items",
]
LAYER_COLUMNS = [
    "report_file", "page", "boring_id", "top_ft", "bottom_ft", "description", "uscs",
    "sample_id", "blows", "n_value", "confidence", "notes", "open_review_items",
]
REVIEW_COLUMNS = [
    "report_file", "page", "boring_id", "severity", "field", "value", "confidence", "reason",
]


def _fmt(value):
    return "" if value is None else value


def export_csv(session: Session, out_dir: str | Path) -> dict[str, Path]:
    """Write borings.csv, layers.csv and review_items.csv into out_dir. Returns the paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {name: out_dir / f"{name}.csv" for name in ("borings", "layers", "review_items")}

    rows = session.execute(
        select(Boring, Page, Report)
        .join(Page, Boring.page_id == Page.id)
        .join(Report, Boring.report_id == Report.id)
        .order_by(Report.filename, Page.page_number)
    ).all()

    # utf-8-sig so Excel on Windows shows special characters correctly
    with (
        paths["borings"].open("w", newline="", encoding="utf-8-sig") as fb,
        paths["layers"].open("w", newline="", encoding="utf-8-sig") as fl,
        paths["review_items"].open("w", newline="", encoding="utf-8-sig") as fr,
    ):
        wb, wl, wr = csv.writer(fb), csv.writer(fl), csv.writer(fr)
        wb.writerow(BORING_COLUMNS)
        wl.writerow(LAYER_COLUMNS)
        wr.writerow(REVIEW_COLUMNS)
        for boring, page, report in rows:
            open_items: list[ReviewItem] = [i for i in boring.review_items if i.status == "open"]
            confidences = [v for v in (boring.field_confidence or {}).values() if v > 0]
            wb.writerow([_fmt(v) for v in [
                report.filename, page.page_number, boring.boring_id, boring.project_no,
                boring.latitude, boring.longitude, boring.surface_elev_ft, boring.date_drilled,
                boring.drill_method, boring.water_while_drilling_ft, boring.water_after_drilling_ft,
                boring.total_depth_ft, boring.extractor, page.text_source,
                min(confidences) if confidences else None, boring.review_status, len(open_items),
            ]])
            for layer in boring.layers:
                layer_items = sum(1 for i in open_items if i.layer_id == layer.id)
                wl.writerow([_fmt(v) for v in [
                    report.filename, page.page_number, boring.boring_id, layer.top_ft,
                    layer.bottom_ft, layer.description, layer.uscs, layer.sample_id, layer.blows,
                    layer.n_value, layer.confidence, layer.notes, layer_items,
                ]])
            for item in sorted(open_items, key=lambda i: (i.severity != "error", i.field)):
                wr.writerow([_fmt(v) for v in [
                    report.filename, page.page_number, boring.boring_id, item.severity,
                    item.field, item.value, item.confidence, item.reason,
                ]])
    return paths
