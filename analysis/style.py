"""Shared figure style: IEEE column sizes and a fixed colour per policy (entity, never rank).

Categorical slots follow the validated default order (dataviz reference palette); each policy
also has its own marker so identity never rests on colour alone. Policies past eight slots fold
to grey.
"""

from __future__ import annotations

import matplotlib as mpl

mpl.use("Agg")

SLOTS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
GREY = "#9c9c9c"
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e6e6e6"

POLICY_STYLE = {  # policy id -> (label, colour, marker)
    "pace": ("PACE", SLOTS[0], "o"),
    "pace_lazy": ("PACE-lazy", "#1757ac", "*"),  # same family as PACE, told apart by dash+marker
    "pace_ab": ("PACE-AB", "#5598e7", "p"),  # low-rate revision variants (simulator only)
    "pace_abc": ("PACE-ABC", "#1757ac", "h"),
    "pace_c": ("PACE-C", "#0b3d91", "D"),
    "pace2": ("PACE-2", "#0b3d91", "D"),  # never plotted with PACE-C (same marker)
    "checkco": ("CheckCo*", SLOTS[1], "s"),
    "pkg": ("PKG", SLOTS[2], "^"),
    "dchoices": ("D-Choices*", SLOTS[3], "v"),
    "shuffle": ("Shuffle (B3)", SLOTS[4], "D"),
    "hash": ("Hash (B1)", SLOTS[5], "x"),
    "local_global": ("Local-global (B2)", SLOTS[6], "P"),
    "wchoices": ("W-Choices*", SLOTS[7], "<"),
    "salting": ("Static salting (B4)", GREY, ">"),
}
# Dashboard (dark theme): the same hues stepped for a dark surface (dataviz reference dark column),
# with the PACE family made lighter so it stays visible. Paper figures keep the light colours above.
DARK_SLOTS = [
    "#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263",
]  # fmt: skip
DARK_COLOR = {
    "pace": "#8ab8f2", "pace_lazy": DARK_SLOTS[6], "pace_ab": "#8ab8f2", "pace_abc": DARK_SLOTS[6],
    "pace_c": "#5aa2f2", "pace2": DARK_SLOTS[0], "checkco": DARK_SLOTS[1], "pkg": DARK_SLOTS[2],
    "dchoices": DARK_SLOTS[3], "shuffle": DARK_SLOTS[4], "hash": DARK_SLOTS[5],
    "local_global": "#c7bdf5", "wchoices": DARK_SLOTS[7], "salting": "#8a8a8a",
}  # fmt: skip
DASHBOARD_ONLY = {"pace_adaptive": ("PACE-adaptive (T10, not adopted)", "#b8b8b8")}

ABLATION_ORDER = ["pace", "pace_f", "pace_c", "pace_s"]
ABLATION_LABEL = {"pace": "PACE (full)", "pace_f": "A1 forecast, counts, fixed ε",
                  "pace_c": "A2 reactive, cost, fixed ε",
                  "pace_s": "A3 reactive, counts, SLO cap", "pace_noq": "no quantile margin",
                  "pace_nofb": "no SLO feedback", "pace_nosticky": "no stickiness",
                  "pace_nochurn": "no churn limit", "pace_exactcost": "exact cost table",
                  "pace_noisycost": "cost noise 30 %",
                  "pace_lazy": "PACE-lazy (s = ⌈ℓ/C⌉)"}  # fmt: skip

LINESTYLE = {"pace_lazy": "--"}

COL_W = 3.5  # IEEE single column, inches
FULL_W = 7.16


def style(name: str):
    return POLICY_STYLE.get(name, (name, GREY, "."))


def setup():
    mpl.rcParams.update({
        "font.size": 7.5, "axes.titlesize": 7.5, "axes.labelsize": 7.5, "legend.fontsize": 6.5,
        "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "axes.edgecolor": TEXT2,
        "axes.labelcolor": TEXT, "xtick.color": TEXT2, "ytick.color": TEXT2, "text.color": TEXT,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
        "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.4,
        "lines.markersize": 4, "legend.frameon": False, "savefig.dpi": 300,
        "pdf.fonttype": 42, "font.family": "DejaVu Sans",
    })  # fmt: skip
