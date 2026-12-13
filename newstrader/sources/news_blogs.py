"""RSS/Atom news, tech blogs, PR wires, and SEC EDGAR 8-K corporate filings."""

from __future__ import annotations

from newstrader.config import NEWS_AND_BLOG_FEEDS, SEC_USER_AGENT
from newstrader.models import PlatformCategory, RawItem
from newstrader.sources.base import get_shared_session, parse_feed_xml


def fetch_rss_feed(
    name: str,
    url: str,
    category: PlatformCategory,
    timeout: float = 12.0,
    limit: int = 25,
) -> list[RawItem]:
    """Fetch and parse a single news/blog/press-release RSS or Atom feed."""
    session = get_shared_session()
    try:
        resp = session.get(url, timeout=timeout)
        if resp.status_code != 200:
            return []
        return parse_feed_xml(
            resp.text,
            source_name=name,
            platform=category,
            limit=limit,
        )
    except Exception:
        return []


def fetch_sec_8k_feed(timeout: float = 12.0, limit: int = 30) -> list[RawItem]:
    """Fetch latest SEC EDGAR Form 8-K filings (material corporate announcements)."""
    session = get_shared_session(user_agent=SEC_USER_AGENT)
    url = (
        "https://www.sec.gov/cgi-bin/browse-edgar"
        f"?action=getcurrent&CIK=&type=8-K&company=&dateb=&owner=include&start=0&count={limit}&output=atom"
    )
    try:
        resp = session.get(url, timeout=timeout)
        if resp.status_code != 200:
            return []
        return parse_feed_xml(
            resp.text,
            source_name="SEC EDGAR 8-K",
            platform="company_news",
            limit=limit,
        )
    except Exception:
        return []


def get_configured_feeds() -> list[dict[str, str]]:
    return list(NEWS_AND_BLOG_FEEDS)
