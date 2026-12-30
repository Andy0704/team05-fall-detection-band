#!/usr/bin/env python3
"""Choose thresholds from fitted probability distributions and check them
leave-one-subject-out (TUNING SET ONLY).

Population: trials whose trunk tilt 3-5 s after the event is above
TILT_THRESHOLD_DEG (tools/event_features.py), because only those can reach
FALL_DETECTED; the still + lying checks reject everything else.

  rate_dps (fast trunk turn, rule C): lognormal fit per class
  low_g    (recent low point, rule B): normal fit per class

Threshold = the value between the two class medians where the two fitted
densities are equal (Bayes boundary, equal priors).

For each subject: fit on the OTHER subjects, then run the full state
machine (tools/simulate_rule.py) on the left-out subject with those
thresholds and count falls detected / false alarms. A final fit on all
subjects gives the candidate firmware values.

Usage: python3 tools/loso_thresholds.py
"""
import math
import statistics as st
import sys

sys.path.insert(0, "tools")
import event_features as ef  # noqa: E402
import summarize_variants as sv  # noqa: E402

TILT_DEG = 60.0
TIMEOUT_MS = 10000  # INACTIVITY_TIMEOUT_MS adopted with rule B


def fit(values, log):
    x = [math.log(v) for v in values] if log else list(values)
    return st.mean(x), st.stdev(x)


def pdf(x, mu, sd):
    return math.exp(-0.5 * ((x - mu) / sd) ** 2) / (sd * math.sqrt(2 * math.pi))


def boundary(pos, neg, log):
    """Value between the class medians where the fitted densities cross."""
    mp, sp = fit(pos, log)
    mn, sn = fit(neg, log)
    a, b = sorted([mp, mn])
    steps = 2000
    best, best_d = None, None
    for i in range(steps + 1):
        x = a + (b - a) * i / steps
        d = abs(pdf(x, mp, sp) - pdf(x, mn, sn))
        if best_d is None or d < best_d:
            best, best_d = x, d
    return (math.exp(best) if log else best), (mp, sp, mn, sn)


def thresholds(rows):
    lying = [r for r in rows if r["tilt_lie_deg"] > TILT_DEG]
    pos = [r for r in lying if r["is_fall"]]
    neg = [r for r in lying if not r["is_fall"]]
    rate, prate = boundary([r["rate_dps"] for r in pos], [r["rate_dps"] for r in neg], log=True)
    low, plow = boundary([r["low_g"] for r in pos], [r["low_g"] for r in neg], log=False)
    return rate, low, len(pos), len(neg), prate, plow


VARIANTS = [
    ("B  low point (dist.)", "lowpoint"),
    ("C  fast turn (dist.)", "rate"),
    ("B or C", "lowpoint_or_rate"),
    ("B and C", "lowpoint_and_rate"),
]


def evaluate(subject, rate, low, pre):
    tot = [0, 0, 0, 0]
    for subj, log, sheet, labels in sv.SESSIONS:
        if subj != subject:
            continue
        for act, d in sv.run(subj, log, sheet, labels,
                             dict(lowpoint_g=low, rate_threshold_dps=rate,
                                  inactivity_timeout_ms=TIMEOUT_MS),
                             "minus_ax", pre, False):
            if act.startswith("fall"):
                tot[1] += 1; tot[0] += d
            else:
                tot[3] += 1; tot[2] += d
    return tot


def main():
    rows = ef.all_trials()
    subjects = sorted({r["subject"] for r in rows})
    print("Leave-one-subject-out: thresholds fitted on the other subjects (lying-ending trials only)\n")
    totals = {name: [0, 0, 0, 0] for name, _ in VARIANTS}
    for s in subjects:
        rate, low, npos, nneg, _, _ = thresholds([r for r in rows if r["subject"] != s])
        print(f"test {s}: fitted on {npos} falls / {nneg} non-falls -> "
              f"RATE_THRESHOLD_DPS = {rate:.0f} deg/s, LOWPOINT_G = {low:.2f} g")
        for name, pre in VARIANTS:
            t = evaluate(s, rate, low, pre)
            for i in range(4):
                totals[name][i] += t[i]
            print(f"    {name:<22} falls {t[0]:>2}/{t[1]:<2}  false alarms {t[2]:>2}/{t[3]:<2}")
    print("\nPooled over the left-out subjects (each subject tested once, never with its own data):")
    for name, _ in VARIANTS:
        t = totals[name]
        print(f"    {name:<22} falls {t[0]:>2}/{t[1]:<2} ({100*t[0]/t[1]:.0f}%)  "
              f"false alarms {t[2]:>2}/{t[3]:<2} ({100*t[2]/t[3]:.0f}%)")
    rate, low, npos, nneg, prate, plow = thresholds(rows)
    print(f"\nFit on all subjects ({npos} falls / {nneg} non-falls ending lying): "
          f"RATE_THRESHOLD_DPS = {rate:.0f} deg/s, LOWPOINT_G = {low:.2f} g")
    print(f"    rate lognormal: falls mu={prate[0]:.2f} sd={prate[1]:.2f} (median {math.exp(prate[0]):.0f} deg/s), "
          f"non-falls mu={prate[2]:.2f} sd={prate[3]:.2f} (median {math.exp(prate[2]):.0f} deg/s)")
    print(f"    low point normal: falls mean {plow[0]:.2f} sd {plow[1]:.2f} g, non-falls mean {plow[2]:.2f} sd {plow[3]:.2f} g")


if __name__ == "__main__":
    main()
