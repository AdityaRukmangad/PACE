import type { Data } from "./data";

/** Winners and tallies are computed once, in analysis/scoring.py, and exported with the data
 *  (analysis/dashboard_export.py). This module only reads them; it does not score. */
export const TARGET = 0.9;

export type Winner = {
  dataset: string; cell: string; P: number; winner: string; winner_label: string; met: boolean;
  tied: string; winner_declared: string; pace2_att: number | null; pace2_fan: number | null;
  policies: number;
};

export type Tally = {
  dataset: string; policy: string; policy_label: string; wins: number; wins_declared: number;
  shared_declared: number; pareto: number; met: number; cells: number;
  att_mean: number; att_min: number; fan_mean: number;
};

export function tally(data: Data, dataset: string | null = null): Tally[] {
  return data.tally
    .filter((r) => r.dataset === (dataset || "All"))
    .sort((a, b) => b.wins - a.wins || b.pareto - a.pareto || b.att_mean - a.att_mean);
}

export function headline(data: Data) {
  const t = tally(data);
  const p2 = t.find((r) => r.policy === "pace2")!;
  const runner = t.filter((r) => r.policy !== "pace2")[0];
  const tied = data.winners.filter((w) => w.tied).length;
  return { cells: p2.cells, p2, runner, tied };
}

/** Cells of each dataset won by each policy (historical rule, as published). */
export function winsBy(data: Data, dataset: (w: Winner) => boolean, policy: string) {
  const ws = data.winners.filter(dataset);
  return { cells: ws.length, wins: ws.filter((w) => w.winner === policy).length };
}
