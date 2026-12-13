"""Concurrent collector aggregating social media, blogs, news, PR wires, and web search."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Callable

from newstrader.config import SOCIAL_SEARCH_QUERIES, Settings
from newstrader.models import RawItem
from newstrader.sources.news_blogs import fetch_rss_feed, fetch_sec_8k_feed, get_configured_feeds
from newstrader.sources.social import (
    fetch_bluesky_search,
    fetch_hacker_news,
    fetch_reddit_search,
    fetch_subreddit_new,
    fetch_x_posts_via_search,
    get_monitored_subreddits,
)
from newstrader.sources.web_search import (
    build_tomorrow_queries,
    search_duckduckgo,
    search_google_news_rss,
)


def _dedupe_items(items: list[RawItem]) -> list[RawItem]:
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    unique: list[RawItem] = []

    for item in items:
        norm_url = item.url.split("?")[0].rstrip("/").lower()
        norm_title = " ".join(item.title.lower().split())[:110]
        if norm_url in seen_urls or norm_title in seen_titles:
            continue
        seen_urls.add(norm_url)
        seen_titles.add(norm_title)
        unique.append(item)

    return unique


def collect_all_sources(
    settings: Settings | None = None,
    reference_dt: datetime | None = None,
    extra_query: str | None = None,
) -> tuple[list[RawItem], dict[str, int]]:
    """Concurrently scrape and search every configured platform."""
    cfg = settings or Settings()
    tasks: list[tuple[str, Callable[[], list[RawItem]]]] = []

    # 1. RSS News, Tech Blogs, Product Hunt, PR Newswire, GlobeNewswire
    for feed in get_configured_feeds():
        tasks.append(
            (
                feed["name"],
                lambda f=feed: fetch_rss_feed(
                    f["name"],
                    f["url"],
                    f["category"],  # type: ignore[arg-type]
                    timeout=cfg.request_timeout,
                ),
            )
        )

    # 2. SEC EDGAR 8-K filings
    tasks.append(("SEC EDGAR 8-K", lambda: fetch_sec_8k_feed(timeout=cfg.request_timeout)))

    # 3. Web search & Google News for tomorrow's launches
    tomorrow_queries = build_tomorrow_queries(reference_dt=reference_dt)
    if extra_query:
        tomorrow_queries.insert(0, extra_query)

    for q in tomorrow_queries[:6]:
        tasks.append((f"GoogleNews:{q[:24]}", lambda query=q: search_google_news_rss(query, timeout=cfg.request_timeout)))

    for q in tomorrow_queries[:4]:
        tasks.append((f"DDG:{q[:24]}", lambda query=q: search_duckduckgo(query, timeout=cfg.request_timeout)))

    # 4. Social media: Reddit, Bluesky, Hacker News, X/Twitter via search
    for q in SOCIAL_SEARCH_QUERIES[:4]:
        tasks.append((f"Reddit:{q}", lambda query=q: fetch_reddit_search(query, timeout=cfg.request_timeout)))
        tasks.append((f"Bluesky:{q}", lambda query=q: fetch_bluesky_search(query, timeout=cfg.request_timeout)))

    for sub in get_monitored_subreddits()[:6]:
        tasks.append((f"r/{sub}", lambda s=sub: fetch_subreddit_new(s, timeout=cfg.request_timeout, limit=15)))

    for q in ["launches tomorrow", "launching tomorrow", "release tomorrow"]:
        tasks.append((f"HN:{q}", lambda query=q: fetch_hacker_news(query, timeout=cfg.request_timeout)))

    tasks.append(("X/Twitter", lambda: fetch_x_posts_via_search('"launches tomorrow" OR "launching tomorrow"', timeout=cfg.request_timeout)))

    all_items: list[RawItem] = []
    source_counts: dict[str, int] = {}

    with ThreadPoolExecutor(max_workers=cfg.max_workers) as pool:
        future_map = {pool.submit(fn): label for label, fn in tasks}
        for fut in as_completed(future_map):
            label = future_map[fut]
            try:
                res = fut.result()
                source_counts[label] = len(res)
                all_items.extend(res)
            except Exception:
                source_counts[label] = 0

    return _dedupe_items(all_items), source_counts


def search_company_news(company_or_ticker: str, catalyst_hint: str = "", timeout: float = 12.0) -> list[RawItem]:
    """Targeted multi-platform search for a specific company or ticker."""
    q_parts = [company_or_ticker]
    if catalyst_hint:
        q_parts.append(catalyst_hint)
    else:
        q_parts.append("launch OR release OR announcement")
    query = " ".join(q_parts)

    tasks: list[Callable[[], list[RawItem]]] = [
        lambda: search_google_news_rss(query, timeout=timeout, limit=10),
        lambda: search_duckduckgo(f"{company_or_ticker} launch release", timeout=timeout, limit=8),
        lambda: fetch_reddit_search(f"{company_or_ticker} launch", timeout=timeout, limit=10),
        lambda: fetch_bluesky_search(f"{company_or_ticker} launch", timeout=timeout, limit=10),
        lambda: fetch_hacker_news(company_or_ticker, timeout=timeout, limit=8),
    ]

    items: list[RawItem] = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for fut in as_completed([pool.submit(fn) for fn in tasks]):
            try:
                items.extend(fut.result())
            except Exception:
                pass

    # Filter out loose search matches that don't actually mention the company/ticker
    tokens = [t.lower().strip(".,") for t in company_or_ticker.split() if len(t.strip(".,")) >= 3]
    key_token = tokens[0] if tokens else company_or_ticker.lower()
    relevant = [
        it for it in items
        if key_token in it.title.lower() or key_token in it.snippet.lower()
    ]
    return _dedupe_items(relevant or items)
