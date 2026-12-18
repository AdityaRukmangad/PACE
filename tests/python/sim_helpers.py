import numpy as np
import pandas as pd

from ingest.zipf_gen import zipf_probs
from sim.data import from_frame


def zipf_epochs(s, n_keys=5000, epochs=20, per_epoch=40_000, seed=0, head_share=None, step=10_000):
    rng = np.random.default_rng(seed)
    p = zipf_probs(s, n_keys)
    if head_share is not None:  # force the top key's share (PKG/D-Choices regime tests)
        p = np.concatenate([[head_share], p[1:] / p[1:].sum() * (1 - head_share)])
    rows = []
    for e in range(epochs):
        c = rng.multinomial(per_epoch, p)
        nz = np.flatnonzero(c)
        rows += [(e * step, f"k{i}", int(c[i])) for i in nz]
    return from_frame(pd.DataFrame(rows, columns=["epoch_start", "key", "count"]), "zipf")
