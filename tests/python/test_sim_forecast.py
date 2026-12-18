import numpy as np

from sim.forecast import DAY_MS, Forecaster

HOUR = 3_600_000


def series(days=4):
    """Key 'a' is hot in the morning hours only (a daily pattern); 'b' is steady."""
    out = []
    for t in range(days * 24):
        h = t % 24
        out.append((t * HOUR, {"a": 900 if 8 <= h < 12 else 50, "b": 300, "c": 100}))
    return out


def run(fc, data):
    errs = []
    for start, counts in data:
        point, upper, _ = fc.forecast(start)
        if start >= 2 * DAY_MS and point:
            errs.append(abs(point.get("a", 0) - counts["a"]))
            assert all(upper[k] >= point[k] - 1e-9 for k in point)
        fc.observe(start, counts)
    return float(np.mean(errs))


def test_seasonal_blend_beats_ewma_on_daily_pattern():
    seasonal = run(Forecaster(), series())
    ewma = run(Forecaster(seasonal=False, quantile=False), series())
    assert seasonal < 0.5 * ewma


def test_first_epoch_has_no_forecast():
    assert Forecaster().forecast(0) == ({}, {}, 0.0)


def test_quantile_margin_is_nonnegative_and_learned():
    fc = Forecaster(err_window=50)
    rng = np.random.default_rng(1)
    for e in range(60):
        fc.forecast(e * 10_000)
        fc.observe(e * 10_000, {"a": int(rng.poisson(100)), "b": int(rng.poisson(10))})
    point, upper, _ = fc.forecast(600_000)
    assert upper["a"] > point["a"]
