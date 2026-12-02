"""Database tables: reports and pages so far; borings, strata and samples follow later."""

from datetime import datetime, timezone

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Report(Base):
    """One geotechnical report PDF, stored once per unique file content."""

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    source_path: Mapped[str] = mapped_column(String(500))  # where the PDF was read from
    page_count: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default="ingested")
    ingested_at: Mapped[datetime] = mapped_column(default=_now)

    pages: Mapped[list["Page"]] = relationship(
        back_populates="report", cascade="all, delete-orphan", order_by="Page.page_number"
    )


class Page(Base):
    """One page of a report, with its text and (after classify) its page type."""

    __tablename__ = "pages"
    __table_args__ = (UniqueConstraint("report_id", "page_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"))
    page_number: Mapped[int]  # 1-based, as a person would say it
    has_text_layer: Mapped[bool]  # False = scanned image, needs OCR in step 3
    char_count: Mapped[int]
    text: Mapped[str] = mapped_column(Text, default="")
    text_source: Mapped[str] = mapped_column(String(10), default="pdf")  # "pdf" or "ocr"
    ocr_confidence: Mapped[float | None] = mapped_column(default=None)  # 0 to 1, OCR pages only
    # Filled in by the classify step: boring_log, lab_results, site_plan, text, needs_ocr
    page_type: Mapped[str | None] = mapped_column(String(30), default=None)
    page_type_confidence: Mapped[float | None] = mapped_column(default=None)
    page_type_reasons: Mapped[str | None] = mapped_column(Text, default=None)  # matched clues

    report: Mapped[Report] = relationship(back_populates="pages")


class Boring(Base):
    """One boring (borehole) read from a boring-log page. Every value keeps its source page."""

    __tablename__ = "borings"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"))
    page_id: Mapped[int] = mapped_column(ForeignKey("pages.id"), unique=True)
    extractor: Mapped[str] = mapped_column(String(20))  # "rules" or "claude"

    boring_id: Mapped[str | None] = mapped_column(String(30))
    project_no: Mapped[str | None] = mapped_column(String(50))
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    surface_elev_ft: Mapped[float | None]
    date_drilled: Mapped[str | None] = mapped_column(String(20))  # as printed; dates vary by era
    drill_method: Mapped[str | None] = mapped_column(String(80))
    water_while_drilling_ft: Mapped[float | None]
    water_after_drilling_ft: Mapped[float | None]
    total_depth_ft: Mapped[float | None]

    # {"boring_id": 0.95, ...}: how sure the extractor is about each field (0 to 1)
    field_confidence: Mapped[dict] = mapped_column(JSON, default=dict)
    # Set by validation: "auto_ok" (nothing to check) or "needs_review"
    review_status: Mapped[str | None] = mapped_column(String(20), default=None)

    layers: Mapped[list["Layer"]] = relationship(
        back_populates="boring", cascade="all, delete-orphan", order_by="Layer.top_ft"
    )
    review_items: Mapped[list["ReviewItem"]] = relationship(
        back_populates="boring", cascade="all, delete-orphan"
    )


class Layer(Base):
    """One row of the log: a soil stratum with its sample and SPT result, if any."""

    __tablename__ = "layers"

    id: Mapped[int] = mapped_column(primary_key=True)
    boring_pk: Mapped[int] = mapped_column(ForeignKey("borings.id"))
    top_ft: Mapped[float]
    bottom_ft: Mapped[float]
    description: Mapped[str] = mapped_column(Text)
    uscs: Mapped[str | None] = mapped_column(String(10))
    sample_id: Mapped[str | None] = mapped_column(String(20))
    blows: Mapped[str | None] = mapped_column(String(30))  # e.g. "3-4-5" per 6 inches
    n_value: Mapped[int | None]
    confidence: Mapped[float]
    notes: Mapped[str | None] = mapped_column(Text)  # why confidence was lowered

    boring: Mapped[Boring] = relationship(back_populates="layers")


class ReviewItem(Base):
    """One thing an engineer should check: a low-confidence value or a failed sanity check."""

    __tablename__ = "review_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    boring_pk: Mapped[int] = mapped_column(ForeignKey("borings.id"))
    layer_id: Mapped[int | None] = mapped_column(ForeignKey("layers.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(String(40))  # e.g. "surface_elev_ft" or "layer.n_value"
    value: Mapped[str | None] = mapped_column(Text)  # the extracted value, as text
    confidence: Mapped[float | None]
    reason: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(10))  # "error" (likely wrong) or "check"
    status: Mapped[str] = mapped_column(String(20), default="open")  # open, accepted, corrected
    corrected_value: Mapped[str | None] = mapped_column(Text)

    boring: Mapped[Boring] = relationship(back_populates="review_items")
