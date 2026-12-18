# Use Case 4: Data extraction and entity resolution at scale

Reads people records from seven kinds of source (CSV, Excel, web page, PDF, Word, scanned PDF and email), puts them into one table, and works out **how many real people** are behind them. The same person shows up many times with typos, nicknames, name changes, missing values and mistyped SSNs, so counting rows or names gives the wrong answer. Each person gets one persona with a clean "golden record", and every result is scored against a known answer key (true and false positives and negatives).

**All data is synthetic.** It is generated with Faker, and every SSN starts with 9, which is never issued, so none can belong to a real person.

**Stack as built:** Python 3.12, polars, DuckDB, Splink 5. A different library reads each format: `polars` for CSV, `polars` + `calamine` (fastexcel) for Excel, `lxml` for HTML, `PyMuPDF` for PDFs, `PyMuPDF` + Tesseract OCR (`pytesseract`) for scans, `python-docx` for Word and the standard `email` module for `.eml` files. File-per-record sources are read in parallel with `concurrent.futures`. There is no web app; everything runs from the command line.

**Status:** Complete. On 50,000 people (124,066 records), the run finds 49,800 personas against 49,661 real people, with 99.90% precision and 99.79% recall. See [Results](#results).

## How the project is organised: it follows the pipeline

Same idea as UC1 to UC3: scripts are numbered in run order, and every script starts with a **STEP / WHAT / WHY** note.

```
STEP 0  Make data      scripts/0_make_large_dataset.py   50k fake people -> 7 formats + answer key
STEP 1  Extract        scripts/1_extract.py              every format -> one parquet table
STEPS 2-6  Resolve     scripts/2_resolve.py              normalize -> block -> score -> cluster -> evaluate
        Settings       scripts/config.py                 paths, N_PEOPLE, files per format, workers
```

| Step | What happens | Why we need it |
|---|---|---|
| 0 Make data | Faker creates people with an SSN, employee id, DOB, email, phone, department, manager and supervisor, then writes messy copies to each source: nicknames (Mike/Michael), typos, surname changes, people sharing a name, twins, swapped SSN digits, someone else's SSN, ids written `E1012` / `1012` / `E-1012`, and missing values | We need data where we **know** the right answer, to measure accuracy |
| 1 Extract | One reader per format writes the same columns; OCR noise is removed by matching each id to its expected shape | Matching needs every record in the same columns |
| 2 Normalize | SSN to 9 digits, employee id to `E` + digits, dates to ISO, nicknames expanded, emails lowercased; empty or invalid values become NULL | A NULL means "unknown", which is not the same as "different" |
| 3 Block | Only records sharing an SSN, employee id, email, name, name + DOB or phone are compared | 124k records give 7.7 billion possible pairs; blocking leaves about 110k |
| 4 Score | Splink learns from the data how much each field agreeing or disagreeing is worth (Fellegi-Sunter m and u probabilities), then gives every pair a match probability | Hand-picked points don't scale or adapt; learned weights do |
| 5 Cluster | Pairs at or above 0.95 are joined into groups (connected components); each group is one persona with a golden record (most common value per field) and a flag when it holds two different SSNs | One persona per real person, with conflicts visible |
| 6 Evaluate | Every record pair is checked against the answer key: TP, FP, FN, TN, precision, recall, F1, plus a threshold sweep | Shows how good the count is and where it goes wrong |

## Running it

```
pip install -r requirements.txt
# Tesseract OCR is also needed for scanned PDFs.
#   Windows: install from https://github.com/UB-Mannheim/tesseract/wiki
#   then, if it is not on PATH:  set TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe

cd scripts
python 0_make_large_dataset.py   # ~25 s  -> data/sources, data/truth
python 1_extract.py              # ~40 s  -> data/output/extracted.parquet
python 2_resolve.py              # ~15 s  -> personas, metrics, charts in data/output
```

For a quick try, set `N_PEOPLE = 2_000` in `scripts/config.py`. Times above are for 2 CPU cores; the scripts use every core you have.

## Results

50,000 people, 124,066 records, cluster threshold 0.95:

| | Really the same person | Really different people |
|---|---|---|
| **Predicted same** | TP: 108,733 | FP: 111 |
| **Predicted different** | FN: 232 | TN: 7,696,015,069 |

- **Persona count:** 49,800 (49,840 groups, minus 40 records with no SSN, employee id or email); there are 49,661 real people
- **Precision:** 99.90% (few wrong merges). **Recall:** 99.79% (few missed matches). **F1:** 99.84%
- **Flagged:** 933 personas hold two different SSNs; 921 of them really are one person with an SSN typo
- **Run time:** extraction 41 s and resolution 14 s on 2 cores; OCR is the slowest step (about 6 pages per second)

Changing the threshold trades wrong merges for missed matches:

| Threshold | Personas | Wrong merges (FP) | Missed matches (FN) |
|---|---|---|---|
| 0.50 | 49,438 | 2,600 | 80 |
| 0.90 | 49,798 | 229 | 202 |
| **0.95** | 49,840 | 111 | 232 |
| 0.999 | 49,902 | 0 | 290 |

With SSNs, merging two different people is the worse mistake, so for production use 0.99 or higher.

**What Splink learned** (match weight, higher means stronger evidence of the same person): an agreeing SSN, employee id, email or phone is worth about +16, a matching DOB +14, and matching last or first names about +8 each. In this synthetic data phones never change, so a different phone scored −63; on real data, check that weight. See [match weights chart](docs/match_weights_chart.html) and [m and u chart](docs/m_u_parameters_chart.html).

## Documents

- [Results summary](docs/results/summary.json): counts, confusion matrix, threshold sweep, error reasons
- [Trained Splink model](docs/results/splink_model.json): reuse on new data with `Linker(df, "splink_model.json")`
- [Persona sample](docs/results/personas_sample_2000.csv): 2,000 golden records

## Scaling further

- Millions of records: keep DuckDB but on disk (`DuckDBAPI(connection="uc4.duckdb")`) and use `predict(num_chunks_left=4, num_chunks_right=4)`
- Tens of millions: Splink's Spark backend, with the same comparisons and blocking rules
- Scans: add cores or use a cloud OCR service
- Word files: reading `word/document.xml` straight from the zip with lxml is about 10x faster than python-docx
