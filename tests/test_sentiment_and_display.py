"""Tests for decoupled product favorability scoring and strategy step display."""

import unittest
from unittest.mock import patch

from newstrader.analyzer.sentiment import _AnalystSnapshot, analyze_product_favorability
from newstrader.display import render_alerts
from newstrader.models import AlertResult, LaunchCandidate, RawItem
from newstrader.quant.optimizer import optimize_tp_sl
from tests.test_optimizer import _make_synthetic_snapshot


class TestSentimentAndDisplay(unittest.TestCase):
    def test_favorability_combines_public_and_wallstreet_perspectives(self) -> None:
        pub_items = [
            RawItem(
                title="Amazing breakthrough product, users love the fast design",
                snippet="Impressive and solid upgrade.",
                url="https://reddit.com/r/tech/1",
                source_name="Reddit r/tech",
                platform="social",
                engagement=120,
            )
        ]
        ws_items = [
            RawItem(
                title="Analyst upgrades stock to Buy and raises price target",
                snippet="Strong bullish catalyst ahead.",
                url="https://news.example.com/ws1",
                source_name="Google News",
                platform="article",
            )
        ]
        analyst = _AnalystSnapshot(
            summary_label="Buy — 20 Buy / 5 Hold / 1 Sell — Avg Target $220.00, +15.0% vs spot",
            score_pct=82.0,
            analyst_count=26,
            upside_pct=15.0,
        )

        with patch(
            "newstrader.analyzer.sentiment._gather_sentiment_evidence",
            return_value=(pub_items, ws_items, analyst),
        ):
            fav = analyze_product_favorability(
                ticker="AAPL",
                company_name="Apple Inc.",
                product_name="New Mac",
                gemini_api_key=None,
            )

        self.assertGreater(fav.public_favorability_pct, 65.0)
        self.assertGreater(fav.wallstreet_favorability_pct, 75.0)
        self.assertGreater(fav.favorability_pct, 70.0)
        self.assertIn("20 Buy / 5 Hold / 1 Sell", fav.analyst_consensus)
        self.assertIn("Overall favorability", fav.explanation)

    def test_display_prints_strategy_steps_and_favorability_without_changing_tp_sl(self) -> None:
        snap = _make_synthetic_snapshot(ref_price=120.0)
        rec = optimize_tp_sl(snap, catalyst_confidence=0.8)

        bearish_pub = [
            RawItem(
                title="Awful buggy disaster, worst product launch flop",
                snippet="Disappointing and overpriced.",
                url="https://reddit.com/r/tech/2",
                source_name="Reddit r/tech",
                platform="social",
                engagement=90,
            )
        ]
        with patch(
            "newstrader.analyzer.sentiment._gather_sentiment_evidence",
            return_value=(bearish_pub, [], _AnalystSnapshot("", None, 0, None)),
        ):
            fav = analyze_product_favorability("TEST", "Test Corp", "Widget X")

        cand = LaunchCandidate(
            ticker="TEST",
            company_name="Test Corp",
            product_name="Widget X",
            explanation="Widget X launches tomorrow.",
            launch_window="Tomorrow",
            confidence=0.8,
            buzz_score=4.5,
            platforms=["social"],
        )
        rendered = render_alerts([AlertResult(candidate=cand, trade_setup=rec, product_favorability=fav)])

        self.assertIn("STRATEGY EXECUTION STEPS:", rendered)
        self.assertIn("1. Pre-Open Gap Check", rendered)
        self.assertIn("2. 9:35 AM Confirm", rendered)
        self.assertIn("3. Bracket Order", rendered)
        self.assertIn("4. 2-Hour Time-Stop", rendered)
        self.assertIn("PRODUCT FAVORABILITY (User Determiner — Not Used in Algo):", rendered)
        self.assertLess(fav.favorability_pct, 35.0)


if __name__ == "__main__":
    unittest.main()
