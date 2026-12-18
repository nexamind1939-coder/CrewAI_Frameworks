from unittest.mock import Mock, patch

import pytest

from web_tools import WebToolError, extract_text, parse_duckduckgo_html, scrape_page

DDG_HTML = """
<div class="result results_links result--ad"><a class="result__a" href="https://ad.example">Ad</a></div>
<div class="result results_links">
  <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fsuede&rut=x">How to clean suede</a>
  <a class="result__snippet">Use a soft brush.</a>
</div>
<div class="result"><a class="result__a" href="javascript:alert(1)">bad</a></div>
<div class="result"><a class="result__a" href="https://second.example/">Second</a></div>
"""


def test_parse_duckduckgo_unwraps_links_and_skips_ads_and_non_http():
    results = parse_duckduckgo_html(DDG_HTML, max_results=5)
    assert [r.url for r in results] == ["https://example.com/suede", "https://second.example/"]
    assert results[0].title == "How to clean suede"
    assert results[0].snippet == "Use a soft brush."


def test_parse_respects_max_results():
    assert len(parse_duckduckgo_html(DDG_HTML, max_results=1)) == 1


def test_extract_text_strips_noise_and_truncates():
    html = "<html><body><nav>Menu</nav><script>x=1</script><main><p>Hello   world</p>" \
           "<p>" + "word " * 100 + "</p></main><footer>F</footer></body></html>"
    text = extract_text(html, max_chars=50)
    assert text.startswith("Hello world")
    assert "Menu" not in text and "x=1" not in text
    assert text.endswith("...[truncated]")


def test_scrape_rejects_non_http_urls():
    with pytest.raises(WebToolError):
        scrape_page("file:///etc/passwd")


def test_scrape_rejects_non_html():
    resp = Mock(headers={"Content-Type": "application/pdf"}, text="")
    resp.raise_for_status = Mock()
    with patch("web_tools.requests.get", return_value=resp), pytest.raises(WebToolError):
        scrape_page("https://example.com/file.pdf")
