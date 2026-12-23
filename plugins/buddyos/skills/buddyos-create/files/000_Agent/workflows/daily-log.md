# 每小時日誌（指路檔：做法在 buddyos plugin 的 buddyos-daily-log skill）

## 步驟
0. **先跑程式看有沒有新對話**：用 Bash 原樣跑 `bash 000_Agent/scripts/daily-log/has-new.sh "<位置>"`（`<位置>` 換成排程 prompt 給的助理資料夾；排程的工作資料夾就是助理資料夾）。Windows 用 PowerShell 跑指令、沒有 bash 時，改跑 `py 000_Agent/scripts/daily-log/has-new.py "<位置>"`（沒有 py 換 python），輸出一樣。輸出第一行是 `NONE` → 程式已經把這次收尾做完，**到這裡結束**：不叫 skill、不讀任何檔、不回報。第一行是 `RUN` → 往下做第 1 步，叫 skill 時跟它說「has-new 已經跑過」並把輸出原樣帶上（skill 不再跑第二次）。程式不在或跑不起來 → 直接做第 1 步。
1. Claude 用 Skill 叫 `buddyos-daily-log` skill（`buddyos:buddyos-daily-log`）；Codex 叫 `$buddyos-daily-log`。照那個 skill 做，裡面寫的路徑一律加這個助理資料夾的位置當前綴（排程 prompt 給的位置就是助理資料夾）。
2. 叫不到 → 照實說「buddyos plugin 沒裝或沒開，讀不到每小時日誌的做法」，不自己編步驟。
