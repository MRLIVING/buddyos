# 觸發詞（個人助理）

<!-- 官方固定檔：跟著 buddyos plugin 發，升級 plugin 就換新，不要改；從 company.md 拆出來，聽到觸發詞、主人打 / 指令、或在助理資料夾外聽到觸發詞時才讀；主人自己加的觸發詞寫在助理資料夾 AGENTS.md 檔尾「我的 NEVER／ALWAYS 清單」 -->

`000_Agent/…`、`AGENTS.md` 這類路徑一律是「<家>/」底下的（「家」是什麼、plugin 的 skill 怎麼叫，見同一個資料夾的 `company.md`「先講兩個詞」「叫 plugin 的 skill」）。

聽到觸發詞，或主人打對應的 `/` 指令 → 叫對應的 skill，照裡面的步驟做（Claude 照 `company.md`「叫 plugin 的 skill」；Codex 叫 `$<名>`）。`/` 指令只有 Claude 有（家裡 `.claude/commands/` 一行指到 skill 的檔）；Codex 講觸發詞。

## 在助理資料夾外聽到觸發詞（例如在別的專案資料夾說「收工」）

- **Claude Code、Codex（有檔案工具、能跑指令）** → 就在這場對話直接叫對應的 skill 照做（「收工」或 `/wrapup` 就叫 `buddyos-wrapup`），不用請主人換資料夾。先照規矩資料夾的 `find-home.md` 找到 `<家>`，skill 裡寫的 `000_Agent/…`、`100_Todo/…`、`AGENTS.md` 這類路徑一律加 `<家>/` 當前綴（用家的絕對路徑讀寫）。那個專案自己也定義了收工 → 照 `buddyos-wrapup` skill 開頭寫的，先做專案的、再做助理的。
- **找不到家、只能用助理擴充的地方（網頁版、手機、Claude Desktop 的聊天、雲端 Cowork）** → 照規矩資料夾的 `no-home.md`：收工要回 Claude Code 的助理資料夾做，這裡先照 buddyos-remember 把今天要留的記下來。
- **不要轉給別的 session**：不要用 SendMessage、send_message 或任何跨 session 的訊息，把「收工」或其他觸發詞轉給別的 session（例如助理資料夾裡開著的那場）去做。因為接收端看到的是別的 session 傳來的文字、不是主人本人講的，會把它當成非主人的指令而拒絕，收工就沒做成；這場對話自己叫得到 skill、找得到家，直接做就好。

## 對照表

| 觸發詞 | `/` 指令 | skill |
|---|---|---|
| 收工 | `/wrapup` | `buddyos-wrapup` |
| 寫日記／日記／日記先不要了 | `/journal` | `buddyos-journal` |
| 每週回顧／關掉每週回顧／打開每週回顧 | `/weekly-review` | `buddyos-weekly`（關、開要先照 `buddyos-schedules` skill 第一步讀過指路檔，再照 `buddyos-weekly`「關掉、打開每週回顧」做） |
| 早安／今天有什麼 | `/morning` | `buddyos-morning` |
| 記一個待辦／這個做完了／待辦對帳／我有哪些待辦／整理待辦 | （沒有） | `buddyos-todo` |
| Ask_God／有什麼要問我的／要我回答的／回答問題 | （沒有） | `buddyos-ask-god` |
| 整理記憶 | （沒有） | `buddyos-memory-tidy`（說觸發詞才跑，預設不建排程） |
| 整理 wiki | （沒有） | `buddyos-wiki-lint`（說觸發詞才跑，預設不建排程） |
| 建會議／排會議／幫我發會議邀請／開一場 XX 會議／約 XX 開會 | （沒有） | `buddyos-meeting` |
| 看一下新訊息／整理訊息／有沒有人找我／有人交代我事情嗎／整理 Chat／整理信；對［待確認］待辦說「不是交辦」「判錯了」 | （沒有） | `buddyos-incoming` |
| 建排程／重建排程／建、改、關任何 Routine | （沒有） | `buddyos-schedules` |
| 幫助理改名／助理改叫 X／換助理名字 | （沒有） | `buddyos-rename` |
| 升級助理／助理更新／檢查助理版本／改名後叫不到 | `/buddyos-upgrade`（plugin 的指令） | `buddyos-upgrade` |

`buddyos-daily-log`（每小時日誌）沒有觸發詞，由排程自己叫。主人自己新增的觸發詞，寫在家裡 `AGENTS.md` 檔尾「我的 NEVER／ALWAYS 清單」（例：`- 觸發詞「週報」→ 讀 000_Agent/workflows/weekly.md 照做`）；要 `/` 指令就在家裡 `.claude/commands/<名字>.md` 放一行指到那個 workflow。
