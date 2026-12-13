#!/usr/bin/env python3
"""Run the 25-year + 60-day intraday backtest and generate README graphics."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import pandas as pd

from newstrader.quant.backtest import run_full_backtest


# Sleek GitHub-dark quant terminal palette
BG_CANVAS = "#0d1117"
BG_CARD = "#161b22"
BG_CARD_ALT = "#1c222b"
BORDER = "#30363d"
TEXT_PRIMARY = "#f0f6fc"
TEXT_MUTED = "#8b949e"
EMERALD = "#2ea043"
EMERALD_BRIGHT = "#3fb950"
CYAN = "#58a6ff"
AMBER = "#d29922"
CORAL = "#f85149"
PURPLE = "#bc8cff"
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
        boxstyle="round,pad=0.008,rounding_size=0.014",
        transform=fig.transFigure,
        facecolor=BG_CARD,
        edgecolor=BORDER,
        linewidth=1.2,
    )
    fig.add_artist(rect)

    # Top accent bar
    bar = patches.FancyBboxPatch(
        (x + 0.004, y + h - 0.007),
        w - 0.008,
        0.005,
        boxstyle="round,pad=0.0,rounding_size=0.002",
        transform=fig.transFigure,
        facecolor=accent,
        edgecolor="none",
    )
    fig.add_artist(bar)

    fig.text(x + 0.016, y + h - 0.032, label, fontsize=9.5, fontweight="bold", color=TEXT_MUTED)
    fig.text(x + 0.016, y + h - 0.082, value, fontsize=22, fontweight="bold", color=accent)
    fig.text(x + 0.016, y + 0.016, sub, fontsize=8.3, color=TEXT_MUTED)


def render_winrate_dashboard(data: dict, out_path: Path) -> None:
    """Render Current Algorithm Win-Rate Dashboard graphic."""
    _setup_style()
    intra = data["current_intraday_60d"]
    bt25 = data["backtest_25y"]
    oos = intra["oos_walk_forward"]
    per_ticker = pd.DataFrame(intra["per_ticker"])

    fig = plt.figure(figsize=(15.5, 10.2), dpi=220)

    # Header
    fig.text(
        0.035,
        0.955,
        "NewsTrader  |  Algorithm Win-Rate & Signal Quality Dashboard",
        fontsize=18,
        fontweight="bold",
        color=TEXT_PRIMARY,
    )
    fig.text(
        0.035,
        0.927,
        (
            f"Live 60-Day 5-Min Intraday Optimizer ({intra['tickers_evaluated']} active tickers)  •  "
            f"25-Year Walk-Forward Validation ({bt25['start_year']}–{bt25['end_year']}, {bt25['total_trade_days']:,} trade-days)"
        ),
        fontsize=10.5,
        color=TEXT_MUTED,
    )

    # 4 KPI Cards across top
    card_y = 0.775
    card_h = 0.125
    card_w = 0.218
    gap = 0.018
    x0 = 0.035

    active_oos = oos["active"]
    r25_act = bt25["regimes"]["active_signal_gate"]
    r25_all = bt25["regimes"]["all_days"]

    _draw_kpi_card(
        fig,
        x0,
        card_y,
        card_w,
        card_h,
        "CURRENT ACTIVE SIGNAL WIN RATE",
        f"{intra['active_mean_win_prob']:.1f}%",
        f"{intra['active_signal_count']}/{intra['tickers_evaluated']} tickers (WP≥50%, EV>0) • EV {intra['active_mean_ev_pct']:+.3f}%",
        EMERALD_BRIGHT,
    )
    _draw_kpi_card(
        fig,
        x0 + (card_w + gap),
        card_y,
        card_w,
        card_h,
        "OOS 5-MIN WALK-FORWARD (ACTIVE)",
        f"{active_oos['hit_tp_win_rate']:.1f}%",
        f"Hit-TP ({active_oos['pos_net_rate']:.1f}% net-green) • N={active_oos['n']} OOS sessions",
        CYAN,
    )
    _draw_kpi_card(
        fig,
        x0 + 2 * (card_w + gap),
        card_y,
        card_w,
        card_h,
        "UNIVERSE MEAN WIN PROBABILITY",
        f"{intra['universe_mean_win_prob']:.1f}%",
        f"All {intra['tickers_evaluated']} tickers • {intra['positive_ev_tickers']}/{intra['tickers_evaluated']} positive EV ({intra['universe_mean_ev_pct']:+.3f}%)",
        AMBER,
    )
    _draw_kpi_card(
        fig,
        x0 + 3 * (card_w + gap),
        card_y,
        card_w,
        card_h,
        "25-YEAR ACTIVE GATE WIN RATE",
        f"{r25_act['win_cons']:.1f}%–{r25_act['win_calib']:.1f}%",
        f"Conservative–Calibrated • All days: {r25_all['win_cons']:.1f}%–{r25_all['win_calib']:.1f}%",
        PURPLE,
    )

    # Panel 1 (Bottom-Left): Win-Probability Distribution across all 74 tickers
    ax1 = fig.add_axes([0.045, 0.08, 0.28, 0.62])
    bins = np.arange(0, 76, 5)
    vals = per_ticker["win_probability"].to_numpy(float)
    active_vals = per_ticker[per_ticker["is_active_signal"]]["win_probability"].to_numpy(float)
    caution_vals = per_ticker[~per_ticker["is_active_signal"]]["win_probability"].to_numpy(float)

    ax1.hist(
        [caution_vals, active_vals],
        bins=bins,
        stacked=True,
        color=[AMBER, EMERALD_BRIGHT],
        alpha=0.88,
        edgecolor=BG_CANVAS,
        linewidth=1.1,
        label=[f"Caution Gate ({len(caution_vals)})", f"Active Signal Gate ({len(active_vals)})"],
    )
    ax1.axvline(50.0, color=EMERALD_BRIGHT, linestyle="--", linewidth=1.6, label="50% Active Gate Threshold")
    ax1.axvline(
        intra["universe_mean_win_prob"],
        color=CYAN,
        linestyle=":",
        linewidth=1.6,
        label=f"Universe Mean ({intra['universe_mean_win_prob']:.1f}%)",
    )
    ax1.set_title("Current 60d Win-Rate Distribution", fontsize=12, fontweight="bold", pad=12, loc="left")
    ax1.set_xlabel("Empirical TP-Before-SL Win Probability (%)", fontsize=9.5, labelpad=8)
    ax1.set_ylabel("Number of Tickers", fontsize=9.5)
    ax1.set_xlim(0, 75)
    ax1.grid(True, axis="y", alpha=0.6)
    ax1.legend(loc="upper left", frameon=True, facecolor=BG_CARD_ALT, edgecolor=BORDER, fontsize=8.3)

    # Panel 2 (Center): Top 15 Tickers by Current Win Probability
    ax2 = fig.add_axes([0.385, 0.08, 0.28, 0.62])
    top15 = per_ticker.sort_values("win_probability", ascending=False).head(15).iloc[::-1]
    y_pos = np.arange(len(top15))
    colors = [EMERALD_BRIGHT if act else AMBER for act in top15["is_active_signal"]]

    ax2.barh(y_pos, top15["win_probability"], color=colors, height=0.64, alpha=0.90, edgecolor=BG_CANVAS)
    ax2.axvline(50.0, color=TEXT_MUTED, linestyle="--", linewidth=1.0, alpha=0.7)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(top15["ticker"], fontsize=9.2, fontweight="bold", color=TEXT_PRIMARY)
    ax2.set_xlim(0, 86)
    ax2.set_xlabel("Win Probability (%)", fontsize=9.5, labelpad=8)
    ax2.set_title("Top 15 Tickers (Live 60d 5-Min Model)", fontsize=12, fontweight="bold", pad=12, loc="left")
    ax2.grid(True, axis="x", alpha=0.6)

    for idx, (_, row) in enumerate(top15.iterrows()):
        ax2.text(
            row["win_probability"] + 1.0,
            idx,
            f"{row['win_probability']:.1f}%  (EV {row['expected_return_pct']:+.2f}%)",
            va="center",
            fontsize=8.0,
            color=TEXT_PRIMARY,
        )

    # Panel 3 (Right): Regime & Gate Comparison Across Horizons
    ax3 = fig.add_axes([0.725, 0.08, 0.245, 0.62])
    categories = [
        "60d 5m\nIn-Sample",
        "60d 5m\nOOS Hit-TP",
        "60d 5m\nOOS Green",
        "25y Daily\nConserv.",
        "25y Daily\nCalibrated",
    ]
    active_series = [
        intra["active_mean_win_prob"],
        oos["active"]["hit_tp_win_rate"],
        oos["active"]["pos_net_rate"],
        r25_act["win_cons"],
        r25_act["win_calib"],
    ]
    all_series = [
        intra["universe_mean_win_prob"],
        oos["all"]["hit_tp_win_rate"],
        oos["all"]["pos_net_rate"],
        r25_all["win_cons"],
        r25_all["win_calib"],
    ]
    caution_series = [
        intra["caution_mean_win_prob"],
        oos["caution"]["hit_tp_win_rate"],
        oos["caution"]["pos_net_rate"],
        bt25["regimes"]["caution_gate"]["win_cons"],
        bt25["regimes"]["caution_gate"]["win_calib"],
    ]

    x_idx = np.arange(len(categories))
    w = 0.25
    b1 = ax3.bar(x_idx - w, active_series, width=w, color=EMERALD_BRIGHT, label="Active Signal Gate (WP≥50%)")
    b2 = ax3.bar(x_idx, all_series, width=w, color=CYAN, label="Universe Mean (All Tickers)")
    b3 = ax3.bar(x_idx + w, caution_series, width=w, color=AMBER, label="Caution Gate (WP<50%)")

    ax3.axhline(50.0, color=TEXT_MUTED, linestyle="--", linewidth=1.0, alpha=0.7)
    ax3.set_xticks(x_idx)
    ax3.set_xticklabels(categories, fontsize=8.0)
    ax3.set_ylim(0, 72)
    ax3.set_ylabel("Win Rate (%)", fontsize=9.5)
    ax3.set_title("Signal Gate Separation Across Horizons", fontsize=12, fontweight="bold", pad=12, loc="left")
    ax3.grid(True, axis="y", alpha=0.6)
    ax3.legend(loc="upper right", frameon=True, facecolor=BG_CARD_ALT, edgecolor=BORDER, fontsize=7.8)

    for bar in b1:
        h_val = bar.get_height()
        ax3.text(
            bar.get_x() + bar.get_width() / 2,
            h_val + 1.1,
            f"{h_val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=7.0,
            fontweight="bold",
            color=EMERALD_BRIGHT,
            bbox=dict(boxstyle="round,pad=0.12", facecolor=BG_CARD, edgecolor="none", alpha=0.85),
        )

    fig.text(
        0.035,
        0.015,
        (
            f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d')} from live Yahoo Finance OHLCV  •  "
            "4 bps round-trip slippage  •  Conservative tie-breaker assumes SL triggers before TP on same-candle dual touches."
        ),
        fontsize=8.2,
        color=TEXT_MUTED,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220, facecolor=BG_CANVAS)
    plt.close(fig)


def render_25y_timeline(data: dict, out_path: Path) -> None:
    """Render 25-Year Historical Walk-Forward Backtest & Regime Breakdown graphic."""
    _setup_style()
    intra = data["current_intraday_60d"]
    bt25 = data["backtest_25y"]
    ann = pd.DataFrame(bt25["annual"])

    fig = plt.figure(figsize=(15.5, 9.8), dpi=220)

    fig.text(
        0.04,
        0.952,
        "NewsTrader  |  25-Year Walk-Forward Backtest (2002–2026)",
        fontsize=18,
        fontweight="bold",
        color=TEXT_PRIMARY,
    )
    fig.text(
        0.04,
        0.922,
        (
            f"Strictly out-of-sample rolling 60-day optimization across {bt25['tickers_tested']} equities "
            f"({bt25['total_trade_days']:,} trade-days)  •  Dynamic IPO entry after 252-day warmup"
        ),
        fontsize=10.5,
        color=TEXT_MUTED,
    )

    # Top Panel: Annual Win-Rate Trajectory (2002–2026)
    ax_top = fig.add_axes([0.055, 0.49, 0.89, 0.38])
    yrs = ann["year"].to_numpy(int)
    w_cons = ann["win_cons"].to_numpy(float)
    w_calib = ann["win_calib"].to_numpy(float)
    w_act = ann["active_win_calib"].to_numpy(float)
    n_tickers = ann["tickers"].to_numpy(int)

    ax_top.fill_between(yrs, w_cons, w_calib, color=CYAN, alpha=0.22, label="Universe Win-Rate Band (Conservative SL-First → 5m-Calibrated)")
    ax_top.plot(yrs, w_cons, color=CYAN, linewidth=1.6, linestyle="--", alpha=0.8, label="Universe Conservative (SL-First)")
    ax_top.plot(yrs, w_calib, color=CYAN, linewidth=2.4, marker="o", markersize=4.5, label="Universe 5m-Calibrated")

    valid_act = ~np.isnan(w_act)
    ax_top.plot(
        yrs[valid_act],
        w_act[valid_act],
        color=EMERALD_BRIGHT,
        linewidth=2.5,
        marker="s",
        markersize=4.5,
        label="Active Signal Gate (5m-Calibrated, WP≥50% & EV>0)",
    )
    ax_top.axhline(50.0, color=TEXT_MUTED, linestyle=":", linewidth=1.1, alpha=0.8)

    # Market regime annotations (exact plotted coordinates)
    yr_map = {int(r["year"]): r for _, r in ann.iterrows()}
    annotations = [
        (2008, yr_map[2008]["win_cons"], "2008 GFC\n(43.0% Calib.)", (2008, 30.8)),
        (2020, yr_map[2020]["win_cons"], "2020 COVID\n(45.3% Calib.)", (2020, 32.0)),
        (2023, yr_map[2023]["win_calib"], "2023 AI Rally\n(49.1% Univ.)", (2022.3, 60.8)),
    ]
    for x_pt, y_pt, text_str, xy_text in annotations:
        ax_top.annotate(
            text_str,
            xy=(x_pt, y_pt),
            xytext=xy_text,
            fontsize=8.2,
            color=TEXT_PRIMARY,
            ha="center",
            bbox=dict(boxstyle="round,pad=0.3", facecolor=BG_CARD_ALT, edgecolor=BORDER),
            arrowprops=dict(arrowstyle="->", color=TEXT_MUTED, lw=1.0),
        )

    ax_top.set_xlim(yrs.min() - 0.5, yrs.max() + 0.5)
    ax_top.set_ylim(27, 67)
    ax_top.set_xticks(yrs[::2])
    ax_top.set_ylabel("Annual Win Rate (%)", fontsize=10)
    ax_top.set_title("Annual Walk-Forward Win Rate & Active Universe Growth (2002–2026)", fontsize=12.5, fontweight="bold", pad=12, loc="left")
    ax_top.grid(True, alpha=0.55)

    # Secondary axis for active ticker count
    ax_top2 = ax_top.twinx()
    ax_top2.bar(yrs, n_tickers, color=PURPLE, alpha=0.14, width=0.58, label="Active Tickers in Universe")
    ax_top2.set_ylabel("Active Tickers", fontsize=9.5, color=PURPLE)
    ax_top2.tick_params(axis="y", colors=PURPLE)
    ax_top2.set_ylim(0, 125)
    ax_top2.spines["top"].set_visible(False)
    ax_top2.spines["right"].set_color(BORDER)

    lines1, labels1 = ax_top.get_legend_handles_labels()
    lines2, labels2 = ax_top2.get_legend_handles_labels()
    ax_top.legend(
        lines1 + lines2,
        labels1 + labels2,
        loc="upper left",
        ncol=2,
        frameon=True,
        facecolor=BG_CARD_ALT,
        edgecolor=BORDER,
        fontsize=8.1,
    )

    # Bottom-Left: 25-Year Win Rate by Signal & Catalyst Regime
    ax_bl = fig.add_axes([0.145, 0.095, 0.345, 0.305])
    reg = bt25["regimes"]
    reg_labels = [
        f"Active Signal Gate\n(N={reg['active_signal_gate']['n']:,})",
        f"Active + Catalyst\n(N={reg['active_plus_catalyst']['n']:,})",
        f"All Walk-Forward\n(N={reg['all_days']['n']:,})",
        f"Caution Gate\n(N={reg['caution_gate']['n']:,})",
        f"Pre-Open Gap ≥0.6%\n(N={reg['preopen_gap_catalyst']['n']:,})",
    ]
    cons_vals = [
        reg["active_signal_gate"]["win_cons"],
        reg["active_plus_catalyst"]["win_cons"],
        reg["all_days"]["win_cons"],
        reg["caution_gate"]["win_cons"],
        reg["preopen_gap_catalyst"]["win_cons"],
    ]
    calib_vals = [
        reg["active_signal_gate"]["win_calib"],
        reg["active_plus_catalyst"]["win_calib"],
        reg["all_days"]["win_calib"],
        reg["caution_gate"]["win_calib"],
        reg["preopen_gap_catalyst"]["win_calib"],
    ]

    y_r = np.arange(len(reg_labels))[::-1]
    h_bar = 0.34
    ax_bl.barh(y_r + h_bar / 2, calib_vals, height=h_bar, color=EMERALD_BRIGHT, label="5m-Calibrated")
    ax_bl.barh(y_r - h_bar / 2, cons_vals, height=h_bar, color=CYAN, alpha=0.85, label="Conservative (SL-First)")
    ax_bl.axvline(50.0, color=TEXT_MUTED, linestyle="--", linewidth=1.0, alpha=0.7)
    ax_bl.set_yticks(y_r)
    ax_bl.set_yticklabels(reg_labels, fontsize=8.4)
    ax_bl.set_xlim(0, 82)
    ax_bl.set_xlabel("Win Rate (%)", fontsize=9.5)
    ax_bl.set_title("25-Year Win Rate by Gate & Regime", fontsize=11.5, fontweight="bold", pad=10, loc="left")
    ax_bl.grid(True, axis="x", alpha=0.55)
    ax_bl.legend(loc="lower right", frameon=True, facecolor=BG_CARD_ALT, edgecolor=BORDER, fontsize=7.8)

    for yi, cv, calv in zip(y_r, cons_vals, calib_vals):
        ax_bl.text(calv + 0.8, yi + h_bar / 2, f"{calv:.1f}%", va="center", fontsize=8.1, fontweight="bold", color=EMERALD_BRIGHT)
        ax_bl.text(cv + 0.8, yi - h_bar / 2, f"{cv:.1f}%", va="center", fontsize=7.9, color=CYAN)

    # Bottom-Right: Highest Long-Horizon Win-Rate Equities + 5m Tie-Break Calibration Note
    ax_br = fig.add_axes([0.605, 0.095, 0.355, 0.305])
    pt = pd.DataFrame(bt25["per_ticker"])
    pt_long = pt[pt["trade_days"] >= 1000].sort_values("win_rate_calib", ascending=False)
    top8 = pt_long.head(8).iloc[::-1]
    y_t = np.arange(len(top8))

    ax_br.barh(y_t, top8["win_rate_calib"], color=PURPLE, alpha=0.88, height=0.58, label="5m-Calibrated")
    ax_br.barh(y_t, top8["win_rate_cons"], color=CYAN, alpha=0.70, height=0.58, label="Conservative (SL-First)")
    ax_br.axvline(50.0, color=TEXT_MUTED, linestyle="--", linewidth=1.0, alpha=0.6)
    ax_br.set_yticks(y_t)
    ax_br.set_yticklabels([f"{r['ticker']} ({r['start_year']}–{r['end_year']})" for _, r in top8.iterrows()], fontsize=8.4)
    ax_br.set_xlim(0, 88)
    ax_br.set_xlabel("25-Year Walk-Forward Win Rate (%)", fontsize=9.5)
    ax_br.set_title("Highest Long-Horizon Equities (≥1,000 Days)", fontsize=11.5, fontweight="bold", pad=10, loc="left")
    ax_br.grid(True, axis="x", alpha=0.55)
    ax_br.legend(loc="lower right", frameon=True, facecolor=BG_CARD_ALT, edgecolor=BORDER, fontsize=7.8)

    for idx, (_, row) in enumerate(top8.iterrows()):
        ax_br.text(
            row["win_rate_calib"] + 0.8,
            idx,
            f"{row['win_rate_calib']:.1f}%",
            va="center",
            fontsize=8.2,
            color=TEXT_PRIMARY,
            fontweight="bold",
        )

    tp_pct_cal = intra["tie_break_tp_first_prob"] * 100.0
    fig.text(
        0.04,
        0.018,
        (
            f"5-Min Empirical Tie-Break Calibration (N={intra['tie_break_both_hit_days']:,} dual-touch days): "
            f"{tp_pct_cal:.1f}% hit TP before SL  •  Daily-ATR fallback baseline: {bt25['daily_atr_baseline']['all_days_win_calib']:.1f}% calibrated win rate."
        ),
        fontsize=8.3,
        color=TEXT_MUTED,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220, facecolor=BG_CANVAS)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Backtest NewsTrader 25y + 60d and render README graphics.")
    parser.add_argument("--from-json", type=Path, default=None, help="Load existing JSON instead of re-fetching.")
    parser.add_argument("--json-out", type=Path, default=ROOT / "assets" / "backtest_results.json")
    parser.add_argument("--assets-dir", type=Path, default=ROOT / "assets")
    args = parser.parse_args()

    if args.from_json:
        data = json.loads(args.from_json.read_text(encoding="utf-8"))
    else:
        data = run_full_backtest()
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"Saved backtest results to {args.json_out}")

    render_winrate_dashboard(data, args.assets_dir / "winrate_dashboard.png")
    render_25y_timeline(data, args.assets_dir / "backtest_25y_timeline.png")
    print(f"Generated graphics in {args.assets_dir}")


if __name__ == "__main__":
    main()
