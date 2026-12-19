import type { ReactNode } from "react";
import { Card } from "@/components/chart";

/** Plain-language definitions, shown on hover (or keyboard focus) and in the glossary card. */
export const GLOSSARY = {
  "SLO attainment":
    "The share of 10-second windows in which 99 % of records finished within the latency target T. 1.0 = always on time; 0.9 is the pass mark used here.",
  p99: "The 99th-percentile latency: 99 out of 100 records finish faster than this. It captures the slow tail, not the average.",
  "target T": "The latency budget a window must meet: 5 × the p99 an idle system would have. A window is 'on time' if its p99 is at most T.",
  "extra partials":
    "When a hot key is split over several workers, each produces its own partial result, which must be merged later. Extra partials count those additional pieces per window: a measure of the merge and memory cost of splitting. 0 = no key was split.",
  cell: "One test setting: a workload (dataset) at one parallelism P. Every policy runs on exactly the same data in a cell, and one policy is declared its winner.",
  "scoring rule":
    "Fixed before the runs: in each cell, among the policies that reach 0.9 attainment, the one with the fewest extra partials wins. If none reaches 0.9, the highest attainment wins.",
  Pareto:
    "A policy is Pareto-optimal in a cell if no other policy is at least as good on both attainment and extra partials and strictly better on one. Several policies can be Pareto-optimal at once.",
  P: "Parallelism: the number of workers the stream is spread over (4 to 64 here).",
  skew: "How unevenly traffic is spread over keys. With high skew a few keys (a viral post, a busy wiki) carry most records, so the worker that owns them is overloaded under hash routing.",
  "imbalance λ": "Busiest worker's load ÷ average worker load. 1.0 = perfectly even; 7.6 means the busiest worker does 7.6 × its fair share.",
  "fresh data": "Data never used while designing or tuning PACE-2: new synthetic seeds, other days of the real traces and new recordings. Results on it are the honest test.",
  synthetic: "Generated data (W4, a Zipf distribution), not a real recording. Useful for controlled sweeps; always labelled.",
  simulated: "Latency comes from a trace-driven queue simulator, not a real cluster. The simulator's routing is checked against Flink; T09 adds real Flink measurements on one machine.",
  "starred baseline": "A policy marked * (CheckCo*, D-Choices*, W-Choices*) is our reimplementation from the published description, so it may differ from the authors' code.",
  "exact optimum": "The best possible split plan, found by an integer-program solver on small instances. It shows how far the heuristic planner is from perfect.",
} as const;

export type TermKey = keyof typeof GLOSSARY;

/** An inline term with a hover/focus explanation. */
export function Term({ k, children }: { k: TermKey; children?: ReactNode }) {
  return (
    <span className="term" tabIndex={0} data-tip={GLOSSARY[k]}>
      {children ?? k}
    </span>
  );
}

/** A short "what this shows" note in plain language. */
export function Why({ children }: { children: ReactNode }) {
  return <p className="why"><b>What this shows:</b> {children}</p>;
}

export function Glossary() {
  return (
    <Card wide title="Glossary" sub="Hover or tab to any dotted term on the page for the same explanation.">
      <dl className="gloss">
        {(Object.keys(GLOSSARY) as TermKey[]).map((k) => (
          <div key={k}><dt>{k}</dt><dd>{GLOSSARY[k]}</dd></div>
        ))}
      </dl>
    </Card>
  );
}
