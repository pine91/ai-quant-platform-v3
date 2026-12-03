from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.research import report
from backend.research.schemas import Review


@pytest.mark.parametrize(("citation", "approved", "expected"), [
    ("revenue-1", True, "answered"),
    ("invented", True, "insufficient_evidence"),
    ("revenue-1", False, "insufficient_evidence"),
])
def test_report_returns_only_reviewed_and_cited_sections(monkeypatch, citation, approved, expected):
    pytest.importorskip("ollama")
    pytest.importorskip("openai")
    accession = "0000320193-25-000001"

    async def sec_sources(cik, user_agent):
        assert cik == report.COMPANIES["AAPL"]
        facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
            {"start": "2024-01-01", "end": "2024-12-31", "filed": "2025-02-01",
             "form": "10-K", "accn": accession, "val": 100},
            {"start": "2024-10-01", "end": "2024-12-31", "filed": "2025-02-01",
             "form": "10-K", "accn": accession, "val": 40},
        ]}}}}}
        return "Example Company", report.financial_sources(cik, facts)

    async def quote_source(symbol, sources, market):
        return None

    async def context_sources(market, name, today):
        return []

    class ScriptedModel:
        def with_structured_output(self, schema, **kwargs):
            async def invoke(messages):
                if schema is Review:
                    assert citation != "invented"
                    return Review(approved=approved)
                return report.DraftReport(sections=[
                    report.Section(section=section, text="근거에 기반한 설명", source_ids=[citation])
                    for section in report.SECTIONS
                ])

            return SimpleNamespace(ainvoke=invoke)

    monkeypatch.setenv("RESEARCH_ENABLED", "true")
    monkeypatch.setenv("RESEARCH_SEC_USER_AGENT", "Test test@example.com")
    monkeypatch.setattr(report, "sec_sources", sec_sources)
    monkeypatch.setattr(report, "quote_source", quote_source)
    monkeypatch.setattr(report, "context_sources", context_sources)
    monkeypatch.setattr(report, "chat_model", lambda **kwargs: ScriptedModel())

    response = TestClient(app).post("/api/research/report/aapl")
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == expected
    assert len(result["sections"]) == (6 if expected == "answered" else 0)
    assert len(result["sources"]) == 1
    assert result["sources"][0]["url"].endswith(f"{accession}-index.htm")


def test_market_report_uses_publication_coverage_and_asset_type(monkeypatch):
    pytest.importorskip("ollama")
    pytest.importorskip("openai")
    from backend.research.report_sources import dart_financials

    filing = dart_financials({"list": [
        {"sj_div": "IS", "fs_div": "OFS", "account_nm": "매출액", "thstrm_amount": "100",
         "rcept_no": "20261116000001"},
        {"sj_div": "IS", "fs_div": "CFS", "account_nm": "매출액", "thstrm_amount": "2,000",
         "thstrm_add_amount": "5,000", "rcept_no": "20261116000001"},
    ]}, 2026, "11014")
    assert '"revenue": 2000' in filing.text

    async def dart_sources(symbol, key, year):
        assert (symbol, key) == ("005930", "test-key")
        return [filing]

    async def context_sources(market, name, today):
        return [report.Source(id="policy-test", title="Policy", text="Policy test", as_of="2026-12-01")]

    async def quote_source(symbol, sources, market):
        if market == report.Market.CRYPTO:
            assert not sources
        return report.Source(id="quote", title=symbol, text="Quote test", as_of="2026-12-01")

    class Model:
        def with_structured_output(self, schema, **kwargs):
            async def invoke(messages):
                if schema is Review:
                    return Review(approved=True)
                return report.DraftReport(sections=[
                    report.Section(section=section, text="자료에 근거한 설명",
                                   source_ids=["policy-test" if section == "context" else "quote"])
                    for section in report.SECTIONS
                ])
            return SimpleNamespace(ainvoke=invoke)

    monkeypatch.setenv("RESEARCH_ENABLED", "true")
    monkeypatch.setenv("RESEARCH_DART_API_KEY", "test-key")
    monkeypatch.setattr(report, "dart_sources", dart_sources)
    monkeypatch.setattr(report, "context_sources", context_sources)
    monkeypatch.setattr(report, "quote_source", quote_source)
    monkeypatch.setattr(report, "chat_model", lambda **kwargs: Model())
    client = TestClient(app)
    for market, symbol in (("kr_stock", "005930"), ("crypto", "ETH-KRW")):
        response = client.post(f"/api/research/report/{symbol}", params={"market": market})
        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "answered"
        assert any(source["id"].startswith("dart-") for source in result["sources"]) == (market == "kr_stock")
        assert "경제 지표 자료를 가져오지 못했습니다." in result["warnings"]
    assert client.post("/api/research/report/AAPL?market=crypto").status_code == 404
