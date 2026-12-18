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


def load_epoch_counts(path: str | Path) -> EpochCounts:
    path = Path(path)
    df = pd.read_parquet(path, columns=["epoch_start", "key", "count"])
    return from_frame(df, name=path.stem, synthetic="synthetic" in path.name)
