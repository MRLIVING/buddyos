# buddyos-office：辦公室（維護者看）

使用者說「建立我的辦公室」，助理照 [SKILL.md](SKILL.md) 的 10 步裝好：人資點名程式每 30 秒（Windows 每 1 分鐘）把點名結果寫成助理資料夾裡的 csv，使用者自己的私人 Artifact 用「BuddyOS 個人助理」擴充（0.7.1 以上）的 `read_note` 每 30 秒讀。不用 Google、不用登入、不花用量。

- 。以 11/3 原 Artifact＋原人資點名程式為底重寫的通用版（計畫與決定在 維護者助理資料夾的專案「agent 建立的方法」）。
- Codex 寫的本機版（同名、沒發版）封存，不搬它的規則。
- **Windows：資料夾位置已在一台 Windows 11 實機確認（11/5 使用者回報），其他步驟待驗**：那台 Claude 桌面 App 的資料夾在 `%LOCALAPPDATA%\Claude-Data\claude_<一串英數>\`。工作排程器、編碼、鎖在 Mac 上用 `tests/office/test_office_setup.py` 模擬過。
- Claude 資料夾（排程清單、擴充）建立時由 `install`／`locate` 在使用者電腦上搜出來、寫進設定檔，點名程式和 `ext` 照設定檔讀；設定檔已有有效值就保留。

## 寵物

**預設寵物，可改**：2 隻狗 Hero、迪迪（馬爾濟斯），3 隻貓 橘子、黑豆、花花。名字、品種、個性、毛色在 `assets/office_template.html` 的 `<script>` 開頭 `var PETS=[…]`，使用者想換成自己家的寵物改那裡、重產頁面就好；`id`、`kind`（dog／cat）不要改。

- 只在 1F，沿用員工的走路路線（不穿牆、不進會議室），畫在員工下面，擋不到名牌；點牠在右邊名片顯示名字、品種、現在在做什麼。偶爾睡沙發地毯（zZ）、狗會跟著 Boss、貓會坐上櫃子印表機。
- 地圖下方工具列：5 個勾選＋「隨機」（挑 1～5 隻），預設全開；記在這台裝置的 localStorage `officePets`。
- 上廁所：每隻約 5～10 分鐘一次。貓去茶水間的貓砂盆；狗大多去 Boss 辦公室的尿布墊，約兩成「失手」留在原地（最多 3 個），60～120 秒後找一位閒著的員工拿拖把來清（員工輪到做事、會報、下班就放下拖把換人）。
- 減少動態模式（`prefers-reduced-motion`）：不走路、不上廁所，各自固定擺放。
- 程式：`/* ===== PETS 寵物 開始 =====` 到 `結束` 一整段，外面搜「PETS 掛點」（CSS、工具列 div、`step()` 三處、點地圖、`showSel()`、`applyStaff()` 清選取，加上開頭的名單）。測試在 `tests/office/test_office_setup.py` 的 `Pets`。

## 檔案

| 檔 | 是什麼 |
|---|---|
| `SKILL.md` | 給助理照做：建立（10 步）、打開、辦公室壞了（排查表） |
| `scripts/office_setup.py` | 安裝小幫手：`detect`、`install`、`locate`、`schedule [--dry-run]`、`ext`、`check`（只用 Python 內建模組；都接 `--agent-dir`） |
| `scripts/roll_call.py` | 人資點名程式；`install` 抄進 `<家>/000_Agent/office/` 由定時執行跑（plugin 升級搬家也不會斷）。找 Claude 資料夾的共用邏輯（候選清單 `claude_app_dirs`、有上限的搜尋 `search_app_dirs`、`locate_claude`）也在這支，`office_setup.py` 匯入同一份 |
| `scripts/make_page.py` | 從範本產頁：填標題、csv 路徑、網址、打卡 QR；帶 `--url` 時把網址記進設定檔 `page_url` |
| `assets/office_template.html` | 頁面範本（`{{PAGE_TITLE}}`、`{{CSV_PATH}}`、`{{PAGE_URL}}`、`{{QR_SRC}}`） |

測試：toolkit 根目錄跑 `python3 plugins/buddyos/tests/office/test_office_setup.py -v`。

## 設定檔 `<家>/000_Agent/office/office_config.json`

| 欄位 | 必填 | 說明 |
|---|---|---|
| `agent_dir` | 是 | 助理資料夾絕對路徑 |
| `code` | 是 | 代號；排程 taskId 結尾是 `-<代號>` 的才算這位助理的員工 |
| `assistant_name`／`owner_name` | 是 | 從 `soul.md`「- 名字：」、`user.md`「- 稱呼：」讀；讀不到用「助理」「主人」 |
| `csv_path` | 是 | 固定 `000_Agent/office/office.csv`（頁面用 read_note 讀同一個路徑） |
| `company_in`／`company_out` | 否 | 固定班表，預設 `10:00`／`19:00`，使用者可改 |
| `interval_sec` | 否 | Mac 30、Windows 60（頁面判斷人資失聯用） |
| `page_url` | 否 | 發布後的頁面網址（`make_page.py --url` 寫入） |
| `state_dir` | 否 | 預設 Mac `~/.local/state/buddyos-office/<代號>`、Windows `%LOCALAPPDATA%\buddyos-office\<代號>` |
| `claude_sessions_dir` | 否 | 排程清單資料夾（`install`／`locate` 搜到就寫；原本有值、資料夾在就保留）。沒寫或資料夾不在才看候選：Mac `~/Library/Application Support/Claude*/claude-code-sessions`；Windows `%APPDATA%\Claude\…`、`%LOCALAPPDATA%\Packages\Claude*\LocalCache\Roaming\Claude\…`、`%LOCALAPPDATA%\Claude-Data\claude_*\…`（最後這個 11/5 實機確認） |
| `claude_extensions_dir` | 否 | 擴充資料夾 `Claude Extensions`（有 manifest name 是 `buddyos-mcp` 的那份）；寫法、保留規則同上，`ext --agent-dir` 照它讀 |
| `claude_projects_dir` | 否 | 對話紀錄資料夾；預設 `CLAUDE_CONFIG_DIR/projects` 或 `~/.claude/projects`（Windows `%USERPROFILE%\.claude\projects`） |

## 程式讀什麼（只讀）

1. **排程清單**：`claude-code-sessions/<帳號>/<組織>/scheduled-tasks.json` 的 `scheduledTasks`（`id`、`displayName`、`cronExpression`、`enabled`），同 id 用最近改過的那份。只收 `id` 結尾 `-<代號>`、有 cron 的重複排程；只有 `fireAt` 的一次性提醒不算員工。讀不到就退回看 `~/.claude/scheduled-tasks/` 有哪些資料夾（沒有啟用與時間資訊），csv 的 `schedule_note` 寫找過哪裡。
2. **對話紀錄**：只看時間、資料夾、排程標記、對話標題，不讀內容。正職找最近 15 天內最近一次執行；臨時工＝過去 60 分鐘有動靜的對話＋底下的 subagent；標題含「日記／journal」的進談心室。只掃 Claude 對話。
3. **專案名**：有 `000_Agent/knowledge/REPOS.md` 就照它，沒有用資料夾名；助理資料夾＝「<助理名>（助理）」。
4. **知識庫**：數 `999_wiki/` 的 .md 和 `200_Reference/` 的檔案數（10 分鐘重數一次）。
5. **傳真機**：有 `500_Messages/messages.db` 才唯讀數過去 60 分鐘的 Chat 筆數；沒有就不寫，頁面不畫傳真機。

排程短名 → 角色：`morning`→早安、`incoming`→訊息、`daily-log`→日誌、`todo-evening`→明天清單、`weekly-review`→每週回顧、`wiki-lint`→wiki 整理、`memory-tidy`→記憶整理、含 `journal`／`diary`→<助理名>日記；其他＝`other`（名字用排程顯示名去掉「（助理名）」）。停用的排程顯示休假、放茶水間。

## csv 欄位

UTF-8（不帶 BOM）、換行 `\n`、第一列表頭：`kind,id,name,role,enabled,days,times,shift,at,result,result_mail,result_chat,result_calendar,title,count,value`

| kind | 一列代表 | 用到的欄 |
|---|---|---|
| `meta` | 一個設定值 | `id`＝鍵、`value`＝值：`assistant`、`owner`、`code`、`generated_at`（台北 ISO）、`company_in`／`company_out`（一天第幾分鐘）、`interval_sec`、`schedule_source`（desktop／folders／none）、`schedule_note`、`platform`、`version` |
| `staff` | 一位員工（最後一列是人資） | `id`、`name`、`role`、`enabled`（1／0）、`days`（0＝週日）、`times`（一天第幾分鐘）、`shift`、`at`、`result`（訊息類放 `result_mail`／`result_chat`／`result_calendar`）、`title`＝負責什麼、`value`＝名牌字 |
| `temps` | 臨時工總覽 | `at`、`count` |
| `session` | 一場對話一間會議室（最多 60 場） | `name`＝專案名、`title`＝對話標題（最多 40 字）、`count`＝人數 |
| `talk` | 陪寫日記的對話 | `count` |
| `inbox` | 傳真機（有收 Chat 資料庫才寫） | `count` |
| `library` | 2F 知識庫 | `count`＝wiki 頁數、`value`＝參考資料份數、`at` |

## 頁面怎麼讀

- 宣告 `mcp`（只開 `host:BuddyOS_____` 的 `read_note`）、`db`（根目錄 read view／write admin；`checkins` read view／write owner；`checkins/{self}` write interact，只用來打卡）、`user`（`profile`、`email`）。完整 JSON 在 SKILL.md 第 8 步。
- `callTool("host:BuddyOS_____","read_note",{path:<csv_path>},{cache:false})`，成功後 30 秒再讀；頁面被隱藏回 `server_unavailable`（含 hidden）不算失敗。讀不到時地圖下方小字寫原因（排查表 A）。
