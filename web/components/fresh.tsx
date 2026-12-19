"use client";
import * as d3 from "d3";
import { color, f2, f3, fp } from "@/lib/px";
import type { Tally, Winner } from "@/lib/score";

export function WinnerGrid({ rows }: { rows: Winner[] }) {
  const Ps = [...new Set(rows.map((r) => r.P))].sort((a, b) => a - b);
  const groups = d3.groups(rows, (r) => `${r.dataset} · ${r.cell}`);
  return (
    <div className="table-wrap">
      <table className="table grid-table">
        <thead>
          <tr><th>Data · cell</th>{Ps.map((p) => <th key={p}>P = {p}</th>)}</tr>
        </thead>
        <tbody>
          {groups.map(([k, rs]) => (
            <tr key={k}>
              <td>{k}</td>
              {Ps.map((p) => {
                const r = rs.find((x) => x.P === p);
                if (!r) return <td key={p} />;
                const p2 = r.winner === "pace2";
                return (
                  <td key={p} className={p2 ? "win-p2" : ""}>
                    <div className="pill end">
                      <i className="swatch" style={{ background: color(r.winner) }} />
                      <span className={p2 ? "strong" : ""}>{r.winner_label}{r.tied ? " †" : ""}{r.met ? "" : " (none ≥ 0.9)"}</span>
                    </div>
                    {r.pace2_att !== null && (
                      <div className="note tight">PACE-2 {f2(r.pace2_att)} · {fp(r.pace2_fan!)}</div>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function TallyTable({ rows }: { rows: Tally[] }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr><th>Policy</th><th>Wins</th><th>Wins, declared tie rule</th><th>Pareto</th><th>Cells ≥ 0.9</th><th>Attainment mean</th><th>Attainment worst</th><th>Extra partials</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.policy} className={r.policy === "pace2" ? "hl" : ""}>
              <td><span className="pill"><i className="swatch" style={{ background: color(r.policy) }} />{r.policy_label}</span></td>
              <td>{r.wins}</td>
              <td className="muted">{r.wins_declared}{r.shared_declared ? ` + ${r.shared_declared} shared` : ""}</td>
              <td>{r.pareto}</td><td>{r.met} / {r.cells}</td>
              <td>{f3(r.att_mean)}</td><td>{f2(r.att_min)}</td><td>{d3.format(",.1f")(r.fan_mean)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
