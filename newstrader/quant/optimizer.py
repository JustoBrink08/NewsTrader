"""Quantitative TP & Stop Loss optimizer for leveraged opening-pop scalp trades."""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np
import pandas as pd

from newstrader.models import TPSLRecommendation
from newstrader.quant.market_data import MarketSnapshot


SLIPPAGE_ROUND_TRIP_PCT = 0.0004  # 4 bps conservative spread + slippage estimate
OPEN_WINDOW_BARS = 24  # First 24 x 5m bars = first 2 hours after market open
OPEN_WINDOW_HOURLY_BARS = 2  # First 2 x 1h bars = first 2 hours after market open
HOURLY_PRIOR_WEIGHT = 0.02  # Multi-year 1h prior weight per session relative to 5m bars


@dataclass(frozen=True)
class _GridConfig:
    base_tp: np.ndarray
    base_sl: np.ndarray
    min_rr_ratio: float
    min_win_prob: float
    win_weight: float
    fallback_rr: float
    active_ev_floor: float
    active_wp_floor: float


def _grid_config(tight_tp_mode: bool = True) -> _GridConfig:
    if tight_tp_mode:
        return _GridConfig(
            base_tp=np.array([0.0025, 0.0035, 0.0045, 0.006, 0.008, 0.010, 0.0125, 0.016, 0.020]) * 0.80,
            base_sl=np.array([0.0025, 0.0035, 0.005, 0.007, 0.0095, 0.0125, 0.016, 0.020]),
            min_rr_ratio=0.55,
            min_win_prob=0.52,
            win_weight=1.1,
            fallback_rr=0.50,
            active_ev_floor=0.0002,
            active_wp_floor=0.52,
        )
    return _GridConfig(
        base_tp=np.array([0.003, 0.0045, 0.006, 0.008, 0.010, 0.0125, 0.015, 0.019, 0.024, 0.030]),
        base_sl=np.array([0.002, 0.003, 0.004, 0.0055, 0.0075, 0.010, 0.013, 0.017, 0.022]),
        min_rr_ratio=0.75,
        min_win_prob=0.46,
        win_weight=0.6,
        fallback_rr=0.85,
        active_ev_floor=0.0,
        active_wp_floor=0.50,
    )


def _atr_fallback_tp_sl(atr_pct: float, catalyst_confidence: float) -> tuple[float, float]:
    """Return daily-ATR fallback (tp_pct, sl_pct) when intraday sessions are insufficient."""
    tp_pct = float(np.clip(atr_pct * 0.45 * (1.0 + 0.25 * catalyst_confidence), 0.004, 0.03))
    sl_pct = float(np.clip(tp_pct * 0.65, 0.003, 0.02))
    return tp_pct, sl_pct


@dataclass
class _DaySession:
    opens: np.ndarray
    highs: np.ndarray
    lows: np.ndarray
    closes: np.ndarray
    weight: float
    is_catalyst: bool
    bar_minutes: float = 5.0


def _to_ny_series(ts_col: pd.Series) -> pd.Series:
    """Convert a timestamp Series (naive assumed UTC, or tz-aware) to America/New_York."""
    ts = pd.to_datetime(ts_col)
    if ts.dt.tz is None:
        ts = ts.dt.tz_localize("UTC")
    return ts.dt.tz_convert("America/New_York")


