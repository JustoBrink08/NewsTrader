"""25-year walk-forward and current 60-day intraday backtester for NewsTrader."""

from __future__ import annotations

import concurrent.futures
import time
from typing import Any

import numpy as np
import pandas as pd

from newstrader.analyzer.ticker_mapper import KNOWN_ENTITIES
from newstrader.quant.market_data import (
    MarketSnapshot,
    _chart_to_dataframe,
    _fetch_yahoo_chart,
    fetch_market_snapshot,
)
from newstrader.quant.optimizer import (
    SLIPPAGE_ROUND_TRIP_PCT,
    _build_day_sessions,
    _compute_daily_metrics,
    _simulate_grid,
    _to_ny_series,
    optimize_tp_sl,
)


def get_universe_tickers() -> list[str]:
    """Return sorted unique public stock tickers in KNOWN_ENTITIES."""
    return sorted({info.ticker for info in KNOWN_ENTITIES.values()})


def evaluate_current_intraday(
    snapshots: dict[str, MarketSnapshot],
    catalyst_confidence: float = 0.75,
    tight_tp_mode: bool = True,
    use_extended_resources: bool = True,
    require_open_confirmation: bool = True,
    max_atr_pct: float = 0.040,
    min_gap_pct: float = -0.010,
    max_gap_pct: float = 0.015,
) -> dict[str, Any]:
    """Evaluate current 60d 5m optimizer metrics, OOS walk-forward, and tie-break calibration."""
    ticker_rows: list[dict[str, Any]] = []
    oos_groups: dict[str, list[tuple[bool, bool, float]]] = {
        "all": [],
        "active": [],
        "caution": [],
        "catalyst": [],
    }
    both_total = 0
    both_tp_first = 0
    skipped_high_beta = 0

    active_wp_threshold = 52.0 if tight_tp_mode else 50.0
    active_ev_threshold = 0.02 if tight_tp_mode else 0.0
    gap_min = min_gap_pct if require_open_confirmation else None
    gap_max = max_gap_pct if require_open_confirmation else None

    for ticker, snap in sorted(snapshots.items()):
        daily_stats = _compute_daily_metrics(snap.daily_df)
        atr_pct = float(daily_stats["atr_pct"])
        if max_atr_pct > 0.0 and atr_pct >= max_atr_pct:
            skipped_high_beta += 1
            continue

        rec = optimize_tp_sl(
            snap,
            catalyst_confidence=catalyst_confidence,
            tight_tp_mode=tight_tp_mode,
            use_extended_resources=use_extended_resources,
            require_open_confirmation=require_open_confirmation,
            max_atr_pct=max_atr_pct,
            min_gap_pct=min_gap_pct,
            max_gap_pct=max_gap_pct,
        )
        is_active = rec.win_probability >= active_wp_threshold and rec.expected_return_pct > active_ev_threshold
        ticker_rows.append(
            {
                "ticker": ticker,
                "win_probability": rec.win_probability,
                "expected_return_pct": rec.expected_return_pct,
                "tp_pct": rec.tp_pct,
                "sl_pct": rec.sl_pct,
                "reward_risk_ratio": rec.reward_risk_ratio,
                "suggested_max_leverage": rec.suggested_max_leverage,
                "sample_days": rec.sample_days_analyzed,
                "catalyst_days": rec.catalyst_days_found,
                "is_active_signal": is_active,
                "reference_price": rec.reference_price,
            }
        )

        catalyst_dates = daily_stats["catalyst_dates"]
        gap_by_date = daily_stats["gap_by_date"]
        assert isinstance(catalyst_dates, set)
        assert isinstance(gap_by_date, dict)

        # Measure empirical 5m tie-break order on days where full-day range covers both TP and SL
        if not snap.intraday_df.empty:
            tp_p = rec.tp_pct / 100.0
            sl_p = rec.sl_pct / 100.0
            df5_sorted = snap.intraday_df.sort_values("timestamp")
            trade_dates_s = _to_ny_series(df5_sorted["timestamp"]).dt.date
            for _, grp in df5_sorted.groupby(trade_dates_s, sort=True):
                if len(grp) < 6:
                    continue
                entry = float(grp["open"].iloc[0])
                if entry <= 0:
                    continue
                tp_l = entry * (1.0 + tp_p)
                sl_l = entry * (1.0 - sl_p)
                if float(grp["high"].max()) >= tp_l and float(grp["low"].min()) <= sl_l:
                    both_total += 1
                    lows_arr = grp["low"].to_numpy(float)
                    highs_arr = grp["high"].to_numpy(float)
                    for i in range(len(lows_arr)):
                        if lows_arr[i] <= sl_l:
                            break
                        if highs_arr[i] >= tp_l:
                            both_tp_first += 1
                            break

        # Walk-forward OOS on 60d 5m bars using the live optimize_tp_sl pipeline
        if not snap.intraday_df.empty:
            df5_dates = _to_ny_series(snap.intraday_df["timestamp"]).dt.date
            unique_dates = sorted(df5_dates.unique())
            if len(unique_dates) >= 25:
                cutoff_date = unique_dates[int(len(unique_dates) * 0.67)]
                train_daily = snap.daily_df[_to_ny_series(snap.daily_df["timestamp"]).dt.date < cutoff_date]
                train_intraday = snap.intraday_df[df5_dates < cutoff_date]
                train_hourly = (
                    snap.hourly_df[_to_ny_series(snap.hourly_df["timestamp"]).dt.date < cutoff_date]
                    if not snap.hourly_df.empty
                    else snap.hourly_df
                )
                if len(train_daily) >= 15:
                    train_snap = MarketSnapshot(
                        ticker=ticker,
                        reference_price=snap.reference_price,
                        daily_df=train_daily,
                        intraday_df=train_intraday,
                        hourly_df=train_hourly,
                    )
                    train_rec = optimize_tp_sl(
                        train_snap,
                        catalyst_confidence=catalyst_confidence,
                        tight_tp_mode=tight_tp_mode,
                        use_extended_resources=use_extended_resources,
                        require_open_confirmation=require_open_confirmation,
                        max_atr_pct=max_atr_pct,
                        min_gap_pct=min_gap_pct,
                        max_gap_pct=max_gap_pct,
                    )
                    train_active = (
                        train_rec.win_probability >= active_wp_threshold
                        and train_rec.expected_return_pct > active_ev_threshold
                    )
                    tp_p = train_rec.tp_pct / 100.0
                    sl_p = train_rec.sl_pct / 100.0
                    test_intraday = snap.intraday_df[df5_dates >= cutoff_date]
                    test_sess = _build_day_sessions(
                        test_intraday,
                        catalyst_dates,
                        min_bars=8 if require_open_confirmation else 6,
                        gap_by_date=gap_by_date,
                        min_gap_pct=gap_min,
                        max_gap_pct=gap_max,
                        require_green_first_bar=require_open_confirmation,
                    )
                    for sess in test_sess:
                        if sess.opens[0] <= 0:
                            continue
                        win_p, net_ret, _, _ = _simulate_grid([sess], tp_p, sl_p)
                        outcome = (win_p > 0.5, net_ret > 0.0, net_ret)
                        oos_groups["all"].append(outcome)
                        oos_groups["active" if train_active else "caution"].append(outcome)
                        if sess.is_catalyst:
                            oos_groups["catalyst"].append(outcome)

    rec_df = pd.DataFrame(ticker_rows)
    active_df = rec_df[rec_df["is_active_signal"]] if not rec_df.empty else rec_df
    caution_df = rec_df[~rec_df["is_active_signal"]] if not rec_df.empty else rec_df

    def _summarize_oos(rows: list[tuple[bool, bool, float]]) -> dict[str, float | int]:
        if not rows:
            return {"n": 0, "hit_tp_win_rate": 0.0, "pos_net_rate": 0.0, "mean_net_ret_pct": 0.0}
        arr = np.asarray(rows, dtype=float)
        return {
            "n": len(rows),
            "hit_tp_win_rate": round(float(arr[:, 0].mean() * 100.0), 2),
            "pos_net_rate": round(float(arr[:, 1].mean() * 100.0), 2),
            "mean_net_ret_pct": round(float(arr[:, 2].mean() * 100.0), 4),
        }

    tp_first_prob = (both_tp_first / both_total) if both_total > 0 else 0.5
    return {
        "tickers_evaluated": len(rec_df),
        "skipped_high_beta": skipped_high_beta,
        "universe_mean_win_prob": round(float(rec_df["win_probability"].mean()), 2) if not rec_df.empty else 0.0,
        "universe_median_win_prob": round(float(rec_df["win_probability"].median()), 2) if not rec_df.empty else 0.0,
        "universe_mean_ev_pct": round(float(rec_df["expected_return_pct"].mean()), 3) if not rec_df.empty else 0.0,
        "positive_ev_tickers": int((rec_df["expected_return_pct"] > 0).sum()) if not rec_df.empty else 0,
        "active_signal_count": len(active_df),
        "active_mean_win_prob": round(float(active_df["win_probability"].mean()), 2) if not active_df.empty else 0.0,
        "active_mean_ev_pct": round(float(active_df["expected_return_pct"].mean()), 3) if not active_df.empty else 0.0,
        "active_mean_rr": round(float(active_df["reward_risk_ratio"].mean()), 2) if not active_df.empty else 0.0,
        "caution_count": len(caution_df),
        "caution_mean_win_prob": round(float(caution_df["win_probability"].mean()), 2) if not caution_df.empty else 0.0,
        "caution_mean_ev_pct": round(float(caution_df["expected_return_pct"].mean()), 3) if not caution_df.empty else 0.0,
        "tie_break_both_hit_days": both_total,
        "tie_break_tp_first_count": both_tp_first,
        "tie_break_tp_first_prob": round(tp_first_prob, 4),
        "oos_walk_forward": {k: _summarize_oos(v) for k, v in oos_groups.items()},
        "per_ticker": ticker_rows,
    }


