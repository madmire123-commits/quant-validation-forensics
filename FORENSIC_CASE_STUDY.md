# Forensically Auditing 41 Synthetic Indices & 351 Forward-Tested Strategies
### How Variance Ratios, Monte Carlo Permutation Tests, and Stop-Slippage Audits Expose Mirage Alpha

> **TL;DR:** Retail algorithmic traders routinely show 100×–200× backtests on broker-generated synthetic indices. Instead of trusting backtests, I built an automated Python + broker IPC research, tick-forensics, permutation-testing, and live-incubation pipeline and audited **41 synthetic instruments** (35,000 M15 bars + 250,000 raw ticks each) alongside **351 backtest-gated strategies (184 actively traded forward in real time)**. The empirical verdict is unambiguous: **the apparent edge is a mirage caused by multiple-testing selection bias and OHLC stop-slippage artifacts on Poisson jump processes.** I open-sourced the validation toolkit and am now porting the entire systematic engine onto real order-book markets.

---

## 1. Research Architecture (Built Solo From Scratch)

Before deploying meaningful capital, I constructed a 4-stage **RBI (Research → Backtest → Implement)** validation lab:
1. **Tick-Level Microstructure Forensics:** Heteroskedasticity-robust **Lo-MacKinlay Variance Ratio** tests across lags `q ∈ {2, 4, 8, 16, 32}`, lag-1 autocorrelation, volatility clustering, and jump inter-arrival **Coefficient of Variation (CV)** + hazard rates.
2. **Statistical Falsification:** Exact **OHLC log-relative Monte Carlo Permutation Tests (MCPT)** (200 permutations preserving start, end, and return distribution while destroying serial dependence).
3. **Pod-Style Live Demo Incubation:** Automated forward execution across **351 backtest-gated strategies**, each assigned an isolated virtual risk wallet with automatic drawdown throttling and pausing.
4. **Read-Only Live-vs-Backtest Drift Watchdog:** Continuous IPC audit measuring realized stop-loss slippage, live profit factor divergence, and execution health.

---

## 2. Finding #1: 41 Synthetic Indices Under Lo-MacKinlay Variance Ratio Forensics

![Lo-MacKinlay Variance Ratio Audit](charts/vr_zscore_audit.svg)

Across **41 synthetic symbols** (`35,000` M15 bars per symbol ≈ 1 full year of continuous 24/7 data):
- **32 / 41 (78.0%)** showed pure random-walk `NOISE` (`max |z| < 2.0`).
- **8 / 41** fell in `2.0 <= |z| < 2.5`, and only **1 / 41** (`SwitchX 600` at `3.32σ`) crossed `2.5σ`.
- **Multiple-Testing Reality Check:** Testing `41 symbols × 6 lag statistics = 246` hypotheses at naive `α = 0.05` yields `~12` expected false positives by pure chance—we observed `9`. Under Bonferroni correction (`|z| ≈ 3.72`), **0 of 41 instruments exhibit statistically significant linear serial dependence.**

### Raw Tick-Physics Anatomy (250,000 Raw Ticks per Family)
- **Continuous Volatility & Step Families (`FX Vol 20`, `PlusX 1`, `FlipX 1–5`):**
  - `FX Vol 20`: `AC1 = +0.006 (z = +1.1)`, `VR(4) = 1.00`, 1-tick fade gross `-0.00098` vs. spread `4.16` (`net = -4.16098`). Out-of-sample M15 MCPT failed completely (`PF = 0.74`, `p = 0.91`); M5 MCPT also failed (`PF = 0.945`, `p = 0.455`).
  - `PlusX 1`: `1-tick fade gross = +0.00058` vs. spread `2.0` (`net = -1.99942`).
