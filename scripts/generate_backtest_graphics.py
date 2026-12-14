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
    simulate_portfolio_monte_carlo,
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
PURPLE = "#bc8cff"
RED = "#f85149"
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


def _draw_panel_box(
    fig: plt.Figure,
    x: float,
    y: float,
    w: float,
    h: float,
    accent: str,
    facecolor: str = BG_CARD,
    edgecolor: str = BORDER,
    linestyle: str = "-",
) -> None:
    rect = patches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.008,rounding_size=0.015",
        transform=fig.transFigure,
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=1.3,
        linestyle=linestyle,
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


def _draw_flow_arrow(fig: plt.Figure, x0: float, x1: float, y: float, color: str = CYAN) -> None:
    arrow = patches.FancyArrowPatch(
        (x0, y),
        (x1, y),
        transform=fig.transFigure,
        arrowstyle="-|>,head_length=6,head_width=4",
        color=color,
        linewidth=2.0,
        alpha=0.85,
    )
    fig.add_artist(arrow)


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
    _draw_panel_box(fig, x, y, w, h, accent=accent)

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


def render_how_it_works(out_path: Path) -> None:
    """Render an end-to-end visual architecture explainer for NewsTrader v3."""
    _setup_style()
    fig = plt.figure(figsize=(14.5, 7.6), dpi=220)

    fig.text(
        0.04,
        0.935,
        "NewsTrader v3  |  End-to-End Architecture",
        fontsize=20,
        fontweight="bold",
        color=TEXT_PRIMARY,
    )
    fig.text(
        0.04,
        0.895,
        "Free public catalyst discovery  →  Volatility-calibrated TP/SL optimizer  →  Decoupled user sentiment score",
        fontsize=10.8,
        color=TEXT_MUTED,
    )

    stages = [
        (
            CYAN,
            "1. NIGHT-BEFORE SCAN",
            "Multi-Platform Collector",
            [
                "13 tech & PR RSS feeds + SEC 8-K",
                "10 subreddits + Hacker News API",
                "Bluesky, X & DuckDuckGo search",
                "Google News tomorrow queries",
                "Friday / Sat → Monday shift",
            ],
        ),
        (
            AMBER,
            "2. RESOLVE & FILTER",
            "Entity & Universe Gate",
            [
                "503 S&P 500 tickers by default",
                "Disambiguated product aliases",
                "Cashtag & Yahoo symbol lookup",
                "Filters ATR ≥ 4.0% pre-truncation",
                "Errors never eat max_results",
            ],
        ),
        (
            GREEN,
            "3. QUANT TP / SL GRID",
            "Tight-TP Scalp Optimizer",
            [
                "5y daily + 2y 1h prior (0.02×)",
                "60d 5m opening 2-hour window",
                "Gap filter: [-1.0%, +1.5%]",
                "9:35 AM green-bar confirmation",
                "Re-eval EV after catalyst boost",
            ],
        ),
        (
            PURPLE,
            "4. CHECKLIST & WATCH",
            "Terminal & Daemon",
            [
                "Active (≥52% WP): up to 12.0× lev",
                "Caution (<8d / low EV): 1.0×–2.5×",
                "Fill-relative TP / SL brackets",
                "11:30 AM ET hard time-stop",
                "DST-safe watch + macOS alerts",
            ],
        ),
    ]

    w = 0.205
    h = 0.505
    y0 = 0.325
    gap = 0.033
    x_start = 0.04

    for idx, (accent, title, subtitle, bullets) in enumerate(stages):
        x = x_start + idx * (w + gap)
        _draw_panel_box(fig, x, y0, w, h, accent=accent)
        fig.text(x + 0.013, y0 + h - 0.050, title, fontsize=10.8, fontweight="bold", color=accent)
        fig.text(x + 0.013, y0 + h - 0.082, subtitle, fontsize=9.2, color=TEXT_MUTED)
        for b_idx, line in enumerate(bullets):
            by = y0 + h - 0.145 - b_idx * 0.068
            fig.text(x + 0.013, by, "•", fontsize=11, fontweight="bold", color=accent)
            fig.text(x + 0.025, by, line, fontsize=9.1, color=TEXT_PRIMARY)
        if idx < len(stages) - 1:
            _draw_flow_arrow(fig, x + w + 0.011, x + w + gap - 0.008, y0 + h * 0.50, color=accent)

    bx, by, bw, bh = 0.04, 0.085, 0.92, 0.185
    _draw_panel_box(fig, bx, by, bw, bh, accent=PURPLE, facecolor=BG_CARD_ALT, edgecolor=PURPLE, linestyle="--")
    fig.text(
        bx + 0.016,
        by + bh - 0.045,
        "DECOUPLED USER-ONLY DETERMINER: PRODUCT FAVORABILITY % (0%–100%)",
        fontsize=11,
        fontweight="bold",
        color=PURPLE,
    )
    badge = patches.FancyBboxPatch(
        (0.735, by + bh - 0.058),
        0.205,
        0.036,
        boxstyle="round,pad=0.004,rounding_size=0.008",
        transform=fig.transFigure,
        facecolor="#2b1f3a",
        edgecolor=PURPLE,
        linewidth=1.0,
    )
    fig.add_artist(badge)
    fig.text(0.837, by + bh - 0.040, "NEVER FED INTO ALGO", fontsize=8.8, fontweight="bold", color=TEXT_PRIMARY, ha="center", va="center")

    fig.text(
        bx + 0.016,
        by + 0.078,
        "Public View (50% weight): Product-specific reviews & comments from Reddit, Hacker News, Bluesky, and web search (negation-aware).",
        fontsize=9.5,
        color=TEXT_PRIMARY,
    )
    fig.text(
        bx + 0.016,
        by + 0.034,
        "Wall Street View (50% weight): Yahoo Finance analyst ratings & price-target upside + analyst press + optional Gemini 4 Hydrogen summary.",
        fontsize=9.5,
        color=TEXT_PRIMARY,
    )

    fig.text(
        0.04,
        0.028,
        "No API keys required out of the box  •  Optional GEMINI_API_KEY enables Gemini 4 Hydrogen launch & favorability summaries.",
        fontsize=9,
        color=TEXT_MUTED,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220, facecolor=BG_CANVAS)
    plt.close(fig)


