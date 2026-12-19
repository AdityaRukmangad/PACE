"use client";
import * as d3 from "d3";
import { useEffect, useState } from "react";
import { Card } from "@/components/chart";
import { color, label } from "@/lib/px";

type Row = Record<string, string | number | boolean | null>;
type Col = { key: string; head: string; fmt?: (v: Row[string], r: Row) => string };

const num = (d: number) => (v: Row[string]) => (typeof v === "number" ? d3.format(`,.${d}f`)(v) : "–");

function useCsv(name: string): Row[] | null {
  const [rows, setRows] = useState<Row[] | null>(null);
  useEffect(() => {
    d3.csv(`/data/${name}.csv`, d3.autoType).then((d) => setRows(d as unknown as Row[]));
  }, [name]);
  return rows;
}

/** A results table read from one committed CSV, with the CSV offered for download. */
function CsvCard({ name, title, sub, cols, filter }: {
  name: string; title: string; sub: string; cols: Col[]; filter?: (r: Row) => boolean;
}) {
  const rows = useCsv(name);
  const shown = rows ? rows.filter(filter ?? (() => true)) : null;
  return (
    <Card wide title={title} sub={sub}>
      {!shown ? <div className="loading">Loading…</div> : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr>{cols.map((c) => <th key={c.key}>{c.head}</th>)}</tr></thead>
            <tbody>
              {shown.map((r, i) => (
                <tr key={i}>
                  {cols.map((c) => (
                    <td key={c.key}>
                      {c.key === "policy" ? (
                        <span className="pill"><i className="swatch" style={{ background: color(String(r.policy)) }} />{label(String(r.policy))}</span>
                      ) : c.fmt ? c.fmt(r[c.key], r) : String(r[c.key] ?? "–")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="note"><a href={`/data/${name}.csv`} download>Download {name}.csv</a></p>
    </Card>
  );
}

const GROUPS = [
  ["synthetic", "W4 synthetic, new seeds 9–13 (14 cells × 5 seeds)"],
  ["w1", "W1 taxi, three new days (9 cells × 3 seeds)"],
  ["w23", "W2/W3 recorded 2026-12-19 (12 cells × 3 seeds)"],
] as const;

export function Later() {
  const [g, setG] = useState<(typeof GROUPS)[number][0]>("synthetic");
  return (
    <>
      <div className="grid">
        <Card wide title="What changed after the historical evaluation">
          <ul className="list">
            <li><b>T11, new-tier benchmark (simulated):</b> protocol fixed before any run; PACE-2 is not a majority winner in any group. CheckCo* wins low-parallelism cells at lower attainment; Shuffle attains more at many times the partials. The two SLO-factor-3 cells are infeasible for every policy.</li>
            <li><b>T09, measured in Flink:</b> local MiniCluster, one 4-core machine, synthetic per-record work, PACE-2 as plan replay. Not a distributed deployment.</li>
            <li><b>T12, exact reference (synthetic static instances):</b> PACE-2&apos;s planner places pieces optimally for its own piece-size rule; the rule itself costs about four times the minimum extra pieces in exchange for forecast headroom.</li>
            <li><b>T10:</b> an adaptive minimum-split variant failed its pre-declared tuning rule and was not adopted.</li>
          </ul>
        </Card>
      </div>
      <div className="controls">
        <label className="field">T11 group
          <select value={g} onChange={(e) => setG(e.target.value as typeof g)}>
            {GROUPS.map(([k, t]) => <option key={k} value={k}>{t}</option>)}
          </select>
        </label>
      </div>
      <div className="grid">
        <CsvCard name="t11_tally" title="T11 tally (SIMULATED)"
          sub="Seed means per cell, pre-registered scoring rule with the declared tie rule (attainment, then shared). pace_adaptive is exploratory and not tallied."
          filter={(r) => r.group === g}
          cols={[{ key: "policy", head: "Policy" }, { key: "wins", head: "Wins" }, { key: "shared_wins", head: "Shared" },
            { key: "met", head: "Cells ≥ 0.9" }, { key: "att_mean", head: "Mean attainment", fmt: num(3) },
            { key: "fan_mean", head: "Mean extra partials", fmt: num(1) }, { key: "pareto", head: "Pareto cells" }]} />
        <CsvCard name="t11_paired" title="T11 paired against PACE-2 (SIMULATED)"
          sub="Policy − PACE-2 over cells, bootstrap 95 % CI. Cells share traces across P, so they are not independent; p-values are descriptive."
          filter={(r) => r.group === g}
          cols={[{ key: "policy", head: "Policy" }, { key: "metric", head: "Metric", fmt: (v) => (v === "att" ? "attainment" : "extra partials") },
            { key: "mean_diff", head: "Mean Δ", fmt: num(3) },
            { key: "ci_lo", head: "95 % CI", fmt: (_, r) => `[${num(3)(r.ci_lo)}, ${num(3)(r.ci_hi)}]` },
            { key: "cells", head: "Cells" }, { key: "wilcoxon_p", head: "Wilcoxon p", fmt: num(4) }]} />
        <CsvCard name="t11_drift" title="T11 recovery after a hot-set change (SIMULATED, synthetic W4 s = 1.2)"
          sub="Median over 5 seeds × 2 changes of the 10 s window p99 / T in the first 600 s. Figure: paper/figures/t11_drift_recovery_w4synthetic.pdf."
          cols={[{ key: "policy", head: "Policy" }, { key: "P", head: "P" },
            { key: "windows_above_T_after_change", head: "Windows above T" },
            { key: "peak_p99_over_T", head: "Peak p99 / T", fmt: num(2) }]} />
        <CsvCard name="flink_measured" title="T09 measured in Flink (MEASURED_FLINK, local MiniCluster)"
          sub="P = 4, S = 2, 3 repeats, mean shown. Rate 0 = maximum throughput run. Per-record work is synthetic. See docs/flink_measurement.md."
          cols={[{ key: "workload", head: "Workload" }, { key: "policy", head: "Policy" },
            { key: "rate", head: "Offered rate (rec/s)", fmt: (v) => (v === 0 ? "max" : num(0)(v)) },
            { key: "throughput_rps_mean", head: "Throughput (rec/s)", fmt: num(0) },
            { key: "lat_p99_ms_mean", head: "p99 latency (ms)", fmt: num(1) },
            { key: "partials_mean", head: "Partials", fmt: num(0) },
            { key: "cpu_cores_mean_mean", head: "CPU cores", fmt: num(2) }]} />
        <CsvCard name="t12_exact" title="T12 exact small-scale reference (SYNTHETIC static instances)"
          sub="1,620 instances (P 2–4, 3–8 hot keys), every optimum proven by MILP. Excess = planner − optimum extra pieces; gap = excess / optimum where the optimum is above 0."
          cols={[{ key: "planner", head: "Planner", fmt: (v) => label(String(v)) },
            { key: "heuristic_over_cap", head: "Plans over cap" }, { key: "equal_to_optimum", head: "Equal to optimum" },
            { key: "mean_excess_pieces", head: "Mean excess", fmt: num(2) },
            { key: "gap_median", head: "Gap median", fmt: num(2) },
            { key: "excess_vs_own_rule_optimum", head: "Excess vs own-rule optimum", fmt: num(2) }]} />
        <CsvCard name="t10_adaptive" title="T10 pace_adaptive vs PACE-2 (SIMULATED, not adopted)"
          sub="Paired on the same cells. The real-trace set reuses evaluation data (exploratory, one seed)."
          cols={[{ key: "set", head: "Set", fmt: (v) => (v === "t10_adaptive_w4" ? "W4 new seeds 6–8" : "Real, reused") },
            { key: "cells", head: "Cells" },
            { key: "met_adaptive", head: "≥ 0.9 (adaptive / PACE-2)", fmt: (_, r) => `${r.met_adaptive} / ${r.met_pace2}` },
            { key: "fan_mean_adaptive", head: "Extra partials (adaptive / PACE-2)", fmt: (_, r) => `${num(1)(r.fan_mean_adaptive)} / ${num(1)(r.fan_mean_pace2)}` },
            { key: "head_adaptive", head: "Head-to-head (A / P2 / shared)", fmt: (_, r) => `${r.head_adaptive} / ${r.head_pace2} / ${r.head_shared}` }]} />
      </div>
    </>
  );
}