- **Poisson Jump-Diffusion Families (`BreakX`, `PainX`, `GainX`, `SwitchX`, `TrendX`):**
  - Example (`BreakX 1800`): `148` jumps over 250k ticks, inter-arrival `CV = 1.031` (textbook memoryless exponential/Poisson where `CV = 1.0`), average jump `17.695` vs. average opposite drift between jumps `16.647` (**drift-to-jump ratio = `0.941`**, calibrated to form a zero-drift martingale).
  - Causal post-jump forward-return tests (`30s`, `120s`, `300s`, `600s`, `1200s`) all yielded **negative expected PnL after spread** (`H30s t = -2.75`, `H1200s t = -1.5`).

---

## 3. Finding #2: The OHLC Stop-Slippage Mirage (`p = 0.00` False Positive in MCPT!)

![Stop-Slippage Mirage](charts/slippage_mirage.svg)

One of the most subtle traps uncovered by our lab occurred when running **OHLC Monte Carlo Permutation Tests** on discontinuous jump processes:
1. On `BreakX 1800` M15, pure bar-to-bar close returns produced **`PF = 0.9998` (`p = 0.80` — zero directional edge)**.
2. Yet a standard OHLC EA simulator on the exact same series scored **`OOS PF = 1.418` (`p = 0.00`)**!
3. **Root Cause:** Standard OHLC simulators cap intrabar stop-loss hits at `-1.0R`. On a process that drifts gently (`+0.01/tick`) and instantaneously gaps `17.7`–`34.3` points (often `2×–5×` stop distance), an OHLC backtester *hallucinates* clean stop fills in the middle of a discontinuous jump—while bar-shuffling breaks the drift-then-jump cadence, creating a **spurious `p = 0.0` MCPT pass**.
4. **Live Confirmation:**
   - Our read-only Drift Watchdog measured live `BreakX 1800` stop-loss slippage of **`-2.89`** and realized **`PF = 0.94`**.
   - On a `PainX 600` post-spike engine, simply switching simulated spike fills from `0.5× gap` to bar-extreme cut 12-month compounded equity by **91.7%** (`$20,730 → $1,714`), while live forward demo trading experienced violent `>25%` intramonth equity swings (dipping to `$78.83` before bouncing to `$111.96`)—confirming extreme sensitivity to spike-gap variance.

---

## 4. Finding #3: 351-Strategy Live Forward Incubation Confirms Selection Bias

![Incubation Distribution](charts/incubation_278_distribution.svg)

To test whether backtest gating alone defeats multiple-testing bias, we ran **351 backtest-passing strategies** forward in live demo incubation (isolated virtual risk wallets per strategy):
- **Active / Traded Strategies:** `184`
- **Winners vs. Losers:** **`80` winning vs. `104` losing** (`43.5%` profitable)
- **Cross-Sectional Median Return:** **`-1.14%`**
- **Total Realized (Closed) PnL across `$78,900` allocated:** **`$+398.56`** (`+0.51%` net across capital)
- **Strategies Hit Drawdown Pause Limit:** `33`

Even after filtering hundreds of variants through backtest Profit Factor and drawdown gates, the out-of-sample forward distribution collapsed into a textbook **zero-edge bell curve shifted slightly negative by spread**.

---

## 5. What I’m Building Next: Porting the Validation Stack to Real Markets

Building this lab from scratch taught me the most valuable lesson in quantitative trading: **you cannot engineer alpha out of a CSPRNG, no matter how sophisticated your backtester is—real alpha requires real market participants making structural, behavioral, or liquidity-driven mispricings.**

I have retired synthetic-index strategy hunting and am now porting this exact infrastructure—**Lo-MacKinlay microstructure forensics, gap-aware MCPT validation, automated pod-style risk controls, and live-vs-backtest drift telemetry**—onto real exchange-traded markets:
1. **Crypto Perpetual Futures & Spot** (funding-rate/basis carry, cross-exchange spreads, and liquidation microstructure on real order books)
2. **Regulated Macro / Commodities / FX** (`XAUUSD`, index futures, and session/carry flows tracked via third-party audited accounts)

All market-agnostic validation scripts are open-sourced in [`toolkit/`](toolkit/). Feedback, critiques of the permutation/slippage methodology, and pointers from systematic practitioners are always welcome.
