"""Tests for company/product-to-ticker resolution."""

import unittest

from newstrader.analyzer.ticker_mapper import is_sp500_ticker, resolve_ticker_from_text


class TestTickerMapper(unittest.TestCase):
    def test_known_product_maps_to_parent_ticker(self) -> None:
        info = resolve_ticker_from_text(
            "Nintendo Switch 2 console launches tomorrow at retail",
            allow_remote_lookup=False,
        )
        self.assertIsNotNone(info)
        assert info is not None
        self.assertEqual(info.ticker, "NTDOY")

    def test_known_company_maps_correctly(self) -> None:
        info = resolve_ticker_from_text(
            "Nvidia to unveil next-gen Blackwell workstation GPU tomorrow",
            allow_remote_lookup=False,
        )
        self.assertIsNotNone(info)
        assert info is not None
        self.assertEqual(info.ticker, "NVDA")

    def test_cashtag_resolution(self) -> None:
        info = resolve_ticker_from_text(
            "Big rollout for $PLTR AIP platform goes live tomorrow morning",
            allow_remote_lookup=False,
        )
        self.assertIsNotNone(info)
        assert info is not None
        self.assertEqual(info.ticker, "PLTR")

    def test_ignores_currency_dollar_noise(self) -> None:
        info = resolve_ticker_from_text(
            "Private startup raises $USD 50M for new tool tomorrow",
            allow_remote_lookup=False,
        )
        self.assertIsNone(info)

    def test_ambiguous_nouns_do_not_false_trigger(self) -> None:
        for headline in [
            "Oura Ring firmware update launches tomorrow",
            "Analyst raises price target for startup launching tomorrow",
            "New lunar surface rover launches tomorrow",
            "CPU with 32 threads launches tomorrow",
        ]:
            self.assertIsNone(
                resolve_ticker_from_text(headline, allow_remote_lookup=False),
                f"Unexpected match for: {headline}",
            )

        self.assertEqual(
            resolve_ticker_from_text("Microsoft Surface Pro launches tomorrow", allow_remote_lookup=False).ticker,  # type: ignore[union-attr]
            "MSFT",
        )
        self.assertEqual(
            resolve_ticker_from_text("Amazon Ring doorbell launches tomorrow", allow_remote_lookup=False).ticker,  # type: ignore[union-attr]
            "AMZN",
        )

    def test_sp500_membership_covers_broad_index(self) -> None:
        for sym in ("JPM", "CAT", "LMT", "V", "AAPL"):
            self.assertTrue(is_sp500_ticker(sym))
        self.assertFalse(is_sp500_ticker("NTDOY"))


if __name__ == "__main__":
    unittest.main()
