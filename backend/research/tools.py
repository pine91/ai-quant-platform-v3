import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from langchain_core.tools import tool
from qdrant_client import AsyncQdrantClient, models

from ..market_data import candles
from ..markets import Instrument, Market
from ..timeframes import Timeframe
from .schemas import Evidence

COLLECTION = "quant_knowledge_v1"
DOCUMENTS = json.loads(Path(__file__).with_name("knowledge.json").read_text(encoding="utf-8"))


@tool
async def market_snapshot(market: Market, symbol: str, timeframe: Timeframe,
                          session: Literal["regular", "pre", "post"] = "regular") -> dict:
    """Read the most recent candle and change from the previous candle."""
    instrument = Instrument(market=market, symbol=symbol)
    rows = sorted(await candles(instrument, timeframe, session=session), key=lambda row: row["time"])
    if not rows:
        return {}
    latest = rows[-1]
    close = latest["close"]
    if not math.isfinite(close):
        return {}
    previous = rows[-2]["close"] if len(rows) > 1 else None
    change = (close / previous - 1) * 100 if previous and math.isfinite(previous) else None
    return {
        "market": market.value,
        "symbol": symbol.upper(),
        "currency": instrument.currency,
        "timeframe": timeframe.value,
        "session": session,
        "candle_time_utc": datetime.fromtimestamp(latest["time"], timezone.utc).isoformat(),
        "close": float(f"{close:.10g}"),
        "change_pct": round(change, 4) if change is not None and math.isfinite(change) else None,
    }


async def index_documents(client: AsyncQdrantClient, embeddings) -> None:
    vectors = await embeddings.aembed_documents([doc["text"] for doc in DOCUMENTS])
    if not await client.collection_exists(COLLECTION):
        await client.create_collection(
            COLLECTION, vectors_config=models.VectorParams(
                size=len(vectors[0]), distance=models.Distance.COSINE
            )
        )
    await client.upsert(
        COLLECTION,
        points=[
            models.PointStruct(id=str(uuid5(NAMESPACE_URL, doc["id"])), vector=vector, payload=doc)
            for doc, vector in zip(DOCUMENTS, vectors, strict=True)
        ],
        wait=True,
    )


async def retrieve(client: AsyncQdrantClient, embeddings, question: str) -> list[Evidence]:
    result = await client.query_points(
        COLLECTION,
        query=await embeddings.aembed_query(question),
        limit=3,
        score_threshold=0.3,
        with_payload=True,
    )
    return [Evidence(id=point.payload["id"], text=point.payload["text"]) for point in result.points]
