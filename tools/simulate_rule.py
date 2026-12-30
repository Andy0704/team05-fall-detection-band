#!/usr/bin/env python3
"""Replay a raw log through a Python copy of the firmware fall rule.

Usage:
  python3 tools/simulate_rule.py <log> [--sheet trials.csv] [--labels labels.csv]
                                 [--rule v2|v1] [--freefall-min-ms 50] [...]

--tilt-ref standing   (what-if "A", NOT in firmware): tilt = angle between
    the current acceleration and the measured standing gravity vector
    (--standing-ref-x/y/z) instead of the angle to -ax.
--pre-impact lowpoint (what-if "B", NOT in firmware): replace the free-fall
    duration test (FREE_FALL / IMPACT_WAIT) with "SVM was below
    --lowpoint-g at some sample within --lowpoint-window-ms before the
    impact sample". One timestamp, no buffer.

--pre-impact rate     (what-if "C", NOT in firmware): the sequence starts when
    the trunk turns fast: tilt (from the --tilt-smooth-n moving-average
    acceleration) changes by more than --rate-threshold-dps over the last
    --rate-span-n samples. No impact threshold.
--pre-impact lowpoint_or_rate: start on B (impact + recent low point) OR C.
--pre-impact lowpoint_and_rate: start on B only if the trunk also turned
    faster than --rate-threshold-dps within the last --lowpoint-window-ms.

--rule v3 mirrors firmware/src/fall_detector.cpp since 2026-12-30: B (impact
after a recent low point) OR C (fast trunk turn) -> SETTLE -> lying still
with tilt; same as "--rule v2 --pre-impact lowpoint_or_rate" with the
V3_PARAMS values below (copied from config.h). Log rows the board marked
SENSOR_ERROR are fed to the detector as invalid (the health check itself is
not simulated).
--rule v2 (default) is the firmware of 75d91df (2026-11-17 .. 2026-12-30:
free-fall -> impact -> SETTLE -> lying still with tilt).
--rule v1 is the previous rule (tilt at impact, still check seeded with the
impact SVM), kept only to check this copy against what the board logged
in runs recorded on that firmware: with --rule v1 on such a log, the
"agreement" line should be close to 100%.

Defaults are copied from firmware/include/config.h; keep them in sync.
Every parameter can be overridden on the command line for tuning, which
must only use the tuning set (CLAUDE.md data rules), never held-out trials.

With --sheet, prints per trial whether the simulated rule reached
FALL_DETECTED inside that trial's loop window (counter_start..counter_end,
or counter_ready..counter_lie_end for operator-paced sheets).
After a simulated detection the detector is reset on the next sample, like
a cancel press, so later trials are unaffected.
"""
import argparse
import csv
import math

DEFAULTS = dict(
    freefall_threshold_g=0.4,
    freefall_min_ms=50,
    impact_threshold_g=2.5,
    impact_window_ms=500,
    tilt_threshold_deg=60.0,
    post_impact_settle_ms=1000,
    inactivity_ms=2000,
    inactivity_svm_dev_g=0.15,
    inactivity_timeout_ms=6000,
    standing_svm_g=1.0,
    # what-if A: mean of data/raw/2026-11-17_onbody-pilot/
    # 2026-11-17_standing-still_axis-verify.log (diagnosis doc section 6 A)
    standing_ref_x=-0.932,
    standing_ref_y=0.061,
    standing_ref_z=0.269,
    # what-if B: first guesses, to be tuned on the tuning set only
    lowpoint_g=0.7,
    lowpoint_window_ms=1000,
    # what-if C: design choices / to be set from the tuning set only
    rate_threshold_dps=110.0,
    rate_span_n=30,      # 0.3 s at 100 Hz
    tilt_smooth_n=20,    # 0.2 s moving average of the acceleration
)


# firmware/include/config.h values for rule v3 (keep in sync)
V3_PARAMS = dict(lowpoint_g=0.54, rate_threshold_dps=125.0, inactivity_timeout_ms=10000)


