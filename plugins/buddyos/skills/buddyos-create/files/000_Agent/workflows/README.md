# workflows/ — 固定流程

一句話：你打一個 `/` 指令（例如 `/wrapup`），或說一個觸發詞（例如「收工」），助理就讀這裡對應的檔，照裡面的步驟做。

- **skills**：某類工作怎麼做（一個 SOP）
- **workflows**：固定時間做的一串步驟，可以用到好幾個 skill

範本放的 8 份（`wrapup.md`、`journal.md`、`morning.md`、`weekly-review.md`、`daily-log.md`、`schedules.md`、`memory-tidy.md`、`wiki-lint.md`）都是一行的指路檔：步驟不寫在這裡，寫在 buddyos plugin 對應的 skill，跟著 plugin 更新；升級時這 8 份會整份換新。建排程時會另外補一份 `incoming.md`（整理訊息的指路檔），升級不動它。`personal/` 放你自己的加段。

## 怎麼啟動

兩種叫法都可以，效果一樣：

- **打 `/` 指令**：在 Claude 對話框打 `/wrapup`、`/journal`、`/weekly-review`、`/morning`。指令檔在 `.claude/commands/`，裡面只有一行，指到這裡的 workflow（安裝、升級時放好）。Codex 沒有這種指令，Codex 那邊講觸發詞。
- **講觸發詞**：直接說「收工」「寫日記」「早安」。

完整對照表在 buddyos plugin 的基本規矩（buddyos skill 規矩資料夾裡的 `triggers.md`）；你自己加的觸發詞寫在根目錄 `AGENTS.md` 檔尾「我的 NEVER／ALWAYS 清單」。目前有：

| 觸發詞 | `/` 指令 | 檔案 |
|---|---|---|
| 收工（另有「收工 詳細」） | `/wrapup` | `wrapup.md`（預設精簡：只講還沒做完的事、下一步、學到什麼，都沒有就一句道別；說「收工 詳細」這次顯示完整的，`000_Agent/profile/user.md` 的 `- 收工：` 改成「詳細」就一直顯示完整的） |
| 寫日記／日記（另有「日記先不要了」） | `/journal` | `journal.md`（只在建助理時選了寫日記才用；說「日記先不要了」就關掉） |
| 每週回顧（另有「關掉每週回顧」「打開每週回顧」） | `/weekly-review` | `weekly-review.md`（平常由每週排程或開場提醒自動帶起來，不用自己叫） |
| 早安／今天有什麼 | `/morning` | `morning.md`（今天的行程、重要未讀信、待辦，只讀；行事曆、信箱沒接就跳過那段） |
| 建排程／重建排程／建、改、關任何 Routine／「週四三點提醒我…」 | （沒有） | `schedules.md`（建每小時日誌、每週回顧、早安整理、每小時整理訊息這四個排程；第一次在助理資料夾開對話時開場會自動帶起來，不用自己叫。要加、改、關別的 Routine，或在某個時間點提醒你一次（記一筆待辦＋一個只跑一次的提醒），也先讀這份，沒讀過 hook 會擋） |

另外 `daily-log.md` 是每小時日誌排程每次跑的步驟，沒有觸發詞、也沒有 `/` 指令，排程自己會讀。

`memory-tidy.md`（記憶整理）、`wiki-lint.md`（wiki 整理）沒有 `/` 指令，也不預設排程；說「整理記憶」「整理 wiki」才跑。

## 想讓早安、收工這些多做一段

跟助理說「早安多一段…」「收工時幫我對一次今天清單」「每週回顧多列…」，它會寫進 `personal/<流程>.md`（早安、整理訊息、收工、每週回顧四個流程），跑那個流程時才讀。不寫在 `AGENTS.md`：那裡每次對話都讀，只在某個流程用的放那裡會把每次都要守的規則淹掉。細節看 `personal/README.md`。

## 想新增一個

把步驟講給助理聽，請它寫成 `000_Agent/workflows/<名字>.md`，並在 `AGENTS.md` 檔尾「我的 NEVER／ALWAYS 清單」加一行觸發詞（例：`- 觸發詞「週報」→ 讀 000_Agent/workflows/weekly.md 照做`）。上面那張對照表在基本規則段裡，升級時會被覆蓋，不要改它。

要 `/` 指令的話，請助理在 `.claude/commands/<名字>.md` 放一個檔，內容一行指到 workflow（例：`讀取並執行工作流：000_Agent/workflows/weekly.md`），之後打 `/<名字>` 就會跑。升級只換 `/wrapup`、`/journal`、`/weekly-review`、`/morning` 這幾個，你自己加的不會動。