def backtest_25y_daily_walk_forward(
    daily_histories: dict[str, pd.DataFrame],
    tp_first_prob: float = 0.517,
    catalyst_confidence: float = 0.75,
    warmup_days: int = 252,
    train_window: int = 60,
    rebalance_days: int = 20,
    tight_tp_mode: bool = True,
    max_atr_pct: float = 0.040,
    min_gap_pct: float = -0.010,
    max_gap_pct: float = 0.015,
) -> dict[str, Any]:
    """
    Run a strictly causal 25-year daily walk-forward backtest across all tickers.

    Aligns with NewsTrader v3 grid rules (`tight_tp_mode`, `max_atr_pct`, and
    `[min_gap_pct, max_gap_pct]` gap filter) while reporting both conservative SL-first
    and 5m-calibrated win rates.
    """
    if tight_tp_mode:
        base_tp = np.array([0.0025, 0.0035, 0.0045, 0.006, 0.008, 0.010, 0.0125, 0.016, 0.020]) * 0.80
        base_sl = np.array([0.0025, 0.0035, 0.005, 0.007, 0.0095, 0.0125, 0.016, 0.020])
        min_rr_ratio = 0.55
        min_wp = 0.52
        wp_weight = 1.1
        active_ev_floor = 0.0002
    else:
        base_tp = np.array([0.004, 0.006, 0.008, 0.010, 0.0125, 0.015, 0.019, 0.024, 0.030])
        base_sl = np.array([0.003, 0.004, 0.0055, 0.0075, 0.010, 0.013, 0.017, 0.022])
        min_rr_ratio = 0.75
        min_wp = 0.46
        wp_weight = 0.6
        active_ev_floor = 0.0

    wf_cols: dict[str, list[np.ndarray]] = {
        "year": [],
        "ticker": [],
        "active": [],
        "win_cons": [],
        "win_calib": [],
        "ret_cons": [],
        "ret_calib": [],
        "is_gap": [],
        "is_cat": [],
        "atr_win_calib": [],
        "atr_ret_calib": [],
    }
    ticker_summaries: list[dict[str, Any]] = []

    for ticker, raw_df in sorted(daily_histories.items()):
        if raw_df.empty or len(raw_df) <= warmup_days + 10:
            continue

        df = raw_df.sort_values("timestamp").reset_index(drop=True)
        ny_ts = _to_ny_series(df["timestamp"])
        years_arr = ny_ts.dt.year.to_numpy(int)
        o = df["open"].to_numpy(float)
        h = df["high"].to_numpy(float)
        l = df["low"].to_numpy(float)
        c = df["close"].to_numpy(float)
        v = df["volume"].to_numpy(float)

        pc = np.roll(c, 1)
        pc[0] = np.nan
        tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
        atr14 = pd.Series(tr).rolling(14).mean().shift(1).to_numpy(float)
        vsma20 = pd.Series(v).rolling(20).mean().shift(1).to_numpy(float)
        gap = (o - pc) / np.where(pc > 0, pc, np.nan)
        is_gap = gap >= 0.006
        is_cat = is_gap | ((vsma20 > 0) & (v >= 1.50 * vsma20))
        gap_ok = (~np.isnan(gap)) & (gap >= min_gap_pct) & (gap <= max_gap_pct)

        t_wins_cons: list[np.ndarray] = []
        t_wins_calib: list[np.ndarray] = []
        t_rets_calib: list[np.ndarray] = []
        t_active_wins_cons: list[np.ndarray] = []
        t_active_wins_calib: list[np.ndarray] = []

        for block_start in range(warmup_days, len(df), rebalance_days):
            block_end = min(block_start + rebalance_days, len(df))
            if np.isnan(atr14[block_start]) or np.isnan(pc[block_start]) or pc[block_start] <= 0:
                continue

            ap = float(atr14[block_start] / pc[block_start])
            if max_atr_pct > 0.0 and ap >= max_atr_pct:
                continue
            vol_scale = float(np.clip(ap / 0.022, 0.55, 1.8))
            tp_c = np.unique(np.round(base_tp * vol_scale, 5))
            sl_c = np.unique(np.round(base_sl * vol_scale, 5))

            tr_slice = slice(block_start - train_window, block_start)
            tr_mask = (o[tr_slice] > 0) & gap_ok[tr_slice]
            if int(np.sum(tr_mask)) < 8:
                tr_mask = o[tr_slice] > 0
            to = o[tr_slice][tr_mask]
            th = h[tr_slice][tr_mask]
            tl = l[tr_slice][tr_mask]
            tc = c[tr_slice][tr_mask]
            w_tr = np.where(is_cat[tr_slice][tr_mask], 2.5, 1.0)
            w_sum = float(w_tr.sum())
            if w_sum <= 0:
                continue
            w_norm = w_tr / w_sum

            best_score = -1e9
            best_pair: tuple[float, float] | None = None
            best_active = False

            for tp_pct in tp_c:
                for sl_pct in sl_c:
                    if tp_pct / sl_pct < min_rr_ratio:
                        continue
                    ht = th >= to * (1.0 + tp_pct)
                    hs = tl <= to * (1.0 - sl_pct)
                    ret = np.where(hs, -sl_pct, np.where(ht, tp_pct, (tc - to) / to)) - SLIPPAGE_ROUND_TRIP_PCT
                    wp = float(np.sum(w_tr * (ht & ~hs)) / w_sum)
                    ev = float(np.sum(w_norm * ret))
                    std = float(np.sqrt(max(np.sum(w_norm * (ret - ev) ** 2), 1e-8)))
                    if ev > 0.0 and wp >= min_wp:
                        sc = (ev / std) + min(0.5, ev / max(std ** 2, 1e-6) * 0.05) + (wp - 0.5) * wp_weight
                        if sc > best_score:
                            best_score = sc
                            best_pair = (float(tp_pct), float(sl_pct))
                            best_active = wp >= min_wp and ev > active_ev_floor

            if best_pair is None:
                tp_f = float(np.clip(ap * 0.45 * (1.0 + 0.25 * catalyst_confidence), 0.004, 0.03))
                sl_f = float(np.clip(tp_f * 0.65, 0.003, 0.02))
                tp_p, sl_p = tp_f, sl_f
                best_active = False
            else:
                tp_p, sl_p = best_pair

            # Evaluate out-of-sample block vectorized (respecting ATR & gap filters)
            bo_raw = o[block_start:block_end]
            b_pc_raw = pc[block_start:block_end]
            b_atr_raw = atr14[block_start:block_end]
            b_ap_raw = b_atr_raw / np.where(b_pc_raw > 0, b_pc_raw, np.nan)
            atr_ok = (b_ap_raw < max_atr_pct) if max_atr_pct > 0.0 else np.ones(len(bo_raw), dtype=bool)
            valid = (bo_raw > 0) & gap_ok[block_start:block_end] & atr_ok
            if not np.any(valid):
                continue
            bo = bo_raw[valid]
            bh = h[block_start:block_end][valid]
            bl = l[block_start:block_end][valid]
            bc = c[block_start:block_end][valid]
            b_ap = b_ap_raw[valid]

            ht = bh >= bo * (1.0 + tp_p)
            hs = bl <= bo * (1.0 - sl_p)
            both = ht & hs

            win_cons = np.where(hs, 0.0, np.where(ht, 1.0, np.where(bc > bo, 1.0, 0.0)))
            win_calib = np.where(both, tp_first_prob, np.where(hs, 0.0, np.where(ht, 1.0, np.where(bc > bo, 1.0, 0.0))))
            ret_cons = np.where(hs, -sl_p, np.where(ht, tp_p, (bc - bo) / bo)) - SLIPPAGE_ROUND_TRIP_PCT
            ret_calib = (
                np.where(
                    both,
                    tp_first_prob * tp_p - (1.0 - tp_first_prob) * sl_p,
                    np.where(hs, -sl_p, np.where(ht, tp_p, (bc - bo) / bo)),
                )
                - SLIPPAGE_ROUND_TRIP_PCT
            )

            atr_tp = np.clip(np.nan_to_num(b_ap, nan=ap) * 0.45 * (1.0 + 0.25 * catalyst_confidence), 0.004, 0.03)
            atr_sl = np.clip(atr_tp * 0.65, 0.003, 0.02)
            a_ht = bh >= bo * (1.0 + atr_tp)
            a_hs = bl <= bo * (1.0 - atr_sl)
            a_both = a_ht & a_hs
            atr_win_calib = np.where(a_both, tp_first_prob, np.where(a_hs, 0.0, np.where(a_ht, 1.0, np.where(bc > bo, 1.0, 0.0))))
            atr_ret_calib = (
                np.where(
                    a_both,
                    tp_first_prob * atr_tp - (1.0 - tp_first_prob) * atr_sl,
                    np.where(a_hs, -atr_sl, np.where(a_ht, atr_tp, (bc - bo) / bo)),
                )
                - SLIPPAGE_ROUND_TRIP_PCT
            )

            n_blk = len(bo)
            wf_cols["year"].append(years_arr[block_start:block_end][valid])
            wf_cols["ticker"].append(np.full(n_blk, ticker, dtype=object))
            wf_cols["active"].append(np.full(n_blk, best_active, dtype=bool))
            wf_cols["win_cons"].append(win_cons)
            wf_cols["win_calib"].append(win_calib)
            wf_cols["ret_cons"].append(ret_cons)
            wf_cols["ret_calib"].append(ret_calib)
            wf_cols["is_gap"].append(is_gap[block_start:block_end][valid])
            wf_cols["is_cat"].append(is_cat[block_start:block_end][valid])
            wf_cols["atr_win_calib"].append(atr_win_calib)
            wf_cols["atr_ret_calib"].append(atr_ret_calib)

            t_wins_cons.append(win_cons)
            t_wins_calib.append(win_calib)
            t_rets_calib.append(ret_calib)
            if best_active:
                t_active_wins_cons.append(win_cons)
                t_active_wins_calib.append(win_calib)

        if t_wins_cons:
            all_wc = np.concatenate(t_wins_cons)
            all_wcal = np.concatenate(t_wins_calib)
            all_rcal = np.concatenate(t_rets_calib)
            act_wc = np.concatenate(t_active_wins_cons) if t_active_wins_cons else np.empty(0)
            act_wcal = np.concatenate(t_active_wins_calib) if t_active_wins_calib else np.empty(0)
            ticker_summaries.append(
                {
                    "ticker": ticker,
                    "start_year": int(years_arr[warmup_days]),
                    "end_year": int(years_arr[-1]),
                    "trade_days": int(len(all_wc)),
                    "win_rate_cons": round(float(all_wc.mean() * 100.0), 2),
                    "win_rate_calib": round(float(all_wcal.mean() * 100.0), 2),
                    "mean_net_ret_pct": round(float(all_rcal.mean() * 100.0), 4),
                    "active_days": int(len(act_wc)),
                    "active_win_rate_cons": round(float(act_wc.mean() * 100.0), 2) if len(act_wc) else None,
                    "active_win_rate_calib": round(float(act_wcal.mean() * 100.0), 2) if len(act_wcal) else None,
                }
            )

    wf_df = pd.DataFrame(
        {col: np.concatenate(arrs) if arrs else np.empty(0) for col, arrs in wf_cols.items()}
    )

    def _agg(sub: pd.DataFrame) -> dict[str, Any]:
        if sub.empty:
            return {"n": 0, "win_cons": 0.0, "win_calib": 0.0, "ret_cons_pct": 0.0, "ret_calib_pct": 0.0}
        return {
            "n": int(len(sub)),
            "win_cons": round(float(sub["win_cons"].mean() * 100.0), 2),
            "win_calib": round(float(sub["win_calib"].mean() * 100.0), 2),
            "ret_cons_pct": round(float(sub["ret_cons"].mean() * 100.0), 4),
            "ret_calib_pct": round(float(sub["ret_calib"].mean() * 100.0), 4),
        }

    annual_rows: list[dict[str, Any]] = []
    for yr, grp in wf_df.groupby("year", sort=True):
        act = grp[grp["active"]]
        annual_rows.append(
            {
                "year": int(yr),
                "tickers": int(grp["ticker"].nunique()),
                "trade_days": int(len(grp)),
                "win_cons": round(float(grp["win_cons"].mean() * 100.0), 2),
                "win_calib": round(float(grp["win_calib"].mean() * 100.0), 2),
                "active_days": int(len(act)),
                "active_win_cons": round(float(act["win_cons"].mean() * 100.0), 2) if not act.empty else None,
                "active_win_calib": round(float(act["win_calib"].mean() * 100.0), 2) if not act.empty else None,
                "atr_win_calib": round(float(grp["atr_win_calib"].mean() * 100.0), 2),
                "ret_calib_pct": round(float(grp["ret_calib"].mean() * 100.0), 4),
            }
        )

    return {
        "start_year": int(wf_df["year"].min()) if not wf_df.empty else None,
        "end_year": int(wf_df["year"].max()) if not wf_df.empty else None,
        "tickers_tested": int(wf_df["ticker"].nunique()) if not wf_df.empty else 0,
        "total_trade_days": int(len(wf_df)),
        "regimes": {
            "all_days": _agg(wf_df),
            "active_signal_gate": _agg(wf_df[wf_df["active"]]),
            "caution_gate": _agg(wf_df[~wf_df["active"]]),
            "preopen_gap_catalyst": _agg(wf_df[wf_df["is_gap"]]),
            "optimizer_catalyst_regime": _agg(wf_df[wf_df["is_cat"]]),
            "active_plus_catalyst": _agg(wf_df[wf_df["active"] & wf_df["is_cat"]]),
        },
        "daily_atr_baseline": {
            "all_days_win_calib": round(float(wf_df["atr_win_calib"].mean() * 100.0), 2) if not wf_df.empty else 0.0,
            "all_days_ret_calib_pct": round(float(wf_df["atr_ret_calib"].mean() * 100.0), 4) if not wf_df.empty else 0.0,
            "gap_win_calib": round(float(wf_df[wf_df["is_gap"]]["atr_win_calib"].mean() * 100.0), 2)
            if not wf_df[wf_df["is_gap"]].empty
            else 0.0,
        },
        "annual": annual_rows,
        "per_ticker": ticker_summaries,
    }


