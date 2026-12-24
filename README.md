# Grove Beginner Kit for Arduino × ROS 2 Humble

以 USB Serial 橋接 Seeeduino Lotus 與 Ubuntu 22.04。單一 Python 節點發布九種感測資料，接收 LED、蜂鳴器、OLED 控制，回報已確認的輸出設定與連線狀態。

[快速查詢 ROS 2 訊息與服務類型](#ros2-interfaces) · [從原始碼啟動](#從原始碼啟動) · [不接板子的快速驗證](#不接板子的快速驗證)

## 從原始碼啟動

1. 有實體板時，先依 [韌體指南](docs/firmware.md) 安裝函式庫、燒錄 `firmware/grove_serial/grove_serial.ino`。舊版 `llmcmd_allinput` 只供參考。沒有板子也可用下方模擬器。
2. 在已安裝 ROS 2 Humble 的 Ubuntu 22.04，將整份目錄放在 `~/ros2_ws/src/grove_beginner_arduino_ros2`。由工作區根目錄執行以下命令。rosdep 需已初始化並更新索引。

```bash
source /opt/ros/humble/setup.bash
cd ~/ros2_ws
rosdep install --from-paths src/grove_beginner_arduino_ros2/grove_arduino --ignore-src -r -y
colcon build --packages-select grove_arduino --symlink-install
source install/setup.bash
ros2 launch grove_arduino grove.launch.py port:=/dev/ttyUSB0
```

3. 將埠改成實際路徑。省略 port 時預設只篩選一個符合 USB 識別碼的候選裝置。多板請明確指定埠與 namespace。請勿同時開啟 Serial Monitor 和節點。

## 不接板子的快速驗證

在第一個終端執行下列程式，保持執行並記下輸出的路徑。

```bash
cd ~/ros2_ws/src/grove_beginner_arduino_ros2
python3 tools/mock_arduino.py
```

在第二個終端載入工作區，以上一步的路徑取代範例值。

```bash
source ~/ros2_ws/install/setup.bash
ros2 launch grove_arduino grove.launch.py port:=/dev/pts/4
```

在第三個終端檢查連線及濕度，再點亮 LED 並讀回狀態。模擬濕度應為 0.65。狀態是韌體設定的回讀，無法確認燈泡是否發光。

```bash
source ~/ros2_ws/install/setup.bash
ros2 topic echo --once --qos-durability transient_local /grove/state/connected
ros2 topic echo --once /grove/sensor/humidity
ros2 topic pub --once /grove/cmd/led std_msgs/msg/Bool '{data: true}'
ros2 topic echo --once --qos-durability transient_local /grove/state/led
ros2 service call /grove/reset_outputs std_srvs/srv/Trigger '{}'
```

按 Ctrl+C 正常關閉。韌體收到 DISCONNECT 或超過 3 秒無有效通訊時會關燈、停止蜂鳴器、清除自訂畫面。

<a id="ros2-interfaces"></a>

## ROS 2 訊息與服務類型速查

以下以 `/grove/grove_arduino_node` 為準。若啟動時指定 `namespace:=grove_1`，請將路徑中的 `/grove/` 改為 `/grove_1/`。全域 Topic `/diagnostics` 維持不變。

### 感測器資料（節點發布）

| Topic | 訊息類型 | 欄位與單位 | 預設頻率 |
|---|---|---|---:|
| `/grove/sensor/temperature` | `sensor_msgs/msg/Temperature` | `temperature`，°C | 0.2 Hz |
| `/grove/sensor/humidity` | `sensor_msgs/msg/RelativeHumidity` | `relative_humidity`，0～1，例：0.78 代表 78% | 0.2 Hz |
| `/grove/sensor/pressure` | `sensor_msgs/msg/FluidPressure` | `fluid_pressure`，Pa | 1 Hz |
| `/grove/sensor/altitude` | `std_msgs/msg/Float32` | `data`，氣壓推算高度（m） | 1 Hz |
| `/grove/sensor/light` | `std_msgs/msg/UInt16` | `data`，光線 ADC 原始值 0～1023 | 5 Hz |
| `/grove/sensor/sound` | `std_msgs/msg/UInt16` | `data`，聲音 ADC 瞬間值 0～1023 | 5 Hz |
| `/grove/sensor/rotary` | `std_msgs/msg/UInt16` | `data`，旋鈕 ADC 原始值 0～1023 | 5 Hz |
| `/grove/sensor/button` | `std_msgs/msg/Bool` | `data`，按下為 `true` | 10 Hz |
| `/grove/sensor/acceleration` | `geometry_msgs/msg/Vector3Stamped` | `vector.x`、`vector.y`、`vector.z`，m/s²，含重力 | 10 Hz |

### 控制指令（節點訂閱）

| Topic | 訊息類型 | `data` 設定值 |
|---|---|---|
| `/grove/cmd/led` | `std_msgs/msg/Bool` | `true` 開燈，`false` 關燈 |
| `/grove/cmd/buzzer` | `std_msgs/msg/UInt16` | 100～5000 Hz，0 停止 |
| `/grove/cmd/oled` | `std_msgs/msg/String` | ASCII 文字，16 欄 × 8 行，空字串恢復系統畫面 |

### 裝置狀態與診斷（節點發布）

| Topic | 訊息類型 | 欄位與含義 |
|---|---|---|
| `/grove/state/connected` | `std_msgs/msg/Bool` | `data`，握手與狀態同步完成後為 `true` |
| `/grove/state/led` | `std_msgs/msg/Bool` | `data`，已確認的 LED 開關設定 |
| `/grove/state/buzzer` | `std_msgs/msg/UInt16` | `data`，已確認的頻率（Hz），0 表示停止 |
| `/grove/state/oled` | `std_msgs/msg/String` | `data`，已確認的自訂文字，空字串表示系統畫面 |
| `/diagnostics` | `diagnostic_msgs/msg/DiagnosticArray` | `status[]`，序列通訊及各組感測器診斷，每秒一次 |

### 管理服務（節點提供）

| Service | 服務類型 | 功能 |
|---|---|---|
| `/grove/reconnect` | `std_srvs/srv/Trigger` | 重新開埠、握手並同步狀態 |
| `/grove/reset_outputs` | `std_srvs/srv/Trigger` | 關燈、停止蜂鳴器、恢復 OLED 系統畫面 |
| `/grove/refresh_state` | `std_srvs/srv/Trigger` | 重新查詢並發布三個輸出裝置的設定 |

三個服務都接受空請求 `{}`，回覆包含 `success` 和 `message`。啟動節點後，可在已載入 ROS 2 環境的終端核對實際類型與欄位。

```bash
ros2 topic list -t
ros2 service list -t
ros2 topic type /grove/sensor/humidity
ros2 interface show sensor_msgs/msg/RelativeHumidity
ros2 interface show std_srvs/srv/Trigger
```

## 分析通訊日誌

以 `log_level:=debug` 啟動後儲存終端輸出。回到專案根目錄即可離線分析，不需要另外安裝 Python 套件。

```bash
python3 tools/analyze_log.py session.txt --csv summary.csv --html report.html
```

預設錯開各組查詢，ACC、BTN、ADC、BMP、DHT 分別從 0、15、30、45、60 ms 開始。比較不同版本時請使用相同的頻率設定，並分開記錄每次測試。詳見 [分析指標與用法](docs/log_analysis.md)。

## 技術文件

- [架構與設計決議](docs/architecture.md) · [Serial 協定](docs/serial_protocol.md)
- [Topic、QoS、Service](docs/ros2_interface.md) · [參數及多板設定](docs/configuration.md)
- [韌體與接腳](docs/firmware.md) · [驗證步驟](docs/testing.md) · [故障排除](docs/troubleshooting.md)

本專案採用 [MIT License](LICENSE)。草稿中隨附的 Adafruit DHT 1.4.7 驅動保留[原作者的 MIT 授權](firmware/grove_serial/Adafruit-DHT-LICENSE.txt)。
