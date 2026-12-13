"""Clean terminal formatting and macOS desktop notifications."""

from __future__ import annotations

import subprocess
from datetime import datetime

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
) -> str:
    """Format AlertResult list into a clean, easy-to-read terminal report."""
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
        else:
            lines.append(f"  TP / Stop Loss     : Unavailable ({res.error or 'market data missing'})")

        if c.sources:
            lines.append("  Sources:")
            for src in c.sources[:3]:
                lines.append(f"    - [{src.source_name}] {src.title[:80]}")
                lines.append(f"      {src.url}")

        lines.append("=" * 72)

    return "\n".join(lines)
