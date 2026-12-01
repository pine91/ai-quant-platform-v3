from mcp.server.fastmcp import FastMCP

from ..markets import Market
from ..timeframes import Timeframe
from .schemas import Symbol
from .tools import market_snapshot

mcp = FastMCP("quant-market-data")


@mcp.tool()
async def get_market_snapshot(market: Market, symbol: Symbol, timeframe: Timeframe = Timeframe.D1) -> dict:
    """Read regular-session candle data and the change from the preceding candle."""
    return await market_snapshot.ainvoke({"market": market, "symbol": symbol, "timeframe": timeframe})


if __name__ == "__main__":
    mcp.run(transport="stdio")
