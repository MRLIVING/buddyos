---
name: buddyos-create
description: 幫使用者建立自己的 個人助理：看資料夾狀況安裝、問 6 題建好，也能把舊助理的資料整理進新的。使用者說「建立助理」「建立我的助理」「建助理」「我要建立我的助理」「上次沒建完」「把舊助理的資料搬過來」或打 /buddyos-create 時一定要用；建好之後要「接專案」「做 skill」「接行事曆／信箱／雲端硬碟」「搬資料夾、換電腦」也用。進階（工程使用者）：說「Codex 沒反應」「Codex 讀不到」「Codex sync」「檢查 Codex」「ChatGPT 那邊缺什麼」，或助理在 Codex 裡不認得人、被檔案工具擋下來時，照 `references/08-use-with-codex.md` 逐項健檢 Codex。就算沒講「助理」兩個字，只要是要從頭建一個自己的助理就適用。不適用：已經建好的助理要升級，使用者說「升級助理」「檢查助理版本」（buddyos-upgrade）；只想檢查電腦能不能建助理（buddyos-preflight）。
allowed-tools:
  - Bash(bash "${CLAUDE_SKILL_DIR}/scripts/install.sh" *)
  - mcp__scheduled-tasks__create_scheduled_task
---

# 建立我的助理（buddyos-create）

skill 資料夾在 `${CLAUDE_SKILL_DIR}`。安裝腳本是 `${CLAUDE_SKILL_DIR}/scripts/install.sh`，playbook 在 `${CLAUDE_SKILL_DIR}/references/`。

如果上面的路徑沒有被換成實際路徑（例如在 Codex 裡，看到的還是 `${CLAUDE_SKILL_DIR}` 這幾個字），skill 資料夾就是這份 SKILL.md 所在的資料夾。Codex 裡叫用這個 skill 的方式是 `$buddyos-create`。

**說明裡寫的位置**：`references/`、`buddyos-preflight/checklist.md` 寫到下面這些位置時，改讀右邊：

| 寫的是 | 改讀 |
|---|---|
| `000_Agent/rules/safety.md`、`memory.md`、`self-improve.md`（或 `files/000_Agent/rules/…`） | `${CLAUDE_SKILL_DIR}/../buddyos/rules/` 底下同名的檔 |
| `AGENTS.md` 基本規則段（START～END）的內容 | `${CLAUDE_SKILL_DIR}/../buddyos/rules/company.md`（助理資料夾 AGENTS.md 的基本規則段只剩一句「先叫 buddyos skill」） |
| `000_Agent/skills/setup/SKILL.md`（含 `<位置>/000_Agent/skills/setup/SKILL.md`） | `${CLAUDE_SKILL_DIR}/../buddyos-setup/SKILL.md`（plugin 的 `buddyos-setup` skill） |
| `000_Agent/skills/remember/`、`lesson/` | plugin 的 `buddyos-remember`、`buddyos-lesson` skill |
| `000_Agent/workflows/wrapup.md`、`journal.md`、`morning.md`、`weekly-review.md`、`daily-log.md`、`schedules.md`、`memory-tidy.md`、`wiki-lint.md` 的步驟 | plugin 對應的 skill（照基本規矩 `${CLAUDE_SKILL_DIR}/../buddyos/rules/paths.md`（說明裡寫的位置）：`buddyos-wrapup`、`buddyos-journal`、`buddyos-morning`、`buddyos-weekly`、`buddyos-daily-log`、`buddyos-schedules`、`buddyos-memory-tidy`、`buddyos-wiki-lint`，在 `${CLAUDE_SKILL_DIR}/../<skill 名>/SKILL.md`）；助理資料夾裡那份只剩指路檔。建、改排程前照樣先用 Read 讀助理資料夾的 `000_Agent/workflows/schedules.md`（關卡要看到讀過它） |

助理資料夾的位置另外記在家目錄的 `~/.buddyos/home`（安裝、升級時寫；一行絕對路徑），plugin 的 skill 和 hook 靠它在別的資料夾找到助理。

