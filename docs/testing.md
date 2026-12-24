# 測試與驗收

## 本次驗證環境

Humble 的 colcon test 共 56 項通過、0 失敗、0 跳過。Windows 上另跑 pytest，53 項通過，3 項需要 Unix PTY 的整合測試跳過。

- Q83–Q84 在 Humble 容器以虛擬序列埠跑兩組各約 22 秒。模擬板依前次實測平均延遲等待，以單調時鐘記錄送出回覆的時間。從全零偏移改為預設值後，ACC 間隔標準差從 3.85 降到 1.71 ms，BTN 從 3.81 降到 1.69 ms。這是短時間模擬，Jetson 實機仍需複測。第一次以日誌時鐘測試觀察到約一秒額外空窗，未採用該次數據推算改善比例。
- 使用兩份舊實機日誌驗證分析工具，先前異常紀錄有 11 次逾時，較新的 Q82 紀錄 554 次請求皆成功。這兩份日誌都早於 Q83 排程變更。

- Q81–Q82 的 Uno 編譯通過。AVR 1.8.2 使用 Flash 18818 bytes、全域 SRAM 1162 bytes，AVR 1.8.8 使用 Flash 19598 bytes、全域 SRAM 1168 bytes。以模擬脈衝驗證 DHT11 24°C、78% 與 79% 濕度、一次取樣及校驗失敗。以 Linux PTY 模擬 533 ms 延遲，驗證溫濕度、時間戳、統計及關閉時的 DISCONNECT。新版實機耗時仍待確認。

- Q74 使用 Arduino CLI 與 Uno 板型分別編譯兩份官方 AVR 核心。1.8.2 使用沒有 Timeout API 的 Wire，Flash 18682 bytes、全域 SRAM 1162 bytes。1.8.8 啟用 Timeout API，Flash 19464 bytes、全域 SRAM 1168 bytes。兩次皆通過。另以 C++11 模擬無 API、僅有設定及完整 API，確認設定參數與旗標行為。尚未在使用者原有預裝版 IDE 執行。
- Ubuntu 22.04 WSL 的 Humble 開發容器，使用 pyserial 3.5。以 Linux PTY 串接 Python 模擬器及實際 rclpy 節點。已驗證 Launch 套用 lab namespace、讀回旋鈕 780、Ctrl+C 正常退出及模擬板收到 DISCONNECT。
- 使用者已以預裝版 IDE 燒錄 Q74 韌體，並透過 Q75 診斷程式實測 ALT0 自第 4 號行開始回繞、NONAME 可正常顯示 8 行、UNIVISION 可正常顯示 4 行。
- Q76–Q77 正式韌體改用 NONAME，使用者已確認 OLED 實機顯示正常。
- Q78–Q80 兩版 Uno 編譯通過。AVR 1.8.2 使用 Flash 18786 bytes、全域 SRAM 1162 bytes，AVR 1.8.8 使用 Flash 19566 bytes、全域 SRAM 1168 bytes。模擬測試涵蓋慢速握手、首次顯示更新、錯誤 ID、部分回覆與重開埠。Humble 的虛擬序列埠已驗證 Debug 收發與時間。Jetson 搭配新版實體韌體仍需複測。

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
