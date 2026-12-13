"""Command-line interface for NewsTrader."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta

import click

from newstrader.config import Settings
from newstrader.display import render_alerts, send_macos_notification
from newstrader.pipeline import run_analyze_ticker, run_scan


@click.group()
def main() -> None:
    """NewsTrader: Night-before launch catalyst scanner & leveraged TP/SL optimizer."""


def _apply_common_settings(
    cfg: Settings,
    min_confidence: float | None,
    sp500_only: bool | None,
    tight_tp: bool | None,
    confirm_935: bool | None = None,
    max_atr: float | None = None,
    max_results: int | None = None,
) -> Settings:
    if min_confidence is not None:
        cfg.min_confidence = min_confidence
    if max_results is not None:
        cfg.max_results = max_results
    if sp500_only is not None:
        cfg.sp500_only = sp500_only
    if tight_tp is not None:
        cfg.tight_tp_mode = tight_tp
    if confirm_935 is not None:
        cfg.require_open_confirmation = confirm_935
    if max_atr is not None:
        cfg.max_atr_pct = max_atr
    return cfg


@main.command()
@click.option("--query", "-q", default=None, help="Extra search query or sector to include.")
@click.option("--min-confidence", type=float, default=None, help="Minimum launch confidence (0-1).")
@click.option("--max-results", type=int, default=None, help="Max alerts to display.")
@click.option("--sp500-only/--all-tickers", default=None, help="Restrict scan alerts to S&P 500 constituents.")
@click.option("--tight-tp/--legacy-tp", default=None, help="Use tighter TP + higher leverage scalp grid.")
@click.option("--confirm-935/--blind-open", default=None, help="Require green 9:30-9:35 bar & gap filter before entry.")
@click.option("--max-atr", type=float, default=None, help="Max 14-day ATR%% allowed for alerts (e.g. 0.04 for 4%%).")
@click.option("--json-output", is_flag=True, help="Output structured JSON instead of formatted text.")
@click.option("--notify/--no-notify", default=True, help="Send macOS notification if alerts are found.")
def scan(
    query: str | None,
    min_confidence: float | None,
    max_results: int | None,
    sp500_only: bool | None,
    tight_tp: bool | None,
    confirm_935: bool | None,
    max_atr: float | None,
    json_output: bool,
    notify: bool,
) -> None:
    """Scan social media, blogs, news, PR wires, and the web for tomorrow's launches."""
    cfg = _apply_common_settings(Settings(), min_confidence, sp500_only, tight_tp, confirm_935, max_atr, max_results)

    results, total_items, source_counts = run_scan(settings=cfg, extra_query=query)

    if json_output:
        click.echo(json.dumps([r.model_dump(mode="json") for r in results], indent=2))
    else:
        click.echo(render_alerts(results, total_scanned=total_items, source_counts=source_counts, settings=cfg))

    if notify and cfg.notify_macos and results:
        top = results[0]
        tp_txt = (
            f"TP +{top.trade_setup.tp_points:.2f} / SL -{top.trade_setup.sl_points:.2f} pts"
            if top.trade_setup
            else ""
        )
        send_macos_notification(
            f"NewsTrader Alert: {top.candidate.ticker} Launching Tomorrow",
            f"{top.candidate.product_name} — {tp_txt}",
        )


@main.command()
@click.argument("ticker")
@click.option("--event", "-e", default="", help="Short description of the product/platform launching.")
@click.option("--confirm-935/--blind-open", default=None, help="Require green 9:30-9:35 bar & gap filter before entry.")
@click.option("--tight-tp/--legacy-tp", default=None, help="Use tighter TP + higher leverage scalp grid.")
@click.option("--json-output", is_flag=True, help="Output structured JSON.")
def analyze(ticker: str, event: str, confirm_935: bool | None, tight_tp: bool | None, json_output: bool) -> None:
    """Calculate optimal TP/SL points and gather buzz for a specific stock ticker."""
    cfg = _apply_common_settings(Settings(), None, None, tight_tp, confirm_935)
    res = run_analyze_ticker(ticker_or_company=ticker, event_description=event, settings=cfg)
    if json_output:
        click.echo(json.dumps(res.model_dump(mode="json"), indent=2))
    else:
        click.echo(render_alerts([res], settings=cfg))


@main.command()
@click.option("--time", "alert_time", default=None, help="Daily night-before run time in HH:MM (24h), e.g. 20:00.")
@click.option("--run-now", is_flag=True, help="Run an immediate scan before waiting for the next scheduled time.")
@click.option("--min-confidence", type=float, default=None, help="Minimum launch confidence (0-1).")
@click.option("--sp500-only/--all-tickers", default=None, help="Restrict scan alerts to S&P 500 constituents.")
@click.option("--tight-tp/--legacy-tp", default=None, help="Use tighter TP + higher leverage scalp grid.")
@click.option("--confirm-935/--blind-open", default=None, help="Require green 9:30-9:35 bar & gap filter before entry.")
@click.option("--max-atr", type=float, default=None, help="Max 14-day ATR%% allowed for alerts (e.g. 0.04 for 4%%).")
def watch(
    alert_time: str | None,
    run_now: bool,
    min_confidence: float | None,
    sp500_only: bool | None,
    tight_tp: bool | None,
    confirm_935: bool | None,
    max_atr: float | None,
) -> None:
    """Run continuously and alert every night at the configured time before launches."""
    cfg = _apply_common_settings(Settings(), min_confidence, sp500_only, tight_tp, confirm_935, max_atr)
    target_hhmm = alert_time or cfg.watch_time

    try:
        hour_str, min_str = target_hhmm.split(":")
        target_hour, target_min = int(hour_str), int(min_str)
    except ValueError as exc:
        raise click.BadParameter("Time must be in HH:MM 24-hour format (e.g., 20:00)") from exc

    click.echo(f"NewsTrader Night-Before Watch active. Scheduled daily alert time: {target_hour:02d}:{target_min:02d}")

    def _execute_once() -> None:
        results, total_items, source_counts = run_scan(settings=cfg)
        click.echo(render_alerts(results, total_scanned=total_items, source_counts=source_counts, settings=cfg))
        if cfg.notify_macos and results:
            tickers = ", ".join(r.candidate.ticker for r in results[:4])
            send_macos_notification(
                "NewsTrader Night-Before Launch Alert",
                f"{len(results)} launch setups for tomorrow: {tickers}",
            )

    if run_now:
        _execute_once()

    while True:
        now = datetime.now()
        next_run = now.replace(hour=target_hour, minute=target_min, second=0, microsecond=0)
        if next_run <= now:
            next_run += timedelta(days=1)
        click.echo(f"Sleeping until next night-before scan at {next_run.strftime('%Y-%m-%d %H:%M')}...")
        # Sleep in bounded chunks and re-check wall-clock time so DST shifts don't drift trigger time
        while datetime.now() < next_run:
            remaining = (next_run - datetime.now()).total_seconds()
            if remaining <= 0:
                break
            time.sleep(min(60.0, remaining))
        _execute_once()


if __name__ == "__main__":
    main()
