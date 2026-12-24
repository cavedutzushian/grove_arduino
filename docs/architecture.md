# Grove Beginner Kit 與 ROS 2 雙向橋接規格

本文件彙整 Q1–Q84 的設計決議。Serial 協定版本為 1.0。驗證方式與實機限制見 [testing.md](testing.md)。

## 部署與資料流（Q1–Q8、Q57–Q59）

Ubuntu 22.04、ROS 2 Humble、Python 3、rclpy、pyserial。單一 ament_python 套件 `grove_arduino`。Node 與 executable 均為 `grove_arduino_node`，預設完整名稱為 `/grove/grove_arduino_node`。使用標準訊息與服務。重寫 Arduino 韌體，不相容舊版 INFO 文字指令。保留原始 .ino 與筆記。

預計啟動方式如下。直接執行時需自行提供 YAML 及 namespace。

```bash
ros2 launch grove_arduino grove.launch.py port:=/dev/ttyUSB0 namespace:=grove
ros2 run grove_arduino grove_arduino_node --ros-args -r __ns:=/grove --params-file "$(ros2 pkg prefix --share grove_arduino)/config/grove_params.yaml"
```

```mermaid
flowchart LR
    Timers[分組輪詢] --> Queue[優先佇列]
    Commands[控制與管理請求] --> Queue
    Queue --> Worker[Serial Worker]
    Worker <-->|USB Serial| Board[Arduino]
    Worker --> Responses[回覆佇列]
    Responses --> Handler[ROS 2 回覆處理]
    Handler --> Topics[感測器與裝置狀態]
    Handler --> Diagnostics[診斷]
```

## 感測器（Q9–Q14、Q19–Q21、Q25、Q28–Q29、Q32）

下表 Topic 相對於預設 namespace `/grove`。每組僅送一次 GET。收到查詢時讀取，同組成功回覆拆成多個訊息，數值未變仍發布。失敗時不重發舊值。

|組別及頻率|硬體|Topic|ROS 2 型別|Serial → ROS 2|
|---|---|---|---|---|
|DHT 0.2 Hz|DHT11 D3|sensor/temperature|sensor_msgs/msg/Temperature|°C|
|DHT|同上|sensor/humidity|sensor_msgs/msg/RelativeHumidity|% 除以 100|
|BMP 1 Hz|BMP280 I2C|sensor/pressure|sensor_msgs/msg/FluidPressure|Pa|
|BMP|同上|sensor/altitude|std_msgs/msg/Float32|Arduino 以同一筆氣壓推算，m|
|ADC 5 Hz|A6|sensor/light|std_msgs/msg/UInt16|0–1023|
|ADC|A2|sensor/sound|std_msgs/msg/UInt16|單次 ADC，0–1023|
|ADC|A0|sensor/rotary|std_msgs/msg/UInt16|0–1023|
|BTN 10 Hz|D6|sensor/button|std_msgs/msg/Bool|1 按下，0 放開|
|ACC 10 Hz|LIS3DHTR I2C 0x19|sensor/acceleration|geometry_msgs/msg/Vector3Stamped|XYZ 各軸 g × 9.80665，m/s²，含重力|

共 26.2 次查詢／秒。按鈕不記錄事件，兩次查詢之間的短按可能漏失。聲音值無法直接表示 dB。沿用舊程式 LIS 50 Hz 裝置輸出率，與主機 10 Hz 輪詢分開。具有 Header 的訊息共用 `grove_link`，時間戳取自 Worker 收到完整行當下的 ROS 時鐘。同一行共用時間戳，第一版不發布 TF。

## 輸出與 ROS 2 介面（Q15–Q18、Q26–Q27、Q33–Q37、Q49、Q53–Q55）

|訂閱|發布|雙向型別|規則|
|---|---|---|---|
|cmd/led|state/led|std_msgs/msg/Bool|D4，0 關、1 開|
|cmd/buzzer|state/buzzer|std_msgs/msg/UInt16|D5，0 停止，100–5000 Hz|
|cmd/oled|state/oled|std_msgs/msg/String|SSD1306 I2C，128×64，空字串代表系統畫面|

只發布經 ACK 或 GET 確認的韌體設定。OLED 使用 U8x8 NONAME，16 欄 × 8 行。全畫面更新，可列印 ASCII、自動折行、換行，超出容量拒絕整筆，內容相同不刷新。系統畫面顯示 Grove ROS2、版本、WAITING／ONLINE／OFFLINE、鮑率、LED 及 Buzzer 設定。自訂內容保持至清除或斷線。

