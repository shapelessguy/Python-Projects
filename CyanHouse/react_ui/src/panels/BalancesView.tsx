import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import createPlotlyComponent from "react-plotly.js/factory";
import Plotly from "plotly.js-dist-min";
import type { PlotParams } from "react-plotly.js";
import { api, BalancePoint, Balances, PlanWindow, useVersionPoll } from "../api";
import { readCookie, writeCookie } from "../cookies";
import { Key, num, plotSeparators, useT } from "../i18n";
import { usePhone } from "../narrow";

const Plot = createPlotlyComponent(Plotly);

const RANGE_COOKIE = "balances_range";
const RANGES = [1, 7, 30] as const;
type Range = (typeof RANGES)[number];

const BALANCE_COLOR = "#5b9cf5";
const SPEND_COLOR = "#e0a045";
const TOPUP_COLOR = "#59c27a";
const PLAN_COLORS = ["#a78bfa", "#f472b6"];

/** A span of time, shortest way: 45 min, 5 h, 7 d. */
export function span(minutes: number): string {
  if (minutes < 90) return `${Math.round(minutes)} min`;
  if (minutes < 48 * 60) return `${Math.round(minutes / 60)} h`;
  return `${Math.round(minutes / 1440)} d`;
}

/** An axis from 0 to just above `max`, with round ticks but none at 0 (it
 *  would sit on the dates, and say nothing). */
function axisFrom0(max: number, count: number): { range: [number, number]; tickvals: number[] } {
  const top = max > 0 ? max : 1;
  const mag = 10 ** Math.floor(Math.log10(top / count));
  // The round step whose tick count comes closest to `count` (a tie: fewer).
  const fits = (s: number) => Math.abs(Math.floor(top / s + 1e-9) - count);
  const step = [0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 5, 10].map((m) => m * mag)
    .reduce((best, s) => (fits(s) <= fits(best) ? s : best));
  const tickvals: number[] = [];
  for (let v = step; v <= top * 1.0001; v += step) tickvals.push(+v.toPrecision(12));
  return { range: [0, top * 1.08], tickvals };
}

const day = (ts: number) => new Date(ts * 1000).toLocaleDateString("en-CA");

/** Money spent per local day, from a series that only grows with spending
 *  (OpenRouter's `used_usd`: a top-up doesn't move it), or from a balance
 *  (NanoGPT: what it lost; what it gained is a top-up, counted apart). */
function perDay(points: BalancePoint[], from: "used" | "balance") {
  const spent = new Map<string, number>();
  const topups = new Map<string, number>();
  for (let i = 1; i < points.length; i++) {
    const d = points[i][1] - points[i - 1][1];
    const key = day(points[i][0]);
    const out = from === "used" ? d : -d;
    if (out > 0) spent.set(key, (spent.get(key) ?? 0) + out);
    else if (from === "balance" && d > 0) topups.set(key, (topups.get(key) ?? 0) + d);
  }
  return { spent, topups };
}

/** Days of `points` that fall in the last `days` days. */
const since = (points: BalancePoint[] | undefined, days: number) =>
  (points ?? []).filter(([ts]) => ts >= Date.now() / 1000 - days * 86400);

/** Personal's Balances tab: what is left on the language models, and how it
 *  went — OpenRouter's and NanoGPT's money with the spending per day, the
 *  ChatGPT plan's windows as a share used. The backend asks every minute
 *  (api/services/balances.py) and keeps the history; this redraws when a
 *  figure moves. Only with `permissions.balances`. Its range buttons sit in
 *  the tab row (`toolsSlot`), as Finance's tools do. */
