"use client";
import * as d3 from "d3";
import { useEffect, useState } from "react";
import { Card } from "@/components/chart";
import { color, label } from "@/lib/px";
import { Term, Why } from "@/components/glossary";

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
function CsvCard({ name, title, sub, why, cols, filter }: {
  name: string; title: string; sub: string; why?: React.ReactNode; cols: Col[]; filter?: (r: Row) => boolean;
}) {
  const rows = useCsv(name);
  const shown = rows ? rows.filter(filter ?? (() => true)) : null;
  return (
    <Card wide title={title} sub={sub}>
      {why && <Why>{why}</Why>}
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
  ["synthetic", "W4 synthetic, new seeds 9–13 (14 cells × 5 seeds)", 14],
  ["w1", "W1 taxi, three new days (9 cells × 3 seeds)", 9],
  ["w23", "W2/W3 recorded 2026-12-19 (12 cells × 3 seeds)", 12],
] as const;
const CELLS = GROUPS.reduce((a, g) => a + g[2], 0);

/** Headline numbers of the newest benchmark (T11), summed over its three groups. */
export function LatestKpis() {
  const rows = useCsv("t11_tally");
  if (!rows) return <div className="loading">Loading…</div>;
  const sum = (p: string, k: string) => d3.sum(rows.filter((r) => r.policy === p), (r) => Number(r[k]));
  const pols = [...new Set(rows.map((r) => String(r.policy)))];
  const best = pols.filter((p) => p !== "pace2").sort((a, b) => sum(b, "wins") - sum(a, "wins"))[0];
  const rivals = pols.filter((p) => p !== "pace2" && sum(p, "wins") === sum(best, "wins") && sum(p, "shared_wins") === sum(best, "shared_wins"));
  const splitters = pols.filter((p) => p !== "pace2" && p !== "shuffle" && p !== "hash" && p !== "salting");
  const bestMet = Math.max(...splitters.map((p) => sum(p, "met")));
  return (
    <div className="kpis">
      <div className="card kpi accent">
        <div className="kpi-label">Cells won by PACE-2</div>
        <div className="kpi-value">{sum("pace2", "wins")}<small> / {CELLS}</small></div>
        <div className="kpi-note">plus {sum("pace2", "shared_wins")} shared (exact ties); the most of any policy, not a majority</div>
      </div>
      <div className="card kpi">
        <div className="kpi-label">Closest rivals</div>
        <div className="kpi-value">{sum(best, "wins")}<small> wins each</small></div>
        <div className="kpi-note">{rivals.map(label).join(" and ")}, each + {sum(best, "shared_wins")} shared</div>
      </div>
      <div className="card kpi">
        <div className="kpi-label">Cells where PACE-2 meets the <Term k="target T">target</Term></div>
        <div className="kpi-value">{sum("pace2", "met")}<small> / {CELLS}</small></div>
        <div className="kpi-note">best other key-splitter: {bestMet}; round-robin {sum("shuffle", "met")} at far higher cost</div>
      </div>
      <div className="card kpi">
        <div className="kpi-label">Back on time after the hot keys change</div>
        <div className="kpi-value">2<small> windows</small></div>
        <div className="kpi-note">PACE-2 at P = 8 and 32; PACE and CheckCo* need 5–19 (synthetic)</div>
      </div>
    </div>
  );
}

export function Later() {
  const [g, setG] = useState<(typeof GROUPS)[number][0]>("w23");
  return (
    <>
      <div className="grid">
        <Card wide title={<>Newest results<span className="tag new">latest</span></>}>
          <ul className="list">
            <li><b>A second, larger benchmark (T11, <Term k="simulated" />):</b> declared before any run, with more seeds and newly recorded streams. PACE-2 leads on the new Wikimedia/Bluesky recordings, ties CheckCo* on <Term k="synthetic" /> data and trails PACE-lazy on taxi data. It never wins a majority, but it meets the target in more cells than any other key-splitter.</li>
            <li><b>Measured in a real Flink job (T09):</b> on one 4-core machine, PACE-2 has the highest throughput and the lowest <Term k="p99" /> under load on both traces tested. This is a local run, not a cluster.</li>
            <li><b>Distance from the best possible plan (T12):</b> on 1,620 small instances solved exactly, PACE uses about four times the minimum number of <Term k="extra partials">extra pieces</Term>. All of it comes from its piece-size rule (kept as headroom for forecast error), not from where pieces are placed.</li>
            <li><b>An idea that did not work (T10):</b> an adaptive variant that splits less failed its pre-declared test and was not adopted.</li>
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
        <CsvCard name="t11_tally" title="T11: who wins each group (SIMULATED)"
          why={<>For the chosen group: how many <Term k="cell">cells</Term> each policy won under the <Term k="scoring rule" />, how often it met the 0.9 target, and what it cost in <Term k="extra partials" />. Higher wins and attainment with fewer partials is better.</>}
          sub="Seed means per cell, pre-registered scoring rule with the declared tie rule (attainment, then shared). pace_adaptive is exploratory and not tallied."
          filter={(r) => r.group === g}
          cols={[{ key: "policy", head: "Policy" }, { key: "wins", head: "Wins" }, { key: "shared_wins", head: "Shared" },
            { key: "met", head: "Cells ≥ 0.9" }, { key: "att_mean", head: "Mean attainment", fmt: num(3) },
            { key: "fan_mean", head: "Mean extra partials", fmt: num(1) }, { key: "pareto", head: "Pareto cells" }]} />
        <CsvCard name="t11_paired" title="T11: each policy compared with PACE-2 (SIMULATED)"
          why={<>How much better or worse each policy is than PACE-2 on the same cells. A negative attainment Δ means it meets the target less often; a positive partials Δ means it splits more. If the 95 % interval excludes 0, the difference is consistent.</>}
          sub="Policy − PACE-2 over cells, bootstrap 95 % CI. Cells share traces across P, so they are not independent; p-values are descriptive."
          filter={(r) => r.group === g}
          cols={[{ key: "policy", head: "Policy" }, { key: "metric", head: "Metric", fmt: (v) => (v === "att" ? "attainment" : "extra partials") },
            { key: "mean_diff", head: "Mean Δ", fmt: num(3) },
            { key: "ci_lo", head: "95 % CI", fmt: (_, r) => `[${num(3)(r.ci_lo)}, ${num(3)(r.ci_hi)}]` },
            { key: "cells", head: "Cells" }, { key: "wilcoxon_p", head: "Wilcoxon p", fmt: num(4) }]} />
        <CsvCard name="t11_drift" title="T11: recovery when the hot keys suddenly change (SIMULATED, synthetic)"
          why={<>After the popular keys switch, how many 10 s windows stay over the latency target. Fewer is better. PACE-2 spreads a newly hot key inside the same window, so it recovers in 2; policies that wait for the next plan take 5–19.</>}
          sub="Median over 5 seeds × 2 changes of the 10 s window p99 / T in the first 600 s. Figure: paper/figures/t11_drift_recovery_w4synthetic.pdf."
          cols={[{ key: "policy", head: "Policy" }, { key: "P", head: "P" },
            { key: "windows_above_T_after_change", head: "Windows above T" },
            { key: "peak_p99_over_T", head: "Peak p99 / T", fmt: num(2) }]} />
        <CsvCard name="flink_measured" title="T09: measured in a real Flink job (MEASURED, local MiniCluster)"
          why={<>Real numbers, not simulated. &quot;max&quot; rows show the highest throughput each policy sustains; the other rows show latency at a fixed input rate. Higher throughput and lower p99 are better; partials show the merge cost.</>}
          sub="P = 4, S = 2, 3 repeats, mean shown. Rate 0 = maximum throughput run. Per-record work is synthetic. See docs/flink_measurement.md."
          cols={[{ key: "workload", head: "Workload" }, { key: "policy", head: "Policy" },
            { key: "rate", head: "Offered rate (rec/s)", fmt: (v) => (v === 0 ? "max" : num(0)(v)) },
            { key: "throughput_rps_mean", head: "Throughput (rec/s)", fmt: num(0) },
            { key: "lat_p99_ms_mean", head: "p99 latency (ms)", fmt: num(1) },
            { key: "partials_mean", head: "Partials", fmt: num(0) },
            { key: "cpu_cores_mean_mean", head: "CPU cores", fmt: num(2) }]} />
        <CsvCard name="t12_exact" title="T12: distance from the best possible plan (SYNTHETIC instances)"
          why={<>Each planner is compared with the <Term k="exact optimum" />. &quot;Mean excess&quot; is how many more pieces it uses than necessary; &quot;excess vs own-rule optimum&quot; = 0 means its placement is perfect given its own piece-size rule. Plans over cap break the latency budget.</>}
          sub="1,620 instances (P 2–4, 3–8 hot keys), every optimum proven by MILP. Excess = planner − optimum extra pieces; gap = excess / optimum where the optimum is above 0."
          cols={[{ key: "planner", head: "Planner", fmt: (v) => label(String(v)) },
            { key: "heuristic_over_cap", head: "Plans over cap" }, { key: "equal_to_optimum", head: "Equal to optimum" },
            { key: "mean_excess_pieces", head: "Mean excess", fmt: num(2) },
            { key: "gap_median", head: "Gap median", fmt: num(2) },
            { key: "excess_vs_own_rule_optimum", head: "Excess vs own-rule optimum", fmt: num(2) }]} />
        <CsvCard name="t10_adaptive" title="T10: adaptive variant vs PACE-2 (SIMULATED, not adopted)"
          why={<>A variant that tries a cheaper plan first. It failed the tuning rule fixed in advance. On new seeds it met the target in the same cells as PACE-2 with about 2 % fewer partials, but where its routing differed its attainment was lower, so PACE-2 stays the method.</>}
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
