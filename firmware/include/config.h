// Sampling, sensor-configuration, and fall-rule constants.
// Values below marked "first guess" or "handout example" are starting
// points only; see CLAUDE.md "Named constants" and PROJECT_STATUS.md
// "Threshold register" before trusting them for a report.
#pragma once

#include <cstddef>
#include <cstdint>

// Design choice: 100 Hz target sampling rate (CLAUDE.md "Design decisions").
constexpr uint32_t SAMPLE_PERIOD_MS = 10;

// MPU6050 datasheet: +/-8 g range gives 4096 LSB/g sensitivity.
constexpr float ACCEL_SCALE_LSB_PER_G = 4096.0f;

// ACCEL_CONFIG (0x1C) bits 4:3 = FS_SEL. FS_SEL=2 selects +/-8 g
// (MPU6050 register map datasheet, CLAUDE.md "Sensor config").
constexpr uint8_t ACCEL_CONFIG_FS_SEL_8G = 0x10;

// CONFIG (0x1A) bits 2:0 = DLPF_CFG. DLPF_CFG=3 selects 44 Hz accelerometer
// bandwidth (MPU6050 register map datasheet table 7, CLAUDE.md first
// choice, to confirm with own data).
constexpr uint8_t CONFIG_DLPF_44HZ = 0x03;

// Design choice: buffers ~320 ms of samples at 100 Hz between the sampling
// task and the logging task.
constexpr size_t LOG_QUEUE_LENGTH = 32;

// Fall-detection rule v3 (CLAUDE.md "Design decisions"; team decision
// 2026-12-29 rule B, rule C added 2026-12-30). A sequence starts on
//   B: impact shortly after a low point, OR
//   C: a fast trunk turn,
// then settle -> lying still -> trunk tilt while lying. Thresholds below were
// set from the tuning set (S1 sessions 2-3, S2 session 4, S3 session 5;
// 48 falls, 53 non-falls): tools/loso_thresholds.py ->
// data/processed/2026-12-30_loso-thresholds_S1-S3.txt.

// Handout example: SVM above this is an impact (rule B).
constexpr float IMPACT_THRESHOLD_G = 2.5f;

// Rule B: the impact counts only if SVM fell below LOWPOINT_G within
// LOWPOINT_WINDOW_MS before it (the body briefly unloads while falling).
// 0.54 g = equal-density boundary of normal fits to the pre-impact minimum
// (falls mean 0.44 g, non-falls 0.64 g, trials ending lying, all subjects).
constexpr float LOWPOINT_G = 0.54f;
// Design choice: 1 s covers the whole upright-to-lying turn of a fall
// (0.08-0.97 s in data/processed/2026-12-30_event_features_S1-S3.csv, trans_s).
constexpr uint32_t LOWPOINT_WINDOW_MS = 1000;

// Rule C: the sequence also starts if the trunk tilt changes faster than
// RATE_THRESHOLD_DPS, measured over RATE_SPAN_SAMPLES samples on a tilt
// computed from a TILT_SMOOTH_SAMPLES moving average of the acceleration.
// 125 deg/s = equal-density boundary of lognormal fits to the peak tilt rate
// (falls median 161 deg/s, deliberate lie-down / kneel-lie median 92 deg/s).
constexpr float RATE_THRESHOLD_DPS = 125.0f;
// Design choices: 0.3 s span, 0.2 s smoothing at the 10 ms sample period
// (smoothing removes impact vibration; the span is shorter than a fall).
constexpr uint32_t RATE_SPAN_SAMPLES = 30;
constexpr uint32_t TILT_SMOOTH_SAMPLES = 20;

// First guess: trunk tilt from vertical (0 deg upright, ~90 deg lying
// flat), measured at the end of the lying-still window (not at impact,
// when the trunk is still mid-fall; see 2026-11-17 session 2 diagnostics).
// Must exceed this to confirm a fall.
constexpr float TILT_THRESHOLD_DEG = 60.0f;

// First guess: after impact, ignore motion for this long (bounces,
// rolling onto the floor) before starting the lying-still check. Added
// 2026-11-17: without it the still check was seeded with the impact SVM
// and could never pass.
constexpr uint32_t POST_IMPACT_SETTLE_MS = 1000;

// First guess: SVM must stay within STANDING_SVM_G +/- INACTIVITY_SVM_DEV_G
// for INACTIVITY_MS (running min/max, no variance). If the body moves,
// the still window restarts instead of aborting the detection.
constexpr uint32_t INACTIVITY_MS = 2000;
constexpr float INACTIVITY_SVM_DEV_G = 0.15f;

// Give up (back to MONITORING) if no INACTIVITY_MS still window completes
// within this long after the sequence started. Raised from the 6 s first
// guess to 10 s with rule B (2026-12-29): several S1/S2 falls only lay still
// 6-9 s after impact (docs/diagnosis/2026-12-29_rule-AB-proposal.md).
constexpr uint32_t INACTIVITY_TIMEOUT_MS = 10000;