def tilt_deg(ax, ay, az, svm):
    ratio = max(-1.0, min(1.0, -ax / svm))  # a_v = -ax (fall_detector.cpp)
    return math.degrees(math.acos(ratio))


def tilt_deg_ref(ax, ay, az, svm, p):
    """What-if A: angle between (ax, ay, az) and the standing reference."""
    rx, ry, rz = p["standing_ref_x"], p["standing_ref_y"], p["standing_ref_z"]
    rn = math.sqrt(rx * rx + ry * ry + rz * rz)
    ratio = (ax * rx + ay * ry + az * rz) / (svm * rn)
    return math.degrees(math.acos(max(-1.0, min(1.0, ratio))))


class Detector:
    def __init__(self, p, rule, no_freefall=False, tilt_ref="minus_ax",
                 pre_impact="freefall"):
        if rule == "v3":
            rule, pre_impact = "v2", "lowpoint_or_rate"
        self.p, self.rule, self.no_freefall = p, rule, no_freefall
        self.tilt_ref, self.pre_impact = tilt_ref, pre_impact
        self.state = "MONITORING"
        self.t0 = self.t_imp = 0
        self.lo = self.hi = 0.0
        self.t_low = None  # what-if B: micros of the last sample below lowpoint_g
        self.acc_buf = []  # what-if C: last tilt_smooth_n samples (ax, ay, az)
        self.tilt_hist = []  # what-if C: last rate_span_n + 1 smoothed tilts
        self.t_fast = None  # what-if C: micros of the last fast-turn sample

    def fast_turn(self, ax, ay, az):
        """What-if C: update the smoothed tilt history; True if the trunk
        turned faster than rate_threshold_dps over the last rate_span_n samples."""
        p = self.p
        self.acc_buf.append((ax, ay, az))
        if len(self.acc_buf) > p["tilt_smooth_n"]:
            self.acc_buf.pop(0)
        n = len(self.acc_buf)
        mx = sum(b[0] for b in self.acc_buf) / n
        my = sum(b[1] for b in self.acc_buf) / n
        mz = sum(b[2] for b in self.acc_buf) / n
        norm = math.sqrt(mx * mx + my * my + mz * mz)
        if norm <= 0:
            return False
        t = math.degrees(math.acos(max(-1.0, min(1.0, -mx / norm))))
        self.tilt_hist.append(t)
        if len(self.tilt_hist) > p["rate_span_n"] + 1:
            self.tilt_hist.pop(0)
        if len(self.tilt_hist) <= p["rate_span_n"]:
            return False
        rate = abs(self.tilt_hist[-1] - self.tilt_hist[0]) / (p["rate_span_n"] / 100.0)
        return rate > p["rate_threshold_dps"]

    def tilt(self, ax, ay, az, svm):
        if self.tilt_ref == "standing":
            return tilt_deg_ref(ax, ay, az, svm, self.p)
        return tilt_deg(ax, ay, az, svm)

    def update(self, valid, ax, ay, az, us):
        p, S = self.p, self.state
        if not valid:
            if S in ("FREE_FALL", "IMPACT_WAIT", "SETTLE", "INACTIVITY_CHECK"):
                self.state = "MONITORING"
            return self.state
        svm = math.sqrt(ax * ax + ay * ay + az * az)
        el = ((us - self.t0) & 0xFFFFFFFF) // 1000
        uses_rate = self.pre_impact in ("rate", "lowpoint_or_rate", "lowpoint_and_rate")
        fast = self.fast_turn(ax, ay, az) if uses_rate else False
        if fast:
            self.t_fast = us
        if uses_rate and self.rule == "v2":
            if S == "MONITORING":
                lp_ok = svm > p["impact_threshold_g"] and self.t_low is not None and \
                    ((us - self.t_low) & 0xFFFFFFFF) // 1000 <= p["lowpoint_window_ms"]
                recent_fast = self.t_fast is not None and \
                    ((us - self.t_fast) & 0xFFFFFFFF) // 1000 <= p["lowpoint_window_ms"]
                go = {"rate": fast,
                      "lowpoint_or_rate": lp_ok or fast,
                      "lowpoint_and_rate": lp_ok and recent_fast}[self.pre_impact]
                if svm < p["lowpoint_g"]:
                    self.t_low = us
                if go:
                    self.state, self.t0, self.t_imp = "SETTLE", us, us
                return self.state
            if S in ("FREE_FALL", "IMPACT_WAIT"):
                self.state = "MONITORING"
                return self.state
        if self.pre_impact == "lowpoint" and self.rule == "v2":
            if S == "MONITORING":
                # what-if B (not in firmware): impact counts only if a low
                # point happened shortly before it
                if svm > p["impact_threshold_g"]:
                    if self.t_low is not None and \
                            ((us - self.t_low) & 0xFFFFFFFF) // 1000 <= p["lowpoint_window_ms"]:
                        self.state, self.t0, self.t_imp = "SETTLE", us, us
                        return self.state
                if svm < p["lowpoint_g"]:
                    self.t_low = us
                return self.state
            if S in ("FREE_FALL", "IMPACT_WAIT"):
                self.state = "MONITORING"
                return self.state
        if S == "MONITORING":
            if self.no_freefall and self.rule == "v2":
                # what-if only (not in firmware): impact alone starts the sequence
                if svm > p["impact_threshold_g"]:
                    self.state, self.t0, self.t_imp = "SETTLE", us, us
            elif svm < p["freefall_threshold_g"]:
                self.state, self.t0 = "FREE_FALL", us
        elif S == "FREE_FALL":
            if svm < p["freefall_threshold_g"]:
                if el >= p["freefall_min_ms"]:
                    self.state, self.t0 = "IMPACT_WAIT", us
            else:
                self.state = "MONITORING"
        elif S == "IMPACT_WAIT":
            if el > p["impact_window_ms"]:
                self.state = "MONITORING"
            elif svm > p["impact_threshold_g"]:
                if self.rule == "v1":
                    if tilt_deg(ax, ay, az, svm) > p["tilt_threshold_deg"]:
                        self.state, self.t0 = "INACTIVITY_CHECK", us
                        self.lo = self.hi = svm
                    else:
                        self.state = "MONITORING"
                else:
                    self.state, self.t0, self.t_imp = "SETTLE", us, us
        elif S == "SETTLE":
            if el >= p["post_impact_settle_ms"]:
                self.state, self.t0 = "INACTIVITY_CHECK", us
                self.lo = self.hi = svm
        elif S == "INACTIVITY_CHECK":
            self.lo, self.hi = min(self.lo, svm), max(self.hi, svm)
            moved = (self.hi - p["standing_svm_g"] > p["inactivity_svm_dev_g"]) or \
                    (p["standing_svm_g"] - self.lo > p["inactivity_svm_dev_g"])
            if self.rule == "v1":
                if moved:
                    self.state = "MONITORING"
                elif el >= p["inactivity_ms"]:
                    self.state = "FALL_DETECTED"
            else:
                if moved:
                    self.t0 = us
                    self.lo = self.hi = svm
                elif el >= p["inactivity_ms"]:
                    self.state = ("FALL_DETECTED"
                                  if self.tilt(ax, ay, az, svm) > p["tilt_threshold_deg"]
                                  else "MONITORING")
                    return self.state
                if ((us - self.t_imp) & 0xFFFFFFFF) // 1000 > p["inactivity_timeout_ms"]:
                    self.state = "MONITORING"
        return self.state


