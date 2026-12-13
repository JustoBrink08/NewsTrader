"""Tests for company/product-to-ticker resolution."""

import unittest

from newstrader.analyzer.ticker_mapper import resolve_ticker_from_text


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


if __name__ == "__main__":
    unittest.main()
