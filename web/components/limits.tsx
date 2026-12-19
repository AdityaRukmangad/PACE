"use client";
import { color, f2, f3 } from "@/lib/px";
import type { FidelityRow } from "@/lib/data";

/** E0-lite: simulator vs Flink MiniCluster per-subtask record counts (routing, no timing). */
export function FidelityTable({ rows }: { rows: FidelityRow[] }) {
  if (!rows.length) return <p className="note">No fidelity results in this bundle.</p>;
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr><th>Policy</th><th>In Flink</th><th>P</th><th>Windows</th><th>Identical windows</th>
            <th>Largest worker difference</th><th>Imbalance, simulator</th><th>Imbalance, Flink</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={`${r.policy}${r.P}`}>
              <td><span className="pill"><i className="swatch" style={{ background: color(r.policy) }} />{r.policy_label}</span></td>
              <td>{r.flink_policy === "plan" ? "plan replay" : r.flink_policy}</td>
              <td>{r.P}</td><td>{r.epochs}</td><td>{f2(r.exact_epochs * 100)} %</td>
              <td>{f2(r.max_rel_worker_diff * 100)} %</td>
              <td>{f3(r.lambda_sim_median)}</td><td>{f3(r.lambda_flink_median)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
