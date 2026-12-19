"use client";
import { useEffect, useMemo, useState } from "react";
import { useData, useReplay, type Data } from "@/lib/data";
import { headline, tally, winsBy } from "@/lib/score";
import { byOrder, f2, label } from "@/lib/px";
import { Card } from "@/components/chart";
import { Frontier, WinsBars } from "@/components/overview";
import { TallyTable, WinnerGrid } from "@/components/fresh";
import { AblationDots, AblationTable } from "@/components/ablation";
import { FidelityTable } from "@/components/limits";
import { ExpHeat, ForecastTable, SkewChart } from "@/components/experiments";
import { Replay } from "@/components/replay";
import { LatestKpis, Later } from "@/components/later";
import { Glossary, Term, Why } from "@/components/glossary";
import * as d3 from "d3";

const TABS = [
  ["overview", "Overview"], ["later", "Latest results"], ["replay", "Live replay"],
  ["results", "Earlier results (historical)"], ["limits", "Ablation and checks (historical)"],
] as const;
type Tab = (typeof TABS)[number][0];

export default function Page() {
  const { data, error } = useData();
  const [tab, setTab] = useState<Tab>("overview");

  useEffect(() => {
    const h = location.hash.slice(1);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the hash is only readable after hydration
    if (TABS.some(([t]) => t === h)) setTab(h as Tab);
  }, []);
  const go = (t: Tab) => { setTab(t); history.replaceState(null, "", "#" + t); };

  // arrow keys move between tabs (presenting)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.shiftKey || e.altKey || e.metaKey || e.ctrlKey) return;
      if ((e.target as HTMLElement).closest("select, input, textarea")) return;
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      const i = TABS.findIndex(([t]) => t === tab) + (e.key === "ArrowRight" ? 1 : -1);
      go(TABS[(i + TABS.length) % TABS.length][0]);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <main className="page">
      <header className="head">
        <span className="kicker">PACE · SLO-driven key splitting for skewed stream aggregation</span>
        <h1>How the partitioners compare</h1>
        <p className="lede">
          When a few keys carry most of a stream, the worker that owns them falls behind and latency spikes.
          PACE splits only the hottest keys, only as much as a <Term k="target T">latency target</Term> needs.
          This dashboard compares it with the usual fixes on real and <Term k="synthetic" /> data:
          the newest results first, then the earlier evaluation, labelled <i>historical</i>.
        </p>
      </header>

      <nav className="tabs" role="tablist" aria-label="Sections">
        {TABS.map(([t, name]) => (
          <button key={t} role="tab" aria-selected={tab === t} className="tab" onClick={() => go(t)}>{name}</button>
        ))}
      </nav>

      {error && <p className="note bad">The results did not load: {error}</p>}
      {!data && !error && <div className="loading">Loading results…</div>}
      {data && (
        <div key={tab} className="fade">
          {tab === "overview" && <Overview data={data} />}
          {tab === "replay" && <ReplayTab data={data} />}
          {tab === "results" && <><Fresh data={data} /><Experiments data={data} /></>}
          {tab === "limits" && <><Ablation data={data} /><Gates data={data} /></>}
          {tab === "later" && <Later />}
        </div>
      )}
      <footer className="foot">
        Latency is <Term k="simulated" /> unless marked MEASURED (T09, local Flink). <Term k="starred baseline">Starred baselines</Term> are
        our reimplementations. W4 is synthetic. Paper, slides and RESULTS.md report the same numbers. ← → switch sections.
      </footer>
    </main>
  );
}

