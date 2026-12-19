import * as d3 from "d3";

/** Policy identity: colour follows the policy, never its rank. */
export const ORDER = [
  "pace2", "checkco", "wchoices", "dchoices", "pkg", "shuffle", "pace", "pace_lazy",
  "hash", "salting", "local_global",
];

export const LABEL: Record<string, string> = {
  pace2: "PACE-2", checkco: "CheckCo*", wchoices: "W-Choices*", dchoices: "D-Choices*",
  pkg: "PKG", shuffle: "Shuffle (B3)", pace: "PACE", pace_lazy: "PACE-lazy",
  hash: "Hash (B1)", salting: "Static salting (B4)", local_global: "Local-global (B2)",
};

const SERIES = ["#2f6fdb", "#ec6b2d", "#0fa37f", "#e3a008", "#e0609a", "#3f8f2f", "#7353d6", "#d94848"];
export const MUTED = "#b4b0a8";
export const CRITICAL = "#d0342c";

export function color(p: string): string {
  const i = ORDER.indexOf(p);
  if (p === "hash" || p === "salting" || i < 0 || i >= SERIES.length) return MUTED;
  return SERIES[i];
}

/** Colours for non-policy series (datasets, traces). */
export const series = (i: number) => SERIES[i % SERIES.length];

export const label = (p: string) => LABEL[p] ?? p;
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
