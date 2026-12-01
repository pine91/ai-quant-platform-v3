import argparse
import asyncio
import os

import httpx
from fastapi import APIRouter, HTTPException

from .schemas import ResearchRequest, ResearchResponse

router = APIRouter()


def settings():
    from langchain_openai import ChatOpenAI, OpenAIEmbeddings
    from qdrant_client import AsyncQdrantClient

    model = ChatOpenAI(
        model=os.environ["RESEARCH_MODEL"],
        base_url=os.environ["RESEARCH_MODEL_URL"],
        api_key=os.getenv("RESEARCH_MODEL_KEY", "local"),
        temperature=0,
        timeout=45,
        max_tokens=350,
        max_retries=0,
    )
    embeddings = OpenAIEmbeddings(
        model=os.environ["RESEARCH_EMBED_MODEL"],
        base_url=os.environ["RESEARCH_EMBED_URL"],
        api_key=os.getenv("RESEARCH_EMBED_KEY", "local"),
        check_embedding_ctx_length=False,
        request_timeout=25,
        max_retries=0,
    )
    client = AsyncQdrantClient(
        url=os.environ["RESEARCH_QDRANT_URL"],
        api_key=os.getenv("RESEARCH_QDRANT_KEY"),
        timeout=10,
    )
    return model, embeddings, client


@router.post("/api/research", operation_id="researchMarket", response_model=ResearchResponse)
async def research_market(request: ResearchRequest) -> ResearchResponse:
    if os.getenv("RESEARCH_ENABLED") != "true":
        raise HTTPException(503, "Research is disabled")
    from openai import OpenAIError
    from qdrant_client.http.exceptions import ApiException

    from .graph import build_graph
    from .tools import market_snapshot, retrieve

    async def market(request):
        try:
            return await market_snapshot.ainvoke(request.model_dump(exclude={"question"}))
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            return {}

    try:
        model, embeddings, client = settings()
        try:
            graph = build_graph(model, market, lambda question: retrieve(client, embeddings, question))
            result = await asyncio.wait_for(
                graph.ainvoke({"request": request, "evidence": []}), timeout=110
            )
            return result["result"]
        finally:
            await client.close()
    except KeyError as exc:
        raise HTTPException(503, "Research configuration is incomplete") from exc
    except (TimeoutError, OpenAIError, ApiException, httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "Research provider could not complete the request") from exc


async def initialize_index():
    from .tools import index_documents

    _, embeddings, client = settings()
    try:
        await index_documents(client, embeddings)
    finally:
        await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["index"])
    parser.parse_args()
    asyncio.run(initialize_index())
