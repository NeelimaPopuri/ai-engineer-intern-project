"""STEP 0 / WHAT: generate a LARGE synthetic people dataset in 7 formats, with realistic mess.
WHY: we need data where we KNOW the right answer (data/truth/ground_truth.parquet) to measure accuracy.

Libraries: Faker (fake people), polars (CSV), openpyxl (Excel, write-only mode),
PyMuPDF (PDFs), python-docx (Word), Pillow + PyMuPDF (scanned image PDFs),
email (stdlib, .eml).

SSNs all start with 9 (never issued) -> cannot belong to a real person.
"""
import random
import time
from concurrent.futures import ProcessPoolExecutor
from email.message import EmailMessage

import polars as pl
import pymupdf
from docx import Document
from faker import Faker
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config import N_FILES, N_PEOPLE, P_IN_SOURCE, SEED, SRC, TRUTH, WORKERS

rng = random.Random(SEED)
fake = Faker("en_US")
Faker.seed(SEED)

NICK = {"Michael": "Mike", "Robert": "Bob", "William": "Bill", "James": "Jim", "Elizabeth": "Liz",
        "Jennifer": "Jen", "Christopher": "Chris", "Daniel": "Dan", "Matthew": "Matt",
        "Joseph": "Joe", "Thomas": "Tom", "Katherine": "Kate", "Richard": "Rick", "Anthony": "Tony"}
DEPTS = ["Operations", "Finance", "IT", "HR", "Sales", "Legal", "Marketing", "Support"]


# ------------------------------------------------------------------ 1. true people
def make_people(n):
    people = []
    used_ssn = set()
    for i in range(n):
        while True:
            ssn = f"9{rng.randint(0, 99):02d}-{rng.randint(1, 99):02d}-{rng.randint(1, 9999):04d}"
            if ssn not in used_ssn:
                used_ssn.add(ssn)
                break
        first, last = fake.first_name(), fake.last_name()
        people.append(dict(
            person_id=f"P{i:06d}", first=first, last=last, ssn=ssn,
            emp=f"E{100000 + i}", dob=fake.date_of_birth(minimum_age=20, maximum_age=66).isoformat(),
            email=f"{first.lower()}.{last.lower()}{i}@acme-synth.com",
            phone=f"555-{rng.randint(200, 999)}-{rng.randint(1000, 9999)}",
            dept=rng.choice(DEPTS), alt_last=None))
    # hard cases
    for p in rng.sample(people, int(n * 0.03)):            # 3%: same name as someone else
        other = rng.choice(people)
        p["first"], p["last"] = other["first"], other["last"]
    for p in rng.sample(people, int(n * 0.02)):            # 2%: surname change
        p["alt_last"] = fake.last_name()
    for _ in range(int(n * 0.005)):                         # 0.5%: twins
        a, b = rng.sample(people, 2)
        b["last"], b["dob"], b["phone"] = a["last"], a["dob"], a["phone"]
    # managers: everyone reports to someone with a lower index
    for i, p in enumerate(people):
        p["mgr"] = people[rng.randrange(0, max(i, 1))]["person_id"] if i else None
        p["sup"] = people[rng.randrange(0, max(i, 1))]["person_id"] if i > 10 and rng.random() < 0.6 else None
    return people


# ------------------------------------------------------------------ 2. messy copies
def typo(s):
    if len(s) < 4:
        return s
    i = rng.randrange(1, len(s) - 1)
    return rng.choice([s[:i] + s[i + 1:], s[:i] + s[i + 1] + s[i] + s[i + 2:], s[:i] + rng.choice("aeiou") + s[i + 1:]])


def messy(p, source, people_by_id, all_ssns):
    first = p["first"]
    if first in NICK and rng.random() < 0.15:
        first = NICK[first]
    last = p["alt_last"] if p["alt_last"] and rng.random() < 0.4 else p["last"]
    if rng.random() < 0.04:
        first = typo(first)
    if rng.random() < 0.03:
        last = typo(last)
    ssn = p["ssn"]
    if rng.random() < 0.015:                                # transposed digits
        d = list(ssn.replace("-", ""))
        k = rng.randrange(0, 8)
        d[k], d[k + 1] = d[k + 1], d[k]
        ssn = f"{''.join(d[:3])}-{''.join(d[3:5])}-{''.join(d[5:])}"
    if rng.random() < 0.002:                                # someone else's SSN
        ssn = rng.choice(all_ssns)
    dob = p["dob"]
    if rng.random() < 0.01:                                 # day/month swapped
        y, m, d = dob.split("-")
        if int(d) <= 12:
            dob = f"{y}-{d}-{m}"
    mgr = people_by_id.get(p["mgr"])
    sup = people_by_id.get(p["sup"])
    blank = lambda rate, v: None if rng.random() < rate else v       # noqa: E731
    return dict(
        person_id=p["person_id"], first=first, last=last,
        ssn=blank({"csv": .05, "xlsx": .10, "email": .6, "docx": .05, "scan": .05, "pdf": .3}.get(source, 1), ssn),
        emp=blank(.03, p["emp"]), dob=blank(.05, dob),
        email=blank(.05, p["email"]), phone=blank(.1, p["phone"]), dept=p["dept"],
        mgr_name=f"{mgr['first']} {mgr['last']}" if mgr else None, mgr_emp=mgr["emp"] if mgr else None,
        sup_name=f"{sup['first']} {sup['last']}" if sup else None, sup_emp=sup["emp"] if sup else None)


