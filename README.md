# NewsTrader

Night-before product & platform launch scanner with a quantitative intraday Take Profit (TP) and Stop Loss (SL) optimizer for quick opening-pop scalp trades.

![v3 Active Signal Win Rate](https://img.shields.io/badge/v3_Active_Signals-61.2%25_WP_(60.0%25_OOS)-3fb950?style=for-the-badge)
![v3 Profitable Sessions](https://img.shields.io/badge/v3_OOS_Profitable-60.0%25_(+0.152%25_EV)-58a6ff?style=for-the-badge)
![25-Year Active Gate](https://img.shields.io/badge/25y_Active_Signals-56.2%25_(2002--2026)-bc8cff?style=for-the-badge)
![Universe Tested](https://img.shields.io/badge/Backtested-181%2C832_Qualifying_Days-d29922?style=for-the-badge)

## Current Win Rate & 25-Year Track Record

NewsTrader v3 applies empirically validated **practical entry rules** and splits qualifying stocks into **Active Signals** (**≥ 52% win probability** and **> +0.02% expected return**, with up to `12.0x` suggested leverage) and **Caution Setups** (throttled to `1.0x–2.5x` leverage).

<p align="center">
  <img src="assets/winrate_dashboard.png" alt="NewsTrader v3 Current Algorithm Win Rate" width="100%">
</p>

### Why v3 Beats Earlier Versions (Out-of-Sample Unseen Days)

| Version | Rules Used | All Qualifying (OOS) | All Qualifying Avg EV | Active Signals (OOS) | Active Signals Avg EV |
| --- | --- | --- | --- | --- | --- |
| **v1 (Legacy)** | `1y` daily + `60d` 5m, blind 9:30 open, wide TP (`RR ≥ 0.75`) | 33.7% Hit-TP *(41.8% green)* | -0.088% | 46.4% Hit-TP *(50.0% green)* | -0.024% |
| **v2 (Tight-TP + Prior)** | `5y` daily + `2y` 1h prior (`0.02×`), tight TP (`0.80×`, `RR ≥ 0.55`) | 55.3% Hit-TP *(57.5% green)* | -0.066% | 56.2% Hit-TP *(59.1% green)* | +0.028% |
| **v3 (Current Default)** | **v2 + S&P 500 focus + ATR `< 4.0%` + Gap `[-1%, +1.5%]` + 9:35 AM green-bar confirmation** | **55.0%** Hit-TP *(**60.0%** green)* | **+0.033%** | **60.0%** Hit-TP *(**60.0%** green)* | **+0.152%** |

**The 4 Practical Rules Built Into v3:**
1. **Wait for 9:35 AM confirmation (`require_open_confirmation=True`):** Skips blind 9:30 AM entries and enters at 9:35 AM *only* if the first 5-minute candle (`9:30–9:35`) closes green (red opens historically hit TP only `21.4%` of the time).
2. **Skip exhaustion gap-ups & deep gap-downs (`[-1.0%, +1.5%]`):** Avoids `> +1.5%` overnight pops where pre-market buyers dump into the open (`> +3%` gaps drop to `36.2%` win rate).
3. **Skip extreme-volatility high-beta stocks (`max_atr_pct=0.040`):** Filters out `ATR ≥ 4.0%` stocks on automated `scan` / `watch` alerts and throttles `analyze` leverage to `1.0x`.
4. **Percentage-based tight TP + `2y` 1h prior (`0.02×`):** Scales TP/SL to each stock's volatility (`0.80×` TP grid, `RR ≥ 0.55`) instead of fixed dollar points, turning out-of-sample expected return positive across **all** qualifying segments (`+0.033%` overall, `+0.152%` on Active Signals).

### 25-Year Historical Backtest (2002–2026)

<p align="center">
  <img src="assets/backtest_25y_timeline.png" alt="NewsTrader 25-Year Historical Win Rate (2002-2026)" width="100%">
</p>

<details>
<summary>Backtest Methodology & Reproduction</summary>

- **Zero-Lookahead Walk-Forward:** Each stock enters after a 252-trading-day warmup (so post-2001 IPOs join dynamically without survivorship bias), re-optimizing every 20 trading days strictly on trailing data.
- **Slippage & Tie-Breaker:** Every simulated trade deducts `0.04%` (`4 bps`) round-trip slippage. Because daily bars lack minute-level ordering on days where both TP and SL fall inside `[Low, High]`, charts show the **5m-calibrated** win rate (using the empirical dual-touch split observed on 5-minute bars) alongside the **worst-case bound** (assuming SL always hits first).
- **Data Notes:** Yahoo Finance provides 60 days of 5m bars and 25+ years of daily OHLCV; historical catalyst sessions are proxied using pre-open gaps (`≥ +0.6%`) and volume surges (`≥ 1.5x` 20-day average). `74` of `76` mapped tickers had complete daily/intraday data (`EA` and `ROKU` were excluded due to incomplete Yahoo daily history).
- **Reproduce Charts:** Run `python3 scripts/generate_backtest_graphics.py` (requires `matplotlib`) to re-run the benchmark, update `assets/backtest_results.json`, and regenerate both PNGs.

</details>

## What It Does

1. **Multi-Platform Launch Discovery**:
   - **Web & News**: DuckDuckGo HTML search and Google News RSS targeted at tomorrow's date and `"launches tomorrow"` / `"releases tomorrow"` queries.
   - **Tech Blogs, PR & Filings**: TechCrunch, The Verge, Ars Technica, VentureBeat, 9to5Mac, 9to5Google, Engadget, Product Hunt, PR Newswire, GlobeNewswire, Yahoo Finance, MarketWatch, and SEC EDGAR Form 8-K filings.
   - **Social Media**: Reddit, Bluesky public search, Hacker News Algolia API, and X/Twitter via web search.
2. **Night-Before Detector & Stock Mapper**:
   - Rejects stale articles and rumors, verifies next-day / next-trading-day timing, disambiguates product/company aliases to public tickers, and filters `scan`/`watch` alerts to the S&P 500 (`SP500_KNOWN_TICKERS`) by default (`--all-tickers` to include non-S&P stocks).
3. **Quantitative TP / Stop Loss Optimizer**:
   - Pulls `5y` daily OHLCV, `60d` 5-minute bars, and `730d` 1-hour priors per stock.
   - Evaluates the 9:35 AM green-candle confirmed opening window within `[-1.0%, +1.5%]` overnight gaps, deducting `0.04%` round-trip slippage and re-evaluating win probability & EV after catalyst TP scaling.
   - Outputs **TP points**, **SL points**, target prices, win probability, risk:reward, time-to-TP, and a numbered **Strategy Execution Steps** checklist in the terminal.
4. **Public & Wall Street Product Favorability (User-Only Determiner)**:
   - Scores product favorability (`0%–100%`) by blending public reviews/comments (Reddit, Hacker News, Bluesky, web reviews) with Wall Street analyst ratings, price targets, and financial press.
   - Displayed alongside plain-English explanations (optionally enhanced by `gemini-4-hydrogen` when `GEMINI_API_KEY` is set) strictly for user judgment—**never** fed into the trading algorithm.

## One-Time Setup

From the repository folder, run:

```bash
./setup.sh
```

This creates an isolated `.venv`, installs dependencies from `pyproject.toml`, and registers the `newstrader` command globally.

*(Prefer `pip` directly? Run `pip3 install -e .` from the repo folder.)*

## Usage

### 1. Run an Immediate Scan

```bash
newstrader scan
```

Useful flags:

```bash
newstrader scan --all-tickers     # Include non-S&P 500 stocks
newstrader scan --blind-open      # Test blind 9:30 AM entry without 9:35 green-bar filter
newstrader scan --max-atr 0.06    # Allow higher-volatility tickers up to 6% ATR
newstrader scan --legacy-tp       # Use v1 wider TP grid (RR >= 0.75)
newstrader scan --json-output     # Structured JSON output
```

### 2. Analyze Any Specific Ticker

```bash
newstrader analyze MSFT --event "Copilot hardware launch"
```

### 3. Nightly Scheduled Alerts (`watch`)

Runs a scan every night at your chosen 24-hour `HH:MM` time (DST-safe) and triggers a macOS notification when setups are found:

```bash
newstrader watch --time 20:00
newstrader watch --time 20:00 --all-tickers --run-now
```

## Optional Configuration

Copy `.env.example` to `.env` to enable optional Gemini AI summaries (`GEMINI_API_KEY`) or customize defaults. No API keys are required.

Environment overrides:
- `NEWSTRADER_SP500_ONLY=true` — limit `scan` / `watch` to S&P 500 stocks (`false` for all stocks)
- `NEWSTRADER_EXTENDED_RESOURCES=true` — use `5y` daily + `730d` 1h intraday priors alongside `60d` 5m bars
- `NEWSTRADER_TIGHT_TP_MODE=true` — use `0.80×` tight-TP grid and up to `12.0x` Active Signal leverage (`false` for v1)
- `NEWSTRADER_OPEN_CONFIRMATION=true` — require `9:30–9:35` green candle & gap filter (`false` for blind 9:30 open)
- `NEWSTRADER_MAX_ATR_PCT=0.040` — skip/throttle stocks with 14-day ATR ≥ `4.0%`
- `NEWSTRADER_MIN_GAP_PCT=-0.010` / `NEWSTRADER_MAX_GAP_PCT=0.015` — acceptable overnight gap range
