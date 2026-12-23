# 故障排除

|現象|檢查與處理|
|---|---|
|找不到套件或執行檔|在相同終端依序載入 Humble 與工作區 install/setup.bash，以 ros2 pkg executables grove_arduino 檢查|
|auto 找不到裝置或找到多個|使用 python3 -m serial.tools.list_ports -v 核對實際 USB ID，指定 port。WSL 或容器必須先看得到裝置|
|Permission denied 或埠忙碌|核對裝置擁有群組與目前使用者權限。關閉 Serial Monitor、獨立測試工具、其他占用同一埠的節點|
|開埠成功但握手逾時|確認新版韌體、115200、LF。啟動後預留 2 秒給 Arduino 重置。舊程式 9600 與 INFO 輸出不相容|
|收到 NOT_CONNECTED|板子剛重啟或 Watchdog 已逾時。節點會重新同步，手動測試則先發 SYS,1,HELLO|
|感測器未更新|檢查 YAML 是否為 0.0，再檢查 /diagnostics。DHT 預設 5 秒一筆。BMP 必須為 0x77 的 BMP280，LIS 為 0x19。接妥後重啟|
|看不到先前的輸出狀態|echo 加 --qos-durability transient_local，或呼叫 refresh_state。先確認 connected 為 true|
|OLED 顯示拒絕|限 ASCII 及換行，最多 16 欄 8 行。檢查 YAML 是否將換行解碼為預期內容|
|反覆斷線|查看 timeout、invalid、errors 和 age_sec。檢查連接線、供電、I²C、裝置 Reset 或過高輪詢頻率。中斷期間的命令不會保留|
|Service busy|上一個管理服務尚未完成。等待回覆再操作，部分失敗後可用 refresh_state 核對|
|無法修改參數|套件設定為唯讀，請改 YAML 並重新啟動|

若排查時需隔離 ROS 層，先停止節點，再依 [測試指南](testing.md) 使用序列工具。
