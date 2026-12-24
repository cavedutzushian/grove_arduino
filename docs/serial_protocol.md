# Grove Serial Protocol v1.0

115200 8N1，每個請求對應一行 ASCII 回覆，以 LF 結尾，也接受 CRLF。接收陣列 320 bytes，需保留 NUL。無校驗碼。主機一次只送一筆，ID 1–65535 循環，0 保留給無法配對的錯誤。HELLO 預設 1500 ms，最多重試兩次。GET DHT 預設 1000 ms，其他指令預設 200 ms，最多重試一次。每次重試使用新 ID。類型、ID 或裝置不符的行不能完成請求。

## 建立與結束連線

主機開埠後將連續失敗計數歸零，預設等待 3 秒，再清空啟動殘留資料並送 HELLO。首次握手時韌體先關燈、停蜂鳴器並清除自訂文字狀態，送完含換行的回覆才刷新 OLED。主機建立連線時收到 NEW 會預留 200 ms 供顯示更新，再查詢 LED、BUZZER、OLED。同步成功後才發布 connected=true。

|主機|Arduino|
|---|---|
|SYS,1,HELLO|SYS,1,HELLO,GROVE_BEGINNER,1.0,NEW|
|SYS,2,HELLO|SYS,2,HELLO,GROVE_BEGINNER,1.0|
|SYS,3,DISCONNECT|SYS,3,BYE|

首次連線或板子復位後第一次 HELLO 帶 NEW，進入 CONNECTED。已連線時 HELLO 保留自訂畫面及輸出。主機閒置 1 秒送 HELLO；板端連續 3 秒未收到有效指令即停止蜂鳴器、關 LED、退出自訂畫面。等待握手時 GET/SET 回覆 NOT_CONNECTED。收到該錯誤或保活回覆 NEW，主機會清空未送命令、重新握手、查詢三個輸出後再輪詢。

## 資料及控制

每列為一次獨立往返。表格以外的控制值會被拒絕。資料不加單位字串。

|主機|Arduino|欄位|
|---|---|---|
|GET,4,DHT|DATA,4,DHT,25.00,65.00|°C、%|
|GET,5,BMP|DATA,5,BMP,101325.00,0.00|Pa、m|
|GET,6,ADC|DATA,6,ADC,512,326,780|光線、聲音、旋鈕，各 0–1023|
|GET,7,BTN|DATA,7,BTN,1|0 放開、1 按下|
|GET,8,ACC|DATA,8,ACC,0.0000,0.0000,1.0000|XYZ，g|
|SET,9,LED,1|ACK,9,LED,1|0 或 1|
|SET,10,BUZZER,440|ACK,10,BUZZER,440|0 或 100–5000 Hz|
|SET,11,OLED,Hi, A\nB|ACK,11,OLED,Hi, A\nB|第一行 Hi, A，第二行 B|
|GET,12,LED|DATA,12,LED,1|LED 設定|
|GET,13,BUZZER|DATA,13,BUZZER,440|目前頻率|
|GET,14,OLED|DATA,14,OLED,Hi, A\nB|已接受的自訂內容|
|SET,15,OLED,|ACK,15,OLED,|恢復系統畫面，尾端逗號不可省略|

OLED 只切前三個逗號。文字中的反斜線編為雙反斜線，換行編為反斜線加 n。保留空白與逗號。只有下一個可列印字元會觸發折行，因此滿 16 字元緊接換行只換一行。每行最多 16 個可列印字元，共 8 行。解析及容量檢查成功才取代舊畫面。

## 錯誤

例如 SET,16,LED,5 會收到 ERR,16,OUT_OF_RANGE。有效 ERR 代表通訊正常，不自動重試。

|代碼|處理|
|---|---|
|NOT_CONNECTED|重建工作階段|
|UNKNOWN_COMMAND、UNKNOWN_DEVICE|檢查動詞或裝置名稱與大小寫|
|INVALID_FORMAT、INVALID_VALUE、OUT_OF_RANGE|檢查欄位、數字與範圍|
|SENSOR_INIT_FAIL、SENSOR_READ_FAIL|保留連線，該筆不發布|
|BUFFER_OVERFLOW|丟棄該行，縮短內容後重送|
|DISPLAY_OVERFLOW、INVALID_CHARACTER|檢查版面、ASCII 和跳脫|

若格式錯誤導致韌體無法取得 ID，會回傳 ERR,0。主機不將它配對給其他請求。
