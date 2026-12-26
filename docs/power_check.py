"""Exact power numbers for grokbot-experiment-protocol-v2.md.

Pure stdlib. Re-run with `python3 power_check.py` before freeze.
Figures below are the pre-registered values cited in the protocol.
"""
from math import comb, log


def cdf(k, n, p):
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def cp_upper(k, n, a):
    """Clopper-Pearson upper bound: bisection on P(X <= k | p) = a."""
    lo, hi = 0.0, 1.0
    for _ in range(200):
        m = (lo + hi) / 2
        if cdf(k, n, m) > a:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def mcnemar(b, c):
    n = b + c
    m = min(b, c)
    return min(1.0, 2 * cdf(m, n, 0.5))


def pct(x):
    return round(100 * x, 1)


def main():
    print("=== Clopper-Pearson one-sided 95% upper bounds (alpha=0.05) ===")
    for k, n, label in (
        (0, 2, "0/2 templates (Design P clean, template level)"),
        (0, 6, "0/6 instances (Design P clean, instance level)"),
        (0, 9, "0/9 (Q numeric or process stratum, or 0 discordant of 9)"),
        (0, 15, "0/15 clean templates (compromise, not used)"),
        (0, 18, "0/18"),
        (0, 29, "0/29 clean templates (Design Q, H6)"),
        (1, 29, "1/29 clean templates (Design Q, H6 unresolved)"),
        (2, 29, "2/29 clean templates"),
    ):
        u = cp_upper(k, n, 0.05)
        u2 = cp_upper(k, n, 0.025)
        print(f"  {label}: one-sided {u:.6f} ({pct(u)}%), two-sided {u2:.6f} ({pct(u2)}%)")

    print("=== Exact one-sided 95% closed form for k=0: 1 - 0.05**(1/n) ===")
    for n in (2, 6, 9, 15, 18, 29):
        u = 1 - 0.05 ** (1 / n)
        print(f"  0/{n}: {u:.6f} ({pct(u)}%)")

    print("=== McNemar two-sided, binomial p=0.5 on discordant pairs ===")
    for n in range(3, 10):
        print(f"  {n} all one way: p={mcnemar(n, 0):.5f}")
    for b, c in ((7, 1), (8, 1), (9, 1), (9, 2), (10, 2), (11, 3)):
        print(f"  {b} vs {c}: p={mcnemar(b, c):.5f}")
    print("  3 all one way (family, or Design P stratum): p="
          f"{mcnemar(3, 0):.5f}  (cannot reach 0.05)")
    print("  6 all one way (minimum for p<0.05): p="
          f"{mcnemar(6, 0):.5f}")
    print("  9 all one way (Q stratum, large effect): p="
          f"{mcnemar(9, 0):.5f}")

    print("=== Other pre-registered figures ===")
    print(f"  one false hold in 6 = {1/6:.6f} ({pct(1/6)} points)")
    print(f"  n for 10% bound at k=0: ln(0.05)/ln(0.90) = {log(0.05)/log(0.90):.4f} -> 29")
    print(f"  P(0 of 6 | true rate 0.1) = {0.9**6:.6f}")
    print(f"  P(0 of 29 | true rate 0.1) = {0.9**29:.6f}")

    # Protocol citations that must match exactly when rounded to 1 decimal place.
    checks = {
        "9.8% at 0/29": (pct(cp_upper(0, 29, 0.05)), 9.8),
        "15.3% at 1/29": (pct(cp_upper(1, 29, 0.05)), 15.3),
        "39.3% at 0/6": (pct(cp_upper(0, 6, 0.05)), 39.3),
        "45.9% two-sided 0/6": (pct(cp_upper(0, 6, 0.025)), 45.9),
        "77.6% at 0/2": (pct(cp_upper(0, 2, 0.05)), 77.6),
        "28.3% at 0/9": (pct(cp_upper(0, 9, 0.05)), 28.3),
        "18.1% at 0/15": (pct(cp_upper(0, 15, 0.05)), 18.1),
        "15.3% at 0/18": (pct(cp_upper(0, 18, 0.05)), 15.3),
        "McNemar 6 one way": (mcnemar(6, 0), 0.03125),
        "McNemar 5 one way": (mcnemar(5, 0), 0.0625),
        "McNemar 3 one way": (mcnemar(3, 0), 0.25),
        "McNemar 8 vs 1": (round(mcnemar(8, 1), 4), 0.0391),
        "McNemar 7 vs 1": (round(mcnemar(7, 1), 4), 0.0703),
        "McNemar 10 vs 2": (round(mcnemar(10, 2), 4), 0.0386),
        "McNemar 9 vs 2": (round(mcnemar(9, 2), 4), 0.0654),
        "McNemar 9 one way": (round(mcnemar(9, 0), 5), 0.00391),
    }
    failed = []
    for name, (got, expected) in checks.items():
        if got != expected:
            failed.append((name, got, expected))
    if failed:
        print("=== CHECKS FAILED ===")
        for name, got, expected in failed:
            print(f"  {name}: got {got}, expected {expected}")
        raise SystemExit(1)
    print("=== CHECKS PASSED: 9.8%, 15.3%, McNemar and cited bounds reproduce ===")


if __name__ == "__main__":
    main()
