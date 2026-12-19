"use client";
import * as d3 from "d3";
import { useTip, useWidth } from "./chart";
import { XAxis, YAxis } from "./axis";
import { byOrder, f2, f3, fp, series } from "@/lib/px";
import type { ExpRow, ForecastRow, SkewRow } from "@/lib/data";

const HEAT = "#2f6fdb";

export function ExpHeat({ rows, metric }: { rows: ExpRow[]; metric: "attainment" | "extra_partials" }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const { box, show, hide, node } = useTip();
  const cols = d3.groups(rows, (r) => `${r.setting}|${r.P}`).map(([k, g]) => ({ k, setting: g[0].setting, P: g[0].P }));
  const settings = [...new Set(cols.map((c) => c.setting))];
  cols.sort((a, b) => settings.indexOf(a.setting) - settings.indexOf(b.setting) || a.P - b.P);
  const pols = [...new Set(rows.map((r) => r.policy))].sort(byOrder);
  const labelOf = Object.fromEntries(rows.map((r) => [r.policy, r.policy_label]));
  const cell = new Map(rows.map((r) => [`${r.policy}#${r.setting}|${r.P}`, r]));
  const m = { t: 56, r: 8, b: 8, l: 176 };
  const cw = Math.max(28, Math.min(68, (Math.max(320, width) - m.l - m.r) / Math.max(1, cols.length)));
  const ch = 26;
  const w = m.l + m.r + cw * cols.length, h = m.t + m.b + ch * pols.length;
  const fanMax = d3.max(rows, (r) => r.extra_partials) || 1;
  const good = (r: ExpRow) => metric === "attainment" ? r.attainment
    : 1 - Math.log10(1 + r.extra_partials) / Math.log10(1 + fanMax);
  const op = (r: ExpRow) => 0.08 + 0.87 * Math.max(0, Math.min(1, good(r)));
  const groups = d3.groups(cols, (c) => c.setting).map(([s, g]) => ({
    s, gw: g.length * cw, gx: m.l + cols.findIndex((c) => c.setting === s) * cw,
  }));
  return (
    <div ref={ref} className="chart scroll-x">
      <div ref={box} className="chart-box" style={{ width: w }}>
        <svg width={w} height={h} role="img" aria-label={`Heat table of ${metric}`}>
          {groups.map((g) => (
            <g key={g.s}>
              <text x={g.gx + g.gw / 2} y={16} textAnchor="middle" className="strong">
                {g.s.length * 6.2 > g.gw ? g.s.slice(0, Math.max(3, Math.floor(g.gw / 6.2))) + "…" : g.s}
                <title>{g.s}</title>
              </text>
              <line x1={g.gx + 3} x2={g.gx + g.gw - 3} y1={25} y2={25} className="rule" />
            </g>
          ))}
          {cols.map((c, j) => <text key={c.k} x={m.l + j * cw + cw / 2} y={46} textAnchor="middle">P{c.P}</text>)}
          {pols.map((p, i) => (
            <text key={p} x={m.l - 10} y={m.t + i * ch + ch / 2} dy="0.35em" textAnchor="end"
              className={p.startsWith("pace") ? "strong" : ""}>{labelOf[p]}</text>
          ))}
          {pols.map((p, i) => cols.map((c, j) => {
            const r = cell.get(`${p}#${c.k}`);
            if (!r) return null;
            const o = op(r);
            return (
              <g key={p + c.k}
                onPointerMove={(e) => show(e, [[labelOf[p]], [`${r.setting}, P = ${r.P}`], ["Attainment", f3(r.attainment)],
                  ["Extra partials", fp(r.extra_partials)], ["p99 ÷ T", f2(r.p99_over_slo)], ["Seeds", String(r.seeds)]])}
                onPointerLeave={hide}>
                <rect x={m.l + j * cw + 1} y={m.t + i * ch + 1} width={cw - 2} height={ch - 2} rx={3} fill={HEAT} fillOpacity={o} />
                {cw >= 34 && (
                  <text x={m.l + j * cw + cw / 2} y={m.t + i * ch + ch / 2} dy="0.35em" textAnchor="middle"
                    className="cell-num" style={{ fill: o > 0.55 ? "#fff" : "var(--fg)" }}>
                    {metric === "attainment" ? f2(r.attainment)
                      : r.extra_partials >= 1000 ? d3.format(".2s")(r.extra_partials) : fp(r.extra_partials)}
                  </text>
                )}
              </g>
            );
          }))}
        </svg>
        {node}
      </div>
    </div>
  );
}

