// On-board session log for untethered trials (power bank, no laptop).
//
// While running, every logged sample is appended to a buffer in PSRAM
// (fast, never touches flash, so sampling is not disturbed). PSRAM is lost
// on power-off or reset, so at the end of a session the wearer holds the
// cancel button for BUTTON_LONG_PRESS_MS: the buffer is then written to a
// file in the flash file system (LittleFS), which survives power-off.
// Later, with the laptop connected, tools/dump_flash_logs.py sends 'D' over
// Serial and receives every saved file as normal CSV log lines
// (CLAUDE.md code rule 5 format), byte-exact into data/raw/.
//
// Serial commands (one character): 'L' list files, 'D' dump all files,
// 'E' erase all files.
#pragma once

#include <cstdint>

#include "fall_detector.h"

// One logged sample. Acceleration is stored as the raw sensor value
// (LSB at +/-8 g, 4096 LSB/g), so the dump prints exactly the same numbers
// the live Serial log would.
struct __attribute__((packed)) LogRecord {
  uint32_t counter;
  uint32_t micros;
  int16_t ax_raw;
  int16_t ay_raw;
  int16_t az_raw;
  uint8_t state;  // SensorState
  uint8_t flags;  // LOG_FLAG_* bits
};
static_assert(sizeof(LogRecord) == 16, "LogRecord must stay 16 bytes");

constexpr uint8_t LOG_FLAG_VALID = 0x01;   // I2C read succeeded
constexpr uint8_t LOG_FLAG_MARKER = 0x02;  // short button press (trial marker)

// header: the "# ..." log header line (without newline), stored at the top
// of every saved file. Returns false if PSRAM or the file system failed;
// the device still runs, only on-board logging is off.
bool sessionLogBegin(const char *header);

// Append one sample (called from the logging task only).
void sessionLogAppend(uint32_t counter, uint32_t micros, bool valid, float ax_g,
                      float ay_g, float az_g, SensorState state, bool marker);

// Write the PSRAM buffer to a new flash file and empty the buffer.
// Slow (seconds); called from the logging task only. Returns true on success.
bool sessionLogSave();

// True once the buffer is full (it then stops recording until saved).
bool sessionLogFull();

// Handle one pending Serial command, if any (logging task only).
void sessionLogHandleSerial();
