"""End-to-end pipeline orchestrating discovery, launch detection, and TP/SL optimization."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from newstrader.analyzer.explainer import synthesize_explanation
from newstrader.analyzer.launch_detector import detect_launch_candidates
from newstrader.analyzer.sentiment import analyze_product_favorability
from newstrader.analyzer.ticker_mapper import TickerInfo, lookup_ticker_yahoo
from newstrader.config import Settings
from newstrader.models import AlertResult, LaunchCandidate, RawItem
from newstrader.quant.market_data import MarketSnapshot, fetch_market_snapshot
from newstrader.quant.optimizer import optimize_tp_sl
from newstrader.sources.collector import collect_all_sources, search_company_news


def _build_alert_result(
    cand: LaunchCandidate,
    snap: MarketSnapshot,
    cfg: Settings,
    raw_pool: list[RawItem] | None = None,
    filter_high_beta: bool = False,
) -> AlertResult | None:
    """Run TP/SL optimization and attach decoupled product favorability."""
    rec = optimize_tp_sl(
        snap,
        catalyst_confidence=cand.confidence,
        tight_tp_mode=cfg.tight_tp_mode,
        use_extended_resources=cfg.use_extended_resources,
        require_open_confirmation=cfg.require_open_confirmation,
        max_atr_pct=cfg.max_atr_pct,
        min_gap_pct=cfg.min_gap_pct,
        max_gap_pct=cfg.max_gap_pct,
    )
    atr_pct = rec.atr_14_points / max(rec.reference_price, 1e-6)
    if filter_high_beta and cfg.max_atr_pct > 0.0 and atr_pct >= cfg.max_atr_pct:
        return None
    # Purely informational for the user; computed after optimization and never affects the algo
    fav = analyze_product_favorability(
        ticker=cand.ticker,
        company_name=cand.company_name,
        product_name=cand.product_name,
        existing_sources=cand.sources,
        raw_pool=raw_pool,
        gemini_api_key=cfg.gemini_api_key,
        timeout=cfg.request_timeout,
    )
    return AlertResult(candidate=cand, trade_setup=rec, product_favorability=fav)


def run_scan(
    settings: Settings | None = None,
    extra_query: str | None = None,
    now_local: datetime | None = None,
) -> tuple[list[AlertResult], int, dict[str, int]]:
    """Run full multi-platform scan -> launch detection -> TP/SL optimization."""
    cfg = settings or Settings()
    ref_now = now_local or datetime.now().astimezone()

    raw_items, source_counts = collect_all_sources(
        settings=cfg,
        reference_dt=ref_now,
        extra_query=extra_query,
    )
    candidates = detect_launch_candidates(
        raw_items,
        settings=cfg,
        now_local=ref_now,
        allow_remote_ticker_lookup=True,
        apply_limit=False,
    )

    results: list[AlertResult] = []
    if not candidates:
        return results, len(raw_items), source_counts

    def _evaluate(cand: LaunchCandidate) -> AlertResult | None:
        snap = fetch_market_snapshot(
            cand.ticker,
            timeout=cfg.request_timeout,
            extended_resources=cfg.use_extended_resources,
        )
        if snap is None:
            return AlertResult(candidate=cand, trade_setup=None, error="Could not fetch market OHLCV data")
        return _build_alert_result(
            cand,
            snap,
            cfg,
            raw_pool=raw_items,
            filter_high_beta=True,
        )

    with ThreadPoolExecutor(max_workers=min(6, len(candidates))) as pool:
        results = [r for r in pool.map(_evaluate, candidates) if r is not None]

    # Keep valid trade setups ahead of market-data fetch errors when truncating to max_results
    results.sort(key=lambda r: r.trade_setup is None)
    return results[: cfg.max_results], len(raw_items), source_counts


def run_analyze_ticker(
    ticker_or_company: str,
    event_description: str = "",
    settings: Settings | None = None,
) -> AlertResult:
    """Analyze a specific stock ticker + optional launch event description."""
    cfg = settings or Settings()
    sym = ticker_or_company.strip().upper()

    info = lookup_ticker_yahoo(sym) or TickerInfo(ticker=sym, company_name=sym)
    sources = search_company_news(info.company_name, catalyst_hint=event_description, timeout=cfg.request_timeout)

    product_name = event_description.strip() or "Upcoming Product / Platform Catalyst"
    explanation = (
        event_description.strip()
        if event_description.strip() and not sources
        else synthesize_explanation(
            ticker=info.ticker,
            company_name=info.company_name,
            product_name=product_name,
            launch_window="Upcoming Launch",
            sources=sources,
            gemini_api_key=cfg.gemini_api_key,
        )
    )
    if event_description.strip() and sources and not cfg.gemini_api_key:
        explanation = f"{event_description.strip()} | {explanation}"

    platforms = sorted({s.platform for s in sources}) if sources else ["manual"]
    cand = LaunchCandidate(
        ticker=info.ticker,
        company_name=info.company_name,
        exchange=info.exchange,
        product_name=product_name,
        explanation=explanation,
        launch_window="Target Launch Session",
        confidence=0.80 if event_description else 0.65,
        buzz_score=round(len(sources) * 1.5, 2),
        platforms=platforms,
        sources=sources[:5],
    )

    snap = fetch_market_snapshot(
        info.ticker,
        timeout=cfg.request_timeout,
        extended_resources=cfg.use_extended_resources,
    )
    if snap is None:
        return AlertResult(candidate=cand, trade_setup=None, error=f"No market data found for {info.ticker}")

    res = _build_alert_result(cand, snap, cfg, raw_pool=sources, filter_high_beta=False)
    assert res is not None
    return res
