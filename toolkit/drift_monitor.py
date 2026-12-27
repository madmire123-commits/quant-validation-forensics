"""
Market-Agnostic Live-vs-Backtest Execution Drift & Slippage Monitor.
Zero external dependencies (pure Python 3.10+ stdlib).

Evaluates a live trade CSV (`pnl`, optional `sl_slippage`) against backtest expectations
and refuses to declare statistical edge before N >= 30 closed trades.

Usage:
  python drift_monitor.py --trades live_trades.csv --backtest-pf 1.35 --min-sample 30
"""
import argparse
import csv
import statistics
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Live-vs-Backtest Execution Drift Monitor")
    parser.add_argument("--trades", required=True, help="CSV containing at least a 'pnl' column (optional 'sl_slippage').")
    parser.add_argument("--backtest-pf", type=float, default=1.30, help="Expected backtest Profit Factor.")
    parser.add_argument("--min-sample", type=int, default=30, help="Minimum trades before verdict.")
    args = parser.parse_args()

    pnls = []
    slips = []
    with Path(args.trades).open("r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        cmap = {k.strip().lower(): k for k in (reader.fieldnames or [])}
        if "pnl" not in cmap:
            raise SystemExit(f"Missing 'pnl' column in {args.trades}")
        for row in reader:
            try:
                pnls.append(float(row[cmap["pnl"]]))
                if "sl_slippage" in cmap and row[cmap["sl_slippage"]] != "":
                    slips.append(float(row[cmap["sl_slippage"]]))
            except (TypeError, ValueError):
                continue

    n = len(pnls)
    wins = [x for x in pnls if x > 0]
    losses = [-x for x in pnls if x < 0]
    gp = sum(wins)
    gl = sum(losses)
    pf = gp / gl if gl > 1e-9 else (9.99 if gp > 0 else 0.0)
    wr = (len(wins) / n * 100.0) if n else 0.0
    net = sum(pnls)

    if n < args.min_sample:
        status = f"COLLECTING_SAMPLE (N={n} < {args.min_sample}; DO NOT SCALE CAPITAL)"
    elif pf < 1.0:
        status = "CRITICAL_DRIFT (Negative Live Expectancy -> PAUSE STRATEGY)"
    elif pf < args.backtest_pf * 0.80:
        status = "DEGRADED_DRIFT (>20% PF decay vs backtest -> AUDIT SLIPPAGE)"
    else:
        status = "HEALTHY_ALIGNMENT (Live tracks backtest within tolerance)"

    print(f"=== Live-vs-Backtest Drift Audit: {args.trades} ===")
    print(f"Trades: {n} | Win Rate: {wr:.1f}% | Net PnL: {net:+.2f}")
    print(f"Live PF: {pf:.3f} vs Backtest PF: {args.backtest_pf:.3f}")
    if slips:
        print(f"Mean SL Slippage: {statistics.mean(slips):+.4f} | Worst: {min(slips):+.4f}")
    print(f"VERDICT: {status}")


if __name__ == "__main__":
    main()
