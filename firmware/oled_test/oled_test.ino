// Standalone Grove OLED test. Serial Monitor: 115200 baud, any line ending.
// 1/2/3 select and hold, A cycles, P pauses, R repeats, G toggles text API.
#include <Wire.h>
#include <U8x8lib.h>

static U8X8_SSD1306_128X64_ALT0_HW_I2C alt0(U8X8_PIN_NONE);
static U8X8_SSD1306_128X64_NONAME_HW_I2C noname(U8X8_PIN_NONE);
static U8X8_SSD1306_128X32_UNIVISION_HW_I2C univision(U8X8_PIN_NONE);
static U8X8* display = nullptr;
static uint8_t mode = 1, row = 0, rows = 8;
static bool cycling = true, paused = false, glyphs = false;
static unsigned long lastDraw = 0;

static void help() {
  Serial.println(F("1 ALT0 128x64 | 2 NONAME 128x64 | 3 UNIVISION 128x32"));
  Serial.println(F("1/2/3 run once and hold | A auto | R replay | P pause/resume"));
  Serial.println(F("G switch print/drawGlyph and replay | ? help"));
}

static void drawNext() {
  // 16 columns, indexed from zero. Both ends identify the row.
  char line[] = "1:0|ABCDEFGHI|0#";
  line[0] = '0' + mode;
  line[2] = line[14] = '0' + row;
  if (row % 2) {
    for (uint8_t i = 4; i < 13; ++i) line[i] = '1' + i - 4;
  }
  if (glyphs) {
    for (uint8_t x = 0; x < 16; ++x) display->drawGlyph(x, row, line[x]);
  } else {
    display->setCursor(0, row);
    display->print(line);
  }
  Serial.println(line);
  ++row;
  lastDraw = millis();
  if (row == rows) {
    if (cycling) Serial.println(F("Complete. Next test in 6 seconds."));
    else Serial.println(F("Complete. Holding. Press R to replay."));
  }
}

static void startTest(uint8_t test) {
  if (display) display->clear();
  mode = test;
  row = 0;
  rows = mode == 3 ? 4 : 8;
  paused = false;
  Serial.print(F("Test "));
  Serial.print(mode);
  switch (mode) {
    case 1: display = &alt0; Serial.print(F(" ALT0 128x64")); break;
    case 2: display = &noname; Serial.print(F(" NONAME 128x64")); break;
    case 3: display = &univision; Serial.print(F(" UNIVISION 128x32")); break;
  }
  Serial.println(glyphs ? F(" drawGlyph") : F(" print"));
  display->begin();
  display->setFlipMode(1);
  display->setFont(u8x8_font_chroma48medium8_r);
  display->clear();
  drawNext();
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  help();
  Wire.beginTransmission(0x3C);
  if (Wire.endTransmission() != 0) {
    Serial.println(F("Warning: no I2C response at 0x3C. Check the OLED."));
  }
  startTest(1);
}

void loop() {
  if (Serial.available()) {
    char c = Serial.read();
    if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
    if (c >= '1' && c <= '3') {
      cycling = false;
      startTest(c - '0');
    } else if (c == 'A') {
      cycling = true;
      startTest(1);
    } else if (c == 'P') {
      paused = !paused;
      lastDraw = millis();
      Serial.println(paused ? F("Paused") : F("Resumed"));
    } else if (c == 'R' || c == 'G') {
      if (c == 'G') glyphs = !glyphs;
      startTest(mode);
    } else if (c == '?') help();
  }
  if (paused) return;
  unsigned long elapsed = millis() - lastDraw;
  if (row < rows) {
    if (elapsed >= 1000UL) drawNext();
  } else if (cycling && elapsed >= 6000UL) {
    startTest(mode == 3 ? 1 : mode + 1);
  }
}
