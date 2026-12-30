# CLAUDE.md: Team 05 Fall-Detection Band (BME 3301 Embedded Systems, NCKU)

Guidance for Claude Code and teammates working in this repository.
Design decisions come from the revised proposal (`docs/Team05_Proposal.docx`). Current progress is in `PROJECT_STATUS.md`.

## Project

A waist-worn fall-detection band for older adults who may fall while alone. An ESP32-S3 reads an MPU6050 accelerometer, decides on the board, and raises a local alarm (buzzer + LCD1602, with a cancel button). There is no wireless alert.

The course has no written exams. Assessment is this group project only:

| Date | Deliverable | Format |
|---|---|---|
| Thu 5 Nov | Proposal | Word + PDF |
| Thu 19 Nov | Progress deliverable | PowerPoint (submitted) |
| ~~Thu 3 Dec~~ | ~~Demo Day~~ cancelled | replaced by the final submission below |
| Thu 31 Dec 2026, 23:59 | Progress report 2 (goals, methods, latest results, next steps) | PowerPoint (made by a classmate) |
| Thu 7 Jan 2027, 23:59 | Final submission on Moodle: `Team05_FinalProject.zip` | See `Embedded_System_Final_Project_Submission_Guidelines.pdf` |

Final ZIP (≤ 200 MB, videos NOT inside): `Team05_Video_Link.pdf` (two Google Drive MP4 links: 3–5 min demo video with six scenes — intro, device, normal use, event → output uncut, non-event, sensor fault by pulling SDA; and a 10-min uncut run with a phone stopwatch), `Team05_Source/` (PlatformIO project without `.pio`, README with wiring/build/library versions, raw 10-min log + analysis script, `FAULT_TABLE.md` with before/after logs, `AI_USAGE.md`), `Team05_Architecture.pdf` (1–2 pages), `Team05_Slides.pptx` + `.pdf` (≤ 10 slides). **Both videos, the 10-min log and the submitted code must come from the same firmware** — re-run the 10 minutes if the firmware changes. Rubric: videos 25, source 25, architecture 25, specs 15, slides 10.

Deliverables and code comments are in English. Team discussion may be in Traditional Chinese.

## Hardware

