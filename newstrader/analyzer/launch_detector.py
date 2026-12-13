"""Product/platform launch detector with night-before temporal verification & clustering."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from newstrader.analyzer.explainer import synthesize_explanation
from newstrader.analyzer.ticker_mapper import TickerInfo, is_sp500_ticker, resolve_ticker_from_text
from newstrader.config import Settings
from newstrader.models import LaunchCandidate, RawItem


_LAUNCH_ACTION_PATTERNS: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(launch(?:es|ing)?|set to launch|will launch)\b", re.I), 0.30, "Product / Platform Launch"),
    (re.compile(r"\b(releas(?:es|ing)?|set to release|will release)\b", re.I), 0.28, "Product / Software Release"),
    (re.compile(r"\b(unveil(?:s|ing)?|debut(?:s|ing)?|introduc(?:es|ing)?)\b", re.I), 0.25, "Product Unveiling"),
    (re.compile(r"\b(roll(?:s|ing)? out|rollout|goes live|going live|opens access)\b", re.I), 0.27, "Platform Rollout"),
    (re.compile(r"\b(available tomorrow|ships tomorrow|shipping tomorrow|arrives tomorrow|drops tomorrow)\b", re.I), 0.35, "Commercial Availability"),
    (re.compile(r"\b(launch event|keynote|product event|release date)\b", re.I), 0.22, "Launch Event"),
    (re.compile(r"\b(fda approval|pdufa|commercial launch)\b", re.I), 0.26, "Biotech / Regulatory Catalyst"),
]

_NEGATIVE_PATTERNS: list[tuple[re.Pattern[str], float]] = [
    (re.compile(r"\b(launched (?:yesterday|last week|last month|earlier)|already launched|retrospective|review:)\b", re.I), -0.45),
    (re.compile(r"\b(rumor|rumoured|leak(?:ed)?|next year|2027|2028|delayed|postponed|cancel(?:ed|led))\b", re.I), -0.35),
    (re.compile(r"\b(lawsuit|class action|investigation|bankruptcy|layoffs|recall)\b", re.I), -0.40),
    (re.compile(r"\b(why .* stock (?:fell|dropped|tanked|is down)|earnings call transcript)\b", re.I), -0.35),
]

_TOMORROW_RELATIVE_RE = re.compile(
    r"\b(tomorrow|tonight|overnight|tomorrow morning|next trading day|in less than 24 hours|less than 24h)\b",
    re.I,
)


def _target_dates(now_local: datetime) -> tuple[date, date, list[str]]:
    """Return (tomorrow_date, next_trading_date, date_string_variants) for night-before matching."""
    tomorrow = (now_local + timedelta(days=1)).date()
    # If Friday evening or Saturday, next trading day is Monday
    weekday = now_local.weekday()  # Mon=0 .. Sun=6
    if weekday == 4:  # Friday -> Monday
        next_trading = (now_local + timedelta(days=3)).date()
    elif weekday == 5:  # Saturday -> Monday
        next_trading = (now_local + timedelta(days=2)).date()
    else:
        next_trading = tomorrow

    variants: list[str] = []
    for d in {tomorrow, next_trading}:
        month_full = d.strftime("%B").lower()
        month_abbr = d.strftime("%b").lower()
        day_num = str(d.day)
        variants.extend(
            [
                f"{month_full} {day_num}",
                f"{month_abbr} {day_num}",
                f"{month_abbr}. {day_num}",
                f"{d.month}/{d.day}",
            ]
        )
    return tomorrow, next_trading, variants


def score_item_for_tomorrow_launch(
    item: RawItem,
    now_local: datetime | None = None,
) -> tuple[float, str, str]:
    """
    Score a RawItem on whether it signals a product/platform launch happening tomorrow.

    Returns:
        (confidence_score in [0, 1], launch_window_label, catalyst_type)
    """
    ref_now = now_local or datetime.now().astimezone()
    tomorrow, next_trading, date_variants = _target_dates(ref_now)
    text = f"{item.title} — {item.snippet}"
    lower = text.lower()

    score = 0.0
    catalyst_type = "Product / Platform Launch"

    # 1. Action verbs
    matched_action = False
    for pat, weight, cat in _LAUNCH_ACTION_PATTERNS:
        if pat.search(text):
            score += weight
            if not matched_action:
                catalyst_type = cat
                matched_action = True

    if not matched_action:
        return 0.0, "", catalyst_type

    # 2. Temporal check ("night before")
    launch_window = ""
    has_relative_tomorrow = bool(_TOMORROW_RELATIVE_RE.search(text))

    # Check if item's publication timestamp is stale (>36 hours old) when using relative "tomorrow"
    is_fresh_for_relative = True
    if item.published_at is not None:
        ref_utc = ref_now.astimezone(timezone.utc) if ref_now.tzinfo else ref_now.replace(tzinfo=timezone.utc)
        age_hours = (ref_utc - item.published_at).total_seconds() / 3600.0
        if age_hours > 30.0:
            is_fresh_for_relative = False
        elif age_hours < -2.0:
            is_fresh_for_relative = False

    matched_explicit_date = any(
        re.search(r"(?<!\d)" + re.escape(v) + r"(?!\d)", lower) for v in date_variants
    )

    if matched_explicit_date:
        score += 0.35
        if tomorrow != next_trading:
            launch_window = f"Next Trading Day ({next_trading.strftime('%b %d')}) / Tomorrow ({tomorrow.strftime('%b %d')})"
        else:
            launch_window = f"Tomorrow ({tomorrow.strftime('%b %d')})"
    elif has_relative_tomorrow and is_fresh_for_relative:
        score += 0.33
        launch_window = f"Tomorrow ({tomorrow.strftime('%b %d')})"
    elif has_relative_tomorrow and not is_fresh_for_relative:
        # Stale article that said "tomorrow" days ago -> launch already passed
        return 0.0, "", catalyst_type
    else:
        # Check for "this week" / "upcoming" as weaker signal only if very recent
        if item.published_at is not None:
            ref_utc = ref_now.astimezone(timezone.utc) if ref_now.tzinfo else ref_now.replace(tzinfo=timezone.utc)
            age_hours = (ref_utc - item.published_at).total_seconds() / 3600.0
            if age_hours <= 18.0 and re.search(r"\b(imminent|soon|this week|launching)\b", lower):
                score += 0.12
                launch_window = "Upcoming / Imminent"
            else:
                return 0.0, "", catalyst_type
        else:
            return 0.0, "", catalyst_type

    # 3. Negative / noise penalties
    for pat, penalty in _NEGATIVE_PATTERNS:
        if pat.search(text):
            score += penalty

    # 4. Source authority & engagement bonus
    if item.platform in ("company_news", "article", "blog"):
        score += 0.08
    if item.engagement >= 20:
        score += 0.06
    if item.engagement >= 200:
        score += 0.06

    bounded = max(0.0, min(1.0, score))
    return bounded, launch_window, catalyst_type


def _extract_product_name(title: str, company_name: str) -> str:
    """Heuristically extract the product/platform name from a headline."""
    # Look for quoted names first
    quoted = re.findall(r'["\u201c]([^"\u201d]{3,60})["\u201d]', title)
    if quoted:
        return quoted[0].strip()

    # Phrase after launch verb
    m = re.search(
        r"\b(?:launch(?:es|ing)?|releas(?:es|ing)?|unveil(?:s|ing)?|debut(?:s|ing)?|introduc(?:es|ing)?|rolls? out)\s+([^,.;:|–—]{3,65})",
        title,
        re.I,
    )
    if m:
        phrase = m.group(1).strip()
        phrase = re.sub(r"\b(?:tomorrow|tonight|on\s+\w+\s+\d{1,2})\b.*$", "", phrase, flags=re.I).strip(" -–—")
        if len(phrase) >= 3:
            return phrase

    short_co = company_name.split(",")[0].split(" Inc")[0].split(" Corp")[0].strip()
    return f"{short_co} Upcoming Release"


def detect_launch_candidates(
    items: list[RawItem],
    settings: Settings | None = None,
    now_local: datetime | None = None,
    allow_remote_ticker_lookup: bool = True,
) -> list[LaunchCandidate]:
    """Filter items for tomorrow's launches, resolve stock tickers, cluster, and rank."""
    cfg = settings or Settings()
    ref_now = now_local or datetime.now().astimezone()

    grouped: dict[str, list[tuple[RawItem, float, str, str, TickerInfo]]] = defaultdict(list)

    for item in items:
        conf, window, cat = score_item_for_tomorrow_launch(item, now_local=ref_now)
        if conf < cfg.min_confidence:
            continue

        ticker_info = resolve_ticker_from_text(
            item.title,
            item.snippet,
            allow_remote_lookup=allow_remote_ticker_lookup,
        )
        if not ticker_info:
            continue
        if cfg.sp500_only and not is_sp500_ticker(ticker_info.ticker):
            continue

        grouped[ticker_info.ticker].append((item, conf, window, cat, ticker_info))

    candidates: list[LaunchCandidate] = []
    for ticker, entries in grouped.items():
        # Sort supporting items by confidence + engagement
        entries.sort(key=lambda x: (x[1], x[0].engagement), reverse=True)
        top_item, top_conf, top_window, top_cat, ticker_info = entries[0]
        supporting_items = [e[0] for e in entries[:8]]

        distinct_platforms = sorted({e[0].platform for e in entries})
        distinct_sources = sorted({e[0].source_name for e in entries})

        # Multi-platform corroboration boosts confidence and buzz
        corroboration_boost = min(0.18, 0.05 * (len(distinct_sources) - 1))
        final_conf = min(1.0, top_conf + corroboration_boost)
        total_engagement = sum(e[0].engagement for e in entries)
        buzz_score = round(len(entries) * 1.5 + len(distinct_platforms) * 2.0 + min(5.0, total_engagement / 100.0), 2)

        product_name = _extract_product_name(top_item.title, ticker_info.company_name)
        explanation = synthesize_explanation(
            ticker=ticker,
            company_name=ticker_info.company_name,
            product_name=product_name,
            launch_window=top_window,
            sources=supporting_items,
            gemini_api_key=cfg.gemini_api_key,
        )

        candidates.append(
            LaunchCandidate(
                ticker=ticker,
                company_name=ticker_info.company_name,
                exchange=ticker_info.exchange,
                product_name=product_name,
                explanation=explanation,
                launch_window=top_window,
                confidence=round(final_conf, 3),
                buzz_score=buzz_score,
                catalyst_type=top_cat,
                platforms=distinct_platforms,
                sources=supporting_items,
            )
        )

    candidates.sort(key=lambda c: (c.confidence, c.buzz_score), reverse=True)
    return candidates[: cfg.max_results]
