"""Shared HTTP utilities, HTML text cleanup, and resilient RSS/Atom XML parsing."""

from __future__ import annotations

import html
import re
import threading
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import requests
from dateutil import parser as date_parser

from newstrader.config import USER_AGENT
from newstrader.models import PlatformCategory, RawItem


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_SOURCE_THREAD_LOCAL = threading.local()


def create_session(user_agent: str = USER_AGENT) -> requests.Session:
    """Create a configured requests.Session with realistic browser headers."""
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
            "Accept-Language": "en-US,en;q=0.9",
        }
    )
    return session


def get_shared_session(user_agent: str = USER_AGENT) -> requests.Session:
    """Return a thread-local reusable requests.Session keyed by User-Agent."""
    cache: dict[str, requests.Session] | None = getattr(_SOURCE_THREAD_LOCAL, "sessions", None)
    if cache is None:
        cache = {}
        _SOURCE_THREAD_LOCAL.sessions = cache
    sess = cache.get(user_agent)
    if sess is None:
        sess = create_session(user_agent=user_agent)
        cache[user_agent] = sess
    return sess


def strip_html(text: str | None) -> str:
    """Remove HTML tags and normalize whitespace."""
    if not text:
        return ""
    cleaned = html.unescape(text)
    cleaned = _TAG_RE.sub(" ", cleaned)
    return _WS_RE.sub(" ", cleaned).strip()


def parse_datetime_safe(value: str | None) -> datetime | None:
    """Parse RFC822/ISO8601 date strings into UTC-aware datetimes."""
    if not value:
        return None
    raw = value.strip()
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        dt = date_parser.parse(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(elem: ET.Element, *names: str) -> str:
    wanted = set(names)
    for child in elem:
        if _local_name(child.tag) in wanted:
            text = "".join(child.itertext()).strip()
            if text:
                return text
    return ""


def parse_feed_xml(
    xml_text: str,
    source_name: str,
    platform: PlatformCategory,
    limit: int = 30,
    query_matched: str = "",
) -> list[RawItem]:
    """Parse RSS 2.0 or Atom XML into RawItem objects without external dependencies."""
    items: list[RawItem] = []
    if not xml_text or not xml_text.strip():
        return items

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    root_name = _local_name(root.tag)

    if root_name == "rss" or root.find("channel") is not None:
        channel_el = root.find("channel")
        channel = channel_el if channel_el is not None else root
        for node in channel.findall("item")[:limit]:
            title = strip_html(_child_text(node, "title"))
            link = _child_text(node, "link").strip()
            desc = strip_html(_child_text(node, "description", "encoded", "summary"))
            pub = parse_datetime_safe(_child_text(node, "pubdate", "date", "published", "updated"))
            if title and link:
                items.append(
                    RawItem(
                        title=title,
                        snippet=desc[:500],
                        url=link,
                        source_name=source_name,
                        platform=platform,
                        published_at=pub,
                        query_matched=query_matched,
                    )
                )
    else:
        # Atom feed
        entries = [el for el in root if _local_name(el.tag) == "entry"]
        for entry in entries[:limit]:
            title = strip_html(_child_text(entry, "title"))
            link = ""
            for child in entry:
                if _local_name(child.tag) == "link":
                    href = child.attrib.get("href", "").strip()
                    rel = child.attrib.get("rel", "alternate")
                    if href and (rel == "alternate" or not link):
                        link = href
            if not link:
                link = _child_text(entry, "id").strip()
            desc = strip_html(_child_text(entry, "summary", "content"))
            pub = parse_datetime_safe(_child_text(entry, "updated", "published"))
            if title and link:
                items.append(
                    RawItem(
                        title=title,
                        snippet=desc[:500],
                        url=link,
                        source_name=source_name,
                        platform=platform,
                        published_at=pub,
                        query_matched=query_matched,
                    )
                )

    return items