def run_full_backtest(max_workers: int = 8, timeout: float = 15.0) -> dict[str, Any]:
    """Fetch 25-year daily + current 60d 5m snapshots for all NewsTrader tickers and backtest."""
    tickers = get_universe_tickers()
    snapshots: dict[str, MarketSnapshot] = {}
    daily_25y: dict[str, pd.DataFrame] = {}

    def _fetch_one(ticker: str) -> tuple[str, MarketSnapshot | None, pd.DataFrame]:
        snap = fetch_market_snapshot(ticker, timeout=timeout)
        raw_25 = _fetch_yahoo_chart(ticker, interval="1d", range_str="25y", timeout=timeout)
        df_25 = _chart_to_dataframe(raw_25) if raw_25 else pd.DataFrame()
        return ticker, snap, df_25

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        for ticker, snap, df_25 in pool.map(_fetch_one, tickers):
            if snap is None:
                time.sleep(0.25)
                snap = fetch_market_snapshot(ticker, timeout=timeout)
            if snap is not None:
                snapshots[ticker] = snap
            if not df_25.empty:
                daily_25y[ticker] = df_25

    intraday_summary = evaluate_current_intraday(snapshots)
    tp_first_prob = float(intraday_summary["tie_break_tp_first_prob"])
    backtest_25y = backtest_25y_daily_walk_forward(daily_25y, tp_first_prob=tp_first_prob)

    return {
        "universe_size": len(tickers),
        "current_intraday_60d": intraday_summary,
        "backtest_25y": backtest_25y,
    }
