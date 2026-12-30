#!/usr/bin/env python3
"""Per-trial event features for threshold selection (TUNING SET ONLY).

For every trial in the sessions listed in tools/summarize_variants.py the
event is anchored on the largest SVM sample in the trial window, and these
features are computed:

  peak_g        largest SVM in the window (g)
  low_g         smallest SVM in the 1 s before the peak (g)   [rule B]
  tilt_lie_deg  median trunk tilt 3-5 s after the peak (deg), a_v = -ax
  trans_s       time from the last upright sample (tilt < UPRIGHT_DEG, searched
                up to 3 s before the peak) to the first lying sample
                (tilt > LYING_DEG, up to 3 s after the peak) (s); 9.9 if the
                wearer never went from upright to lying around the event
  rate_dps      largest tilt change over 0.3 s within -2 s..+1 s of the peak,
                expressed in deg/s

Tilt uses the acceleration vector smoothed with a 0.2 s moving average, so
the rate measures the trunk turning, not impact vibration.

Usage: python3 tools/event_features.py [out.csv]
"""
import csv
import math
import sys

sys.path.insert(0, "tools")
import simulate_rule as sr  # noqa: E402
import summarize_variants as sv  # noqa: E402

SMOOTH_N = 20        # 0.2 s at 100 Hz (design choice)
UPRIGHT_DEG = 30.0   # design choice: clearly upright (standing tilt 5-20 deg in all logs)
LYING_DEG = 60.0     # = TILT_THRESHOLD_DEG
RATE_SPAN_N = 30     # 0.3 s window for the tilt rate (design choice)
FS = 100.0


def smoothed_tilt(rows):
    """Dict counter -> tilt (deg) of the 0.2 s moving-average acceleration."""
    out, buf = {}, []
    for c, _, valid, ax, ay, az, _ in rows:
        if not valid:
            continue
        buf.append((ax, ay, az))
        if len(buf) > SMOOTH_N:
            buf.pop(0)
        mx = sum(b[0] for b in buf) / len(buf)
        my = sum(b[1] for b in buf) / len(buf)
        mz = sum(b[2] for b in buf) / len(buf)
        n = math.sqrt(mx * mx + my * my + mz * mz)
        out[c] = math.degrees(math.acos(max(-1.0, min(1.0, -mx / n)))) if n > 0 else float("nan")
    return out


def features(rows_by_c, tilt, lo, hi):
    svm = {c: math.sqrt(r[3] ** 2 + r[4] ** 2 + r[5] ** 2)
           for c, r in rows_by_c.items() if lo <= c <= hi and r[2]}
    k = max(svm, key=svm.get)
    low = min((svm[c] for c in range(k - 100, k) if c in svm), default=float("nan"))
    lie = sorted(tilt[c] for c in range(k + 300, k + 500) if c in tilt)
    tilt_lie = lie[len(lie) // 2] if lie else float("nan")
    up = next((c for c in range(k, k - 300, -1) if c in tilt and tilt[c] < UPRIGHT_DEG), None)
    trans = 9.9
    if up is not None:
        down = next((c for c in range(up, k + 300) if c in tilt and tilt[c] > LYING_DEG), None)
        if down is not None:
            trans = (down - up) / FS
    rate = 0.0
    for c in range(k - 200, k + 100):
        if c in tilt and c + RATE_SPAN_N in tilt:
            rate = max(rate, abs(tilt[c + RATE_SPAN_N] - tilt[c]) / (RATE_SPAN_N / FS))
    return dict(peak_g=svm[k], low_g=low, tilt_lie_deg=tilt_lie, trans_s=trans, rate_dps=rate, peak_counter=k)


def all_trials():
    out = []
    for subj, log, sheet, labels in sv.SESSIONS:
        rows = sr.load(log)
        rows_by_c = {r[0]: r for r in rows}
        tilt = smoothed_tilt(rows)
        lab = {int(r["trial"]): r["activity"] for r in csv.DictReader(open(labels))} if labels else {}
        for r in csv.DictReader(open(sheet)):
            w = sr.trial_window(r)
            act = lab.get(int(r["trial"]), r["activity"])
            f = features(rows_by_c, tilt, w[0], w[1])
            f.update(subject=subj, log=log, trial=int(r["trial"]), activity=act,
                     is_fall=int(act.startswith("fall")))
            out.append(f)
    return out


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else None
    rows = all_trials()
    cols = ["subject", "log", "trial", "activity", "is_fall", "peak_counter",
            "peak_g", "low_g", "tilt_lie_deg", "trans_s", "rate_dps"]
    w = csv.DictWriter(open(out, "w", newline="") if out else sys.stdout, fieldnames=cols,
                       lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: (f"{r[k]:.3f}" if isinstance(r[k], float) else r[k]) for k in cols})


if __name__ == "__main__":
    main()