function Overview({ data }: { data: Data }) {
  const t = useMemo(() => tally(data), [data]);
  const h = headline(data);
  const w4 = (big: boolean) => (w: { dataset: string; P: number }) =>
    w.dataset.startsWith("W4") && (big ? w.P >= 16 : w.P <= 8);
  const ds = (name: string) => (w: { dataset: string }) => w.dataset === name;
  const bigP2 = winsBy(data, w4(true), "pace2"), w2P2 = winsBy(data, ds("W2 wiki"), "pace2");
  const smallCc = winsBy(data, w4(false), "checkco"), w3Cc = winsBy(data, ds("W3 likes"), "checkco");
  const w1Lazy = winsBy(data, ds("W1 taxi"), "pace_lazy");
  const rows = t.map((r) => ({
    policy: r.policy, label: r.policy_label, att: r.att_mean, lo: r.att_min, fan: r.fan_mean,
    extra: [["Wins", String(r.wins)]] as [string, string][],
  }));
  const seeds = [...new Set(data.fresh.map((r) => `${r.dataset}: ${r.seeds}`))].join(", ");
  return (
    <>
      <div className="grid">
        <Card wide title="In plain words">
          <ul className="list">
            <li><b>The problem:</b> stream engines send every record of a key to one worker. With <Term k="skew" />, the worker holding the hottest keys falls behind and the slowest records (<Term k="p99" /> latency) blow up.</li>
            <li><b>The usual fixes</b> either send every key everywhere (balanced, but every key must be merged: many <Term k="extra partials" />) or split hot keys without a latency goal.</li>
            <li><b>PACE-2</b> predicts each window&apos;s hot keys and splits them just enough to keep every worker under a load cap derived from the latency target, so it meets the target with few extra partials.</li>
            <li><b>How we judge:</b> in each test <Term k="cell" />, among the policies that are on time in ≥ 90 % of windows (<Term k="SLO attainment" /> ≥ 0.9), the one with the fewest extra partials wins.</li>
          </ul>
        </Card>
      </div>
      <h2 className="section-title">Latest benchmark<span className="tag new">latest</span></h2>
      <LatestKpis />
      <p className="note">35 cells: 14 synthetic (5 seeds), 9 taxi and 12 newly recorded Wikimedia/Bluesky (3 seeds). Details, Flink measurements and the exact-optimum check are under Latest results.</p>
      <h2 className="section-title">Earlier fresh-data evaluation<span className="tag old">historical</span></h2>
      <div className="kpis">
        <Kpi label="PACE-2 cell wins" value={<>{h.p2.wins}<small> / {h.cells}</small></>} note="fewest extra partials among policies with attainment ≥ 0.9" accent />
        <Kpi label="Cells where PACE-2 meets the target" value={<>{h.p2.met}<small> / {h.cells}</small></>} note="SLO attainment ≥ 0.9: share of scored windows with p99 ≤ T" />
        <Kpi label="PACE-2 mean attainment" value={f2(h.p2.att_mean)} note={`worst cell ${f2(h.p2.att_min)}`} />
        <Kpi label="Runner-up" value={h.runner.policy_label} note={`${h.runner.wins} wins; ${h.tied} of ${h.cells} cells were ties (see Earlier results)`} />
      </div>
      <div className="grid">
        <Card title="Cell wins by policy" sub={`Historical fresh-data evaluation, ${h.cells} cells (W1, W2, W3 real; W4 synthetic); seeds per cell: ${seeds}. Pre-registered rule; local-global (B2) is an upper bound and excluded. Simulated.`}>
          <Why>How many test settings each policy won. PACE-2 won the most, but fewer than half.</Why>
          <WinsBars rows={t} />
        </Card>
        <Card title="Attainment against cost, all fresh cells" sub="Each policy at its mean extra partials per window (log scale) and mean attainment over all cells; the line runs down to its worst cell. Simulated.">
          <Why>The trade-off in one picture: <b>up</b> = more often on time, <b>left</b> = cheaper. The best policies sit top-left; PACE-2 is there, round-robin is on time but far to the right (expensive).</Why>
          <Frontier rows={rows} height={290} />
        </Card>
        <Card title="What the results say" wide>
          <ul className="list">
            <li><b>Where PACE-2 wins:</b> W4 at P ≥ 16 ({bigP2.wins} of {bigP2.cells} cells) and the Wikimedia day ({w2P2.wins} of {w2P2.cells}).</li>
            <li><b>Where it loses:</b> CheckCo* takes W4 at P ≤ 8 ({smallCc.wins} of {smallCc.cells}) and the low-skew Bluesky control ({w3Cc.wins} of {w3Cc.cells}), usually without splitting at all; PACE-lazy takes {w1Lazy.wins} of {w1Lazy.cells} taxi cells.</li>
            <li><b>Read with care:</b> latency is simulated (routing is checked against Flink, timing is not); {h.tied} cells were exact ties, broken alphabetically in the published tally; CheckCo* and D-/W-Choices* are reimplemented from summaries; PACE-2 is a revision made after earlier losses, tuned on separate data and frozen before these runs.</li>
          </ul>
        </Card>
        <Glossary />
      </div>
    </>
  );
}

