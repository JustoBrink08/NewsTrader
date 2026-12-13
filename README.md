# NewsTrader

Night-before product & platform launch scanner with a quantitative intraday Take Profit (TP) and Stop Loss (SL) optimizer for quick opening-pop scalp trades.

![Active Signal Win Rate](https://img.shields.io/badge/v2_OOS_Active_Win_Rate-57.1%25_TP_%7C_62.1%25_Green-3fb950?style=for-the-badge)
![v1 Baseline OOS](https://img.shields.io/badge/v1_Baseline_OOS-48.3%25_TP_%7C_50.5%25_Green-58a6ff?style=for-the-badge)
![25-Year Active Gate](https://img.shields.io/badge/25y_Walk--Forward_Active-50.2%25--54.1%25-bc8cff?style=for-the-badge)
![Universe Tested](https://img.shields.io/badge/Backtested-294%2C178_Trade--Days_(2002--2026)-d29922?style=for-the-badge)

## Algorithm Updates (v2): Win-Rate & EV Ablation

NewsTrader v2 incorporates three empirically tested enhancements to raise out-of-sample win rate while keeping expected value positive:

1. **Extended Multi-Horizon Resources (`5y` Daily + `730d` 1-Hour Intraday Prior)**: Pulls 5 years of daily OHLCV (for cleaner ATR and catalyst-pop baselines) plus 2 years of 1-hour opening-window bars weighted at `0.05` per session prior to the 60-day 5-minute window. This prevents overfitting to noisy 40-day 5m samples and flips out-of-sample Active Signal EV positive.
2. **S&P 500 Universe Focus (`sp500_only=True` by default on `scan`)**: Focuses automated launch alerts on liquid S&P 500 constituents (52 of the 76 mapped tickers in `KNOWN_ENTITIES`), reducing thin-liquidity gap drag in recent 60-day intraday sessions (`-0.077%` vs `-0.090%` universe EV).
3. **Tighter Scalp TP + Active-Signal Leverage (`tight_tp_mode=True`)**: Scales the candidate TP grid by `0.80×` with a `0.55` minimum TP:SL floor and a higher Active Signal gate (`win_probability >= 52%` and `EV > +0.02%`), granting up to `12.0x` suggested leverage on validated Active Signals while throttling Caution setups to `1.0x–2.5x`.

| 60-Day 5-Min OOS Walk-Forward Variant | Universe Hit-TP | Universe Net-Green | Universe EV | Active Hit-TP | Active Net-Green | Active EV | Active Levered EV |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **v1 Baseline** (`1y` 1d + `60d` 5m, All 74, `RR ≥ 0.75`) | 35.88% | 43.65% | -0.0859% | 48.33% | 50.48% | -0.0383% | -0.463% |
| **1. More Resources Only** (`5y` 1d + `2y` 1h prior) | 40.27% | 48.04% | -0.0877% | — | — | — | — |
| **2. S&P 500 Only** (52 S&P 500 tickers) | 37.60% | 45.10% | -0.0796% | 47.00% | 48.67% | -0.0689% | -0.711% |
| **3a. Tighter TP Only** (`RR ≥ 0.45`, `0.85×` TP) | 55.88% | 57.50% | -0.1052% | 59.17% | 60.56% | -0.0567% | -0.616% |
| **3b. Micro-TP Only** (`RR ≥ 0.35`, `0.70×` TP) | 61.82% | 63.04% | -0.1104% | 64.12% | 65.38% | -0.0841% | -0.703% |
| **v2 Combined (S&P 500 + `0.05×` `2y` 1h + Tighter TP `RR ≥ 0.55`)** | **51.25%** | **55.48%** | **-0.0768%** | **57.14%** | **62.14%** | **+0.0945%** | **+0.604%** |
| **v2 Combined (All 74 + `0.05×` `2y` 1h + Tighter TP `RR ≥ 0.55`)** | **50.61%** | **54.32%** | -0.0903% | **58.75%** | **63.12%** | **+0.1144%** | **+0.806%** |

> **Why the combination matters:** Reducing TP alone (`3a`/`3b`) boosts win rate to `56%–64%` but makes net EV negative because larger stop losses and `4 bps` slippage overwhelm small wins. Pairing moderate TP tightening (`RR ≥ 0.55`, `0.80×` scale) with the `5y` daily + `2y` 1h regularizer filters out overfitted setups and restores positive out-of-sample Active Signal expectancy (`+0.095%` unlevered / `+0.604%` levered on S&P 500). Over 5-year and 25-year daily horizons, S&P 500 filtering alone is roughly neutral (`45.76%` vs `46.21%` 25y calibrated), so `--all-tickers` remains available on `scan`.

## Baseline Win Rate & 25-Year Historical Backtest

The charts and table below show the full baseline benchmark (v1 optimizer) across all 74 active tickers in `KNOWN_ENTITIES` and the 25-year walk-forward backtest (`2002–2026`):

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
   - Filters out stale articles and rumors, verifies that the launch window is tomorrow (or the next trading day), clusters cross-platform buzz, and maps products/companies to publicly traded stock tickers (filtering `scan` alerts to S&P 500 constituents by default, toggleable via `--all-tickers`).
3. **Quantitative TP / Stop Loss Optimizer**:
   - Pulls 5-year daily OHLCV, 60-day 5-minute intraday bars, and 2-year (730-day) 1-hour opening-window priors from Yahoo Finance.
   - Simulates tight opening-window scalps across historical sessions (weighting high-volume/gap catalyst days higher and blending the `2y` 1h prior at `0.05` weight) with a conservative tie-breaker and `4 bps` slippage deduction.
   - Uses tight-TP scalp sizing (`0.80×` TP grid, `RR ≥ 0.55`) with an Active Signal gate (`win_probability >= 52%`, `EV > +0.02%`) that scales suggested leverage up to `12.0x` on validated setups and throttles Caution setups to `1.0x–2.5x`.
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

Scans all platforms right when you enter the command, detects tomorrow's S&P 500 launches, calculates optimal TP/SL points using v2 extended resources and tight-TP sizing, and displays the results:

```bash
newstrader scan
```

Override v2 defaults when needed:

```bash
newstrader scan --all-tickers     # Include non-S&P 500 tickers
newstrader scan --legacy-tp       # Use v1 wider TP grid (RR >= 0.75)
newstrader analyze NVDA --event "Next-gen GPU launch"
```

### 2. Set Up Nightly Notifications

Keeps running and automatically executes the full scan every night at your chosen time (24-hour `HH:MM`), displaying alerts and sending a macOS desktop notification:

```bash
newstrader watch --time 20:00
```

## Optional Configuration

Copy `.env.example` to `.env` if you want to enable optional Gemini AI summarization (`GEMINI_API_KEY`) or customize defaults. No API keys are required to run.

Supported environment overrides:
- `NEWSTRADER_SP500_ONLY=true` — restrict `scan` / `watch` alerts to S&P 500 tickers (`false` to scan all tickers)
- `NEWSTRADER_EXTENDED_RESOURCES=true` — fetch `5y` daily + `730d` 1h intraday priors alongside `60d` 5m bars
- `NEWSTRADER_TIGHT_TP_MODE=true` — enable `0.80×` tight-TP scalp grid and up to `12.0x` Active Signal leverage (`false` for legacy v1 grid)
