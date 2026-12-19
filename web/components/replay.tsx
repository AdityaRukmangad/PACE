"use client";
import * as d3 from "d3";
import { useEffect, useMemo, useRef, useState } from "react";
import { useWidth } from "./chart";
import { XAxis, YAxis } from "./axis";
import { CRITICAL, byOrder, color, f2, fp, label } from "@/lib/px";
import type { ReplayRow, Scenario } from "@/lib/data";
import type { Winner } from "@/lib/score";

type Epoch = ReplayRow & { u: number[]; b: number[]; okSoFar: number };

// The fresh-evaluation cell each replay scenario re-simulates.
const CELL: Record<string, [string, string]> = {
  w4_s14_p16: ["W4 synthetic", "s=1.4"], w4_s10_p8: ["W4 synthetic", "s=1"], w2_wiki_p16: ["W2 wiki", "wiki"],
};

function useIndex(rows: ReplayRow[]) {
  return useMemo(() => {
    const idx = new Map<string, Epoch[]>();
    for (const r of rows) {
      const k = `${r.scenario}|${r.policy}`;
      if (!idx.has(k)) idx.set(k, []);
      idx.get(k)![r.epoch] = { ...r, u: String(r.util).split(" ").map(Number), b: String(r.backlog).split(" ").map(Number), okSoFar: 0 };
    }
    for (const arr of idx.values()) {
      let ok = 0;
      arr.forEach((e) => { if (e.slo_ok) ok++; e.okSoFar = ok; });
    }
    return idx;
  }, [rows]);
}

export function Replay({ rows, scenarios, winners }: { rows: ReplayRow[]; scenarios: Scenario[]; winners: Winner[] }) {
  const idx = useIndex(rows);
  const [sid, setSid] = useState(scenarios[0].id);
  const s = scenarios.find((x) => x.id === sid)!;
  const pols = useMemo(() => [...new Set(rows.filter((r) => r.scenario === sid).map((r) => r.policy))].sort(byOrder), [rows, sid]);
  const [ds, cell] = CELL[sid] ?? [];
  const win = winners.find((w) => w.dataset === ds && w.cell === cell && w.P === s.P);
  const defaultB = win && win.winner !== "pace2" && pols.includes(win.winner) ? win.winner : "checkco";
  const [a, setA] = useState("pace2");
  const [b, setB] = useState(defaultB);
  const [i, setI] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(4);
  const runA = idx.get(`${sid}|${a}`) ?? [];
  const runB = idx.get(`${sid}|${b}`) ?? [];
  const n = runA.length;

  // playback: epochs advance at speed × 4 per second
  const raf = useRef(0);
  useEffect(() => {
    if (!playing) return;
    let last = 0, acc = 0;
    const tick = (ts: number) => {
      if (last) acc += ((ts - last) / 1000) * speed * 4;
      last = ts;
      const steps = Math.floor(acc);
      acc -= steps;
      if (steps > 0) {
        setI((x) => {
          const nx = Math.min(n - 1, x + steps);
          if (nx >= n - 1) setPlaying(false);
          return nx;
        });
      }
      raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [playing, speed, n]);

  // keyboard: space plays, arrows step
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t.closest("select, input, textarea")) return;
      if (e.code === "Space") { e.preventDefault(); setPlaying((p) => (i >= n - 1 ? (setI(0), true) : !p)); }
      if (e.shiftKey && e.key === "ArrowRight") setI((x) => Math.min(n - 1, x + 6));
      if (e.shiftKey && e.key === "ArrowLeft") setI((x) => Math.max(0, x - 6));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [i, n]);

  const pickScenario = (id: string) => {
    const sc = scenarios.find((x) => x.id === id)!;
    const [d, c] = CELL[id] ?? [];
    const w = winners.find((x) => x.dataset === d && x.cell === c && x.P === sc.P);
    const ps = new Set(rows.filter((r) => r.scenario === id).map((r) => r.policy));
    setPlaying(false); setI(0); setSid(id);
    setB(w && w.winner !== "pace2" && ps.has(w.winner) ? w.winner : "checkco");
  };
  const mins = (i * s.epoch_s) / 60;
  const clock = `${Math.floor(mins / 60)} h ${String(Math.floor(mins % 60)).padStart(2, "0")} min`;

  return (
    <div>
      <div className="controls">
        <label className="field grow">Scenario
          <select value={sid} onChange={(e) => pickScenario(e.target.value)}>
            {scenarios.map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}
          </select>
        </label>
        <label className="field">Left policy
          <select value={a} onChange={(e) => setA(e.target.value)}>
            {pols.map((p) => <option key={p} value={p}>{label(p)}</option>)}
          </select>
        </label>
        <label className="field">Right policy
          <select value={b} onChange={(e) => setB(e.target.value)}>
            {pols.map((p) => <option key={p} value={p}>{label(p)}</option>)}
          </select>
        </label>
        <label className="field">Speed
          <select value={speed} onChange={(e) => setSpeed(+e.target.value)}>
            {[1, 4, 12, 30].map((v) => <option key={v} value={v}>{v}×</option>)}
          </select>
        </label>
        <button type="button" className={"btn play" + (playing ? " on" : "")}
          onClick={() => { if (i >= n - 1) setI(0); setPlaying((p) => !p); }}>
          {playing ? "Pause" : "Play"}
        </button>
      </div>
      <p className="note">
        {s.synthetic ? "Synthetic workload. " : "Real recorded trace. "}
        {n} scored epochs of {s.epoch_s} s; SLO target T = {d3.format(".3~f")(s.t_slo)} s (simulated time units).
        {win && <> In the fresh scoring (all seeds, whole run) this cell was won by <b>{label(win.winner)}</b>.</>}
        {" "}<span className="kbd-hint">Space plays · Shift + arrows step</span>
      </p>
      <div className="scrub">
        <input type="range" min={0} max={n - 1} value={i} onChange={(e) => { setPlaying(false); setI(+e.target.value); }} aria-label="Epoch" />
        <span className="clock">{clock}</span>
      </div>
      <div className="replay-panels">
        <Panel run={runA} policy={a} i={i} s={s} playing={playing} />
        <Panel run={runB} policy={b} i={i} s={s} playing={playing} />
      </div>
      <p className="note" style={{ marginTop: 20 }}>
        p99 latency ÷ SLO target over the whole run (log scale). Above the dotted line the epoch misses the SLO. Click to jump.
      </p>
      <Timeline runs={[[a, runA], [b, runB]]} i={i} n={n} s={s} onJump={(k) => { setPlaying(false); setI(k); }} />
    </div>
  );
}

