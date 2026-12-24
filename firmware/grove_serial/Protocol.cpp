#include "Protocol.h"
#include "Sensors.h"
#include "Actuators.h"
#include "Display.h"

static bool connected=false;
static unsigned long lastRx=0;
static char buffer[RX_SIZE];
static size_t used=0;
static bool overflow=false;

void prefix(Flash kind, uint16_t id, const char* name) {
  Serial.print(kind); Serial.write(','); Serial.print(id);
  Serial.write(','); Serial.print(name); Serial.write(',');
}

void errorReply(uint16_t id, Flash reason) {
  Serial.print(F("ERR,")); Serial.print(id); Serial.write(',');
  Serial.print(reason); Serial.write('\n');
}

#define MATCH(str,lit) (strcmp_P(str,PSTR(lit))==0)
static Device lookup(const char* s) {
  if (MATCH(s,"LED")) return LED_DEV;
  if (MATCH(s,"BUZZER")) return BUZZER_DEV;
  if (MATCH(s,"OLED")) return OLED_DEV;
  if (MATCH(s,"DHT")) return DHT_DEV;
  if (MATCH(s,"BMP")) return BMP_DEV;
  if (MATCH(s,"ADC")) return ADC_DEV;
  if (MATCH(s,"BTN")) return BTN_DEV;
  if (MATCH(s,"ACC")) return ACC_DEV;
  return UNKNOWN;
}

static void processLine(char* line) {
  char* kind=strsep(&line,",");
  char* token=strsep(&line,",");
  char* name=strsep(&line,",");
  if (!token || !*token || !name) return errorReply(0,F("INVALID_FORMAT"));
  uint32_t id=0;
  while (*token) {
    if (*token<'0' || *token>'9') return errorReply(0,F("INVALID_FORMAT"));
    id=id*10+(*token++-'0');
    if (id>65535) return errorReply(0,F("INVALID_FORMAT"));
  }
  if (!id) return errorReply(0,F("INVALID_FORMAT"));
  if (MATCH(kind,"SYS")) {
    if (line) return errorReply(id,F("INVALID_FORMAT"));
    if (MATCH(name,"HELLO")) {
      bool fresh=!connected;
      connected=true;
      lastRx=millis();
      if (fresh) clearOutputs();
      prefix(F("SYS"),id,name);
      Serial.print(F("GROVE_BEGINNER,1.0"));
      if (fresh) Serial.print(F(",NEW"));
      Serial.write('\n');
      if (fresh) {
        Serial.flush();  // Finish transmitting HELLO before I2C rendering.
        systemScreen(F("ONLINE"));
      }
      return;
    } else if (MATCH(name,"DISCONNECT")) {
      connected=false;
      resetOutputs(F("OFFLINE"));
      Serial.print(F("SYS,")); Serial.print(id); Serial.print(F(",BYE"));
    } else return errorReply(id,F("UNKNOWN_COMMAND"));
    Serial.write('\n');
    return;
  }
  if (!connected) return errorReply(id,F("NOT_CONNECTED"));
  Device dev=lookup(name);
  if (dev==UNKNOWN) return errorReply(id,F("UNKNOWN_DEVICE"));
  if (MATCH(kind,"SET")) {
    if (!line || dev>OLED_DEV) return errorReply(id,F("INVALID_FORMAT"));
    Flash reason=setOutput(dev,line);
    if (reason) return errorReply(id,reason);
    lastRx=millis();
    prefix(F("ACK"),id,name);
  } else if (MATCH(kind,"GET")) {
    if (line) return errorReply(id,F("INVALID_FORMAT"));
    lastRx=millis();
    if (dev>OLED_DEV) return readSensor(dev,id,name);
    prefix(F("DATA"),id,name);
  } else return errorReply(id,F("UNKNOWN_COMMAND"));
  printOutput(dev);
  Serial.write('\n');
}

void pollSerial() {
  if (connected && millis()-lastRx>=COMM_TIMEOUT_MS) {
    connected=false;
    resetOutputs(F("OFFLINE"));
  }
  if (!Serial.available()) return;
  char c=Serial.read();
  if (c=='\n') {
    if (used && buffer[used-1]=='\r') --used;
    buffer[used]=0;
    if (overflow) errorReply(0,F("BUFFER_OVERFLOW"));
    else if (used) processLine(buffer);
    used=0;
    overflow=false;
  } else if (!c || used>=RX_SIZE-1) overflow=true;
  else buffer[used++]=c;
}
