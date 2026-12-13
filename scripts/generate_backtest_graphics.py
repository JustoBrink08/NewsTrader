#!/usr/bin/env python3
"""Run the 25-year + 60-day intraday backtest and generate clear, simple README graphics."""

from __future__ import annotations

import argparse
import concurrent.futures
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import pandas as pd

from newstrader.analyzer.ticker_mapper import is_sp500_ticker
from newstrader.quant.backtest import (
    backtest_25y_daily_walk_forward,
    evaluate_current_intraday,
    get_universe_tickers,
)
from newstrader.quant.market_data import (
    MarketSnapshot,
    _chart_to_dataframe,
    _fetch_yahoo_chart,
    fetch_market_snapshot,
)


BG_CANVAS = "#0d1117"
BG_CARD = "#161b22"
BG_CARD_ALT = "#1c222b"
BORDER = "#30363d"
TEXT_PRIMARY = "#f0f6fc"
TEXT_MUTED = "#8b949e"
GREEN = "#3fb950"
CYAN = "#58a6ff"
AMBER = "#d29922"
SLATE = "#6e7681"
GRID_COLOR = "#21262d"


def _setup_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": BG_CANVAS,
            "axes.facecolor": BG_CARD,
            "axes.edgecolor": BORDER,
            "axes.labelcolor": TEXT_PRIMARY,
            "axes.titlecolor": TEXT_PRIMARY,
            "xtick.color": TEXT_MUTED,
            "ytick.color": TEXT_MUTED,
            "text.color": TEXT_PRIMARY,
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
            "grid.color": GRID_COLOR,
            "grid.linestyle": "--",
            "grid.linewidth": 0.7,
        }
    )


def _draw_kpi_card(
    fig: plt.Figure,
    x: float,
    y: float,
    w: float,
    h: float,
    label: str,
    value: str,
    sub: str,
    accent: str,
) -> None:
    rect = patches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.008,rounding_size=0.015",
        transform=fig.transFigure,
        facecolor=BG_CARD,
        edgecolor=BORDER,
        linewidth=1.3,
    )
    fig.add_artist(rect)

    bar = patches.FancyBboxPatch(
        (x + 0.006, y + h - 0.007),
        w - 0.012,
        0.005,
        boxstyle="round,pad=0.0,rounding_size=0.002",
        transform=fig.transFigure,
        facecolor=accent,
        edgecolor="none",
    )
    fig.add_artist(bar)

    fig.text(x + 0.018, y + h - 0.036, label, fontsize=10.5, fontweight="bold", color=TEXT_MUTED)
    fig.text(x + 0.018, y + h - 0.095, value, fontsize=27, fontweight="bold", color=accent)
    fig.text(x + 0.018, y + 0.020, sub, fontsize=9.2, color=TEXT_MUTED)


