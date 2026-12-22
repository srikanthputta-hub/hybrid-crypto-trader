"""Look-ahead guard for volume_breakout: signals on row i must not change when future rows are removed."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from strategies import daily_regime  # noqa: E402
from volume_breakout import volume_breakout  # noqa: E402


def _df(n=900, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2021-01-01", periods=n, freq="1D", tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0.002, 0.02, n)))
    o = np.r_[c[0], c[:-1]]
    v = rng.lognormal(0, 0.6, n)
    return pd.DataFrame(dict(open=o, high=np.maximum(o, c) * 1.004, low=np.minimum(o, c) * 0.996, close=c, volume=v), index=idx)


def test_no_lookahead_truncation():
    df = _df(); reg = daily_regime(df, 50)
    full = volume_breakout(df, reg)
    for cut in (400, 513, 700):
        part = volume_breakout(df.iloc[:cut], reg.loc[: df.index[cut - 1]])
        for col in ("enter", "hold", "rank", "atr"):
            assert np.allclose(full[col].iloc[:cut].to_numpy(float), part[col].to_numpy(float), equal_nan=True), (col, cut)


def test_produces_entries():
    df = _df(1500, seed=3); reg = daily_regime(df, 50)
    assert volume_breakout(df, reg)["enter"].sum() > 0
