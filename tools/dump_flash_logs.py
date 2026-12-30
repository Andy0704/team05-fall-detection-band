#!/usr/bin/env python3
"""Download the on-board session logs (untethered trials) into data/raw/.

Workflow (firmware/src/session_log.cpp):
  1. Power the band from the power bank. It records every sample in PSRAM.
  2. Before each trial the wearer presses the button ONCE (short beep):
     this writes a trial marker. Stand still ~5 s, then do the trial.
  3. At the end of the session hold the button >= 3 s (long beep, then
     2 short beeps = saved to flash; 5 beeps = save failed).
     Only now may the power bank be unplugged.
  4. Connect the laptop and run this script. It sends 'D' and saves each
     stored file byte-for-byte as it was received (never edited):

    ~/.platformio/penv/bin/python tools/dump_flash_logs.py \\
        --port /dev/cu.usbmodem5CBB0142471 --name 2026-12-29_untethered_session4 \\
        --activity fall-backward,fall-right,...,sit-down,lie-down [--erase]

--activity: one label per marker, in the order decided BEFORE recording.
If the number of markers in a file equals the number of labels, a trial
sheet <log>_trials.csv is written (trial i = marker i .. marker i+1 - 1),
readable by tools/analyze_trials.py and tools/simulate_rule.py. Otherwise
no sheet is written and the marker counters are printed, so labels are
never guessed.
--erase: after every file was written and its line count checked, erase
the board's stored files (frees flash for the next session).
"""
import argparse
import csv
import os
import re
import sys
import time

import serial

BAUD = 921600  # must match SERIAL_BAUD in firmware/include/config.h


def read_until(ser, token, idle_s, max_s):
    """Read until token appears, nothing arrives for idle_s, or max_s total.

    The board streams live samples all the time, so "data is flowing" alone
    must never keep this waiting: max_s is a hard limit.
    """
    buf = bytearray()
    t0 = last = time.time()
    while time.time() - last < idle_s and time.time() - t0 < max_s:
        chunk = ser.read(65536)
        if chunk:
            buf += chunk
            last = time.time()
            if token in buf:
                return bytes(buf)
    return bytes(buf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--name", required=True, help="output prefix, e.g. 2026-12-29_untethered_session4")
    ap.add_argument("--activity", help="comma-separated labels, one per marker")
    ap.add_argument("--outdir", default="data/raw")
    ap.add_argument("--erase", action="store_true")
    a = ap.parse_args()

    ser = serial.Serial(a.port, BAUD, timeout=0.2)
    # Opening the port may reset the board; saved files are in flash, so
    # that is fine. Wait for the boot listing, then ask for a dump.
    read_until(ser, b"# stored files:", 3, 3)  # boot listing, if it reset
    ser.reset_input_buffer()
    ser.write(b"D")
    raw = read_until(ser, b"# DUMP DONE", 10, 15 * 60)  # 60-min log ~3.5 min
    if b"# DUMP DONE" not in raw:
        sys.exit("ERROR: no '# DUMP DONE' from the board (is the firmware flashed? wrong port?)")

    sections = re.findall(rb"(# FILE (\S+)\r?\n.*?# END FILE \2 records=(\d+)\r?\n)", raw, re.S)
    if not sections:
        print("No stored files on the board.")
        return
    labels = a.activity.split(",") if a.activity else None
    all_ok = True
    for body, path, nrec in sections:
        stem = os.path.splitext(os.path.basename(path.decode()))[0]
        out = os.path.join(a.outdir, f"{a.name}_{stem}.log")
        if os.path.exists(out):
            sys.exit(f"ERROR: {out} already exists, not overwriting (raw logs are never re-saved)")
        with open(out, "wb") as f:
            f.write(body)
        lines = body.decode(errors="replace").splitlines()
        data = [l for l in lines if l and l[0].isdigit()]
        ok = len(data) == int(nrec)
        all_ok &= ok
        print(f"{out}: {len(data)} sample lines, board says {int(nrec)} -> {'OK' if ok else 'MISMATCH'}")

        marks = [int(m) for m in re.findall(r"# MARK counter=(\d+)", body.decode(errors="replace"))]
        print(f"  markers ({len(marks)}): {marks}")
        if labels is None:
            continue
        if len(marks) != len(labels):
            print(f"  {len(marks)} markers but {len(labels)} labels: NO trial sheet written. "
                  f"Write it by hand from the counters above, using the order fixed before recording.")
            continue
        last = int(data[-1].split(",")[0]) if data else 0
        sheet = os.path.join(a.outdir, f"{a.name}_{stem}_trials.csv")
        with open(sheet, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["trial", "activity", "expected", "counter_start", "counter_end", "notes"])
            for i, (m, lab) in enumerate(zip(marks, labels)):
                end = marks[i + 1] - 1 if i + 1 < len(marks) else last
                w.writerow([i + 1, lab, "fall" if lab.startswith("fall") else "no_alarm", m, end,
                            "window = marker .. next marker - 1 (untethered)"])
        print(f"  trial sheet: {sheet}")

    if a.erase:
        if not all_ok:
            sys.exit("Not erasing: a line-count check failed.")
        ser.write(b"E")
        print(read_until(ser, b"# ERASED", 10, 20).decode(errors="replace").strip().splitlines()[-1])


if __name__ == "__main__":
    main()
