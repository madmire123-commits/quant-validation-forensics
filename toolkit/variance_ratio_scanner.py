"""
Market-Agnostic Lo-MacKinlay Variance Ratio & Autocorrelation Forensic Scanner.
Zero external dependencies (pure Python 3.10+ stdlib).

Tests whether an OHLCV return series deviates from a martingale / random walk
using heteroskedasticity-robust Lo-MacKinlay VR(q) z-statistics + Bonferroni correction.

Usage:
  python variance_ratio_scanner.py --csv btc_m15.csv --lags 2 4 8 16 32
"""
import argparse
import csv
import math
from pathlib import Path
from typing import List, Tuple


def load_closes(csv_path: Path, close_col: str = "close") -> List[float]:
    closes: List[float] = []
    with csv_path.open("r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("Empty CSV file.")
        col_map = {c.strip().lower(): c for c in reader.fieldnames}
        key = col_map.get(close_col.lower())
        if not key:
            raise ValueError(f"Column '{close_col}' not found in {reader.fieldnames}")
        for row in reader:
            try:
                v = float(row[key])
                if v > 0 and math.isfinite(v):
                    closes.append(v)
            except (TypeError, ValueError):
                continue
    return closes


def lo_mackinlay_vr(returns: List[float], q: int) -> Tuple[float, float]:
    """Heteroskedasticity-robust Lo-MacKinlay Variance Ratio VR(q) and z-score."""
    n = len(returns)
    if n < q * 15:
        return 1.0, 0.0
    mu = sum(returns) / n
    rc = [r - mu for r in returns]
    var1 = sum(x * x for x in rc) / (n - 1)
    if var1 <= 1e-18:
        return 1.0, 0.0

    # Prefix sums for overlapping q-period log returns
    cs = [0.0] * (n + 1)
    acc = 0.0
    for i, x in enumerate(rc, 1):
        acc += x
        cs[i] = acc
    rq_sq_sum = sum((cs[i] - cs[i - q]) ** 2 for i in range(q, n + 1))
    m = q * (n - q + 1) * (1.0 - q / n)
    varq = rq_sq_sum / m
    vr = varq / var1

    r_sq = [x * x for x in rc]
    denom = sum(r_sq) ** 2
    if denom <= 1e-30:
        return vr, 0.0

    theta = 0.0
    for j in range(1, q):
        num = sum(r_sq[t] * r_sq[t - j] for t in range(j, n))
        delta_j = num / denom
        w = (2.0 * (q - j) / q) ** 2
        theta += w * delta_j
    se = math.sqrt(max(theta, 1e-18))
    z = (vr - 1.0) / se
    return vr, z


def lag1_autocorr(returns: List[float]) -> Tuple[float, float]:
    n = len(returns)
    if n < 30:
        return 0.0, 0.0
    mu = sum(returns) / n
    rc = [r - mu for r in returns]
    num = sum(rc[i] * rc[i - 1] for i in range(1, n))
    den = sum(x * x for x in rc)
    ac1 = num / den if den > 1e-18 else 0.0
    return ac1, ac1 * math.sqrt(n)


def main() -> None:
    parser = argparse.ArgumentParser(description="Lo-MacKinlay Variance Ratio Market Forensics")
    parser.add_argument("--csv", required=True, help="Path to OHLCV CSV file with a 'close' column.")
    parser.add_argument("--close-col", default="close", help="Name of close price column.")
    parser.add_argument("--lags", nargs="+", type=int, default=[2, 4, 8, 16, 32], help="VR lags.")
    parser.add_argument("--num-symbols", type=int, default=1, help="Total symbols tested (for Bonferroni threshold).")
    args = parser.parse_args()

    closes = load_closes(Path(args.csv), args.close_col)
    if len(closes) < 200:
        raise SystemExit(f"Need at least 200 bars; got {len(closes)}.")

    returns = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    ac1, z_ac1 = lag1_autocorr(returns)

    # Approximate two-sided Bonferroni z-threshold for alpha = 0.05
    n_tests = max(1, args.num_symbols * (len(args.lags) + 1))
    alpha_adj = 0.05 / n_tests
    # Beasley-Springer / normal tail approximation for small p
    z_bonf = math.sqrt(-2.0 * math.log(alpha_adj / 2.0)) - 0.35 if n_tests > 1 else 1.96

    print(f"=== Variance Ratio Forensic Audit: {args.csv} ({len(returns)} returns) ===")
    print(f"Multiple-testing tests={n_tests} | Naive 95% z=1.96 | Adjusted z≈{z_bonf:.2f}\n")
    print(f"{'Stat':<10} | {'Value':>8} | {'z-score':>8} | {'Verdict'}")
    print("-" * 48)

    def verdict(z: float) -> str:
        az = abs(z)
        if az >= z_bonf:
            return "SIGNIFICANT (Survives Multiple-Testing)"
        if az >= 1.96:
            return "WEAK / NAIVE ONLY (Watch Selection Bias)"
        return "RANDOM WALK NOISE"

    print(f"{'AC(1)':<10} | {ac1:+8.4f} | {z_ac1:+8.2f} | {verdict(z_ac1)}")
    for q in args.lags:
        vr, z = lo_mackinlay_vr(returns, q)
        print(f"{f'VR({q})':<10} | {vr:8.4f} | {z:+8.2f} | {verdict(z)}")


if __name__ == "__main__":
    main()
