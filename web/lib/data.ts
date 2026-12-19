"use client";
import * as d3 from "d3";
import { useEffect, useState } from "react";
import type { Tally, Winner } from "./score";

export type FreshRow = {
  dataset: string; cell: string; P: number; policy: string; policy_label: string;
  attainment: number; extra_partials: number; seeds: number;
};
export type AblRow = {
  dataset: string; policy: string; variant: string; att_mean: number; att_min: number;
  met: number; cells: number; fan_mean: number; d_att: number | null; p_att: number | null;
  d_fan: number | null; p_fan: number | null;
};
export type ExpRow = {
  experiment: string; setting: string; P: number; policy: string; policy_label: string;
  attainment: number; extra_partials: number; p99_over_slo: number; seeds: number; synthetic: boolean;
};
export type SkewRow = { trace: string; P: number; lambda_median: number; lambda_floor_median: number };
export type ForecastRow = {
  resolution: string; mae_forecaster: number; mae_ewma: number; ratio: number; threshold: number; gate: string;
};
export type ReplayRow = {
  scenario: string; policy: string; epoch: number; events: number; p99: number; slo_ok: boolean;
  extra_partials: number; lambda: number; cap: number | null; util: string; backlog: string;
};
export type Scenario = {
  id: string; title: string; P: number; seed: number; config: string; epoch_s: number;
  t_slo: number; from_epoch: number; to_epoch: number; synthetic: boolean;
};

export type FidelityRow = {
  policy: string; policy_label: string; flink_policy: string; P: number; epochs: number;
  exact_epochs: number; max_rel_worker_diff: number; lambda_sim_median: number;
  lambda_flink_median: number;
};

export type Data = {
  fresh: FreshRow[]; winners: Winner[]; tally: Tally[]; ablation: AblRow[]; experiments: ExpRow[];
  skew: SkewRow[]; forecast: ForecastRow[]; scenarios: Scenario[]; fidelity: FidelityRow[];
};

// d3.autoType reads "True"/"False" (pandas) as text: normalise them.
function auto(row: d3.DSVRowString): object {
  const r = d3.autoType({ ...row }) as Record<string, unknown>;
  for (const k of Object.keys(r)) {
    if (r[k] === "True") r[k] = true;
    if (r[k] === "False") r[k] = false;
  }
  return r;
}

async function csv<T>(name: string): Promise<T[]> {
  const t = await fetch(`/data/${name}.csv`).then((r) => {
    if (!r.ok) throw new Error(`${name}.csv: ${r.status}`);
    return r.text();
  });
  return d3.csvParse(t, auto) as unknown as T[];
}

export function useData(): { data: Data | null; error: string | null } {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    Promise.all([
      csv<FreshRow>("fresh_cells"), csv<Winner>("fresh_winners"), csv<Tally>("fresh_tally"),
      csv<AblRow>("ablation"), csv<ExpRow>("experiments"), csv<SkewRow>("hash_skew"),
      csv<ForecastRow>("forecast"), csv<Scenario>("replay_scenarios"), csv<FidelityRow>("fidelity"),
    ])
      .then(([fresh, winners, tally, ablation, experiments, skew, forecast, scenarios, fidelity]) =>
        setData({ fresh, winners, tally, ablation, experiments, skew, forecast, scenarios, fidelity }))
      .catch((e) => setError(String(e)));
  }, []);
  return { data, error };
}

/** The replay file is large (~3.5 MB): loaded only when the replay tab opens. */
export function useReplay(): ReplayRow[] | null {
  const [rows, setRows] = useState<ReplayRow[] | null>(null);
  useEffect(() => {
    fetch("/data/replay.json").then((r) => r.json()).then((d) => setRows(d.rows));
  }, []);
  return rows;
}
