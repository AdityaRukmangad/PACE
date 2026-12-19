"use client";
import * as d3 from "d3";
import { useMemo } from "react";
import { useTip, useWidth, Legend } from "./chart";
import { XAxis, YAxis } from "./axis";
import { color, f2, f3, fp } from "@/lib/px";
import type { Tally } from "@/lib/score";

export function WinsBars({ rows }: { rows: Tally[] }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const { box, show, hide, node } = useTip();
  const w = Math.max(300, width);
  const m = { t: 4, r: 40, b: 24, l: 122 }, bh = 26;
  const h = m.t + m.b + rows.length * bh;
  const x = d3.scaleLinear().domain([0, d3.max(rows, (r) => r.wins) || 1]).nice().range([m.l, w - m.r]);
  const y = d3.scaleBand().domain(rows.map((r) => r.policy)).range([m.t, h - m.b]).padding(0.28);
  return (
    <div ref={ref} className="chart">
      <div ref={box} className="chart-box">
        <svg width={w} height={h} role="img" aria-label="Cell wins per policy">
          <XAxis scale={x} values={x.ticks(5)} y={h - m.b} top={m.t} fmt={d3.format("d")} />
          {rows.map((r) => {
            const hl = r.policy === "pace2";
            const cy = y(r.policy)! + y.bandwidth() / 2;
            return (
              <g key={r.policy}
                onPointerMove={(e) => show(e, [[r.policy_label], ["Wins", `${r.wins} cells`],
                  ["Cells ≥ 0.9", `${r.met} of ${r.cells}`], ["Mean attainment", f3(r.att_mean)],
                  ["Extra partials", fp(r.fan_mean)]])}
                onPointerLeave={hide}>
                <text x={m.l - 10} y={cy} dy="0.35em" textAnchor="end" className={hl ? "strong" : ""}>{r.policy_label}</text>
                <rect x={m.l} y={y(r.policy)} height={y.bandwidth()} width={Math.max(0, x(r.wins) - m.l)} rx={4}
                  fill={color(r.policy)} className="grow" />
                <rect x={m.l} y={y(r.policy)! - 3} height={y.bandwidth() + 6} width={w - m.l - m.r} fill="transparent" />
                <text x={x(r.wins) + 8} y={cy} dy="0.35em" className={"num" + (hl ? " strong" : "")}>{r.wins}</text>
              </g>
            );
          })}
        </svg>
        {node}
      </div>
    </div>
  );
}

export type FrontierRow = {
  policy: string; label: string; att: number; lo?: number; fan: number; extra?: [string, string][];
};

export function Frontier({ rows, height = 300, labelAll = false }: {
  rows: FrontierRow[]; height?: number; labelAll?: boolean;
}) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const { box, show, hide, node } = useTip();
  const w = Math.max(300, width), h = height;
  const m = { t: 14, r: 20, b: 44, l: 52 };
  const { x, y, xt, yt } = useMemo(() => {
    const x = d3.scaleSymlog().constant(1)
      .domain([0, Math.max(10, (d3.max(rows, (r) => r.fan) ?? 10) * 1.3)]).range([m.l, w - m.r]);
    const lo = Math.min(0.5, (d3.min(rows, (r) => r.lo ?? r.att) ?? 0.5) - 0.03);
    const y = d3.scaleLinear().domain([Math.max(0, lo), 1]).range([h - m.b, m.t]);
    const xt = [0, 1, 10, 100, 1000, 10000].filter((t) => t <= x.domain()[1]);
    return { x, y, xt, yt: y.ticks(5) };
  }, [rows, w, h, m.l, m.r, m.b, m.t]);
  const labelled = rows.filter((r) => r.policy === "pace2" || labelAll);
  return (
    <div ref={ref} className="chart">
      <div ref={box} className="chart-box">
        <svg width={w} height={h} role="img" aria-label="Attainment against extra partials">
          <YAxis scale={y} values={yt} x={m.l} right={w - m.r} fmt={d3.format(".1f")} label="SLO attainment" labelY={(m.t + h - m.b) / 2} />
          <XAxis scale={x} values={xt} y={h - m.b} fmt={d3.format(",")} label="extra partials per window (log scale)" labelX={(m.l + w - m.r) / 2} />
          {y.domain()[0] <= 0.9 && <line className="ref" x1={m.l} x2={w - m.r} y1={y(0.9)} y2={y(0.9)} />}
          {y.domain()[0] <= 0.9 && <text className="ref-label" x={m.l + 6} y={y(0.9) + 13}>target 0.9</text>}
          {rows.map((r) => r.lo !== undefined && (
            <line key={"l" + r.policy} x1={x(r.fan)} x2={x(r.fan)} y1={y(r.att)} y2={y(r.lo)}
              stroke={color(r.policy)} strokeWidth={2} opacity={0.45} />
          ))}
          {rows.map((r) => (
            <circle key={r.policy} cx={x(r.fan)} cy={y(r.att)} r={r.policy === "pace2" ? 8 : 5.5}
              fill={color(r.policy)} stroke="var(--card)" strokeWidth={2} className="dot"
              onPointerMove={(e) => show(e, [[r.label],
                ["Attainment", f3(r.att) + (r.lo !== undefined ? `  (worst ${f2(r.lo)})` : "")],
                ["Extra partials", fp(r.fan)], ...(r.extra ?? [])])}
              onPointerLeave={hide} />
          ))}
          {labelled.map((r) => (
            <text key={"t" + r.policy} x={x(r.fan) + 11} y={y(r.att)} dy="0.35em"
              className={r.policy === "pace2" ? "strong" : ""}>{r.label}</text>
          ))}
        </svg>
        {node}
      </div>
      <Legend items={rows.map((r) => ({ key: r.policy, label: r.label, color: color(r.policy) }))} />
    </div>
  );
}
