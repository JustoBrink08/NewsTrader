# NewsTrader

Night-before product & platform launch scanner with a quantitative intraday Take Profit (TP) and Stop Loss (SL) optimizer for quick opening-pop scalp trades.

![Active Signal Win Rate](https://img.shields.io/badge/Active_Signal_Win_Rate-57.3%25_(60d_5m)-3fb950?style=for-the-badge)
![OOS Walk-Forward](https://img.shields.io/badge/OOS_5m_Active_Gate-48.3%25_TP_%7C_50.5%25_Green-58a6ff?style=for-the-badge)
![25-Year Active Gate](https://img.shields.io/badge/25y_Walk--Forward_Active-50.2%25--54.1%25-bc8cff?style=for-the-badge)
![Universe Tested](https://img.shields.io/badge/Backtested-294%2C178_Trade--Days_(2002--2026)-d29922?style=for-the-badge)

## Current Algorithm Win Rate & 25-Year Backtest

NewsTrader separates setups into **Active Signals** (`win_probability >= 50%` and positive expected value, where full suggested leverage is enabled) and **Caution Setups** (reduced leverage warning). Across all 76 tickers in `KNOWN_ENTITIES` (`74` with live intraday + daily coverage), the algorithm's current win rate and 25-year walk-forward performance are:

<p align="center">
  <img src="assets/winrate_dashboard.png" alt="NewsTrader Algorithm Win-Rate & Signal Quality Dashboard" width="100%">
</p>

| Evaluation Horizon | Segment | Sample Size | Win Rate (TP / Primary) | Additional Detail |
| --- | --- | --- | --- | --- |
| **Live 60-Day 5-Min Optimizer** | **Active Signal Gate** (`WP ≥ 50%, EV > 0`) | 16 / 74 tickers | **57.3%** | Mean EV **+0.159%**, Mean R:R **0.99** (top: DIS 69.9%, LLY 65.0%) |
| **Live 60-Day 5-Min Optimizer** | Universe All Tickers | 74 tickers | **39.3%** | Median **37.8%**, 55/74 positive EV (mean **+0.077%**) |
| **60-Day 5-Min Walk-Forward OOS** | **Active Signal Gate** (last ~20d OOS) | 420 sessions | **48.3%** Hit-TP | **50.5%** net-green incl. 2h time-stops (vs **28.2%** Caution Hit-TP) |
| **25-Year Daily Walk-Forward** | **Active Signal Gate** (2002–2026) | 25,408 trade-days | **50.2% – 54.1%** | Conservative SL-first lower bound to 5m-calibrated resolution |
| **25-Year Daily Walk-Forward** | Universe All Days (2002–2026) | 294,178 trade-days | **41.7% – 45.9%** | Daily-ATR fallback baseline: **44.2%** calibrated |

<p align="center">
  <img src="assets/backtest_25y_timeline.png" alt="NewsTrader 25-Year Walk-Forward Backtest Timeline (2002-2026)" width="100%">
</p>

<details>
<summary>Backtest Methodology & Assumptions</summary>

- **Zero-Lookahead Walk-Forward**: Every ticker enters after a 252-trading-day warmup (so post-2001 IPOs such as `GOOGL`, `TSLA`, `META`, `PLTR`, and `FIG` join dynamically without survivorship distortion). Parameters are re-optimized every 20 trading days strictly on the trailing 60-day window using `optimizer.py`'s Sharpe/Kelly/Win-Rate objective, falling back to the Daily-ATR rule when no positive-EV cell passes.
- **Slippage & Tie-Breaker**: Deducts `4 bps` (`0.04%`) round-trip slippage per trade. On daily candles where both TP and SL fall inside `[Low, High]` (`7.4%–10.4%` of days), the **Conservative** metric assumes SL triggers first; the **5m-Calibrated** metric applies the empirical intraday split observed across `888` dual-touch sessions in the 60-day 5-minute dataset (**51.7%** hit TP before SL).
- **Intraday vs. 25-Year Data**: Yahoo Finance provides up to 60 days of 5-minute bars and 25+ years of daily OHLCV. Because 25-year historical social/news feeds are unavailable, long-horizon catalyst regimes are proxied using pre-open gaps (`>= +0.6%`) and volume surges (`>= 1.5x` 20-day SMA). `EA` and `ROKU` lacked complete Yahoo daily/snapshot history at run time (`74/76` tickers evaluated).
- **Reproduce**: Run `python3 scripts/generate_backtest_graphics.py` to re-run the live 60-day + 25-year backtest, update `assets/backtest_results.json`, and regenerate both charts.

</details>

## What It Does

1. **Multi-Platform Discovery (Runs From Your Computer)**:
   - **Web & News Search**: DuckDuckGo HTML search + Google News RSS targeted at tomorrow's date and `"launches tomorrow"` / `"releases tomorrow"` phrases.
   - **Blogs, Articles & Company PR**: TechCrunch, The Verge, Ars Technica, VentureBeat, 9to5Mac, 9to5Google, Engadget, Product Hunt, PR Newswire, GlobeNewswire, Yahoo Finance, MarketWatch, and SEC EDGAR Form 8-K filings.
   - **Social Media**: Reddit (search + key tech/investing subreddits), Bluesky public feed search, Hacker News Algolia API, and X/Twitter via web search.
2. **Night-Before Launch Detector & Stock Mapper**:
   - Filters out stale articles and rumors, verifies that the launch window is tomorrow (or the next trading day), clusters cross-platform buzz, and maps products/companies to publicly traded stock tickers.
3. **Quantitative TP / Stop Loss Optimizer**:
   - Pulls 1-year daily OHLCV and 60-day 5-minute intraday bars from Yahoo Finance.
   - Simulates tight opening-window scalps across historical sessions (weighting high-volume/gap catalyst days higher) with a conservative tie-breaker and slippage deduction.
   - Outputs exact **TP points**, **SL points**, target prices, empirical win probability, risk:reward, and leverage/gap execution notes.

## One-Time Setup

From the repository folder, run:

```bash
./setup.sh
```

This creates an isolated `.venv`, installs dependencies, and registers the `newstrader` command so you can run it from **any folder** (including `~`).

*(Prefer standard `pip` instead? Run `pip3 install -e .` from the repo folder so `newstrader` and `python3 -m newstrader` work from any directory.)*

## Run Options

Choose one of two ways to run NewsTrader:

### 1. Run the Entire Sequence Immediately

Scans all platforms right when you enter the command, detects tomorrow's launches, calculates optimal TP/SL points, and displays the results:

```bash
newstrader scan
```

### 2. Set Up Nightly Notifications

Keeps running and automatically executes the full scan every night at your chosen time (24-hour `HH:MM`), displaying alerts and sending a macOS desktop notification:

```bash
newstrader watch --time 20:00
```

## Optional Configuration

Copy `.env.example` to `.env` if you want to enable optional Gemini AI summarization (`GEMINI_API_KEY`) or customize default confidence thresholds and watch times. No API keys are required to run.
