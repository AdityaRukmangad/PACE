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
        if not self.count.size:
            return np.zeros(self.n_epochs, dtype=np.int64)
        # reduceat gives the next element, not 0, for an empty epoch
        out = np.add.reduceat(self.count, np.minimum(self.offsets[:-1], self.count.size - 1))
        out[np.diff(self.offsets) == 0] = 0
        return out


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
    fill_empty_s: int | None = None,
) -> EpochCounts:
    """Per-epoch counts of a trace, optionally cut to [from_s, to_s) seconds after the trace's
    first epoch and re-binned to coarser epochs of ``rebin_s`` seconds (counts summed). The
    name records the cut and the bin so that run ids stay unique.

    By default a window with no events is simply absent, so epoch indices (and ``eval_from``)
    count present windows only. ``fill_empty_s`` (the window length after any re-binning)
    inserts such windows as empty epochs from the start of the cut to the last window, so
    indices follow time. Off for every historical config (docs/data_protocol.md)."""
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
    ec = from_frame(df, name=name, synthetic="synthetic" in path.name)
    if fill_empty_s:
        ec = fill_empty_epochs(ec, start_ms=t0, step_ms=int(fill_empty_s * 1000))
        ec.name += "_filled"
    return ec


def fill_empty_epochs(ec: EpochCounts, start_ms: int, step_ms: int) -> EpochCounts:
    """Same counts with every window from ``start_ms`` to the last present one, empty or not."""
    if ec.n_epochs == 0:
        return ec
    grid = np.arange(start_ms, int(ec.epoch_start[-1]) + 1, step_ms, dtype=np.int64)
    if not np.isin(ec.epoch_start, grid).all():
        raise ValueError("epoch starts are not on the window grid")
    row_start = np.repeat(ec.epoch_start, np.diff(ec.offsets))
    offsets = np.append(np.searchsorted(row_start, grid, side="left"), row_start.size)
    return EpochCounts(
        name=ec.name,
        synthetic=ec.synthetic,
        keys=ec.keys,
        epoch_start=grid,
        offsets=offsets.astype(np.int64),
        key_idx=ec.key_idx,
        count=ec.count,
    )
