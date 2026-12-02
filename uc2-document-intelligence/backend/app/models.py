"""Database tables. Step 2 adds reports and pages; borings, strata and samples follow in step 4."""

from datetime import datetime, timezone

from sqlalchemy import ForeignKey, String, UniqueConstraint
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
    """One page of a report. page_type is filled in by step 2 (classify)."""

    __tablename__ = "pages"
    __table_args__ = (UniqueConstraint("report_id", "page_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"))
    page_number: Mapped[int]  # 1-based, as a person would say it
    has_text_layer: Mapped[bool]  # False = scanned image, needs OCR in step 3
    char_count: Mapped[int]
    page_type: Mapped[str | None] = mapped_column(String(30), default=None)

    report: Mapped[Report] = relationship(back_populates="pages")
