"""Public & Wall Street product favorability analyzer (informational only; decoupled from trading algo)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import math
import re
import threading

from pydantic import BaseModel, Field

from newstrader.analyzer.explainer import call_gemini_interaction
from newstrader.models import ProductFavorability, RawItem
from newstrader.quant.market_data import _get_yahoo_session
from newstrader.sources.collector import _dedupe_items
from newstrader.sources.social import fetch_bluesky_search, fetch_hacker_news, fetch_reddit_search
from newstrader.sources.web_search import search_duckduckgo, search_google_news_rss


_CRUMB_LOCAL = threading.local()

_POS_PUBLIC_WORDS = {
    "amazing", "awesome", "best", "breakthrough", "bullish", "clean", "commend", "dominant",
    "eager", "excellent", "excited", "exciting", "fast", "favorite", "gamechanger", "great",
    "hype", "impressive", "incredible", "innovative", "love", "loved", "milestone", "outperform",
    "praise", "promising", "recommend", "revolutionary", "smooth", "solid", "standout", "strong",
    "stunning", "superior", "top", "upgrade", "winner", "worth",
}
_NEG_PUBLIC_WORDS = {
    "awful", "bad", "boring", "broken", "buggy", "cancel", "concern", "controversy", "crash",
    "criticize", "disappoint", "disappointed", "disappointing", "delay", "delayed", "disaster",
    "dud", "expensive", "fail", "failed", "flawed", "flop", "garbage", "hate", "issue",
    "issues", "lackluster", "lag", "late", "mediocre", "miss", "overpriced", "poor", "problem",
    "recall", "regression", "skeptical", "slow", "terrible", "trash", "underwhelming", "weak",
    "worse", "worst",
}
_POS_WS_WORDS = {
    "upgrade", "upgrades", "upgraded", "outperform", "overweight", "buy", "bullish", "raises",
    "raised", "boost", "boosts", "beat", "strong", "reiterate", "reiterates", "upside",
    "catalyst", "tailwind",
}
_POS_WS_PHRASES = ("top pick", "strong buy", "price target raised")
_NEG_WS_WORDS = {
    "downgrade", "downgrades", "downgraded", "underperform", "underweight", "sell", "bearish",
    "cuts", "cut", "lowered", "lowers", "miss", "misses", "headwind", "overvalued", "warning",
    "caution", "risk",
}
_NEG_WS_PHRASES = ("price target cut", "strong sell")
_NEGATION_WORDS = {"no", "not", "never", "neither", "without", "hardly", "barely"}
_WORD_RE = re.compile(r"[a-z]+")


@dataclass
class _AnalystSnapshot:
    summary_label: str
    score_pct: float | None
    analyst_count: int
    upside_pct: float | None


class _GeminiFavorabilitySummary(BaseModel):
    public_summary: str = Field(description="One concise sentence summarizing public reviews and comments.")
    wallstreet_summary: str = Field(description="One concise sentence summarizing Wall Street ratings and coverage.")
    explanation: str = Field(description="One to two sentence plain-English explanation of the overall favorability percentage.")


def _get_yahoo_crumb(timeout: float = 8.0, force_refresh: bool = False) -> str | None:
    if force_refresh:
        _CRUMB_LOCAL.crumb = None
    cached: str | None = getattr(_CRUMB_LOCAL, "crumb", None)
    if cached:
        return cached
    sess = _get_yahoo_session()
    try:
        resp = sess.get("https://query1.finance.yahoo.com/v1/test/getcrumb", timeout=timeout)
        if resp.status_code == 200 and resp.text and "html" not in resp.text.lower():
            _CRUMB_LOCAL.crumb = resp.text.strip()
            return _CRUMB_LOCAL.crumb
    except Exception:
        pass
    return None


def fetch_wallstreet_consensus(ticker: str, timeout: float = 10.0) -> _AnalystSnapshot:
    """Fetch Wall Street analyst recommendation counts and mean price target from Yahoo Finance."""
    sess = _get_yahoo_session()
    try:
        resp = None
        for attempt in range(2):
            crumb = _get_yahoo_crumb(timeout=min(timeout, 6.0), force_refresh=(attempt > 0))
            if not crumb:
                return _AnalystSnapshot("", None, 0, None)
            url = (
                f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{ticker.upper()}"
                f"?modules=recommendationTrend,financialData&crumb={crumb}"
            )
            resp = sess.get(url, timeout=timeout)
            if resp.status_code in (401, 403) and attempt == 0:
                _CRUMB_LOCAL.crumb = None
                continue
            break
        if resp is None or resp.status_code != 200:
            return _AnalystSnapshot("", None, 0, None)
        res = (resp.json().get("quoteSummary", {}).get("result") or [None])[0]
        if not res:
            return _AnalystSnapshot("", None, 0, None)

        trends = res.get("recommendationTrend", {}).get("trend") or []
        fin = res.get("financialData") or {}

        sb = b = h = s = ss = 0
        if trends:
            cur = trends[0]
            sb = int(cur.get("strongBuy") or 0)
            b = int(cur.get("buy") or 0)
            h = int(cur.get("hold") or 0)
            s = int(cur.get("sell") or 0)
            ss = int(cur.get("strongSell") or 0)

        total = sb + b + h + s + ss
        buys = sb + b
        sells = s + ss

        rec_key = str(fin.get("recommendationKey") or "").replace("_", " ").title()
        cur_price = (fin.get("currentPrice") or {}).get("raw")
        tgt_price = (fin.get("targetMeanPrice") or {}).get("raw")
        n_opinions = int((fin.get("numberOfAnalystOpinions") or {}).get("raw") or total)

        upside_pct: float | None = None
        if cur_price and tgt_price and float(cur_price) > 0:
            upside_pct = ((float(tgt_price) - float(cur_price)) / float(cur_price)) * 100.0

        score_pct: float | None = None
        if total > 0:
            rating_ratio = (sb * 1.0 + b * 0.85 + h * 0.50 + s * 0.15 + ss * 0.0) / total
            score_pct = rating_ratio * 100.0
            if upside_pct is not None:
                # Blend in analyst price-target upside (-20%..+30% -> 20..85)
                upside_score = max(15.0, min(90.0, 50.0 + upside_pct * 1.4))
                score_pct = 0.72 * score_pct + 0.28 * upside_score
        elif upside_pct is not None:
            score_pct = max(15.0, min(90.0, 50.0 + upside_pct * 1.4))

        parts: list[str] = []
        if rec_key:
            parts.append(rec_key)
        if total > 0:
            parts.append(f"{buys} Buy / {h} Hold / {sells} Sell")
        if tgt_price:
            upside_str = f", {upside_pct:+.1f}% vs spot" if upside_pct is not None else ""
            parts.append(f"Avg Target ${float(tgt_price):.2f}{upside_str}")
        label = " — ".join(parts)
        return _AnalystSnapshot(
            summary_label=label,
            score_pct=round(score_pct, 1) if score_pct is not None else None,
            analyst_count=n_opinions,
            upside_pct=round(upside_pct, 1) if upside_pct is not None else None,
        )
    except Exception:
        return _AnalystSnapshot("", None, 0, None)


def _score_items(
    items: list[RawItem],
    pos_words: set[str],
    neg_words: set[str],
    pos_phrases: tuple[str, ...] = (),
    neg_phrases: tuple[str, ...] = (),
) -> tuple[float | None, int, int]:
    """Return (score_0_to_100, pos_hits, neg_hits) weighted by engagement with negation handling."""
    if not items:
        return None, 0, 0

    weighted_sum = 0.0
    total_weight = 0.0
    pos_count = 0
    neg_count = 0

    for item in items:
        text = f"{item.title} {item.snippet}".lower()
        tokens = _WORD_RE.findall(text)
        p_hits = sum(1 for p in pos_phrases if p in text)
        n_hits = sum(1 for p in neg_phrases if p in text)
        for idx, tok in enumerate(tokens):
            negated = any(tokens[j] in _NEGATION_WORDS for j in range(max(0, idx - 2), idx))
            if tok in pos_words:
                if negated:
                    n_hits += 1
                else:
                    p_hits += 1
            elif tok in neg_words:
                if negated:
                    p_hits += 1
                else:
                    n_hits += 1
        pos_count += p_hits
        neg_count += n_hits

        w = 1.0 + min(2.5, math.log1p(max(0, item.engagement)) * 0.35)
        if p_hits + n_hits == 0:
            item_score = 0.55 if item.engagement >= 50 else 0.50
        else:
            polarity = (p_hits - n_hits) / (p_hits + n_hits)
            item_score = 0.50 + 0.40 * polarity
        weighted_sum += w * item_score
        total_weight += w

    if total_weight <= 0:
        return None, pos_count, neg_count
    pct = max(5.0, min(95.0, (weighted_sum / total_weight) * 100.0))
    return round(pct, 1), pos_count, neg_count


def _gather_sentiment_evidence(
    ticker: str,
    company_name: str,
    product_name: str,
    existing_sources: list[RawItem],
    raw_pool: list[RawItem] | None = None,
    timeout: float = 10.0,
) -> tuple[list[RawItem], list[RawItem], _AnalystSnapshot]:
    """Collect public reactions/reviews and Wall Street commentary with bounded concurrency."""
    short_co = company_name.split(",")[0].split(" Inc")[0].split(" Corp")[0].strip()
    prod_hint = product_name if len(product_name) <= 45 else " ".join(product_name.split()[:5])
    pub_query = f"{short_co} {prod_hint} review OR reviews OR reaction".strip()
    ws_query = f"{ticker} OR {short_co} analyst rating OR upgrade OR price target".strip()

    prod_tokens = [
        tok
        for tok in _WORD_RE.findall(prod_hint.lower())
        if len(tok) >= 4 and tok not in {"launch", "update", "release", "upcoming", "product", "platform"}
    ]

    existing_keys = {
        (it.url.split("?")[0].rstrip("/").lower() if it.url else it.title.strip().lower())
        for it in existing_sources
    }
    pool_product_matches: list[RawItem] = []
    pool_company_matches: list[RawItem] = []
    if raw_pool:
        co_pat = re.compile(rf"\b{re.escape(short_co.lower())}\b") if len(short_co) >= 3 else None
        for it in raw_pool:
            low = f"{it.title} {it.snippet}".lower()
            if prod_tokens and any(t in low for t in prod_tokens):
                pool_product_matches.append(it)
            elif co_pat is not None and co_pat.search(low):
                pool_company_matches.append(it)

    extra_prod_pool = _dedupe_items(
        [
            it
            for it in pool_product_matches
            if (it.url.split("?")[0].rstrip("/").lower() if it.url else it.title.strip().lower())
            not in existing_keys
        ]
    )
    need_extra_public = len(extra_prod_pool) < 3

    public_items: list[RawItem] = _dedupe_items(
        list(existing_sources) + pool_product_matches + pool_company_matches
    )
    ws_items: list[RawItem] = []
    analyst_snap = _AnalystSnapshot("", None, 0, None)

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_analyst = pool.submit(fetch_wallstreet_consensus, ticker, timeout)
        f_ws_news = pool.submit(search_google_news_rss, ws_query, timeout, 10)
        pub_futs = []
        if need_extra_public:
            pub_futs.append(pool.submit(fetch_reddit_search, pub_query, timeout, 10))
            pub_futs.append(pool.submit(fetch_hacker_news, prod_hint, timeout, 8))
            pub_futs.append(pool.submit(fetch_bluesky_search, prod_hint, timeout, 8))
            pub_futs.append(pool.submit(search_duckduckgo, f"{short_co} {prod_hint} review", timeout, 6))

        for fut in pub_futs:
            try:
                public_items.extend(fut.result())
            except Exception:
                pass
        try:
            ws_items.extend(f_ws_news.result())
        except Exception:
            pass
        try:
            analyst_snap = f_analyst.result()
        except Exception:
            pass

    if prod_tokens:
        focused = [
            it
            for it in public_items
            if any(tok in f"{it.title} {it.snippet}".lower() for tok in prod_tokens)
        ]
        if focused:
            public_items = focused

    return _dedupe_items(public_items), _dedupe_items(ws_items), analyst_snap


def _gemini_summarize_favorability(
    ticker: str,
    company_name: str,
    product_name: str,
    public_pct: float,
    ws_pct: float,
    overall_pct: float,
    analyst_label: str,
    public_items: list[RawItem],
    ws_items: list[RawItem],
    gemini_api_key: str,
) -> _GeminiFavorabilitySummary | None:
    """Use Gemini 4 Hydrogen to summarize public + Wall Street explanations."""
    pub_bullets = "\n".join(
        f"- [{it.source_name}, eng={it.engagement}] {it.title}: {it.snippet[:180]}"
        for it in public_items[:6]
    ) or "- No public comments found."
    ws_bullets = "\n".join(
        f"- [{it.source_name}] {it.title}: {it.snippet[:180]}"
        for it in ws_items[:5]
    ) or "- No recent analyst headlines found."

    prompt = (
        f"Product/Catalyst: {product_name} by {company_name} ({ticker}).\n"
        f"Computed Scores (user-only determiner): Overall Favorability {overall_pct:.1f}% "
        f"(Public {public_pct:.1f}%, Wall Street {ws_pct:.1f}%).\n"
        f"Wall Street Consensus Data: {analyst_label or 'Unavailable'}.\n\n"
        f"Public Reviews/Comments:\n{pub_bullets}\n\n"
        f"Wall Street Headlines:\n{ws_bullets}\n\n"
        "Write concise, factual plain-English summaries strictly grounded in the evidence above."
    )
    text = call_gemini_interaction(
        prompt,
        gemini_api_key=gemini_api_key,
        response_schema=_GeminiFavorabilitySummary.model_json_schema(),
    )
    if not text:
        return None
    try:
        return _GeminiFavorabilitySummary.model_validate_json(text)
    except Exception:
        return None


def analyze_product_favorability(
    ticker: str,
    company_name: str,
    product_name: str,
    existing_sources: list[RawItem] | None = None,
    raw_pool: list[RawItem] | None = None,
    gemini_api_key: str | None = None,
    timeout: float = 10.0,
) -> ProductFavorability:
    """
    Score how favored a product release is across public reactions and Wall Street views.

    Informational only: never fed back into launch detection or TP/SL optimization.
    """
    public_items, ws_items, analyst = _gather_sentiment_evidence(
        ticker=ticker,
        company_name=company_name,
        product_name=product_name,
        existing_sources=existing_sources or [],
        raw_pool=raw_pool,
        timeout=timeout,
    )

    pub_score, pub_pos, pub_neg = _score_items(public_items, _POS_PUBLIC_WORDS, _NEG_PUBLIC_WORDS)
    ws_news_score, ws_pos, ws_neg = _score_items(
        ws_items,
        _POS_WS_WORDS,
        _NEG_WS_WORDS,
        pos_phrases=_POS_WS_PHRASES,
        neg_phrases=_NEG_WS_PHRASES,
    )

    public_pct = pub_score if pub_score is not None else 50.0
    if analyst.score_pct is not None and ws_news_score is not None:
        ws_pct = round(0.75 * analyst.score_pct + 0.25 * ws_news_score, 1)
    elif analyst.score_pct is not None:
        ws_pct = analyst.score_pct
    elif ws_news_score is not None:
        ws_pct = ws_news_score
    else:
        ws_pct = 50.0

    # Combine available perspectives evenly
    has_pub = pub_score is not None
    has_ws = analyst.score_pct is not None or ws_news_score is not None
    if has_pub and has_ws:
        overall_pct = round(0.50 * public_pct + 0.50 * ws_pct, 1)
    elif has_pub:
        overall_pct = round(public_pct, 1)
    elif has_ws:
        overall_pct = round(ws_pct, 1)
    else:
        overall_pct = 50.0

    # Deterministic fallback explanations
    if public_items:
        lead_pub = public_items[0].title[:95]
        pub_tone = "positive" if public_pct >= 58 else ("mixed" if public_pct >= 45 else "critical")
        public_summary = (
            f"{pub_tone.capitalize()} community reaction across {len(public_items)} posts/reviews "
            f"({pub_pos} positive vs {pub_neg} negative signals); top thread: \"{lead_pub}\"."
        )
    else:
        public_summary = "Limited public reviews/comments found yet (neutral 50% baseline)."

    if analyst.summary_label:
        ws_headline = f' Recent note: "{ws_items[0].title[:85]}".' if ws_items else ""
        wallstreet_summary = f"Analyst consensus: {analyst.summary_label}.{ws_headline}"
    elif ws_items:
        ws_tone = "constructive" if ws_pct >= 58 else ("mixed" if ws_pct >= 45 else "cautious")
        wallstreet_summary = (
            f"{ws_tone.capitalize()} Wall Street press across {len(ws_items)} articles "
            f"({ws_pos} bullish vs {ws_neg} bearish cues); e.g. \"{ws_items[0].title[:85]}\"."
        )
    else:
        wallstreet_summary = "No recent Wall Street analyst ratings or coverage found (neutral 50% baseline)."

    pub_label = "Positive" if public_pct >= 58 else ("Mixed" if public_pct >= 45 else "Negative")
    ws_label = "Bullish" if ws_pct >= 58 else ("Mixed" if ws_pct >= 45 else "Cautious")
    consensus_clause = f" ({analyst.summary_label})" if analyst.summary_label else ""
    explanation = (
        f"Overall favorability is {overall_pct:.1f}%: {pub_label} public sentiment ({public_pct:.1f}% across "
        f"{len(public_items)} reviews/posts) combined with {ws_label.lower()} Wall Street outlook "
        f"({ws_pct:.1f}%{consensus_clause})."
    )

    if gemini_api_key:
        gem = _gemini_summarize_favorability(
            ticker=ticker,
            company_name=company_name,
            product_name=product_name,
            public_pct=public_pct,
            ws_pct=ws_pct,
            overall_pct=overall_pct,
            analyst_label=analyst.summary_label,
            public_items=public_items,
            ws_items=ws_items,
            gemini_api_key=gemini_api_key,
        )
        if gem is not None:
            public_summary = gem.public_summary.strip() or public_summary
            wallstreet_summary = gem.wallstreet_summary.strip() or wallstreet_summary
            explanation = gem.explanation.strip() or explanation

    sample_size = len(public_items) + len(ws_items) + analyst.analyst_count
    return ProductFavorability(
        favorability_pct=overall_pct,
        public_favorability_pct=round(public_pct, 1),
        wallstreet_favorability_pct=round(ws_pct, 1),
        analyst_consensus=analyst.summary_label,
        public_summary=public_summary,
        wallstreet_summary=wallstreet_summary,
        explanation=explanation,
        sample_size=sample_size,
    )
