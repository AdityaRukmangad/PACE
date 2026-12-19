import * as d3 from "d3";
import { POLICY_STYLE } from "./policy_style";

/** Policy identity: colour follows the policy, never its rank. */
export const ORDER = [
  "pace2", "checkco", "wchoices", "dchoices", "pkg", "shuffle", "pace", "pace_lazy",
  "hash", "salting", "local_global",
];

/** Non-policy series (datasets, traces): the paper's categorical slots (analysis/style.py). */
const SERIES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
export const MUTED = "#8a8a8a";
export const CRITICAL = "#dc3c3d";

/** Same label and colour as the paper figures (generated from analysis/style.py). */
export function color(p: string): string {
  return POLICY_STYLE[p]?.color ?? MUTED;
}

/** Colours for non-policy series (datasets, traces). */
export const series = (i: number) => SERIES[i % SERIES.length];

export const label = (p: string) => POLICY_STYLE[p]?.label ?? p;
export const f2 = d3.format(".2f");
export const f3 = d3.format(".3f");
export function fp(v: number): string {
  if (!isFinite(v)) return "—";
  if (v >= 100) return d3.format(",.0f")(v);
  if (v >= 10) return d3.format(".1f")(v);
  return d3.format(".2~f")(v);
}
export const pfmt = (p: number) => (p < 0.001 ? "< 0.001" : d3.format(".2~g")(p));
export const byOrder = (a: string, b: string) => {
  const ia = ORDER.indexOf(a), ib = ORDER.indexOf(b);
  return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
};
