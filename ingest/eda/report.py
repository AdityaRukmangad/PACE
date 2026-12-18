"""Per-workload EDA for Gate G0 (TASKS T0.5).

For one trace: key share (rank-frequency), top-k share over time, hourly hot-set churn, rate
profile, and the out-of-order fraction measured by the prepare step. Writes figures plus
``summary.json`` / ``summary.md`` to ``docs/eda/<trace>/`` and the per-epoch key counts that the
simulator consumes to ``data/epochs/<trace>_e<epoch>s.parquet`` (columns epoch_start, key, count).

Epochs are aligned to multiples of the epoch length since the Unix epoch, like Flink's tumbling
event-time windows, so the simulator sees the same window contents as the Flink job.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ingest.trace_schema import read_meta  # noqa: E402

DEFAULT_EPOCH_S = {"W1": 60, "W2": 10, "W3": 10, "W4": 10}
CHURN_TOP = 50
MAX_POINTS = 1500  # time series are binned to at most this many points per figure

# Reference palette (dataviz skill, light mode): slots 1-2, ink and grid.
C1, C2 = "#257de0", "#f47230"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


# ------------------------------------------------------------------ data
def epoch_counts(con: duckdb.DuckDBPyConnection, trace: Path, epoch_ms: int) -> pd.DataFrame:
    return con.sql(f"""
        SELECT (eventTime // {epoch_ms}) * {epoch_ms} AS epoch_start, key, count(*) AS count
        FROM read_parquet('{trace}')
        GROUP BY ALL ORDER BY epoch_start, count DESC, key
        """).df()


def key_stats(con: duckdb.DuckDBPyConnection, trace: Path) -> pd.DataFrame:
    """Per key: count, mean/std of f0 and of the text length. Cost proxies for the simulator
    (W3: post length drives language-id and sentiment cost; W2: comment length drives tokenizing).
    """
    return con.sql(f"""
        SELECT key, count(*) AS count,
               avg(f0) AS f0_mean, coalesce(stddev_pop(f0), 0) AS f0_std,
               avg(coalesce(length(text), 0)) AS text_len_mean,
               coalesce(stddev_pop(coalesce(length(text), 0)), 0) AS text_len_std
        FROM read_parquet('{trace}') GROUP BY key ORDER BY count DESC, key
        """).df()


def zipf_fit(counts_desc: np.ndarray, max_rank: int = 1000) -> float:
    """Least-squares slope of log(count) on log(rank) over the head (ranks 1..max_rank), as an
    exponent s. Descriptive only: a straight line is not a test that the data is Zipf."""
    c = counts_desc[: min(max_rank, counts_desc.size)]
    c = c[c > 0]
    if c.size < 3:
        return float("nan")
    r = np.arange(1, c.size + 1)
    slope = np.polyfit(np.log(r), np.log(c), 1)[0]
    return float(-slope)


def topk_share_per_epoch(ec: pd.DataFrame, ks=(1, 10)) -> pd.DataFrame:
    ec = ec.sort_values(["epoch_start", "count"], ascending=[True, False])
    ec = ec.assign(rank=ec.groupby("epoch_start").cumcount() + 1)
    tot = ec.groupby("epoch_start")["count"].sum()
    out = pd.DataFrame({"total": tot})
    for k in ks:
        out[f"top{k}"] = ec[ec["rank"] <= k].groupby("epoch_start")["count"].sum() / tot
    return out.reset_index()


def hourly_churn(ec: pd.DataFrame, top: int = CHURN_TOP) -> pd.DataFrame:
    """Jaccard distance between consecutive hours' top-``top`` key sets (1 = all new)."""
    h = ec.assign(hour=ec["epoch_start"] // 3_600_000 * 3_600_000)
    hc = h.groupby(["hour", "key"], as_index=False)["count"].sum()
    hc = hc.sort_values(["hour", "count", "key"], ascending=[True, False, True])
    sets = {hr: set(g["key"].head(top)) for hr, g in hc.groupby("hour")}
    hours = sorted(sets)
    rows = []
    for prev, cur in zip(hours, hours[1:], strict=False):
        if cur - prev != 3_600_000:
            continue  # gap in the trace; no churn defined across it
        a, b = sets[prev], sets[cur]
        rows.append({"hour": cur, "churn": 1 - len(a & b) / len(a | b)})
    return pd.DataFrame(rows, columns=["hour", "churn"])


def _bin(x: np.ndarray, y: np.ndarray, how: str = "median") -> tuple[np.ndarray, np.ndarray]:
    if x.size <= MAX_POINTS:
        return x, y
    edges = np.linspace(x.min(), x.max() + 1, MAX_POINTS + 1)
    idx = np.digitize(x, edges) - 1
    s = pd.Series(y).groupby(idx)
    agg = s.median() if how == "median" else s.mean()
    xs = pd.Series(x).groupby(idx).median()
    return xs.to_numpy(), agg.to_numpy()


# ------------------------------------------------------------------ figures
def _style(ax, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, loc="left", color=INK, fontsize=11)
    ax.set_xlabel(xlabel, color=INK2, fontsize=9)
    ax.set_ylabel(ylabel, color=INK2, fontsize=9)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)


def _hours(ms: np.ndarray, t0: int) -> np.ndarray:
    return (ms - t0) / 3_600_000


def _save(fig, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def epoch_rank_share(ec: pd.DataFrame) -> np.ndarray:
    """Mean share of the r-th most frequent key within an epoch, over all epochs (rank by rank).
    Unlike whole-trace shares this is not flattened when the hot set drifts between epochs."""
    ec = ec.sort_values(["epoch_start", "count"], ascending=[True, False])
    share = ec["count"] / ec.groupby("epoch_start")["count"].transform("sum")
    rank = ec.groupby("epoch_start").cumcount()
    return share.groupby(rank).sum().to_numpy() / ec["epoch_start"].nunique()


def plot_rank_frequency(
    counts_desc: np.ndarray, epoch_share: np.ndarray, s_fit: float, label: str, path: Path
) -> None:
    fig, ax = plt.subplots(figsize=(6.5, 4))
    for y, color, name in (
        (counts_desc / counts_desc.sum(), C1, "whole trace"),
        (epoch_share, C2, "typical epoch"),
    ):
        r = np.arange(1, y.size + 1)
        ax.loglog(r, y, color=color, linewidth=2)
        ax.annotate(
            name, xy=(r[-1], y[-1]), xytext=(4, 0), textcoords="offset points", color=INK,
            fontsize=9, va="center",
        )  # fmt: skip
    ax.annotate(
        f"whole-trace head slope s ≈ {s_fit:.2f}", xy=(0.97, 0.95), xycoords="axes fraction",
        ha="right", va="top", color=INK2, fontsize=9,
    )  # fmt: skip
    _style(ax, f"{label}: key share by rank", "key rank", "share of events")
    _save(fig, path)


def plot_topk(tk: pd.DataFrame, t0: int, label: str, epoch_s: int, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 3.5))
    for col, color in (("top1", C1), ("top10", C2)):
        x, y = _bin(_hours(tk["epoch_start"].to_numpy(), t0), tk[col].to_numpy())
        ax.plot(x, y, color=color, linewidth=2)
        ax.annotate(
            col.replace("top", "top-"), xy=(x[-1], y[-1]), xytext=(4, 0),
            textcoords="offset points", color=INK, fontsize=9, va="center",
        )  # fmt: skip
    ax.set_ylim(0, None)
    binned = " (median per bin)" if len(tk) > MAX_POINTS else ""
    _style(
        ax, f"{label}: top-k key share per {epoch_s} s epoch{binned}",
        "hours since trace start", "share of epoch events",
    )  # fmt: skip
    _save(fig, path)


def plot_churn(ch: pd.DataFrame, t0: int, label: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 3))
    if len(ch):
        ax.plot(_hours(ch["hour"].to_numpy(), t0), ch["churn"], color=C1, linewidth=2)
    ax.set_ylim(0, 1.05)
    _style(
        ax, f"{label}: hourly hot-set churn (top-{CHURN_TOP}, Jaccard distance to previous hour)",
        "hours since trace start", "churn",
    )  # fmt: skip
    _save(fig, path)


