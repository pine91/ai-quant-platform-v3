import { useEffect, useRef, useState } from "react";

const labels = {
  thesis: "투자 논거",
  earnings: "실적",
  valuation: "밸류에이션",
  catalysts: "향후 촉매",
  invalidation: "판단을 바꿀 조건",
};

type Report = {
  company: string;
  status: "answered" | "insufficient_evidence";
  sections: {section: keyof typeof labels; text: string; source_ids: string[]}[];
  sources: {id: string; title: string; text: string; as_of: string; url: string | null}[];
};

export function CompanyReport({symbol}: {symbol: string}) {
  const [report, setReport] = useState<Report>();
  const [status, setStatus] = useState("");
  const [pending, setPending] = useState(false);
  const active = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => active.current?.abort(), []);

  async function generate() {
    const controller = new AbortController();
    active.current = controller;
    setPending(true);
    setStatus("공시와 실적을 조회하고 리포트를 검토하는 중입니다.");
    setReport(undefined);
    try {
      const response = await fetch("/api/research/report/" + encodeURIComponent(symbol), {
        method: "POST",
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new Error(response.status === 503
          ? "리포트 서비스의 설정을 확인해 주세요."
          : "공시 또는 AI 서비스에서 리포트를 가져오지 못했습니다.");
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
    <button type="button" disabled={pending} onClick={() => void generate()}>
      {pending ? "리포트 생성 중" : "리포트 생성"}
    </button>
    <p role="status">{status}</p>
    {report && <article>
      <h3>{report.company}</h3>
      {report.sections.map(section => <section key={section.section}>
        <h4>{labels[section.section]}</h4>
        <p>{section.text}</p>
        <ul>{[...new Set(section.source_ids)].map(id => {
          const source = report.sources.find(item => item.id === id);
          return source && <li key={id}><a href={"#report-source-" + id}>{source.title}</a></li>;
        })}</ul>
      </section>)}
      {report.sources.length > 0 && <section>
        <h4>근거 자료</h4>
        <dl>{report.sources.map(source => <div key={source.id} id={"report-source-" + source.id}>
          <dt>{source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : source.title} · {source.as_of}</dt>
          <dd style={{overflowWrap:"anywhere"}}>{source.text}</dd>
        </div>)}</dl>
      </section>}
    </article>}
  </section>;
}
