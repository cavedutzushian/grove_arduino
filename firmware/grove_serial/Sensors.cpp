#include "Sensors.h"
#include "Protocol.h"
#include <Wire.h>
#include "WireCompat.h"
#include "GroveDHT.h"
#include <Seeed_BMP280.h>
#include <LIS3DHTR.h>

static DHT dht(DHT_PIN, DHT11);
static BMP280 bmp;
static LIS3DHTR<TwoWire> lis;
static bool bmpOK, accOK;

static bool present(uint8_t addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission()==0;
}

void beginSensors() {
  pinMode(BUTTON_PIN,INPUT);
  dht.begin();
  bmpOK=present(BMP280_ADDRESS) && bmp.init();
  if (present(0x19)) {
    lis.begin(Wire,0x19);
    delay(100);
    accOK=lis.isConnection();
    if (accOK) lis.setOutputDataRate(LIS3DHTR_DATARATE_50HZ);
  }
}

void readSensor(Device dev, uint16_t id, const char* name) {
  float a=0,b=0,c=0;
  if ((dev==BMP_DEV && !bmpOK) || (dev==ACC_DEV && !accOK))
    return errorReply(id,F("SENSOR_INIT_FAIL"));
  WireCompat::clear(Wire);
  switch (dev) {
    case DHT_DEV:
      // Adafruit DHT 1.4.7 reuses the same validated frame for both fields.
      if (!dht.read()) return errorReply(id,F("SENSOR_READ_FAIL"));
      a=dht.readTemperature(); b=dht.readHumidity(); break;
    case BMP_DEV:
      if (!present(BMP280_ADDRESS)) return errorReply(id,F("SENSOR_READ_FAIL"));
      a=bmp.getPressure();
      if (a<30000 || a>110000) return errorReply(id,F("SENSOR_READ_FAIL"));
      b=bmp.calcAltitude(a); break;
    case ACC_DEV:
      if (!present(0x19)) return errorReply(id,F("SENSOR_READ_FAIL"));
      lis.getAcceleration(&a,&b,&c); break;
    case ADC_DEV:
      a=analogRead(6); b=analogRead(2); c=analogRead(0); break;
    case BTN_DEV: a=digitalRead(BUTTON_PIN); break;
    default: return errorReply(id,F("UNKNOWN_DEVICE"));
  }
  if (!isfinite(a) || !isfinite(b) || !isfinite(c) || WireCompat::timedOut(Wire))
    return errorReply(id,F("SENSOR_READ_FAIL"));
  prefix(F("DATA"),id,name);
  uint8_t digits=(dev==ADC_DEV || dev==BTN_DEV) ? 0 : (dev==ACC_DEV ? 4 : 2);
  Serial.print(a,digits);
  if (dev!=BTN_DEV) { Serial.write(','); Serial.print(b,digits); }
  if (dev==ADC_DEV || dev==ACC_DEV) { Serial.write(','); Serial.print(c,digits); }
  Serial.write(10);
}
