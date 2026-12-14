# NewsTrader

**Night-before product & platform launch scanner with a volatility-calibrated intraday Take Profit (TP) / Stop Loss (SL) optimizer for opening-pop scalps.**

![v3 Active Signal Win Rate](https://img.shields.io/badge/v3_Active_Signals-61.2%25_WP_(60.0%25_OOS)-3fb950?style=for-the-badge)
![v3 Profitable Sessions](https://img.shields.io/badge/v3_OOS_Profitable-60.0%25_(+0.152%25_EV)-58a6ff?style=for-the-badge)
![25-Year Active Gate](https://img.shields.io/badge/25y_Active_Signals-56.2%25_(2002--2026)-bc8cff?style=for-the-badge)
![Universe Tested](https://img.shields.io/badge/Backtested-181%2C832_Qualifying_Days-d29922?style=for-the-badge)
![No API Key Required](https://img.shields.io/badge/API_Keys-Optional_(Free_Feeds)-30363d?style=for-the-badge)

> **The idea in one sentence:** Scan tech blogs, PR wires, SEC 8-K filings, and social chatter tonight for tomorrow's S&P 500 product launches—then let a strict 9:35 AM green-candle rule, tight volatility-scaled TP/SL brackets, and a 2-hour time-stop capture the opening pop.

---

## Current Win Rate & Track Record

NewsTrader v3 replaces wide speculative targets with **tight, high-probability scalps** backed by `5y` daily history, `730d` 1-hour priors (`0.02×` weight), and `60d` 5-minute intraday bars. Qualifying stocks are split into **Active Signals** (**≥ 52.0% win probability** and **> +0.02% expected return**, allowing up to `12.0x` suggested leverage) and **Caution Setups** (throttled to `1.0x–2.5x` leverage, or `1.0x` when fewer than 8 qualifying intraday sessions exist).

<p align="center">
  <img src="assets/winrate_dashboard.png" alt="NewsTrader v3 Current Algorithm Win Rate" width="100%">
</p>

### v1 → v2 → v3 Progression (Out-of-Sample Unseen Days)

| Version | Strategy Rules | All Qualifying (OOS) | All Qualifying Avg EV | Active Signals (OOS) | Active Signals Avg EV |
| --- | --- | --- | --- | --- | --- |
| **v1 (Legacy)** | `1y` daily + `60d` 5m, blind 9:30 open, wide TP (`RR ≥ 0.75`) | 33.7% Hit-TP *(41.8% green)* | -0.088% | 46.4% Hit-TP *(50.0% green)* | -0.024% |
| **v2 (Tight-TP + Prior)** | `5y` daily + `2y` 1h prior (`0.02×`), tight TP (`0.80×`, `RR ≥ 0.55`) | 55.3% Hit-TP *(57.5% green)* | -0.066% | 56.2% Hit-TP *(59.1% green)* | +0.028% |
| **v3 (Current Default)** | **v2 + S&P 500 default + ATR `< 4.0%` + Gap `[-1%, +1.5%]` + 9:35 AM green-bar confirmation** | **55.0%** Hit-TP *(**60.0%** green)* | **+0.033%** | **60.0%** Hit-TP *(**60.0%** green)* | **+0.152%** |

---

## Portfolio & Monte Carlo Simulation (`10,000` Paths)

Using [`simulate_portfolio_monte_carlo`](newstrader/quant/backtest.py), we bootstrapped `10,000` simulated `100`-trade portfolios (`$10,000` starting capital, `0.04%` slippage included on every trade) directly from the **20 unseen out-of-sample S&P 500 v3 Active Signal trades** (`60.0%` win rate, `+0.152%` unlevered mean net return).

<p align="center">
  <img src="assets/portfolio_monte_carlo.png" alt="NewsTrader v3 Portfolio & 10,000-Path Monte Carlo Simulation" width="100%">
</p>

| Portfolio Mode (`100` Trades from `$10k`) | Avg Leverage | Median Ending Equity | 5th–95th Pct Range | Profit Probability | Chance to Double (`≥$20k`) | Median Max Drawdown |
| --- | --- | --- | --- | --- | --- | --- |
| **Active Signals — Half-Kelly** | **`6.0×`** | **`$22,654` (`+126.5%`)** | **`$11,082 – $45,209`** | **`96.9%`** | **`61.9%`** | **`-23.1%`** |
| **Active Signals — Max Suggested** | `12.0×` | `$42,618` (`+326.2%`) | `$10,087 – $169,147` | `95.2%` | `81.2%` | `-42.7%` |
| **Active Signals — Unlevered** | `1.0×` | `$11,614` (`+16.1%`) | `$10,309 – $13,027` | `98.0%` | `0.0%` | `-4.1%` |
| **All Qualifying S&P 500 (No Active Gate)** | `1.8×` | `$10,694` (`+6.9%`) | `$8,090 – $14,013` | `65.4%` | `0.0%` | `-13.6%` |

> **Why Half-Kelly (`~6.0×`) + Active Gate stands out:** Dropping the Active Signal gate cuts median growth to `+6.9%` (`65.4%` profitable), whereas trading only Active Signals at Half-Kelly (`0.5×` suggested max leverage) delivers a **`96.9%` profit probability** while keeping median drawdown nearly half of full `12.0×` leverage.

---

## How NewsTrader Works

<p align="center">
  <img src="assets/how_newstrader_works.png" alt="NewsTrader v3 End-to-End Architecture" width="100%">
</p>

1. **Night-Before Catalyst Discovery (`sources/`):**
   - Pulls **13 tech/PR/finance RSS feeds** (TechCrunch, The Verge, Ars Technica, VentureBeat, 9to5Mac, 9to5Google, Engadget, Product Hunt, PR Newswire Tech & Consumer, GlobeNewswire Tech, Yahoo Finance, MarketWatch) plus **SEC EDGAR Form 8-K** filings, **10 subreddits**, **Hacker News Algolia API**, **Bluesky**, **X/Twitter** search, **DuckDuckGo HTML**, and **Google News RSS**.
   - Automatically targets tomorrow's date and jumps **Friday/Saturday runs forward to Monday** for the next US trading session.
2. **Entity Disambiguation & S&P 500 Gate (`analyzer/`):**
   - Rejects stale `"launches tomorrow"` articles, resolves exchange tags, `$CASHTAGS`, disambiguated product/company aliases (avoiding generic words like `"price target"` or `"CPU threads"`), and Yahoo Finance symbol lookups.
   - Filters `scan` and `watch` to the full **503-symbol S&P 500 list** by default (`--all-tickers` opens the full market).
   - Drops extreme-volatility (`ATR ≥ 4.0%`) stocks *after* scoring and **before** applying `max_results`, and prioritizes valid market-data setups ahead of transient Yahoo fetch errors so errors never crowd out real alerts.
3. **Quantitative TP / SL Optimizer (`quant/`):**
   - Fetches `5y` daily OHLCV, `730d` 1h priors, and `60d` 5m bars via thread-local Yahoo Finance sessions (with automatic `429` cookie backoff).
   - Simulates the opening 2-hour window (`0.80×` tight-TP grid, `RR ≥ 0.55`), enforces a 15-minute opening noise floor for SL placement, deducts `0.04%` (`4 bps`) round-trip slippage, and **re-runs the simulation after catalyst TP boosting** so reported win probability and EV always match the printed target.
   - If fewer than `8` qualifying intraday sessions exist, falls back to a daily-ATR bracket marked as a Caution Setup with neutral `50.0%` win probability, `0.0%` EV, and a `1.0x` leverage cap.
4. **Product Favorability % — User-Only Determiner (`analyzer/sentiment.py`):**
   - Computes an informational `0%–100%` favorability score blending **Public View (50%)** and **Wall Street View (50%)**—strictly for trader discretion and **never fed into launch ranking, TP/SL math, or leverage sizing**.
   - Reuses product-specific (non-announcement) posts from the scan pool with whole-word company matching and fetches **Reddit, Hacker News, Bluesky, and DuckDuckGo** product reviews whenever fewer than 3 product-specific posts exist.
   - Pulls **Yahoo Finance `quoteSummary`** analyst recommendations and mean price targets (with automatic `401/403` crumb refresh) plus analyst news scored with phrase & negation handling (`"top pick"`, `"no issues"`, `"not bad"`).

---

## Next-Morning Trading Playbook (9:29 AM – 11:30 AM ET)

<p align="center">
  <img src="assets/trading_playbook.png" alt="NewsTrader v3 Next-Morning Execution Playbook" width="100%">
</p>

**Why these 4 practical rules are built into v3:**
1. **Skip exhaustion gap-ups & deep gap-downs (`[-1.0%, +1.5%]`):** Stocks gapping `> +1.5%` frequently sell off into retail market-open orders (`> +3%` gaps drop to a `36.2%` win rate).
2. **Wait for the `9:35 AM` green candle (`require_open_confirmation=True`):** Entering blindly at `9:30 AM` hurts win rate when sellers control the open (red first 5m bars hit TP only `21.4%` of the time). By `9:35 AM`, if the `9:30–9:35` candle closes green, enter long; otherwise walk away.
3. **Set fill-relative TP/SL brackets:** Terminal execution steps show percentage offsets and relative point distances (`+tp_pct% (~+tp_pts)` / `-sl_pct% (~-sl_pts)`) anchored to your **actual fill** (for both `9:35 AM` and `--blind-open` modes), preventing overnight gaps from inverting a limit target. On `newstrader analyze` for high-beta tickers (`ATR ≥ 4.0%`), a `[!] High-Beta Guardrail` warning caps leverage at `1.0x` while still displaying all execution steps.
4. **2-Hour Hard Time-Stop (`11:30 AM ET`):** Any position still open at `11:30 AM ET` is closed automatically so capital isn't tied up in midday chop.

---

## 25-Year Historical Backtest (2002–2026)

<p align="center">
  <img src="assets/backtest_25y_timeline.png" alt="NewsTrader 25-Year Historical Win Rate (2002-2026)" width="100%">
</p>

<details>
<summary>Backtest Methodology & Chart Reproduction</summary>

- **Zero-Lookahead Walk-Forward:** Both `evaluate_current_intraday` and `backtest_25y_daily_walk_forward` share the same grid/fallback rules (`_grid_config`, `_atr_fallback_tp_sl`), `max_atr_pct=0.040`, and `[-1.0%, +1.5%]` overnight gap limits. Each ticker enters after a `252`-trading-day warmup and re-optimizes every `20` trading days strictly on trailing data.
- **Slippage & Tie-Breaker:** Every simulated trade deducts `0.04%` (`4 bps`) round-trip slippage. Because daily bars lack minute-level sequencing when both TP and SL fall inside `[Low, High]`, charts display the **5m-calibrated** win rate (`56.2%` Active Signals across `33,033` trades; `46.7%` across `181,832` qualifying trade-days) alongside the **worst-case SL-first bound** (`53.1%` / `43.3%`).
- **Universe Coverage:** `74` of `76` mapped benchmark tickers had complete Yahoo daily/intraday data (`EA` and `ROKU` excluded for incomplete history), and `71` stocks had qualifying `< 4.0%` ATR & gap-filtered sessions in the 25-year walk-forward run.
- **Reproduce All 5 Graphics:**
  - Full live re-fetch + benchmark + PNG export: `python3 scripts/generate_backtest_graphics.py` (requires `matplotlib`)
  - Re-render all PNGs from saved JSON: `python3 scripts/generate_backtest_graphics.py --from-json assets/backtest_results.json`

</details>

---

## Example Terminal Output

```text
[1] STOCK: AAPL — Apple Inc. | Current Price: $228.50
------------------------------------------------------------------------
  Product / Catalyst : AirTag 2 (Tomorrow (2026-12-14))
  Confidence / Buzz  : 85% confidence | Buzz 8.4 | Platforms: blog, company_news, social
  Explanation        : Apple schedules AirTag 2 hardware availability for tomorrow morning.

  OPTIMAL TP / STOP LOSS POINTS:
    Take Profit (TP) : +1.60 pts  ->  $230.10  (+0.70%)
    Stop Loss   (SL) : -2.06 pts  ->  $226.44  (-0.90%)
    Metrics          : Win Prob 60.4% | R:R 0.78:1 | EV +0.118%/trade | Avg Time-to-TP ~28m
    Volatility/Lev   : ATR(14) $4.12 | Avg Catalyst Pop +$2.45 | Max Suggested Lev 12.0x (145d intraday backtest)

  STRATEGY EXECUTION STEPS:
    1. Pre-Open Gap Check  : At 9:29 AM ET, confirm overnight gap from $228.50 is within [-1.0%, +1.5%]; skip big gaps.
    2. 9:35 AM Confirm     : Wait out 9:30-9:35 AM ET. Enter LONG at 9:35 only if the first 5m candle closes green (skip red opens).
    3. Bracket Order       : Enter up to 12.0x lev; set TP +0.70% (~+$1.60) & SL -0.90% (~-$2.06) from 9:35 fill.
    4. 2-Hour Time-Stop    : Exit any remaining shares at 11:30 AM ET if neither TP nor SL has hit.

  PRODUCT FAVORABILITY (User Determiner — Not Used in Algo):
    Overall Score    : 74.5%  (Public: 72.0% | Wall St: 77.0% | 48 signals)
    Wall St Ratings  : Buy — 28 Buy / 7 Hold / 2 Sell — Avg Target $248.00 (+8.5% vs spot)
    Public View      : Positive community reaction across 8 posts/reviews (9 positive vs 2 negative signals)...
    Wall St View     : Analyst consensus: Buy — 28 Buy / 7 Hold / 2 Sell...
    Why This Score   : Overall favorability is 74.5%: Positive public sentiment (72.0%) combined with bullish Wall Street outlook (77.0%).
```

---

## Setup & Installation

Run the one-time setup script from the repository root:

```bash
./setup.sh
```

This creates an isolated `.venv`, installs dependencies from [`pyproject.toml`](pyproject.toml), and installs the `newstrader` CLI entrypoint.

- Direct install alternative: `pip3 install -e .`
- Enable optional **Gemini 4 Hydrogen** launch & favorability summaries: `pip3 install -e ".[ai]"` and set `GEMINI_API_KEY` in `.env`

---

## CLI Usage

### 1. Run an Immediate Night-Before Scan (`scan`)

```bash
newstrader scan
newstrader scan -q "AI chip" --all-tickers
newstrader scan --blind-open --max-atr 0.06
newstrader scan --legacy-tp --json-output --no-notify
```

| Flag | Description |
| --- | --- |
| `-q, --query TEXT` | Extra search query or sector keyword |
| `--min-confidence FLOAT` | Minimum launch confidence (`0.0–1.0`) |
| `--max-results INT` | Maximum alerts to return after high-ATR filtering |
| `--sp500-only / --all-tickers` | Restrict alerts to S&P 500 constituents (default) or include all stocks |
| `--tight-tp / --legacy-tp` | Use v3 tight-TP grid (`0.80×`, default) or legacy v1 grid |
| `--confirm-935 / --blind-open` | Require `9:30–9:35` green candle & gap limits (default) or open at `9:30` |
| `--max-atr FLOAT` | Max 14-day ATR% allowed in `scan` (default `0.04` = `4.0%`) |
| `--json-output` | Print structured JSON instead of formatted terminal cards |
| `--notify / --no-notify` | Toggle macOS notification banner on alerts (default on) |

### 2. Analyze Any Specific Ticker (`analyze`)

```bash
newstrader analyze MSFT -e "Copilot hardware launch"
newstrader analyze NVDA --blind-open --json-output
```

Supports `-e/--event`, `--confirm-935/--blind-open`, `--tight-tp/--legacy-tp`, and `--json-output`. High-beta stocks (`ATR ≥ 4.0%`) are **not** dropped on `analyze`; instead, leverage is capped at `1.0x` alongside the `[!] High-Beta Guardrail` warning and full step-by-step rules.

### 3. Nightly Scheduled Watch (`watch`)

```bash
newstrader watch --time 20:00
newstrader watch --time 20:00 --all-tickers --run-now
```

Sleeps in bounded intervals and re-checks local wall-clock time so Daylight Saving Time switches never shift the trigger hour. Supports `--time`, `--run-now`, `--min-confidence`, `--sp500-only/--all-tickers`, `--tight-tp/--legacy-tp`, `--confirm-935/--blind-open`, and `--max-atr`.

---

## Environment Configuration

Copy [`.env.example`](.env.example) to `.env` to override defaults permanently (no keys required to run):

| Variable | Code Default | `.env.example` | Purpose |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | unset | empty | Enables optional `gemini-4-hydrogen` launch & favorability summaries |
| `NEWSTRADER_MIN_CONFIDENCE` | `0.40` | `0.45` | Minimum launch confidence threshold |
| `NEWSTRADER_WATCH_TIME` | `20:00` | `20:00` | Daily 24-hour `watch` scan time |
| `NEWSTRADER_MAX_RESULTS` | `10` | `10` | Maximum alerts returned per scan |
| `NEWSTRADER_NOTIFY_MACOS` | `true` | `true` | Send macOS notifications on alerts |
| `NEWSTRADER_SP500_ONLY` | `true` | `true` | Limit `scan` / `watch` alerts to S&P 500 stocks |
| `NEWSTRADER_EXTENDED_RESOURCES` | `true` | `true` | Include `5y` daily + `730d` 1h priors alongside `60d` 5m bars |
| `NEWSTRADER_TIGHT_TP_MODE` | `true` | `true` | Enable `0.80×` tight-TP grid and up to `12.0x` Active Signal leverage |
| `NEWSTRADER_OPEN_CONFIRMATION` | `true` | `true` | Enforce `9:35 AM` green candle & overnight gap limits |
| `NEWSTRADER_MAX_ATR_PCT` | `0.040` | `0.040` | High-beta ATR(14) cutoff (`4.0%`) |
| `NEWSTRADER_MIN_GAP_PCT` | `-0.010` | `-0.010` | Minimum acceptable overnight gap (`-1.0%`) |
| `NEWSTRADER_MAX_GAP_PCT` | `0.015` | `0.015` | Maximum acceptable overnight gap (`+1.5%`) |

---

## Running Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

> **Disclaimer:** NewsTrader is an informational research and quantitative backtesting tool, not financial advice. Backtested performance uses historical data and simulated slippage and does not guarantee future live trading results. Use high leverage with strict risk controls.
