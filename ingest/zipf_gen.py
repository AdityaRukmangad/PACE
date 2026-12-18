"""W4 synthetic Zipf trace generator with a hot-set drift schedule (spec §8, TASKS T0.4).

SYNTHETIC DATA: every output file name contains ``synthetic`` and its metadata has
``"synthetic": true`` (CLAUDE.md rule 5).

Model
-----
* Key popularity: Zipf over a finite key space, P(rank r) ∝ r^-s, r = 1..n_keys (s = 0 is uniform).
* Arrivals: constant rate (deterministic spacing) or Poisson, in event time (ms).
* Drift: the event-time axis is cut into drift periods of ``drift_period_s``. In period e the
  rank→key mapping is ``rotate``: base[(r + e·shift) mod n] (a fresh, disjoint hot set when
  shift ≥ hot-set size) or ``shuffle``: an independent random permutation per period.
  Shift instants are written to the sidecar metadata as ground truth for adaptation time (§7.2).
* Columns: f0 = synthetic per-key work units (lognormal, mean 1, CV ``cost_cv``; 1.0 when CV = 0,
  used by E5), f1 = integer value 1..100 stored as double (sums stay exact in double precision, so
  the DuckDB diff can demand equality), f2 = f3 = 0.

Each random component draws from its own child stream of one SeedSequence, so changing e.g.
``cost_cv`` leaves keys and timestamps unchanged.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from ingest.trace_schema import WORKLOAD_IDS, schema_with_metadata

GENERATOR_VERSION = 1
DEFAULT_START_MS = 1_767_225_600_000  # 2026-01-01T00:00:00Z
_STREAMS = ("arrivals", "ranks", "values", "costs", "perms")


@dataclass(frozen=True)
class ZipfConfig:
    s: float = 1.0
    n_keys: int = 100_000
    rate: float = 10_000.0  # events per second of event time
    duration_s: float = 600.0
    arrivals: str = "constant"  # constant | poisson
    drift_period_s: float = 0.0  # 0 = no drift
    drift_mode: str = "rotate"  # rotate | shuffle
    drift_shift: int = 1000  # rotate only: rank offset per period
    cost_cv: float = 0.0
    seed: int = 1
    start_ms: int = DEFAULT_START_MS
    chunk_events: int = 1_000_000

    def __post_init__(self) -> None:
        if self.s < 0:
            raise ValueError("s must be >= 0")
        if self.n_keys < 1 or self.rate <= 0 or self.duration_s <= 0:
            raise ValueError("n_keys, rate and duration_s must be positive")
        if self.arrivals not in ("constant", "poisson"):
            raise ValueError(f"unknown arrivals {self.arrivals!r}")
        if self.drift_mode not in ("rotate", "shuffle"):
            raise ValueError(f"unknown drift_mode {self.drift_mode!r}")
        if self.drift_period_s < 0 or self.cost_cv < 0 or self.chunk_events < 1:
            raise ValueError("drift_period_s, cost_cv must be >= 0; chunk_events >= 1")

    @property
    def drift_period_ms(self) -> int:
        return int(round(self.drift_period_s * 1000))

    def default_name(self) -> str:
        drift = (
            f"drift{self.drift_period_s:g}{self.drift_mode}" if self.drift_period_s else "nodrift"
        )
        return (
            f"w4_synthetic_zipf_s{self.s:g}_n{self.n_keys}_r{self.rate:g}_d{self.duration_s:g}"
            f"_{self.arrivals}_{drift}_cv{self.cost_cv:g}_seed{self.seed}.parquet"
        )


def zipf_probs(s: float, n: int) -> np.ndarray:
    """P(rank r) for r = 1..n, normalised."""
    w = np.arange(1, n + 1, dtype=np.float64) ** (-s)
    return w / w.sum()


def expected_top_share(s: float, n: int, k: int = 1) -> float:
    """Expected share of the k most frequent keys."""
    return float(zipf_probs(s, n)[:k].sum())


def per_key_cost(cfg: ZipfConfig) -> np.ndarray:
    """Work units per key id: lognormal with mean 1 and coefficient of variation cfg.cost_cv."""
    if cfg.cost_cv == 0:
        return np.ones(cfg.n_keys)
    rng = _rngs(cfg)["costs"]
    sigma2 = math.log1p(cfg.cost_cv**2)
    return rng.lognormal(mean=-sigma2 / 2, sigma=math.sqrt(sigma2), size=cfg.n_keys)


def _rngs(cfg: ZipfConfig) -> dict[str, np.random.Generator]:
    children = np.random.SeedSequence(cfg.seed).spawn(len(_STREAMS))
    return {
        name: np.random.Generator(np.random.PCG64(c))
        for name, c in zip(_STREAMS, children, strict=True)
    }


class _Mapping:
    """rank (0-based) → key id for each drift period, built lazily."""

    def __init__(self, cfg: ZipfConfig, rng: np.random.Generator):
        self.cfg = cfg
        self.rng = rng
        self.base = rng.permutation(cfg.n_keys)
        self._shuffled: dict[int, np.ndarray] = {0: self.base}

    def keys_for(self, period: int, ranks0: np.ndarray) -> np.ndarray:
        n = self.cfg.n_keys
        if self.cfg.drift_mode == "rotate":
            return self.base[(ranks0 + period * self.cfg.drift_shift) % n]
        # shuffle: permutations drawn in period order so results do not depend on chunking
        while len(self._shuffled) <= period:
            self._shuffled[len(self._shuffled)] = self.rng.permutation(n)
        return self._shuffled[period][ranks0]

    def top_keys(self, period: int, k: int) -> list[int]:
        return [int(x) for x in self.keys_for(period, np.arange(min(k, self.cfg.n_keys)))]


def _event_times(cfg: ZipfConfig, rng: np.random.Generator) -> Iterator[np.ndarray]:
    """Event times in ms, non-decreasing, in chunks; stops at start + duration."""
    end_ms = cfg.start_ms + int(round(cfg.duration_s * 1000))
    if cfg.arrivals == "constant":
        total = int(round(cfg.rate * cfg.duration_s))
        for lo in range(0, total, cfg.chunk_events):
            i = np.arange(lo, min(lo + cfg.chunk_events, total), dtype=np.int64)
            yield cfg.start_ms + (i * 1000.0 / cfg.rate).astype(np.int64)
        return
    t = 0.0  # seconds since start, float accumulator carried across chunks
    while True:
        gaps = rng.exponential(1.0 / cfg.rate, size=cfg.chunk_events)
        secs = t + np.cumsum(gaps)
        t = float(secs[-1])
        ms = cfg.start_ms + np.floor(secs * 1000.0).astype(np.int64)
        ms = ms[ms < end_ms]
        if ms.size:
            yield ms
        if ms.size < cfg.chunk_events:
            return


def generate(cfg: ZipfConfig) -> Iterator[pa.Table]:
    """Yield the trace as Arrow tables (one per chunk), already in event-time order."""
    rngs = _rngs(cfg)
    cdf = np.cumsum(zipf_probs(cfg.s, cfg.n_keys))
    cdf[-1] = 1.0
    mapping = _Mapping(cfg, rngs["perms"])
    cost = per_key_cost(cfg)
    period_ms = cfg.drift_period_ms
    next_id = 0
    for ts in _event_times(cfg, rngs["arrivals"]):
        n = ts.size
        ranks0 = np.searchsorted(cdf, rngs["ranks"].random(n), side="right")
        ranks0 = np.minimum(ranks0, cfg.n_keys - 1)
        if period_ms:
            periods = (ts - cfg.start_ms) // period_ms
            keys = np.empty(n, dtype=np.int64)
            for p in np.unique(periods):
                sel = periods == p
                keys[sel] = mapping.keys_for(int(p), ranks0[sel])
        else:
            keys = mapping.keys_for(0, ranks0)
        values = rngs["values"].integers(1, 101, size=n).astype(np.float64)
        zeros = np.zeros(n)
        yield pa.table(
            {
                "id": pa.array(np.arange(next_id, next_id + n, dtype=np.int64)),
                "eventTime": pa.array(ts),
                "key": pa.array(keys.astype(str)),
                "f0": pa.array(cost[keys]),
                "f1": pa.array(values),
                "f2": pa.array(zeros),
                "f3": pa.array(zeros),
                "text": pa.nulls(n, pa.string()),
                "wl": pa.array(np.full(n, WORKLOAD_IDS["W4"], dtype=np.int32)),
            }
        )
        next_id += n


def build_meta(cfg: ZipfConfig, n_events: int, top_k: int = 10) -> dict:
    """Self-description plus drift ground truth (shift instants and top keys per period)."""
    mapping = _Mapping(cfg, _rngs(cfg)["perms"])
    shifts = []
    if cfg.drift_period_ms:
        n_periods = math.ceil(cfg.duration_s * 1000 / cfg.drift_period_ms)
        shifts = [
            {
                "period": p,
                "start_ms": cfg.start_ms + p * cfg.drift_period_ms,
                "top_keys": mapping.top_keys(p, top_k),
            }
            for p in range(n_periods)
        ]
    return {
        "workload": "W4",
        "key": "key_id",
        "synthetic": True,
        "generator": "ingest.zipf_gen",
        "generator_version": GENERATOR_VERSION,
        "numpy_version": np.__version__,
        "config": dataclasses.asdict(cfg),
        "n_events": n_events,
        "expected_top1_share": expected_top_share(cfg.s, cfg.n_keys, 1),
        "expected_top10_share": expected_top_share(cfg.s, cfg.n_keys, 10),
        "top_keys_no_drift": mapping.top_keys(0, top_k) if not shifts else None,
        "drift_shifts": shifts,
        "columns": {"f0": "synthetic work units per key", "f1": "integer value 1..100"},
    }


def write_trace(cfg: ZipfConfig, out_dir: str | Path, name: str | None = None) -> Path:
    """Write ``<name>.parquet`` and ``<name>.meta.json``; returns the Parquet path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = name or cfg.default_name()
    if "synthetic" not in name:
        raise ValueError("W4 output names must contain 'synthetic' (CLAUDE.md rule 5)")
    path = out_dir / (name if name.endswith(".parquet") else name + ".parquet")
    tmp = path.with_suffix(".parquet.tmp")
    n_events = 0
    # The event count is only known after writing: it goes to the sidecar, and the Parquet footer
    # records the row count itself, so the embedded metadata omits it.
    meta = build_meta(cfg, n_events=-1)
    embedded = {k: v for k, v in meta.items() if k != "n_events"}
    with pq.ParquetWriter(tmp, schema_with_metadata(embedded), compression="zstd") as w:
        for table in generate(cfg):
            w.write_table(table.cast(w.schema))
            n_events += table.num_rows
    tmp.replace(path)
    meta["n_events"] = n_events
    path.with_suffix(".meta.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8"
    )
    return path