def render_trading_playbook(out_path: Path) -> None:
    """Render the visual 9:29 AM - 11:30 AM ET intraday execution playbook."""
    _setup_style()
    fig = plt.figure(figsize=(14.5, 8.2), dpi=220)

    fig.text(
        0.04,
        0.940,
        "NewsTrader v3  |  Next-Morning Execution Playbook (ET)",
        fontsize=20,
        fontweight="bold",
        color=TEXT_PRIMARY,
    )
    fig.text(
        0.04,
        0.903,
        "Skip exhaustion gaps & red opens, enter only confirmed opening pops, and cut risk by 11:30 AM ET",
        fontsize=10.8,
        color=TEXT_MUTED,
    )

    steps = [
        (
            CYAN,
            "STEP 1 • 9:29 AM ET",
            "Pre-Open Gap Check",
            "[-1.0%, +1.5%]",
            "PASS: Modest overnight gap\nwithin [-1.0%, +1.5%]",
            "SKIP: >+1.5% exhaustion pop\n(>+3% drops to 36.2% WP)",
        ),
        (
            GREEN,
            "STEP 2 • 9:30–9:35 AM",
            "First 5m Candle Rule",
            "GREEN BAR",
            "ENTER: 9:35 close ≥ 9:30 open\nConfirms buyer momentum",
            "SKIP: Red first 5m candle\n(historically only 21.4% WP)",
        ),
        (
            AMBER,
            "STEP 3 • 9:35 AM FILL",
            "Fill-Relative Bracket",
            "+TP% / -SL%",
            "BRACKET: Anchor +TP% & -SL%\nto actual 9:35 entry price",
            "COST: Deducts 0.04% slippage\nRe-checked after TP boost",
        ),
        (
            PURPLE,
            "STEP 4 • 11:30 AM ET",
            "2-Hour Hard Time-Stop",
            "11:30 EXIT",
            "EXIT: Close remaining shares\nat 11:30 AM if neither hit",
            "GOAL: Capture opening pop\nand avoid afternoon drift",
        ),
    ]

    w = 0.205
    h = 0.435
    y0 = 0.415
    gap = 0.033
    x_start = 0.04

    for idx, (accent, time_lbl, title, hero, pass_txt, guard_txt) in enumerate(steps):
        x = x_start + idx * (w + gap)
        _draw_panel_box(fig, x, y0, w, h, accent=accent)
        fig.text(x + 0.013, y0 + h - 0.042, time_lbl, fontsize=9.6, fontweight="bold", color=accent)
        fig.text(x + 0.013, y0 + h - 0.075, title, fontsize=11.0, fontweight="bold", color=TEXT_PRIMARY)
        fig.text(x + 0.013, y0 + h - 0.145, hero, fontsize=17.5, fontweight="bold", color=accent)

        pass_box = patches.FancyBboxPatch(
            (x + 0.013, y0 + 0.138),
            w - 0.026,
            0.095,
            boxstyle="round,pad=0.005,rounding_size=0.008",
            transform=fig.transFigure,
            facecolor="#13251b",
            edgecolor=GREEN,
            linewidth=0.9,
        )
        fig.add_artist(pass_box)
        fig.text(x + 0.020, y0 + 0.185, pass_txt, fontsize=8.7, color=TEXT_PRIMARY, va="center")

        guard_bg = "#2b1619" if idx < 2 else BG_CARD_ALT
        guard_ec = RED if idx < 2 else BORDER
        guard_box = patches.FancyBboxPatch(
            (x + 0.013, y0 + 0.022),
            w - 0.026,
            0.095,
            boxstyle="round,pad=0.005,rounding_size=0.008",
            transform=fig.transFigure,
            facecolor=guard_bg,
            edgecolor=guard_ec,
            linewidth=0.9,
        )
        fig.add_artist(guard_box)
        fig.text(x + 0.020, y0 + 0.069, guard_txt, fontsize=8.7, color=TEXT_PRIMARY, va="center")

        if idx < len(steps) - 1:
            _draw_flow_arrow(fig, x + w + 0.011, x + w + gap - 0.008, y0 + h * 0.56, color=accent)

    tiers = [
        (
            GREEN,
            "ACTIVE SIGNAL  (up to 12.0× Lev)",
            [
                "Win Prob ≥ 52.0% AND EV > +0.02%",
                "≥ 8 qualifying intraday sessions",
                "ATR(14) < 4.0%  (60.0% OOS WP)",
            ],
        ),
        (
            CYAN,
            "CAUTION SETUP  (1.0×–2.5× Cap)",
            [
                "Win Prob < 52.0% or EV ≤ +0.02%",
                "Or < 8 sessions (ATR fallback = 1.0×)",
                "Wait for strength above open",
            ],
        ),
        (
            RED,
            "HIGH-BETA GUARDRAIL  (ATR ≥ 4.0%)",
            [
                "Filtered out on scan & watch by default",
                "Capped at 1.0× on analyze <TICKER>",
                "Still prints Steps 1–4 for 1.0× discipline",
            ],
        ),
    ]

    tw = 0.292
    th = 0.270
    ty = 0.085
    tgap = 0.022
    for idx, (accent, heading, lines) in enumerate(tiers):
        tx = 0.04 + idx * (tw + tgap)
        _draw_panel_box(fig, tx, ty, tw, th, accent=accent, facecolor=BG_CARD_ALT)
        fig.text(tx + 0.015, ty + th - 0.045, heading, fontsize=10.5, fontweight="bold", color=accent)
        for l_idx, txt in enumerate(lines):
            ly = ty + th - 0.105 - l_idx * 0.056
            fig.text(tx + 0.015, ly, "•", fontsize=11, fontweight="bold", color=accent)
            fig.text(tx + 0.029, ly, txt, fontsize=9.1, color=TEXT_PRIMARY)

    fig.text(
        0.04,
        0.025,
        "Override defaults anytime via CLI (--all-tickers, --blind-open, --legacy-tp, --max-atr) or .env configuration.",
        fontsize=9,
        color=TEXT_MUTED,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220, facecolor=BG_CANVAS)
    plt.close(fig)


