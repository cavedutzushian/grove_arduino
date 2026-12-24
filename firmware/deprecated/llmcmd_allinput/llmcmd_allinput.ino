#include <Arduino.h>
#include <U8x8lib.h>
U8X8_SSD1306_128X64_ALT0_HW_I2C u8x8(/* reset=*/ U8X8_PIN_NONE);

// temp, humi
#include "DHT.h"
DHT dht11_p3(3, DHT11);

// pressure, altitude
#include "Seeed_BMP280.h"
#include <Wire.h>
BMP280 bmp280;

// LIS 3-axis accelerometer
#include "LIS3DHTR.h"
LIS3DHTR<TwoWire> LIS;
#define WIRE Wire

const int ledPin = 4; 
String receivedBuffer = ""; // 指令緩衝區

// arduino switch 僅限 int，要用 enum 整理選項
// 每個 enum 會把名稱跟不重複的 int 整數綁定
enum CmdEnum {
  CMD_INVALID,
  LED_ON, LED_OFF, READ_ROTARY, READ_ENV,
  READ_BTN, READ_SOUND, READ_LIS
};
struct CmdPair {
	CmdEnum cmdEnum;
  String cmdStr;
};
// 定義指令 pair array，以及程式中、判斷用的 enum
CmdPair cmdPairs[7] = {
  {LED_ON, "LED_ON"}, {LED_OFF, "LED_OFF"}, {READ_ROTARY, "READ_ROTARY"}, {READ_ENV, "READ_ENV"},
  {READ_BTN, "READ_BTN"}, {READ_SOUND, "READ_SOUND"}, {READ_LIS, "READ_LIS"}
};
CmdEnum cmdEnum = CMD_INVALID;

// 把讀取到的數值，以字串形式紀錄，
// 通過 struct 做整理、統一存到2個變數，避免散亂
struct LisVal { String x, y, z; };
struct EnvVal { String light, temp, humi, pres, alti; };
struct IndieVal
{
  String rotary, btn, sound;
  LisVal lis;
};
EnvVal envVal;
IndieVal indieVal;

void setup() {
  // OLED 螢幕初始化
  u8x8.begin();
  u8x8.setFlipMode(1);
  u8x8.setFont(u8x8_font_chroma48medium8_r);
  // 開啟序列埠，波特率需與 Python 配置嚴格一致 [5, 18]
  Serial.begin(9600);
  pinMode(ledPin, OUTPUT);
  // 設定讀取超時為 100ms [17]
  Serial.setTimeout(100);
  // show on screen
  u8x8.clear();
  u8x8.setCursor(0, 0);
  u8x8.print("SYSTEM_READY");
  
  // temp, humi
  dht11_p3.begin();
  // pressure, altitude
  bmp280.init();
  // lis
  LIS.begin(WIRE, 0x19);
  delay(100);
  LIS.setOutputDataRate(LIS3DHTR_DATARATE_50HZ);
}

void loop() {
  // 非阻塞讀取機制，逐字接收、遇到換行就處理
  if (Serial.available() > 0) {
    char incomingChar = (char)Serial.read();
    
    if (incomingChar == '\n') {
      processCommand(receivedBuffer);
      receivedBuffer = ""; // 清空緩衝區以便下一次接收
    } else {
      receivedBuffer += incomingChar;
    }
  }
}

// 更新 switch case 用的 enum
void updateCmdEnum(String cmd)
{
  cmdEnum = CMD_INVALID;
  for (int i = 0; i < 7; ++i)
  {
    if (cmd == cmdPairs[i].cmdStr)
    {
      cmdEnum = cmdPairs[i].cmdEnum;
      break;
    }
  }
}

// 清空OLED螢幕，並在第一行顯示指令，無效顯示 "Not valid"
void printCommandOled(String cmd)
{
  u8x8.clear();
  u8x8.setCursor(0, 0);
  u8x8.print(cmdEnum != CMD_INVALID ? cmd : "Not valid");
}

void processCommand(String cmd) {
  
  cmd.trim(); // 移除首尾空白

  updateCmdEnum(cmd);
  printCommandOled(cmd);

  switch (cmdEnum)
  {
    case LED_ON:
      digitalWrite(ledPin, HIGH);
      // serial port 輸出
      Serial.println("INFO: LED on");
      break;
    case LED_OFF:
      digitalWrite(ledPin, LOW);
      // serial port 輸出
      Serial.println("INFO: LED off");
      break;
    case READ_ROTARY:
      // 讀取數值，轉成字串
      indieVal.rotary = String(analogRead(0)) + "/1023";
      // serial port 輸出
      Serial.println("INFO: Current rotary value is " + indieVal.rotary);
      // OLED 螢幕顯示，分3行
      u8x8.setCursor(0, 1);
      u8x8.print("value: " + indieVal.rotary);
      break;
    case READ_ENV:
      // 讀取數值，轉成帶有單位的字串
      envVal.light = (analogRead(6));
      envVal.temp = String(dht11_p3.readTemperature()) + "C";
      envVal.humi = String(dht11_p3.readHumidity()) + "%";
      envVal.pres = String(bmp280.getPressure()) + "Pa";
      envVal.alti = String(bmp280.calcAltitude(bmp280.getPressure())) + "m";
      // serial port 輸出
      Serial.println(
      "INFO: Values of light, temp, humi, pressure, altitude in order: "
      + envVal.light + ", " + envVal.temp + ", " + envVal.humi + ", " + envVal.pres + ", " + envVal.alti);
      // OLED 螢幕顯示，分3行
      u8x8.setCursor(0, 1);
      u8x8.print("light:" + envVal.light + "/1023");
      u8x8.setCursor(0, 2);
      u8x8.print(envVal.temp + " " + envVal.humi);
      u8x8.setCursor(0, 3);
      u8x8.print(envVal.pres + " " + envVal.alti);
      break;
    case READ_BTN:
      // 讀取數值，轉成字串
      indieVal.btn = (digitalRead(6)) == 1 ? "pressed" : "up";
      // serial port 輸出
      Serial.println("INFO: Status of button: " + indieVal.btn);
      // OLED 螢幕顯示
      u8x8.setCursor(0, 1);
      u8x8.print("btn: " + indieVal.btn);
      break;
    case READ_SOUND:
      // 讀取數值，轉成字串
      indieVal.sound = String(analogRead(2)) + "/1023";
      // serial port 輸出
      Serial.println("INFO: Value of sound: " + indieVal.sound);
      // OLED 螢幕顯示
      u8x8.setCursor(0, 1);
      u8x8.print("sound: " + indieVal.sound);
      break;
    case READ_LIS:
      // 讀取數值，轉成字串
      indieVal.lis.x = "X:" + String(LIS.getAccelerationX());
      indieVal.lis.y = "Y:" + String(LIS.getAccelerationY());
      indieVal.lis.z = "Z:" + String(LIS.getAccelerationZ());
      // serial port 輸出
      Serial.println(
        "INFO: Values of LIS: "
        + indieVal.lis.x + ", " + indieVal.lis.y + ", " + indieVal.lis.z);
      // OLED 螢幕顯示
      u8x8.setCursor(0, 1);
      u8x8.print(indieVal.lis.x);
      u8x8.setCursor(0, 2);
      u8x8.print(indieVal.lis.y);
      u8x8.setCursor(0, 3);
      u8x8.print(indieVal.lis.z);
      break;
    default:
      break;
  }
}

