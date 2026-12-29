#!/usr/bin/env python3
"""Run rule variants (tools/simulate_rule.py) over several sessions and print
falls detected / false alarms per subject. TUNING SET ONLY.

Each session: (subject, log, trial sheet[, labels csv]). Edit SESSIONS below.
Usage: python3 tools/summarize_variants.py
"""
import csv
import sys

sys.path.insert(0, "tools")
import simulate_rule as sr

SESSIONS = [
    ("S1", "data/raw/2026-11-17_fall-forward_session2.log",
     "data/raw/2026-11-17_fall-forward_session2_trials.csv",
     "data/processed/2026-11-17_fall-session2_labels.csv"),
    ("S1", "data/raw/2026-11-17_falls_session3.log",
     "data/raw/2026-11-17_falls_session3_trials.csv", None),
    ("S2", "data/raw/2026-12-29_untethered_session4_block1_log_1.log",
     "data/processed/2026-12-29_session4_block1_trials.csv", None),
    ("S2", "data/raw/2026-12-29_untethered_session4_block2_log_1.log",
     "data/processed/2026-12-29_session4_block2_trials.csv", None),
    ("S2", "data/raw/2026-12-29_untethered_session4_block3_log_2.log",
     "data/processed/2026-12-29_session4_block3_trials.csv", None),
    ("S2", "data/raw/2026-12-29_untethered_session4_block4_log_1.log",
     "data/processed/2026-12-29_session4_block4_trials.csv", None),
]
S2_REF = dict(standing_ref_x=-0.901, standing_ref_y=0.002, standing_ref_z=-0.252)  # block 1 trial 1
S1_REF = dict(standing_ref_x=-0.932, standing_ref_y=0.061, standing_ref_z=0.269)   # 2026-11-17 axis-verify

VARIANTS = [
    ("v2 (board firmware)", {}, "minus_ax", "freefall", False),
    ("no pre-impact check, timeout 10 s", dict(inactivity_timeout_ms=10000), "minus_ax", "freefall", True),
    ("B lowpoint<0.6 g/1 s, timeout 10 s", dict(lowpoint_g=0.6, inactivity_timeout_ms=10000), "minus_ax", "lowpoint", False),
    ("B lowpoint<0.7 g/1 s, timeout 10 s", dict(lowpoint_g=0.7, inactivity_timeout_ms=10000), "minus_ax", "lowpoint", False),
    ("A(own ref)+B 0.6 g, timeout 10 s", dict(lowpoint_g=0.6, inactivity_timeout_ms=10000), "standing", "lowpoint", False),
    ("A(own ref), no pre-impact, timeout 10 s", dict(inactivity_timeout_ms=10000), "standing", "freefall", True),
]

cache = {}


def run(subject, log, sheet, labels, ov, tilt_ref, pre, nofree):
    if log not in cache:
        cache[log] = sr.load(log)
    p = dict(sr.DEFAULTS); p.update(ov)
    p.update(S1_REF if subject == "S1" else S2_REF)
    det = sr.Detector(p, "v2", nofree, tilt_ref, pre)
    hits = set()
    for c, us, valid, ax, ay, az, _ in cache[log]:
        if det.update(valid, ax, ay, az, us) == "FALL_DETECTED":
            hits.add(c); det.state = "MONITORING"
    lab = {int(r["trial"]): r["activity"] for r in csv.DictReader(open(labels))} if labels else {}
    out = []
    for r in csv.DictReader(open(sheet)):
        w = sr.trial_window(r)
        act = lab.get(int(r["trial"]), r["activity"])
        out.append((act, any(w[0] <= c <= w[1] for c in hits)))
    return out


print(f"{'variant':<42} {'S1 falls':>9} {'S1 FA':>7} {'S2 falls':>9} {'S2 FA':>7}  S2 false alarms / S2 missed falls")
for name, ov, tr, pre, nf in VARIANTS:
    tot = {"S1": [0, 0, 0, 0], "S2": [0, 0, 0, 0]}
    fa2, miss2 = [], []
    for subj, log, sheet, labels in SESSIONS:
        for act, d in run(subj, log, sheet, labels, ov, tr, pre, nf):
            t = tot[subj]
            if act.startswith("fall"):
                t[1] += 1; t[0] += d
                if subj == "S2" and not d: miss2.append(act[5:])
            else:
                t[3] += 1; t[2] += d
                if subj == "S2" and d: fa2.append(act)
    a, b = tot["S1"], tot["S2"]
    print(f"{name:<42} {a[0]:>4}/{a[1]:<4} {a[2]:>3}/{a[3]:<3} {b[0]:>4}/{b[1]:<4} {b[2]:>3}/{b[3]:<3}  FA:{','.join(fa2) or '-'} | missed:{','.join(miss2) or '-'}")
