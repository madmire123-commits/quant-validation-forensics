"""
Market-Agnostic OHLC Monte Carlo Permutation Test (MCPT) Validator with Gap-Slippage Modeling.
Zero external dependencies (pure Python 3.10+ stdlib).

Implements log-relative OHLC bar permutation (preserving start/end prices and close-return
distribution while destroying serial dependence) AND includes an explicit discontinuous
gap/jump stop-slippage penalty to prevent the classic '-1.0R stop-cap' false positive.

Usage:
  python mcpt_validator.py --csv your_ohlcv.csv --perms 200 --spread-bps 5 --gap-slippage
"""
import argparse
import csv
import math
import random
from pathlib import Path
from typing import List, Tuple


def load_ohlc(csv_path: Path) -> Tuple[List[float], List[float], List[float], List[float]]:
    o, h, l, c = [], [], [], []
    with csv_path.open("r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        cmap = {k.strip().lower(): k for k in (reader.fieldnames or [])}
        for col in ("open", "high", "low", "close"):
            if col not in cmap:
                raise ValueError(f"Missing column '{col}' in {csv_path}")
        for row in reader:
            try:
                ov, hv, lv, cv = (
                    float(row[cmap["open"]]),
                    float(row[cmap["high"]]),
                    float(row[cmap["low"]]),
                    float(row[cmap["close"]]),
                )
                if min(ov, hv, lv, cv) > 0:
                    o.append(ov); h.append(hv); l.append(lv); c.append(cv)
            except (TypeError, ValueError):
                continue
    return o, h, l, c


def permute_ohlc(
    o: List[float],
    h: List[float],
    l: List[float],
    c: List[float],
    start_index: int,
    rng: random.Random,
) -> Tuple[List[float], List[float], List[float], List[float]]:
    """Log-relative OHLC permutation strictly after start_index."""
    n = len(o)
    lo = [math.log(x) for x in o]
    lh = [math.log(x) for x in h]
    ll = [math.log(x) for x in l]
    lc = [math.log(x) for x in c]

    rel_h = [lh[i] - lo[i] for i in range(n)]
    rel_l = [ll[i] - lo[i] for i in range(n)]
    rel_c = [lc[i] - lo[i] for i in range(n)]
    rel_o = [0.0] + [lo[i] - lc[i - 1] for i in range(1, n)]

    s = start_index + 1
    m = n - s
    if m <= 2:
        return o[:], h[:], l[:], c[:]

    idx_intra = list(range(s, n))
    idx_gap = list(range(s, n))
    rng.shuffle(idx_intra)
    rng.shuffle(idx_gap)

    po, ph, pl, pc = o[:], h[:], l[:], c[:]
    prev_lc = lc[start_index]
    for k in range(m):
        ii = idx_intra[k]
        ig = idx_gap[k]
        new_lo = prev_lc + rel_o[ig]
        new_lc = new_lo + rel_c[ii]
        new_lh = new_lo + rel_h[ii]
        new_ll = new_lo + rel_l[ii]
        pos = s + k
        po[pos] = math.exp(new_lo)
        ph[pos] = math.exp(new_lh)
        pl[pos] = math.exp(new_ll)
        pc[pos] = math.exp(new_lc)
        prev_lc = new_lc

    return po, ph, pl, pc


def ema(vals: List[float], period: int) -> List[float]:
    out = [vals[0]] * len(vals)
    a = 2.0 / (period + 1.0)
    for i in range(1, len(vals)):
        out[i] = a * vals[i] + (1.0 - a) * out[i - 1]
    return out


def atr14(h: List[float], l: List[float], c: List[float]) -> List[float]:
    tr = [h[0] - l[0]]
    for i in range(1, len(c)):
        tr.append(max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])))
    return ema(tr, 14)


