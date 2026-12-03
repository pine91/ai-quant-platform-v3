import asyncio
import csv
import io
import json
import re
import zipfile
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import httpx

from ..markets import Market
from .schemas import Source

ASSETS = {
    Market.US_STOCK: {"AAPL": "Apple Inc", "NVDA": "Nvidia", "TSLA": "Tesla"},
    Market.KR_STOCK: {"005930": "삼성전자", "000660": "SK하이닉스",
                      "247540.KQ": "에코프로비엠", "086520.KQ": "에코프로"},
    Market.CRYPTO: {"BTC-KRW": "Bitcoin", "ETH-KRW": "Ethereum"},
}
POLICY_FEEDS = {
    "fed": ("연준 통화정책", "https://www.federalreserve.gov/feeds/press_monetary.xml"),
    "fed-reg": ("연준 금융 규제", "https://www.federalreserve.gov/feeds/press_bcreg.xml"),
    "bok": ("한국은행 통화정책", "https://www.bok.or.kr/portal/bbs/P0000559/news.rss"),
    "fsc": ("금융위원회 보도자료", "https://www.fsc.go.kr/about/fsc_bbs_rss/"),
}
INDICATORS = {
    "DGS10": ("미국 10년 국채 수익률", "%"),
    "UNRATE": ("미국 실업률", "%"),
    "CPIAUCSL": ("미국 소비자물가지수 (계절조정)", "1982–84=100"),
    "DEXKOUS": ("원/달러 환율", "KRW/USD"),
}
REPORT_CODES = {"11013": "1분기", "11012": "2분기", "11014": "3분기", "11011": "연간"}
DART_ACCOUNTS = {"매출액": "revenue", "영업수익": "revenue", "영업이익": "operating_income",
                 "당기순이익": "net_income", "당기순이익(손실)": "net_income",
                 "영업이익(손실)": "operating_income"}


async def dart_sources(symbol: str, key: str, year: int) -> list[Source]:
    if not key:
        return []
    async with httpx.AsyncClient(base_url="https://opendart.fss.or.kr", timeout=12) as client:
        response = await client.get("/api/corpCode.xml", params={"crtfc_key": key})
        response.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            company = next((item for item in ElementTree.fromstring(archive.read("CORPCODE.xml"))
                            if (item.findtext("stock_code") or "").strip() == symbol.split(".")[0]), None)
        if company is None:
            return []
        corp_code = company.findtext("corp_code")

        async def load(fiscal_year, code):
            response = await client.get("/api/fnlttSinglAcnt.json", params={
                "crtfc_key": key, "corp_code": corp_code, "bsns_year": fiscal_year, "reprt_code": code,
            })
            response.raise_for_status()
            return dart_financials(response.json(), fiscal_year, code)

        reports = await asyncio.gather(*(load(year, code) for code in REPORT_CODES), load(year - 1, "11011"))
    return [source for source in reports if source]


def dart_financials(payload: dict, year: int, code: str) -> Source | None:
    rows = [row for row in payload.get("list", []) if row.get("sj_div") == "IS"]
    scope = "CFS" if any(row.get("fs_div") == "CFS" for row in rows) else "OFS"
    values = {}
    receipt = ""
    for row in rows:
        metric = DART_ACCOUNTS.get(row.get("account_nm", ""))
        if row.get("fs_div") != scope or not metric:
            continue
        amount = row.get("thstrm_amount", "").replace(",", "").strip()
        if not re.fullmatch(r"-?\d+", amount):
            continue
        values.setdefault(metric, int(amount))
        receipt = row.get("rcept_no", "")
    if not values or not re.fullmatch(r"\d{14}", receipt):
        return None
    return Source(
        id=f"dart-{year}-{code}", title=f"DART {year} {REPORT_CODES[code]} 손익",
        as_of=datetime.strptime(receipt[:8], "%Y%m%d").date().isoformat(),
        url=f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipt}",
        text=json.dumps({"fiscal_year": year, "period": REPORT_CODES[code], "scope": scope,
                         "basis": "annual" if code == "11011" else "standalone_quarter",
                         "currency": "KRW", **values}, ensure_ascii=False),
    )