def render_winrate_dashboard(data: dict, out_path: Path) -> None:
    """Render a clean, easy-to-read Current Algorithm Win Rate dashboard."""
    _setup_style()
    v3_sp = data.get("sp500_v3_60d", data["current_intraday_60d"])
    v3_all = data["current_intraday_60d"]
    v2 = data.get("v2_unfiltered_60d", v3_all)
    v1 = data.get("v1_baseline_60d", v3_all)

    oos_v3_sp = v3_sp["oos_walk_forward"]
    oos_v2 = v2["oos_walk_forward"]
    oos_v1 = v1["oos_walk_forward"]

    per_ticker = pd.DataFrame(v3_sp["per_ticker"])
    active_tickers = per_ticker[per_ticker["is_active_signal"]].sort_values("win_probability", ascending=False)
    if len(active_tickers) < 10:
        display_tickers = pd.concat(
            [
                active_tickers,
                per_ticker[~per_ticker["is_active_signal"]].sort_values("win_probability", ascending=False),
            ]
        ).head(10)
    else:
        display_tickers = active_tickers.head(10)

    fig = plt.figure(figsize=(14.5, 8.6), dpi=220)

    # Header
    fig.text(
        0.04,
        0.945,
        "NewsTrader v3  |  Current Algorithm Win Rate",
        fontsize=20,
        fontweight="bold",
        color=TEXT_PRIMARY,
    )
    fig.text(
        0.04,
        0.910,
        (
            f"S&P 500 focus  •  Skips ATR ≥ 4% & >+1.5% gaps  •  9:35 AM green-candle confirmation  •  "
            f"2y 1h prior + 60d 5m bars"
        ),
        fontsize=10.8,
        color=TEXT_MUTED,
    )

    # 3 Big KPI Cards
    card_y = 0.735
    card_h = 0.145
    card_w = 0.292
    gap = 0.022
    x0 = 0.04

    _draw_kpi_card(
        fig,
        x0,
        card_y,
        card_w,
        card_h,
        "v3 ACTIVE SIGNALS (OOS UNSEEN DAYS)",
        f"{oos_v3_sp['active']['hit_tp_win_rate']:.1f}%",
        f"{oos_v3_sp['active']['pos_net_rate']:.1f}% profitable  •  +{oos_v3_sp['active']['mean_net_ret_pct']:.3f}% avg return",
        GREEN,
    )
    _draw_kpi_card(
        fig,
        x0 + (card_w + gap),
        card_y,
        card_w,
        card_h,
        "v3 ALL QUALIFYING S&P 500 (OOS)",
        f"{oos_v3_sp['all']['hit_tp_win_rate']:.1f}%",
        f"{oos_v3_sp['all']['pos_net_rate']:.1f}% profitable  •  +{oos_v3_sp['all']['mean_net_ret_pct']:.3f}% avg return",
        CYAN,
    )
    _draw_kpi_card(
        fig,
        x0 + 2 * (card_w + gap),
        card_y,
        card_w,
        card_h,
        "CURRENT ACTIVE SIGNALS (IN-SAMPLE)",
        f"{v3_sp['active_mean_win_prob']:.1f}%",
        f"{v3_sp['active_signal_count']}/{v3_sp['tickers_evaluated']} S&P 500 setups  •  +{v3_sp['active_mean_ev_pct']:.3f}% avg EV",
        AMBER,
    )

    # Left Panel: v1 -> v2 -> v3 Out-of-Sample Win Rate Progression
    ax_left = fig.add_axes([0.055, 0.11, 0.41, 0.54])
    labels = [
        "v1 Legacy\n(All Stocks)",
        "v2 Tight-TP\n(No Filter)",
        "v3 Practical\n(All S&P <4%)",
        "v3 Practical\n(Active Signals)",
    ]
    vals = [
        oos_v1["all"]["hit_tp_win_rate"],
        oos_v2["all"]["hit_tp_win_rate"],
        oos_v3_sp["all"]["hit_tp_win_rate"],
        oos_v3_sp["active"]["hit_tp_win_rate"],
    ]
    colors = [SLATE, AMBER, CYAN, GREEN]

    x_pos = np.arange(len(labels))
    bars = ax_left.bar(x_pos, vals, width=0.52, color=colors, edgecolor=BG_CANVAS, linewidth=1.2)
    ax_left.axhline(50.0, color=TEXT_MUTED, linestyle="--", linewidth=1.1, alpha=0.75)
    ax_left.text(-0.42, 50.8, "50%", fontsize=9, color=TEXT_MUTED, ha="left")

    for bar, val in zip(bars, vals):
        ax_left.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.4,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=12,
            fontweight="bold",
            color=TEXT_PRIMARY,
        )

    ax_left.set_xticks(x_pos)
    ax_left.set_xticklabels(labels, fontsize=9.8)
    ax_left.set_ylim(0, 76)
    ax_left.set_ylabel("Win Rate on Unseen Days (%)", fontsize=10.5)
    ax_left.set_title("v1 → v2 → v3 Win Rate (Out-of-Sample Test)", fontsize=13.5, fontweight="bold", pad=14, loc="left")
    ax_left.grid(True, axis="y", alpha=0.55)
    ax_left.spines["top"].set_visible(False)
    ax_left.spines["right"].set_visible(False)

    # Right Panel: Top 10 Qualifying S&P 500 Stocks Today
    ax_right = fig.add_axes([0.555, 0.11, 0.405, 0.54])
    top10 = display_tickers.iloc[::-1]
    y_pos = np.arange(len(top10))
    bar_cols = [GREEN if act else CYAN for act in top10["is_active_signal"]]

    ax_right.barh(y_pos, top10["win_probability"], color=bar_cols, alpha=0.90, height=0.62, edgecolor=BG_CANVAS)
    ax_right.axvline(50.0, color=TEXT_MUTED, linestyle="--", linewidth=1.1, alpha=0.75)
    ax_right.set_yticks(y_pos)
    ax_right.set_yticklabels(top10["ticker"], fontsize=10.5, fontweight="bold", color=TEXT_PRIMARY)
    ax_right.set_xlim(0, 88)
    ax_right.set_xlabel("Win Probability (%)", fontsize=10.5)
    ax_right.set_title("Top 10 Qualifying S&P 500 Setups (v3 Rules)", fontsize=13.5, fontweight="bold", pad=14, loc="left")
    ax_right.grid(True, axis="x", alpha=0.55)
    ax_right.spines["top"].set_visible(False)
    ax_right.spines["right"].set_visible(False)

    for idx, (_, row) in enumerate(top10.iterrows()):
        tag = f"EV {row['expected_return_pct']:+.2f}%"
        ax_right.text(
            row["win_probability"] + 1.2,
            idx,
            f"{row['win_probability']:.1f}%  ({tag})",
            va="center",
            fontsize=9.2,
            color=TEXT_PRIMARY,
            fontweight="bold",
        )

    fig.text(
        0.04,
        0.025,
        (
            f"Updated {datetime.now(timezone.utc).strftime('%Y-%m-%d')} from live Yahoo Finance data  •  "
            "0.04% round-trip slippage  •  Green = Active Signal (≥52% WP & EV > +0.02%)."
        ),
        fontsize=9,
        color=TEXT_MUTED,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220, facecolor=BG_CANVAS)
    plt.close(fig)


