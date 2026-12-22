"""volume_breakout.py - NEW strategy candidate: Donchian-style breakout that must be CONFIRMED BY A VOLUME SURGE,
written to engine.py's generic enter/hold/rank/atr contract (strategies._atr / align_regime imported, unmodified).

SOURCE: the widely used "breakout needs volume confirmation" rule of technical analysis (volume surge on a range break
distinguishes real breakouts from drift; e.g. Investopedia/StockCharts breakout guides, the classic Turtle-style channel
breakout plus a volume filter). This is this project's OWN daily-bar, long-only implementation of the general idea --
NOT a reproduction of any source's system; no claimed result was trusted or used. Different from the Donchian breakouts
already tested (price only): the trigger additionally requires participation (volume), a feature no earlier candidate used.

Rule (all a-priori, one gated run): ENTER when close > the highest HIGH of the previous `lookback` bars (excluding today),
today's volume > `vol_mult` x the mean volume of the previous `vol_len` bars (excluding today), and the BTC SMA200 regime is
ON. HOLD while close >= the lowest LOW of the previous `exit_len` bars. The engine's 3xATR chandelier is the loss limit.
rank = volume ratio (strongest participation first for scarce capital).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from strategies import _atr, align_regime


@dataclass(frozen=True)
class VolBreakoutParams:
    lookback: int = 55
    exit_len: int = 20
    vol_len: int = 20
    vol_mult: float = 1.5
    atr_len: int = 14


def volume_breakout(df: pd.DataFrame, regime: pd.Series, p: VolBreakoutParams = VolBreakoutParams()) -> pd.DataFrame:
    close = df["close"]
    prior_high = df["high"].shift(1).rolling(p.lookback).max()
    prior_low = df["low"].shift(1).rolling(p.exit_len).min()
    vol_ratio = df["volume"] / df["volume"].shift(1).rolling(p.vol_len).mean()
    reg = align_regime(regime, df.index)
    reg_on = reg.fillna(0.0) > 0.5

    out = df[["open", "high", "low", "close"]].copy()
    out["atr"] = _atr(df, p.atr_len)
    out["regime"] = reg_on
    out["enter"] = ((close > prior_high) & (vol_ratio > p.vol_mult) & reg_on).fillna(False)
    out["hold"] = (close >= prior_low).fillna(False)
    out["rank"] = vol_ratio.fillna(0.0)
    out["warm"] = reg.notna() & out["atr"].notna() & prior_high.notna() & vol_ratio.notna()
    return out
