"""Tests for quantitative intraday TP/SL optimizer."""

from datetime import datetime, timedelta, timezone
import unittest
import numpy as np
import pandas as pd

from newstrader.quant.market_data import MarketSnapshot
from newstrader.quant.optimizer import optimize_tp_sl


def _make_synthetic_snapshot(ref_price: float = 100.0) -> MarketSnapshot:
    """Create 30 trading days of synthetic daily + 5-min bars with an initial opening pop."""
    rng = np.random.default_rng(42)
    base_day = datetime(2026, 11, 1, 14, 30, tzinfo=timezone.utc)

    daily_rows = []
    intraday_rows = []

    for d in range(30):
        day_dt = base_day + timedelta(days=d)
        # Skip weekends simply by shifting
        if day_dt.weekday() >= 5:
            day_dt += timedelta(days=2)

        open_p = ref_price * (1.0 + rng.normal(0.0, 0.003))
        # Simulate opening pop of +1.1% over first 25 minutes, then mean-reverting fade
        cur = open_p
        day_high = open_p
        day_low = open_p
        for bar in range(24):
            ts = day_dt + timedelta(minutes=5 * bar)
            if bar < 5:
                drift = 0.0024  # Initial pop upward
            else:
                drift = -0.0008  # Fade afterward
            ret = drift + rng.normal(0.0, 0.0012)
            bar_open = cur
            bar_close = max(1.0, bar_open * (1.0 + ret))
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
                "timestamp": day_dt,
                "open": open_p,
                "high": day_high,
                "low": day_low,
                "close": cur,
                "volume": 2_000_000.0 if d % 5 != 0 else 3_500_000.0,
            }
        )

    return MarketSnapshot(
        ticker="TEST",
        reference_price=ref_price,
        daily_df=pd.DataFrame(daily_rows),
        intraday_df=pd.DataFrame(intraday_rows),
    )


class TestOptimizer(unittest.TestCase):
    def test_optimizer_finds_positive_ev_pop_scalp(self) -> None:
        snap = _make_synthetic_snapshot(ref_price=120.0)
        rec = optimize_tp_sl(snap, catalyst_confidence=0.8)

        self.assertEqual(rec.ticker, "TEST")
        self.assertGreater(rec.tp_points, 0.0)
        self.assertGreater(rec.sl_points, 0.0)
        self.assertAlmostEqual(rec.tp_price, round(120.0 + rec.tp_points, 2), places=2)
        self.assertAlmostEqual(rec.sl_price, round(120.0 - rec.sl_points, 2), places=2)
        self.assertGreaterEqual(rec.win_probability, 50.0)
        self.assertGreater(rec.expected_return_pct, 0.0)
        self.assertGreaterEqual(rec.suggested_max_leverage, 1.0)

    def test_tight_tp_mode_and_extended_hourly_prior(self) -> None:
        snap = _make_synthetic_snapshot(ref_price=120.0)
        # Add prior hourly bars before the 5m window
        hourly_rows = []
        base_h = datetime(2026, 9, 1, 14, 30, tzinfo=timezone.utc)
        for d in range(25):
            day_dt = base_h + timedelta(days=d)
            for bar in range(2):
                o = 120.0 * (1.0 + 0.002 * bar)
                hourly_rows.append(
                    {
                        "timestamp": day_dt + timedelta(hours=bar),
                        "open": o,
                        "high": o * 1.006,
                        "low": o * 0.998,
                        "close": o * 1.004,
                        "volume": 500_000.0,
                    }
                )
        snap.hourly_df = pd.DataFrame(hourly_rows)

        rec_tight = optimize_tp_sl(snap, catalyst_confidence=0.8, tight_tp_mode=True, use_extended_resources=True)
        rec_legacy = optimize_tp_sl(snap, catalyst_confidence=0.8, tight_tp_mode=False, use_extended_resources=False)

        self.assertGreaterEqual(rec_tight.win_probability, rec_legacy.win_probability - 5.0)
        self.assertLessEqual(rec_tight.tp_pct, rec_legacy.tp_pct + 0.5)
        self.assertGreaterEqual(rec_tight.suggested_max_leverage, 1.0)

    def test_naive_timestamps_and_hourly_bar_minutes(self) -> None:
        snap = _make_synthetic_snapshot(ref_price=100.0)
        # Strip timezones to verify naive timestamp handling
        snap.daily_df["timestamp"] = pd.to_datetime(snap.daily_df["timestamp"]).dt.tz_localize(None)
        snap.intraday_df = pd.DataFrame()

        hourly_rows = []
        base_h = datetime(2026, 9, 1, 14, 30)  # naive
        for d in range(15):
            day_dt = base_h + timedelta(days=d)
            for bar in range(2):
                o = 100.0
                hourly_rows.append(
                    {
                        "timestamp": day_dt + timedelta(hours=bar),
                        "open": o,
                        "high": o * 1.012,
                        "low": o * 0.997,
                        "close": o * 1.008,
                        "volume": 500_000.0,
                    }
                )
        snap.hourly_df = pd.DataFrame(hourly_rows)

        rec = optimize_tp_sl(snap, catalyst_confidence=0.8, tight_tp_mode=True, use_extended_resources=True)
        self.assertIsNotNone(rec.avg_minutes_to_tp)
        assert rec.avg_minutes_to_tp is not None
        self.assertGreaterEqual(rec.avg_minutes_to_tp, 60.0)

    def test_high_beta_atr_limit_throttles_leverage_to_1x(self) -> None:
        snap = _make_synthetic_snapshot(ref_price=100.0)
        # Inflate daily high/low range to simulate > 5% ATR stock
        snap.daily_df["high"] = snap.daily_df["open"] * 1.04
        snap.daily_df["low"] = snap.daily_df["open"] * 0.96
        rec = optimize_tp_sl(snap, catalyst_confidence=0.8, max_atr_pct=0.040)
        self.assertEqual(rec.suggested_max_leverage, 1.0)
        self.assertIn("High-beta caution", rec.execution_note)

    def test_open_confirmation_skips_red_first_bars_and_huge_gaps(self) -> None:
        snap = _make_synthetic_snapshot(ref_price=100.0)
        # Force every 5m bar to close red -> 0 sessions pass 9:35 green-bar confirmation
        snap.intraday_df["close"] = snap.intraday_df["open"] * 0.99
        rec = optimize_tp_sl(snap, require_open_confirmation=True, use_extended_resources=False)
        self.assertEqual(rec.sample_days_analyzed, 0)
        self.assertIn("9:35 AM Rule", rec.execution_note)
        self.assertEqual(rec.suggested_max_leverage, 1.0)
        self.assertEqual(rec.win_probability, 50.0)
        self.assertEqual(rec.expected_return_pct, 0.0)
        self.assertIn("Insufficient sample", rec.execution_note)

        # Even with green bars, an impossible gap ceiling skips all sessions
        snap_green = _make_synthetic_snapshot(ref_price=100.0)
        snap_green.intraday_df["close"] = snap_green.intraday_df["open"] * 1.01
        rec_gap = optimize_tp_sl(
            snap_green,
            require_open_confirmation=True,
            use_extended_resources=False,
            min_gap_pct=0.50,
            max_gap_pct=0.60,
        )
        self.assertEqual(rec_gap.sample_days_analyzed, 0)


if __name__ == "__main__":
    unittest.main()