def plot_rate(rate: pd.DataFrame, t0: int, label: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 3))
    x, y = _bin(_hours(rate["minute"].to_numpy(), t0), rate["eps"].to_numpy(), how="mean")
    ax.plot(x, y, color=C1, linewidth=2)
    ax.set_ylim(0, None)
    _style(ax, f"{label}: event rate (mean per minute)", "hours since trace start", "events / s")
    _save(fig, path)


# ------------------------------------------------------------------ driver
def run(trace: Path, out_dir: Path, epochs_dir: Path, epoch_s: int | None = None) -> dict:
    trace = Path(trace)
    meta = read_meta(trace)
    wl = meta.get("workload", "?")
    synthetic = bool(meta.get("synthetic", False))
    epoch_s = epoch_s or DEFAULT_EPOCH_S.get(wl, 10)
    label = f"{wl} ({'synthetic, ' if synthetic else ''}key: {meta.get('key', 'unknown')})"
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    epochs_dir = Path(epochs_dir)
    epochs_dir.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    ec = epoch_counts(con, trace, epoch_s * 1000)
    ec_path = epochs_dir / f"{trace.stem}_e{epoch_s}s.parquet"
    ec.to_parquet(ec_path, index=False)
    ks_path = epochs_dir / f"{trace.stem}_keystats.parquet"
    key_stats(con, trace).to_parquet(ks_path, index=False)
    t0, t1 = con.sql(
        f"SELECT min(eventTime), max(eventTime) FROM read_parquet('{trace}')"
    ).fetchall()[0]
    rate = con.sql(f"""
        SELECT (eventTime // 60000) * 60000 AS minute, count(*) / 60.0 AS eps
        FROM read_parquet('{trace}') GROUP BY 1 ORDER BY 1
        """).df()

    key_tot = ec.groupby("key")["count"].sum().sort_values(ascending=False).to_numpy()
    n = int(key_tot.sum())
    s_fit = zipf_fit(key_tot)
    tk = topk_share_per_epoch(ec)
    ch = hourly_churn(ec)
    w = tk["total"] / tk["total"].sum()  # volume-weighted, so quiet epochs do not dominate
    summary = {
        "trace": trace.name,
        "workload": wl,
        "key": meta.get("key"),
        "synthetic": synthetic,
        "epoch_s": epoch_s,
        "n_events": n,
        "n_keys": int(key_tot.size),
        "duration_h": (t1 - t0) / 3_600_000,
        "mean_rate_eps": n / max(1e-9, (t1 - t0) / 1000),
        "top1_share": float(key_tot[0] / n),
        "top10_share": float(key_tot[:10].sum() / n),
        "top100_share": float(key_tot[:100].sum() / n),
        "zipf_head_slope": s_fit,
        "epoch_top1_share_median": float(tk["top1"].median()),
        "epoch_top1_share_weighted_mean": float((tk["top1"] * w).sum()),
        "epochs": int(len(tk)),
        "epoch_events_median": float(tk["total"].median()),
        "hourly_churn_median": float(ch["churn"].median()) if len(ch) else None,
        "hourly_churn_p90": float(ch["churn"].quantile(0.9)) if len(ch) else None,
        "out_of_order": meta.get("out_of_order"),
        "epoch_counts_file": str(ec_path),
        "key_stats_file": str(ks_path),
    }
    plot_rank_frequency(key_tot, epoch_rank_share(ec), s_fit, label, out_dir / "key_share.png")
    plot_topk(tk, t0, label, epoch_s, out_dir / "topk_share.png")
    plot_churn(ch, t0, label, out_dir / "churn.png")
    plot_rate(rate, t0, label, out_dir / "rate.png")
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8"
    )
    (out_dir / "summary.md").write_text(_markdown(summary), encoding="utf-8")
    return summary


