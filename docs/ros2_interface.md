# ROS 2 介面

## 每組感測器的 /diagnostics

每秒輸出 DHT、BMP、ADC、BTN、ACC 五組資料。以預設節點的 /grove/grove_arduino_node/DHT 為例：

|欄位|意義|
|---|---|
|timeout_ms|單次等待上限，DHT 預設 1000 ms|
|last_latency_ms|最近配對回覆的毫秒數|
|average_latency_ms|本次節點執行期間配對回覆的平均毫秒數|
|max_latency_ms|本次節點執行期間最大的回覆毫秒數|
|timeout_count|逾時次數，每次嘗試分開計數|
|late_response_count|已逾時而後來收到且能對應原請求的回覆數|

延遲從原始 TX 到完整 RX 計算，包含有效的晚到回覆及已配對的 ERR。未收到可配對回覆時為 n/a。逾時且晚到的同一筆會分別增加兩種計數。計數跨重連保留，重新啟動節點才清零。每條連線最多追蹤 128 筆逾時請求，斷線或 ID 重用時移除對應紀錄。晚到的資料只更新統計及警告，不發布為新量測值。DHT 預設每 5 秒一筆，1 秒統計窗的 actual_hz 偶爾為 0 屬正常。

## Topics 與服務

節點預設為 `/grove/grove_arduino_node`。下列相對路徑均加上 namespace，唯獨 /diagnostics 固定為全域。以下型別簡寫為 package/Type，CLI 使用 package/msg/Type。

|Publisher|型別|單位或內容|預設 Hz|
|---|---|---|---|
|sensor/temperature|sensor_msgs/Temperature|°C|0.2|
|sensor/humidity|sensor_msgs/RelativeHumidity|0–1|0.2|
|sensor/pressure|sensor_msgs/FluidPressure|Pa|1|
|sensor/altitude|std_msgs/Float32|m|1|
|sensor/light、sensor/sound、sensor/rotary|std_msgs/UInt16|0–1023|5|
|sensor/button|std_msgs/Bool|按下為 true|10|
|sensor/acceleration|geometry_msgs/Vector3Stamped|XYZ，m/s²|10|
|state/connected|std_msgs/Bool|握手與狀態同步完成才為 true|事件|
|/diagnostics|diagnostic_msgs/DiagnosticArray|通訊及五組感測器狀態|1|

|Subscriber|對應 Publisher|型別|內容|
|---|---|---|---|
|cmd/led|state/led|std_msgs/Bool|開關|
|cmd/buzzer|state/buzzer|std_msgs/UInt16|0 停止，100–5000 Hz|
|cmd/oled|state/oled|std_msgs/String|ASCII 多行，空字串恢復預設|

感測器有 Header 時採用收到完整回覆的 ROS 時間及 grove_link。感測器只發布成功取得的讀值，按鈕每次查詢都發布，可能漏掉兩次查詢之間的短按。聲音為瞬間 ADC。state 只表示最後確認的設定，應同時檢查 connected。節點本身若意外終止，無法發布 false，監控端也應檢查診斷是否持續更新。

所有 Topic 使用 Reliable、Keep Last。感測器 Volatile 深度 5，命令與 /diagnostics Volatile 深度 10，狀態 Transient Local 深度 1。同一裝置有多筆尚未送出的設定時，只送最新一筆。連續三筆控制後，已到期的感測器有一次執行機會。

```bash
ros2 topic pub --once /grove/cmd/oled std_msgs/msg/String '{data: "Room A, 25 C\nHumidity 65%"}'
ros2 topic pub --once /grove/cmd/buzzer std_msgs/msg/UInt16 '{data: 440}'
ros2 topic pub --once /grove/cmd/buzzer std_msgs/msg/UInt16 '{data: 0}'
ros2 topic echo --once /diagnostics
```

蜂鳴器會持續發聲，請送 0 或使用 reset_outputs 停止。三個服務使用 std_srvs/srv/Trigger，請求皆為 {}。服務完成後回覆 success 和 message，失敗可能已有部分裝置完成操作，請查看明細。已有服務執行時回覆忙碌。

|服務|操作|回覆期限|
|---|---|---|
|reconnect|重新開埠、握手並同步|10 秒|
|reset_outputs|關燈、停蜂鳴器、恢復系統畫面|5 秒|
|refresh_state|重新 GET 三個輸出|5 秒|

```bash
ros2 service call /grove/reconnect std_srvs/srv/Trigger '{}'
ros2 service call /grove/refresh_state std_srvs/srv/Trigger '{}'
ros2 service call /grove/reset_outputs std_srvs/srv/Trigger '{}'
```