def _compute_daily_metrics(daily_df: pd.DataFrame) -> dict[str, float | set]:
    df = daily_df.copy().reset_index(drop=True)
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr_14 = float(tr.tail(14).mean())
    last_close = float(df["close"].iloc[-1])
    atr_pct = atr_14 / max(last_close, 1e-6)

    vol_sma20 = df["volume"].rolling(20, min_periods=5).mean()
    signed_gap_pct = (df["open"] - prev_close) / prev_close.replace(0, np.nan)
    gap_pct = signed_gap_pct.abs()
    open_pop_pct = (df["high"] - df["open"]) / df["open"].replace(0, np.nan)

    # Catalyst-like sessions: positive opening gap (>= +0.6%) or significant volume surge (>= 1.5x 20d avg)
    is_catalyst = (df["volume"] >= 1.50 * vol_sma20) | (signed_gap_pct >= 0.006)
    catalyst_pops = open_pop_pct[is_catalyst].dropna()
    normal_pops = open_pop_pct[~is_catalyst].dropna()

    med_cat_pop = float(catalyst_pops.median()) if len(catalyst_pops) >= 3 else float(open_pop_pct.median())
    med_norm_pop = float(normal_pops.median()) if len(normal_pops) >= 3 else float(open_pop_pct.median())
    pop_multiplier = float(np.clip(med_cat_pop / max(med_norm_pop, 1e-4), 1.0, 1.8))

    p90_gap = float(gap_pct.dropna().quantile(0.90)) if len(gap_pct.dropna()) >= 5 else 0.015

    catalyst_dates: set = set()
    gap_by_date: dict = {}
    if "timestamp" in df.columns and not df.empty:
        ts_dates = _to_ny_series(df["timestamp"]).dt.date
        catalyst_dates = set(ts_dates[is_catalyst.fillna(False)])
        gap_by_date = dict(zip(ts_dates, signed_gap_pct.fillna(0.0).astype(float)))

    return {
        "atr_14": atr_14,
        "atr_pct": atr_pct,
        "med_cat_pop": med_cat_pop,
        "pop_multiplier": pop_multiplier,
        "p90_gap": p90_gap,
        "catalyst_dates": catalyst_dates,
        "gap_by_date": gap_by_date,
        "catalyst_days_count": int(is_catalyst.fillna(False).sum()),
    }


def _build_day_sessions(
    intraday_df: pd.DataFrame,
    catalyst_dates: set,
    bars_limit: int = OPEN_WINDOW_BARS,
    min_bars: int = 6,
    weight_scale: float = 1.0,
    before_date=None,
    bar_minutes: float = 5.0,
    gap_by_date: dict | None = None,
    min_gap_pct: float | None = None,
    max_gap_pct: float | None = None,
    require_green_first_bar: bool = False,
) -> list[_DaySession]:
    if intraday_df.empty or weight_scale <= 0.0:
        return []

    ts_ny = _to_ny_series(intraday_df["timestamp"])
    trade_dates = ts_ny.dt.date
    mask = trade_dates < before_date if before_date is not None else pd.Series(True, index=intraday_df.index)
    if not bool(mask.any()):
        return []

    df = intraday_df.loc[mask].sort_values("timestamp")
    sorted_dates = trade_dates.loc[df.index]

    sessions: list[_DaySession] = []
    for trade_date, grp in df.groupby(sorted_dates, sort=True):
        if len(grp) < min_bars:
            continue
        if gap_by_date is not None and trade_date in gap_by_date:
            gap = gap_by_date[trade_date]
            if (min_gap_pct is not None and gap < min_gap_pct) or (
                max_gap_pct is not None and gap > max_gap_pct
            ):
                continue
        window = grp.iloc[:bars_limit]
        opens = window["open"].to_numpy(dtype=float)
        highs = window["high"].to_numpy(dtype=float)
        lows = window["low"].to_numpy(dtype=float)
        closes = window["close"].to_numpy(dtype=float)
        if require_green_first_bar:
            if len(opens) < 2 or closes[0] < opens[0]:
                continue
            # Enter at 9:35 AM open (bar 1) after confirming green 9:30-9:35 candle
            opens, highs, lows, closes = opens[1:], highs[1:], lows[1:], closes[1:]
        is_cat = trade_date in catalyst_dates
        sessions.append(
            _DaySession(
                opens=opens,
                highs=highs,
                lows=lows,
                closes=closes,
                weight=(2.5 if is_cat else 1.0) * weight_scale,
                is_catalyst=is_cat,
                bar_minutes=bar_minutes,
            )
        )
    return sessions


