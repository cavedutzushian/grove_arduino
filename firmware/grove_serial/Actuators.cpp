#include "Actuators.h"
#include "Display.h"

bool ledOn=false;
uint16_t frequency=0;

void beginOutputs() {
  pinMode(LED_PIN,OUTPUT);
  pinMode(BUZZER_PIN,OUTPUT);
  digitalWrite(LED_PIN,LOW);
  digitalWrite(BUZZER_PIN,LOW);
}

void clearOutputs() {
  ledOn=false;
  frequency=0;
  digitalWrite(LED_PIN,LOW);
  noTone(BUZZER_PIN);
  clearCustom();
}

void resetOutputs(Flash status) {
  clearOutputs();
  systemScreen(status);
}

Flash setOutput(Device dev, char* value) {
  if (dev==OLED_DEV) return setScreen(value);
  if (!*value) return F("INVALID_VALUE");
  uint32_t n=0;
  for (; *value; ++value) {
    if (*value<'0' || *value>'9') return F("INVALID_VALUE");
    n=n*10+(*value-'0');
    if (n>5000) return F("OUT_OF_RANGE");
  }
  if (dev==LED_DEV) {
    if (n>1) return F("OUT_OF_RANGE");
    if (n==ledOn) return nullptr;
    ledOn=n;
    digitalWrite(LED_PIN,ledOn);
  } else {
    if (n && n<100) return F("OUT_OF_RANGE");
    if (frequency==n) return nullptr;
    frequency=n;
    if (n) tone(BUZZER_PIN,frequency);
    else noTone(BUZZER_PIN);
  }
  systemScreen(F("ONLINE"));
  return nullptr;
}

void printOutput(Device dev) {
  if (dev==LED_DEV) Serial.print(int(ledOn));
  else if (dev==BUZZER_DEV) Serial.print(frequency);
  else printScreen();
}