const TRACE: Record<string, string> = {
  w1_nyc_zone_e60s: "W1 taxi zone", w1_nyc_od_e60s: "W1 taxi origin–dest", w1_nyc_zone_hour_e60s: "W1 zone × hour",
  w2_wiki_e10s: "W2 wiki", w2_wiki_title_e10s: "W2 page title", w3_hashtag_e10s: "W3 hashtag", w3_like_subject_e10s: "W3 liked post",
};

export function SkewChart({ rows }: { rows: SkewRow[] }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const { box, show, hide, node } = useTip();
  const w = Math.max(300, width), h = 280;
  const m = { t: 10, r: 120, b: 44, l: 44 };
  const x = d3.scaleLog().base(2).domain(d3.extent(rows, (r) => r.P) as [number, number]).range([m.l, w - m.r]);
  const y = d3.scaleLog().domain([1, d3.max(rows, (r) => r.lambda_median)! * 1.1]).range([h - m.b, m.t]);
  const series_ = d3.groups(rows, (r) => r.trace).map(([t, g]) => [t, g.sort((a, b) => a.P - b.P)] as const);
  const floor = d3.groups(rows, (r) => r.P).map(([P, g]) => ({ P, v: g[0].lambda_floor_median })).sort((a, b) => a.P - b.P);
  const line = d3.line<{ P: number; v: number }>().x((r) => x(r.P)).y((r) => y(r.v));
  const ends = series_.map(([t, g], i) => ({ t, i, y: y(g[g.length - 1].lambda_median) })).sort((a, b) => a.y - b.y);
  for (let k = 1; k < ends.length; k++) if (ends[k].y - ends[k - 1].y < 13) ends[k].y = ends[k - 1].y + 13;
  return (
    <div ref={ref} className="chart">
      <div ref={box} className="chart-box">
        <svg width={w} height={h} role="img" aria-label="Hash imbalance against parallelism">
          <YAxis scale={y} values={y.ticks(4).filter((v) => [1, 2, 3, 5, 10, 20, 30].includes(v))} x={m.l} right={w - m.r} fmt={d3.format("~g")} />
          <XAxis scale={x} values={[...new Set(rows.map((r) => r.P))]} y={h - m.b} fmt={d3.format("d")} label="workers P" labelX={(m.l + w - m.r) / 2} />
          <path d={line(floor)!} className="ref" fill="none" />
          {series_.map(([t, g], i) => (
            <g key={t}>
              <path d={line(g.map((r) => ({ P: r.P, v: r.lambda_median })))!} fill="none" stroke={series(i)} strokeWidth={2} />
              {g.map((r) => (
                <circle key={r.P} cx={x(r.P)} cy={y(r.lambda_median)} r={4} fill={series(i)} stroke="var(--card)" strokeWidth={1.5}
                  onPointerMove={(e) => show(e, [[TRACE[t] ?? t], ["P", String(r.P)], ["Hash imbalance", f2(r.lambda_median)], ["Uniform floor", f2(r.lambda_floor_median)]])}
                  onPointerLeave={hide} />
              ))}
            </g>
          ))}
          {ends.map((e) => (
            <text key={e.t} x={w - m.r + 8} y={e.y} dy="0.35em" className="fg">{TRACE[e.t] ?? e.t}</text>
          ))}
        </svg>
        {node}
      </div>
    </div>
  );
}

export function ForecastTable({ rows }: { rows: ForecastRow[] }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead><tr><th>Resolution</th><th>Forecaster MAE</th><th>EWMA MAE</th><th>Ratio</th><th>Gate</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.resolution}>
              <td>{r.resolution}</td><td>{r.mae_forecaster}</td><td>{r.mae_ewma}</td><td>{f2(r.ratio)}</td>
              <td className={"status " + (r.gate === "FAIL" ? "bad" : "ok")}>{r.gate === "FAIL" ? "Fails" : "Passes"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
