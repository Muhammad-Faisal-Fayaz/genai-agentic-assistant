"""Tests for Day 2 — TF-IDF retrieval (the upgraded search).

The point of TF-IDF: a rare matching word (``laptop``) must outrank
common matching words (``costs``, ``the``), which Day 1's plain
keyword counting could not do.
"""

from src.retrieval import search_documents, tokenize
from src.tools import default_registry


def _write_docs(tmp_path):
    (tmp_path / "guide.md").write_text(
        "A laptop costs 85000 PKR in the campus shop.\n"
        "The shop costs money and the costs are listed in the shop.\n"
        "The library is open in the morning.\n",
        encoding="utf-8")
    (tmp_path / "notes.md").write_text(
        "laptop laptop laptop — local notes, never searched.\n",
        encoding="utf-8")
    return tmp_path


def test_tokenize_drops_stopwords():
    assert tokenize("What is the laptop price?") == ["laptop", "price"]


def test_rare_word_outranks_common_words(tmp_path):
    _write_docs(tmp_path)
    matches = search_documents("laptop costs in the shop",
                               data_dir=tmp_path)
    assert matches
    # The line with the rare word "laptop" wins, even though the
    # second line repeats the common words "costs"/"shop" more.
    assert "85000" in matches[0]["text"]
    assert matches[0]["score"] > matches[1]["score"]


def test_scores_are_between_zero_and_one_and_sorted(tmp_path):
    _write_docs(tmp_path)
    matches = search_documents("laptop shop costs", data_dir=tmp_path)
    scores = [m["score"] for m in matches]
    assert scores == sorted(scores, reverse=True)
    assert all(0 < s <= 1 for s in scores)


def test_no_overlap_returns_empty_not_invented(tmp_path):
    _write_docs(tmp_path)
    assert search_documents("zebra astronaut", data_dir=tmp_path) == []


def test_notes_file_is_not_searched(tmp_path):
    _write_docs(tmp_path)
    matches = search_documents("laptop", data_dir=tmp_path)
    assert all(m["file"] != "notes.md" for m in matches)


def test_top_k_limits_results(tmp_path):
    _write_docs(tmp_path)
    assert len(search_documents("shop costs", top_k=1,
                                data_dir=tmp_path)) == 1


def test_search_tool_uses_tfidf_ranking():
    # Real data/guide.md: the laptop line must be the top hit.
    result = default_registry().call("search", query="laptop price")
    assert result.success
    assert "85000" in result.output["matches"][0]["text"]
    assert result.output["matches"][0]["score"] > 0


def test_search_rejects_stopword_only_query():
    result = default_registry().call("search", query="what is the")
    assert not result.success
