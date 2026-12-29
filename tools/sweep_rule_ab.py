#!/usr/bin/env python3
"""Sweep what-if rule variants A/B (tools/simulate_rule.py) over the tuning-set
sessions and print falls detected / false alarms per variant.

TUNING SET ONLY (CLAUDE.md data rules). Add new tuning sessions to S below.
Usage: python3 tools/sweep_rule_ab.py
"""
import sys, csv, itertools
sys.path.insert(0, "tools")
import simulate_rule as sr
S = {
 "s2": ("data/raw/2026-11-17_fall-forward_session2.log", "data/raw/2026-11-17_fall-forward_session2_trials.csv", "data/processed/2026-11-17_fall-session2_labels.csv"),
 "s3": ("data/raw/2026-11-17_falls_session3.log", "data/raw/2026-11-17_falls_session3_trials.csv", None),
}
data = {k: (sr.load(v[0]), list(csv.DictReader(open(v[1]))),
            {int(r["trial"]): r["activity"] for r in csv.DictReader(open(v[2]))} if v[2] else {}) for k, v in S.items()}
def run(key, p, tilt_ref, pre):
    rows, sheet, labels = data[key]
    det = sr.Detector(p, "v2", tilt_ref=tilt_ref, pre_impact=pre)
    hit = set()
    for c, us, valid, ax, ay, az, _ in rows:
        if det.update(valid, ax, ay, az, us) == "FALL_DETECTED":
            hit.add(c); det.state = "MONITORING"
    fall = [0, 0]; non = [0, 0]; missed = []
    for r in sheet:
        t = int(r["trial"]); act = labels.get(t, r["activity"]); w = sr.trial_window(r)
        d = any(w[0] <= c <= w[1] for c in hit)
        if act.startswith("fall"):
            fall[1] += 1; fall[0] += d
            if not d: missed.append(f"{t}{act[5:6]}")
        else:
            non[1] += 1; non[0] += d
    return fall, non, missed
print("variant                          | s2 falls  s2 FA(down) | s3 falls  s3 FA(sit,lie) | s3 missed")
configs = [("v2 firmware", "minus_ax", "freefall", {})]
for lp, win, to in itertools.product([0.5, 0.6, 0.65, 0.7], [500, 1000], [6000, 10000]):
    configs.append((f"A+B lp<{lp}g win{win} to{to//1000}s", "standing", "lowpoint",
                    dict(lowpoint_g=lp, lowpoint_window_ms=win, inactivity_timeout_ms=to)))
for lp in [0.6, 0.7]:
    configs.append((f"B only lp<{lp}g win1000 to6s", "minus_ax", "lowpoint", dict(lowpoint_g=lp)))
    configs.append((f"B only lp<{lp}g win1000 to10s", "minus_ax", "lowpoint", dict(lowpoint_g=lp, inactivity_timeout_ms=10000)))
for name, tr, pre, ov in configs:
    p = dict(sr.DEFAULTS); p.update(ov)
    f2, n2, _ = run("s2", p, tr, pre); f3, n3, m3 = run("s3", p, tr, pre)
    print(f"{name:<32} | {f2[0]}/{f2[1]}       {n2[0]}/{n2[1]}        | {f3[0]}/{f3[1]}       {n3[0]}/{n3[1]}           | {','.join(m3)}")