def trial_window(r):
    """(lo, hi, lie_end) counters for a trial row, for either sheet format.

    Old fixed-timer sheets: counter_start..counter_end. Operator-paced sheets
    (record_trials.py since 4d31239): counter_ready..counter_lie_end, the
    lying phase ends at counter_lie_end.
    """
    if r.get("counter_start"):
        return int(r["counter_start"]), int(r["counter_end"]), None
    if r.get("counter_ready") and r.get("counter_lie_end"):
        return int(r["counter_ready"]), int(r["counter_lie_end"]), int(r["counter_lie_end"])
    return None


def load(path):
    rows = []
    for line in open(path, errors="replace"):
        f = line.strip().split(",")
        if len(f) != 6 or not f[0].isdigit() or not f[1].isdigit():
            continue
        try:
            if f[2]:
                rows.append((int(f[0]), int(f[1]), True, float(f[2]), float(f[3]), float(f[4]), f[5]))
            else:
                rows.append((int(f[0]), int(f[1]), False, 0.0, 0.0, 0.0, f[5]))
        except ValueError:
            pass
    # keep only the last boot (counter restarts at reset)
    start = max((i for i in range(1, len(rows)) if rows[i][0] < rows[i - 1][0]), default=0)
    return rows[start:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--sheet")
    ap.add_argument("--labels")
    ap.add_argument("--rule", choices=["v1", "v2", "v3"], default="v2")
    ap.add_argument("--no-freefall", action="store_true",
                    help="what-if (v2 only, NOT in firmware): skip the free-fall stage")
    ap.add_argument("--tilt-ref", choices=["minus_ax", "standing"], default="minus_ax",
                    help="what-if A (v2 only, NOT in firmware): standing-reference tilt")
    ap.add_argument("--pre-impact", choices=["freefall", "lowpoint", "rate", "lowpoint_or_rate",
                                             "lowpoint_and_rate"], default="freefall",
                    help="what-if B (v2 only, NOT in firmware): recent low point before impact")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k.replace("_", "-"), type=type(v), default=v)
    a = ap.parse_args()
    p = {k: getattr(a, k) for k in DEFAULTS}
    if a.rule == "v3":  # v3 constants unless overridden on the command line
        for k, v in V3_PARAMS.items():
            if p[k] == DEFAULTS[k]:
                p[k] = v

    rows = load(a.log)
    det = Detector(p, a.rule, a.no_freefall, a.tilt_ref, a.pre_impact)
    sim = {}
    agree = 0
    reached = set()
    for c, us, valid, ax, ay, az, logged in rows:
        if logged == "SENSOR_ERROR":
            det.update(False, ax, ay, az, us)
            s = "SENSOR_ERROR"
        else:
            s = det.update(valid, ax, ay, az, us)
        sim[c] = s
        reached.add(s)
        agree += (s == logged)
        if s == "FALL_DETECTED":
            det.state = "MONITORING"  # emulate cancel / reset()
    extras = (" +no-freefall" if a.no_freefall else "") + \
             (" +A(tilt-ref=standing)" if a.tilt_ref == "standing" else "") + \
             (f" +pre-impact={a.pre_impact}" if a.pre_impact != "freefall" else "")
    print(f"log: {a.log}  rule: {a.rule}{extras + ' (what-if)' if extras else ''}  samples: {len(rows)}")
    print("params: " + " ".join(f"{k}={v}" for k, v in p.items()))
    print(f"agreement with logged state column: {agree}/{len(rows)} "
          f"({100.0 * agree / len(rows):.2f}%)  [meaningful only for logs from the same rule]")
    print(f"states reached in simulation: {'|'.join(sorted(reached))}")

    if a.sheet:
        labels = {}
        if a.labels:
            labels = {int(r["trial"]): r["activity"] for r in csv.DictReader(open(a.labels))}
        print("\ntrial activity        detected  furthest_state")
        order = ["SENSOR_ERROR", "MONITORING", "FREE_FALL", "IMPACT_WAIT", "SETTLE", "INACTIVITY_CHECK", "FALL_DETECTED"]
        for r in csv.DictReader(open(a.sheet)):
            t = int(r["trial"])
            w = trial_window(r)
            if w is None:
                print(f"{t:5d} {labels.get(t, r['activity']):<15} skipped")
                continue
            seen = {sim[c] for c in range(w[0], w[1] + 1) if c in sim}
            far = max(seen, key=order.index) if seen else "n/a"
            print(f"{t:5d} {labels.get(t, r['activity']):<15} {'YES' if 'FALL_DETECTED' in seen else 'no':<9} {far}")


if __name__ == "__main__":
    main()