function Panel({ run, policy, i, s, playing }: { run: Epoch[]; policy: string; i: number; s: Scenario; playing: boolean }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const r = run[i];
  const w = Math.max(260, width), h = 200;
  const m = { t: 10, r: 6, b: 24, l: 32 };
  const y = d3.scaleLinear().domain([0, 2]).range([h - m.b, m.t]).clamp(true);
  const x = d3.scaleBand<number>().domain(d3.range(s.P)).range([m.l, w - m.r]).padding(0.18);
  const maxB = s.epoch_s * 3;
  if (!r) return <div className="card panel" ref={ref} />;
  const cap = r.cap === null || r.cap === undefined ? NaN : +r.cap;
  return (
    <div className="card panel">
      <div className="rp-head">
        <span className="rp-name"><i className="swatch" style={{ background: color(policy) }} />{label(policy)}</span>
        <span className={"status " + (r.slo_ok ? "ok" : "bad")}>{r.slo_ok ? "Meets SLO" : "Misses SLO"}</span>
      </div>
      <div ref={ref} className="chart">
        <svg width={w} height={h} role="img" aria-label="Utilisation of each worker this epoch">
          <YAxis scale={y} values={[0, 0.5, 1, 1.5, 2]} x={m.l} right={w - m.r} fmt={d3.format(".1f")} />
          <line x1={m.l} x2={w - m.r} y1={y(1)} y2={y(1)} stroke={CRITICAL} strokeDasharray="3 3" />
          {isFinite(cap) && (
            <g>
              <line x1={m.l} x2={w - m.r} y1={y(cap)} y2={y(cap)} className="cap" />
              <text x={w - m.r} y={y(cap) - 4} textAnchor="end" className="tiny">plan cap</text>
            </g>
          )}
          {r.u.map((v, k) => (
            <rect key={k} x={x(k)} width={x.bandwidth()} y={y(v)} height={Math.max(0, y(0) - y(v))} rx={2}
              fill={v > 1 ? CRITICAL : color(policy)} className={playing ? "" : "ease"} />
          ))}
          {r.b.map((v, k) => v > 0 && (
            <rect key={"b" + k} x={x(k)! + x.bandwidth() * 0.2} width={x.bandwidth() * 0.6} y={m.t}
              height={Math.min(30, (v / maxB) * 30)} fill="var(--fg)" opacity={0.7} />
          ))}
          <text x={(m.l + w - m.r) / 2} y={h - 6} textAnchor="middle">{s.P} workers · utilisation this epoch</text>
        </svg>
      </div>
      <div className="rp-stats">
        <Stat v={f2(r.p99 / s.t_slo)} l="p99 ÷ SLO now" bad={!r.slo_ok} />
        <Stat v={f2(r.okSoFar / (i + 1))} l="attainment so far" />
        <Stat v={fp(r.extra_partials)} l="extra partials now" />
        <Stat v={f2(r.lambda)} l="imbalance λ now" />
      </div>
    </div>
  );
}