另發布 `state/connected`（std_msgs/msg/Bool）及全域 `/diagnostics`（diagnostic_msgs/msg/DiagnosticArray，1 Hz）。共 14 個應用 Publisher、3 個 Subscriber、3 個管理 Service。所有應用 Topic 使用 Reliable、Keep Last。感測器 Volatile 深度 5，命令 Volatile 深度 10，狀態 Transient Local 深度 1。新訂閱者要取得保留狀態也須使用相容的 Transient Local 設定。

三個相對名稱的服務均為 `std_srvs/srv/Trigger`。

|服務|預期動作|
|---|---|
|reconnect|要求重建連線、握手及同步|
|reset_outputs|LED 關、Buzzer 停、OLED 恢復系統畫面，維持連線|
|refresh_state|GET 三個輸出狀態，再發布|

Logger 與 Diagnostics 記錄埠、鮑率、韌體識別、連線階段、成功／逾時／重試／重連次數、延遲、佇列長度、感測器最後成功時間及目標／實際頻率與略過次數。區分 OK、WARN、ERROR、STALE。停用的組別不列為資料過期。

## 通訊排程與協定（Q22–Q24、Q30–Q42、Q48）

唯一的 Serial Worker 擁有序列埠，最多一筆請求等待回覆。控制優先但不打斷在途指令，保留感測器執行機會。同組查詢若已排隊或執行中，略過並計數。ROS 回呼不阻塞等待 Serial。

115200、8N1、ASCII、逗號分隔、LF 結尾，接受 CRLF。無 checksum。Arduino 使用 320 bytes 固定 char 接收區，預留結尾 NUL，溢位後丟棄到下一個 LF。逐字非阻塞接收，分段輸出。ID 由 1 遞增至 65535 後回到 1，0 保留給無法配對的系統訊息或錯誤。

|請求範例|成功回覆範例|
|---|---|
|SYS,1,HELLO|SYS,1,HELLO,GROVE_BEGINNER,1.0,NEW（首次），已連線時省略 ,NEW|
|GET,2,DHT|DATA,2,DHT,25.0,65.0|
|GET,3,BMP|DATA,3,BMP,101325.00,0.00|
|GET,4,ADC|DATA,4,ADC,512,326,780|
|GET,5,BTN|DATA,5,BTN,1|
|GET,6,ACC|DATA,6,ACC,0.012,-0.023,0.998|
|SET,7,LED,1|ACK,7,LED,1|
|SET,8,BUZZER,440|ACK,8,BUZZER,440|
|SET,9,OLED,Hello, ROS2|ACK,9,OLED,Hello, ROS2|
|GET,10,LED|DATA,10,LED,1|
|GET,11,BUZZER|DATA,11,BUZZER,440|
|GET,12,OLED|DATA,12,OLED,Hello, ROS2|
|SET,13,OLED,|ACK,13,OLED,|
|SYS,14,DISCONNECT|SYS,14,BYE|

OLED 的 SET、ACK、DATA 只切前三個逗號，保留尾端空欄與空白。換行編為 `\n`，反斜線編為 `\\`。先解碼再檢查畫面容量。即使 128 字元全為反斜線，256 bytes 加標頭仍可放進 320 bytes。

驗證 ID、類型、裝置、欄位、有限數值與範圍。延遲或無法配對的回覆不可更新狀態。HELLO 每次等待 1500 ms，最多重試兩次。GET DHT 等待 1000 ms，其他請求預設 200 ms，最多重試一次。重試改用新 ID。配對的 `ERR,<id>,<code>` 不重試。代碼如下。

```text
NOT_CONNECTED    UNKNOWN_COMMAND  UNKNOWN_DEVICE   INVALID_FORMAT  INVALID_VALUE
OUT_OF_RANGE     SENSOR_INIT_FAIL SENSOR_READ_FAIL BUFFER_OVERFLOW
DISPLAY_OVERFLOW INVALID_CHARACTER
```

## 連線與設定（Q43–Q52、Q56）

