# 分析 Grove 通訊日誌

在 Jetson 啟動套件，留存連續的 debug 輸出。建議用相同測試條件分別錄製數分鐘，按 Ctrl+C 正常結束。如果已有 MobaXterm 的純文字紀錄，可直接使用。不要把原始日誌放到公開目錄，可能含主機位址或 OLED 內容。

```bash
source ~/ros2_ws/install/setup.bash
ros2 launch grove_arduino grove.launch.py port:=/dev/ttyUSB0 log_level:=debug 2>&1 | tee ~/grove-run.txt
```

回到專案根目錄，使用 Python 3.10 或以上執行。工具只用標準函式庫，不會開啟序列埠。預設顯示文字摘要，兩種匯出格式可以單獨或同時使用。指定已存在的輸出檔時會覆寫該檔。

```bash
cd ~/ros2_ws/src/grove_beginner_arduino_ros2
python3 tools/analyze_log.py ~/grove-run.txt
python3 tools/analyze_log.py ~/grove-run.txt --csv ~/grove.csv --html ~/grove.html
```

- 多個 namespace 混在同一份紀錄時，使用 `--node grove_1.grove_arduino_node` 指定日誌中方括號內的名稱。
- 目標頻率預設為 DHT 0.2、BMP 1、ADC 5、BTN 10、ACC 10 Hz。若有變更可附加 `--rate ACC=20 --rate BTN=5`，這只影響報告中的比較基準。
- CSV 每組一列，總計欄位在每列重複，請勿再次加總。空值代表樣本不足。HTML 內含 SVG，離線開啟即可檢視，不需外連。檔名顯示於報告中。
- 每檔建議只錄一個節點的一次啟動。同一個節點自動重連可在同檔分析。未開 debug 或日誌只有一般 ROS 系統訊息時，工具會提示缺少 TX。

## 統計方式

|欄位|定義|
|---|---|
|total_ok / total_tx|所有請求逐次計算，含握手、重試、狀態、控制及結束。只有配對且未逾時的成功回覆列入分子|
|tx、ok|各感測器組實際送出請求次數與有效成功回覆筆數|
|min_ms、mean_ms、median_ms、p95_ms、p99_ms、max_ms|有效回覆的延遲。優先使用節點記錄的 response time，缺少時採用同 ID 日誌時間差。百分位數在排序後的 (N−1) × p 位置線性插值|
|hz|同組有效 RX 的相鄰間隔平均值取倒數。跨斷線的間隔排除。這是 Serial 層頻率，DDS 訂閱端可另以 ros2 topic hz 量測|
|jitter_ms|相鄰有效 RX 間隔的母體標準差，至少需要兩個間隔|
|timeouts、retries、late、errors|分別計算每次逾時、重試、晚到及有效錯誤回覆。晚到和逾時會重疊，不宜相加|
|max_serial_gap_ms|感測器 TX 與 RX 合併、依日誌順序的最大空窗。另列 TX、RX 各自的最大間隔及行號。開埠與同步不納入|
|disconnects、reconnects|已連線後的 Disconnected 次數、首次 Connected 之後的成功連線次數。正常 DISCONNECT / BYE 不計異常斷線|

晚到回覆以同一工作階段的原始 TX 時間重新計算，不使用較舊節點記在其他請求下的耗時。工具保留最多 129 筆未完成請求。日誌太短、片段缺漏、主機校時、大量除錯輸出或非預期停止都可能影響統計。長時間測試時建議同時參考 /diagnostics 的計數與延遲。

## 比較排程調整

保留相同的 polling 設定，先以 [五個偏移均為零](configuration.md) 測試，再以預設值測試。比較 jitter_ms、interval_max_ms、hz 與 timeouts，同時確認產生的報告內樣本數足夠。若實測有長空窗，請查看報告標示的原始行號前後是否有重試、錯誤或重新握手。