先看要讀哪一份：
- 目前資料夾已經是助理（底下有 `000_Agent`），而且使用者要的是建、升級以外的事（接專案、做 skill、接行事曆／信箱這類外部工具、先想清楚再動手、搬資料夾或換電腦、用 Codex、刪檔的規矩）→ 不走 01。照下面「參考檔一覽」找對應的那份（02～09、safe-delete），直接讀那份照做。
- 使用者說「Codex 沒反應」「Codex 讀不到」「Codex sync」「檢查 Codex」「ChatGPT 那邊缺什麼」，或助理在 Codex 裡不認得人、被檔案工具擋下來 → 讀 `${CLAUDE_SKILL_DIR}/references/08-use-with-codex.md`，照「給 AI 的執行規則」從頭到尾逐項檢查整個 Codex（先跑 `install.sh check`，再跑完表裡每一項，不挑著做），最後給一張健檢表（每項 ✓／✗、證據、建議）。
- 使用者在已經建好的助理資料夾說「把舊助理的資料搬過來」這類話（新助理接收舊助理）→ 不走 01，直接讀 `${CLAUDE_SKILL_DIR}/references/09-migrate-old-agent.md` 照做。
- 使用者要升級已經建好的助理（說「升級」「更新助理」「檢查版本」、打 `/buddyos-create 升級`，或 01 情況 2 問了要不要升級他說好）→ 不走 01，改用 Read 讀 `${CLAUDE_SKILL_DIR}/../buddyos-upgrade/SKILL.md`（同一個 plugin 的 `buddyos-upgrade`）照它做（它先檢查、列清單，使用者說好才升級，升級本身照樣跑這裡的 `install.sh upgrade`）。上次沒建完的照下一點接著建，不算升級。
- 其他（建助理、上次沒建完）→ **第一步先跑建助理前健檢**：用 Read 讀 `${CLAUDE_SKILL_DIR}/../buddyos-preflight/SKILL.md`（同一個 plugin 的 `buddyos-preflight`），照它做完；必過全部 ✓ 才往下，有必過沒過就照它說的停（手動升級擋資料夾狀態、Git 和 Python，其他項目只列出來，見 `checklist.md` 開頭）。通過之後依序讀 `${CLAUDE_SKILL_DIR}/references/00-setup.md`（只做「給 AI 的檢查」那段）→ `${CLAUDE_SKILL_DIR}/references/01-create.md`，照步驟做。不要跳步，不要憑印象。

## 參考檔一覽（何時讀）

都在 `${CLAUDE_SKILL_DIR}/references/`。參考檔之間互相提到時（寫「見 SKILL.md『參考檔一覽』」），一律回這張表找路徑再讀，不在參考檔裡一層層往下跳。

| 檔 | 簡稱 | 什麼時候讀 |
|---|---|---|
| `00-setup.md` | 00 準備電腦 | 建助理：健檢通過後先讀，只做「給 AI 的檢查」那段 |
| `01-create.md` | 01 建助理 | 建助理、上次沒建完、升級（`install.sh upgrade` 的情況 2）時，從頭讀到尾照做 |
| `02-folder-structure.md` | 02 資料夾結構 | 01 的 6 題答完要建選配資料夾時；使用者問「這些資料夾是做什麼的」「這種東西記在哪」時 |
| `03-project-intake.md` | 03 接專案 | 接專案：第一次整理、有新專案、專案換地方；buddyos-setup 接專案那步、02 和 09 講到專案名片與總清單時 |
| `04-skill-bootstrap.md` | 04 做 skill | 使用者要把常做的事做成 skill 時 |
| `05-tools.md` | 05 接外部工具 | 接 Gmail、行事曆、雲端硬碟這類連接器；健檢的 Gmail、行事曆沒過時 |
| `06-brainstorm.md` | 06 先想清楚 | 事情還模糊、要先一題一題問清楚時 |
| `07-move-agent-folder.md` | 07 搬資料夾 | 換電腦、搬助理資料夾、捷徑壞掉時 |
| `08-use-with-codex.md` | 08 用 Codex | Codex 沒反應、讀不到、要健檢 Codex 時 |
| `09-migrate-old-agent.md` | 09 接收舊助理 | 新助理要接收電腦上舊助理的資料時 |
| `safe-delete.md` | 刪檔的規矩 | 任何要刪使用者檔案的時候（先列清單、說好才搬進垃圾桶） |

`index.md` 是給人看的目錄（自動產生），做事照這張表就好。參考檔裡的「（來源：`files/…`）」是給維護的人對照用，做事時不用照著去讀那些檔。

## 底線（最高優先；playbook 讀不到時也照這幾條）
- 對使用者一律繁體中文、白話。
- 一次只問一題，問完就停、等他回答。
- 被擋就停：工具或權限擋下動作時，照實說被擋了什麼；不換寫法繞過，也不把指令交給使用者自己去跑。
- 不上網：不開瀏覽器、不上網搜尋「怎麼建助理」，只照 `references/` 裡的說明做。例外只有 GitHub：建助理前健檢在 Mac 幫使用者下載 GitHub 官方的 gh（先說檔名、來源、大小，使用者說好才下載）、帶使用者登入（`gh auth login --web` 會開瀏覽器請使用者自己登入），和 buddyos-setup 第 6.5 步照 `000_Agent/rules/safety.md`「備份到 GitHub」用 `gh` 建私有 repo、用 `000_Agent/scripts/backup.sh` 推上去。
- 先讀完再動手：建助理、升級時，00 和 01 兩份都從頭讀到尾，才開始做第一步；做別的事時，對應的那份從頭讀到尾再動手。
- 規劃模式先停：如果現在是規劃模式（Claude Code 的 plan mode、Codex 的 Plan 模式），安裝跑不了，先請使用者切回一般模式再繼續；不要在規劃模式裡說已經做完。
- 讀不到說明：先換個方式再讀一次（換用 Read 或 cat、確認路徑對不對）；還是讀不到，就說「我讀不到建助理的說明，請找維護者」然後停，不要自己憑印象建。
- 要解釋技術的東西時，先講結論；需要的話畫個簡短的 ASCII 圖。

