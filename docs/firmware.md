# 韌體與硬體

目標為舊程式所用的 Grove Beginner Kit，Uno 相容 ATmega328P、DHT11、BMP280、LIS3DHTR、SSD1306。其他批次可能使用不同元件，請比對 [Seeed 官方板型說明](https://wiki.seeedstudio.com/Grove-Beginner-Kit-For-Arduino/) 與晶片標示。

|器材|接腳或設定|
|---|---|
|DHT11、LED、Buzzer、Button|依序 D3、D4、D5、D6|
|旋鈕、聲音、光線|依序 A0、A2、A6。韌體使用類比通道編號；一般僅有六個類比接腳的 Uno 無法直接代替此板的 A6|
|BMP280|I²C 0x77。使用同一次 Pa 讀值，函式庫以 101325 Pa 推算高度，天氣會造成誤差|
|LIS3DHTR|I²C 0x19，裝置 50 Hz，含重力，主機每 g 乘 9.80665|
|OLED|SSD1306 128×64，U8x8 ALT0，flip mode 1|

使用 Arduino IDE 開啟 [grove_serial.ino](../firmware/grove_serial/grove_serial.ino)，保留同層所有 .cpp 與 .h。透過 Library Manager 安裝下列版本，或使用 CLI。Arduino.h、Wire、avr/wdt.h 隨 AVR 核心提供。

```bash
arduino-cli core install arduino:avr@1.8.8
arduino-cli lib install 'U8g2@2.36.19' 'Adafruit Unified Sensor@1.2.0' 'DHT sensor library@1.4.7'
arduino-cli lib install 'Grove - Barometer Sensor BMP280@1.0.1' 'Grove-3-Axis-Digital-Accelerometer-2g-to-16g-LIS3DHTR@1.2.4'
arduino-cli compile --fqbn arduino:avr:uno firmware/grove_serial
```

選擇 Arduino Uno 與對應埠，確認裝置後再使用 IDE 上傳。先停止其他序列程式。上電時預期畫面為 WAITING，握手後為 CONNECTED。自訂 OLED 內容優先於一般狀態變化。空字串可恢復系統畫面。

通訊逾時由 millis() 驅動，3 秒後恢復預設輸出。另啟用 AVR 2 秒硬體 Watchdog，避免 BMP280 函式庫等待 I²C 資料時無限阻塞。正常閒置時主迴圈仍餵硬體 Watchdog。若反覆重開，先排除 I²C 或舊 bootloader 問題。板子上電時不存在的 BMP 或 LIS 需在接妥後重新啟動。
