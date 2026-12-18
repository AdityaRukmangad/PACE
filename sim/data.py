"""Per-epoch key counts (written by ingest/eda/report.py) in a compact, index-based form."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass
class EpochCounts:
    name: str
    synthetic: bool
    keys: list[str]  # key index -> key string
    epoch_start: np.ndarray  # (E,) ms
    offsets: np.ndarray  # (E+1,) into key_idx / count
    key_idx: np.ndarray
    count: np.ndarray

    @property
    def n_epochs(self) -> int:
        return int(self.epoch_start.size)

    def epochs(self) -> Iterator[tuple[int, np.ndarray, np.ndarray]]:
        for e in range(self.n_epochs):
            lo, hi = self.offsets[e], self.offsets[e + 1]
            yield int(self.epoch_start[e]), self.key_idx[lo:hi], self.count[lo:hi]

    def totals(self) -> np.ndarray:
        return np.add.reduceat(self.count, self.offsets[:-1]) if self.count.size else np.zeros(0)


def from_frame(df: pd.DataFrame, name: str = "frame", synthetic: bool = False) -> EpochCounts:
    df = df.sort_values(["epoch_start", "count", "key"], ascending=[True, False, True])
    codes, uniq = pd.factorize(df["key"], sort=False)
    starts, first = np.unique(df["epoch_start"].to_numpy(), return_index=True)
    offsets = np.append(first, len(df)).astype(np.int64)
    return EpochCounts(
        name=name,
        synthetic=synthetic,
        keys=[str(k) for k in uniq],
        epoch_start=starts.astype(np.int64),
        offsets=offsets,
        key_idx=codes.astype(np.int64),
        count=df["count"].to_numpy(dtype=np.int64),
    )


def load_epoch_counts(
    path: str | Path,
    from_s: float | None = None,
    to_s: float | None = None,
    rebin_s: int | None = None,
) -> EpochCounts:
    """Per-epoch counts of a trace, optionally cut to [from_s, to_s) seconds after the trace's
    first epoch and re-binned to coarser epochs of ``rebin_s`` seconds (counts summed). The
    name records the cut and the bin so that run ids stay unique."""
    path = Path(path)
    df = pd.read_parquet(path, columns=["epoch_start", "key", "count"])
    name = path.stem
    t0 = int(df["epoch_start"].min()) if len(df) else 0
    if from_s is not None or to_s is not None:
        lo = t0 + int((from_s or 0) * 1000)
        hi = t0 + int(to_s * 1000) if to_s is not None else None
        keep = df["epoch_start"] >= lo
        if hi is not None:
            keep &= df["epoch_start"] < hi
        df = df[keep]
        t0 = lo  # re-bin from the start of the cut
        name += f"_from{int(from_s or 0)}s" + (f"_to{int(to_s)}s" if to_s is not None else "")
    if rebin_s:
        step = int(rebin_s * 1000)
        df = df.assign(epoch_start=t0 + (df["epoch_start"] - t0) // step * step)
        df = df.groupby(["epoch_start", "key"], as_index=False, sort=False)["count"].sum()
        name += f"_rebin{int(rebin_s)}s"
    return from_frame(df, name=name, synthetic="synthetic" in path.name)
