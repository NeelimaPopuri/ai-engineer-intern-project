"""STEP 2 - CLASSIFY  (Part 1: read the report)
WHAT: label every page as boring_log, lab_results, site_plan or text, with a confidence
      score and the clues that decided it. Pages with no text layer are labelled needs_ocr
      and are classified again after OCR.
WHY:  a 100-page report may hold only ten boring logs. Sending only the right pages to the
      extractor saves time and cost and avoids pulling "data" out of narrative text.

Method: free, explainable keyword rules. Each label has weighted clues; a title such as
"LOG OF BORING" counts much more than a word like "sample" that also appears in text.
Claude can replace this later for pages the rules are unsure about."""

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Page
from .step1_ingest import MIN_TEXT_CHARS

BORING_LOG = "boring_log"
LAB_RESULTS = "lab_results"
SITE_PLAN = "site_plan"
TEXT = "text"
NEEDS_OCR = "needs_ocr"

# (pattern, weight). Patterns are case-insensitive. Titles weigh 5, strong field names 2-3,
# weak hints 1.
RULES: dict[str, list[tuple[str, int]]] = {
    BORING_LOG: [
        (r"\b(boring|bore\s*hole|test\s+boring)\s+log\b", 5),
        (r"\blog\s+of\s+(boring|test\s+boring|bore\s*hole)\b", 5),
        (r"\bboring\s+(no\.?|number)\s*[:#]?\s*[A-Z]{0,3}-?\d+", 3),
        (r"\bblows?\s*/\s*6", 3),
        (r"\bspt\b|\bn[\s-]*value\b", 2),
        (r"\bwater\s+level\b|\bgroundwater\b", 1),
        (r"\b(hollow\s+stem|auger|split[\s-]*spoon|shelby)\b", 2),
        (r"\b(surface\s+elev|ground\s+elev)", 2),
        (r"\b(date\s+drilled|drill(ing)?\s+method|hammer)\b", 2),
        (r"\b(CL|CH|ML|MH|SC|SM|SP|SW|GP|GW|GC|GM)\b", 1),  # USCS symbols (case-sensitive below)
    ],
    LAB_RESULTS: [
        (r"\b(summary\s+of\s+)?laboratory\s+(test\s+)?results\b", 5),
        (r"\batterberg\b|\bliquid\s+limit\b|\bplastic(ity)?\s+(limit|index)\b", 3),
        (r"\bmoisture\s*(content)?\s*\(?%", 2),
        (r"\bdry\s+density\b|\bpcf\b", 2),
        (r"\b(grain\s+size|sieve|hydrometer|percent\s+fines|fines\s*\(%)", 2),
        (r"\bunconfined\s+compress", 2),
        (r"\bLL\b.*\bPL\b", 2),
    ],
    SITE_PLAN: [
        (r"\b(boring|exploration)\s+location\s+(plan|map|diagram)\b", 5),
        (r"\bsite\s+(location\s+)?(plan|map)\b", 3),
        (r"\bscale\s*[:=]?\s*1\s*\"?\s*=|\bnot\s+to\s+scale\b", 2),
        (r"\blegend\b|\bnorth\b", 1),
    ],
}
CASE_SENSITIVE = {r"\b(CL|CH|ML|MH|SC|SM|SP|SW|GP|GW|GC|GM)\b"}

MIN_SCORE = 5  # below this no form label wins and the page is narrative text
MAX_USCS_HITS = 5  # cap so a long soil description list cannot dominate on its own


@dataclass
class Classification:
    page_type: str
    confidence: float
    reasons: list[str] = field(default_factory=list)
    scores: dict[str, int] = field(default_factory=dict)


def _score(label: str, text: str) -> tuple[int, list[str]]:
    total, reasons = 0, []
    for pattern, weight in RULES[label]:
        flags = 0 if pattern in CASE_SENSITIVE else re.IGNORECASE
        hits = re.findall(pattern, text, flags)
        if not hits:
            continue
        count = min(len(hits), MAX_USCS_HITS) if pattern in CASE_SENSITIVE else 1
        total += weight * count
        if pattern in CASE_SENSITIVE:
            reasons.append(f"USCS symbols x{count} (+{weight * count})")
        else:
            first = re.search(pattern, text, flags)
            reasons.append(f"{first.group(0).strip()!r} (+{weight})")
    return total, reasons


def classify_text(text: str) -> Classification:
    """Label one page from its text. Pure function: easy to test and to explain."""
    if len("".join(text.split())) < MIN_TEXT_CHARS:
        return Classification(NEEDS_OCR, 1.0, ["no usable text yet: run OCR first"])

    scored = {label: _score(label, text) for label in RULES}
    scores = {label: s for label, (s, _) in scored.items()}
    best = max(scores, key=lambda k: scores[k])
    best_score = scores[best]
    runner_up = max((s for k, s in scores.items() if k != best), default=0)

    if best_score < MIN_SCORE:
        # Narrative text: confident when there are few form clues at all
        confidence = round(1 - best_score / (2 * MIN_SCORE), 2)
        return Classification(TEXT, confidence, ["no strong form clues"], scores)

    # Confidence grows with the winning margin; a clear title alone gives about 0.7
    confidence = round(min(1.0, 0.5 + (best_score - runner_up) / (2 * (best_score + 2))), 2)
    return Classification(best, confidence, scored[best][1], scores)


def classify_pages(session: Session, report_id: int | None = None, redo: bool = False) -> list[Page]:
    """Classify pages that have no label yet (or all pages when redo=True)."""
    query = select(Page)
    if report_id is not None:
        query = query.where(Page.report_id == report_id)
    if not redo:
        query = query.where((Page.page_type.is_(None)) | (Page.page_type == NEEDS_OCR))
    pages = list(session.scalars(query.order_by(Page.report_id, Page.page_number)))
    for page in pages:
        result = classify_text(page.text)
        page.page_type = result.page_type
        page.page_type_confidence = result.confidence
        page.page_type_reasons = "; ".join(result.reasons)
    session.flush()
    return pages
