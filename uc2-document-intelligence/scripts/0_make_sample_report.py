"""Make a small SYNTHETIC geotechnical report PDF for development and tests.

It is fictional data laid out like a typical US geotechnical report:
  page 1  narrative text (cover / introduction)
  page 2  boring log B-1 (digital text layer)
  page 3  lab results table
  page 4  boring log B-2 as an image only, to imitate a scanned page (needs OCR)

Usage (from backend/):  .venv/Scripts/python.exe ../scripts/0_make_sample_report.py [output.pdf]
"""

import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "data" / "samples" / "synthetic_report_01.pdf"

B1_ROWS = [
    # top, bottom, description, USCS, sample, blows, N
    ("0.0", "2.5", "LEAN CLAY, brown, moist, stiff", "CL", "SS-1", "3-4-5", "9"),
    ("2.5", "8.0", "SANDY LEAN CLAY, tan, moist, very stiff", "CL", "SS-2", "5-8-10", "18"),
    ("8.0", "14.0", "CLAYEY SAND, gray, wet, medium dense", "SC", "SS-3", "6-9-12", "21"),
    ("14.0", "20.0", "POORLY GRADED SAND, gray, wet, dense", "SP", "SS-4", "10-16-20", "36"),
]
B2_ROWS = [
    ("0.0", "4.0", "FAT CLAY, dark brown, moist, firm", "CH", "SS-1", "2-3-4", "7"),
    ("4.0", "12.0", "LEAN CLAY, brown, moist, stiff", "CL", "SS-2", "4-6-7", "13"),
    ("12.0", "15.0", "SILTY SAND, gray, wet, loose", "SM", "SS-3", "3-4-4", "8"),
]
HEADER = ["Top (ft)", "Bottom (ft)", "Description", "USCS", "Sample", "Blows/6 in", "N"]
COLS = [40, 95, 160, 370, 410, 460, 530]


def _boring_lines(boring: str, rows, water: str) -> list[str]:
    return [
        "SAMPLE - SYNTHETIC DATA - NOT A REAL REPORT",
        f"BORING LOG NO. {boring}",
        "Project: Example Distribution Center   Project No.: EX-0001",
        "Location: Lat 39.0000 Long -94.0000   Surface Elev.: 905.0 ft",
        "Date Drilled: 06/14/1998   Method: Hollow Stem Auger   Hammer: Automatic",
        f"Water Level: {water}",
    ]


def _draw_text_page(c: canvas.Canvas, lines: list[str]) -> None:
    y = 740
    for line in lines:
        c.drawString(40, y, line)
        y -= 16


def _draw_table(c: canvas.Canvas, rows, y: float) -> None:
    c.setFont("Helvetica-Bold", 8)
    for x, h in zip(COLS, HEADER):
        c.drawString(x, y, h)
    c.setFont("Helvetica", 8)
    for row in rows:
        y -= 14
        for x, value in zip(COLS, row):
            c.drawString(x, y, value)


def _scanned_page_image(lines: list[str], rows) -> Image.Image:
    """Render a boring log as a picture so the PDF page has no text layer."""
    img = Image.new("RGB", (1275, 1650), "white")  # 8.5 x 11 in at 150 dpi
    draw = ImageDraw.Draw(img)
    font = None
    for name in ("arial.ttf", "DejaVuSans.ttf"):  # Windows, then Linux
        try:
            font = ImageFont.truetype(name, 20)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default(size=20)
    y = 80
    for line in lines:
        draw.text((80, y), line, fill="black", font=font)
        y += 36
    y += 30
    xs = [80, 200, 340, 780, 860, 960, 1120]
    for x, h in zip(xs, HEADER):
        draw.text((x, y), h, fill="black", font=font)
    for row in rows:
        y += 34
        for x, value in zip(xs, row):
            draw.text((x, y), value, fill="black", font=font)
    return img


def make_sample_report(out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(out), pagesize=letter)

    # Page 1: narrative
    c.setFont("Helvetica", 10)
    _draw_text_page(c, [
        "SAMPLE - SYNTHETIC DATA - NOT A REAL REPORT",
        "GEOTECHNICAL ENGINEERING REPORT",
        "Example Distribution Center",
        "1. INTRODUCTION",
        "This report presents the results of our subsurface exploration and geotechnical",
        "engineering services for the proposed distribution center. Two borings, B-1 and B-2,",
        "were drilled to depths of about 15 to 20 feet below existing grade.",
        "2. SITE CONDITIONS",
        "The site is a level grass field. Groundwater was observed in both borings.",
    ])
    c.showPage()

    # Page 2: boring log B-1 with a real text layer
    c.setFont("Helvetica", 10)
    _draw_text_page(c, _boring_lines("B-1", B1_ROWS, "8.5 ft while drilling; 7.0 ft after drilling"))
    _draw_table(c, B1_ROWS, 630)
    c.showPage()

    # Page 3: lab results
    c.setFont("Helvetica", 10)
    _draw_text_page(c, [
        "SAMPLE - SYNTHETIC DATA - NOT A REAL REPORT",
        "SUMMARY OF LABORATORY RESULTS",
        "Boring  Sample  Depth (ft)  Moisture (%)  Dry Density (pcf)  LL  PL  PI  Fines (%)",
        "B-1     SS-1    1.0         18.2          104               38  19  19  82",
        "B-1     SS-2    4.0         15.6          110               33  17  16  64",
        "B-2     SS-1    2.0         27.4          96                56  22  34  91",
    ])
    c.showPage()

    # Page 4: boring log B-2 as an image only (imitates a scan)
    img = _scanned_page_image(_boring_lines("B-2", B2_ROWS, "11.0 ft while drilling"), B2_ROWS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    c.drawImage(ImageReader(buf), 0, 0, width=letter[0], height=letter[1])
    c.showPage()

    c.save()
    return out


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    print(f"Wrote {make_sample_report(target)}")