- ESP32-S3-N16R8 board (16 MB flash, 8 MB octal PSRAM). MPU6050 on I2C at address 0x68, SDA on GPIO 8, SCL on GPIO 9, powered from 3V3 (never 5V).
- MPU6050 INT pin: GPIO4 (wired 2026-11-05).
- Display: QAPASS 1602A, 16x2 character LCD (HD44780-compatible parallel interface, **no I2C backpack**). Driven in 4-bit mode. Wired 2026-11-09: RS=GPIO5, EN=GPIO6, D4=GPIO7, D5=GPIO15, D6=GPIO16, D7=GPIO17. RW tied to GND (write-only); V0 (contrast) through a potentiometer, not a GPIO; A/K (backlight) wired directly to power/GND; VSS to GND, VDD to the board's 5V pin (not 3V3 — the LCD-1602A datasheet specs 4.5-5.5V logic supply). **Status: still blank as of 2026-11-09** after fixing all of the above in turn; firmware confirmed not at fault (runs to completion every time, tested with minimal standalone sketches too). See PROJECT_STATUS.md "Resume here" for the troubleshooting log and next steps (multimeter check) and the fallback options if it can't be revived.
- Cancel button: GPIO18 (wired 2026-11-09), 4-pin tactile button, `INPUT_PULLUP`, active-low.
- Buzzer: GPIO10 (wired 2026-11-09), small electromagnetic buzzer, driven via `ledc` PWM (works whether it turns out to be active or passive — not confirmed from the part alone).
- Power bank and strap: availability and pins are TBD (confirm with a TA). Do not invent pin numbers; add them here once wired.
- If a module does not appear on the I2C bus, ask a TA for a replacement before debugging code.
- Toolchain: PlatformIO, project root is the repo root (`platformio.ini` there, with `src_dir`/`include_dir` pointing at `firmware/src` and `firmware/include`, so PIO Home detects it). Board id `esp32-s3-devkitc-1`, framework `arduino`.
- Vertical axis: **a_v = -ax** for the waist mounting, measured standing still on-body 2026-11-17 (`data/raw/2026-11-17_onbody-pilot/`, open decision #1 resolved; `verticalComponentG()` in `firmware/src/fall_detector.cpp`). The exact strap angle varies between wearers (S1 vs S2 standing vectors differ in az), which is why a fixed standing-reference tilt (option A) was not adopted.

## The four mandatory specs (hard constraints)

| Spec | Requirement | Does NOT pass |
|---|---|---|
| 01 Sensor and rate | At least one biomedical sensor at 50 Hz or more. Report the **measured** rate (count samples over a known time with `micros()`). | The value of `RATE_HZ` |
| 02 Real time | Read, process and decide on the board while the signal arrives. The laptop may only display or log. | A laptop script reading a saved file; SD card then Python |
| 03 Rule and output | One event rule as numbers with units, each a named constant. Output on the device (LED, OLED, buzzer, vibration). | A bare `if (a > 3.0)`; only `Serial.print` with the laptop plugged in |
| 04 Ten minutes | 10 min continuous, no crash, no dropped samples. Commit the raw log and compute the drop rate from it. | "It ran fine, I watched it" |

## Design decisions (from the proposal)

- **Mounting:** waist (lower back), one sensor axis aligned with the body's vertical axis (`a_v`).
- **Sampling:** 100 Hz target (10 ms period), always reported as measured. A dedicated high-priority FreeRTOS task uses `vTaskDelayUntil()`.
- **Sensor config:** accelerometer ±8 g (4096 LSB/g). DLPF first choice 44 Hz bandwidth (to confirm). Rate, DLPF setting and sensor position are fixed before collecting threshold data and written in every log header.
- **Signals:** SVM = √(ax² + ay² + az²) in g. Trunk tilt θ = arccos(a_v / SVM) in degrees.
- **Rule:** free-fall → impact within a window → settle for `POST_IMPACT_SETTLE_MS` → SVM within 1 ± `INACTIVITY_SVM_DEV_G` of 1 g for `INACTIVITY_S` (running min/max, no variance; the still window restarts on movement, gives up after `INACTIVITY_TIMEOUT_MS` from impact) → trunk tilt above `TILT_THRESHOLD_DEG`, measured at the end of the still window (lying posture, not at impact). Settle step and tilt-while-lying approved temporarily by the team 2026-11-17 after the session 2 pilot. Offline copy for tuning: `tools/simulate_rule.py` (keep in sync).
- **Rule change adopted 2026-12-29 (team): option B.** The free-fall duration test (`FREEFALL_THRESHOLD_G` for `FREEFALL_MIN_MS`, then impact within `IMPACT_WINDOW_S`) is replaced by a "recent low point": an impact (SVM > `IMPACT_THRESHOLD_G`) counts only if SVM was below `LOWPOINT_G` within `LOWPOINT_WINDOW_MS` before it; the rest of the rule is unchanged, with `INACTIVITY_TIMEOUT_MS` 10 s. Option A (standing-reference tilt) not adopted (no outcome change in any data, needs per-wear calibration). `LOWPOINT_G` (0.6 or 0.7 g so far) is set from the tuning set after the subject-S3 session on 2026-12-30; firmware is then frozen for the held-out trials, the 10-min run and the videos. Evidence: `docs/diagnosis/2026-12-29_rule-AB-proposal.md`, `data/processed/2026-12-29_rule-variants_S1-S2.txt`. **2026-12-30: rule v3 = B or C in the firmware.** C = fast trunk turn (smoothed tilt changes faster than `RATE_THRESHOLD_DPS`) also starts the sequence; thresholds from class-distribution fits on the full tuning set (3 subjects, 48 falls, 53 non-falls): `LOWPOINT_G` 0.54 g, `RATE_THRESHOLD_DPS` 125 deg/s; left-out-subject estimate 34/48 falls, 1/53 false alarms (`tools/loso_thresholds.py`, `data/processed/2026-12-30_loso-thresholds_S1-S3.txt`). Simulator: `tools/simulate_rule.py --rule v3`. C was added after the team's B decision; confirm with the team.
- **Output:** buzzer + LCD1602 "FALL DETECTED". The button cancels. The alarm ends on button press or after `ALARM_TIMEOUT_S`, then returns to monitoring. Implemented in `firmware/src/main.cpp` `outputTask`. The buzzer and button are both confirmed working; the LCD is not (see Hardware section). **The buzzer alone already satisfies spec 03's on-device output requirement** (CLAUDE.md "four mandatory specs" lists buzzer as a valid output on its own) — the LCD is a nice-to-have for the demo, not a blocker for that spec.
- **No blocking:** display and logging run in lower-priority tasks fed by a queue (the output task reads the latest state from a shared variable rather than the log queue, since it only needs to react to state, not every sample). The LCD refreshes only on state changes and about once per second (`DISPLAY_REFRESH_MS`).
- **I2C contention:** does not apply — the LCD1602 in hand is a parallel HD44780 module (no I2C backpack), so it uses its own dedicated GPIO pins and never shares the I2C bus with the MPU6050. Kept here as a note in case a future display swap goes back to I2C.
- **Sensor health:** I2C failure or timeout, WHO_AM_I (register 0x75) not 0x68, `SENSOR_IDENTICAL_SAMPLES` identical samples in a row, or no new sample for `SENSOR_STALE_MS`. The device shows "SENSOR ERROR", beeps twice every 5 s, re-initialises every 1 s, and recovers after `SENSOR_RECOVER_SAMPLES` valid samples.

## Named constants (all thresholds live in one config header)

All thresholds live in `firmware/include/config.h`. The fall rule itself is
implemented in `firmware/include/fall_detector.h` /
`firmware/src/fall_detector.cpp`.

Values below are starting points. Only the three marked "handout" come from the course example; the rest are first guesses to be tested.

| Constant | Value | Unit | Status |
|---|---|---|---|
| `SAMPLE_PERIOD_MS` | 10 | ms | design choice |
| `IMPACT_THRESHOLD_G` | 2.5 | g | handout example |
| `LOWPOINT_G` | 0.54 | g | tuning set, distribution fit (rule B) |
| `LOWPOINT_WINDOW_MS` | 1000 | ms | design choice |
| `RATE_THRESHOLD_DPS` | 125 | deg/s | tuning set, distribution fit (rule C) |
| `RATE_SPAN_SAMPLES` / `TILT_SMOOTH_SAMPLES` | 30 / 20 | samples | design choice (0.3 s / 0.2 s) |
| `TILT_THRESHOLD_DEG` | 60 | degrees | first guess |
| `INACTIVITY_S` | 2 | s | first guess |
| `INACTIVITY_SVM_DEV_G` | 0.15 | g | first guess |
| `POST_IMPACT_SETTLE_MS` | 1000 | ms | first guess |
| `INACTIVITY_TIMEOUT_MS` | 10000 | ms | raised with rule B (data) |
| `STANDING_SVM_G` | 1.0 | g | nominal (gravity only) |
| `ALARM_TIMEOUT_S` | 30 | s | first guess |
| `BUTTON_DEBOUNCE_MS` | 30 | ms | first guess |
| `DISPLAY_REFRESH_MS` | 1000 | ms | design choice |
| `OUTPUT_POLL_MS` | 20 | ms | design choice |
| `BUZZER_PWM_FREQ_HZ` | 2000 | Hz | first guess, not measured against the actual buzzer |
| `SENSOR_STALE_MS` | 30 | ms | first guess |
| `SENSOR_IDENTICAL_SAMPLES` | 50 | samples | first guess |
| `SENSOR_RECOVER_SAMPLES` | 100 | samples | first guess |
| `SENSOR_REINIT_MS` / `SENSOR_ERROR_BEEP_PERIOD_MS` | 1000 / 5000 | ms | design choice |
| `I2C_TIMEOUT_MS` | 5 | ms | first guess |

## Code rules

1. Every threshold is a named constant with its unit in the name or a comment, and a comment saying where the number came from (own data file, datasheet page, paper, or "first guess"). No bare numbers in conditions.
2. The sampling task never blocks: no `delay()`, no display calls, no blocking `Serial` writes.
3. The sample counter increments on every scheduled tick, not after a successful read, so a missed tick shows as a gap.
4. `Serial.print` is for logging and debugging only. It is not an output.
5. Log format. Header lines start with `#` and record sampling setting, DLPF setting, accelerometer range, sensor position, firmware commit hash and date. Data lines are `counter,micros,ax,ay,az,state`, with acceleration in g.
6. `micros()` is 32-bit and wraps after about 71.6 min. Use unsigned subtraction when computing intervals.
7. Prefer simple, readable code. Every teammate must be able to explain any part of it on Demo Day.

## Data and honesty rules

- Raw logs go in `data/raw/` and are never edited or re-saved. Derived plots and tables go in `data/processed/`.
- Never report a number that was not measured. Every reported number cites its source file and the script that produced it. If the measured rate differs from `RATE_HZ`, report the measured one.
- Split trials before tuning: about two thirds to tune thresholds, about one third held out and used only to report results.
- Report sensitivity and specificity with trial counts. State limitations: mat landings are softer than a real floor, and participants are healthy team members.
- Safety: falls only onto a mat, with a spotter, never from height.

## Repo layout

```
CLAUDE.md
PROJECT_STATUS.md
README.md          quick-start pointer for the team (hardware, build, branches)
SKILL.md           fall-band-spec-check skill (spec/rate/drop-rate checks)
docs/              proposal, slides, final report
platformio.ini     PlatformIO config (src_dir/include_dir -> firmware/)
firmware/          ESP32-S3 sources
  git_version.py   pre-build script (commit hash for log header)
  include/         pins.h, config.h, fall_detector.h
  src/             main.cpp, fall_detector.cpp
experiments/       standalone validation sketches, not the team firmware
tools/             log analysis scripts, e.g. tools/analyze_log.py
data/raw/          raw serial logs, committed, never edited
data/processed/    plots and tables derived from raw logs
```

## Working agreements

- Update `PROJECT_STATUS.md` after each work session: what changed, and any measured number with its source file.
- Commit each raw log together with the firmware commit hash it was recorded with.
- Check with the team before changing a rule structure or a design decision above. Threshold values change only with data behind them.
- GitHub (private): https://github.com/Andy0704/team05-fall-detection-band. Branch per work area — `sensor-sampling`, `detection-rule`, `output-alarm`, `testing` — merged into `main` via PR, not pushed to `main` directly. See `README.md` for details.
