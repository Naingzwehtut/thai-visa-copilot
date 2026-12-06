import pytest

from visa_copilot.retrieval import KnowledgeBase, chunk_document, parse_front_matter, tokenize

DOC = """---
title: Sample
visa_id: dtv
source: https://example.org
---
## First heading
Muay Thai training counts.

## Second heading
Savings of 500,000 THB.
"""


def test_tokenize_drops_stopwords_and_punctuation():
    assert tokenize("What is the DTV fee?") == ["dtv", "fee"]


def test_parse_front_matter():
    meta, body = parse_front_matter(DOC)
    assert meta == {"title": "Sample", "visa_id": "dtv", "source": "https://example.org"}
    assert "## First heading" in body


def test_chunk_document_splits_on_headings():
    chunks = chunk_document("sample", DOC)
    assert [c.heading for c in chunks] == ["First heading", "Second heading"]
    assert chunks[1].text == "Savings of 500,000 THB."
    assert all(c.source == "https://example.org" for c in chunks)


def test_empty_knowledge_base_rejected():
    with pytest.raises(ValueError):
        KnowledgeBase([])


@pytest.mark.parametrize(
    ("query", "expected_doc"),
    [
        ("Can I train Muay Thai on a long visa?", "dtv"),
        ("retirement visa 800,000 baht", "retirement"),
        ("90 day report address", "reporting"),
        ("married to a Thai citizen", "marriage"),
        ("Thailand Elite membership price", "privilege"),
        ("work permit Thai employer", "business-work-permit"),
    ],
)
def test_search_finds_relevant_article(kb, query, expected_doc):
    hits = kb.search(query, top_k=3)
    assert expected_doc in {h.chunk.doc_id for h in hits}


def test_search_can_filter_by_visa(kb):
    hits = kb.search("fee", visa_id="ltr")
    assert hits and all(h.chunk.visa_id == "ltr" for h in hits)


def test_search_with_only_stopwords_returns_nothing(kb):
    assert kb.search("what is the") == []


def test_hit_serializes_with_source(kb):
    hit = kb.search("DTV savings")[0].to_dict()
    assert hit["source"].startswith("https://")
    assert {"title", "heading", "text", "score"} <= hit.keys()