def render_portfolio_monte_carlo(data: dict, out_path: Path) -> None:
    """Render a portfolio & 10,000-path Monte Carlo simulation built from v3 OOS backtest trades."""
    _setup_style()
    sp = data.get("sp500_v3_60d", data["current_intraday_60d"])
    oos_act = sp["oos_walk_forward"]["active"]
    oos_all = sp["oos_walk_forward"]["all"]

    act_rets = oos_act.get("returns_pct") or []
    act_levs = oos_act.get("leverages") or []
    if not act_rets:
        raise ValueError("Missing OOS trade returns in JSON; re-run without --from-json to populate.")

    all_rets = oos_all.get("returns_pct") or act_rets
    all_levs = oos_all.get("leverages") or act_levs

    n_trades = 100
    n_paths = 10_000
    start_cap = 10_000.0
    mc_half = simulate_portfolio_monte_carlo(
        act_rets, act_levs, initial_capital=start_cap, n_trades=n_trades, n_paths=n_paths, leverage_scale=0.5
    )
    mc_full = simulate_portfolio_monte_carlo(
        act_rets, act_levs, initial_capital=start_cap, n_trades=n_trades, n_paths=n_paths, leverage_scale=1.0
    )
    mc_1x = simulate_portfolio_monte_carlo(
        act_rets, act_levs, initial_capital=start_cap, n_trades=n_trades, n_paths=n_paths, fixed_leverage=1.0
    )
    mc_all = simulate_portfolio_monte_carlo(
        all_rets, all_levs, initial_capital=start_cap, n_trades=n_trades, n_paths=n_paths, leverage_scale=0.5
    )

    fig = plt.figure(figsize=(14.5, 8.8), dpi=220)

    fig.text(
        0.04,
        0.945,
        f"NewsTrader v3  |  Portfolio & Monte Carlo Simulation ({n_paths:,} Paths)",
        fontsize=20,
        fontweight="bold",
        color=TEXT_PRIMARY,
    )
    fig.text(
        0.04,
        0.910,
        (
            f"Bootstrapped from {oos_act['n']} unseen S&P 500 v3 Active OOS trades "
            f"({oos_act['hit_tp_win_rate']:.1f}% WP, +{oos_act['mean_net_ret_pct']:.3f}% avg EV)  •  "
            f"${start_cap:,.0f} start over {n_trades} trades"
        ),
        fontsize=10.6,
        color=TEXT_MUTED,
    )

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
        f"HALF-KELLY ({mc_half['avg_leverage']:.1f}× AVG LEV) MEDIAN",
        f"${mc_half['terminal_p50']:,.0f}",
        (
            f"+{(mc_half['terminal_p50'] / start_cap - 1) * 100:.0f}%  •  "
            f"{mc_half['prob_profit_pct']:.1f}% profitable  •  {mc_half['median_max_drawdown_pct']:.1f}% med DD"
        ),
        GREEN,
    )
    _draw_kpi_card(
        fig,
        x0 + (card_w + gap),
        card_y,
        card_w,
        card_h,
        f"MAX SUGGESTED ({mc_full['avg_leverage']:.1f}× LEV) MEDIAN",
        f"${mc_full['terminal_p50']:,.0f}",
        (
            f"+{(mc_full['terminal_p50'] / start_cap - 1) * 100:.0f}%  •  "
            f"{mc_full['prob_profit_pct']:.1f}% profitable  •  {mc_full['median_max_drawdown_pct']:.1f}% med DD"
        ),
        AMBER,
    )
    _draw_kpi_card(
        fig,
        x0 + 2 * (card_w + gap),
        card_y,
        card_w,
        card_h,
        "UNLEVERED (1.0×) MEDIAN",
        f"${mc_1x['terminal_p50']:,.0f}",
        (
            f"+{(mc_1x['terminal_p50'] / start_cap - 1) * 100:.1f}%  •  "
            f"{mc_1x['prob_profit_pct']:.1f}% profitable  •  {mc_1x['median_max_drawdown_pct']:.1f}% med DD"
        ),
        CYAN,
    )

    # Left Main Panel: Monte Carlo Equity Fan
    ax_fan = fig.add_axes([0.065, 0.105, 0.495, 0.555])
    xs = np.arange(n_trades + 1)

    for path in mc_half["sample_paths"]:
        ax_fan.plot(xs, path, color=GREEN, alpha=0.11, linewidth=0.8)

    ax_fan.fill_between(
        xs, mc_half["p5_curve"], mc_half["p95_curve"], color=GREEN, alpha=0.13, label="Half-Kelly 5th–95th Pct"
    )
    ax_fan.fill_between(
        xs, mc_half["p25_curve"], mc_half["p75_curve"], color=GREEN, alpha=0.25, label="Half-Kelly 25th–75th Pct"
    )
    ax_fan.plot(xs, mc_half["p50_curve"], color=GREEN, linewidth=2.8, label=f"Half-Kelly Median (${mc_half['terminal_p50']:,.0f})")
    ax_fan.plot(
        xs,
        mc_full["p50_curve"],
        color=AMBER,
        linewidth=2.1,
        linestyle="--",
        label=f"Max Lev 12.0× Median (${mc_full['terminal_p50']:,.0f})",
    )
    ax_fan.plot(
        xs,
        mc_1x["p50_curve"],
        color=CYAN,
        linewidth=2.0,
        linestyle="--",
        label=f"Unlevered 1.0× Median (${mc_1x['terminal_p50']:,.0f})",
    )
    ax_fan.axhline(start_cap, color=TEXT_MUTED, linestyle=":", linewidth=1.2, alpha=0.85)
    ax_fan.text(98, start_cap * 0.87, "$10k Start", fontsize=8.8, color=TEXT_MUTED, ha="right")

    ymax = max(float(mc_half["p95_curve"].max()), float(mc_full["p50_curve"].max())) * 1.12
    ax_fan.set_xlim(0, n_trades)
    ax_fan.set_ylim(min(start_cap * 0.72, float(mc_half["p5_curve"].min()) * 0.72), ymax)
    ax_fan.yaxis.set_major_formatter(lambda v, _: f"${v / 1000:.0f}k")
    ax_fan.set_xlabel("Executed Active Signal Trades", fontsize=10.5)
    ax_fan.set_ylabel("Portfolio Equity ($)", fontsize=10.5)
    ax_fan.set_title("Monte Carlo Equity Paths ($10,000 Starting Capital)", fontsize=13.2, fontweight="bold", pad=12, loc="left")
    ax_fan.grid(True, alpha=0.55)
    ax_fan.spines["top"].set_visible(False)
    ax_fan.spines["right"].set_visible(False)
    ax_fan.legend(loc="upper left", frameon=True, facecolor=BG_CARD_ALT, edgecolor=BORDER, fontsize=8.8)

    # Top Right Panel: Terminal Wealth Distribution (Half-Kelly 6.0x)
    ax_hist = fig.add_axes([0.625, 0.420, 0.340, 0.240])
    term = mc_half["terminal_values"]
    cap_99 = float(np.percentile(term, 98.5))
    clipped = term[term <= cap_99]
    ax_hist.hist(clipped, bins=32, color=GREEN, alpha=0.80, edgecolor=BG_CANVAS, linewidth=0.6)
    ax_hist.axvline(start_cap, color=RED, linestyle="--", linewidth=1.4, label=f"$10k Break-Even")
    ax_hist.axvline(mc_half["terminal_p50"], color=TEXT_PRIMARY, linestyle="-", linewidth=1.8, label=f"Median ${mc_half['terminal_p50']:,.0f}")
    ax_hist.xaxis.set_major_formatter(lambda v, _: f"${v / 1000:.0f}k")
    ax_hist.set_ylabel("Paths", fontsize=9.5)
    ax_hist.set_title("Ending Value Distribution (Half-Kelly 6.0×)", fontsize=11.5, fontweight="bold", pad=10, loc="left")
    ax_hist.grid(True, axis="y", alpha=0.50)
    ax_hist.spines["top"].set_visible(False)
    ax_hist.spines["right"].set_visible(False)
    ax_hist.legend(loc="upper right", frameon=True, facecolor=BG_CARD_ALT, edgecolor=BORDER, fontsize=8.4)

    # Bottom Right Panel: Strategy Mode Comparison (Median Ending Equity)
    ax_cmp = fig.add_axes([0.695, 0.105, 0.270, 0.225])
    modes = [
        ("Active Max (12×)", mc_full, AMBER),
        ("Active Half (6×)", mc_half, GREEN),
        ("Active 1.0×", mc_1x, CYAN),
        ("All S&P (No Gate)", mc_all, SLATE),
    ]
    y_pos = np.arange(len(modes))[::-1]
    med_vals = [m["terminal_p50"] for _, m, _ in modes]
    bar_cols = [col for _, _, col in modes]
    ax_cmp.barh(y_pos, med_vals, height=0.56, color=bar_cols, alpha=0.90, edgecolor=BG_CANVAS)
    ax_cmp.axvline(start_cap, color=TEXT_MUTED, linestyle=":", linewidth=1.1)
    ax_cmp.set_yticks(y_pos)
    ax_cmp.set_yticklabels([lbl for lbl, _, _ in modes], fontsize=9.2, fontweight="bold", color=TEXT_PRIMARY)
    ax_cmp.set_xlim(0, max(med_vals) * 1.62)
    ax_cmp.xaxis.set_major_formatter(lambda v, _: f"${v / 1000:.0f}k")
    ax_cmp.set_xlabel("Median Ending Equity", fontsize=9.5)
    ax_cmp.set_title("Gate & Leverage Impact (100 Trades)", fontsize=11.5, fontweight="bold", pad=10, loc="left")
    ax_cmp.grid(True, axis="x", alpha=0.50)
    ax_cmp.spines["top"].set_visible(False)
    ax_cmp.spines["right"].set_visible(False)

    for yi, (_, m, _) in zip(y_pos, modes):
        ax_cmp.text(
            m["terminal_p50"] + max(med_vals) * 0.025,
            yi,
            f"${m['terminal_p50']:,.0f} ({m['prob_profit_pct']:.0f}% win)",
            va="center",
            fontsize=8.4,
            fontweight="bold",
            color=TEXT_PRIMARY,
        )

    fig.text(
        0.04,
        0.025,
        (
            "Empirical bootstrap (seed=42) sampling with replacement from unseen OOS days (0.04% slippage included)  •  "
            "Past simulated performance does not guarantee future returns."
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
    render_how_it_works(args.assets_dir / "how_newstrader_works.png")
    render_trading_playbook(args.assets_dir / "trading_playbook.png")
    render_portfolio_monte_carlo(data, args.assets_dir / "portfolio_monte_carlo.png")
    print(f"Generated graphics in {args.assets_dir}")


if __name__ == "__main__":
    main()