def _simulate_grid(
    sessions: list[_DaySession],
    tp_pct: float,
    sl_pct: float,
) -> tuple[float, float, float, float | None]:
    """
    Simulate opening-pop scalp across historical 5-min sessions.

    Conservative tie-breaker: if both TP and SL are touched inside the same
    5-minute candle, assumes SL was triggered first.
    """
    weights: list[float] = []
    returns: list[float] = []
    tp_minutes: list[float] = []
    win_weight = 0.0
    total_weight = 0.0

    for sess in sessions:
        entry = sess.opens[0]
        if entry <= 0:
            continue
        tp_level = entry * (1.0 + tp_pct)
        sl_level = entry * (1.0 - sl_pct)

        realized_ret: float | None = None
        hit_tp = False
        for idx in range(len(sess.highs)):
            hit_sl_bar = sess.lows[idx] <= sl_level
            hit_tp_bar = sess.highs[idx] >= tp_level

            if hit_sl_bar and hit_tp_bar:
                realized_ret = -sl_pct
                break
            if hit_sl_bar:
                realized_ret = -sl_pct
                break
            if hit_tp_bar:
                realized_ret = tp_pct
                hit_tp = True
                tp_minutes.append((idx + 1) * sess.bar_minutes)
                break

        if realized_ret is None:
            # Time-stop exit at end of 2-hour opening window
            realized_ret = (sess.closes[-1] - entry) / entry

        net_ret = realized_ret - SLIPPAGE_ROUND_TRIP_PCT
        weights.append(sess.weight)
        returns.append(net_ret)
        total_weight += sess.weight
        if hit_tp:
            win_weight += sess.weight

    if total_weight <= 0:
        return 0.0, -0.01, 0.02, None

    w = np.asarray(weights, dtype=float)
    r = np.asarray(returns, dtype=float)
    w_norm = w / w.sum()
    ev = float(np.sum(w_norm * r))
    var = float(np.sum(w_norm * (r - ev) ** 2))
    std = float(np.sqrt(max(var, 1e-8)))
    win_prob = win_weight / total_weight
    avg_mins = float(np.mean(tp_minutes)) if tp_minutes else None
    return win_prob, ev, std, avg_mins


def select_optimal_tp_sl_pair(
    sessions: list[_DaySession],
    atr_pct: float,
    noise_floor: float,
    tight_tp_mode: bool = True,
) -> tuple[float, float, float, float, float | None] | None:
    """Search volatility-scaled TP/SL grid and return best (tp_pct, sl_pct, win_prob, ev, avg_mins)."""
    if len(sessions) < 8:
        return None

    cfg = _grid_config(tight_tp_mode)
    base_tp_grid = cfg.base_tp
    base_sl_grid = cfg.base_sl
    min_rr_ratio = cfg.min_rr_ratio
    min_win_prob = cfg.min_win_prob
    win_weight = cfg.win_weight
    fallback_rr = cfg.fallback_rr

    vol_scale = float(np.clip(atr_pct / 0.022, 0.55, 1.8))
    tp_candidates = np.unique(np.round(base_tp_grid * vol_scale, 5))
    sl_candidates = np.unique(np.round(base_sl_grid * vol_scale, 5))

    best_score = -1e9
    best_tuple: tuple[float, float, float, float, float | None] | None = None

    for tp_pct in tp_candidates:
        for sl_pct in sl_candidates:
            if tp_pct / sl_pct < min_rr_ratio or sl_pct < noise_floor * 0.65:
                continue
            win_prob, ev, std, avg_mins = _simulate_grid(sessions, float(tp_pct), float(sl_pct))
            if ev <= 0 or win_prob < min_win_prob:
                continue
            sharpe_trade = ev / std
            kelly_proxy = min(0.5, ev / max(std ** 2, 1e-6) * 0.05)
            speed_bonus = 0.08 if (avg_mins is not None and avg_mins <= 45.0) else 0.0
            tight_scalp_bonus = 0.05 if tp_pct <= max(0.018, atr_pct * 0.75) else 0.0
            score = sharpe_trade + kelly_proxy + (win_prob - 0.5) * win_weight + speed_bonus + tight_scalp_bonus
            if score > best_score:
                best_score = score
                best_tuple = (float(tp_pct), float(sl_pct), win_prob, ev, avg_mins)

    if best_tuple is None:
        for tp_pct in tp_candidates:
            for sl_pct in sl_candidates:
                if tp_pct / sl_pct < fallback_rr or sl_pct < noise_floor * 0.6:
                    continue
                win_prob, ev, std, avg_mins = _simulate_grid(sessions, float(tp_pct), float(sl_pct))
                score = (ev / std) + (win_prob - 0.5) * (win_weight * 0.8)
                if score > best_score:
                    best_score = score
                    best_tuple = (float(tp_pct), float(sl_pct), win_prob, ev, avg_mins)

    return best_tuple


