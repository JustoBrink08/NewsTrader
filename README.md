# NewsTrader

Night-before product & platform launch scanner with a quantitative intraday Take Profit (TP) and Stop Loss (SL) optimizer for quick opening-pop scalp trades.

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
