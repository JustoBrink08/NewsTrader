"""Tests for the 25-year walk-forward and 60-day intraday backtester."""

from datetime import datetime, timedelta, timezone
import unittest

import numpy as np
import pandas as pd

from newstrader.quant.backtest import (
    backtest_25y_daily_walk_forward,
    evaluate_current_intraday,
    get_universe_tickers,
    simulate_portfolio_monte_carlo,
)
from newstrader.quant.market_data import MarketSnapshot


def _make_weekday_intraday_snapshot(days: int = 36, ref_price: float = 120.0) -> MarketSnapshot:
    """Create `days` distinct trading days of synthetic daily + 5-min bars with an opening pop."""
    rng = np.random.default_rng(42)
    cur_dt = datetime(2026, 10, 1, 14, 30, tzinfo=timezone.utc)
    daily_rows = []
    intraday_rows = []

    while len(daily_rows) < days:
        if cur_dt.weekday() < 5:
            open_p = ref_price * (1.0 + rng.normal(0.0, 0.003))
            cur = open_p
            day_high, day_low = open_p, open_p
            for bar in range(24):
                ts = cur_dt + timedelta(minutes=5 * bar)
                drift = 0.0024 if bar < 5 else -0.0008
                bar_open = cur
                bar_close = max(1.0, bar_open * (1.0 + drift + rng.normal(0.0, 0.0012)))
                bar_high = max(bar_open, bar_close) * 1.0015
                bar_low = min(bar_open, bar_close) * 0.9988
                day_high = max(day_high, bar_high)
                day_low = min(day_low, bar_low)
                intraday_rows.append(
                    {
                        "timestamp": ts,
                        "open": bar_open,
                        "high": bar_high,
                        "low": bar_low,
                        "close": bar_close,
                        "volume": 100_000.0,
                    }
                )
                cur = bar_close
            daily_rows.append(
                {
                    "timestamp": cur_dt,
                    "open": open_p,
                    "high": day_high,
                    "low": day_low,
                    "close": cur,
                    "volume": 2_000_000.0 if len(daily_rows) % 5 != 0 else 3_500_000.0,
                }
            )
        cur_dt += timedelta(days=1)

    return MarketSnapshot(
        ticker="TEST",
        reference_price=ref_price,
        daily_df=pd.DataFrame(daily_rows),
        intraday_df=pd.DataFrame(intraday_rows),
    )


def _make_synthetic_daily_history(days: int = 400, seed: int = 7) -> pd.DataFrame:
    """Build synthetic daily OHLCV history with regular opening pops."""
    rng = np.random.default_rng(seed)
    base_dt = datetime(2020, 1, 2, 14, 30, tzinfo=timezone.utc)
    rows = []
    price = 100.0
    for d in range(days):
        dt = base_dt + timedelta(days=d)
        open_p = price * (1.0 + rng.normal(0.0, 0.004))
        pop = abs(rng.normal(0.012, 0.004))
        dip = abs(rng.normal(0.004, 0.002))
        high_p = open_p * (1.0 + pop)
        low_p = open_p * (1.0 - dip)
        close_p = max(1.0, open_p * (1.0 + rng.normal(0.001, 0.006)))
        rows.append(
            {
                "timestamp": dt,
                "open": open_p,
                "high": max(high_p, open_p, close_p),
                "low": min(low_p, open_p, close_p),
                "close": close_p,
                "volume": 2_000_000.0 if d % 7 != 0 else 4_000_000.0,
            }
        )
        price = close_p
    return pd.DataFrame(rows)


class TestBacktest(unittest.TestCase):
    def test_universe_tickers_nonempty_and_unique(self) -> None:
        tickers = get_universe_tickers()
        self.assertGreater(len(tickers), 50)
        self.assertEqual(len(tickers), len(set(tickers)))
        self.assertIn("AAPL", tickers)

    def test_evaluate_current_intraday_returns_metrics(self) -> None:
        snap = _make_weekday_intraday_snapshot(days=36, ref_price=120.0)
        summary = evaluate_current_intraday({"TEST": snap})

        self.assertEqual(summary["tickers_evaluated"], 1)
        self.assertGreater(summary["universe_mean_win_prob"], 45.0)
        self.assertIn("oos_walk_forward", summary)
        self.assertGreater(summary["oos_walk_forward"]["all"]["n"], 0)
        self.assertEqual(
            len(summary["oos_walk_forward"]["all"]["returns_pct"]),
            summary["oos_walk_forward"]["all"]["n"],
        )
        self.assertEqual(
            len(summary["oos_walk_forward"]["all"]["leverages"]),
            summary["oos_walk_forward"]["all"]["n"],
        )

    def test_simulate_portfolio_monte_carlo_outputs(self) -> None:
        mc = simulate_portfolio_monte_carlo(
            returns_pct=[0.7, -0.6, 0.8, 0.6, -0.5],
            leverages=[12.0, 12.0, 12.0, 12.0, 12.0],
            initial_capital=10_000.0,
            n_trades=50,
            n_paths=500,
            leverage_scale=0.5,
        )
        self.assertEqual(mc["avg_leverage"], 6.0)
        self.assertEqual(len(mc["p50_curve"]), 51)
        self.assertLessEqual(mc["terminal_p5"], mc["terminal_p50"])
        self.assertLessEqual(mc["terminal_p50"], mc["terminal_p95"])
        self.assertGreater(mc["prob_profit_pct"], 50.0)
        self.assertLess(mc["median_max_drawdown_pct"], 0.0)

    def test_backtest_25y_daily_walk_forward_structure(self) -> None:
        daily_df = _make_synthetic_daily_history(days=360)
        result = backtest_25y_daily_walk_forward(
            {"TEST": daily_df},
            tp_first_prob=0.52,
            warmup_days=252,
            train_window=60,
            rebalance_days=20,
        )

        self.assertEqual(result["tickers_tested"], 1)
        self.assertGreater(result["total_trade_days"], 80)
        self.assertIn("all_days", result["regimes"])
        self.assertGreater(result["regimes"]["all_days"]["win_calib"], 0.0)
        self.assertGreaterEqual(len(result["annual"]), 1)
        self.assertEqual(len(result["per_ticker"]), 1)

    def test_evaluate_current_intraday_handles_all_filtered_or_empty(self) -> None:
        empty_res = evaluate_current_intraday({})
        self.assertEqual(empty_res["tickers_evaluated"], 0)
        self.assertEqual(empty_res["active_signal_count"], 0)

        snap = _make_weekday_intraday_snapshot(days=26, ref_price=100.0)
        snap.daily_df["high"] = snap.daily_df["open"] * 1.05
        snap.daily_df["low"] = snap.daily_df["open"] * 0.95
        filtered_res = evaluate_current_intraday({"HIGHVOL": snap}, max_atr_pct=0.04)
        self.assertEqual(filtered_res["tickers_evaluated"], 0)
        self.assertEqual(filtered_res["skipped_high_beta"], 1)


if __name__ == "__main__":
    unittest.main()