def plain_text(value: str, length: int = 420) -> str:
    return " ".join(re.sub(r"<[^>]*>", " ", unescape(value)).split())[:length]


def web_url(value: str) -> str | None:
    url = urlsplit(value)
    return value if url.scheme in {"http", "https"} and url.hostname and not url.username else None


async def read_policy(client, key, title, url, today):
    response = await client.get(url)
    response.raise_for_status()
    sources = []
    for entry in ElementTree.fromstring(response.content).findall(".//item"):
        try:
            posted = parsedate_to_datetime(entry.findtext("pubDate", "")).date()
        except (TypeError, ValueError):
            continue
        link = web_url(urljoin(url, entry.findtext("link", "")))
        headline = plain_text(entry.findtext("title", ""), 180)
        if posted.year != today.year or posted > today or not link or not headline:
            continue
        detail = plain_text(entry.findtext("description", ""))
        sources.append(Source(id=f"policy-{key}-{len(sources)+1}", title=f"{title} · {headline}",
                              as_of=posted.isoformat(), url=link, text=detail or headline))
        if len(sources) == 2:
            break
    return sources


async def read_indicators(client, today):
    response = await client.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={
        "id": ",".join(INDICATORS), "cosd": f"{today.year}-01-01", "coed": today.isoformat(),
    })
    response.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(response.text)))
    sources = []
    for code, (title, unit) in INDICATORS.items():
        observations = [(row.get("observation_date", row.get("DATE", "")), row.get(code, "")) for row in rows]
        values = [(day, value) for day, value in observations
                  if f"{today.year}-01-01" <= day <= today.isoformat() and re.fullmatch(r"-?\d+(\.\d+)?", value or "")]
        if not values:
            continue
        day, value = values[-1]
        sources.append(Source(id=f"macro-{code}", title=title, as_of=day,
                              url=f"https://fred.stlouisfed.org/series/{code}", text=f"{value} {unit}"))
    return sources


async def read_news(client, query, today, category):
    response = await client.get("https://api.gdeltproject.org/api/v2/doc/doc", params={
        "query": query, "mode": "artlist", "format": "json", "maxrecords": 10,
        "timespan": "30d", "sort": "datedesc",
    })
    response.raise_for_status()
    sources, seen = [], set()
    for item in response.json().get("articles", []):
        try:
            observed = datetime.strptime(item["seendate"], "%Y%m%dT%H%M%SZ").date()
        except (KeyError, TypeError, ValueError):
            continue
        title = plain_text(item.get("title", ""), 200)
        link = web_url(item.get("url", ""))
        if observed.year != today.year or observed > today or not link or not title or title.casefold() in seen:
            continue
        seen.add(title.casefold())
        sources.append(Source(id=f"news-{category}-{len(sources)+1}", title=title, as_of=observed.isoformat(),
                              url=link, text=f"보도 제목 · {urlsplit(link).hostname} · GDELT 수집일 기준"))
        if len(sources) == 3:
            break
    return sources


async def context_sources(market: Market, name: str, today: date) -> list[Source]:
    policies = ["fed", "fed-reg"] + (["bok", "fsc"] if market != Market.US_STOCK else [])
    regional = '"South Korea"' if market == Market.KR_STOCK else '"United States"'
    policy_query = f'{regional} ("fiscal policy" OR stimulus OR budget OR tariffs)'
    asset_query = f'"{name}"'
    if market == Market.CRYPTO:
        asset_query += " (ETF OR regulation OR liquidity OR exchange)"
    async with httpx.AsyncClient(timeout=9, follow_redirects=True) as client:
        jobs = [read_policy(client, key, *POLICY_FEEDS[key], today) for key in policies]
        results = await asyncio.gather(
            *jobs, read_indicators(client, today), read_news(client, asset_query, today, "asset"),
            read_news(client, policy_query, today, "economy"), return_exceptions=True,
        )
    return [source for result in results if isinstance(result, list) for source in result]
