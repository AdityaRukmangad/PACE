"""Gate G0: simulated imbalance per candidate key, policy and P (TASKS T0.6, spec §8/§11).

For every epoch: λ = max worker load / mean worker load, and the fan-out F. Per (trace, policy, P)
we report the median and p95 of per-epoch λ, the volume-weighted mean (quiet epochs do not
dominate), λ over the whole trace (cumulative loads, what a non-windowed job would see), and a
**noise floor**: the median λ when each epoch's events go to uniformly random workers. An epoch
with few events per worker is imbalanced by chance alone; λ_hash near the floor means the
imbalance is not caused by skew.

Gate G0 (as implemented here, [DECISION] in docs/decisions.md): some non-synthetic trace has
median per-epoch λ_hash >= 2 at P = 16.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from sim.data import EpochCounts, load_epoch_counts
from sim.policies import POLICIES

G0_P = 16
G0_LAMBDA = 2.0


def imbalance(loads: np.ndarray) -> float:
    m = loads.mean()
    return float(loads.max() / m) if m > 0 else float("nan")


def noise_floor(totals: np.ndarray, p: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng([seed, p, 7])
    return np.array([imbalance(rng.multinomial(int(n), np.full(p, 1 / p))) for n in totals])


def simulate(
    ec: EpochCounts, policy: str, p: int, seed: int = 1, **kw
) -> tuple[pd.DataFrame, dict]:
    pol = POLICIES[policy](**kw)
    pol.reset(p, ec.keys, seed)
    rows, cum = [], np.zeros(p)
    for e, (start, k, c) in enumerate(ec.epochs()):
        r = pol.route_epoch(e, k, c)
        cum += r.loads
        rows.append((start, r.loads.sum(), imbalance(r.loads), r.fanout, k.size))
    df = pd.DataFrame(rows, columns=["epoch_start", "events", "lambda", "fanout", "keys"])
    info = pol.describe() | {"lambda_trace": imbalance(cum)}
    return df, info


def summarize(ec: EpochCounts, policy: str, p: int, seed: int = 1, **kw) -> dict:
    df, info = simulate(ec, policy, p, seed, **kw)
    w = df["events"] / df["events"].sum()
    floor = noise_floor(ec.totals(), p, seed)
    return {
        "trace": ec.name,
        "synthetic": ec.synthetic,
        "policy": policy,
        "P": p,
        "epochs": len(df),
        "events_per_worker_median": float(df["events"].median() / p),
        "lambda_median": float(df["lambda"].median()),
        "lambda_p95": float(df["lambda"].quantile(0.95)),
        "lambda_wmean": float((df["lambda"] * w).sum()),
        "lambda_trace": info["lambda_trace"],
        "lambda_floor_median": float(np.median(floor)),
        "fanout_mean": float(df["fanout"].mean()),
        "keys_mean": float(df["keys"].mean()),
        "notes": ";".join(
            f"{k}={v}" for k, v in info.items() if k not in ("policy", "lambda_trace")
        ),
    }


def gate_g0(table: pd.DataFrame) -> str:
    real = table[(~table["synthetic"]) & (table["policy"] == "hash") & (table["P"] == G0_P)]
    if real.empty:
        return "G0: NOT EVALUATED (no non-synthetic trace in the input)"
    hit = real[real["lambda_median"] >= G0_LAMBDA]
    if hit.empty:
        best = real.sort_values("lambda_median").iloc[-1]
        return (
            f"G0: FAIL (max median λ_hash at P={G0_P} is {best.lambda_median:.2f} on "
            f"{best.trace}) -> [DECISION] change keys or raise P"
        )
    names = ", ".join(f"{r.trace} ({r.lambda_median:.2f})" for r in hit.itertuples())
    return f"G0: PASS at P={G0_P}: {names}"


def run(
    files: list[Path], ps: list[int], policies: list[str], seed: int, out: Path
) -> pd.DataFrame:
    rows = []
    for f in files:
        ec = load_epoch_counts(f)
        for p in ps:
            for pol in policies:
                rows.append(summarize(ec, pol, p, seed))
                r = rows[-1]
                print(
                    f"{ec.name} P={p} {pol}: λ med {r['lambda_median']:.2f} "
                    f"(floor {r['lambda_floor_median']:.2f}), F {r['fanout_mean']:.0f}"
                )
    table = pd.DataFrame(rows)
    out.mkdir(parents=True, exist_ok=True)
    table.to_csv(out / "g0_lambda.csv", index=False)
    gate = gate_g0(table)
    cols = [
        "trace", "policy", "P", "lambda_median", "lambda_p95", "lambda_wmean", "lambda_trace",
        "lambda_floor_median", "fanout_mean", "events_per_worker_median",
    ]  # fmt: skip
    md = table[cols].to_markdown(index=False, floatfmt=".2f")
    syn = " Traces marked synthetic are W4 (generated)." if table["synthetic"].any() else ""
    (out / "g0_lambda.md").write_text(
        f"# Gate G0: simulated imbalance\n\n**{gate}**\n\nλ per epoch = max/mean worker load "
        f"(counts). Floor = λ under uniformly random routing of the same events.{syn} "
        f"D-Choices is provisional (docs/baseline_notes.md).\n\n{md}\n"
    )
    print(gate)
    return table


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Gate G0 imbalance table from per-epoch key counts")
    ap.add_argument("epoch_files", nargs="+", type=Path)
    ap.add_argument("--P", nargs="+", type=int, default=[8, 16, 32, 64])
    ap.add_argument("--policies", nargs="+", default=["hash", "shuffle", "pkg", "dchoices"],
                    choices=sorted(POLICIES))  # fmt: skip
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", type=Path, default=Path("docs/eda"))
    a = ap.parse_args(argv)
    run(a.epoch_files, a.P, a.policies, a.seed, a.out)


if __name__ == "__main__":
    main()
