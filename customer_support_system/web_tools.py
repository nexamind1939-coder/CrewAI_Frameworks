"""Agent 2's web layer: search the web and scrape readable text from result pages.

Search uses the Serper (Google) API when SERPER_API_KEY is set, and otherwise
scrapes DuckDuckGo's HTML results page, so it works with no extra key.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlparse

import requests
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
NOISE_TAGS = ["script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg"]


class WebToolError(RuntimeError):
    """Raised for network or parsing failures; agents receive the message as text."""


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str


def _is_http_url(url: str) -> bool:
    return urlparse(url).scheme in {"http", "https"}


# ---------- search ----------

def search_web(
    query: str, max_results: int = 5, serper_api_key: str | None = None, timeout: int = 15
) -> list[SearchResult]:
    if serper_api_key:
        return _search_serper(query, max_results, serper_api_key, timeout)
    return _search_duckduckgo(query, max_results, timeout)


def _search_serper(query: str, max_results: int, api_key: str, timeout: int) -> list[SearchResult]:
    try:
        resp = requests.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "num": max_results},
            timeout=timeout,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise WebToolError(f"Serper search failed: {exc}") from exc
    return [
        SearchResult(item.get("title", ""), item["link"], item.get("snippet", ""))
        for item in resp.json().get("organic", [])[:max_results]
        if _is_http_url(item.get("link", ""))
    ]


def _search_duckduckgo(query: str, max_results: int, timeout: int) -> list[SearchResult]:
    try:
        resp = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise WebToolError(f"DuckDuckGo search failed: {exc}") from exc
    return parse_duckduckgo_html(resp.text, max_results)


def _unwrap_ddg_link(href: str) -> str:
    """DuckDuckGo wraps results as //duckduckgo.com/l/?uddg=<real url>."""
    parsed = urlparse(href)
    if "uddg" in parse_qs(parsed.query):
        return unquote(parse_qs(parsed.query)["uddg"][0])
    return href


def parse_duckduckgo_html(html: str, max_results: int = 5) -> list[SearchResult]:
    soup = BeautifulSoup(html, "html.parser")
    results: list[SearchResult] = []
    for block in soup.select("div.result"):
        link = block.select_one("a.result__a")
        if link is None or "result--ad" in block.get("class", []):
            continue
        url = _unwrap_ddg_link(link.get("href", ""))
        if not _is_http_url(url):
            continue
        snippet = block.select_one(".result__snippet")
        results.append(
            SearchResult(
                title=link.get_text(" ", strip=True),
                url=url,
                snippet=snippet.get_text(" ", strip=True) if snippet else "",
            )
        )
        if len(results) >= max_results:
            break
    return results


def format_search_results(results: list[SearchResult]) -> str:
    if not results:
        return "NO_RESULTS: the web search returned nothing for this query."
    return "\n\n".join(
        f"{i}. {r.title}\n   URL: {r.url}\n   {r.snippet}" for i, r in enumerate(results, 1)
    )


# ---------- scraping ----------

def scrape_page(url: str, max_chars: int = 4000, timeout: int = 15) -> str:
    """Download a page and return its main readable text, truncated to max_chars."""
    if not _is_http_url(url):
        raise WebToolError(f"Only http(s) URLs can be scraped, got: {url!r}")
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise WebToolError(f"Could not fetch {url}: {exc}") from exc

    content_type = resp.headers.get("Content-Type", "")
    if "html" not in content_type and "text" not in content_type:
        raise WebToolError(f"Skipped {url}: not an HTML page ({content_type or 'unknown type'})")

    return extract_text(resp.text, max_chars)


_BOILERPLATE = re.compile(r"(^|[-_ ])(nav|menu|sidebar|cookie|banner|breadcrumb|footer|header)", re.I)


def _is_boilerplate(tag) -> bool:
    if tag.attrs is None or tag.name in {"html", "body", "main", "article"}:
        return False
    if tag.get("role") in {"navigation", "banner", "menu", "contentinfo"}:
        return True
    marker = " ".join(tag.get("class", [])) + " " + (tag.get("id") or "")
    return bool(_BOILERPLATE.search(marker))


def extract_text(html: str, max_chars: int = 4000) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(NOISE_TAGS):
        tag.decompose()
    for tag in soup.find_all(_is_boilerplate):
        tag.decompose()
    root = soup.find("article") or soup.find("main") or soup.body or soup
    text = re.sub(r"\s+", " ", root.get_text(" ", strip=True)).strip()
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0] + " ...[truncated]"
    return text or "EMPTY_PAGE: no readable text found."
