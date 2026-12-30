#include "session_log.h"

#include <Arduino.h>
#include <LittleFS.h>
#include <math.h>

#include "config.h"

namespace {

LogRecord *g_buf = nullptr;  // in PSRAM
uint32_t g_count = 0;
bool g_ready = false;
char g_header[256] = "";

// Next free file name: /log_1.bin, /log_2.bin, ...
String nextFileName() {
  for (int k = 1; k < 1000; k++) {
    String name = "/log_" + String(k) + ".bin";
    if (!LittleFS.exists(name)) return name;
  }
  return "";
}

void listFiles() {
  File root = LittleFS.open("/");
  int n = 0;
  for (File f = root.openNextFile(); f; f = root.openNextFile()) {
    const uint32_t records = (f.size() > 0) ? f.size() / sizeof(LogRecord) : 0;
    Serial.printf("# stored %s %u bytes (~%u samples)\n", f.name(),
                  (unsigned)f.size(), (unsigned)records);
    n++;
  }
  Serial.printf("# stored files: %d, free %u bytes. Commands: L list, D dump, E erase\n",
                n, (unsigned)(LittleFS.totalBytes() - LittleFS.usedBytes()));
}

void printRecord(const LogRecord &r) {
  if (r.flags & LOG_FLAG_MARKER) {
    Serial.printf("# MARK counter=%lu\n", (unsigned long)r.counter);
  }
  const char *state = sensorStateName(static_cast<SensorState>(r.state));
  if (r.flags & LOG_FLAG_VALID) {
    // Same format and rounding as the live log in main.cpp logTask.
    Serial.printf("%lu,%lu,%.4f,%.4f,%.4f,%s\n", (unsigned long)r.counter,
                  (unsigned long)r.micros, r.ax_raw / ACCEL_SCALE_LSB_PER_G,
                  r.ay_raw / ACCEL_SCALE_LSB_PER_G,
                  r.az_raw / ACCEL_SCALE_LSB_PER_G, state);
  } else {
    Serial.printf("%lu,%lu,,,,%s\n", (unsigned long)r.counter,
                  (unsigned long)r.micros, state);
  }
}

// File layout: one text header line ending in '\n', then LogRecords.
void dumpFile(const char *path) {
  File f = LittleFS.open(path, "r");
  if (!f) return;
  const String header = f.readStringUntil('\n');
  Serial.printf("# FILE %s\n", path);
  Serial.println(header);
  Serial.println("# source=on-board session log (PSRAM, saved to flash), dumped over Serial");
  Serial.println("counter,micros,ax,ay,az,state");
  LogRecord r;
  uint32_t n = 0;
  while (f.read(reinterpret_cast<uint8_t *>(&r), sizeof(r)) == sizeof(r)) {
    printRecord(r);
    n++;
  }
  f.close();
  Serial.printf("# END FILE %s records=%lu\n", path, (unsigned long)n);
}

void dumpAll() {
  File root = LittleFS.open("/");
  // Collect names first: opening other files while iterating is not safe.
  String names[64];
  int n = 0;
  for (File f = root.openNextFile(); f && n < 64; f = root.openNextFile()) {
    names[n++] = String("/") + f.name();
  }
  for (int i = 0; i < n; i++) dumpFile(names[i].c_str());
  Serial.printf("# DUMP DONE files=%d\n", n);
}

void eraseAll() {
  File root = LittleFS.open("/");
  String names[64];
  int n = 0;
  for (File f = root.openNextFile(); f && n < 64; f = root.openNextFile()) {
    names[n++] = String("/") + f.name();
  }
  for (int i = 0; i < n; i++) LittleFS.remove(names[i]);
  Serial.printf("# ERASED files=%d\n", n);
}

}  // namespace

bool sessionLogBegin(const char *header) {
  strncpy(g_header, header, sizeof(g_header) - 1);
  g_buf = static_cast<LogRecord *>(
      ps_malloc(SESSION_LOG_MAX_SAMPLES * sizeof(LogRecord)));
  if (g_buf == nullptr) {
    Serial.printf("# WARNING: PSRAM buffer allocation failed (PSRAM size %u, free %u), "
                  "on-board log off\n", (unsigned)ESP.getPsramSize(), (unsigned)ESP.getFreePsram());
    return false;
  }
  if (!LittleFS.begin(true)) {  // format on first use
    Serial.println("# WARNING: LittleFS mount failed, on-board log off");
    return false;
  }
  g_ready = true;
  listFiles();
  return true;
}

void sessionLogAppend(uint32_t counter, uint32_t micros, bool valid, float ax_g,
                      float ay_g, float az_g, SensorState state, bool marker) {
  if (!g_ready || g_count >= SESSION_LOG_MAX_SAMPLES) return;
  LogRecord &r = g_buf[g_count++];
  r.counter = counter;
  r.micros = micros;
  // ax_g = raw / 4096 exactly, so rounding back recovers the raw value.
  r.ax_raw = valid ? (int16_t)lroundf(ax_g * ACCEL_SCALE_LSB_PER_G) : 0;
  r.ay_raw = valid ? (int16_t)lroundf(ay_g * ACCEL_SCALE_LSB_PER_G) : 0;
  r.az_raw = valid ? (int16_t)lroundf(az_g * ACCEL_SCALE_LSB_PER_G) : 0;
  r.state = static_cast<uint8_t>(state);
  r.flags = (valid ? LOG_FLAG_VALID : 0) | (marker ? LOG_FLAG_MARKER : 0);
}

bool sessionLogFull() { return g_ready && g_count >= SESSION_LOG_MAX_SAMPLES; }

bool sessionLogSave() {
  if (!g_ready || g_count == 0) return false;
  const String name = nextFileName();
  if (name.length() == 0) return false;
  File f = LittleFS.open(name, "w");
  if (!f) return false;
  f.print(g_header);
  f.print('\n');
  const size_t bytes = g_count * sizeof(LogRecord);
  const size_t written = f.write(reinterpret_cast<const uint8_t *>(g_buf), bytes);
  f.close();
  Serial.printf("# SAVED %s samples=%lu ok=%d\n", name.c_str(),
                (unsigned long)g_count, written == bytes);
  if (written != bytes) return false;
  g_count = 0;
  return true;
}

void sessionLogHandleSerial() {
  if (!g_ready || Serial.available() <= 0) return;
  const int c = Serial.read();
  if (c == 'L') listFiles();
  if (c == 'D') dumpAll();
  if (c == 'E') eraseAll();
}
