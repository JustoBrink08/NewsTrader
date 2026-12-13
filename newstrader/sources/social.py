"""Social media sources: Reddit, Bluesky, Hacker News, and X/Twitter via web search."""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import quote_plus

from newstrader.config import REDDIT_SUBREDDITS
from newstrader.models import RawItem
from newstrader.sources.base import create_session, parse_datetime_safe
from newstrader.sources.web_search import search_duckduckgo


def fetch_reddit_search(query: str, timeout: float = 12.0, limit: int = 20) -> list[RawItem]:
    """Search Reddit's public JSON API for recent posts matching a launch query."""
    session = create_session(user_agent="NewsTraderBot/0.1 (by /u/newstrader_local)")
    url = f"https://www.reddit.com/search.json?q={quote_plus(query)}&sort=new&t=week&limit={limit}"
    try:
        resp = session.get(url, timeout=timeout)
        if resp.status_code != 200:
            return []
        data = resp.json()
        children = data.get("data", {}).get("children", [])
        items: list[RawItem] = []
        for child in children:
            post = child.get("data", {})
            title = (post.get("title") or "").strip()
            selftext = (post.get("selftext") or "").strip()
            permalink = post.get("permalink") or ""
            sub = post.get("subreddit") or "reddit"
            created_utc = post.get("created_utc")
            pub_dt = (
                datetime.fromtimestamp(float(created_utc), tz=timezone.utc)
                if created_utc
                else None
            )
            score = int(post.get("score") or 0) + int(post.get("num_comments") or 0)
            if title and permalink:
                items.append(
                    RawItem(
                        title=title,
                        snippet=selftext[:500],
                        url=f"https://www.reddit.com{permalink}",
                        source_name=f"Reddit r/{sub}",
                        platform="social",
                        published_at=pub_dt,
                        engagement=score,
                        query_matched=query,
                    )
                )
        return items
    except Exception:
        return []


def fetch_subreddit_new(subreddit: str, timeout: float = 12.0, limit: int = 20) -> list[RawItem]:
    """Fetch recent hot/new posts from a subreddit."""
    session = create_session(user_agent="NewsTraderBot/0.1 (by /u/newstrader_local)")
    url = f"https://www.reddit.com/r/{subreddit}/new.json?limit={limit}"
    try:
        resp = session.get(url, timeout=timeout)
        if resp.status_code != 200:
            return []
        data = resp.json()
        children = data.get("data", {}).get("children", [])
        items: list[RawItem] = []
        for child in children:
            post = child.get("data", {})
            title = (post.get("title") or "").strip()
            selftext = (post.get("selftext") or "").strip()
            permalink = post.get("permalink") or ""
            created_utc = post.get("created_utc")
            pub_dt = (
                datetime.fromtimestamp(float(created_utc), tz=timezone.utc)
                if created_utc
                else None
            )
            score = int(post.get("score") or 0) + int(post.get("num_comments") or 0)
            if title and permalink:
                items.append(
                    RawItem(
                        title=title,
                        snippet=selftext[:500],
                        url=f"https://www.reddit.com{permalink}",
                        source_name=f"Reddit r/{subreddit}",
                        platform="social",
                        published_at=pub_dt,
                        engagement=score,
                    )
                )
        return items
    except Exception:
        return []


def fetch_bluesky_search(query: str, timeout: float = 12.0, limit: int = 20) -> list[RawItem]:
    """Search Bluesky public posts using the unauthenticated ATProto AppView API."""
    session = create_session()
    url = (
        "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts"
        f"?q={quote_plus(query)}&sort=latest&limit={limit}"
    )
    try:
        resp = session.get(url, timeout=timeout)
        if resp.status_code != 200:
            return []
        data = resp.json()
        posts = data.get("posts", [])
        items: list[RawItem] = []
        for post in posts:
            record = post.get("record", {})
            text = (record.get("text") or "").strip()
            author = post.get("author", {}).get("handle") or "bsky"
            uri = post.get("uri") or ""
            rkey = uri.rsplit("/", 1)[-1] if "/" in uri else ""
            web_url = f"https://bsky.app/profile/{author}/post/{rkey}" if rkey else "https://bsky.app"
            pub_dt = parse_datetime_safe(record.get("createdAt") or post.get("indexedAt"))
            engagement = (
                int(post.get("likeCount") or 0)
                + int(post.get("repostCount") or 0)
                + int(post.get("replyCount") or 0)
            )
            if text:
                items.append(
                    RawItem(
                        title=text[:140],
                        snippet=text[:500],
                        url=web_url,
                        source_name=f"Bluesky @{author}",
                        platform="social",
                        published_at=pub_dt,
                        engagement=engagement,
                        query_matched=query,
                    )
                )
        return items
    except Exception:
        return []


def fetch_hacker_news(query: str, timeout: float = 12.0, limit: int = 20) -> list[RawItem]:
    """Search Hacker News via the public Algolia HN Search API."""
    session = create_session()
    url = (
        "https://hn.algolia.com/api/v1/search_by_date"
        f"?query={quote_plus(query)}&tags=story&hitsPerPage={limit}"
    )
    try:
        resp = session.get(url, timeout=timeout)
        if resp.status_code != 200:
            return []
        hits = resp.json().get("hits", [])
        items: list[RawItem] = []
        for hit in hits:
            title = (hit.get("title") or "").strip()
            story_url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}"
            pub_dt = parse_datetime_safe(hit.get("created_at"))
            engagement = int(hit.get("points") or 0) + int(hit.get("num_comments") or 0)
            if title:
                items.append(
                    RawItem(
                        title=title,
                        snippet=(hit.get("story_text") or "")[:500],
                        url=story_url,
                        source_name="Hacker News",
                        platform="social",
                        published_at=pub_dt,
                        engagement=engagement,
                        query_matched=query,
                    )
                )
        return items
    except Exception:
        return []


def fetch_x_posts_via_search(query: str, timeout: float = 12.0, limit: int = 10) -> list[RawItem]:
    """Discover X/Twitter launch posts via DuckDuckGo web search."""
    return search_duckduckgo(
        f'(site:x.com OR site:twitter.com) {query}',
        timeout=timeout,
        limit=limit,
        platform_override="social",
        source_label="X / Twitter (Web)",
    )


def get_monitored_subreddits() -> list[str]:
    return list(REDDIT_SUBREDDITS)