def optimize_tp_sl(
    snapshot: MarketSnapshot,
    catalyst_confidence: float = 0.7,
    tight_tp_mode: bool = True,
    use_extended_resources: bool = True,
    require_open_confirmation: bool = True,
    max_atr_pct: float = 0.040,
    min_gap_pct: float = -0.010,
    max_gap_pct: float = 0.015,
) -> TPSLRecommendation:
    """
    Calculate the optimal Take Profit and Stop Loss (in points and price)
    for a leveraged quick-scalp targeting the initial opening pop.
    """
    daily_stats = _compute_daily_metrics(snapshot.daily_df)
    ref_price = snapshot.reference_price
    atr_14 = float(daily_stats["atr_14"])
    atr_pct = float(daily_stats["atr_pct"])
    med_cat_pop = float(daily_stats["med_cat_pop"])
    pop_multiplier = float(daily_stats["pop_multiplier"])
    p90_gap = float(daily_stats["p90_gap"])
    catalyst_dates = daily_stats["catalyst_dates"]
    gap_by_date = daily_stats["gap_by_date"]
    assert isinstance(catalyst_dates, set)
    assert isinstance(gap_by_date, dict)

    gap_min = min_gap_pct if require_open_confirmation else None
    gap_max = max_gap_pct if require_open_confirmation else None
    sessions_5m = _build_day_sessions(
        snapshot.intraday_df,
        catalyst_dates,
        min_bars=8 if require_open_confirmation else 6,
        bar_minutes=5.0,
        gap_by_date=gap_by_date,
        min_gap_pct=gap_min,
        max_gap_pct=gap_max,
        require_green_first_bar=require_open_confirmation,
    )
    sessions_1h: list[_DaySession] = []
    if use_extended_resources and not snapshot.hourly_df.empty:
        first_5m_date = (
            _to_ny_series(snapshot.intraday_df["timestamp"]).dt.date.min()
            if not snapshot.intraday_df.empty
            else None
        )
        sessions_1h = _build_day_sessions(
            snapshot.hourly_df,
            catalyst_dates,
            bars_limit=OPEN_WINDOW_HOURLY_BARS,
            min_bars=OPEN_WINDOW_HOURLY_BARS,
            weight_scale=HOURLY_PRIOR_WEIGHT,
            before_date=first_5m_date,
            bar_minutes=60.0,
            gap_by_date=gap_by_date,
            min_gap_pct=gap_min,
            max_gap_pct=gap_max,
        )
    sessions = sessions_1h + sessions_5m

    # Estimate first-15-minute noise floor from 5m sessions so SL isn't placed inside normal spread/noise
    noise_sessions = sessions_5m or sessions
    if noise_sessions:
        early_dips = [
            max(0.0, (s.opens[0] - float(np.min(s.lows[: min(3, len(s.lows))]))) / s.opens[0])
            for s in noise_sessions
            if s.opens[0] > 0
        ]
        noise_floor = float(np.percentile(early_dips, 30)) if early_dips else max(0.0025, atr_pct * 0.2)
    else:
        noise_floor = max(0.0025, atr_pct * 0.2)

    best_tuple = select_optimal_tp_sl_pair(
        sessions,
        atr_pct=atr_pct,
        noise_floor=noise_floor,
        tight_tp_mode=tight_tp_mode,
    )

    if best_tuple is None:
        # Pure daily-ATR fallback if insufficient intraday sessions survived filters
        tp_pct, sl_pct = _atr_fallback_tp_sl(atr_pct, catalyst_confidence)
        tp_pct_adj = float(np.clip(tp_pct * (1.0 + (pop_multiplier - 1.0) * 0.30 * catalyst_confidence), tp_pct, max(tp_pct, med_cat_pop * 0.85)))
        win_prob = 0.50
        ev = 0.0
        avg_mins = None
    else:
        tp_pct, sl_pct, win_prob, ev, avg_mins = best_tuple
        # Mildly scale TP target up within empirical catalyst-pop bounds if high-confidence catalyst
        catalyst_boost = 1.0 + (pop_multiplier - 1.0) * 0.30 * catalyst_confidence
        tp_pct_adj = float(np.clip(tp_pct * catalyst_boost, tp_pct, max(tp_pct, med_cat_pop * 0.85)))
        if abs(tp_pct_adj - tp_pct) > 1e-6:
            # Re-evaluate empirical win probability & EV at the boosted TP target
            win_prob, ev, _, avg_mins = _simulate_grid(sessions, tp_pct_adj, sl_pct)

    tp_points = round(max(0.05, ref_price * tp_pct_adj), 2)
    sl_points = round(max(0.04, ref_price * sl_pct), 2)
    tp_price = round(ref_price + tp_points, 2)
    sl_price = round(max(0.01, ref_price - sl_points), 2)

    rr_ratio = round(tp_points / max(sl_points, 1e-6), 2)
    grid_cfg = _grid_config(tight_tp_mode)
    active_ev_floor = grid_cfg.active_ev_floor
    active_wp_floor = grid_cfg.active_wp_floor
    lev_budget = 0.15 if tight_tp_mode else 0.12
    lev_cap = 12.0 if tight_tp_mode else 10.0

    no_intraday_sample = best_tuple is None
    high_beta = max_atr_pct > 0.0 and atr_pct >= max_atr_pct
    raw_lev = lev_budget / max(sl_pct, 0.003)
    is_caution = no_intraday_sample or high_beta or ev <= active_ev_floor or win_prob < active_wp_floor
    if high_beta or no_intraday_sample:
        suggested_max_lev = 1.0
    elif is_caution:
        suggested_max_lev = round(float(np.clip(raw_lev * 0.25, 1.0, 2.5)), 1)
    else:
        suggested_max_lev = round(float(np.clip(raw_lev, 1.0, lev_cap)), 1)

    notes: list[str] = []
    if no_intraday_sample:
        notes.append(
            f"Insufficient sample: only {len(sessions)} qualifying intraday sessions (< 8 min); "
            "using ATR fallback with 1.0x leverage cap."
        )
    if high_beta:
        notes.append(
            f"High-beta caution: ATR(14) is {atr_pct * 100:.2f}% (>= {max_atr_pct * 100:.1f}% limit); "
            "skip leveraged entry on extreme-volatility stocks."
        )
    if require_open_confirmation:
        notes.append(
            f"9:35 AM Rule: enter at 9:35 AM only if overnight gap is within [{min_gap_pct * 100:+.1f}%, {max_gap_pct * 100:+.1f}%] "
            "and the 9:30-9:35 5m candle closes green; skip red opens or exhaustion gaps."
        )
    if ev <= active_ev_floor or win_prob < active_wp_floor:
        notes.append(
            f"Caution: recent {len(sessions)}d open-scalp EV is {ev * 100:+.3f}% (win {win_prob * 100:.1f}%). "
            "Wait for confirmed opening strength above pre-market/open rather than blind market entry."
        )
    if p90_gap > sl_pct:
        notes.append(
            f"90th-pct overnight gap is {p90_gap * 100:.2f}% (> SL {sl_pct * 100:.2f}%). "
            "Enter near market open or use a tight limit so an overnight gap doesn't jump your stop."
        )
    if not notes:
        notes.append(
            f"Target the first 30-90 min opening pop (avg catalyst pop +${ref_price * med_cat_pop:.2f} pts). "
            "Exit automatically at TP before momentum fades."
        )
    exec_note = " ".join(notes)

    return TPSLRecommendation(
        ticker=snapshot.ticker,
        reference_price=round(ref_price, 2),
        tp_points=tp_points,
        sl_points=sl_points,
        tp_price=tp_price,
        sl_price=sl_price,
        tp_pct=round(tp_pct_adj * 100.0, 2),
        sl_pct=round(sl_pct * 100.0, 2),
        reward_risk_ratio=rr_ratio,
        win_probability=round(win_prob * 100.0, 1),
        expected_return_pct=round(ev * 100.0, 3),
        avg_minutes_to_tp=round(avg_mins, 1) if avg_mins is not None else None,
        atr_14_points=round(atr_14, 2),
        avg_open_pop_points=round(ref_price * med_cat_pop, 2),
        catalyst_pop_multiplier=round(pop_multiplier, 2),
        overnight_gap_p90_pct=round(p90_gap * 100.0, 2),
        suggested_max_leverage=suggested_max_lev,
        sample_days_analyzed=len(sessions),
        catalyst_days_found=int(daily_stats["catalyst_days_count"]),
        execution_note=exec_note,
    )
