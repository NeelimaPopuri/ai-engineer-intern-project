# Use Case 2: Boring log extraction for Terracon (document intelligence)

Turns scanned geotechnical reports into structured boring-log data: boring ID, location, depth intervals, soil description (USCS), SPT blow counts, groundwater depth and lab results. Every value keeps a link to the page it came from and a confidence score, and low-confidence values go to an engineer for review.

**Client scenario:** Terracon holds 60+ years of subsurface exploration data, much of it in paper and scanned PDF reports. Its site-intelligence products (Stage1, Compass, 3D site models) need that data as rows, not pages. See the [problem statement](docs/problem-statement.md), written in STAR format.

**Stack plan:** Python 3.12, FastAPI, SQLAlchemy with Alembic (SQLite locally), React (Vite) for the review screen.
Extraction runs in two modes, switched with `EXTRACTOR` in `.env`:

- `rules` (free, default): pypdf for digital text (pure Python, so Windows Application Control does not block it), Tesseract OCR for scans, then rules and regular expressions.
- `claude` (later): Claude vision reads page images and returns fields as JSON, for handwritten and unusual layouts.

**Status:** Step 6 of the build. The pipeline runs end to end on the free engine: ingest, classify, OCR, extract, validate and CSV export. Both borings in the synthetic sample report are read correctly and pass every check; 36 tests pass. Next: the review screen (step 7).

## How the project is organised: it follows the pipeline

Same layout idea as UC1: folders and file names follow the data flow, and every module starts with a **STEP / WHAT / WHY** note.

```
PART 1: READ THE REPORT (per PDF)                      backend/app/extract/
  1 Ingest  -> 2 Classify -> 3 Read text -> 4 Extract fields
               (scanned pages are labelled needs_ocr, then classified again after step 3)
  step1_*      step2_*       step3_*        step4_rules / step4_claude

PART 2: TRUST AND USE THE DATA                         backend/app/review/
  5 Validate -> 6 Store -> 7 Review -> 8 Export
  step5_*       models.py   API + UI    step8_* (CSV, later DIGGS XML)
```

| Step | What happens | Why we need it | File (planned) |
|---|---|---|---|
| 1 Ingest | Take a whole report PDF, record its hash, page count and which pages are scans | Re-running the same file must not duplicate data | `extract/step1_ingest.py`, `scripts/1_ingest_reports.py` |
| 2 Classify | Label each page: boring log, lab results, site plan, text, or needs OCR; with a confidence and the clues used | Only a few pages in a 100-page report are logs | `extract/step2_classify.py`, `scripts/2_classify_pages.py` |
| 3 Read text | Pages with no text layer: take the page image and read it with Tesseract OCR, with a confidence score; then classify again | Old reports are scans with no text layer | `extract/step3_read.py`, `scripts/3_ocr_pages.py` |
| 4 Extract | Turn a log page into a boring (ID, project, location, elevation, date, method, water levels) and layers (depths, description, USCS, sample, blows, N), each with a confidence | This is the data Stage1 and the models need | `extract/step4_rules.py`, `scripts/4_extract_borings.py`; `extract/step4_claude.py` later |
| 5 Validate | Engineering checks (layer gaps and overlaps, N 0 to 100, water inside the hole, US coordinates, realistic elevation and year, USCS symbol matches the soil named) plus low-confidence and missing values, into a review list | Never trust extracted numbers blindly | `review/step5_validate.py`, `scripts/5_validate_borings.py` |
| 6 Store | Save borings, samples and lab results with page references | One searchable database for all reports | `models.py` |
| 7 Review | Engineer sees flagged values next to the page image and fixes them | A person signs off before data is reused | `main.py`, `frontend/` |
| 8 Export | Write borings.csv, layers.csv and review_items.csv, each row traced to its report and page; DIGGS XML later | The data has to flow into Terracon's tools | `review/step8_export.py`, `scripts/8_export_csv.py` |

## Documents

- [Problem statement (STAR)](docs/problem-statement.md)
- [Why the free engine first](docs/engine-choice.md)

## Run it

Copy `.env.example` to `.env`. Then, from this folder:

```bash
cd backend
python -m venv .venv                                         # first time only
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe ../scripts/0_make_sample_report.py   # writes data/samples/synthetic_report_01.pdf
.venv/Scripts/python.exe ../scripts/1_ingest_reports.py       # step 1 on every PDF in data/samples
.venv/Scripts/python.exe ../scripts/2_classify_pages.py       # step 2: label every new page
.venv/Scripts/python.exe ../scripts/3_ocr_pages.py            # step 3: OCR scanned pages, then classify them
.venv/Scripts/python.exe ../scripts/4_extract_borings.py      # step 4: read every boring-log page
.venv/Scripts/python.exe ../scripts/5_validate_borings.py     # step 5: checks and review list
.venv/Scripts/python.exe ../scripts/8_export_csv.py           # step 8: CSV files in data/exports
.venv/Scripts/python.exe -m pytest                            # tests
```

There are no database migrations yet. When a step adds columns, delete `backend/uc2.db` and run the scripts again (it only holds data rebuilt from the PDFs).

The sample report is synthetic (fictional data, clearly labelled) with four pages: text, boring log B-1, lab results, and boring log B-2 as an image only to imitate a scan.

Tesseract OCR is needed for scanned pages (step 3). On Windows, install it from the UB Mannheim build. If it is not in `C:\Program Files\Tesseract-OCR`, set `TESSERACT_CMD` in `.env`. Without Tesseract the other steps still run and the OCR test is skipped.

## Build log

| Step | Commit message | What it adds |
|---|---|---|
| 1 | `UC2 step 1: scaffold project and STAR problem statement` | This README, problem statement, settings, requirements |
| 2 | `UC2 step 2: ingest PDFs and record pages` | Database tables (reports, pages), ingest step, synthetic sample report, 5 tests |
| 3 | `UC2 step 3: classify pages with explainable keyword rules` | Page classifier with confidence and clues, page text stored at ingest, 7 new tests |
| 4 | `UC2 step 4: extract boring and layer fields with rules` | Boring and layer tables, rules extractor with per-field confidence, SPT N check against blows, handles three table text layouts (pypdf 6 and 7), 8 new tests |
| 5 | `UC2 step 5: OCR scanned pages with Tesseract` | OCR step with confidence, scanned pages re-classified, OCR confidence carried into extracted values, engine-choice note, 5 new tests |
| 6 | `UC2 step 6: validate borings, review list and CSV export` | Engineering sanity checks, review items (error or check), review status per boring, CSV export with page traceability, 11 new tests |
| 7 | (next) | Review screen: FastAPI endpoints and a React page to accept or correct flagged values |