## 建好之後
告訴使用者還能做這些事，之後想做直接跟我說：
- 想知道助理資料夾每一格放什麼、哪類事會記到哪，直接問我。（`references/02-folder-structure.md`）
- 把你正在做的專案接進來：說一下專案名稱和東西大概在哪，我幫你做一張專案名片，之後提到它就找得到。有新專案、專案換地方也一樣。（`references/03-project-intake.md`）
- 把常做的事做成 skill（固定的做事步驟），下次一句話就照做。（`references/04-skill-bootstrap.md`）
- 接 Gmail、行事曆、雲端硬碟這類外部工具：先看你已經能用哪些連接器，沒有的你自己授權，一次接一個。（`references/05-tools.md`）
- 每天早上 8 點半會自動做早安整理（今天的行程、未讀信、待辦，建排程時預設就排好）；想改時間或不要，直接跟我說「早安改成 9 點」「關掉早安整理」。（`000_Agent/workflows/schedules.md` 的「改或關一個已經有的」）
- 待辦一件一個檔：說「週五前要回廠商報價，幫我記一下」「報價回完了」「我有哪些待辦」，我用待辦程式記、標做完、對帳；Obsidian 打開 `100_Todo/00_待辦總表.md` 一頁看全部（只能看）。（`buddyos-todo`）
- 說「整理記憶」我會整理記憶（從日誌提煉、到期的重查、重複和打架的合併，只搬不刪，要你決定的放進 Ask_God）；說「整理 wiki」我會整理 `999_wiki/` 知識頁。不會自動排程跑；有整理報告的話，每週回顧會附上位置。（`buddyos-memory-tidy`、`buddyos-wiki-lint`）
- 要你回答、拍板的問題都放一個地方（Ask_God，`100_Todo/ask_god/`）：說「Ask_God」「有什麼要問我的」，我一次問一題，你答了我記下來、寫回相關的檔；開新對話時有題沒答我會提一句。（plugin 的 `buddyos-ask-god` skill）
- 整理會議記錄、校逐字稿、寫信提到同事，或問「大熊是誰」：我照你自己的 `200_Reference/人名對照.md` 對人名，對不上或撞名就標「待確認」不猜；你說的新叫法確認後記進你自己那份。（`buddyos-names`，測試版）
- 接好行事曆後，說「建會議」「下週四下午三點開週會」：我先查信、Chat、記錄有沒有談過，再照上次同類會議的格式建好、借會議室、加 Meet，受邀人用綽號也會先對成全名（對不上標待確認），列名字給你確認，你說好才寄；寄出後順手收掉講這場會的待辦。（`buddyos-meeting`）
- 接好 Chat、信箱後，平日上班時間我每小時看一次新的 Chat 和信：有人交代你事情就記成「［待確認］」待辦、講好時間的會先建［草稿］，不幫你回訊息；你在等別人回的待辦，對方回了我會記一行、改成「要討論」、放一題 Ask_God 問你下一步；想馬上看就說「看一下新訊息」。你說哪件「不是交辦」，我會記下來，之後照你說的修正。（`buddyos-incoming`）
- 備份到你自己 GitHub 的私有空間：建助理時接好的，每小時會自動備份；還沒接上（例如建助理時沒接成），跟我說「幫我備份到 GitHub」。（`000_Agent/rules/safety.md` 的「備份到 GitHub」）
- 事情還模糊時，先一題一題問清楚再動手。（`references/06-brainstorm.md`）
- 換電腦、搬資料夾時，檢查助理還完整。（`references/07-move-agent-folder.md`）
- 電腦上還有舊助理：把它的資料照新規則整理進這個新助理，舊的留著當備份。（`references/09-migrate-old-agent.md`）
- 進階功能：同一個助理資料夾也能用 Codex 開（工程使用者、選配）；說「Codex 沒反應」「Codex 讀不到」「Codex sync」「檢查 Codex」「ChatGPT 那邊缺什麼」就逐項檢查整個 Codex（9 項健檢）。（`references/08-use-with-codex.md`）
- 想幫我換名字，說「幫助理改名」「助理改叫 X」：我先看新名字會不會跟日常用語撞到，你定了再把該改的地方改乾淨。（`buddyos-rename`）
- 聽說 plugin 更新了、想確認助理是不是最新的，說「升級助理」或打 `/buddyos-upgrade`：我先把各個地方的版本、排程、Desktop 擴充都查一遍列給你看，你說好才升級。（`buddyos-upgrade`）
- 想確認電腦該裝的都裝好、該接的都接好（Code 分頁、GitHub、Gmail、行事曆……），說「健檢」或「檢查我的電腦」。（`buddyos-preflight`）
- 卡住、覺得難用，或有建議的話，直接跟我說「我要回報問題」，我會一題一題問你再幫你送出去（也可以打 /buddyos-feedback）。
