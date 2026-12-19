"""Writes tests/golden/pace2_router.tsv: random inputs to PACE-2's per-record router and the
Python decisions (sim.policies.route_records). The Flink router (Routers.pace2) must reproduce
every decision (Pace2RouterGoldenTest).

Format, one block per case (tab-separated):
  case <id> <P> <S> <threshold|inf>
  hold <key> <w,w,...>      routing table entry (plan order)
  cost <key> <weight>       cost weight (keys not listed: 1.0)
  rec <key> <worker>        records in arrival order; record i arrives at source i % S
  end
Keys are strings "k<n>"; a key without a table entry goes to Flink's key-group worker.
Floats are written with repr() so they round-trip exactly.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from sim.hashing import flink_operator_index
from sim.policies import route_records

OUT = Path("tests/golden/pace2_router.tsv")


def _case(rng: np.random.Generator, cid: int) -> list[str]:
    p = int(rng.choice([2, 4, 8, 16]))
    s = int(rng.choice([1, 2, 3, 8]))
    n_keys = int(rng.integers(5, 60))
    names = [f"k{i}" for i in range(n_keys)]
    hw = flink_operator_index(names, p).astype(int)
    table = {}
    for k in range(n_keys):
        u = rng.random()
        if u < 0.25:  # split key: 2..P distinct holders in plan order
            m = int(rng.integers(2, p + 1))
            table[k] = [int(x) for x in rng.permutation(p)[:m]]
        elif u < 0.4:  # moved single-holder key
            table[k] = [int(rng.integers(p))]
    cost = np.ones(n_keys)
    if rng.random() < 0.5:
        cost = np.round(rng.lognormal(0, 0.8, n_keys), 3)
    n = int(rng.integers(50, 800))
    zipf = 1 / np.arange(1, n_keys + 1) ** rng.uniform(0.5, 1.5)
    keys = rng.choice(n_keys, n, p=zipf / zipf.sum()).tolist()
    escalate = rng.random() < 0.8
    threshold = float(rng.uniform(5, 200)) if escalate else float("inf")
    out = route_records(keys, [1] * n, table, hw, cost, s, p, threshold, escalate)
    lines = [f"case\t{cid}\t{p}\t{s}\t{'inf' if not escalate else repr(threshold)}"]
    lines += [f"hold\t{names[k]}\t{','.join(map(str, ws))}" for k, ws in table.items()]
    lines += [f"cost\t{names[k]}\t{float(cost[k])!r}" for k in range(n_keys) if cost[k] != 1.0]
    lines += [f"rec\t{names[k]}\t{w}" for k, w in zip(keys, out, strict=True)]
    return [*lines, "end"]


def main(n_cases: int = 120, seed: int = 20261219) -> None:
    rng = np.random.default_rng(seed)
    lines = []
    for cid in range(n_cases):
        lines += _case(rng, cid)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT}: {n_cases} cases, {sum(ln.startswith('rec') for ln in lines)} records")


if __name__ == "__main__":
    main()