def fmt_emp(e, style):
    if not e:
        return None
    return {0: e, 1: e[1:], 2: f"E-{e[1:]}"}[style]


# ------------------------------------------------------------------ 3. writers
def write_docx(args):
    path, r = args
    d = Document()
    d.add_heading("Onboarding Form (SYNTHETIC)", 1)
    for k, v in [("Ref", r["ref"]), ("Name", f"{r['first']} {r['last']}"), ("SSN", r["ssn"]),
                 ("Employee ID", fmt_emp(r["emp"], 1)), ("Date of Birth", r["dob"]),
                 ("Phone", r["phone"]), ("Manager", r["mgr_name"]), ("Supervisor", r["sup_name"])]:
        d.add_paragraph(f"{k}: {v or 'N/A'}")
    d.save(path)


def write_pdf(args):
    path, r = args
    doc = pymupdf.open()
    page = doc.new_page()
    lines = ["EMPLOYEE RECORD (SYNTHETIC)", "", f"Ref: {r['ref']}", f"Name: {r['first']} {r['last']}",
             f"SSN: {r['ssn'] or 'N/A'}", f"Employee ID: {fmt_emp(r['emp'], 2) or 'N/A'}",
             f"DOB: {r['dob'] or 'N/A'}", f"Email: {r['email'] or 'N/A'}",
             f"Department: {r['dept']}", f"Manager: {r['mgr_name'] or 'N/A'}"]
    page.insert_text((72, 72), "\n".join(lines), fontsize=11)
    doc.save(path)


def _font(size):
    """Works on Linux, macOS and Windows."""
    for f in ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf",
              "/System/Library/Fonts/Supplemental/Arial.ttf", "DejaVuSans.ttf", "arial.ttf"]:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def write_scan(args):
    path, r, seed = args
    lr = random.Random(seed)
    img = Image.new("L", (1275, 1650), 250)
    dr = ImageDraw.Draw(img)
    font = _font(34)
    lines = ["EMPLOYEE INFORMATION FORM (SYNTHETIC)", "", f"Ref: {r['ref']}",
             f"Name: {r['first']} {r['last']}", f"SSN: {r['ssn'] or 'N/A'}",
             f"Employee ID: {r['emp'] or 'N/A'}", f"DOB: {r['dob'] or 'N/A'}",
             f"Department: {r['dept']}", f"Manager: {r['mgr_name'] or 'N/A'}"]
    for k, ln in enumerate(lines):
        dr.text((110, 110 + k * 64), ln, fill=25, font=font)
    img = img.rotate(lr.uniform(-1, 1), fillcolor=250).filter(ImageFilter.GaussianBlur(0.7))
    px = img.load()
    for _ in range(8000):
        px[lr.randrange(1275), lr.randrange(1650)] = lr.choice([70, 210])
    png = path.with_suffix(".png")
    img.save(png)
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_image(page.rect, filename=str(png))
    doc.save(path)
    png.unlink()


def write_eml(args):
    path, r = args
    m = EmailMessage()
    m["From"] = r["email"] or "someone@external-synth.com"
    m["To"] = "hr@acme-synth.com"
    m["Subject"] = f"[{r['ref']}] HR request"
    body = [f"Hi HR,", "", f"Name: {r['first']} {r['last']}"]
    if r["emp"]:
        body.append(f"Employee ID: {fmt_emp(r['emp'], 2)}")
    if r["ssn"]:
        body.append(f"SSN: {r['ssn'].replace('-', ' ')}")
    if r["dob"]:
        body.append(f"DOB: {r['dob']}")
    if r["mgr_name"]:
        body.append(f"Manager: {r['mgr_name']}")
    m.set_content("\n".join(body + ["", "Thanks"]))
    path.write_bytes(bytes(m))


