import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { CompanyReport } from "./CompanyReport";
import { createChart, CandlestickSeries, ColorType, type UTCTimestamp } from "lightweight-charts";

const markets = {
  crypto: ["BTC-KRW", "ETH-KRW"],
  kr_stock: ["005930", "000660", "247540.KQ", "086520.KQ"],
  us_stock: ["NVDA", "TSLA", "AAPL"]
};
type Market = keyof typeof markets;
const labels = { crypto: "가상자산", kr_stock: "국내 주식", us_stock: "미국 주식" };

function App() {
  const [market, setMarket] = useState<Market>("crypto");
  const [symbol, setSymbol] = useState(markets.crypto[0]);
  const [timeframe, setTimeframe] = useState("5m");
  const [session, setSession] = useState("regular");
  const [status, setStatus] = useState("조회 중");
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!host.current) return;
    const chart = createChart(host.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "#101014" }, textColor: "#cbd5e1" },
      grid: { vertLines: { color: "#222630" }, horzLines: { color: "#222630" } },
      timeScale: { timeVisible: true }
    });
    const series = chart.addSeries(CandlestickSeries, {
      upColor: "#ef4444", downColor: "#2563eb", borderVisible: false,
      wickUpColor: "#ef4444", wickDownColor: "#2563eb"
    });
    const controller = new AbortController();
    setStatus("조회 중");
    fetch("/api/markets/" + market + "/candles?" + new URLSearchParams({symbol, timeframe, session}), {signal: controller.signal})
      .then(async response => { if (!response.ok) throw new Error("시세 조회 실패 (" + response.status + ")"); return response.json(); })
      .then(result => {
        if (controller.signal.aborted) return;
        series.setData(result.candles.map((c: {time:number;open:number;high:number;low:number;close:number}) => ({...c,time:c.time as UTCTimestamp})));
        chart.timeScale().fitContent();
        setStatus(result.candles.length ? "시세 조회 완료" : "조회 데이터 없음");
      }).catch(error => { if (!controller.signal.aborted) setStatus(String(error.message)); });
    return () => { controller.abort(); chart.remove(); };
  }, [market,symbol,timeframe,session]);
  return <main style={{maxWidth:1200,margin:"auto",padding:24,fontFamily:"system-ui,sans-serif"}}>
    <h1>AI Quant Platform V3</h1>
    <div style={{display:"flex",gap:12,flexWrap:"wrap"}}>
      <label>시장 <select value={market} onChange={e=>{const m=e.target.value as Market;setMarket(m);setSymbol(markets[m][0]);setSession("regular");}}>
        {Object.entries(labels).map(([key,label])=><option key={key} value={key}>{label}</option>)}
      </select></label>
      <label>종목 <select value={symbol} onChange={e=>setSymbol(e.target.value)}>
        {markets[market].map(s=><option key={s}>{s}</option>)}
      </select></label>
      <label>시간대 <select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{["1m","5m","15m","30m","1h","4h","1d","1w"].map(t=><option key={t} value={t} disabled={session!=="regular" && !["1m","5m","15m","30m"].includes(t)}>{t}</option>)}</select></label>
      {market==="us_stock" && <label>거래 세션 <select value={session} onChange={e=>{setSession(e.target.value);if(e.target.value!=="regular" && !["1m","5m","15m","30m"].includes(timeframe))setTimeframe("5m");}}><option value="regular">정규장</option><option value="pre">프리마켓</option><option value="post">애프터마켓</option><option value="overnight" disabled>오버나이트 (비활성)</option></select></label>}
    </div>
    <p>{symbol} · {market==="us_stock"?"USD":"KRW"} · {timeframe} · {status}</p>
    <div ref={host} style={{height:460,width:"100%"}} />
    <CompanyReport key={market + ":" + symbol} symbol={symbol} market={market} />
    {session !== "overnight" && <ResearchPanel
      key={[market, symbol, timeframe, session].join(":")}
      selection={{market, symbol, timeframe, session}}
    />}
  </main>;
}
type ResearchResult = {
  status: "answered" | "insufficient_evidence";
  claims: {text: string; source_ids: string[]}[];
  evidence: {id: string; text: string}[];
};

function ResearchPanel({selection}: {selection: {market: Market; symbol: string; timeframe: string; session: string}}) {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<ResearchResult>();
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);
  const active = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => active.current?.abort(), []);

  async function analyze() {
    const controller = new AbortController();
    active.current = controller;
    setPending(true);
    setResult(undefined);
    setMessage("분석 중");
    try {
      const response = await fetch("/api/research", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({...selection, question: question.trim()}),
        signal: controller.signal,
      });
      if (!response.ok) throw new Error(response.status === 503
        ? "AI 분석 서비스를 사용할 수 없습니다."
        : "AI 분석 요청에 실패했습니다.");
      const answer: ResearchResult = await response.json();
      setResult(answer);
      setMessage(answer.status === "insufficient_evidence" ? "답변에 필요한 근거가 부족합니다." : "");
    } catch (error) {
      if (!controller.signal.aborted) setMessage(error instanceof Error ? error.message : "분석 요청에 실패했습니다.");
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }

  return <section aria-labelledby="research-heading">
    <h2 id="research-heading">AI 분석</h2>
    <form onSubmit={event => {event.preventDefault(); void analyze();}}>
      <label htmlFor="research-question">{selection.symbol} 분석 질문</label>
      <textarea id="research-question" required maxLength={1000} value={question}
        onChange={event => setQuestion(event.target.value)}
        placeholder="최근 캔들의 종가와 직전 캔들 대비 변화율은?"
        style={{display:"block",width:"100%",boxSizing:"border-box",marginBlock:8,padding:8}} />
      <button type="submit" disabled={pending || !question.trim()}>분석 요청</button>
    </form>
    <p role="status">{message}</p>
    {result?.claims.length ? <ul>{result.claims.map((claim, index) =>
      <li key={index}>{claim.text} [{claim.source_ids.join(", ")}]</li>
    )}</ul> : null}
    {result?.evidence.length ? <details>
      <summary>분석 근거</summary>
      <dl>{result.evidence.map(item => <div key={item.id}><dt>{item.id}</dt><dd style={{overflowWrap:"anywhere"}}>{item.text}</dd></div>)}</dl>
    </details> : null}
  </section>;
}

createRoot(document.getElementById("root")!).render(<App />);
