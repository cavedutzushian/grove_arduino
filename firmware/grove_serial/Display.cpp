#include "Display.h"
#include "Actuators.h"
#include <U8x8lib.h>

static U8X8_SSD1306_128X64_ALT0_HW_I2C screen(U8X8_PIN_NONE);
static char text[136];  // 128 glyphs, seven line breaks and NUL.

void beginDisplay() {
  screen.begin();
  screen.setFlipMode(1);
  screen.setFont(u8x8_font_chroma48medium8_r);
}

void systemScreen(Flash status) {
  if (text[0]) return;
  screen.clear();
  screen.setCursor(0,0); screen.print(F("Grove Beginner"));
  screen.setCursor(0,1); screen.print(F("Protocol v1.0"));
  screen.setCursor(0,3); screen.print(status);
  screen.setCursor(0,5); screen.print(F("LED:")); screen.print(ledOn ? F("ON") : F("OFF"));
  screen.setCursor(0,6); screen.print(F("Buzzer:")); screen.print(frequency); screen.print(F("Hz"));
  screen.setCursor(0,7); screen.print(F("Baud:115200"));
}

// Decode in place. Wrap only before the next printable character.
Flash setScreen(char* encoded) {
  char* out=encoded;
  uint8_t x=0, y=0;
  for (char* p=encoded; *p; ++p) {
    char c=*p;
    if (c=='\\') {
      c=*++p;
      if (c=='n') c='\n';
      else if (c!='\\') return F("INVALID_CHARACTER");
    } else if (c<32 || c>126) return F("INVALID_CHARACTER");
    if (c=='\n') { x=0; ++y; }
    else { if (x==16) { x=0; ++y; } ++x; }
    if (y>=8 || out-encoded>=135) return F("DISPLAY_OVERFLOW");
    *out++=c;
  }
  *out=0;
  if (!strcmp(text,encoded)) return nullptr;
  strcpy(text,encoded);
  if (!text[0]) { systemScreen(F("CONNECTED")); return nullptr; }
  screen.clear();
  x=y=0;
  for (char* p=text; *p; ++p) {
    if (*p=='\n') { x=0; ++y; continue; }
    if (x==16) { x=0; ++y; }
    screen.drawGlyph(x++,y,*p);
  }
  return nullptr;
}

void clearCustom() { text[0]=0; }

void printScreen() {
  for (char* p=text; *p; ++p) {
    if (*p=='\n') Serial.print(F("\\n"));
    else { if (*p=='\\') Serial.write('\\'); Serial.write(*p); }
  }
}
