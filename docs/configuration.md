# 啟動設定

[預設 YAML](../grove_arduino/config/grove_params.yaml) 於啟動時載入。套件參數為唯讀。保存修改後重新啟動，若使用一般安裝則重新建置，或直接指定外部 YAML。

```bash
ros2 launch grove_arduino grove.launch.py --show-args
ros2 launch grove_arduino grove.launch.py namespace:=grove_1 port:=/dev/ttyUSB0 log_level:=info
ros2 launch grove_arduino grove.launch.py namespace:=grove_2 port:=/dev/ttyUSB1 params_file:=/absolute/path/second.yaml
ros2 param list /grove_1/grove_arduino_node
```

|設定|預設與行為|
|---|---|
|serial.port|auto。Launch 的非空 port 優先於 YAML。建議實機指定 /dev/serial/by-id 下的穩定路徑|
|serial.usb_ids|預設僅 10c4:ea60，為候選 USB 轉接晶片 ID，不能唯一辨識 Grove。用 lsusb 核對，必要時改用手動埠。零個或多個符合時不開埠|
|serial.baudrate|115200，須與 Config.h 一致|
|serial.timeout_ms / retry_count|一般指令預設 200 ms，非 HELLO 指令共用重試次數 1。允許 1–1000 ms、0–5 次重試。過長等待可能觸發板端 Watchdog|
|sensor_timeout.dht_ms|1000，溫濕度查詢單次等待上限。回覆一到就處理|
|sensor_timeout.bmp_ms、sensor_timeout.adc_ms|各 200，分別控制 BMP 和 ADC|
|sensor_timeout.button_ms、sensor_timeout.acceleration_ms|各 200，分別控制按鈕和加速度|
|connection.auto_reconnect|true。false 時第一次失敗後等待手動 reconnect|
|connection.reconnect_interval_sec|2.0，正浮點秒數，與開埠後等待時間分開|
|connection.boot_delay_sec|3.0，每次開埠後等待的秒數，非負浮點數|
|connection.handshake_timeout_ms|1500，每筆 HELLO 等待回覆的正整數毫秒數，包含閒置保活|
|connection.handshake_retry_count|2，允許 0–5 次重試，不含第一次送出|
|connection.max_consecutive_failures|5，正整數，重試用盡才計一次|
|polling.dht_hz|0.2，最高 0.5|
|polling.bmp_hz / adc_hz|1.0 / 5.0|
|polling.button_hz / acceleration_hz|10.0 / 10.0|
|frame_id|grove_link，依各板安裝座標自行修改|

## 輪詢起始偏移

每次連線完成輸出狀態同步後，Scheduler 以同一個單調時鐘起點加上各組的偏移。偏移以非負整數毫秒設定，只有第一筆套用，後續週期不變。調整查詢頻率後請一併確認偏移，板端回覆超出預留時間時仍可能延後下一組請求。

|參數|預設 ms|第一次及後續預定時間（ms）|
|---|---:|---|
|phase_offset.acceleration_ms|0|0、100、200|
|phase_offset.button_ms|15|15、115、215|
|phase_offset.adc_ms|30|30、230、430|
|phase_offset.bmp_ms|45|45、1045、2045|
|phase_offset.dht_ms|60|60、5060、10060|

要比較舊排程，請把上述五個值全部設為 0 再重啟。舊 YAML 未列出的值會套用新預設。每組 /diagnostics 的 phase_offset_ms 表示設定值，實際時間另受控制指令及系統負載影響。

頻率請使用浮點數。0.0 停用該組，保留 Publisher。除 DHT 外設定上限為 50.0 Hz，實際速率受串列往返及板端採樣時間限制。所有輪詢停用時仍有每秒一次的閒置握手。若兩塊板子使用不同座標，請分別準備 YAML。

五組感測器逾時均為 1–1000 的整數毫秒，獨立於 serial.timeout_ms。舊 YAML 沒有 sensor_timeout 時自動使用上述預設。若曾為測試而調高 serial.timeout_ms，建議恢復 200。
