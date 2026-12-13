"""Tests for night-before launch detection, staleness rejection, and clustering."""

from datetime import datetime, timedelta, timezone
import unittest

from newstrader.analyzer.launch_detector import detect_launch_candidates, score_item_for_tomorrow_launch
from newstrader.config import Settings
from newstrader.models import RawItem


class TestLaunchDetector(unittest.TestCase):
    def test_fresh_tomorrow_launch_scores_high(self) -> None:
        now = datetime(2026, 12, 12, 20, 0, tzinfo=timezone.utc)
        item = RawItem(
            title="Apple launches iOS 20.2 and Vision Pro developer kit tomorrow",
            snippet="Rollout begins tomorrow morning at 9 AM.",
            url="https://example.com/apple-launch",
            source_name="TechCrunch",
            platform="blog",
            published_at=now - timedelta(hours=3),
            engagement=150,
        )
        conf, window, _ = score_item_for_tomorrow_launch(item, now_local=now)
        self.assertGreaterEqual(conf, 0.65)
        self.assertIn("Tomorrow", window)

    def test_stale_tomorrow_article_is_rejected(self) -> None:
        now = datetime(2026, 12, 12, 20, 0, tzinfo=timezone.utc)
        stale_item = RawItem(
            title="Nvidia launches new GeForce driver tomorrow",
            snippet="Will be available tomorrow.",
            url="https://example.com/old-nvda",
            source_name="Reddit r/nvidia",
            platform="social",
            published_at=now - timedelta(days=4),
        )
        conf, _, _ = score_item_for_tomorrow_launch(stale_item, now_local=now)
        self.assertEqual(conf, 0.0)

    def test_explicit_tomorrow_date_even_if_published_two_days_ago(self) -> None:
        now = datetime(2026, 12, 12, 20, 0, tzinfo=timezone.utc)
        item = RawItem(
            title="Sony PlayStation VR upgrade releases December 13",
            snippet="Official commercial release begins December 13 worldwide.",
            url="https://example.com/sony-dec13",
            source_name="PR Newswire",
            platform="company_news",
            published_at=now - timedelta(days=2),
        )
        conf, window, _ = score_item_for_tomorrow_launch(item, now_local=now)
        self.assertGreaterEqual(conf, 0.60)
        self.assertIn("Dec 13", window)

    def test_clustering_across_platforms_boosts_confidence(self) -> None:
        now = datetime(2026, 12, 12, 20, 0, tzinfo=timezone.utc)
        items = [
            RawItem(
                title="AMD launches Ryzen AI Pro platform tomorrow",
                snippet="Available tomorrow across OEM partners.",
                url="https://blog.example.com/amd1",
                source_name="The Verge",
                platform="blog",
                published_at=now - timedelta(hours=2),
            ),
            RawItem(
                title="AMD Ryzen AI Pro launches tomorrow — thread",
                snippet="Big buzz on $AMD ahead of tomorrow's rollout.",
                url="https://reddit.com/r/amd/1",
                source_name="Reddit r/amd",
                platform="social",
                published_at=now - timedelta(hours=1),
                engagement=250,
            ),
        ]
        cfg = Settings(gemini_api_key=None, min_confidence=0.45)
        cands = detect_launch_candidates(
            items,
            settings=cfg,
            now_local=now,
            allow_remote_ticker_lookup=False,
        )
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].ticker, "AMD")
        self.assertEqual(set(cands[0].platforms), {"blog", "social"})
        self.assertGreater(cands[0].confidence, 0.70)

    def test_sp500_only_filter_excludes_non_sp500_tickers(self) -> None:
        now = datetime(2026, 12, 12, 20, 0, tzinfo=timezone.utc)
        items = [
            RawItem(
                title="Nintendo Switch 2 console launches tomorrow worldwide",
                snippet="Available tomorrow morning at retail.",
                url="https://blog.example.com/nintendo",
                source_name="The Verge",
                platform="blog",
                published_at=now - timedelta(hours=2),
            ),
            RawItem(
                title="Apple launches new MacBook tomorrow",
                snippet="Available tomorrow morning at retail.",
                url="https://blog.example.com/apple",
                source_name="The Verge",
                platform="blog",
                published_at=now - timedelta(hours=2),
            ),
        ]
        cands_sp = detect_launch_candidates(
            items,
            settings=Settings(gemini_api_key=None, min_confidence=0.45, sp500_only=True),
            now_local=now,
            allow_remote_ticker_lookup=False,
        )
        self.assertEqual([c.ticker for c in cands_sp], ["AAPL"])

        cands_all = detect_launch_candidates(
            items,
            settings=Settings(gemini_api_key=None, min_confidence=0.45, sp500_only=False),
            now_local=now,
            allow_remote_ticker_lookup=False,
        )
        self.assertEqual({c.ticker for c in cands_all}, {"AAPL", "NTDOY"})


if __name__ == "__main__":
    unittest.main()