def render_25y_timeline(data: dict, out_path: Path) -> None:
    """Render a simple, high-clarity 25-Year Historical Track Record graphic."""
    _setup_style()
    bt25 = data["backtest_25y"]
    ann = pd.DataFrame(bt25["annual"])
    reg = bt25["regimes"]

    fig = plt.figure(figsize=(14.5, 8.6), dpi=220)

    fig.text(
        0.045,
        0.945,
        f"NewsTrader  |  25-Year Historical Win Rate ({bt25['start_year']}–{bt25['end_year']})",
        fontsize=20,
        fontweight="bold",
        color=TEXT_PRIMARY,
    )
    fig.text(
        0.045,
        0.910,
        (
            f"Walk-forward test across {bt25['tickers_tested']} stocks ({bt25['total_trade_days']:,} trade-days)  •  "
            f"No future data used; stocks enter after 1 year of history"
        ),
        fontsize=11,
        color=TEXT_MUTED,
    )

    # Top Panel: Simple 2-line yearly win-rate chart
    ax_top = fig.add_axes([0.06, 0.48, 0.90, 0.37])
    yrs = ann["year"].to_numpy(int)
    w_all = ann["win_calib"].to_numpy(float)
    w_act = ann["active_win_calib"].to_numpy(float)
    valid_act = ~np.isnan(w_act)

    ax_top.plot(
        yrs[valid_act],
        w_act[valid_act],
        color=GREEN,
        linewidth=2.8,
        marker="o",
        markersize=5,
        label=f"Active Signals (25y Avg: {reg['active_signal_gate']['win_calib']:.1f}%)",
    )
    ax_top.plot(
        yrs,
        w_all,
        color=CYAN,
        linewidth=2.4,
        marker="o",
        markersize=4.2,
        label=f"All Market Days (25y Avg: {reg['all_days']['win_calib']:.1f}%)",
    )
    ax_top.axhline(50.0, color=TEXT_MUTED, linestyle="--", linewidth=1.1, alpha=0.75)

    yr_map = {int(r["year"]): r for _, r in ann.iterrows()}
    for yr_pt, label_txt, xy_txt in [
        (2008, "2008 Crash", (2008, 37.0)),
        (2023, "2023 AI Rally", (2023, 62.8)),
    ]:
        y_val = yr_map[yr_pt]["win_calib"] if yr_pt == 2008 else yr_map[yr_pt]["active_win_calib"]
        ax_top.annotate(
            label_txt,
            xy=(yr_pt, y_val),
            xytext=xy_txt,
            fontsize=9.2,
            color=TEXT_PRIMARY,
            ha="center",
            bbox=dict(boxstyle="round,pad=0.3", facecolor=BG_CARD_ALT, edgecolor=BORDER),
            arrowprops=dict(arrowstyle="->", color=TEXT_MUTED, lw=1.1),
        )

    ax_top.set_xlim(yrs.min() - 0.5, yrs.max() + 0.5)
    ax_top.set_ylim(33, 68)
    ax_top.set_xticks(yrs[::2])
    ax_top.set_ylabel("Yearly Win Rate (%)", fontsize=10.5)
    ax_top.set_title("Yearly Win Rate Over 25 Years", fontsize=13.5, fontweight="bold", pad=12, loc="left")
    ax_top.grid(True, alpha=0.55)
    ax_top.spines["top"].set_visible(False)
    ax_top.spines["right"].set_visible(False)
    ax_top.legend(loc="upper left", frameon=True, facecolor=BG_CARD_ALT, edgecolor=BORDER, fontsize=10)

    # Bottom Panel: 4 Clean Horizontal Bars by Trade Type
    ax_bot = fig.add_axes([0.23, 0.10, 0.73, 0.28])
    rows = [
        ("Active Signals Only", reg["active_signal_gate"], GREEN),
        ("Active Signals + Launch Day", reg["active_plus_catalyst"], GREEN),
        ("All Trading Days", reg["all_days"], CYAN),
        ("Gap-Up Open Days (≥0.6%)", reg["preopen_gap_catalyst"], AMBER),
    ]
    y_pos = np.arange(len(rows))[::-1]
    labels = [f"{name}\n({r['n']:,} trades)" for name, r, _ in rows]
    vals = [r["win_calib"] for _, r, _ in rows]
    cons = [r["win_cons"] for _, r, _ in rows]
    bar_colors = [c for _, _, c in rows]

    ax_bot.barh(y_pos, vals, height=0.56, color=bar_colors, alpha=0.90, edgecolor=BG_CANVAS)
    ax_bot.axvline(50.0, color=TEXT_MUTED, linestyle="--", linewidth=1.1, alpha=0.75)
    ax_bot.set_yticks(y_pos)
    ax_bot.set_yticklabels(labels, fontsize=10, fontweight="bold", color=TEXT_PRIMARY)
    ax_bot.set_xlim(0, 82)
    ax_bot.set_xlabel("25-Year Win Rate (%)", fontsize=10.5)
    ax_bot.set_title("25-Year Win Rate by Market Condition", fontsize=13.5, fontweight="bold", pad=12, loc="left")
    ax_bot.grid(True, axis="x", alpha=0.55)
    ax_bot.spines["top"].set_visible(False)
    ax_bot.spines["right"].set_visible(False)

    for yi, v, cv in zip(y_pos, vals, cons):
        ax_bot.text(
            v + 1.0,
            yi,
            f"{v:.1f}%   (worst-case bound: {cv:.1f}%)",
            va="center",
            fontsize=9.8,
            fontweight="bold",
            color=TEXT_PRIMARY,
        )

    fig.text(
        0.045,
        0.025,
        (
            "Daily bars use 5-minute intraday tie-break calibration for days hitting both TP & SL  •  "
            "Worst-case bound assumes SL always hits first on same-day dual touches."
        ),
        fontsize=9,
        color=TEXT_MUTED,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220, facecolor=BG_CANVAS)
    plt.close(fig)


