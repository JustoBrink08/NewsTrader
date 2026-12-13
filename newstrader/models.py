"""Data models for discovered posts, launch candidates, and TP/SL trade setups."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


PlatformCategory = Literal["social", "blog", "article", "company_news", "web_search", "platform"]


class RawItem(BaseModel):
    """A single discovered news article, blog post, press release, or social post."""

    title: str
    snippet: str = ""
    url: str
    source_name: str
    platform: PlatformCategory
    published_at: datetime | None = None
    engagement: int = 0  # upvotes / likes / comments / score if available
    query_matched: str = ""


class LaunchCandidate(BaseModel):
    """A clustered, ticker-mapped upcoming product/platform launch event."""

    ticker: str
    company_name: str
    exchange: str = ""
    product_name: str
    explanation: str
    launch_window: str  # e.g. "Tomorrow (Dec 13)" or "Next Trading Day"
    confidence: float = Field(ge=0.0, le=1.0)
    buzz_score: float = Field(ge=0.0)
    catalyst_type: str = "Product / Platform Launch"
    platforms: list[str] = Field(default_factory=list)
    sources: list[RawItem] = Field(default_factory=list)


class TPSLRecommendation(BaseModel):
    """Quantitatively optimized Take Profit and Stop Loss recommendation."""

    ticker: str
    reference_price: float
    tp_points: float
    sl_points: float
    tp_price: float
    sl_price: float
    tp_pct: float
    sl_pct: float
    reward_risk_ratio: float
    win_probability: float  # Empirical probability of hitting TP before SL
    expected_return_pct: float  # Net expected return per trade after estimated slippage
    avg_minutes_to_tp: float | None = None
    atr_14_points: float
    avg_open_pop_points: float  # Median Open -> High pop on active/catalyst days
    catalyst_pop_multiplier: float
    overnight_gap_p90_pct: float
    suggested_max_leverage: float
    sample_days_analyzed: int
    catalyst_days_found: int
    execution_note: str


class ProductFavorability(BaseModel):
    """User-facing public + Wall Street sentiment summary (decoupled from quant algorithm)."""

    favorability_pct: float = Field(ge=0.0, le=100.0)
    public_favorability_pct: float = Field(ge=0.0, le=100.0)
    wallstreet_favorability_pct: float = Field(ge=0.0, le=100.0)
    analyst_consensus: str = ""
    public_summary: str
    wallstreet_summary: str
    explanation: str
    sample_size: int = 0


class AlertResult(BaseModel):
    """Complete output card combining the stock, product explanation, and TP/SL points."""

    candidate: LaunchCandidate
    trade_setup: TPSLRecommendation | None = None
    product_favorability: ProductFavorability | None = None
    error: str | None = None
