"""Market data retrieval and quantitative TP/SL optimization."""

from newstrader.quant.market_data import MarketSnapshot, fetch_market_snapshot
from newstrader.quant.optimizer import optimize_tp_sl

__all__ = ["MarketSnapshot", "fetch_market_snapshot", "optimize_tp_sl"]
