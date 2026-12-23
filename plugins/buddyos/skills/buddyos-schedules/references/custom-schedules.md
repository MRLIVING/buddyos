# 自己加或改排程（buddyos-schedules）

> 這份是 `buddyos-schedules` 的 SKILL.md 拆出來的段落，原文照搬。文中講「上面」「開始前」「做法」「步驟」「第 N 步」指的是 SKILL.md 那幾段；「自己加或改排程」「一次性提醒」「升級時對齊每小時日誌」「升級時改每週回顧的時間」「從舊助理搬過來」「Codex 路徑」「退路」各在 `references/` 底下（SKILL.md「做法」最後有一張索引）。

## 自己加或改排程
使用者要的是上面四個以外的排程（例如「每天早上幫我整理信」），或要改、關某個排程時。

記憶整理、wiki 整理預設不建排程（使用者說「整理記憶」「整理 wiki」才跑）；使用者要它定時跑 → 照下面「加一個新的」建，步驟檔用已經在的 `000_Agent/workflows/memory-tidy.md`、`wiki-lint.md`，`<名字>` 用 `memory-tidy`、`wiki-lint`，時段照使用者說的。

**加一個新的**：
1. 步驟先寫成助理資料夾裡的 `000_Agent/workflows/<名字>.md`；已經有對應的 workflow 就直接用。
2. Routine 的 `prompt` 只寫成跟每週回顧、每小時日誌、早安整理同格式的指路卡：先讀「<位置>/AGENTS.md」，再讀「<位置>/000_Agent/workflows/<名字>.md」照做，裡面的路徑一律加「<位置>/」前綴。步驟不寫進 `prompt`。
3. `taskId` 用 `<名字>-<代號>`（`<代號>` 照第 3 步算）；`title` 帶助理名字，例如 `每天整理信（<助理名字>）`。
4. 建好在 `000_Agent/memory/MEMORY.md`「排程：」那行的括號裡補上這個 `taskId`。
5. 跟使用者說時一律講「左邊的 Routines（排程）」，請他按一次「Run now（立即執行）」。

**改或關一個已經有的**（關掉、打開每週回顧照 `000_Agent/workflows/weekly-review.md`「關掉、打開每週回顧」，也是同一套）：
1. 先搜尋可用的工具（可能要先載入才看得到），有 `mcp__scheduled-tasks__list_scheduled_tasks` 就列一次，照 `taskId`（`<名字>-<代號>`）找；找不到再照 `title` 找，用 Read 讀它的 `path`，prompt 裡寫的位置是這個助理資料夾才算，別的資料夾的不動。
2. 用 `mcp__scheduled-tasks__update_scheduled_task` 改：改時段就改 `cronExpression`；改步驟就改 `000_Agent/workflows/<名字>.md`，`prompt` 照舊是指路卡、不用動；**關 = `enabled: false`**，打開 = `enabled: true`。**不刪**（不用 `delete_scheduled_task`）。
3. 這個工具不在預先允許的清單裡，會跳一次允許視窗，先說「如果有跳出允許的審核視窗，是要改（或關掉）<那個排程> 的排程，請按允許。」
4. 改完說一句改了什麼；關掉的加一句「想再打開跟我說，或直接在左邊的 Routines（排程）裡打開。」搜過還是沒有這個工具、找不到、或被擋 → 照「退路」第 1 點，照實說一句，不換方法繞過。