// Nominal SVM at rest (gravity only, no motion).
constexpr float STANDING_SVM_G = 1.0f;

// Output/alarm (CLAUDE.md "Design decisions": buzzer + LCD "FALL
// DETECTED", cancel button, alarm ends on button press or timeout).

// First guess: how long the alarm sounds before auto-cancelling if the
// button is never pressed.
constexpr uint32_t ALARM_TIMEOUT_S = 30;

// Design choice: how often the output task polls the button and checks
// whether the display needs refreshing.
constexpr uint32_t OUTPUT_POLL_MS = 20;

// First guess: a raw button reading must stay stable for this long to
// count as a real press, not switch bounce.
constexpr uint32_t BUTTON_DEBOUNCE_MS = 30;

// Design choice: refresh the idle status line at most this often, so the
// display isn't rewritten every 10 ms sample (CLAUDE.md: "refreshes only
// on state changes and about once per second").
constexpr uint32_t DISPLAY_REFRESH_MS = 1000;

// Buzzer PWM (works for both active and passive buzzers: a passive
// buzzer sounds the tone itself, an active buzzer just gets switched at
// this rate). 2 kHz is an audible first guess, not measured against the
// actual buzzer yet.
constexpr uint8_t BUZZER_PWM_CHANNEL = 0;
constexpr uint32_t BUZZER_PWM_FREQ_HZ = 2000;
constexpr uint8_t BUZZER_PWM_RESOLUTION_BITS = 8;
constexpr uint32_t BUZZER_PWM_DUTY = 128; // ~50% of 2^8, first guess

// On-board session log for untethered trials (firmware/src/session_log.cpp,
// diagnosis doc 2026-11-17 section 6 D). Logging only: the fall rule and
// the alarm are unchanged.

// Design choice: 60 min at 100 Hz. 16 bytes per sample = 5.76 MB of the
// 8 MB PSRAM; one full buffer also fits the 7.2 MB LittleFS partition
// (large_spiffs_16MB.csv). Recording stops (and auto-saves) when full.
constexpr uint32_t SESSION_LOG_MAX_SAMPLES = 360000;

// Design choice: holding the button this long (when no alarm is active)
// saves the PSRAM buffer to flash. A shorter press writes a trial marker.
constexpr uint32_t BUTTON_LONG_PRESS_MS = 3000;

// Design choice: confirmation beeps for marker / save (not the alarm).
constexpr uint32_t FEEDBACK_BEEP_MS = 80;
constexpr uint32_t SAVE_START_BEEP_MS = 400;

// Design choice: Serial speed. Dumping a full 60-min log (~18 MB of CSV
// text) takes about 3.5 min at 921600 baud versus about 26 min at 115200.
// Must match monitor_speed in platformio.ini and BAUD in tools/*.py.
constexpr uint32_t SERIAL_BAUD = 921600;

// Sensor health (CLAUDE.md "Sensor health"). samplingTask declares a
// sensor fault (state SENSOR_ERROR) when there has been no valid sample
// for SENSOR_STALE_MS (I2C failure / timeout / wire pulled), or
// SENSOR_IDENTICAL_SAMPLES consecutive samples are bit-identical (stuck
// sensor or bus reading a constant). While faulted it re-initialises the
// sensor every SENSOR_REINIT_MS (re-checks WHO_AM_I) and recovers after
// SENSOR_RECOVER_SAMPLES consecutive good samples. outputTask shows
// "SENSOR ERROR" and beeps twice every SENSOR_ERROR_BEEP_PERIOD_MS.

// First guess: 3 missed samples at 100 Hz. A single failed read (seen once
// in S3 session 5 block 2) does not raise a fault.
constexpr uint32_t SENSOR_STALE_MS = 30;
// First guess, checked against data: the longest run of identical
// consecutive samples in every raw log in data/raw/ is 2 (2026-12-30 check).
constexpr uint32_t SENSOR_IDENTICAL_SAMPLES = 50;
// First guess: 1 s of good samples before leaving SENSOR_ERROR.
constexpr uint32_t SENSOR_RECOVER_SAMPLES = 100;
// Design choice (CLAUDE.md): re-initialise every 1 s while faulted.
constexpr uint32_t SENSOR_REINIT_MS = 1000;
// Design choice (CLAUDE.md): two beeps every 5 s while faulted.
constexpr uint32_t SENSOR_ERROR_BEEP_PERIOD_MS = 5000;
constexpr uint32_t SENSOR_ERROR_BEEPS = 2;
// First guess: I2C transaction timeout, so a pulled wire cannot stall the
// 10 ms sampling task for the core default (50 ms). A normal 6-byte read
// takes well under 1 ms.
constexpr uint16_t I2C_TIMEOUT_MS = 5;
