"""Look-ahead guard for lowvol_trend: signals on row i must not change when future rows are removed."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lowvol_trend import build_lowvol_trend, liquidity_eligible  # noqa: E402
from strategies import daily_regime  # noqa: E402


def _market(n=700, seed=4, k=6):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2021-01-01", periods=n, freq="1D", tz="UTC")
    out = {}
    for i in range(k):
        c = 100 * np.exp(np.cumsum(rng.normal(0.002, 0.01 + 0.006 * i, n)))
        o = np.r_[c[0], c[:-1]]
        out["BTC" if i == 0 else f"C{i}"] = pd.DataFrame(dict(open=o, high=np.maximum(o, c) * 1.004, low=np.minimum(o, c) * 0.996, close=c, volume=1.0), index=idx)
    return out


def test_no_lookahead_truncation():
    m = _market(); reg = daily_regime(m["BTC"], 50)
    full = build_lowvol_trend(m, reg)
    for cut in (350, 421, 600):
        mp = {s: d.iloc[:cut] for s, d in m.items()}
        part = build_lowvol_trend(mp, reg.loc[: m["BTC"].index[cut - 1]])
        for s in m:
            for col in ("enter", "hold", "rank", "atr"):
                assert np.allclose(full[s][col].iloc[:cut].to_numpy(float), part[s][col].to_numpy(float), equal_nan=True), (s, col, cut)


def test_produces_entries():
    m = _market(900, seed=9); reg = daily_regime(m["BTC"], 50)
    assert sum(int(f["enter"].sum()) for f in build_lowvol_trend(m, reg).values()) > 0


def test_default_is_unchanged_when_everything_is_eligible():
    m = _market(); reg = daily_regime(m["BTC"], 50)
    base = build_lowvol_trend(m, reg)
    idx = pd.DatetimeIndex(sorted(set().union(*[f.index for f in m.values()])))
    allow = pd.DataFrame(True, index=idx, columns=list(m))
    same = build_lowvol_trend(m, reg, eligible=allow)
    for s in m:
        for col in ("enter", "hold", "rank"):
            assert np.allclose(base[s][col].to_numpy(float), same[s][col].to_numpy(float), equal_nan=True), (s, col)


def test_illiquid_symbol_is_never_entered():
    m = _market(); reg = daily_regime(m["BTC"], 50)
    m["C1"] = m["C1"].assign(volume=1e-9)                       # dollar volume ~ 0 -> never eligible
    out = build_lowvol_trend(m, reg, eligible=liquidity_eligible(m, floor_usd=1_000.0))
    assert not out["C1"]["enter"].any()


def test_eligibility_no_lookahead_truncation():
    m = _market(); reg = daily_regime(m["BTC"], 50)
    for s in m:
        m[s] = m[s].assign(volume=np.linspace(1, 50, len(m[s])))
    full = build_lowvol_trend(m, reg, eligible=liquidity_eligible(m, floor_usd=2_000.0))
    for cut in (350, 421, 600):
        mp = {s: d.iloc[:cut] for s, d in m.items()}
        part = build_lowvol_trend(mp, reg.loc[: m["BTC"].index[cut - 1]], eligible=liquidity_eligible(mp, floor_usd=2_000.0))
        for s in m:
            for col in ("enter", "hold", "rank"):
                assert np.allclose(full[s][col].iloc[:cut].to_numpy(float), part[s][col].to_numpy(float), equal_nan=True), (s, col, cut)
