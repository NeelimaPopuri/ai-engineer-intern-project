"""STEP 0 / WHAT: one place for paths and the size of the run.
WHY: change N_PEOPLE here to test small (2,000) or large (500,000) without touching the code."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # uc4-data-extraction/
SRC = ROOT / "data" / "sources"        # generated input files (7 formats)
TRUTH = ROOT / "data" / "truth"         # answer key: which record is which person
OUT = ROOT / "data" / "output"          # extracted table, personas, metrics, charts

N_PEOPLE = 50_000          # true number of people

# How likely each person is to appear in each source
P_IN_SOURCE = {"csv": 0.90, "xlsx": 0.70, "html": 0.70}
N_FILES = {"email": 5_000, "pdf": 2_000, "docx": 2_000, "scan": 200}   # one person per file

WORKERS = os.cpu_count() or 2   # parallel processes
SEED = 42
