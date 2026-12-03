import { useEffect, useRef, useState } from "react";
import { aapl2026Report } from "./aapl2026Report";

const labels = {
  thesis: "투자 논거",
  earnings: "실적",
  valuation: "밸류에이션",
  context: "경제·금융 이슈와 정책",
  catalysts: "향후 촉매",
  invalidation: "판단을 바꿀 조건",
};

export type Report = {
  company: string;
  status: "answered" | "insufficient_evidence";
  sections: {section: keyof typeof labels; text: string; source_ids: string[]}[];
  sources: {id: string; title: string; text: string; as_of: string; url: string | null}[];
  summary?: string;
  quarters?: {period: string; end: string; revenue: string; eps: string; note: string; sourceId: string}[];
  warnings?: string[];
};

export function CompanyReport({symbol, market}: {symbol: string; market: "us_stock" | "kr_stock" | "crypto"}) {
  const [report, setReport] = useState<Report>();
  const [status, setStatus] = useState("");
  const [pending, setPending] = useState(false);
  const [showReviewed, setShowReviewed] = useState(symbol === "AAPL");
  const visibleReport = showReviewed ? aapl2026Report : report;
  const active = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => active.current?.abort(), []);

  async function generate() {
    const controller = new AbortController();
    active.current = controller;
    setPending(true);
    setShowReviewed(false);
    setStatus("최신 시세·경제·정책 자료를 조회하고 리포트를 검토하는 중입니다.");
    setReport(undefined);
    try {
      const response = await fetch("/api/research/report/" + encodeURIComponent(symbol) + "?" + new URLSearchParams({market}), {
        method: "POST",
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new Error(response.status === 503
          ? "리포트 서비스의 설정을 확인해 주세요."
          : "데이터 또는 AI 서비스에서 리포트를 가져오지 못했습니다.");
      }
      const result: Report = await response.json();
      if (controller.signal.aborted) return;
      setReport(result);
      setStatus(result.status === "answered" ? "" : "검토를 통과한 리포트를 생성할 근거가 부족합니다.");
    } catch (error) {
      if (!controller.signal.aborted) {
        setStatus(error instanceof Error ? error.message : "리포트 생성에 실패했습니다.");
      }
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }

  return <section aria-labelledby="company-report" style={{marginBlock:24,padding:20,border:"1px solid #64748b",borderRadius:12}}>
    <h2 id="company-report">{symbol} 종목 리포트</h2>
    {symbol === "AAPL" && <button type="button" disabled={pending} aria-pressed={showReviewed}
      onClick={() => {setShowReviewed(true); setStatus("");}}>
      2026 회계연도 공시 분석
    </button>}{" "}
    <button type="button" disabled={pending} onClick={() => void generate()}>
      {pending ? "리포트 생성 중" : "최신 AI 리포트 생성"}
    </button>
    <p role="status">{status}</p>
    {visibleReport && <article>
      <h3>{visibleReport.company}</h3>
      {visibleReport.warnings?.length ? <ul>{visibleReport.warnings.map(warning =>
        <li key={warning}>{warning}</li>
      )}</ul> : null}
      {visibleReport.summary && <p>{visibleReport.summary}</p>}
      {visibleReport.quarters && <div style={{overflowX:"auto"}}>
        <table cellPadding={8} style={{textAlign:"left",borderCollapse:"collapse"}}>
          <caption style={{textAlign:"left",fontWeight:700}}>분기별 실적 · 전년 동기 대비</caption>
          <thead><tr>{["분기 · 종료일", "매출", "희석 EPS", "공시에서 읽을 포인트"].map(title =>
            <th key={title} scope="col">{title}</th>
          )}</tr></thead>
          <tbody>{visibleReport.quarters.map(quarter => <tr key={quarter.period}>
            <th scope="row">{quarter.period} · {quarter.end}</th>
            <td>{quarter.revenue}</td><td>{quarter.eps}</td>
            <td>{quarter.note} <a style={{color:"inherit"}} href={"#report-source-" + quarter.sourceId}>출처</a></td>
          </tr>)}</tbody>
        </table>
      </div>}
      {visibleReport.sections.map(section => <section key={section.section}>
        <h4>{market === "crypto" && section.section === "earnings" ? "시장 성과" : labels[section.section]}</h4>
        <p>{section.text}</p>
        <ul>{[...new Set(section.source_ids)].map(id => {
          const source = visibleReport.sources.find(item => item.id === id);
          return source && <li key={id}><a style={{color:"inherit"}} href={"#report-source-" + id}>{source.title}</a></li>;
        })}</ul>
      </section>)}
      {visibleReport.sources.length > 0 && <section>
        <h4>근거 자료</h4>
        <dl>{visibleReport.sources.map(source => <div key={source.id} id={"report-source-" + source.id}>
          <dt>{source.url ? <a style={{color:"inherit"}} href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : source.title} · {source.as_of}</dt>
          <dd style={{overflowWrap:"anywhere"}}>{source.text}</dd>
        </div>)}</dl>
      </section>}
    </article>}
  </section>;
}
