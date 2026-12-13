"""Live internet search sources (Google News RSS + DuckDuckGo HTML search)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

from newstrader.config import LAUNCH_SEARCH_PHRASES
from newstrader.models import RawItem
from newstrader.sources.base import create_session, parse_feed_xml, strip_html


class _DuckDuckGoHTMLParser(HTMLParser):
    """Lightweight HTML parser for DuckDuckGo HTML search results."""

    def __init__(self) -> None:
        super().__init__()
        self.results: list[dict[str, str]] = []
        self._in_title_link = False
        self._in_snippet = False
        self._cur_title: list[str] = []
        self._cur_snippet: list[str] = []
        self._cur_href: str = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_dict = dict(attrs)
        cls = attr_dict.get("class", "") or ""
        if tag == "a" and "result__a" in cls:
            self._in_title_link = True
            self._cur_title = []
            self._cur_href = attr_dict.get("href", "") or ""
        elif tag in ("a", "div", "span") and "result__snippet" in cls:
            self._in_snippet = True
            self._cur_snippet = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_title_link:
            self._in_title_link = False
            title = strip_html("".join(self._cur_title))
            href = _unwrap_ddg_url(self._cur_href)
            if title and href:
                self.results.append({"title": title, "url": href, "snippet": ""})
        elif self._in_snippet and tag in ("a", "div", "span"):
            self._in_snippet = False
            snippet = strip_html("".join(self._cur_snippet))
            if self.results and not self.results[-1]["snippet"]:
                self.results[-1]["snippet"] = snippet

    def handle_data(self, data: str) -> None:
        if self._in_title_link:
            self._cur_title.append(data)
        elif self._in_snippet:
            self._cur_snippet.append(data)


def _unwrap_ddg_url(href: str) -> str:
    """Extract target URL from DuckDuckGo redirect links."""
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        if "uddg" in qs and qs["uddg"]:
            return unquote(qs["uddg"][0])
    return href


def search_google_news_rss(
    query: str,
    timeout: float = 12.0,
    limit: int = 15,
) -> list[RawItem]:
    """Query Google News RSS for fresh articles matching a query."""
    session = create_session()
    encoded = quote_plus(query)
    url = f"https://news.google.com/rss/search?q={encoded}+when:3d&hl=en-US&gl=US&ceid=US:en"
    try:
        resp = session.get(url, timeout=timeout)
        if resp.status_code != 200:
            return []
        return parse_feed_xml(
            resp.text,
            source_name="Google News",
            platform="article",
            limit=limit,
            query_matched=query,
        )
    except Exception:
        return []


def search_duckduckgo(
    query: str,
    timeout: float = 12.0,
    limit: int = 12,
    platform_override: str = "web_search",
    source_label: str = "DuckDuckGo Web",
) -> list[RawItem]:
    """Search the public web via DuckDuckGo HTML endpoint from the user's machine."""
    session = create_session()
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    try:
        resp = session.get(url, timeout=timeout)
        if resp.status_code != 200:
            return []
        parser = _DuckDuckGoHTMLParser()
        parser.feed(resp.text)
        items: list[RawItem] = []
        for row in parser.results[:limit]:
            items.append(
                RawItem(
                    title=row["title"],
                    snippet=row["snippet"][:500],
                    url=row["url"],
                    source_name=source_label,
                    platform=platform_override,  # type: ignore[arg-type]
                    published_at=None,
                    query_matched=query,
                )
            )
        return items
    except Exception:
        return []


def build_tomorrow_queries(reference_dt: datetime | None = None) -> list[str]:
    """Build search queries targeting launches scheduled for tomorrow / next trading day."""
    now = reference_dt or datetime.now()
    tomorrow = now + timedelta(days=1)
    # Also include Monday when running on Friday/Saturday
    weekday = now.weekday()
    if weekday == 4:
        next_trading = now + timedelta(days=3)
    elif weekday == 5:
        next_trading = now + timedelta(days=2)
    else:
        next_trading = tomorrow

    def _fmt(dt: datetime) -> tuple[str, str]:
        if _supports_dash_fmt():
            return dt.strftime("%B %-d"), dt.strftime("%b %-d")
        return dt.strftime("%B %d").replace(" 0", " "), dt.strftime("%b %d").replace(" 0", " ")

    month_full, month_abbr = _fmt(tomorrow)
    queries = list(LAUNCH_SEARCH_PHRASES[:6])
    queries.extend(
        [
            f'("product launch" OR "launches" OR "release date") "{month_full}" stock OR company',
            f'("launches" OR "available" OR "rollout") "{month_abbr}" new product OR platform',
            '"company" "launches tomorrow" OR "releasing tomorrow"',
        ]
    )
    if next_trading.date() != tomorrow.date():
        nt_full, nt_abbr = _fmt(next_trading)
        queries.append(f'("launches" OR "releases" OR "rollout") "{nt_full}" OR "{nt_abbr}"')
    return queries


def _supports_dash_fmt() -> bool:
    try:
        datetime.now().strftime("%-d")
        return True
    except ValueError:
        return False


def fetch_article_excerpt(url: str, timeout: float = 8.0, max_chars: int = 1800) -> str:
    """Fetch an article URL and extract clean paragraph text for better launch verification."""
    session = create_session()
    try:
        resp = session.get(url, timeout=timeout, allow_redirects=True)
        if resp.status_code != 200 or "text/html" not in resp.headers.get("Content-Type", "text/html"):
            return ""
        text = resp.text
        # Remove script/style blocks first
        text = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", text, flags=re.IGNORECASE | re.DOTALL)
        paragraphs = re.findall(r"<p[^>]*>(.*?)</p>", text, flags=re.IGNORECASE | re.DOTALL)
        cleaned_parts = [strip_html(p) for p in paragraphs]
        cleaned_parts = [p for p in cleaned_parts if len(p) > 40]
        joined = " ".join(cleaned_parts)
        return joined[:max_chars]
    except Exception:
        return ""
