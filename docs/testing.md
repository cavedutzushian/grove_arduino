# 測試與驗收

## 本次驗證環境

Humble 的 colcon test 共 33 項通過、0 失敗、0 跳過。Windows 上另跑 pytest，31 項通過，2 項需要 Unix PTY 的整合測試跳過。

- Arduino CLI、arduino:avr:uno、AVR core 1.8.8 編譯通過。Flash 19464 / 32256 bytes，全域 SRAM 1168 / 2048 bytes。剩餘 880 bytes 尚需容納呼叫堆疊，編譯結果無法證明最壞情況下的實機穩定性。
- Ubuntu 22.04 WSL 的 Humble 開發容器，使用 pyserial 3.5。以 Linux PTY 串接 Python 模擬器及實際 rclpy 節點。已驗證 Launch 套用 lab namespace、讀回旋鈕 780、Ctrl+C 正常退出及模擬板收到 DISCONNECT。
- 未實際燒錄或驗證真實 GPIO、感測器、USB 重置及電源行為。

## 自動測試

在 ROS 工作區保留同一份原始碼樹的 tools 與 grove_arduino 目錄。已載入 Humble 並安裝 python3-pytest、python3-yaml、python3-serial 後執行：

```bash
colcon build --packages-select grove_arduino
source install/setup.bash
colcon test --packages-select grove_arduino
colcon test-result --verbose
```

從專案根目錄也可用 `python3 -m pytest grove_arduino/test -q`。沒有 Unix PTY 時跳過兩個整合測試，沒有 rclpy 時跳過 ROS 圖測試。整合測試涵蓋 DHT 閒置保活、模擬復位、通訊中斷與恢復、ROS 訊息換算、輸出狀態與三個 Service。模擬器共用 Python 編解碼，無法替代 AVR 韌體實機互通測試。

## 序列埠獨立測試

請先關閉 ROS 節點和 Serial Monitor。Linux 可用 `python3 tools/mock_arduino.py` 取得測試埠。可加 `--fault sensor`、`drop`、`delay`、`wrong-id` 或 `garbage` 測試錯誤。結束模擬程式可模擬拔除。裝置重啟後 PTY 名稱若改變，請更新 port。

```bash
python3 tools/serial_test.py --port /dev/ttyUSB0
python3 tools/serial_test.py --port /dev/ttyUSB0 --interactive
python3 tools/serial_test.py --port /dev/ttyUSB0 --outputs
```

預設只有握手及讀取，開埠可能令實機重置。互動模式直接傳送輸入行，閒置 3 秒後重新輸入 SYS,1,HELLO。第三個命令會實際點亮 LED、發出短音、更新 OLED，並在結束時發送 DISCONNECT。

## 實機驗收清單

1. 核對板型及接腳，燒錄後先跑九項握手與讀取測試。
2. 檢查濕度比例、靜止時加速度向量長度約 9.81 m/s²、旋鈕兩端及按鈕按放。
3. 依序測試燈、蜂鳴器停止及 OLED 逗號、換行和 16×8 邊界，核對顯示與 ACK。
4. 用 ros2 topic hz 量測五組頻率，查看 /diagnostics。測試單一感測器失效時其他資料是否正常。
5. 正常 Ctrl+C 應立即關閉輸出。維持供電並中斷序列通訊時，確認約 3 秒後輸出關閉。重啟板子並確認狀態重新同步，舊控制不重播。
