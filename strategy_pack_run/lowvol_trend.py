"""lowvol_trend.py - NEW strategy candidate: LOW-VOLATILITY TREND rotation, written to engine.py's generic
enter/hold/rank/atr contract (strategies._atr / align_regime imported, unmodified).

SOURCE: the low-volatility ("betting against beta") anomaly literature -- Frazzini & Pedersen, "Betting Against Beta"
(2014), and Baker, Bradley & Wurgler, "Benchmarks as Limits to Arbitrage: Understanding the Low-Volatility Anomaly"
(2011): lower-risk assets earn higher risk-adjusted returns than their volatility implies. This is this project's OWN
long-only, daily-bar crypto implementation of the general idea (cross-sectional across the coin universe, combined with an
absolute-trend guard) -- NOT a reproduction of any paper's system, and none of their reported results were trusted or used.
Every earlier candidate selects on price/return/volatility-COMPRESSION; none ranks coins by how CALM they are.

Rule (all a-priori, one gated run): every `rebalance_every` bars, among symbols in an uptrend (close > its SMA(`trend_len`))
rank by trailing `vol_len`-bar realized volatility of daily returns, lowest first. A symbol may ENTER if it is among the
`top_k` lowest-volatility uptrend symbols and the BTC SMA200 regime is ON. Held symbols are released at a rebalance when
they leave the lowest-vol `keep_k` or lose their uptrend. The engine's 3xATR chandelier is the loss limit. rank = -vol
(calmest first for scarce capital).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from strategies import _atr, align_regime


@dataclass(frozen=True)
class LowVolParams:
    trend_len: int = 100
    vol_len: int = 30
    rebalance_every: int = 7
    top_k: int = 4
    keep_k: int = 8
    atr_len: int = 14


def build_lowvol_trend(raw: dict[str, pd.DataFrame], regime: pd.Series, p: LowVolParams = LowVolParams()) -> dict[str, pd.DataFrame]:
    idx = pd.DatetimeIndex(sorted(set().union(*[f.index for f in raw.values()])))
    syms = list(raw)
    close = pd.DataFrame({s: raw[s]["close"].reindex(idx) for s in syms})
    vol = close.pct_change(fill_method=None).rolling(p.vol_len).std()
    up = close > close.rolling(p.trend_len).mean()
    vol_up = vol.where(up)                                       # only uptrend symbols are ranked
    rk = vol_up.rank(axis=1, ascending=True, method="first")     # 1 = calmest uptrend symbol that bar
    reb = pd.Series((np.arange(len(idx)) % p.rebalance_every) == 0, index=idx)
    reg = align_regime(regime, idx).fillna(0.0) > 0.5

    out = {}
    for s in syms:
        df = raw[s]
        k_s, v_s = rk[s], vol[s]
        enter_sig = reb & (k_s <= p.top_k) & reg
        keep_sig = (k_s <= p.keep_k)
        hold = keep_sig.where(reb).ffill().fillna(False).astype(bool)
        g = df[["open", "high", "low", "close"]].copy()
        g["atr"] = _atr(df, p.atr_len)
        g["regime"] = reg.reindex(g.index).to_numpy()
        g["enter"] = enter_sig.reindex(g.index).fillna(False).to_numpy()
        g["hold"] = hold.reindex(g.index).fillna(False).to_numpy()
        g["rank"] = (-v_s).reindex(g.index).fillna(-9.0).to_numpy()
        g["warm"] = (v_s.reindex(g.index).notna() & g["atr"].notna()).to_numpy() & (align_regime(regime, g.index).notna()).to_numpy()
        out[s] = g
    return out