function Kpi({ label, value, note, accent }: { label: string; value: React.ReactNode; note: string; accent?: boolean }) {
  return (
    <div className={"card kpi" + (accent ? " accent" : "")}>
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value}</div>
      <div className="kpi-note">{note}</div>
    </div>
  );
}

function ReplayTab({ data }: { data: Data }) {
  const rows = useReplay();
  return (
    <Card title="Replay: the partitioners on the same stream" wide
      sub="A replay of precomputed simulator output, not a live stream. Each bar is one worker's utilisation in a 10 s window (1.0 = saturated; red past it); the light cap above a bar marks records still waiting in its queue. Runs are re-simulated with exactly the fresh-evaluation configuration and match the stored results window for window.">
      <Why>Each policy routes the same stream; watch how evenly the workers are loaded. With hash routing one bar shoots past 1.0 (overloaded) and latency rises; PACE-2 keeps the bars level while splitting few keys.</Why>
      {rows ? <Replay rows={rows} scenarios={data.scenarios} winners={data.winners} /> : <div className="loading">Loading replay (3.5 MB)…</div>}
    </Card>
  );
}

function Fresh({ data }: { data: Data }) {
  const [ds, setDs] = useState<string>("");
  const sets = [...new Set(data.fresh.map((r) => r.dataset))];
  const rows = data.fresh.filter((r) => !ds || r.dataset === ds);
  const pts = d3.groups(rows, (r) => r.policy).map(([policy, g]) => ({
    policy, label: g[0].policy_label, att: d3.mean(g, (r) => r.attainment)!, lo: d3.min(g, (r) => r.attainment)!,
    fan: d3.mean(g, (r) => r.extra_partials)!, extra: [["Cells", String(g.length)]] as [string, string][],
  })).sort((a, b) => byOrder(a.policy, b.policy));
  const ws = data.winners.filter((w) => !ds || w.dataset === ds);
  const tied = ws.filter((w) => w.tied);
  return (
    <>
      <div className="controls">
        <label className="field">Dataset
          <select value={ds} onChange={(e) => setDs(e.target.value)}>
            <option value="">All datasets</option>
            {sets.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
      </div>
      <div className="grid">
        <Card wide title={<>Attainment against extra partials<span className="tag old">historical</span></>} sub={`Historical fresh-data evaluation, ${ws.length} cells, seed means. Mean over the selected cells; the vertical line runs down to the policy's worst cell. Dotted: the 0.9 target. Simulated.`}>
          <Why>Up = more often on time, left = fewer extra partials. Pick a dataset above to see where each policy sits on it.</Why>
          <Frontier rows={pts} height={340} labelAll />
        </Card>
        <Card wide title="Winner of every cell (regime map)" sub="Fewest extra partials among policies with attainment ≥ 0.9; if none reaches it, highest attainment (analysis/scoring.py). Below each winner: PACE-2's attainment and extra partials in that cell. †: a tie.">
          <Why>Each square is one test setting (dataset × workers P), coloured by its winner. Blue squares are PACE-2 wins; the small numbers show how PACE-2 did there even when it lost.</Why>
          <WinnerGrid rows={ws} />
        </Card>
        <Card wide title="Tally" sub="Wins as published. Ties were broken alphabetically then; the rule declared for new evaluations (higher attainment, then shared) is shown alongside, as a disclosure, not a claim. Pareto: no other policy at least as good on both attainment and partials and better on one.">
          <Why>Counts per policy: wins, <Term k="Pareto" /> cells (not beaten on both measures), and cells meeting the target.</Why>
          <TallyTable rows={tally(data, ds || null)} />
        </Card>
        {tied.length > 0 && (
          <Card wide title={`Tied cells (${tied.length} of ${ws.length})`} sub="Policies with equal extra partials that all meet 0.9.">
            <ul className="list">
              {tied.map((w) => (
                <li key={`${w.dataset}${w.cell}${w.P}`}>
                  <b>{w.dataset} · {w.cell} · P = {w.P}:</b> {w.tied.split("|").map(label).join(", ")}. Published winner {w.winner_label};
                  declared rule {w.winner_declared.split("|").map(label).join(" + ")}.
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </>
  );
}

function Ablation({ data }: { data: Data }) {
  return (
    <div className="grid">
      <Card wide title={<>What each PACE-2 change contributes<span className="tag old">historical</span></>} sub="One component removed at a time on the fresh data; analysis only, nothing adopted from it. Dot: mean over cells; line: down to the worst cell; square: extra partials.">
        <Why>Each row switches off one part of PACE-2. A dot further left than PACE-2&apos;s means that part was helping (attainment drops without it).</Why>
        <AblationDots rows={data.ablation} />
      </Card>
      <Card wide title="Ablation table" sub="Δ is the paired mean change against frozen PACE-2 over (cell, seed) runs; p from a Wilcoxon signed-rank test, uncorrected. Coloured: p < 0.05.">
        <AblationTable rows={data.ablation} />
      </Card>
    </div>
  );
}

function Experiments({ data }: { data: Data }) {
  const exps = [...new Set(data.experiments.map((r) => r.experiment))];
  const [ex, setEx] = useState(exps[0]);
  const [metric, setMetric] = useState<"attainment" | "extra_partials">("attainment");
  return (
    <>
      <div className="controls">
        <label className="field grow">Experiment
          <select value={ex} onChange={(e) => setEx(e.target.value)}>
            {exps.map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
        </label>
        <div className="field">Metric
          <div className="seg">
            <button type="button" className={metric === "attainment" ? "on" : ""} onClick={() => setMetric("attainment")}>SLO attainment</button>
            <button type="button" className={metric === "extra_partials" ? "on" : ""} onClick={() => setMetric("extra_partials")}>Extra partials</button>
          </div>
        </div>
      </div>
      <div className="grid">
        <Card wide title={<>Earlier experiments: every policy in every setting<span className="tag old">historical</span></>} sub="Historical runs (original PACE and the first revision; PACE-2 did not exist yet). Mean over seeds. Darker is better: higher attainment, or fewer extra partials. Point at a cell for every number. Simulated.">
          <Why>The experiments run before PACE-2 existed (original PACE). Each square is one policy in one setting; darker is better.</Why>
          <ExpHeat rows={data.experiments.filter((r) => r.experiment === ex)} metric={metric} />
        </Card>
        <Card title="How skewed the real traces are" sub="Imbalance under hash routing (max ÷ mean worker load, median epoch). Dashed: the balls-into-bins floor of a uniform stream.">
          <Why>Why the problem matters: on real data the busiest worker carries up to 7.6 × its fair share under hash routing (<Term k="imbalance λ" />).</Why>
          <SkewChart rows={data.skew} />
        </Card>
        <Card title="Does the seasonal forecaster beat EWMA?" sub="Gate G2 asked for forecast error ≤ 0.8 × EWMA's on W1. It fails at both resolutions; the forecast claim is withdrawn.">
          <ForecastTable rows={data.forecast} />
        </Card>
      </div>
    </>
  );
}

function Gates({ data }: { data: Data }) {
  const g0 = data.skew.find((r) => r.trace === "w2_wiki_e10s" && r.P === 16);
  const fc = (res: string) => data.forecast.find((r) => r.resolution === res)?.ratio;
  return (
    <div className="grid">
      <Card wide title={<>Pre-registered gates<span className="tag old">historical</span></>} sub="Fixed before the study. A failed gate is reported, not dropped.">
        <Why>Pass/fail checks we set before running anything, so results could not be cherry-picked. One failed (forecasting did not beat a simple average), and that claim was dropped.</Why>
        <div className="table-wrap">
          <table className="table gates">
            <thead><tr><th>Gate</th><th>Condition</th><th>Status</th></tr></thead>
            <tbody>
              <tr><td>G0</td><td>A real workload has hash imbalance λ ≥ 2 at P = 16</td><td><span className="status ok">Passes</span>: W2 wiki λ = {g0 ? f2(g0.lambda_median) : "—"} (floor {g0 ? f2(g0.lambda_floor_median) : "—"})</td></tr>
              <tr><td>G1</td><td>Measured per-key cost CV ≥ 0.3 on a real workload</td><td><span className="status warn">Not measured</span>: only proxies (W1 fare, W2 comment length); E5 uses synthetic cost</td></tr>
              <tr><td>G2</td><td>Forecast MAE ≤ 0.8 × EWMA MAE on W1</td><td><span className="status bad">Fails</span>: ratio {f2(fc("60 s") ?? NaN)} at 60 s, {f2(fc("15 min") ?? NaN)} at 15 min</td></tr>
              <tr><td>G3</td><td>PACE meets the SLO with ≤ 0.8 × the fan-out of D-Choices / CheckCo</td><td><span className="status ok">Passes</span> against D-Choices* and PKG; <span className="status bad">fails</span> against CheckCo* (original PACE, W4 grid)</td></tr>
              <tr><td>G4</td><td>No baseline beats PACE everywhere</td><td><span className="status ok">Holds on fresh data, on means</span>: averaged over all fresh cells no policy beats PACE-2 on both attainment and partials (Shuffle attains more at far higher cost). Per cell, other policies do win (see Results)</td></tr>
            </tbody>
          </table>
        </div>
      </Card>
      <Card wide title="Measured in Flink: routing only" sub="Measured, not simulated: the same synthetic trace routed by the simulator and by a Flink MiniCluster; per-subtask record counts compared (E0-lite). Local Flink throughput and latency (T09) are under Latest results.">
        <Why>Whether the simulator sends records to the same workers as real Flink does. Differences under 1 % on average mean the simulated routing is trustworthy.</Why>
        <FidelityTable rows={data.fidelity} />
      </Card>
      <Card title="How the numbers are made">
        <dl className="defs">
          <dt>SLO attainment</dt><dd>Fraction of scored windows (10 s; 60 s for W1) whose simulated p99 response time is within T = 5 × the uncontended p99. Warm-up windows are not scored.</dd>
          <dt>Extra partials</dt><dd>Partial results per window beyond one per key: a proxy for the merge and state cost of splitting. CPU, memory and network bytes are not measured.</dd>
          <dt>Capacity</dt><dd>Workers sized so the reference epoch runs at load 0.75: the mean epoch on W4, the 95th-percentile epoch on the diurnal real traces.</dd>
          <dt>Fresh data</dt><dd>W4 seeds 4–5, a different Wikimedia day, a new Bluesky replay and unused taxi days, none seen by design or tuning.</dd>
          <dt>Starred baselines</dt><dd>CheckCo*, D-Choices*, W-Choices* are provisional reimplementations from published summaries.</dd>
        </dl>
      </Card>
      <Card title="What PACE-2 changes">
        <dl className="defs">
          <dt>C · holder choice</dt><dd>A split key&apos;s record goes to whichever of its holders is least loaded in the source&apos;s view.</dd>
          <dt>D · drain-aware plan</dt><dd>Backlog per epoch is added to a worker&apos;s load before keys are placed.</dd>
          <dt>E · in-window escalation</dt><dd>A key the forecast missed is spread within the epoch once its local count passes the per-worker forecast.</dd>
          <dt>P · least-loaded placement</dt><dd>Unsplit tracked keys go to the least-loaded worker, largest first.</dd>
          <dt>M · pooled margin</dt><dd>Per-key uncertainty margins are scaled by √Σm² / Σm instead of added.</dd>
        </dl>
      </Card>
    </div>
  );
}
