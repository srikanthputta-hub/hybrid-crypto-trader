"""run_new_candidate.py - gate a NEW engine-contract strategy exactly like run_report.py does (5 gates, kraken_T3_taker,
70/30 split, time-shift placebo), on BOTH datasets, and print leaderboard-ready JSON entries.

    python run_new_candidate.py --which volume_breakout|lowvol_trend [--sims 200] [--out results.json]
Import-only use of engine.py / strategies.py / run_report.py helpers; nothing in them is modified.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from engine import COST_PRESETS, EngineConfig, buy_hold, placebo_baseline, run_backtest, summarize
from run_report import load_dir
from strategies import TrendParams, daily_regime

HERE = Path(__file__).resolve().parent
DATASETS = {"kraken_720": HERE / "data", "long": HERE / "data_long"}
COST = "kraken_T3_taker"


def build(which: str, market: dict, reg: pd.Series) -> dict[str, pd.DataFrame]:
    if which == "volume_breakout":
        from volume_breakout import volume_breakout
        frames = {s: volume_breakout(df, reg) for s, df in market.items()}
    elif which == "lowvol_trend":
        from lowvol_trend import build_lowvol_trend
        frames = build_lowvol_trend(market, reg)
    else:
        raise SystemExit(f"unknown strategy {which}")
    firsts = [f.index[f["warm"].to_numpy()][0] for f in frames.values() if f["warm"].any()]
    start = min(firsts)
    return {s: f.loc[start:] for s, f in frames.items() if f["warm"].any()}


def run(which: str, ds: str, sims: int) -> dict:
    market = load_dir(str(DATASETS[ds]), "1d")
    reg = daily_regime(market["BTC"], 200)
    frames = build(which, market, reg)
    cfg = EngineConfig(start_equity=10_000.0, periods_per_year=365.0, atr_mult=TrendParams(bars_per_day=1).stop_mult)
    costs = COST_PRESETS[COST]
    res = run_backtest(frames, costs, cfg)
    m = summarize(res)
    t0, t1 = min(f.index[0] for f in frames.values()), max(f.index[-1] for f in frames.values())
    cut = t0 + (t1 - t0) * 0.7
    tr = res.trades
    oos = tr[tr.entry_time >= cut] if len(tr) else tr
    oos_R = float(oos.R.mean()) if len(oos) else float("nan")
    base = placebo_baseline(frames, costs, cfg, n_sims=sims)
    pr_ret = float((base["total_return"] < m["total_return"]).mean())
    pr_R = float((base["avg_R"].dropna() < m.get("avg_R", -9)).mean()) if m["trades"] else float("nan")
    bh = buy_hold(frames, list(frames), 10_000.0, 365.0)
    ci_low = m.get("avg_R_ci_low", float("nan"))
    g = {
        "min_100_trades": m["trades"] >= 100,
        "avg_r_ci_low_gt_0": bool(ci_low > 0) if not np.isnan(ci_low) else False,
        "later_30pct_avg_r_gt_0": bool(oos_R > 0) if not np.isnan(oos_R) else False,
        "beats_placebo_90th_pct": bool(pr_ret >= 0.90 and pr_R >= 0.90),
        "net_return_and_sharpe_gt_buy_hold": bool(m["total_return"] > 0 and m["sharpe"] > bh["sharpe"]),
    }
    gates = {k: ("PASS" if v else "FAIL") for k, v in g.items()}
    gates["overall"] = "PASS" if all(g.values()) else "FAIL"
    return dict(dataset=ds, cost_preset=COST, trades=int(m["trades"]), win_rate_pct=round(100 * m.get("win_rate", float("nan")), 1),
                avg_r=round(m.get("avg_R", float("nan")), 2), avg_r_ci=[round(ci_low, 2), round(m.get("avg_R_ci_high", float("nan")), 2)],
                return_pct=round(100 * m["total_return"], 1), max_dd_pct=round(100 * m["max_drawdown"], 1), sharpe=round(m["sharpe"], 2),
                gates=gates, _extra=dict(exposure_pct=round(100 * m["avg_exposure"], 1), oos_avg_R=round(oos_R, 3), n_oos=int(len(oos)),
                                         placebo_ret_pct=round(100 * pr_ret, 1), placebo_avgR_pct=round(100 * pr_R, 1),
                                         bh_equal_weight_sharpe=round(bh["sharpe"], 2), window=f"{t0.date()}..{t1.date()}", symbols=len(frames)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--which", required=True)
    ap.add_argument("--sims", type=int, default=200)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    rows = [run(a.which, ds, a.sims) for ds in DATASETS]
    for r in rows:
        print(json.dumps(r, indent=1))
    if a.out:
        Path(a.out).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
