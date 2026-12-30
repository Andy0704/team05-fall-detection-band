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
    ("S3", "data/raw/2026-12-30_untethered_session5_block1_log_1.log",
     "data/processed/2026-12-30_session5_block1_trials.csv", None),
    ("S3", "data/raw/2026-12-30_untethered_session5_block2_log_1.log",
     "data/processed/2026-12-30_session5_block2_trials.csv", None),
    ("S3", "data/raw/2026-12-30_untethered_session5_block3_log_1.log",
     "data/processed/2026-12-30_session5_block3_trials.csv", None),
    ("S3", "data/raw/2026-12-30_untethered_session5_block4_log_1.log",
     "data/processed/2026-12-30_session5_block4_trials.csv", None),
]
# Standing reference per subject (what-if A only): mean of a stand-still window.
REFS = {
    "S1": (-0.932, 0.061, 0.269),   # 2026-11-17_standing-still_axis-verify.log
    "S2": (-0.901, 0.002, -0.252),  # session 4 block 1 trial 1
    "S3": (-0.951, -0.086, 0.085),  # session 5 block 1 trial 1
}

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
    rx, ry, rz = REFS[subject]
    p.update(standing_ref_x=rx, standing_ref_y=ry, standing_ref_z=rz)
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


SUBJECTS = sorted({s[0] for s in SESSIONS})


def main():
    print(f"{'variant':<42} " + " ".join(f"{s+' falls':>10} {s+' FA':>7}" for s in SUBJECTS) + "   misses / false alarms (all subjects)")
    for name, ov, tr, pre, nf in VARIANTS:
        tot = {s: [0, 0, 0, 0] for s in SUBJECTS}
        fa, miss = [], []
        for subj, log, sheet, labels in SESSIONS:
            for act, d in run(subj, log, sheet, labels, ov, tr, pre, nf):
                t = tot[subj]
                if act.startswith("fall"):
                    t[1] += 1; t[0] += d
                    if not d: miss.append(f"{subj}:{act[5:]}")
                else:
                    t[3] += 1; t[2] += d
                    if d: fa.append(f"{subj}:{act}")
        cols = " ".join(f"{tot[s][0]:>5}/{tot[s][1]:<4} {tot[s][2]:>3}/{tot[s][3]:<3}" for s in SUBJECTS)
        print(f"{name:<42} {cols}   missed: {','.join(miss) or '-'} | FA: {','.join(fa) or '-'}")


if __name__ == "__main__":
    main()
