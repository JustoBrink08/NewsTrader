"""Resolve company names, product names, and cashtags to publicly traded stock tickers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import quote_plus

from newstrader.sources.base import create_session


@dataclass(frozen=True)
class TickerInfo:
    ticker: str
    company_name: str
    exchange: str = ""


# Curated high-signal map: alias (lowercase) -> TickerInfo
# Covers public companies + their major flagship products/platforms/subsidiaries.
KNOWN_ENTITIES: dict[str, TickerInfo] = {
    # Mega-cap Tech & AI
    "apple": TickerInfo("AAPL", "Apple Inc.", "NASDAQ"),
    "iphone": TickerInfo("AAPL", "Apple Inc.", "NASDAQ"),
    "ipad": TickerInfo("AAPL", "Apple Inc.", "NASDAQ"),
    "macbook": TickerInfo("AAPL", "Apple Inc.", "NASDAQ"),
    "vision pro": TickerInfo("AAPL", "Apple Inc.", "NASDAQ"),
    "airpods": TickerInfo("AAPL", "Apple Inc.", "NASDAQ"),
    "apple watch": TickerInfo("AAPL", "Apple Inc.", "NASDAQ"),
    "ios ": TickerInfo("AAPL", "Apple Inc.", "NASDAQ"),
    "macos": TickerInfo("AAPL", "Apple Inc.", "NASDAQ"),
    "nvidia": TickerInfo("NVDA", "NVIDIA Corporation", "NASDAQ"),
    "geforce": TickerInfo("NVDA", "NVIDIA Corporation", "NASDAQ"),
    "rtx ": TickerInfo("NVDA", "NVIDIA Corporation", "NASDAQ"),
    "blackwell": TickerInfo("NVDA", "NVIDIA Corporation", "NASDAQ"),
    "cuda": TickerInfo("NVDA", "NVIDIA Corporation", "NASDAQ"),
    "microsoft": TickerInfo("MSFT", "Microsoft Corporation", "NASDAQ"),
    "copilot": TickerInfo("MSFT", "Microsoft Corporation", "NASDAQ"),
    "azure": TickerInfo("MSFT", "Microsoft Corporation", "NASDAQ"),
    "xbox": TickerInfo("MSFT", "Microsoft Corporation", "NASDAQ"),
    "surface pro": TickerInfo("MSFT", "Microsoft Corporation", "NASDAQ"),
    "surface laptop": TickerInfo("MSFT", "Microsoft Corporation", "NASDAQ"),
    "microsoft surface": TickerInfo("MSFT", "Microsoft Corporation", "NASDAQ"),
    "windows 11": TickerInfo("MSFT", "Microsoft Corporation", "NASDAQ"),
    "alphabet": TickerInfo("GOOGL", "Alphabet Inc.", "NASDAQ"),
    "google": TickerInfo("GOOGL", "Alphabet Inc.", "NASDAQ"),
    "pixel": TickerInfo("GOOGL", "Alphabet Inc.", "NASDAQ"),
    "gemini": TickerInfo("GOOGL", "Alphabet Inc.", "NASDAQ"),
    "waymo": TickerInfo("GOOGL", "Alphabet Inc.", "NASDAQ"),
    "youtube": TickerInfo("GOOGL", "Alphabet Inc.", "NASDAQ"),
    "android": TickerInfo("GOOGL", "Alphabet Inc.", "NASDAQ"),
    "amazon": TickerInfo("AMZN", "Amazon.com, Inc.", "NASDAQ"),
    "aws": TickerInfo("AMZN", "Amazon.com, Inc.", "NASDAQ"),
    "kindle": TickerInfo("AMZN", "Amazon.com, Inc.", "NASDAQ"),
    "alexa": TickerInfo("AMZN", "Amazon.com, Inc.", "NASDAQ"),
    "amazon ring": TickerInfo("AMZN", "Amazon.com, Inc.", "NASDAQ"),
    "ring doorbell": TickerInfo("AMZN", "Amazon.com, Inc.", "NASDAQ"),
    "meta platforms": TickerInfo("META", "Meta Platforms, Inc.", "NASDAQ"),
    "meta quest": TickerInfo("META", "Meta Platforms, Inc.", "NASDAQ"),
    "ray-ban meta": TickerInfo("META", "Meta Platforms, Inc.", "NASDAQ"),
    "instagram": TickerInfo("META", "Meta Platforms, Inc.", "NASDAQ"),
    "whatsapp": TickerInfo("META", "Meta Platforms, Inc.", "NASDAQ"),
    "meta threads": TickerInfo("META", "Meta Platforms, Inc.", "NASDAQ"),
    "threads app": TickerInfo("META", "Meta Platforms, Inc.", "NASDAQ"),
    "tesla": TickerInfo("TSLA", "Tesla, Inc.", "NASDAQ"),
    "cybertruck": TickerInfo("TSLA", "Tesla, Inc.", "NASDAQ"),
    "robotaxi": TickerInfo("TSLA", "Tesla, Inc.", "NASDAQ"),
    "optimus": TickerInfo("TSLA", "Tesla, Inc.", "NASDAQ"),
    "model y": TickerInfo("TSLA", "Tesla, Inc.", "NASDAQ"),
    "model 3": TickerInfo("TSLA", "Tesla, Inc.", "NASDAQ"),
    # Semiconductors & Hardware
    "amd": TickerInfo("AMD", "Advanced Micro Devices, Inc.", "NASDAQ"),
    "ryzen": TickerInfo("AMD", "Advanced Micro Devices, Inc.", "NASDAQ"),
    "radeon": TickerInfo("AMD", "Advanced Micro Devices, Inc.", "NASDAQ"),
    "epyc": TickerInfo("AMD", "Advanced Micro Devices, Inc.", "NASDAQ"),
    "intel": TickerInfo("INTC", "Intel Corporation", "NASDAQ"),
    "core ultra": TickerInfo("INTC", "Intel Corporation", "NASDAQ"),
    "gaudi": TickerInfo("INTC", "Intel Corporation", "NASDAQ"),
    "qualcomm": TickerInfo("QCOM", "QUALCOMM Incorporated", "NASDAQ"),
    "snapdragon": TickerInfo("QCOM", "QUALCOMM Incorporated", "NASDAQ"),
    "broadcom": TickerInfo("AVGO", "Broadcom Inc.", "NASDAQ"),
    "micron": TickerInfo("MU", "Micron Technology, Inc.", "NASDAQ"),
    "arm holdings": TickerInfo("ARM", "Arm Holdings plc", "NASDAQ"),
    "tsmc": TickerInfo("TSM", "Taiwan Semiconductor Manufacturing", "NYSE"),
    "asml": TickerInfo("ASML", "ASML Holding N.V.", "NASDAQ"),
    "dell": TickerInfo("DELL", "Dell Technologies Inc.", "NYSE"),
    "hp inc": TickerInfo("HPQ", "HP Inc.", "NYSE"),
    "supermicro": TickerInfo("SMCI", "Super Micro Computer, Inc.", "NASDAQ"),
    "garmin": TickerInfo("GRMN", "Garmin Ltd.", "NYSE"),
    "sonos": TickerInfo("SONO", "Sonos, Inc.", "NASDAQ"),
    "roku": TickerInfo("ROKU", "Roku, Inc.", "NASDAQ"),
    "logitech": TickerInfo("LOGI", "Logitech International S.A.", "NASDAQ"),
    # Gaming & Consumer Electronics
    "sony": TickerInfo("SONY", "Sony Group Corporation", "NYSE"),
    "playstation": TickerInfo("SONY", "Sony Group Corporation", "NYSE"),
    "ps5": TickerInfo("SONY", "Sony Group Corporation", "NYSE"),
    "nintendo": TickerInfo("NTDOY", "Nintendo Co., Ltd.", "OTC"),
    "switch 2": TickerInfo("NTDOY", "Nintendo Co., Ltd.", "OTC"),
    "take-two": TickerInfo("TTWO", "Take-Two Interactive Software", "NASDAQ"),
    "rockstar games": TickerInfo("TTWO", "Take-Two Interactive Software", "NASDAQ"),
    "electronic arts": TickerInfo("EA", "Electronic Arts Inc.", "NASDAQ"),
    "roblox": TickerInfo("RBLX", "Roblox Corporation", "NYSE"),
    "unity": TickerInfo("U", "Unity Software Inc.", "NYSE"),
    # Enterprise Software, Cloud, Cybersecurity, Fintech
    "palantir": TickerInfo("PLTR", "Palantir Technologies Inc.", "NASDAQ"),
    "snowflake": TickerInfo("SNOW", "Snowflake Inc.", "NYSE"),
    "crowdstrike": TickerInfo("CRWD", "CrowdStrike Holdings, Inc.", "NASDAQ"),
    "cloudflare": TickerInfo("NET", "Cloudflare, Inc.", "NYSE"),
    "datadog": TickerInfo("DDOG", "Datadog, Inc.", "NASDAQ"),
    "salesforce": TickerInfo("CRM", "Salesforce, Inc.", "NYSE"),
    "adobe": TickerInfo("ADBE", "Adobe Inc.", "NASDAQ"),
    "oracle": TickerInfo("ORCL", "Oracle Corporation", "NYSE"),
    "ibm": TickerInfo("IBM", "International Business Machines", "NYSE"),
    "servicenow": TickerInfo("NOW", "ServiceNow, Inc.", "NYSE"),
    "shopify": TickerInfo("SHOP", "Shopify Inc.", "NYSE"),
    "coinbase": TickerInfo("COIN", "Coinbase Global, Inc.", "NASDAQ"),
    "robinhood": TickerInfo("HOOD", "Robinhood Markets, Inc.", "NASDAQ"),
    "paypal": TickerInfo("PYPL", "PayPal Holdings, Inc.", "NASDAQ"),
    "venmo": TickerInfo("PYPL", "PayPal Holdings, Inc.", "NASDAQ"),
    "cash app": TickerInfo("XYZ", "Block, Inc.", "NYSE"),
    "block, inc": TickerInfo("XYZ", "Block, Inc.", "NYSE"),
    "sofi": TickerInfo("SOFI", "SoFi Technologies, Inc.", "NASDAQ"),
    "affirm": TickerInfo("AFRM", "Affirm Holdings, Inc.", "NASDAQ"),
    "applovin": TickerInfo("APP", "AppLovin Corporation", "NASDAQ"),
    "figma": TickerInfo("FIG", "Figma, Inc.", "NYSE"),
    # Media, Streaming, Consumer, Auto, Aerospace, Biotech
    "netflix": TickerInfo("NFLX", "Netflix, Inc.", "NASDAQ"),
    "disney": TickerInfo("DIS", "The Walt Disney Company", "NYSE"),
    "spotify": TickerInfo("SPOT", "Spotify Technology S.A.", "NYSE"),
    "snapchat": TickerInfo("SNAP", "Snap Inc.", "NYSE"),
    "reddit": TickerInfo("RDDT", "Reddit, Inc.", "NYSE"),
    "uber": TickerInfo("UBER", "Uber Technologies, Inc.", "NYSE"),
    "lyft": TickerInfo("LYFT", "Lyft, Inc.", "NASDAQ"),
    "airbnb": TickerInfo("ABNB", "Airbnb, Inc.", "NASDAQ"),
    "doordash": TickerInfo("DASH", "DoorDash, Inc.", "NASDAQ"),
    "rivian": TickerInfo("RIVN", "Rivian Automotive, Inc.", "NASDAQ"),
    "lucid": TickerInfo("LCID", "Lucid Group, Inc.", "NASDAQ"),
    "ford": TickerInfo("F", "Ford Motor Company", "NYSE"),
    "general motors": TickerInfo("GM", "General Motors Company", "NYSE"),
    "boeing": TickerInfo("BA", "The Boeing Company", "NYSE"),
    "rocket lab": TickerInfo("RKLB", "Rocket Lab USA, Inc.", "NASDAQ"),
    "eli lilly": TickerInfo("LLY", "Eli Lilly and Company", "NYSE"),
    "novo nordisk": TickerInfo("NVO", "Novo Nordisk A/S", "NYSE"),
    "pfizer": TickerInfo("PFE", "Pfizer Inc.", "NYSE"),
    "moderna": TickerInfo("MRNA", "Moderna, Inc.", "NASDAQ"),
    "amgen": TickerInfo("AMGN", "Amgen Inc.", "NASDAQ"),
    "gilead": TickerInfo("GILD", "Gilead Sciences, Inc.", "NASDAQ"),
    "vertex": TickerInfo("VRTX", "Vertex Pharmaceuticals", "NASDAQ"),
    "nike": TickerInfo("NKE", "NIKE, Inc.", "NYSE"),
    "lululemon": TickerInfo("LULU", "lululemon athletica inc.", "NASDAQ"),
    "starbucks": TickerInfo("SBUX", "Starbucks Corporation", "NASDAQ"),
    "mcdonald": TickerInfo("MCD", "McDonald's Corporation", "NYSE"),
    "walmart": TickerInfo("WMT", "Walmart Inc.", "NYSE"),
    "target corp": TickerInfo("TGT", "Target Corporation", "NYSE"),
    "target store": TickerInfo("TGT", "Target Corporation", "NYSE"),
    "costco": TickerInfo("COST", "Costco Wholesale Corporation", "NASDAQ"),
}

_CASHTAG_RE = re.compile(r"(?<![A-Za-z0-9])\$([A-Z]{1,5})(?![A-Za-z0-9])")
_EXCHANGE_TAG_RE = re.compile(
    r"\b(?:NASDAQ|NYSE|AMEX|NYSEARCA)\s*:\s*([A-Z]{1,5})\b", re.IGNORECASE
)
_NOISE_CASHTAGS = {"USD", "EUR", "GBP", "CAD", "AUD", "BTC", "ETH", "SOL", "DOGE", "CEO", "IPO", "AI", "US"}

# Full S&P 500 constituent symbol set
SP500_KNOWN_TICKERS: frozenset[str] = frozenset(
    {
        "A", "AAPL", "ABBV", "ABNB", "ABT", "ACGL", "ACN", "ADBE", "ADI", "ADM", "ADP", "ADSK",
        "AEE", "AEP", "AFL", "AIG", "AIZ", "AJG", "AKAM", "ALB", "ALGN", "ALL", "ALLE", "AMAT",
        "AMCR", "AMD", "AME", "AMGN", "AMP", "AMT", "AMZN", "ANET", "AON", "AOS", "APA", "APD",
        "APH", "APO", "APP", "APTV", "ARE", "ARES", "ATO", "AVGO", "AVY", "AWK", "AXON", "AXP",
        "AZO", "BA", "BAC", "BALL", "BAX", "BBY", "BDX", "BE", "BEN", "BF-B", "BG", "BIIB",
        "BKNG", "BKR", "BLK", "BMY", "BNY", "BR", "BRK-B", "BRO", "BSX", "BX", "BXP", "C",
        "CAH", "CARR", "CASY", "CAT", "CB", "CBOE", "CBRE", "CCI", "CCL", "CDNS", "CDW", "CEG",
        "CF", "CFG", "CHD", "CHRW", "CHTR", "CI", "CIEN", "CINF", "CL", "CLX", "CMCSA", "CME",
        "CMG", "CMI", "CMS", "CNC", "CNP", "COF", "COHR", "COIN", "COO", "COP", "COR", "COST",
        "CPAY", "CPRT", "CPT", "CRH", "CRL", "CRM", "CRWD", "CSCO", "CSGP", "CSX", "CTAS", "CTSH",
        "CVNA", "CVS", "CVX", "D", "DAL", "DASH", "DD", "DDOG", "DE", "DECK", "DELL", "DG",
        "DGX", "DHI", "DHR", "DIS", "DLR", "DLTR", "DOC", "DOV", "DOW", "DPZ", "DRI", "DTE",
        "DUK", "DVA", "DVN", "DXCM", "EBAY", "ECHO", "ECL", "ED", "EFX", "EG", "EIX", "EL",
        "ELV", "EME", "EMR", "EOG", "EQIX", "EQT", "ERIE", "ES", "ESS", "ETN", "ETR", "EVRG",
        "EW", "EXC", "EXE", "EXPD", "EXPE", "EXR", "F", "FANG", "FAST", "FCX", "FDS", "FDX",
        "FDXF", "FE", "FERG", "FFIV", "FICO", "FIS", "FISV", "FITB", "FIX", "FLEX", "FOX", "FOXA",
        "FRT", "FSLR", "FTNT", "FTV", "GD", "GDDY", "GE", "GEHC", "GEN", "GEV", "GILD", "GIS",
        "GL", "GLW", "GM", "GNRC", "GOOG", "GOOGL", "GPC", "GPN", "GRMN", "GS", "GWW", "HAL",
        "HAS", "HBAN", "HCA", "HD", "HIG", "HII", "HLT", "HON", "HONA", "HOOD", "HPE", "HPQ",
        "HRL", "HSIC", "HST", "HSY", "HUBB", "HUM", "HWM", "IBKR", "IBM", "ICE", "IDXX", "IEX",
        "IFF", "ILMN", "INCY", "INTC", "INTU", "INVH", "IP", "IQV", "IR", "IRM", "ISRG", "IT",
        "ITW", "IVZ", "J", "JBHT", "JBL", "JCI", "JKHY", "JNJ", "JPM", "KDP", "KEY", "KEYS",
        "KHC", "KIM", "KKR", "KLAC", "KMB", "KMI", "KO", "KR", "L", "LDOS", "LEN", "LH",
        "LHX", "LII", "LIN", "LITE", "LLY", "LMT", "LNT", "LOW", "LRCX", "LULU", "LUV", "LVS",
        "LYB", "LYV", "MA", "MAA", "MAR", "MAS", "MCD", "MCHP", "MCK", "MCO", "MDLZ", "MDT",
        "MET", "META", "MGM", "MKC", "MLM", "MMM", "MNST", "MO", "MOS", "MPC", "MPWR", "MRK",
        "MRNA", "MRSH", "MRVL", "MS", "MSCI", "MSFT", "MSI", "MTB", "MTD", "MU", "NCLH", "NDAQ",
        "NDSN", "NEE", "NEM", "NFLX", "NI", "NKE", "NOC", "NOW", "NRG", "NSC", "NTAP", "NTRS",
        "NUE", "NVDA", "NVR", "NWS", "NWSA", "NXPI", "O", "ODFL", "OKE", "OKTA", "OMC", "ON",
        "ORCL", "ORLY", "OTIS", "OXY", "P", "PANW", "PAYX", "PCAR", "PCG", "PEG", "PEP", "PFE",
        "PFG", "PG", "PGR", "PH", "PHM", "PKG", "PLD", "PLTR", "PM", "PNC", "PNR", "PNW",
        "PODD", "PPG", "PPL", "PRU", "PSA", "PSX", "PTC", "PWR", "PYPL", "Q", "QCOM", "RCL",
        "RDDT", "REG", "REGN", "RF", "RJF", "RKT", "RL", "RMD", "ROK", "ROL", "ROP", "ROST",
        "RSG", "RTX", "RVTY", "SBAC", "SBUX", "SCHW", "SHW", "SJM", "SKYD", "SLB", "SMCI", "SN",
        "SNA", "SNDK", "SNPS", "SO", "SOLV", "SPG", "SPGI", "SRE", "STE", "STLD", "STT", "STX",
        "STZ", "SW", "SWK", "SWKS", "SYF", "SYK", "SYY", "T", "TDG", "TDY", "TEL", "TER",
        "TFC", "TGT", "TJX", "TKO", "TMO", "TMUS", "TPL", "TPR", "TRGP", "TRMB", "TROW", "TRV",
        "TSCO", "TSLA", "TSN", "TT", "TTWO", "TWLO", "TXN", "TXT", "TYL", "UAL", "UBER", "UDR",
        "UHS", "ULTA", "UNH", "UNP", "UPS", "URI", "USB", "V", "VEEV", "VICI", "VLO", "VLTO",
        "VMC", "VMRK", "VRSK", "VRSN", "VRT", "VRTX", "VST", "VTR", "VTRS", "VYLR", "VZ", "WAB",
        "WAT", "WDAY", "WDC", "WEC", "WELL", "WFC", "WM", "WMB", "WMT", "WRB", "WSM", "WST",
        "WTW", "WY", "WYNN", "XEL", "XOM", "XYL", "XYZ", "YUM", "ZBH", "ZBRA", "ZTS",
    }
)

_COMPILED_ENTITY_PATTERNS: list[tuple[re.Pattern[str], TickerInfo]] = [
    (
        re.compile(r"(?<![a-z0-9])" + re.escape(alias.strip()) + r"(?![a-z0-9])"),
        KNOWN_ENTITIES[alias],
    )
    for alias in sorted(KNOWN_ENTITIES.keys(), key=len, reverse=True)
]


def is_sp500_ticker(ticker: str) -> bool:
    """Return True if ticker is a known S&P 500 constituent."""
    return ticker.strip().upper() in SP500_KNOWN_TICKERS


@lru_cache(maxsize=256)
def lookup_ticker_yahoo(query: str) -> TickerInfo | None:
    """Resolve a ticker symbol or company name using known map + Yahoo Finance search API."""
    clean = query.strip()
    if not clean or len(clean) < 2:
        return None

    upper = clean.upper()
    for known in KNOWN_ENTITIES.values():
        if known.ticker == upper:
            return known

    from newstrader.quant.market_data import _get_yahoo_session

    session = _get_yahoo_session()
    url = f"https://query2.finance.yahoo.com/v1/finance/search?q={quote_plus(clean)}&quotesCount=5&newsCount=0"
    try:
        resp = session.get(url, timeout=8.0)
        if resp.status_code != 200:
            return None
        quotes = resp.json().get("quotes", [])
        for q in quotes:
            qtype = (q.get("quoteType") or "").upper()
            symbol = (q.get("symbol") or "").upper()
            exchange = q.get("exchDisp") or q.get("exchange") or ""
            shortname = q.get("shortname") or q.get("longname") or symbol
            if qtype == "EQUITY" and symbol and "." not in symbol and len(symbol) <= 5:
                return TickerInfo(ticker=symbol, company_name=shortname, exchange=exchange)
        # Fallback if only international/OTC ticker matched
        for q in quotes:
            qtype = (q.get("quoteType") or "").upper()
            symbol = (q.get("symbol") or "").upper()
            shortname = q.get("shortname") or q.get("longname") or symbol
            exchange = q.get("exchDisp") or q.get("exchange") or ""
            if qtype == "EQUITY" and symbol:
                return TickerInfo(ticker=symbol, company_name=shortname, exchange=exchange)
    except Exception:
        return None
    return None


def _extract_company_candidates(text: str) -> list[str]:
    """Extract likely company names from PR/news headlines like 'Acme Corp Launches...'."""
    patterns = [
        r"^([A-Z][A-Za-z0-9&.\-']+(?:\s+[A-Z][A-Za-z0-9&.\-']+){0,3})\s+(?:launches|announces|unveils|releases|introduces|to launch|will launch|set to launch|debuts)",
        r"([A-Z][A-Za-z0-9&.\-']+(?:\s+(?:Inc\.|Corp\.|Corporation|Technologies|Labs|Holdings|Group|Systems|Therapeutics|Pharmaceuticals)))",
    ]
    found: list[str] = []
    for pat in patterns:
        for m in re.finditer(pat, text):
            cand = m.group(1).strip(" ,.-:")
            if len(cand) >= 3 and cand.lower() not in {"the", "new", "this", "here", "why", "how"}:
                found.append(cand)
    return found


def resolve_ticker_from_text(
    title: str,
    snippet: str = "",
    allow_remote_lookup: bool = True,
) -> TickerInfo | None:
    """Resolve text from a post or article to a publicly traded TickerInfo if possible."""
    combined = f"{title} {snippet}".strip()
    lower = f" {combined.lower()} "

    # 1. Explicit exchange tag: (NASDAQ: NVDA) or NYSE: PLTR
    ex_match = _EXCHANGE_TAG_RE.search(combined)
    if ex_match:
        sym = ex_match.group(1).upper()
        if allow_remote_lookup:
            info = lookup_ticker_yahoo(sym)
            if info:
                return info
        return TickerInfo(ticker=sym, company_name=sym)

    # 2. Explicit cashtag: $AAPL, $NVDA
    for m in _CASHTAG_RE.finditer(combined):
        sym = m.group(1).upper()
        if sym in _NOISE_CASHTAGS:
            continue
        # Check known entities first
        for known in KNOWN_ENTITIES.values():
            if known.ticker == sym:
                return known
        if allow_remote_lookup:
            info = lookup_ticker_yahoo(sym)
            if info and info.ticker == sym:
                return info

    # 3. Known company/product alias matching (precompiled, longest aliases first)
    for pat, info in _COMPILED_ENTITY_PATTERNS:
        if pat.search(lower):
            return info

    # 4. Heuristic company-name extraction + Yahoo Finance lookup (for smaller-cap PR announcements)
    if allow_remote_lookup:
        for company_cand in _extract_company_candidates(title)[:2]:
            info = lookup_ticker_yahoo(company_cand)
            if info:
                # Verify first word of company candidate shares prefix with resolved name to avoid garbage matches
                first_word = company_cand.split()[0].lower().rstrip(".,")
                if len(first_word) >= 4 and first_word in info.company_name.lower():
                    return info

    return None
