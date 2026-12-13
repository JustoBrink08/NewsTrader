# NewsTrader

Night-before product & platform launch scanner with a quantitative intraday Take Profit (TP) and Stop Loss (SL) optimizer for quick opening-pop scalp trades.

![v2 Active Signal Win Rate](https://img.shields.io/badge/Current_Active_Win_Rate-55.6%25_(59.0%25_OOS)-3fb950?style=for-the-badge)
![v2 Profitable Sessions](https://img.shields.io/badge/OOS_Profitable_Sessions-63.0%25_(+0.099%25_EV)-58a6ff?style=for-the-badge)
![25-Year Active Gate](https://img.shields.io/badge/25y_Active_Signals-55.6%25_(2002--2026)-bc8cff?style=for-the-badge)
![Universe Tested](https://img.shields.io/badge/Backtested-294%2C178_Trade--Days-d29922?style=for-the-badge)

## Current Win Rate & 25-Year Track Record

NewsTrader splits setups into **Active Signals** (stocks clearing both **≥ 52% win probability** and **> +0.02% expected return**, where full suggested leverage is enabled) and **Caution Setups** (throttled to `1.0x–2.5x` leverage).

<p align="center">
  <img src="assets/winrate_dashboard.png" alt="NewsTrader Current Algorithm Win Rate" width="100%">
</p>

### How v2 Improved the Win Rate

| Model Version | What It Uses | All Stocks (Unseen OOS Days) | Active Signals (Unseen OOS Days) | Active Signal Avg Return |
| --- | --- | --- | --- | --- |
| **v1 (Legacy)** | `1y` daily + `60d` 5m bars, wider TP (`RR ≥ 0.75`) | 33.7% Hit-TP *(41.8% green)* | 46.4% Hit-TP *(50.0% green)* | -0.024% / trade |
| **v2 (Current)** | `5y` daily + `2y` 1h prior + `60d` 5m bars, tighter TP (`0.80×`, `RR ≥ 0.55`) | **56.5%** Hit-TP *(59.0% green)* | **59.0%** Hit-TP *(63.0% green)* | **+0.099%** / trade |
| **v2 (S&P 500 Filter)** | v2 restricted to S&P 500 stocks (`52` mapped tickers) | **57.6%** Hit-TP *(60.1% green)* | **57.8%** Hit-TP *(62.2% green)* | **+0.078%** / trade |

- **More historical context (`5y` daily + `730d` 1h prior):** Blending 2 years of hourly opening windows (`0.05` weight) with 60 days of 5-minute bars prevents overfitting to noisy 40-day windows and turns out-of-sample expected return positive.
- **Tighter Take Profit + Active leverage gating:** Scaling TP targets by `0.80×` (`RR ≥ 0.55`) captures quick opening pops more reliably while reserving up to `12.0x` suggested leverage exclusively for verified positive-EV signals.
- **S&P 500 default on `scan` / `watch`:** Filters launch alerts against the full ~503-stock S&P 500 index (`SP500_KNOWN_TICKERS`), improving overall unseen-day hit rates while keeping `--all-tickers` one flag away.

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
   - Rejects stale articles and rumors, verifies next-day / next-trading-day timing, disambiguates product/company names to public tickers, and filters `scan`/`watch` alerts to S&P 500 stocks by default (`--all-tickers` to include non-S&P stocks).
3. **Quantitative TP / Stop Loss Optimizer**:
   - Pulls `5y` daily OHLCV, `60d` 5-minute bars, and `730d` 1-hour priors per stock.
   - Simulates opening-window scalps with catalyst-day weighting, `0.04%` round-trip slippage, and post-boost TP re-evaluation so reported win probabilities and expected returns match the exact printed target price.
   - Outputs **TP points**, **SL points**, target prices, win probability, risk:reward, time-to-TP, and leverage/gap execution notes.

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
newstrader scan --legacy-tp       # Use v1 wider TP grid (RR >= 0.75)
newstrader scan --json-output     # Structured JSON output
```

### 2. Analyze Any Specific Ticker

```bash
newstrader analyze NVDA --event "Next-gen GPU launch"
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