function Stat({ v, l, bad }: { v: string; l: string; bad?: boolean }) {
  return <div className="rp-stat"><div className={"v" + (bad ? " bad" : "")}>{v}</div><div className="l">{l}</div></div>;
}

function Timeline({ runs, i, n, s, onJump }: {
  runs: [string, Epoch[]][]; i: number; n: number; s: Scenario; onJump: (k: number) => void;
}) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const w = Math.max(300, width), h = 180;
  const m = { t: 8, r: 12, b: 26, l: 44 };
  const { x, y, paths } = useMemo(() => {
    const all = runs.flatMap(([, r]) => r.map((q) => q.p99 / s.t_slo)).filter((v) => v > 0);
    const x = d3.scaleLinear().domain([0, n - 1]).range([m.l, w - m.r]);
    const y = d3.scaleLog().domain([Math.max(0.05, d3.min(all)! * 0.9), Math.max(2, d3.max(all)! * 1.1)]).range([h - m.b, m.t]).clamp(true);
    const line = d3.line<Epoch>().defined((q) => !!q && q.p99 > 0).x((q) => x(q.epoch)).y((q) => y(q.p99 / s.t_slo));
    return { x, y, paths: runs.map(([p, r]) => [p, line(r) ?? ""] as const) };
  }, [runs, n, s, w, m.l, m.r, m.b, m.t]);
  const yt = y.ticks(4).filter((v) => [0.1, 1, 10, 100, 1000].includes(v));
  return (
    <div ref={ref} className="chart">
      <svg width={w} height={h} role="img" aria-label="p99 over SLO per epoch" style={{ cursor: "pointer" }}
        onClick={(e) => {
          const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
          onJump(Math.max(0, Math.min(n - 1, Math.round(x.invert(e.clientX - r.left)))));
        }}>
        <YAxis scale={y} values={yt} x={m.l} right={w - m.r} fmt={d3.format("~g")} />
        <XAxis scale={x} values={x.ticks(Math.max(2, Math.floor((w - m.l - m.r) / 70)))} y={h - m.b} fmt={(e) => `${d3.format("d")((e * s.epoch_s) / 60)} min`} />
        <line x1={m.l} x2={w - m.r} y1={y(1)} y2={y(1)} stroke={CRITICAL} strokeDasharray="3 3" />
        {paths.map(([p, d], k) => (
          <path key={p + k} d={d} fill="none" stroke={color(p)} strokeWidth={k === 0 ? 1.7 : 1.3} opacity={k === 0 ? 1 : 0.85} />
        ))}
        <line x1={x(i)} x2={x(i)} y1={m.t} y2={h - m.b} stroke="var(--fg)" />
      </svg>
    </div>
  );
}
