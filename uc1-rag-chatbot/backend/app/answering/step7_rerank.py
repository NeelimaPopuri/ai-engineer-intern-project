"""STEP 7 - RERANK  (Part 2)
WHAT: re-sort the retrieved chunks so the best evidence comes first, then keep the top few.
WHY:  retrieval is fast but rough. A closer look puts the strongest chunk first and keeps the
      prompt short.

Rerank step: re-sort the retrieved chunks so the best evidence comes first.

Retrieval casts a wide net (meaning search is fast but coarse). Reranking then looks at each
candidate more closely against the question and puts the strongest ones at the top, so the
prompt keeps only the best few.

This pilot reranker is lightweight and free to run (no extra model call). It blends three signals:
how close the chunk is by meaning, how many of the question's words appear in the chunk, and how
many appear in the chunk's heading. A cross-encoder or an LLM reranker would replace `rerank`
without touching the callers.
"""

from .step6_retrieve import SearchHit, tokenize

# How much each signal counts. They add up to 1.0.
W_MEANING = 0.5
W_WORDS = 0.4
W_HEADING = 0.1


def _coverage(terms: set[str], text: str) -> float:
    """Share of the question's words that appear in `text` (0 to 1)."""
    if not terms:
        return 0.0
    return len(terms & set(tokenize(text))) / len(terms)


def rerank(question: str, hits: list[SearchHit]) -> list[SearchHit]:
    """Return the same hits, best first. Ties keep their original (retrieval) order."""
    if len(hits) < 2:
        return list(hits)

    terms = set(tokenize(question))
    top_keyword = max((h.keyword_score for h in hits), default=0.0) or 1.0

    def score(hit: SearchHit) -> float:
        # No vector (embedding quota hit): use the keyword score, scaled to 0 to 1, as the meaning signal.
        meaning = hit.vector_score if hit.vector_score is not None else hit.keyword_score / top_keyword
        return (
            W_MEANING * meaning
            + W_WORDS * _coverage(terms, hit.text)
            + W_HEADING * _coverage(terms, hit.section_ref or "")
        )

    return sorted(hits, key=lambda h: -score(h))  # sorted() is stable
