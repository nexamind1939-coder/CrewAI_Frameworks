import pytest

pytest.importorskip("langchain_community")

from rag import Passage, _cosine, format_passages  # noqa: E402


@pytest.mark.parametrize("dist,expected", [(0.0, 1.0), (0.8, 0.6), (2.0, 0.0), (3.0, 0.0)])
def test_cosine_from_squared_l2(dist, expected):
    assert _cosine(dist) == pytest.approx(expected)


def test_format_passages_empty_sentinel():
    assert format_passages([]).startswith("NO_RELEVANT_DOCUMENTS")


def test_format_passages_includes_source():
    assert "[Source: a.md | relevance 0.50]" in format_passages([Passage("x", "a.md", 0.5)])
