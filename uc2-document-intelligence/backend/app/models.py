"""Database tables: reports and pages so far; borings, strata and samples follow later."""

from datetime import datetime, timezone

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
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
    text: Mapped[str] = mapped_column(Text, default="")  # from the text layer; OCR text later
    # Filled in by the classify step: boring_log, lab_results, site_plan, text, needs_ocr
    page_type: Mapped[str | None] = mapped_column(String(30), default=None)
    page_type_confidence: Mapped[float | None] = mapped_column(default=None)
    page_type_reasons: Mapped[str | None] = mapped_column(Text, default=None)  # matched clues

    report: Mapped[Report] = relationship(back_populates="pages")
