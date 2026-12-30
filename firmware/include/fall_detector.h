// Fall-detection rule v3 (CLAUDE.md "Design decisions", rule change of
// 2026-12-29/30). A fall sequence starts in MONITORING when EITHER
//   B: an impact (SVM > IMPACT_THRESHOLD_G) arrives within LOWPOINT_WINDOW_MS
//      of a low point (SVM < LOWPOINT_G), OR
//   C: the trunk turns fast: the smoothed trunk tilt changes by more than
//      RATE_THRESHOLD_DPS (over RATE_SPAN_SAMPLES samples).
// Then: SETTLE for POST_IMPACT_SETTLE_MS -> lying still (SVM near 1 g for
// INACTIVITY_MS, gives up after INACTIVITY_TIMEOUT_MS) -> trunk tilt above
// TILT_THRESHOLD_DEG at the end of the still window -> FALL_DETECTED.
// The output/alarm task (firmware/src/main.cpp outputTask) reacts to the
// state and calls reset() once the alarm ends. Offline copy for tuning:
// tools/simulate_rule.py --rule v3 (keep in sync).
#pragma once

#include <cstdint>

#include "config.h"

enum class SensorState : uint8_t {
  MONITORING,
  SETTLE,
  INACTIVITY_CHECK,
  FALL_DETECTED,
  SENSOR_ERROR,  // set by main.cpp sensor-health check, never by FallDetector
};

const char *sensorStateName(SensorState state);

class FallDetector {
 public:
  // valid: whether this sample's I2C read succeeded (and the sensor is
  // healthy). ax_g/ay_g/az_g: acceleration in g (only meaningful when
  // valid). now_us: micros() at this sample. Call every scheduled tick,
  // even when valid is false, so a gap mid-sequence resets the detector.
  SensorState update(bool valid, float ax_g, float ay_g, float az_g,
                      uint32_t now_us);

  // Called by the output/alarm task once an alarm ends, to return to
  // MONITORING. Only meaningful when the current state is FALL_DETECTED.
  void reset();

 private:
  // Rule C: update the smoothed tilt history; true if the trunk turned
  // faster than RATE_THRESHOLD_DPS over the last RATE_SPAN_SAMPLES samples.
  bool fastTurn(float ax_g, float ay_g, float az_g);

  SensorState state_ = SensorState::MONITORING;
  uint32_t phase_start_us_ = 0;
  uint32_t impact_us_ = 0;  // when the sequence started (for the timeout)
  float svm_min_g_ = 0.0f;
  float svm_max_g_ = 0.0f;

  // Rule B: time of the last sample below LOWPOINT_G (in MONITORING).
  bool have_low_ = false;
  uint32_t last_low_us_ = 0;

  // Rule C: moving average of the last TILT_SMOOTH_SAMPLES accelerations
  // (ring buffer + running sums) and the last RATE_SPAN_SAMPLES + 1 tilts.
  float acc_[TILT_SMOOTH_SAMPLES][3] = {};
  float acc_sum_[3] = {0.0f, 0.0f, 0.0f};
  uint32_t acc_count_ = 0;   // samples stored, up to TILT_SMOOTH_SAMPLES
  uint32_t acc_next_ = 0;    // ring index of the next write
  float tilt_[RATE_SPAN_SAMPLES + 1] = {};
  uint32_t tilt_count_ = 0;  // tilts stored, up to RATE_SPAN_SAMPLES + 1
  uint32_t tilt_next_ = 0;
};
