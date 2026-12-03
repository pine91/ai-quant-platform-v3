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

    async def quote_source(symbol, sources):
        return None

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
    monkeypatch.setattr(report, "chat_model", lambda **kwargs: ScriptedModel())

    response = TestClient(app).post("/api/research/report/aapl")
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == expected
    assert len(result["sections"]) == (5 if expected == "answered" else 0)
    assert len(result["sources"]) == 1
    assert result["sources"][0]["url"].endswith(f"{accession}-index.htm")
