"""Cell scoring: the pre-registered winner rule, with its tie policy, in one place.

A cell is one (data set, workload variant, P) combination; each policy enters with its
attainment and extra partials averaged over seeds.

Rule (docs/decisions.md, fixed before the fresh-data runs):
  1. A policy qualifies when its SLO attainment is >= TARGET (0.90).
  2. Among qualifiers, the fewest extra partials wins. If no policy qualifies, the highest
     attainment wins.
  3. local_global (B2) is an upper bound for pure aggregation: reported, never scored.

Ties (declared 2026-12-19, before any new-tier run; Goat's choice):
  - ``"attainment_then_shared"`` (all new evaluations): among policies tied on the deciding
    metric, the higher attainment wins; if still tied, every tied policy gets a shared win.
  - ``"alphabetical"`` (historical results only): the first policy id in alphabetical order
    wins, which is what the historical scoring code did implicitly. Kept so historical
    tables reproduce exactly; tied cells are listed separately (``tied`` column).

Values count as tied when equal within ``TIE_TOL`` (relative and absolute).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TARGET = 0.90
EXCLUDED = frozenset({"local_global"})
TIE_RULES = ("attainment_then_shared", "alphabetical")
TIE_TOL = 1e-9


def _tied(values: pd.Series, best: float) -> pd.Series:
    return pd.Series(np.isclose(values, best, rtol=TIE_TOL, atol=TIE_TOL), index=values.index)


def cell_winner(g: pd.DataFrame, tie: str = "attainment_then_shared") -> dict:
    """Winner of one cell. ``g`` is indexed by policy with columns ``att`` and ``fan``."""
    if tie not in TIE_RULES:
        raise ValueError(f"unknown tie rule {tie!r}; one of {TIE_RULES}")
    g = g.drop(index=[p for p in g.index if p in EXCLUDED]).sort_index()
    ok = g[g.att >= TARGET]
    if len(ok):
        cand = ok[_tied(ok.fan, ok.fan.min())]
    else:
        cand = g[_tied(g.att, g.att.max())]
    tied = sorted(cand.index)
    if tie == "alphabetical":
        winners = tied[:1]
    else:
        best = cand[_tied(cand.att, cand.att.max())]
        winners = sorted(best.index)
    pareto = [
        i
        for i in g.index
        if not any(
            (g.att[j] >= g.att[i])
            and (g.fan[j] <= g.fan[i])
            and ((g.att[j] > g.att[i]) or (g.fan[j] < g.fan[i]))
            for j in g.index
        )
    ]
    return {
        "winner": "+".join(winners),
        "winners": winners,
        "shared": len(winners) > 1,
        "tied": tied if len(tied) > 1 else [],
        "met": len(ok) > 0,
        "n_pol": len(g),
        "pareto": pareto,
    }


def score_cells(
    m: pd.DataFrame, cell_cols: list[str], tie: str = "attainment_then_shared"
) -> pd.DataFrame:
    """One row per cell. ``m`` has ``cell_cols``, ``policy``, ``att``, ``fan`` (seed means)."""
    rows = []
    for key, g in m.groupby(cell_cols):
        key = key if isinstance(key, tuple) else (key,)
        r = cell_winner(g.set_index("policy")[["att", "fan"]], tie)
        rows.append({**dict(zip(cell_cols, key, strict=True)), **r})
    return pd.DataFrame(rows)


def tally(w: pd.DataFrame, m: pd.DataFrame) -> pd.DataFrame:
    """Per policy: sole wins, shared wins, Pareto count, cells meeting TARGET, attainment
    mean/min and mean extra partials. ``m`` holds the scored cells only."""
    m = m[~m.policy.isin(EXCLUDED)]
    pols = sorted(m.policy.unique())
    sole = w[~w.shared].winner.value_counts()
    shared = pd.Series([p for ws in w[w.shared].winners for p in ws]).value_counts()
    t = pd.DataFrame(
        {
            "wins": sole.reindex(pols, fill_value=0),
            "shared_wins": shared.reindex(pols, fill_value=0),
            "pareto": pd.Series({p: sum(p in s for s in w.pareto) for p in pols}),
            "met": m[m.att >= TARGET].groupby("policy").size().reindex(pols, fill_value=0),
            "att_mean": m.groupby("policy").att.mean(),
            "att_min": m.groupby("policy").att.min(),
            "fan_mean": m.groupby("policy").fan.mean(),
        }
    )
    t.attrs["cells"] = len(w)
    return t.sort_values(["wins", "pareto"], ascending=False)
