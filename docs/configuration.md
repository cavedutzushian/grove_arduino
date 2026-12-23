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
|serial.timeout_ms / retry_count|200 / 1。允許 1–1000 ms、0–5 次重試。過長等待可能觸發板端 Watchdog|
|connection.auto_reconnect|true。false 時第一次失敗後等待手動 reconnect|
|connection.reconnect_interval_sec|2.0，正浮點秒數。每次重新開埠另等 2 秒供板子開機|
|connection.max_consecutive_failures|5，正整數，重試用盡才計一次|
|polling.dht_hz|0.2，最高 0.5|
|polling.bmp_hz / adc_hz|1.0 / 5.0|
|polling.button_hz / acceleration_hz|10.0 / 10.0|
|frame_id|grove_link，依各板安裝座標自行修改|

頻率請使用浮點數。0.0 停用該組，保留 Publisher。除 DHT 外設定上限為 50.0 Hz，實際速率受串列往返及板端採樣時間限制。所有輪詢停用時仍有每秒一次的閒置握手。若兩塊板子使用不同座標，請分別準備 YAML。
