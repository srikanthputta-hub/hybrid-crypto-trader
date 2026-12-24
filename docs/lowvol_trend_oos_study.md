# Low-volatility trend rotation: pre-registered out-of-sample study

**Status:** PRE-REGISTRATION. Written and pushed BEFORE any of the new data below was fetched or any code in this study
was run. Evidence only: no `src/`, `config/` or live/paper-setting change, and no recommendation to wire anything into
the bot. A human decides what follows. Date: 2026-12-24 (UTC).

## 1. What is being tested and why

`strategy_pack_run/lowvol_trend.py` (`LowVolParams()` defaults, frozen at commit `e3328d33`, PR #125): every 7 bars rank
the symbols that are in an uptrend (close above own SMA100) by trailing 30-bar realised volatility, lowest first; enter
the 4 calmest while the BTC SMA200 regime is ON; release a held symbol at a rebalance when it leaves the calmest 8 or loses
its uptrend; the engine's 3xATR chandelier is the loss limit. Daily bars, long-only, next-open fills.

In the 2026-12-22 sweep it passed all 5 gates on the long dataset (369 trades, avg R 0.40, CI [0.21, 0.62], +171%) and
failed only the 100-trade gate on kraken_720 (43 trades). Two weaknesses make that result unsafe to rely on:

1. **Everything seen so far ends 2026-09-30**, and a post-hoc sensitivity check was run on the same data.
2. **Survivorship bias.** The universe is today's 16 surviving coins, which flatters a low-volatility selector.

**No parameter is changed by this study.** Every run below uses `LowVolParams()` exactly as frozen. No tuning, no second
attempt on the same data after seeing a result.

## 2. Tests

### T1: forward test (monitoring, not decisive)
- Data: Coinbase Exchange daily USD bars for the same 16 coins as `data_long`, fetched with `fetch_coinbase_long.py`, covering
  history through the latest CLOSED daily bar on the fetch date. Scored window: trades with **entry time on or after
  2026-10-01 00:00 UTC** (the first day after every bar used in design and sensitivity). Earlier bars are used only as
  indicator warm-up; the signal is causal.
- Costs: `kraken_T3_taker`. Report trades, avg R with 95% CI, return, max drawdown, exposure; the same window for the
  unfiltered `trend_ensemble`; and BTC and equal-weight buy-and-hold.
- Pre-registered reading: about 12 weeks will give few trades, so **T1 cannot pass or support the strategy by itself.**
  - `CONTRADICTED` if there are at least 10 scored trades and their avg R is below 0 (or return below 0 while buy-and-hold
    of BTC is above 0).
  - `UNINFORMATIVE` if there are fewer than 10 scored trades (including zero trades because the BTC regime filter is OFF).
  - `CONSISTENT` otherwise (at least 10 trades, avg R >= 0).

### T2: breadth and survivorship test (the decisive one)
- Data: every USD spot market Kraken lists on the fetch date, all listing statuses including `cancel_only`, minus the
  stablecoin/fiat/wrapped bases already excluded by `fetch_kraken.py --universe discover` defaults; daily bars, up to the
  720 most recent closed bars Kraken returns per symbol. Fetched once; the exact list is the fetched `manifest.csv`.
- **Point-in-time liquidity eligibility** (stops dead or illiquid coins, whose volatility is spuriously tiny, from
  dominating a low-volatility ranking): a symbol is eligible at bar t only if the MEDIAN of `close x volume` over bars
  t-29..t (30 bars, all closed at or before t) is at least **USD 1,000,000**, and it has at least 30 bars of history.
  Only eligible symbols are ranked and only eligible symbols may be entered. A held symbol that stops being eligible is
  released at the next rebalance. Implemented as an optional `eligible` argument to `build_lowvol_trend` (default `None`
  = no filter, so the existing results are unchanged) plus a look-ahead truncation test.
- Costs: primary `kraken_T3_taker`; stress `kraken_T1_taker`.
- Pass rule: **T2 PASSES only if all of the following hold** under the primary cost preset: at least 100 trades; avg R 95% CI
  low > 0; later-30% avg R > 0 (70/30 split by time on the scored window); time-shift placebo (200 sims) return and avg R
  both at or above the 90th percentile; net return > 0 and Sharpe above BTC buy-and-hold Sharpe on the same window.
  **And** under the stress preset avg R CI low > 0. Otherwise T2 FAILS.
- The window overlaps the in-sample period of the 16 coins but the symbol set is far broader and includes coins that have
  since been delisted, which is what T2 is meant to test.

## 3. Overall verdict (fixed in advance)
- **SUPPORTED** (worth designing a way to run it, in paper, alongside the live strategy): T2 PASS and T1 not CONTRADICTED.
- **NOT SUPPORTED**: T2 FAIL, or T1 CONTRADICTED. Report as a failed replication and stop.
- **INCONCLUSIVE**: T2 has fewer than 100 trades at the primary preset. Report; do not rescue by relaxing the floor.
Whatever the verdict, **this study alone never justifies a live or paper config change.** `SUPPORTED` would only mean
asking the owner whether to write a design for running the strategy in paper, which is a separate decision.

## 4. Things this study will NOT do
- Change any `LowVolParams` value, the liquidity floor, the cost presets or the pass rules after seeing results.
- Re-run on the same data with a different setting and report only the better one.
- Touch `src/`, `config/config.yaml`, `engine.py` or `strategies.py`.

## 5. Results
(to be added in a later commit, with the exact commands and the data fetch date)
