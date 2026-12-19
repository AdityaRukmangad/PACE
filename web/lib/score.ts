import * as d3 from "d3";
import type { FreshRow } from "./data";

/** Pre-registered rule: fewest extra partials among policies with attainment >= 0.9;
 *  if none reaches 0.9, the highest attainment. Local-global (B2) is not in the fresh data. */
export const TARGET = 0.9;

const cellKey = (r: FreshRow) => `${r.dataset}|${r.cell}|${r.P}`;

function winnerOf(rs: FreshRow[]): FreshRow {
  const ok = rs.filter((r) => r.attainment >= TARGET);
  return ok.length
    ? d3.least(ok, (r) => r.extra_partials)!
    : d3.greatest(rs, (r) => r.attainment)!;
}

export type Winner = {
  dataset: string; cell: string; P: number; winner: string; winner_label: string; met: boolean;
  pace2_att: number | null; pace2_fan: number | null;
};

export function winners(fresh: FreshRow[]): Winner[] {
  return d3.groups(fresh, cellKey).map(([, rs]) => {
    const w = winnerOf(rs);
    const p2 = rs.find((r) => r.policy === "pace2");
    return {
      dataset: rs[0].dataset, cell: rs[0].cell, P: rs[0].P, winner: w.policy,
      winner_label: w.policy_label, met: rs.some((r) => r.attainment >= TARGET),
      pace2_att: p2?.attainment ?? null, pace2_fan: p2?.extra_partials ?? null,
    };
  });
}

export type Tally = {
  policy: string; policy_label: string; wins: number; pareto: number; met: number; cells: number;
  att_mean: number; att_min: number; fan_mean: number;
};

export function tally(fresh: FreshRow[], dataset: string | null = null): Tally[] {
  const rows = fresh.filter((r) => !dataset || r.dataset === dataset);
  const wins = new Map<string, number>(), pareto = new Map<string, number>();
  for (const [, rs] of d3.groups(rows, cellKey)) {
    const w = winnerOf(rs);
    wins.set(w.policy, (wins.get(w.policy) ?? 0) + 1);
    for (const a of rs) {
      const dom = rs.some((b) =>
        b.attainment >= a.attainment && b.extra_partials <= a.extra_partials &&
        (b.attainment > a.attainment || b.extra_partials < a.extra_partials));
      if (!dom) pareto.set(a.policy, (pareto.get(a.policy) ?? 0) + 1);
    }
  }
  return d3.groups(rows, (r) => r.policy)
    .map(([policy, rs]) => ({
      policy, policy_label: rs[0].policy_label,
      wins: wins.get(policy) ?? 0, pareto: pareto.get(policy) ?? 0,
      met: rs.filter((r) => r.attainment >= TARGET).length, cells: rs.length,
      att_mean: d3.mean(rs, (r) => r.attainment)!, att_min: d3.min(rs, (r) => r.attainment)!,
      fan_mean: d3.mean(rs, (r) => r.extra_partials)!,
    }))
    .sort((a, b) => b.wins - a.wins || b.pareto - a.pareto || b.att_mean - a.att_mean);
}

export function headline(fresh: FreshRow[]) {
  const t = tally(fresh);
  const p2 = t.find((r) => r.policy === "pace2")!;
  const runner = t.filter((r) => r.policy !== "pace2")[0];
  const cells = new Set(fresh.map(cellKey)).size;
  return { cells, p2, runner };
}

export function byRegime(fresh: FreshRow[]) {
  const ws = winners(fresh).map((w) => ({
    regime: w.dataset.startsWith("W4") ? (w.P >= 16 ? "W4 big" : "W4 small")
      : w.dataset === "W2 wiki" ? "W2" : "other",
    winner: w.winner,
  }));
  const out: Record<string, { cells: number; pace2: number; checkco: number }> = {};
  for (const w of ws) {
    const o = (out[w.regime] ??= { cells: 0, pace2: 0, checkco: 0 });
    o.cells++;
    if (w.winner === "pace2") o.pace2++;
    if (w.winner === "checkco") o.checkco++;
  }
  return out;
}