def _markdown(s: dict) -> str:
    ooo = s.get("out_of_order") or {}
    rows = [
        ("events", f"{s['n_events']:,}"),
        ("keys", f"{s['n_keys']:,}"),
        ("duration", f"{s['duration_h']:.1f} h"),
        ("mean rate", f"{s['mean_rate_eps']:.1f} events/s"),
        ("top-1 / top-10 / top-100 share", f"{s['top1_share']:.2%} / {s['top10_share']:.2%} / "
                                            f"{s['top100_share']:.2%}"),
        ("head slope (Zipf-like s)", f"{s['zipf_head_slope']:.2f}"),
        (f"per-{s['epoch_s']} s epoch top-1 share, median", f"{s['epoch_top1_share_median']:.2%}"),
        ("events per epoch, median", f"{s['epoch_events_median']:.0f}"),
        ("hourly churn of top-50, median / p90",
         f"{s['hourly_churn_median']} / {s['hourly_churn_p90']}"),
        ("out-of-order fraction", f"{ooo.get('fraction', 'n/a')} ({ooo.get('basis', 'n/a')})"),
    ]  # fmt: skip
    title = f"# EDA: {s['trace']}" + (" (SYNTHETIC)" if s["synthetic"] else "")
    body = "\n".join(f"| {k} | {v} |" for k, v in rows)
    figs = "\n".join(f"![{f}]({f}.png)" for f in ("key_share", "topk_share", "churn", "rate"))
    return f"{title}\n\n| metric | value |\n|---|---|\n{body}\n\n{figs}\n"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="EDA for one prepared trace")
    p.add_argument("trace", type=Path)
    p.add_argument("--epoch-s", type=int, help="default: 60 for W1, 10 otherwise")
    p.add_argument("--out", type=Path, help="default docs/eda/<trace stem>")
    p.add_argument("--epochs-dir", type=Path, default=Path("data/epochs"))
    a = p.parse_args(argv)
    out = a.out or Path("docs/eda") / a.trace.stem
    s = run(a.trace, out, a.epochs_dir, a.epoch_s)
    print(f"{s['trace']}: top-1 {s['top1_share']:.2%}, keys {s['n_keys']}, -> {out}")


if __name__ == "__main__":
    main()
