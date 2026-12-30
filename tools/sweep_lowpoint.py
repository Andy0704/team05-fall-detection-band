#!/usr/bin/env python3
"""Sweep LOWPOINT_G for rule B (timeout 10 s) over all tuning sessions in
tools/summarize_variants.py; print falls detected / false alarms per subject
and in total. TUNING SET ONLY. Usage: python3 tools/sweep_lowpoint.py
"""
import sys
sys.path.insert(0, "tools")
import summarize_variants as sv  # noqa: E402  (prints its own table on import)

print("\n--- LOWPOINT_G sweep, rule B, lowpoint window 1000 ms, INACTIVITY_TIMEOUT_MS 10000 ---")
print(f"{'LOWPOINT_G':>10} " + " ".join(f"{s+' falls':>9} {s+' FA':>6}" for s in sv.SUBJECTS) + f" {'ALL falls':>10} {'ALL FA':>7}")
for g in [0.50, 0.55, 0.60, 0.62, 0.65, 0.68, 0.70, 0.75]:
    tot = {s: [0, 0, 0, 0] for s in sv.SUBJECTS}
    for subj, log, sheet, labels in sv.SESSIONS:
        for act, d in sv.run(subj, log, sheet, labels, dict(lowpoint_g=g, inactivity_timeout_ms=10000),
                             "minus_ax", "lowpoint", False):
            t = tot[subj]
            if act.startswith("fall"):
                t[1] += 1; t[0] += d
            else:
                t[3] += 1; t[2] += d
    a = [sum(tot[s][i] for s in sv.SUBJECTS) for i in range(4)]
    print(f"{g:>10.2f} " + " ".join(f"{tot[s][0]:>4}/{tot[s][1]:<4} {tot[s][2]:>2}/{tot[s][3]:<3}" for s in sv.SUBJECTS)
          + f" {a[0]:>5}/{a[1]:<4} {a[2]:>3}/{a[3]:<3}")