def eval_ema_crossover(
    o: List[float],
    h: List[float],
    l: List[float],
    c: List[float],
    eval_start: int,
    fast_p: int = 15,
    slow_p: int = 40,
    sl_mult: float = 1.5,
    rr: float = 2.0,
    spread_bps: float = 5.0,
    gap_slippage: bool = True,
) -> Tuple[float, int]:
    """Causal EMA crossover evaluator with optional honest jump/gap stop-slippage."""
    f = ema(c, fast_p)
    s = ema(c, slow_p)
    atr = atr14(h, l, c)
    n = len(c)

    gp = 0.0
    gl = 0.0
    trades = 0
    in_pos = False
    pdir = 0
    ent = sl = tp = sld = 0.0
    ebar = 0

    for i in range(max(eval_start, slow_p + 2), n):
        sig = 0
        if f[i - 2] <= s[i - 2] and f[i - 1] > s[i - 1]:
            sig = 1
        elif f[i - 2] >= s[i - 2] and f[i - 1] < s[i - 1]:
            sig = -1

        spr = o[i] * (spread_bps / 10000.0)

        if in_pos and ((i - ebar) >= 96 or (sig != 0 and sig != pdir)):
            ex = o[i] - (spr * 0.5 if pdir == 1 else -spr * 0.5)
            r_pnl = pdir * (ex - ent) / sld
            if r_pnl >= 0:
                gp += r_pnl
            else:
                gl += abs(r_pnl)
            trades += 1
            in_pos = False

        if not in_pos and sig != 0 and atr[i - 1] > 0:
            pdir = sig
            ent = o[i] + (spr * 0.5 if pdir == 1 else -spr * 0.5)
            sld = max(sl_mult * atr[i - 1], o[i] * 0.0005)
            sl = ent - pdir * sld
            tp = ent + pdir * (rr * sld)
            ebar = i
            in_pos = True

        if in_pos:
            if pdir == 1:
                if o[i] <= sl:
                    # Gap through stop at open
                    gl += abs((o[i] - ent) / sld) + (spr / sld)
                    trades += 1; in_pos = False
                elif l[i] <= sl:
                    if gap_slippage and (o[i] - c[i]) > 2.0 * atr[i]:
                        # Penalize discontinuous intrabar jump blow-through
                        ex_p = 0.5 * (sl + l[i])
                        gl += abs((ex_p - ent) / sld) + (spr / sld)
                    else:
                        gl += 1.0 + (spr / sld)
                    trades += 1; in_pos = False
                elif h[i] >= tp:
                    gp += max(0.0, rr - (spr / sld))
                    trades += 1; in_pos = False
            else:
                if o[i] >= sl:
                    gl += abs((ent - o[i]) / sld) + (spr / sld)
                    trades += 1; in_pos = False
                elif h[i] >= sl:
                    if gap_slippage and (c[i] - o[i]) > 2.0 * atr[i]:
                        ex_p = 0.5 * (sl + h[i])
                        gl += abs((ent - ex_p) / sld) + (spr / sld)
                    else:
                        gl += 1.0 + (spr / sld)
                    trades += 1; in_pos = False
                elif l[i] <= tp:
                    gp += max(0.0, rr - (spr / sld))
                    trades += 1; in_pos = False

    pf = gp / gl if gl > 1e-9 else 0.0
    return pf, trades


def main() -> None:
    parser = argparse.ArgumentParser(description="Gap-Aware OHLC Monte Carlo Permutation Test")
    parser.add_argument("--csv", required=True, help="Path to OHLC CSV")
    parser.add_argument("--perms", type=int, default=100, help="Number of permutations")
    parser.add_argument("--oos-frac", type=float, default=0.5, help="Fraction of bars treated as OOS")
    parser.add_argument("--spread-bps", type=float, default=5.0, help="Round-trip spread/fees in bps")
    parser.add_argument("--gap-slippage", action="store_true", help="Enable honest jump/gap stop slippage")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    o, h, l, c = load_ohlc(Path(args.csv))
    oos_idx = int(len(c) * (1.0 - args.oos_frac))
    rng = random.Random(args.seed)

    real_pf, real_tr = eval_ema_crossover(
        o, h, l, c, oos_idx, spread_bps=args.spread_bps, gap_slippage=args.gap_slippage
    )
    perm_pfs = []
    for _ in range(args.perms):
        po, ph, pl, pc = permute_ohlc(o, h, l, c, oos_idx, rng)
        ppf, _ = eval_ema_crossover(
            po, ph, pl, pc, oos_idx, spread_bps=args.spread_bps, gap_slippage=args.gap_slippage
        )
        perm_pfs.append(ppf)

    perm_pfs.sort()
    p_val = sum(1 for x in perm_pfs if x >= real_pf) / max(1, len(perm_pfs))
    p95 = perm_pfs[int(0.95 * (len(perm_pfs) - 1))]
    mean_pf = sum(perm_pfs) / len(perm_pfs)

    print(f"=== Gap-Aware MCPT Audit: {args.csv} ({len(c)} bars, {args.perms} perms) ===")
    print(f"Gap Slippage Enabled: {args.gap_slippage} | Spread: {args.spread_bps} bps")
    print(f"Real OOS PF : {real_pf:.3f} ({real_tr} trades)")
    print(f"Perm Mean PF: {mean_pf:.3f} | Perm P95 PF: {p95:.3f}")
    print(f"MCPT p-value: {p_val:.4f} -> {'PASS (p < 0.05)' if p_val < 0.05 else 'FAIL (Indistinguishable from Noise)'}")


if __name__ == "__main__":
    main()
