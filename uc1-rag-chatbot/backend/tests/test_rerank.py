from datetime import date

from app.answering.step7_rerank import rerank
from app.answering.step6_retrieve import SearchHit


def hit(text, *, vector=0.7, keyword=1.0, section=None, name="Rule"):
    return SearchHit(
        chunk_id=name, version_id="v", document_title=name, version_number=1,
        effective_from=date(2024, 1, 1), effective_to=None, section_ref=section,
        text=text, score=0.02, vector_score=vector, keyword_score=keyword,
    )


def test_chunk_that_answers_the_question_moves_to_the_top():
    vague = hit("General background about sustainability.", vector=0.72, name="vague")
    exact = hit("Large companies must report on sustainability from 2025.", vector=0.70, name="exact")
    ranked = rerank("Which large companies must report?", [vague, exact])
    assert [h.document_title for h in ranked] == ["exact", "vague"]


def test_matching_heading_breaks_a_close_call():
    plain = hit("Companies report their emissions.", vector=0.70, name="plain")
    titled = hit("Companies report their emissions.", vector=0.70, section="Article 8 Emissions reporting", name="titled")
    ranked = rerank("emissions reporting", [plain, titled])
    assert ranked[0].document_title == "titled"


def test_ties_keep_the_retrieval_order():
    a, b, c = (hit("same text", name=n) for n in "abc")
    assert [h.document_title for h in rerank("unrelated question", [a, b, c])] == ["a", "b", "c"]


def test_works_without_vectors_using_keyword_scores():
    weak = hit("nothing relevant", vector=None, keyword=1.0, name="weak")
    strong = hit("nothing relevant", vector=None, keyword=9.0, name="strong")
    assert rerank("question", [weak, strong])[0].document_title == "strong"


def test_zero_or_one_hit_is_returned_as_is():
    assert rerank("anything", []) == []
    only = hit("text")
    assert rerank("anything", [only]) == [only]


def test_input_list_is_not_modified():
    hits = [hit("a", name="a"), hit("large companies must report", name="b")]
    rerank("large companies must report", hits)
    assert [h.document_title for h in hits] == ["a", "b"]
