"""Clean terminal formatting and macOS desktop notifications."""

from __future__ import annotations

import subprocess
from datetime import datetime

from newstrader.config import Settings
from newstrader.models import AlertResult


def send_macos_notification(title: str, message: str) -> None:
    """Trigger a native macOS Notification Center alert (best-effort)."""
    safe_title = title[:120]
    safe_msg = message[:240]
    try:
        subprocess.run(
            [
                "osascript",
                "-e",
                "on run argv",
                "-e",
                "display notification (item 1 of argv) with title (item 2 of argv)",
                "-e",
                "end run",
                safe_msg,
                safe_title,
            ],
            check=False,
            capture_output=True,
            timeout=3,
        )
    except Exception:
        pass


def render_alerts(
    results: list[AlertResult],
    total_scanned: int | None = None,
    source_counts: dict[str, int] | None = None,
    settings: Settings | None = None,
) -> str:
    """Format AlertResult list into a clean, easy-to-read terminal report."""
    cfg = settings or Settings()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M %Z").strip()
    lines: list[str] = []
    lines.append("=" * 72)
    lines.append(f"  NEWSTRADER — NIGHT-BEFORE LAUNCH ALERTS ({now_str})")
    if total_scanned is not None:
        active_sources = sum(1 for v in (source_counts or {}).values() if v > 0)
        lines.append(
            f"  Scanned {total_scanned} unique items across {active_sources} active platform feeds"
        )
    lines.append("=" * 72)

    if not results:
        lines.append("")
        lines.append("  No high-confidence public stock launches detected for tomorrow.")
        lines.append("  Tip: Run `python3 -m newstrader analyze <TICKER> --event \"...\"`")
        lines.append("  to calculate optimal TP/SL points for any specific launch you are watching.")
        lines.append("")
        lines.append("=" * 72)
        return "\n".join(lines)

    for idx, res in enumerate(results, start=1):
        c = res.candidate
        ts = res.trade_setup
        price_str = f" | Current Price: ${ts.reference_price:.2f}" if ts else ""

        lines.append("")
        lines.append(f"[{idx}] STOCK: {c.ticker} — {c.company_name}{price_str}")
        lines.append("-" * 72)
        lines.append(f"  Product / Catalyst : {c.product_name} ({c.launch_window})")
        lines.append(f"  Confidence / Buzz  : {c.confidence * 100:.0f}% confidence | Buzz {c.buzz_score:.1f} | Platforms: {', '.join(c.platforms)}")
        lines.append(f"  Explanation        : {c.explanation}")

        if ts:
            avg_tp_str = f"~{ts.avg_minutes_to_tp:.0f}m" if ts.avg_minutes_to_tp is not None else "n/a"
            lines.append("")
            lines.append("  OPTIMAL TP / STOP LOSS POINTS:")
            lines.append(
                f"    Take Profit (TP) : +{ts.tp_points:.2f} pts  ->  ${ts.tp_price:.2f}  (+{ts.tp_pct:.2f}%)"
            )
            lines.append(
                f"    Stop Loss   (SL) : -{ts.sl_points:.2f} pts  ->  ${ts.sl_price:.2f}  (-{ts.sl_pct:.2f}%)"
            )
            lines.append(
                f"    Metrics          : Win Prob {ts.win_probability:.1f}% | R:R {ts.reward_risk_ratio:.2f}:1 | "
                f"EV {ts.expected_return_pct:+.3f}%/trade | Avg Time-to-TP {avg_tp_str}"
            )
            lines.append(
                f"    Volatility/Lev   : ATR(14) ${ts.atr_14_points:.2f} | Avg Catalyst Pop +${ts.avg_open_pop_points:.2f} | "
                f"Max Suggested Lev {ts.suggested_max_leverage:.1f}x ({ts.sample_days_analyzed}d intraday backtest)"
            )
            lines.append(f"    Execution Note   : {ts.execution_note}")

            lines.append("")
            lines.append("  STRATEGY EXECUTION STEPS:")
            if "High-beta caution:" in ts.execution_note:
                lines.append(
                    f"    [!] High-Beta Guardrail: ATR(14) exceeds limit (${ts.atr_14_points:.2f}); skip leveraged scalp or cap at 1.0x."
                )
            if "9:35 AM Rule:" in ts.execution_note:
                min_g = cfg.min_gap_pct * 100.0
                max_g = cfg.max_gap_pct * 100.0
                lines.append(
                    f"    1. Pre-Open Gap Check  : At 9:29 AM ET, confirm overnight gap from ${ts.reference_price:.2f} is within [{min_g:+.1f}%, {max_g:+.1f}%]; skip big gaps."
                )
                lines.append(
                    "    2. 9:35 AM Confirm     : Wait out 9:30-9:35 AM ET. Enter LONG at 9:35 only if the first 5m candle closes green (skip red opens)."
                )
                lines.append(
                    f"    3. Bracket Order       : Enter up to {ts.suggested_max_leverage:.1f}x lev; set TP +{ts.tp_pct:.2f}% (~+${ts.tp_points:.2f}) & SL -{ts.sl_pct:.2f}% (~-${ts.sl_points:.2f}) from 9:35 fill."
                )
                lines.append(
                    "    4. 2-Hour Time-Stop    : Exit any remaining shares at 11:30 AM ET if neither TP nor SL has hit."
                )
            else:
                lines.append(
                    f"    1. Entry at Open       : Enter LONG near 9:30 AM ET up to {ts.suggested_max_leverage:.1f}x leverage (using limit if gap > SL)."
                )
                lines.append(
                    f"    2. Bracket Order       : Set TP +{ts.tp_pct:.2f}% (~+${ts.tp_points:.2f}) & SL -{ts.sl_pct:.2f}% (~-${ts.sl_points:.2f}) from 9:30 fill."
                )
                lines.append(
                    "    3. 2-Hour Time-Stop    : Exit remaining shares at 11:30 AM ET if neither TP nor SL triggers."
                )
        else:
            lines.append(f"  TP / Stop Loss     : Unavailable ({res.error or 'market data missing'})")

        fav = res.product_favorability
        if fav is not None:
            lines.append("")
            lines.append("  PRODUCT FAVORABILITY (User Determiner — Not Used in Algo):")
            lines.append(
                f"    Overall Score    : {fav.favorability_pct:.1f}%  "
                f"(Public: {fav.public_favorability_pct:.1f}% | Wall St: {fav.wallstreet_favorability_pct:.1f}% | {fav.sample_size} signals)"
            )
            if fav.analyst_consensus:
                lines.append(f"    Wall St Ratings  : {fav.analyst_consensus}")
            lines.append(f"    Public View      : {fav.public_summary}")
            lines.append(f"    Wall St View     : {fav.wallstreet_summary}")
            lines.append(f"    Why This Score   : {fav.explanation}")

        if c.sources:
            lines.append("  Sources:")
            for src in c.sources[:3]:
                lines.append(f"    - [{src.source_name}] {src.title[:80]}")
                lines.append(f"      {src.url}")

        lines.append("=" * 72)

    return "\n".join(lines)
