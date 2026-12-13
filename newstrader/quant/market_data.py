"""Fetch real-time quotes, daily OHLCV, and intraday 5-minute bars from Yahoo Finance."""

from __future__ import annotations

from dataclasses import dataclass, field
import threading
import time
import pandas as pd
import requests


_YAHOO_LOCK = threading.Lock()
_YAHOO_SESSION: requests.Session | None = None


def _get_yahoo_session() -> requests.Session:
    """Return a cookie-seeded Yahoo Finance session to avoid 429 rate-limits."""
    global _YAHOO_SESSION
    with _YAHOO_LOCK:
        if _YAHOO_SESSION is None:
            sess = requests.Session()
            sess.headers.update(
                {
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                    "Accept": "application/json,text/plain,*/*",
                    "Accept-Language": "en-US,en;q=0.9",
                }
            )
            try:
                sess.get("https://fc.yahoo.com", timeout=6.0)
            except Exception:
                pass
            _YAHOO_SESSION = sess
        return _YAHOO_SESSION


@dataclass
class MarketSnapshot:
    ticker: str
    reference_price: float
    daily_df: pd.DataFrame
    intraday_df: pd.DataFrame
    hourly_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    exchange: str = ""
    currency: str = "USD"


def _fetch_yahoo_chart(ticker: str, interval: str, range_str: str, timeout: float = 12.0) -> dict | None:
    session = _get_yahoo_session()
    hosts = ("query1.finance.yahoo.com", "query2.finance.yahoo.com")
    for attempt, host in enumerate(hosts):
        url = (
            f"https://{host}/v8/finance/chart/{ticker}"
            f"?interval={interval}&range={range_str}&includePrePost=false"
        )
        try:
            resp = session.get(url, timeout=timeout)
            if resp.status_code == 429:
                time.sleep(0.4 * (attempt + 1))
                try:
                    session.get("https://fc.yahoo.com", timeout=5.0)
                except Exception:
                    pass
                continue
            if resp.status_code != 200:
                continue
            payload = resp.json()
            results = payload.get("chart", {}).get("result")
            if results:
                return results[0]
        except Exception:
            continue
    return None


def _chart_to_dataframe(result: dict) -> pd.DataFrame:
    timestamps = result.get("timestamp") or []
    quote_list = result.get("indicators", {}).get("quote") or []
    if not timestamps or not quote_list:
        return pd.DataFrame()

    q = quote_list[0]
    df = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(timestamps, unit="s", utc=True),
            "open": q.get("open"),
            "high": q.get("high"),
            "low": q.get("low"),
            "close": q.get("close"),
            "volume": q.get("volume"),
        }
    )
    df = df.dropna(subset=["open", "high", "low", "close"]).copy()
    df["volume"] = df["volume"].fillna(0.0).astype(float)
    for col in ("open", "high", "low", "close"):
        df[col] = df[col].astype(float)
    return df


def fetch_market_snapshot(
    ticker: str,
    timeout: float = 12.0,
    extended_resources: bool = True,
) -> MarketSnapshot | None:
    """Fetch 5-year (or 1-year) daily bars, 60-day 5m bars, and optional 2-year 1h intraday bars."""
    daily_raw = (
        _fetch_yahoo_chart(ticker, interval="1d", range_str="5y", timeout=timeout)
        if extended_resources
        else None
    )
    if not daily_raw:
        daily_raw = _fetch_yahoo_chart(ticker, interval="1d", range_str="1y", timeout=timeout)
    if not daily_raw:
        return None

    daily_df = _chart_to_dataframe(daily_raw)
    if daily_df.empty or len(daily_df) < 15:
        return None

    meta = daily_raw.get("meta", {})
    ref_price = float(
        meta.get("postMarketPrice")
        or meta.get("preMarketPrice")
        or meta.get("regularMarketPrice")
        or daily_df["close"].iloc[-1]
    )
    exchange = str(meta.get("exchangeName") or meta.get("fullExchangeName") or "")
    currency = str(meta.get("currency") or "USD")

    intraday_raw = _fetch_yahoo_chart(ticker, interval="5m", range_str="60d", timeout=timeout)
    intraday_df = _chart_to_dataframe(intraday_raw) if intraday_raw else pd.DataFrame()

    hourly_df = pd.DataFrame()
    if extended_resources:
        hourly_raw = _fetch_yahoo_chart(ticker, interval="1h", range_str="730d", timeout=timeout)
        if hourly_raw:
            hourly_df = _chart_to_dataframe(hourly_raw)

    return MarketSnapshot(
        ticker=ticker.upper(),
        reference_price=ref_price,
        daily_df=daily_df,
        intraday_df=intraday_df,
        hourly_df=hourly_df,
        exchange=exchange,
        currency=currency,
    )
