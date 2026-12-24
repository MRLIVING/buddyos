# 000_Agent — 助理自己的東西

一句話：助理做事需要的身分、記憶、你自己的技能和固定流程的入口都放這裡。平常不用動，助理會自己讀、自己寫。

> 這個資料夾的規則看這裡，你和助理都照這份。基本規矩和「遇到什麼先讀什麼」在根目錄 `AGENTS.md`。這裡的檔名一律用英文。
>
> 基本規矩的細節（`company.md`、`safety.md` 刪檔搬檔存檔點備份、`memory.md` 索引日誌日記每週回顧、`self-improve.md` 被糾正之後、`record-format.md` 記錄格式）不在這個資料夾，跟著 buddyos plugin 走（plugin 的 `buddyos` skill 的 `rules/`），plugin 更新就換新；這裡沒有 `rules/`。說明裡寫到 `000_Agent/rules/<檔>` 的，就是 plugin 裡同名的那份。

## 放什麼

| 子資料夾 | 用途 |
|---|---|
| `profile/` | 你是誰、助理是誰。`user.md` 你是誰（稱呼、工作、最想幫忙的事、日記）；`soul.md` 助理是誰（名字、講話方式；最上面幾行第一次見面時助理會問你、幫你填：講話方式（下一行是它展開成的幾條具體規則）、名字，並補上「你是誰的專屬助理」「自稱」「對主人的稱呼」三行）。這兩份助理每次開場都讀。另外兩份用到才讀：`writing-style.md` 你寫給別人的東西的習慣（幫你寫回信、文案時讀）；`working-style.md` 怎麼跟你合作、幫你寫東西、長的東西怎麼給（內建預設寫法，可改可刪）。四份都是你的，升級不會蓋掉，想寫什麼都可以 |
| `memory/` | 記憶分 2 層：`MEMORY.md`（索引，開場就讀；底下掛 `feedback_*.md` 被糾正或肯定的做法）＋ `daily/`（每日日誌，摘要由每小時排程和收工時寫）。這格只放 `MEMORY.md`、`參考資料清單.md`（`200_Reference/` 每份檔一句話，索引只留一行指到這份）、`daily/`、`feedback_*.md`（還有記憶整理〔說「整理記憶」時〕自己建的 `tidy/` 報告、`archive/` 封存；索引太長時搬出來的長清單也放這裡、索引留一行指過去），不自創其他檔名開頭（以前的 `reference_*.md` 改放 `200_Reference/`）。人跟事的關係（誰負責什麼）、同事的叫法寫在 `200_Reference/人名對照.md`；東西在哪、參考的文章和網站寫在 `200_Reference/` |
| `knowledge/` | 穩定的索引。目前只有 `REPOS.md`：你平常放東西的資料夾（常用工作目錄）、那些資料夾第一層的快查表、所有專案去哪找的總清單（一個專案一行，細節看 `400_Project/<專案>/README.md` 的名片）。怎麼找、怎麼改照 `400_Project/README.md`；升級不會蓋掉 |
| `skills/` | 你自己的技能：一個 SOP 一個資料夾，`skills/<名字>/SKILL.md`（開頭要有 `name`、`description`）。剛建好只有 `README.md`：內建的 skill（建助理、記東西、收工、早安、待辦這些）都在 buddyos plugin 裡，不放這裡。這裡是你自己 skill 唯一的母版，Claude、Codex 透過你電腦上的全域捷徑（`~/.claude/skills/<名字>`、`~/.agents/skills/<名字>`）讀到這裡；新寫的 skill 打一次 `/buddyos-upgrade` 才會有捷徑（名字以 `-custom` 結尾的不建）。細節看 `skills/README.md` |
| `workflows/` | 固定流程的入口：8 份一行的指路檔（`wrapup.md`、`journal.md`、`morning.md`、`weekly-review.md`、`daily-log.md`、`schedules.md`、`memory-tidy.md`、`wiki-lint.md`），各指到 plugin 裡對應的 skill，做法跟著 plugin 更新；聽到觸發詞（例如「收工」「寫日記」）或打 `/wrapup`、`/journal`、`/weekly-review`、`/morning` 就照做。`schedules.md` 建每小時日誌、每週回顧、早安整理、每小時整理訊息四個排程（建排程時另外補一份 `incoming.md` 給整理訊息用），也管只跑一次的提醒；`personal/` 放你要早安、整理訊息、收工、每週回顧多做的段落。細節看 `workflows/README.md` |
| `config/` | 你自己的設定。寄出關卡的白名單 `outbound-allow.txt`：列在這裡的 Chat 對話，助理不經確認就能發（排程和你在看時都一樣；剛建好是空的），和寄出設定 `outbound-domains.json`。助理不能改，要加自己改；升級不會蓋掉（白名單只換開頭的範本說明，你加的對話不動）。細節看 `config/README.md` |
| `logs/` | 程式自動寫的紀錄。`outbound/` 是寄出關卡的稽核紀錄，一個月一檔：助理每次要寄信、轉寄、分享、發 Chat、發行事曆邀請都記一筆（收件人只記遮過的，內容只記長度）。助理不能改。細節看 `logs/README.md` |
| `scripts/` | 助理自動跑的小程式（開場提醒每週回顧、提醒建排程、記憶索引超過 5000 字時提醒瘦身、指令執行前攔 rm 這類刪檔指令、寄出關卡 `hooks/outbound-gate.sh`（寄信、轉寄、分享、發 Chat、行事曆邀請執行前先看一次：排程跑的一律擋、你在看的跳確認框，Codex 沒有確認框，你在場時寄信和回信直接放行、其他擋）、建或改 Routine（排程）前沒讀過 `workflows/schedules.md` 就擋、對話快滿時提醒收工；日誌摘要和自動存檔由每小時排程做，見 `workflows/daily-log.md`），和備份程式 `backup.sh`（每小時排程呼叫它推到你自己 GitHub 的私有 repo，推之前會檢查 repo 對不對、有沒有密碼金鑰檔）、`daily-log/has-new.sh`（每小時日誌先跑它看有沒有新對話，沒有就由它收尾、排程直接結束，省用量；Windows 沒有 bash 時跑同一套的 `has-new.py`）、待辦程式 `todo/todo.py`（記、做完、列待辦，產生待辦總表；規則在同資料夾的 `FORMAT.md`）、Ask_God 程式 `ask_god/ask.py`（要你回答的問題：建、答、列，產生 `100_Todo/Ask_God.md`；規則在同資料夾的 `FORMAT.md`）。不用動，升級時會換新 |

## 不放什麼

- 手上正在做的事（放 `100_Todo/`；屬於某個專案的放 `400_Project/<專案>/`）
- 還沒整理的知識（放 `200_Reference/`）
- 你自己的日記（放 `300_Journal/`：選配，建助理時選了日記才有）

## 兩個例子

- 你說「回覆不要那麼長」→ 助理記到 `memory/feedback_reply_length.md`
- 你說「週報在這個 Sheet」→ 不記在這裡，助理記到 `200_Reference/週報位置.md`（只記位置，不抄內容）
