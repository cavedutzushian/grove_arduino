#include <Wire.h>
#include "WireCompat.h"
#include <avr/wdt.h>
#include "Protocol.h"
#include "Actuators.h"
#include "Display.h"
#include "Sensors.h"

void setup() {
  MCUSR = 0;
  wdt_disable();
  beginOutputs();
  Serial.begin(BAUD);
  Wire.begin();
  WireCompat::configure(Wire);
  wdt_enable(WDTO_2S);  // Recover from a stalled I2C library call.
  beginDisplay();
  beginSensors();
  resetOutputs(F("WAITING"));
}

void loop() {
  wdt_reset();
  pollSerial();
}
