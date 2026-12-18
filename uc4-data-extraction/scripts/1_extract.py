"""STEP 1 / WHAT: extract every source into ONE table (parquet), using a library per format.
WHY: entity resolution needs every record in the same columns, whatever file it came from.

  CSV      -> polars.read_csv                 (multi-threaded, Rust)
  Excel    -> polars.read_excel(engine="calamine")   (Rust reader, ~100x openpyxl)
  HTML     -> lxml.html                       (C parser, fast XPath)
  PDF      -> PyMuPDF  page.get_text()        (text layer)
  Scan     -> PyMuPDF  page.get_pixmap() -> pytesseract OCR
  Word     -> python-docx
  Email    -> email (stdlib)

File-per-record sources run in a ProcessPoolExecutor so every CPU core works.
"""
import os
import re
import time
from concurrent.futures import ProcessPoolExecutor
from email import policy
from email.parser import BytesParser

import polars as pl
import pymupdf
import pytesseract
from docx import Document
from lxml import html as lxml_html
from PIL import Image

from config import OUT, SRC, WORKERS

# Windows: point at tesseract.exe if it isn't on PATH, e.g.
#   set TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
if os.environ.get("TESSERACT_CMD"):
    pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]

COLS = ["source", "record_ref", "full_name", "ssn", "employee_id", "dob", "email", "phone",
        "department", "manager_name", "manager_emp_id", "supervisor_name", "supervisor_emp_id"]
KEY_MAP = {"ref": "record_ref", "name": "full_name", "ssn": "ssn", "employee id": "employee_id",
           "date of birth": "dob", "dob": "dob", "phone": "phone", "email": "email",
           "department": "department", "manager": "manager_name", "supervisor": "supervisor_name"}
FIELD_PATTERNS = {
    "record_ref": re.compile(r"[A-Z]+-[0-9OIl]+"),
    "ssn": re.compile(r"[0-9OIlSB]{3}[- ]?[0-9OIlSB]{2}[- ]?[0-9OIlSB]{4}"),
    "employee_id": re.compile(r"E?-?[0-9OIl]{5,}"),
    "dob": re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}"),
}


def key_values(text, source):
    rec = dict.fromkeys(COLS) | {"source": source}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            continue
        field = KEY_MAP.get(re.sub(r"[^a-z ]", "", key.lower()).strip())   # strips OCR noise like "~ DOB"
        value = re.sub(r"[\s|_.,~'\"]+$", "", value.strip())     # OCR junk at line end: " |", " . ."
        if field in FIELD_PATTERNS:                              # keep only the part shaped like the ID
            m = FIELD_PATTERNS[field].search(value)
            value = m.group(0) if m else value
        if field and value and value.upper() != "N/A" and rec[field] is None:
            rec[field] = value
    return rec


# ---------------------------------------------------------------- table sources
def extract_csv():
    return (pl.read_csv(SRC / "hr_export.csv", infer_schema_length=0)
            .with_columns(pl.lit("csv").alias("source")))


def extract_xlsx():
    df = pl.read_excel(SRC / "payroll.xlsx", engine="calamine", infer_schema_length=0)
    return df.select(
        pl.lit("xlsx").alias("source"), pl.col("Ref").alias("record_ref"),
        (pl.col("First Name") + " " + pl.col("Last Name")).alias("full_name"),
        pl.col("SSN").alias("ssn"), pl.col("Emp ID").alias("employee_id"), pl.col("DOB").alias("dob"),
        pl.col("Dept").alias("department"), pl.col("Manager").alias("manager_name"))


def _html_page(path):
    tree = lxml_html.parse(str(path))
    out = []
    for tr in tree.xpath("//table[@id='staff']/tbody/tr"):
        ref, name, emp, email, phone, dept, mgr = [td.text_content().strip() or None for td in tr]
        last, _, first = (name or "").partition(",")
        out.append(dict(source="html", record_ref=ref, full_name=f"{first.strip()} {last.strip()}",
                        employee_id=emp, email=email, phone=phone, department=dept, manager_name=mgr))
    return out


# ---------------------------------------------------------------- file-per-record sources
def _pdf(path):
    with pymupdf.open(path) as doc:
        return key_values("\n".join(page.get_text() for page in doc), "pdf")


OCR_DIGITS = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "S": "5", "B": "8"})


def _scan(path):
    with pymupdf.open(path) as doc:
        page = doc[0]
        if page.get_text().strip():                       # has a text layer -> no OCR needed
            return key_values(page.get_text(), "scan")
        pix = page.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
        img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    rec = key_values(pytesseract.image_to_string(img, config="--psm 6"), "scan")
    for f in ("ssn", "employee_id", "dob"):
        if rec[f]:
            rec[f] = rec[f].translate(OCR_DIGITS) if f != "employee_id" else rec[f][0] + rec[f][1:].translate(OCR_DIGITS)
    return rec


def _docx(path):
    return key_values("\n".join(p.text for p in Document(path).paragraphs), "docx")


def _eml(path):
    msg = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    rec = key_values(msg.get_body(preferencelist=("plain",)).get_content(), "email")
    m = re.search(r"\[([A-Z]+-\d+)\]", msg["Subject"] or "")
    rec["record_ref"] = m.group(1) if m else path.stem
    sender = str(msg["From"]).lower()
    if "external-synth" not in sender:
        rec["email"] = sender
    return rec


FILE_SOURCES = {"pdf": (_pdf, "*.pdf"), "scan": (_scan, "*.pdf"), "docx": (_docx, "*.docx"), "email": (_eml, "*.eml")}


def to_frame(rows):
    return pl.DataFrame([{c: r.get(c) for c in COLS} for r in rows], schema={c: pl.String for c in COLS})


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    frames, timings = [], {}

    for name, fn in [("csv", extract_csv), ("xlsx", extract_xlsx)]:
        t = time.time()
        df = fn()
        frames.append(df.select([pl.col(c) if c in df.columns else pl.lit(None, pl.String).alias(c) for c in COLS]))
        timings[name] = (len(df), time.time() - t)

    with ProcessPoolExecutor(WORKERS) as ex:
        t = time.time()
        pages = sorted((SRC / "html").glob("*.html"))
        rows = [r for page in ex.map(_html_page, pages) for r in page]
        frames.append(to_frame(rows))
        timings["html"] = (len(rows), time.time() - t)

        for name, (fn, pattern) in FILE_SOURCES.items():
            t = time.time()
            paths = sorted((SRC / name).glob(pattern))
            rows = list(ex.map(fn, paths, chunksize=max(1, len(paths) // (WORKERS * 8))))
            frames.append(to_frame(rows))
            timings[name] = (len(rows), time.time() - t)

    df = pl.concat(frames)
    df.write_parquet(OUT / "extracted.parquet")
    print(f"{'source':<7}{'records':>9}{'seconds':>9}{'records/s':>11}")
    for k, (n, s) in timings.items():
        print(f"{k:<7}{n:>9,}{s:>9.1f}{n / s:>11,.0f}")
    print(f"total  {len(df):>9,}{sum(s for _, s in timings.values()):>9.1f}")
    return timings


if __name__ == "__main__":
    main()
