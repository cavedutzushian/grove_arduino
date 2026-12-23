# Grove Beginner Kit for Arduino × ROS 2 Humble

以 USB Serial 橋接 Seeeduino Lotus 與 Ubuntu 22.04。單一 Python 節點發布九種感測資料，接收 LED、蜂鳴器、OLED 控制，回報已確認的輸出設定與連線狀態。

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

## 技術文件

- [架構與設計決議](docs/architecture.md) · [Serial 協定](docs/serial_protocol.md)
- [Topic、QoS、Service](docs/ros2_interface.md) · [參數及多板設定](docs/configuration.md)
- [韌體與接腳](docs/firmware.md) · [驗證步驟](docs/testing.md) · [故障排除](docs/troubleshooting.md)

授權尚未指定。package.xml 與 setup.py 的維護者信箱為範例值，發行前請替換。
