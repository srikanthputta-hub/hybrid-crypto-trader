"""run_lowvol_oos_study.py - executes docs/lowvol_trend_oos_study.md (pre-registered protocol; nothing here is tunable).

    python run_lowvol_oos_study.py --t1-dir <coinbase 16-coin dir> --t2-dir <kraken discover dir> --out results.json
LowVolParams() defaults, the USD 1,000,000 / 30-bar median dollar-volume eligibility floor, the cost presets and the pass rules
are exactly those in the protocol. Read-only on engine.py / strategies.py.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine import COST_PRESETS, EngineConfig, bootstrap_ci, buy_hold, placebo_baseline, run_backtest, summarize
from lowvol_trend import LowVolParams, build_lowvol_trend, liquidity_eligible
from run_report import build_frames as build_report_frames, load_dir
from strategies import TrendParams, daily_regime

SCORE_FROM = pd.Timestamp("2026-10-01 00:00", tz="UTC")
PRIMARY, STRESS = "kraken_T3_taker", "kraken_T1_taker"
CFG = EngineConfig(start_equity=10_000.0, periods_per_year=365.0, atr_mult=TrendParams(bars_per_day=1).stop_mult)


def _frames(market, reg, eligible=None, prune=False):
    fr = build_lowvol_trend(market, reg, LowVolParams(), eligible=eligible)
    firsts = [f.index[f["warm"].to_numpy()][0] for f in fr.values() if f["warm"].any()]
    start = min(firsts)
    fr = {s: f.loc[start:] for s, f in fr.items() if f["warm"].any()}
    if prune:  # symbols that never signal an entry can never trade; dropping them changes nothing and keeps the placebo fast
        fr = {s: f for s, f in fr.items() if f["enter"].any()}
    return fr


def t1(dir_: str) -> dict:
    market = load_dir(dir_, "1d")
    reg = daily_regime(market["BTC"], 200)
    out = {"last_bar": str(max(df.index[-1] for df in market.values()).date())}
    for name, frames in (("lowvol_trend", _frames(market, reg)), ("trend_ensemble", build_report_frames(market, "trend_ensemble", 200, 1))):
        res = run_backtest(frames, COST_PRESETS[PRIMARY], CFG)
        tr, eq = res.trades, res.equity
        sc = tr[tr.entry_time >= SCORE_FROM] if len(tr) else tr
        eqw = eq[eq.index >= SCORE_FROM]
        base = eq[eq.index < SCORE_FROM].iloc[-1]
        lo, hi = bootstrap_ci(sc.R.to_numpy()) if len(sc) else (np.nan, np.nan)
        out[name] = dict(scored_trades=int(len(sc)), avg_R=round(float(sc.R.mean()), 3) if len(sc) else None,
                         avg_R_ci=[round(lo, 2), round(hi, 2)] if len(sc) >= 5 else None,
                         window_return_pct=round(100 * float(eq.iloc[-1] / base - 1), 2),
                         window_max_dd_pct=round(100 * float((eqw / eqw.cummax() - 1).min()), 2),
                         open_positions_at_end=int(len(res.open_positions)) if hasattr(res, "open_positions") else None,
                         regime_on_days=int((reg[reg.index >= SCORE_FROM] > 0.5).sum()), window_days=int(len(eqw)))
    btc = market["BTC"]["close"]; w = btc[btc.index >= SCORE_FROM]; b0 = btc[btc.index < SCORE_FROM].iloc[-1]
    out["btc_buy_hold_window_return_pct"] = round(100 * float(w.iloc[-1] / b0 - 1), 2)
    n = out["lowvol_trend"]["scored_trades"]; r = out["lowvol_trend"]["avg_R"]
    out["verdict"] = ("UNINFORMATIVE" if n < 10 else "CONTRADICTED" if (r < 0 or (out["lowvol_trend"]["window_return_pct"] < 0 < out["btc_buy_hold_window_return_pct"])) else "CONSISTENT")
    return out


def t2(dir_: str, sims: int = 200) -> dict:
    market = load_dir(dir_, "1d")
    reg = daily_regime(market["BTC"], 200)
    elig = liquidity_eligible(market, 1_000_000.0, 30)
    frames = _frames(market, reg, eligible=elig, prune=True)
    t0, t1_ = min(f.index[0] for f in frames.values()), max(f.index[-1] for f in frames.values())
    cut = t0 + (t1_ - t0) * 0.7
    out = dict(n_symbols_fetched=len(market), n_symbols_ever_entered=len(frames), window=f"{t0.date()}..{t1_.date()}")
    btc = market["BTC"]["close"].loc[t0:t1_]
    r = btc.pct_change().dropna(); out["btc_buy_hold"] = dict(total_return_pct=round(100 * float(btc.iloc[-1] / btc.iloc[0] - 1), 1),
                                                                 sharpe=round(float(r.mean() / r.std() * np.sqrt(365)), 2))
    res_by = {}
    for preset in (PRIMARY, STRESS):
        res = run_backtest(frames, COST_PRESETS[preset], CFG); m = summarize(res); res_by[preset] = (res, m)
        out[preset] = dict(trades=m["trades"], avg_R=round(m.get("avg_R", float("nan")), 3),
                           avg_R_ci=[round(m.get("avg_R_ci_low", float("nan")), 3), round(m.get("avg_R_ci_high", float("nan")), 3)],
                           return_pct=round(100 * m["total_return"], 1), max_dd_pct=round(100 * m["max_drawdown"], 1), sharpe=round(m["sharpe"], 2),
                           exposure_pct=round(100 * m["avg_exposure"], 1))
    res, m = res_by[PRIMARY]
    tr = res.trades; oos = tr[tr.entry_time >= cut] if len(tr) else tr
    base = placebo_baseline(frames, COST_PRESETS[PRIMARY], CFG, n_sims=sims)
    pr_ret = float((base["total_return"] < m["total_return"]).mean()); pr_R = float((base["avg_R"].dropna() < m.get("avg_R", -9)).mean())
    ci_p, ci_s = m.get("avg_R_ci_low", np.nan), res_by[STRESS][1].get("avg_R_ci_low", np.nan)
    g = {"min_100_trades": m["trades"] >= 100, "primary_avg_r_ci_low_gt_0": bool(ci_p > 0),
         "later_30pct_avg_r_gt_0": bool(len(oos) and oos.R.mean() > 0), "placebo_ge_90th_both": bool(pr_ret >= 0.9 and pr_R >= 0.9),
         "net_return_gt_0_and_sharpe_gt_btc_buy_hold": bool(m["total_return"] > 0 and m["sharpe"] > out["btc_buy_hold"]["sharpe"]),
         "stress_avg_r_ci_low_gt_0": bool(ci_s > 0)}
    out["gates"] = {k: ("PASS" if v else "FAIL") for k, v in g.items()}
    out["extra"] = dict(later30_trades=int(len(oos)), later30_avg_R=round(float(oos.R.mean()), 3) if len(oos) else None,
                        placebo_return_pct=round(100 * pr_ret, 1), placebo_avgR_pct=round(100 * pr_R, 1))
    out["verdict"] = "INCONCLUSIVE" if m["trades"] < 100 else ("PASS" if all(g.values()) else "FAIL")
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--t1-dir"); ap.add_argument("--t2-dir"); ap.add_argument("--out"); ap.add_argument("--only", choices=["t1", "t2"])
    a = ap.parse_args(); res = {}
    if a.only in (None, "t1"): res["T1"] = t1(a.t1_dir); print("T1", json.dumps(res["T1"], indent=1), flush=True)
    if a.only in (None, "t2"): res["T2"] = t2(a.t2_dir); print("T2", json.dumps(res["T2"], indent=1), flush=True)
    if a.out: Path(a.out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
