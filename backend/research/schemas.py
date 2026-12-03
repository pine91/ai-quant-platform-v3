from typing import Literal

from pydantic import BaseModel, Field, StringConstraints
from typing_extensions import Annotated

from ..markets import Market
from ..timeframes import Timeframe

Symbol = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9.-]{0,31}$")]


class ResearchRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    market: Market
    symbol: Symbol
    timeframe: Timeframe = Timeframe.D1
    session: Literal["regular", "pre", "post"] = "regular"


class Evidence(BaseModel):
    id: str
    text: str


class Source(Evidence):
    url: str | None = None
    as_of: str
    title: str


class Claim(BaseModel):
    text: str
    source_ids: list[str]


class Draft(BaseModel):
    claims: list[Claim]


class Review(BaseModel):
    approved: bool


class ResearchResponse(BaseModel):
    status: Literal["answered", "insufficient_evidence"]
    claims: list[Claim]
    evidence: list[Evidence]
