#!/usr/bin/env python3
"""Trace the A+B what-if rule per trial: state transitions, impact SVM, how long
before impact the low point was, and tilt (-ax and standing reference) when the
still check ends. Usage:
  python3 tools/trace_rule_ab.py <log> <trials.csv> [param=value ...]
"""
import sys, csv, math
sys.path.insert(0, "tools")
import simulate_rule as sr
log, sheet = sys.argv[1], sys.argv[2]
extra = dict(a.split("=") for a in sys.argv[3:])
p = dict(sr.DEFAULTS); p.update({k: type(p[k])(v) for k, v in extra.items()})
rows = sr.load(log)
det = sr.Detector(p, "v2", tilt_ref="standing", pre_impact="lowpoint")
events = []  # (counter, what)
prev = "MONITORING"
for c, us, valid, ax, ay, az, _ in rows:
    s = det.update(valid, ax, ay, az, us)
    if s != prev:
        svm = math.sqrt(ax*ax+ay*ay+az*az) if valid else 0
        info = ""
        if prev == "INACTIVITY_CHECK":
            tA = sr.tilt_deg_ref(ax, ay, az, svm, p); t0 = sr.tilt_deg(ax, ay, az, svm)
            info = f"tilt(-ax)={t0:.0f} tilt(ref)={tA:.0f} svm={svm:.2f} since_imp={((us-det.t_imp)&0xFFFFFFFF)//1000}ms"
        if s == "SETTLE":
            info = f"impact svm={svm:.2f} low {((us-det.t_low)&0xFFFFFFFF)//1000}ms before"
        events.append((c, f"{prev}->{s} {info}"))
    if s == "FALL_DETECTED":
        det.state = "MONITORING"; s = "MONITORING"
    prev = s
for r in csv.DictReader(open(sheet)):
    w = sr.trial_window(r)
    print(f"--- trial {r['trial']} {r['activity']}")
    for c, e in events:
        if w[0] <= c <= w[1]: print(f"   {c}: {e}")
