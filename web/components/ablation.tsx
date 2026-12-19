"use client";
import * as d3 from "d3";
import { useTip, useWidth, Legend } from "./chart";
import { XAxis } from "./axis";
import { f2, f3, fp, pfmt, series } from "@/lib/px";
import type { AblRow } from "@/lib/data";

const SET_COLOR: Record<string, number> = { "W4 synthetic": 0, "W2 wiki": 1, "W3 likes": 2 };
const setColor = (s: string) => series(SET_COLOR[s] ?? 3);
const has = (r: AblRow) => r.d_att !== null && r.d_att !== undefined;

export function AblationDots({ rows }: { rows: AblRow[] }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const { box, show, hide, node } = useTip();
  const w = Math.max(320, width);
  const vars = [...new Set(rows.map((r) => r.policy))];
  const sets = [...new Set(rows.map((r) => r.dataset))];
  const narrow = w < 640;
  const m = { t: 8, r: 16, b: 44, l: 160 }, rowH = 40;
  const h = m.t + m.b + vars.length * rowH;
  const gap = 36, aw = narrow ? w - m.l - m.r : (w - m.l - m.r - gap) * 0.55;
  const x1 = d3.scaleLinear().domain([Math.min(0.8, d3.min(rows, (r) => r.att_min)! - 0.01), 1]).range([m.l, m.l + aw]);
  const x2 = d3.scaleSymlog().constant(1).domain([0, d3.max(rows, (r) => r.fan_mean)! * 1.2]).range([m.l + aw + gap, w - m.r]);
  const y = d3.scaleBand().domain(vars).range([m.t, h - m.b]).padding(0.2);
  const off = (s: string) => (sets.indexOf(s) - (sets.length - 1) / 2) * 10;
  const cy = (r: AblRow) => y(r.policy)! + y.bandwidth() / 2 + off(r.dataset);
  const tipOf = (r: AblRow): [string, string?][] => [
    [`${r.variant} · ${r.dataset}`], ["Attainment", `${f3(r.att_mean)} (worst ${f2(r.att_min)})`],
    ["Cells ≥ 0.9", `${r.met} / ${r.cells}`], ["Extra partials", fp(r.fan_mean)],
    ...(has(r) ? [["Δ vs PACE-2", `${d3.format("+.3f")(r.d_att!)} attainment, ${d3.format("+.2~g")(r.d_fan!)} partials`],
      ["p", pfmt(r.p_att!)]] as [string, string][] : []),
  ];
  const lab = Object.fromEntries(rows.map((r) => [r.policy, r.variant]));
  return (
    <div ref={ref} className="chart">
      <div ref={box} className="chart-box">
        <svg width={w} height={h} role="img" aria-label="Ablation: attainment and extra partials per variant">
          <XAxis scale={x1} values={x1.ticks(narrow ? 4 : 5)} y={h - m.b} top={m.t} fmt={d3.format(".2f")}
            label="SLO attainment" labelX={m.l + aw / 2} />
          <line className="ref" x1={x1(0.9)} x2={x1(0.9)} y1={m.t} y2={h - m.b} />
          {!narrow && (
            <XAxis scale={x2} values={[0, 1, 10, 100].filter((t) => t <= x2.domain()[1])} y={h - m.b} top={m.t}
              fmt={d3.format(",")} label="extra partials per window" labelX={(m.l + aw + gap + w - m.r) / 2} />
          )}
          {vars.map((v) => (
            <text key={v} x={m.l - 12} y={y(v)! + y.bandwidth() / 2} dy="0.35em" textAnchor="end"
              className={v === "pace2" ? "strong" : ""}>{lab[v]}</text>
          ))}
          {rows.map((r) => (
            <g key={r.dataset + r.policy} onPointerMove={(e) => show(e, tipOf(r))} onPointerLeave={hide}>
              <line x1={x1(r.att_min)} x2={x1(r.att_mean)} y1={cy(r)} y2={cy(r)} stroke={setColor(r.dataset)} strokeWidth={2} opacity={0.5} />
              <circle cx={x1(r.att_mean)} cy={cy(r)} r={5} fill={setColor(r.dataset)} stroke="var(--card)" strokeWidth={1.5} />
              {!narrow && <rect x={x2(r.fan_mean) - 4.5} y={cy(r) - 4.5} width={9} height={9} rx={2} fill={setColor(r.dataset)} />}
            </g>
          ))}
        </svg>
        {node}
      </div>
      <Legend items={sets.map((s) => ({ key: s, label: s, color: setColor(s) }))} />
    </div>
  );
}

export function AblationTable({ rows }: { rows: AblRow[] }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr><th>Variant</th><th>Data</th><th>Attainment</th><th>Worst</th><th>Cells ≥ 0.9</th><th>Extra partials</th><th>Δ attainment</th><th>p</th><th>Δ partials</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const sig = has(r) && r.p_att! < 0.05;
            return (
              <tr key={r.dataset + r.policy} className={r.policy === "pace2" ? "hl group-start" : ""}>
                <td>{r.variant}</td><td>{r.dataset}</td><td>{f3(r.att_mean)}</td><td>{f2(r.att_min)}</td>
                <td>{r.met} / {r.cells}</td><td>{d3.format(",.1f")(r.fan_mean)}</td>
                <td className={sig ? (r.d_att! < 0 ? "bad" : "ok") : ""}>{has(r) ? d3.format("+.3f")(r.d_att!) : "—"}</td>
                <td>{has(r) ? pfmt(r.p_att!) : "—"}</td>
                <td>{has(r) ? d3.format("+.1f")(r.d_fan!).replace(/^[−+-]0\.0$/, "0.0") : "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
