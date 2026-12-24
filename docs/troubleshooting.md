# 故障排除

## DHT 有回覆但 rqt 沒有資料

先重建並載入新版套件。以 ros2 param get /grove/grove_arduino_node sensor_timeout.dht_ms 確認為 1000，並確認 Debug 日誌中的 GET DHT 使用 1000 ms。這項修正可以先搭配原韌體驗證。舊韌體可能仍占用序列埠約半秒，建議再上傳新版以縮短等待。

```bash
ros2 topic echo --once /grove/sensor/temperature
ros2 topic echo --once /grove/sensor/humidity
ros2 topic echo --once /diagnostics --filter "any(s.name.endswith('/DHT') for s in m.status)"
```

也可執行 python3 tools/mock_arduino.py --fault slow-dht，再將輸出的 PTY 路徑傳給 Launch，重現約 533 ms 的等待。比較 timeout_count、late_response_count 是否持續增加，以及 last_latency_ms。若收到 SENSOR_READ_FAIL，表示韌體回報讀取失敗，請核對 D3、DHT11 及整份草稿中的 GroveDHT 檔案。

|現象|檢查與處理|
|---|---|
|找不到套件或執行檔|在相同終端依序載入 Humble 與工作區 install/setup.bash，以 ros2 pkg executables grove_arduino 檢查|
|auto 找不到裝置或找到多個|使用 python3 -m serial.tools.list_ports -v 核對實際 USB ID，指定 port。WSL 或容器必須先看得到裝置|
|Permission denied 或埠忙碌|核對裝置擁有群組與目前使用者權限。關閉 Serial Monitor、獨立測試工具、其他占用同一埠的節點|
|開埠成功但握手逾時|確認新版韌體、115200、LF。預設開埠後等待 3 秒。以 log_level:=debug 檢查原始 RX 和逾時原因|
|收到 NOT_CONNECTED|板子剛重啟或 Watchdog 已逾時。節點會重新同步，手動測試則先發 SYS,1,HELLO|
|感測器未更新|檢查 YAML 是否為 0.0，再檢查 /diagnostics。DHT 預設 5 秒一筆。BMP 必須為 0x77 的 BMP280，LIS 為 0x19。接妥後重啟|
|看不到先前的輸出狀態|echo 加 --qos-durability transient_local，或呼叫 refresh_state。先確認 connected 為 true|
|OLED 顯示拒絕|限 ASCII 及換行，最多 16 欄 8 行。檢查 YAML 是否將換行解碼為預期內容|
|反覆斷線|查看 timeout、invalid、errors 和 age_sec。檢查連接線、供電、I²C、裝置 Reset 或過高輪詢頻率。中斷期間的命令不會保留|
|Service busy|上一個管理服務尚未完成。等待回覆再操作，部分失敗後可用 refresh_state 核對|
|無法修改參數|套件設定為唯讀，請改 YAML 並重新啟動|

若排查時需隔離 ROS 層，先停止節點，再依 [測試指南](testing.md) 使用序列工具。

## Jetson 上的 HELLO 診斷

```bash
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select grove_arduino --symlink-install
source install/setup.bash
ros2 launch grove_arduino grove.launch.py port:=/dev/ttyUSB0 log_level:=debug
```

若原本未使用 --symlink-install，重建時可沿用原本建置模式。預期先看到 Waiting for Arduino boot: 3.0s、TX 的 attempt=1/3 timeout=1500 ms、RX 的 HELLO 與 Handshake successful，再看到 GET 的 timeout=200 ms。完成三個輸出 GET 後應出現 Connected，接著有持續的感測器回覆。

- no bytes received 表示等待期間沒收到位元組。檢查開埠後板子是否仍在重啟，以及是否有其他程式讀取同一埠。
- incomplete frame 表示有資料但缺少 LF。檢查 RX partial。
- UNMATCHED_ID 表示欄位不足或序號不符。比對 TX、RX 的第二欄，檢查有無延遲舊回覆。
- INVALID_HANDSHAKE 表示序號相符但回覆格式、裝置名稱或版本不符。
- Debug 會印出完整 OLED 自訂文字，分享日誌前可遮蔽內容。確認穩定後改回 info。
