#include "fall_detector.h"

#include <math.h>

#include "config.h"

namespace {

constexpr float RAD_TO_DEG = 57.29577951308232f;

// a_v (the body's vertical axis component) is -ax for the current waist
// mounting. Source: data/raw/2026-11-17_onbody-pilot/
// 2026-11-17_standing-still_axis-check.log (wearer standing still, 14.76 s):
// mean ax = -0.936 g, ay = 0.044 g, az = 0.258 g, so gravity lies along -ax
// (15.6 deg off). Negated so that upright standing gives tilt near 0 deg.
// Re-check this if the band's mounting orientation changes.
float verticalComponentG(float ax_g, float ay_g, float az_g) {
  (void)ay_g;
  (void)az_g;
  return -ax_g;
}

// Trunk tilt from vertical in degrees (0 = upright, 90 = lying flat).
float tiltDeg(float ax_g, float ay_g, float az_g, float norm_g) {
  float ratio = verticalComponentG(ax_g, ay_g, az_g) / norm_g;
  if (ratio > 1.0f) ratio = 1.0f;
  if (ratio < -1.0f) ratio = -1.0f;
  return acosf(ratio) * RAD_TO_DEG;
}

// Elapsed milliseconds; unsigned subtraction survives the micros() wrap
// (CLAUDE.md code rule 6).
uint32_t elapsedMs(uint32_t now_us, uint32_t since_us) {
  return (now_us - since_us) / 1000;
}

}  // namespace

const char *sensorStateName(SensorState state) {
  switch (state) {
    case SensorState::MONITORING:
      return "MONITORING";
    case SensorState::SETTLE:
      return "SETTLE";
    case SensorState::INACTIVITY_CHECK:
      return "INACTIVITY_CHECK";
    case SensorState::FALL_DETECTED:
      return "FALL_DETECTED";
    case SensorState::SENSOR_ERROR:
      return "SENSOR_ERROR";
  }
  return "UNKNOWN";
}

bool FallDetector::fastTurn(float ax_g, float ay_g, float az_g) {
  // Moving average of the acceleration, so the tilt follows the trunk
  // turning rather than impact vibration.
  if (acc_count_ == TILT_SMOOTH_SAMPLES) {
    for (int i = 0; i < 3; i++) acc_sum_[i] -= acc_[acc_next_][i];
  } else {
    acc_count_++;
  }
  acc_[acc_next_][0] = ax_g;
  acc_[acc_next_][1] = ay_g;
  acc_[acc_next_][2] = az_g;
  for (int i = 0; i < 3; i++) acc_sum_[i] += acc_[acc_next_][i];
  acc_next_ = (acc_next_ + 1) % TILT_SMOOTH_SAMPLES;

  const float mx = acc_sum_[0] / acc_count_;
  const float my = acc_sum_[1] / acc_count_;
  const float mz = acc_sum_[2] / acc_count_;
  const float norm = sqrtf(mx * mx + my * my + mz * mz);
  if (norm <= 0.0f) return false;

  // Tilt history: the oldest entry is RATE_SPAN_SAMPLES samples ago.
  tilt_[tilt_next_] = tiltDeg(mx, my, mz, norm);
  const float newest = tilt_[tilt_next_];
  tilt_next_ = (tilt_next_ + 1) % (RATE_SPAN_SAMPLES + 1);
  if (tilt_count_ < RATE_SPAN_SAMPLES + 1) tilt_count_++;
  if (tilt_count_ < RATE_SPAN_SAMPLES + 1) return false;
  const float oldest = tilt_[tilt_next_];  // next write slot = oldest value

  const float span_s = RATE_SPAN_SAMPLES * SAMPLE_PERIOD_MS / 1000.0f;
  const float rate_dps = fabsf(newest - oldest) / span_s;
  return rate_dps > RATE_THRESHOLD_DPS;
}

SensorState FallDetector::update(bool valid, float ax_g, float ay_g,
                                   float az_g, uint32_t now_us) {
  if (!valid) {
    // A gap mid-sequence means we cannot trust whatever happened during
    // it: drop any in-progress detection back to MONITORING.
    if (state_ == SensorState::SETTLE ||
        state_ == SensorState::INACTIVITY_CHECK) {
      state_ = SensorState::MONITORING;
    }
    return state_;
  }

  const float svm = sqrtf(ax_g * ax_g + ay_g * ay_g + az_g * az_g);
  // Rule C history is updated on every valid sample, in every state.
  const bool fast = fastTurn(ax_g, ay_g, az_g);

  switch (state_) {
    case SensorState::MONITORING: {
      // Rule B: impact shortly after a low point.
      const bool impactAfterLow =
          svm > IMPACT_THRESHOLD_G && have_low_ &&
          elapsedMs(now_us, last_low_us_) <= LOWPOINT_WINDOW_MS;
      if (svm < LOWPOINT_G) {
        have_low_ = true;
        last_low_us_ = now_us;
      }
      if (impactAfterLow || fast) {
        state_ = SensorState::SETTLE;
        phase_start_us_ = now_us;
        impact_us_ = now_us;
      }
      break;
    }

    case SensorState::SETTLE:
      // Ignore bounces and rolling right after the event. Seeding the
      // still check with an impact sample would make it fail at once.
      if (elapsedMs(now_us, phase_start_us_) >= POST_IMPACT_SETTLE_MS) {
        state_ = SensorState::INACTIVITY_CHECK;
        phase_start_us_ = now_us;  // start of the current still window
        svm_min_g_ = svm;
        svm_max_g_ = svm;
      }
      break;

    case SensorState::INACTIVITY_CHECK: {
      if (svm < svm_min_g_) svm_min_g_ = svm;
      if (svm > svm_max_g_) svm_max_g_ = svm;
      const bool moved =
          (svm_max_g_ - STANDING_SVM_G > INACTIVITY_SVM_DEV_G) ||
          (STANDING_SVM_G - svm_min_g_ > INACTIVITY_SVM_DEV_G);
      if (moved) {
        // Restart the still window rather than abort (e.g. rolling over
        // once after landing still counts).
        phase_start_us_ = now_us;
        svm_min_g_ = svm;
        svm_max_g_ = svm;
      } else if (elapsedMs(now_us, phase_start_us_) >= INACTIVITY_MS) {
        // Still for INACTIVITY_MS: check the lying posture. svm is within
        // STANDING_SVM_G +/- INACTIVITY_SVM_DEV_G here, so it is > 0.
        state_ = (tiltDeg(ax_g, ay_g, az_g, svm) > TILT_THRESHOLD_DEG)
                     ? SensorState::FALL_DETECTED
                     : SensorState::MONITORING;  // still but upright
        break;
      }
      if (elapsedMs(now_us, impact_us_) > INACTIVITY_TIMEOUT_MS) {
        state_ = SensorState::MONITORING;  // never lay still: not a fall
      }
      break;
    }

    case SensorState::FALL_DETECTED:
      // Held here until the output/alarm task calls reset().
      break;

    case SensorState::SENSOR_ERROR:
      // Not used by the detector (main.cpp reports sensor faults).
      state_ = SensorState::MONITORING;
      break;
  }

  return state_;
}

void FallDetector::reset() { state_ = SensorState::MONITORING; }