1. 指定 port，或 auto 依 USB 識別資訊篩選。多個符合者須指定路徑，不任意開啟無關裝置。
2. 開啟後先 HELLO，確認名稱及版本，GET 三個輸出狀態，成功同步後才視為已連線並開始輪詢。
3. Serial Exception 立即斷線。用盡重試算一次通訊失敗，連續五次斷線。有效配對回覆清零，感測器 ERR 不代表通訊中斷。
4. 斷線發布 connected=false，清空待送請求，丟棄新控制並警告。每 2 秒重連，不重播舊命令。舊 state 值僅表示最後已知設定。
5. 正常關閉先停止排程，由 Worker 送 DISCONNECT，等 BYE 或逾時後關埠。Arduino 收到 DISCONNECT 或 3 秒沒有有效指令就關 LED、停蜂鳴器、恢復斷線畫面，等待 HELLO。

Launch 為 `grove.launch.py`，參數 port（未指定時沿用 YAML）、namespace（grove）、params_file（grove_params.yaml）、log_level（info）。套件設定僅啟動時載入，拒絕執行中變更。輪詢頻率 0 表示停用並保留 Publisher。

```yaml
/**:
  ros__parameters:
    serial:
      port: "auto"
      usb_ids: ["10c4:ea60"]
      baudrate: 115200
      timeout_ms: 200
      retry_count: 1
    sensor_timeout:
      dht_ms: 1000
      bmp_ms: 200
      adc_ms: 200
      button_ms: 200
      acceleration_ms: 200
    connection:
      auto_reconnect: true
      boot_delay_sec: 3.0
      handshake_timeout_ms: 1500
      handshake_retry_count: 2
      reconnect_interval_sec: 2.0
      max_consecutive_failures: 5
    polling:
      dht_hz: 0.2
      bmp_hz: 1.0
      adc_hz: 5.0
      button_hz: 10.0
      acceleration_hz: 10.0
    phase_offset:
      acceleration_ms: 0
      button_ms: 15
      adc_ms: 30
      bmp_ms: 45
      dht_ms: 60
    frame_id: "grove_link"
```

## 工程與驗收（Q59–Q69）

- `grove_arduino/` 放置 package.xml、setup.py、setup.cfg、resource、config、launch、test 與同名 Python 模組目錄。模組為 grove_arduino_node、serial_worker、protocol、scheduler、sensors、actuators、diagnostics、config。
- `firmware/grove_serial/` 放置 grove_serial.ino、Config.h 與 Protocol、Sensors、Actuators、Display 的 .h/.cpp。沿用 Arduino、Wire、U8x8lib、DHT、Seeed_BMP280、LIS3DHTR。編譯時核對版本、API、LIS 單位、BMP 參考氣壓與 SRAM；實機核對板型、USB 識別及輸出。
- `tools/serial_test.py` 預設唯讀，另支援互動與明確啟用的輸出測試。`tools/mock_arduino.py` 模擬正常與異常回覆、錯誤 ID、格式錯誤、延遲、逾時、斷線與 Watchdog。
- 單元與整合測試涵蓋協定、設定、排程、換算、Serial Worker、Topics、Services。Ubuntu Humble 執行 colcon build/test 與 test-result，硬體另驗證，第一版不建置 CI。
- README 與 docs 使用繁體中文。程式命名、註解、Docstring、Log、OLED、協定用英文。專案採 MIT 授權，保留第三方版權聲明。
- Q83 在每次握手且同步成功後設定各組第一次輪詢時間，後續僅按週期遞增。Q84 由 tools/analyze_log.py 在節點外離線解析終端紀錄，不干擾 Serial Worker。
- 分階段交付：結構與規格 → 韌體 → Python 協定與工具 → 通訊與排程 → ROS 介面 → 診斷與設定 → 模擬與測試 → 整體驗證及文件。

## 補充決議

|編號|情境|確定行為|
|---|---|---|
|Q70|只開 DHT 時兩次 GET 相隔 5 秒，超過 3 秒 Watchdog|任何連線閒置滿 1 秒送 HELLO。已連線時 HELLO 不重置輸出或覆寫 OLED。|
|Q71|Arduino 單獨重啟後可能仍能收到 GET，但主機尚未察覺|等待握手時拒絕 GET/SET。收到 NOT_CONNECTED 或保活握手收到 NEW，主機清除待送命令，重新握手與同步。|
|Q72|Trigger 回覆未定義成功時機|完成後才回覆成功，逾時或部分失敗回報明細。非阻塞等待，不占用 Serial Worker。|
|Q73|大量控制指令排隊會使舊指令延後生效|同裝置僅保留最新未送設定，在途命令不取消，管理服務獨立處理。|