def _parse_args(argv: list[str] | None = None) -> tuple[ZipfConfig, Path, str | None]:
    d = ZipfConfig()
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--config", type=Path, help="YAML with ZipfConfig fields (CLI flags override)")
    p.add_argument("--s", type=float)
    p.add_argument("--keys", dest="n_keys", type=int)
    p.add_argument("--rate", type=float)
    p.add_argument("--duration", dest="duration_s", type=float)
    p.add_argument("--arrivals", choices=["constant", "poisson"])
    p.add_argument("--drift-period", dest="drift_period_s", type=float)
    p.add_argument("--drift-mode", choices=["rotate", "shuffle"])
    p.add_argument("--drift-shift", type=int)
    p.add_argument("--cost-cv", type=float)
    p.add_argument("--seed", type=int)
    p.add_argument("--start-ms", type=int)
    p.add_argument("--out", type=Path, default=Path("data/traces"))
    p.add_argument("--name")
    a = p.parse_args(argv)
    fields = dataclasses.asdict(d)
    if a.config:
        import yaml

        loaded = yaml.safe_load(a.config.read_text(encoding="utf-8")) or {}
        unknown = set(loaded) - set(fields)
        if unknown:
            raise SystemExit(f"unknown config fields: {sorted(unknown)}")
        fields.update(loaded)
    for k in fields:
        v = getattr(a, k, None)
        if v is not None:
            fields[k] = v
    return ZipfConfig(**fields), a.out, a.name


def main(argv: list[str] | None = None) -> None:
    cfg, out, name = _parse_args(argv)
    path = write_trace(cfg, out, name)
    meta = json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8"))
    print(
        f"wrote {path} ({meta['n_events']} events, top-1 share {meta['expected_top1_share']:.4f})"
    )


if __name__ == "__main__":
    main()
