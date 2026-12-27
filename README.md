# Quant Validation & Microstructure Forensics Toolkit

An open-source, market-agnostic Python validation suite designed to catch **fake backtest alpha** before deploying live capital:

- **`toolkit/variance_ratio_scanner.py`** — Heteroskedasticity-robust Lo-MacKinlay Variance Ratio (`VR(q)`) and autocorrelation scanner across multiple lags with Bonferroni multiple-testing flags.
- **`toolkit/mcpt_validator.py`** — OHLC log-relative Monte Carlo Permutation Test (MCPT) engine with **explicit gap/jump stop-slippage modeling** (prevents the `-1.0R` stop-cap false-positive bug).
- **`toolkit/drift_monitor.py`** — Live-vs-backtest execution drift, fill-slippage, and statistical significance monitor (`N >= 30` sample gates).

## Featured Empirical Postmortem

Read the full 41-instrument tick-forensics & 351-strategy live forward-incubation study in **[FORENSIC_CASE_STUDY.md](FORENSIC_CASE_STUDY.md)**:

- **32 / 41** synthetic indices tested as pure noise; **0 / 41** survived Bonferroni multiple-testing correction (`3.72σ`).
- Uncovered an **OHLC `-1.0R` stop-slippage false positive** where a zero-edge jump process (`bar PF = 0.9998, p = 0.80`) produced a spurious `p = 0.00` permutation-test pass.
- Forward-tested **351 backtest-gated strategies** live (`184` actively traded): **80 winners vs. 104 losers** (**`-1.14%` median**)—confirming selection bias and motivating a complete pivot to real order-book markets.

## Quick Start (Zero External Dependencies — Pure Python 3.10+ Stdlib)

```bash
python toolkit/variance_ratio_scanner.py --csv your_ohlcv.csv
python toolkit/mcpt_validator.py --csv your_ohlcv.csv --perms 200 --gap-slippage
python toolkit/drift_monitor.py --trades your_live_trades.csv --backtest-pf 1.35
```
