"""Configuration, RSS/blog/PR feeds, and search query templates for NewsTrader."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import os
from dotenv import load_dotenv

load_dotenv()


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)
SEC_USER_AGENT = "NewsTraderResearch/0.1 (contact: research@localhost.local)"


# Major tech, media, biotech, consumer, and finance blogs/news/PR wires (all public RSS/Atom)
NEWS_AND_BLOG_FEEDS: list[dict[str, str]] = [
    {"name": "TechCrunch", "category": "blog", "url": "https://techcrunch.com/feed/"},
    {"name": "The Verge", "category": "blog", "url": "https://www.theverge.com/rss/index.xml"},
    {"name": "Ars Technica", "category": "blog", "url": "https://feeds.arstechnica.com/arstechnica/index"},
    {"name": "VentureBeat", "category": "blog", "url": "https://venturebeat.com/feed/"},
    {"name": "9to5Mac", "category": "blog", "url": "https://9to5mac.com/feed/"},
    {"name": "9to5Google", "category": "blog", "url": "https://9to5google.com/feed/"},
    {"name": "Engadget", "category": "blog", "url": "https://www.engadget.com/rss.xml"},
    {"name": "Product Hunt", "category": "platform", "url": "https://www.producthunt.com/feed"},
    {"name": "PR Newswire Tech", "category": "company_news", "url": "https://www.prnewswire.com/rss/technology-latest-news/technology-latest-news-list.rss"},
    {"name": "PR Newswire Consumer", "category": "company_news", "url": "https://www.prnewswire.com/rss/consumer-technology-latest-news/consumer-technology-latest-news-list.rss"},
    {"name": "GlobeNewswire Tech", "category": "company_news", "url": "https://www.globenewswire.com/RssFeed/subjectcode/27-Technology/feedTitle/GlobeNewswire%20-%20Technology"},
    {"name": "Yahoo Finance News", "category": "article", "url": "https://finance.yahoo.com/news/rssindex"},
    {"name": "MarketWatch Top Stories", "category": "article", "url": "https://feeds.content.dowjones.io/public/rss/mw_topstories"},
]

# Subreddits monitored for upcoming product/platform launches & catalysts
REDDIT_SUBREDDITS: list[str] = [
    "stocks",
    "wallstreetbets",
    "investing",
    "technology",
    "hardware",
    "nvidia",
    "apple",
    "amd",
    "singularity",
    "biotechplays",
]

# Keywords indicating an upcoming launch/release (especially next-day)
LAUNCH_SEARCH_PHRASES: list[str] = [
    "launches tomorrow",
    "launching tomorrow",
    "releases tomorrow",
    "available tomorrow",
    "unveils tomorrow",
    "goes live tomorrow",
    "product launch tomorrow",
    "rollout tomorrow",
    "launch event tomorrow",
    "releasing tomorrow",
]

SOCIAL_SEARCH_QUERIES: list[str] = [
    "launches tomorrow",
    "launching tomorrow",
    "releases tomorrow",
    "available tomorrow",
    "launch event tomorrow",
    "ships tomorrow",
]


@dataclass
class Settings:
    gemini_api_key: str | None = field(default_factory=lambda: os.getenv("GEMINI_API_KEY") or None)
    min_confidence: float = field(
        default_factory=lambda: float(os.getenv("NEWSTRADER_MIN_CONFIDENCE", "0.40"))
    )
    watch_time: str = field(default_factory=lambda: os.getenv("NEWSTRADER_WATCH_TIME", "20:00"))
    max_results: int = field(default_factory=lambda: int(os.getenv("NEWSTRADER_MAX_RESULTS", "10")))
    notify_macos: bool = field(
        default_factory=lambda: os.getenv("NEWSTRADER_NOTIFY_MACOS", "true").lower() == "true"
    )
    sp500_only: bool = field(
        default_factory=lambda: os.getenv("NEWSTRADER_SP500_ONLY", "true").lower() == "true"
    )
    use_extended_resources: bool = field(
        default_factory=lambda: os.getenv("NEWSTRADER_EXTENDED_RESOURCES", "true").lower() == "true"
    )
    tight_tp_mode: bool = field(
        default_factory=lambda: os.getenv("NEWSTRADER_TIGHT_TP_MODE", "true").lower() == "true"
    )
    require_open_confirmation: bool = field(
        default_factory=lambda: os.getenv("NEWSTRADER_OPEN_CONFIRMATION", "true").lower() == "true"
    )
    max_atr_pct: float = field(
        default_factory=lambda: float(os.getenv("NEWSTRADER_MAX_ATR_PCT", "0.040"))
    )
    min_gap_pct: float = field(
        default_factory=lambda: float(os.getenv("NEWSTRADER_MIN_GAP_PCT", "-0.010"))
    )
    max_gap_pct: float = field(
        default_factory=lambda: float(os.getenv("NEWSTRADER_MAX_GAP_PCT", "0.015"))
    )
    request_timeout: float = 12.0
    max_workers: int = 10


def get_tomorrow_and_next_trading(reference_dt: datetime | None = None) -> tuple[date, date]:
    """Return (tomorrow_date, next_trading_date) handling Friday/Saturday weekend skips."""
    now = reference_dt or datetime.now()
    tomorrow = (now + timedelta(days=1)).date()
    weekday = now.weekday()
    if weekday == 4:  # Friday -> Monday
        next_trading = (now + timedelta(days=3)).date()
    elif weekday == 5:  # Saturday -> Monday
        next_trading = (now + timedelta(days=2)).date()
    else:
        next_trading = tomorrow
    return tomorrow, next_trading
