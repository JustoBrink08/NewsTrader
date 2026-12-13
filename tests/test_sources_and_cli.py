"""Tests for feed/HTML parsers, notifications, pipeline, and CLI options."""

from datetime import datetime
import unittest
from unittest.mock import patch

from click.testing import CliRunner

from newstrader.analyzer.ticker_mapper import TickerInfo
from newstrader.cli import main
from newstrader.config import Settings, get_tomorrow_and_next_trading
from newstrader.display import render_alerts, send_macos_notification
from newstrader.pipeline import run_analyze_ticker
from newstrader.sources.base import parse_feed_xml
from newstrader.sources.web_search import _DuckDuckGoHTMLParser, _unwrap_ddg_url
from tests.test_optimizer import _make_synthetic_snapshot


class TestSourcesAndCli(unittest.TestCase):
    def test_parse_rss_and_atom_feeds(self) -> None:
        rss_xml = """<?xml version="1.0"?>
        <rss version="2.0"><channel><item>
          <title>Apple launches &lt;b&gt;New Mac&lt;/b&gt; tomorrow</title>
          <link>https://example.com/rss1</link>
          <description>Shipping tomorrow at 9 AM.</description>
          <pubDate>Sat, 12 Dec 2026 18:00:00 GMT</pubDate>
        </item></channel></rss>"""
        rss_items = parse_feed_xml(rss_xml, "TechBlog", "blog")
        self.assertEqual(len(rss_items), 1)
        self.assertEqual(rss_items[0].title, "Apple launches New Mac tomorrow")
        self.assertEqual(rss_items[0].url, "https://example.com/rss1")

        atom_xml = """<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom"><entry>
          <title>Nvidia debuts Blackwell card</title>
          <link rel="alternate" href="https://example.com/atom1"/>
          <summary>Launches tomorrow.</summary>
          <updated>2026-12-12T18:00:00Z</updated>
        </entry></feed>"""
        atom_items = parse_feed_xml(atom_xml, "SEC EDGAR", "company_news")
        self.assertEqual(len(atom_items), 1)
        self.assertEqual(atom_items[0].url, "https://example.com/atom1")

    def test_duckduckgo_parser_and_url_unwrap(self) -> None:
        wrapped = "//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpost"
        self.assertEqual(_unwrap_ddg_url(wrapped), "https://example.com/post")

        html = (
            '<div class="result">'
            '<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa">Title A</a>'
            '<a class="result__snippet">Snippet A</a>'
            "</div>"
        )
        parser = _DuckDuckGoHTMLParser()
        parser.feed(html)
        self.assertEqual(len(parser.results), 1)
        self.assertEqual(parser.results[0]["url"], "https://example.com/a")
        self.assertEqual(parser.results[0]["snippet"], "Snippet A")

    def test_weekend_next_trading_day(self) -> None:
        friday = datetime(2026, 12, 11, 20, 0)  # Friday
        tomorrow, next_tr = get_tomorrow_and_next_trading(friday)
        self.assertEqual(tomorrow.isoformat(), "2026-12-12")
        self.assertEqual(next_tr.isoformat(), "2026-12-14")

    def test_macos_notification_passes_argv_safely(self) -> None:
        with patch("newstrader.display.subprocess.run") as mock_run:
            send_macos_notification('Alert "Test"', 'Product ends with backslash \\')
            mock_run.assert_called_once()
            cmd = mock_run.call_args[0][0]
            self.assertEqual(cmd[0], "osascript")
            self.assertIn("on run argv", cmd)
            self.assertEqual(cmd[-2], 'Product ends with backslash \\')
            self.assertEqual(cmd[-1], 'Alert "Test"')

    def test_render_alerts_and_analyze_pipeline_mocked(self) -> None:
        snap = _make_synthetic_snapshot(ref_price=150.0)
        from newstrader.models import ProductFavorability

        mock_fav = ProductFavorability(
            favorability_pct=72.0,
            public_favorability_pct=70.0,
            wallstreet_favorability_pct=74.0,
            analyst_consensus="Buy — 15 Buy / 5 Hold / 1 Sell",
            public_summary="Positive community buzz.",
            wallstreet_summary="Buy consensus.",
            explanation="72.0% favorability across public and Wall Street.",
            sample_size=25,
        )
        with (
            patch("newstrader.pipeline.lookup_ticker_yahoo", return_value=TickerInfo("AAPL", "Apple Inc.", "NASDAQ")),
            patch("newstrader.pipeline.search_company_news", return_value=[]),
            patch("newstrader.pipeline.fetch_market_snapshot", return_value=snap),
            patch("newstrader.pipeline.analyze_product_favorability", return_value=mock_fav),
        ):
            res = run_analyze_ticker("AAPL", event_description="Vision OS update", settings=Settings())
        self.assertIsNotNone(res.trade_setup)
        self.assertIsNotNone(res.product_favorability)
        rendered = render_alerts([res], total_scanned=5, source_counts={"test": 5})
        self.assertIn("AAPL", rendered)
        self.assertIn("OPTIMAL TP / STOP LOSS POINTS", rendered)
        self.assertIn("STRATEGY EXECUTION STEPS", rendered)
        self.assertIn("PRODUCT FAVORABILITY", rendered)

    def test_cli_help_flags_present(self) -> None:
        runner = CliRunner()
        scan_help = runner.invoke(main, ["scan", "--help"])
        watch_help = runner.invoke(main, ["watch", "--help"])
        self.assertEqual(scan_help.exit_code, 0)
        self.assertEqual(watch_help.exit_code, 0)
        for flag in ("--sp500-only", "--all-tickers", "--tight-tp", "--legacy-tp", "--confirm-935", "--blind-open", "--max-atr"):
            self.assertIn(flag, scan_help.output)
            self.assertIn(flag, watch_help.output)

        analyze_help = runner.invoke(main, ["analyze", "--help"])
        self.assertEqual(analyze_help.exit_code, 0)
        self.assertIn("--confirm-935", analyze_help.output)

        # Verify render_alerts handles empty results cleanly
        empty_out = render_alerts([])
        self.assertIn("No high-confidence", empty_out)


if __name__ == "__main__":
    unittest.main()