def run_complete_benchmark() -> dict:
    """Fetch universe data once and compute v2, v1 baseline, S&P 500, and 25y benchmarks."""
    tickers = get_universe_tickers()
    snapshots: dict[str, MarketSnapshot] = {}
    daily_25y: dict[str, pd.DataFrame] = {}

    def _fetch_one(ticker: str) -> tuple[str, MarketSnapshot | None, pd.DataFrame]:
        snap = fetch_market_snapshot(ticker, timeout=15.0, extended_resources=True)
        raw_25 = _fetch_yahoo_chart(ticker, interval="1d", range_str="25y", timeout=15.0)
        df_25 = _chart_to_dataframe(raw_25) if raw_25 else pd.DataFrame()
        return ticker, snap, df_25

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for ticker, snap, df_25 in pool.map(_fetch_one, tickers):
            if snap is None:
                time.sleep(0.25)
                snap = fetch_market_snapshot(ticker, timeout=15.0, extended_resources=True)
            if snap is not None:
                snapshots[ticker] = snap
            if not df_25.empty:
                daily_25y[ticker] = df_25

    v3_all = evaluate_current_intraday(
        snapshots,
        tight_tp_mode=True,
        use_extended_resources=True,
        require_open_confirmation=True,
        max_atr_pct=0.040,
    )
    sp500_snaps = {t: s for t, s in snapshots.items() if is_sp500_ticker(t)}
    v3_sp500 = evaluate_current_intraday(
        sp500_snaps,
        tight_tp_mode=True,
        use_extended_resources=True,
        require_open_confirmation=True,
        max_atr_pct=0.040,
    )
    v2_unfiltered = evaluate_current_intraday(
        snapshots,
        tight_tp_mode=True,
        use_extended_resources=True,
        require_open_confirmation=False,
        max_atr_pct=0.0,
    )
    v1_all = evaluate_current_intraday(
        snapshots,
        tight_tp_mode=False,
        use_extended_resources=False,
        require_open_confirmation=False,
        max_atr_pct=0.0,
    )

    tp_first_prob = float(v3_all["tie_break_tp_first_prob"])
    bt_25y = backtest_25y_daily_walk_forward(daily_25y, tp_first_prob=tp_first_prob)

    return {
        "universe_size": len(tickers),
        "current_intraday_60d": v3_all,
        "sp500_v3_60d": v3_sp500,
        "v2_unfiltered_60d": v2_unfiltered,
        "v1_baseline_60d": v1_all,
        "backtest_25y": bt_25y,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Backtest NewsTrader and render simple README graphics.")
    parser.add_argument("--from-json", type=Path, default=None, help="Load existing JSON instead of re-fetching.")
    parser.add_argument("--json-out", type=Path, default=ROOT / "assets" / "backtest_results.json")
    parser.add_argument("--assets-dir", type=Path, default=ROOT / "assets")
    args = parser.parse_args()

    if args.from_json:
        data = json.loads(args.from_json.read_text(encoding="utf-8"))
    else:
        data = run_complete_benchmark()
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"Saved backtest results to {args.json_out}")

    render_winrate_dashboard(data, args.assets_dir / "winrate_dashboard.png")
    render_25y_timeline(data, args.assets_dir / "backtest_25y_timeline.png")
    print(f"Generated graphics in {args.assets_dir}")


if __name__ == "__main__":
    main()