def main():
    t0 = time.time()
    for sub in ["email", "pdf", "docx", "scan"]:
        (SRC / sub).mkdir(parents=True, exist_ok=True)
    TRUTH.mkdir(parents=True, exist_ok=True)

    people = make_people(N_PEOPLE)
    by_id = {p["person_id"]: p for p in people}
    all_ssns = [p["ssn"] for p in people]
    print(f"people: {len(people):,}  ({time.time() - t0:.1f}s)")

    truth = []

    def emit(source, n_ref, p):
        r = messy(p, source, by_id, all_ssns)
        r["ref"] = f"{source.upper()}-{n_ref:07d}"
        truth.append((source, r["ref"], p["person_id"]))
        return r

    # ---- CSV (polars)
    rows = [emit("csv", i, p) for i, p in enumerate(x for x in people if rng.random() < P_IN_SOURCE["csv"])]
    pl.DataFrame([{"record_ref": r["ref"], "full_name": f"{r['first']} {r['last']}", "ssn": r["ssn"],
                   "employee_id": r["emp"], "dob": r["dob"], "email": r["email"], "phone": r["phone"],
                   "department": r["dept"], "manager_name": r["mgr_name"], "manager_emp_id": r["mgr_emp"],
                   "supervisor_name": r["sup_name"], "supervisor_emp_id": r["sup_emp"]} for r in rows]
                 ).write_csv(SRC / "hr_export.csv")
    print(f"csv:   {len(rows):,}")

    # ---- Excel (openpyxl write-only = streaming, low memory)
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Payroll")
    ws.append(["Ref", "Last Name", "First Name", "SSN", "Emp ID", "DOB", "Dept", "Manager"])
    n = 0
    for p in people:
        if rng.random() < P_IN_SOURCE["xlsx"]:
            r = emit("xlsx", n, p)
            n += 1
            dob = r["dob"]
            if dob:
                y, m, d = dob.split("-")
                dob = f"{m}/{d}/{y}"                    # US format in payroll
            ws.append([r["ref"], r["last"], r["first"], r["ssn"].replace("-", "") if r["ssn"] else None,
                       fmt_emp(r["emp"], 1), dob, r["dept"], r["mgr_name"]])
    wb.save(SRC / "payroll.xlsx")
    print(f"xlsx:  {n:,}")

    # ---- HTML (paged directory, 1,000 rows per page)
    (SRC / "html").mkdir(parents=True, exist_ok=True)
    html_rows = [emit("html", i, p) for i, p in
                 enumerate(x for x in people if rng.random() < P_IN_SOURCE["html"])]
    for page_no in range(0, len(html_rows), 1000):
        chunk = html_rows[page_no:page_no + 1000]
        trs = "".join(f"<tr><td>{r['ref']}</td><td>{r['last']}, {r['first']}</td><td>{r['emp'] or ''}</td>"
                      f"<td>{r['email'] or ''}</td><td>{r['phone'] or ''}</td><td>{r['dept']}</td>"
                      f"<td>{r['mgr_name'] or ''}</td></tr>" for r in chunk)
        (SRC / "html" / f"directory_{page_no // 1000:03d}.html").write_text(
            "<!DOCTYPE html><html><body><h1>Staff Directory (SYNTHETIC)</h1><table id='staff'><thead><tr>"
            "<th>Ref</th><th>Name</th><th>Emp ID</th><th>Email</th><th>Phone</th><th>Department</th>"
            f"<th>Manager</th></tr></thead><tbody>{trs}</tbody></table></body></html>")
    print(f"html:  {len(html_rows):,} rows in {len(html_rows) // 1000 + 1} pages")

    # ---- file-per-record sources, written in parallel
    jobs = {}
    for src, k in N_FILES.items():
        sample = rng.sample(people, k)
        jobs[src] = [emit(src, i, p) for i, p in enumerate(sample)]
    with ProcessPoolExecutor(WORKERS) as ex:
        list(ex.map(write_eml, [(SRC / "email" / f"{r['ref']}.eml", r) for r in jobs["email"]], chunksize=200))
        list(ex.map(write_pdf, [(SRC / "pdf" / f"{r['ref']}.pdf", r) for r in jobs["pdf"]], chunksize=100))
        list(ex.map(write_docx, [(SRC / "docx" / f"{r['ref']}.docx", r) for r in jobs["docx"]], chunksize=100))
        list(ex.map(write_scan, [(SRC / "scan" / f"{r['ref']}.pdf", r, i) for i, r in enumerate(jobs["scan"])],
                    chunksize=10))
    for src, rs in jobs.items():
        print(f"{src:<6} {len(rs):,} files")

    pl.DataFrame(truth, schema=["source", "record_ref", "person_id"], orient="row").write_parquet(
        TRUTH / "ground_truth.parquet")
    print(f"\n{len(truth):,} records for {len(people):,} people  in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