export function BalancesView({ toolsSlot }: { toolsSlot: HTMLElement | null }) {
  const { t, lang } = useT();
  const phone = usePhone();
  const { balances: version } = useVersionPoll("balances");
  const [range, setRangeState] = useState<Range>(() => {
    const r = Number(readCookie(RANGE_COOKIE));
    return (RANGES as readonly number[]).includes(r) ? (r as Range) : 7;
  });
  const setRange = (r: Range) => { setRangeState(r); writeCookie(RANGE_COOKIE, String(r)); };
  const [data, setData] = useState<Balances | null>(null);
  const [error, setError] = useState("");
  // The "… ago" lines age between figures, too.
  const [, tick] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => tick((n) => n + 1), 30_000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    // The spend per day needs the day before the range starts, too.
    api.balances(range + 1).then((b) => { setData(b); setError(""); })
      .catch((e) => setError(String(e?.message ?? e)));
  }, [version, range]);

  const usd = (v: number | undefined | null) =>
    v === undefined || v === null ? "—" : "$" + num(v, lang, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const ago = (unix: number | null | undefined) => {
    if (!unix) return t("balances_not_yet");
    const min = Math.max(0, Date.now() / 1000 - unix) / 60;
    return min < 1 ? t("balances_just_now") : t("balances_checked", { when: span(min) });
  };

  const tip = { bgcolor: "#1c2029", bordercolor: "#2a2f3a", font: { color: "#e6e6e6" } };
  // A phone's: shorter, no legend (the axes' $ and % tell the traces apart),
  // and the dates as day.month.
  const base: Partial<PlotParams["layout"]> = {
    height: phone ? 136 : 168,
    margin: phone ? { l: 40, r: 8, t: 6, b: 24 } : { l: 44, r: 10, t: 8, b: 28 },
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: { color: "#bbb", size: 11 },
    separators: plotSeparators(),
    xaxis: { gridcolor: "#333", type: "date", fixedrange: true, nticks: phone ? 4 : 7,
             tickformat: range === 1 ? "%H:%M" : "%d.%m" },
    showlegend: !phone,
    legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom", font: { size: 10 } },
    hovermode: "x unified",
    hoverlabel: tip,
    dragmode: false,
  };
  const chart = (traces: PlotParams["data"], layout: Partial<PlotParams["layout"]>) => (
    <Plot data={traces} layout={{ ...base, ...layout } as PlotParams["layout"]}
          config={{ displayModeBar: false }} style={{ width: "100%" }} useResizeHandler />
  );
  const xs = (points: BalancePoint[]) => points.map(([ts]) => new Date(ts * 1000));

  /** A money provider's chart: its balance as a line, spending per day as
   *  bars and top-ups as dots, both on a second, unlabelled axis (their
   *  amounts are in the hover). */
  const moneyChart = (balance: BalancePoint[], spent: Map<string, number>, topups: Map<string, number>) => {
    const firstDay = day(Date.now() / 1000 - (range - 1) * 86400);
    const days = [...spent.keys()].filter((d) => d >= firstDay).sort();
    const ups = [...topups.keys()].filter((d) => d >= firstDay).sort();
    const traces: PlotParams["data"] = [
      { type: "scatter", mode: "lines", name: t("balances_balance"), x: xs(balance), y: balance.map(([, v]) => v),
        line: { color: BALANCE_COLOR, width: 2, shape: "hv" }, hovertemplate: "$%{y:,.2f}<extra></extra>" },
    ];
    if (range > 1) traces.push(
      { type: "bar", name: t("balances_daily_spend"), x: days.map((d) => d + " 12:00"), y: days.map((d) => spent.get(d)!),
        yaxis: "y2", marker: { color: SPEND_COLOR, opacity: 0.55 }, hovertemplate: "$%{y:,.2f}<extra></extra>" });
    if (ups.length) traces.push(
      { type: "scatter", mode: "markers", name: t("balances_topups"), x: ups.map((d) => d + " 12:00"),
        y: ups.map((d) => topups.get(d)!), yaxis: "y2", marker: { color: TOPUP_COLOR, size: 9, symbol: "triangle-up" },
        hovertemplate: "+$%{y:,.2f}<extra></extra>" });
    const ticks = phone ? 3 : 4;
    const right = Math.max(0, ...(range > 1 ? days.map((d) => spent.get(d)!) : []), ...ups.map((d) => topups.get(d)!));
    return chart(traces, {
      yaxis: { gridcolor: "#333", tickprefix: "$", tickformat: ",.2f", fixedrange: true,
               ...axisFrom0(Math.max(0, ...balance.map(([, v]) => v)), ticks) },
      yaxis2: { overlaying: "y", side: "right", showgrid: false, showticklabels: false, fixedrange: true,
                ...axisFrom0(right, ticks) },
      bargap: 0.3,
    });
  };

  /** Average spend per day over the range, and the days the balance lasts at it. */
  const outlook = (spent: Map<string, number>, balance: number | undefined) => {
    const firstDay = day(Date.now() / 1000 - (range - 1) * 86400);
    const total = [...spent].filter(([d]) => d >= firstDay).reduce((n, [, v]) => n + v, 0);
    const avg = total / range;
    const left = balance !== undefined && avg > 0 ? balance / avg : null;
    return { total, avg, left };
  };

  const statusLine = (s: { configured: boolean; checked: number | null; error: string }) => (
    <div className="bal-meta">
      {!s.configured ? t("balances_no_key") : ago(s.checked)}
      {s.error && <div className="error">{s.error}</div>}
    </div>
  );

  const stat = (label: Key, value: string) => (
    <div className="bal-stat"><strong>{value}</strong><span>{t(label, { n: range })}</span></div>
  );

  if (error && !data) return <div className="error">{error}</div>;
  if (!data) return <div className="bal-meta">…</div>;
  const { now, series } = data;

  const orUsed = series.openrouter?.used_usd ?? [];
  const or = perDay(since(orUsed, range + 1), "used");
  const orOut = outlook(or.spent, now.openrouter.balance_usd);
  const ngBal = series.nanogpt?.balance_usd ?? [];
  const ng = perDay(since(ngBal, range + 1), "balance");
  const ngOut = outlook(ng.spent, now.nanogpt.balance_usd);
  const daysLeft = (d: number | null) => (d === null ? "—" : t("balances_days", { n: num(d, lang, { maximumFractionDigits: 0 }) }));

  let planMax = 0;  // the highest share charted, for its axis
  const planKeys = Object.keys(series.chatgpt ?? {}).filter((k) => k.startsWith("used_pct_"))
    .sort((a, b) => Number(a.slice(9)) - Number(b.slice(9)));
  const windowRow = (w: PlanWindow, i: number) => (
    <div key={i} className="bal-window">
      <div className="bal-line">
        <span>{t("balances_window", { span: span(w.window_minutes) })}</span>
        <strong>{t("balances_used", { pct: num(w.used_percent, lang, { maximumFractionDigits: 0 }) })}</strong>
      </div>
      <div className="bal-bar"><div style={{ width: `${Math.min(100, w.used_percent)}%` }} /></div>
      <div className="bal-meta">{t("balances_resets", { when: span(Math.max(0, w.resets_at - Date.now() / 1000) / 60) })}</div>
    </div>
  );

  const presets = (
    <div className="presets bal-presets">
      {RANGES.map((r) => (
        <button key={r} className={r === range ? "active" : ""} onClick={() => setRange(r)}>
          {t("balances_range", { n: r })}
        </button>
      ))}
    </div>
  );

  return (
    <div className="bal-view">
      {toolsSlot && createPortal(presets, toolsSlot)}
      <div className="bal-cards">
        <section className="bal-card">
          <header><h3>OpenRouter</h3><strong>{usd(now.openrouter.balance_usd)}</strong></header>
          <div className="bal-stats">
            {stat("balances_spent_range", usd(orOut.total))}
            {stat("balances_avg_day", usd(orOut.avg))}
            {stat("balances_lasts", daysLeft(orOut.left))}
          </div>
          {now.openrouter.total_usd !== undefined && (
            <div className="bal-meta">{t("balances_of_total", { used: usd(now.openrouter.used_usd), total: usd(now.openrouter.total_usd) })}</div>
          )}
          {moneyChart(since(series.openrouter?.balance_usd, range), or.spent, new Map())}
          {statusLine(now.openrouter)}
        </section>

        <section className="bal-card">
          <header><h3>NanoGPT</h3><strong>{usd(now.nanogpt.balance_usd)}</strong></header>
          <div className="bal-stats">
            {stat("balances_spent_range", usd(ngOut.total))}
            {stat("balances_avg_day", usd(ngOut.avg))}
            {stat("balances_lasts", daysLeft(ngOut.left))}
          </div>
          {moneyChart(since(ngBal, range), ng.spent, ng.topups)}
          {statusLine(now.nanogpt)}
        </section>

        <section className="bal-card">
          <header><h3>ChatGPT</h3></header>
          {(now.chatgpt.windows ?? []).map(windowRow)}
          {chart(planKeys.map((k, i) => {
            const pts = since(series.chatgpt[k], range);
            planMax = Math.max(planMax, ...pts.map(([, v]) => v));
            return { type: "scatter", mode: "lines", name: t("balances_window", { span: span(Number(k.slice(9))) }),
                     x: xs(pts), y: pts.map(([, v]) => v), line: { color: PLAN_COLORS[i % PLAN_COLORS.length], width: 2, shape: "hv" },
                     hovertemplate: "%{y:.0f}%<extra></extra>" };
          }), { yaxis: { gridcolor: "#333", ticksuffix: "%", fixedrange: true, ...axisFrom0(planMax, phone ? 3 : 4) } })}
          {now.chatgpt.error
            ? <div className="bal-meta"><div className="error">{now.chatgpt.error}</div></div>
            : <div className="bal-meta">{t("balances_as_of", {
                when: now.chatgpt.captured_at ? span(Math.max(0, Date.now() / 1000 - now.chatgpt.captured_at) / 60) : "—" })}</div>}
        </section>
      </div>
    </div>
  );
}
