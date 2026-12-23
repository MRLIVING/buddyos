# 04 做第一個 skill：把常做的事變成助理的 SOP

## 目錄

- 一句話 · skill 跟記憶差在哪 · 跑完你會得到什麼 · 怎麼開始
- 給 AI 的執行規則：先判斷值不值得做 · 訪談（最多 3 題） · 寫 skill 的規則 · 每一步的檢查 · 卡住時怎麼辦 · 禁區
- 做 skill 用 skill-creator · 常見問題

## 一句話

skill 就是一份寫好的做事步驟（SOP）。同一件事做了 3 次（含）以上，或被你糾正過一次，就叫助理把做法寫成 skill，放進 `000_Agent/skills/<名字>/`。下次遇到同樣的事，它就照這份做，不用你再教。

前提：已經跑過 01 建助理（見 SKILL.md「參考檔一覽」），助理建好了。

## skill 跟記憶差在哪

用例子講最快：

| 你說的 | 它會變成 |
|---|---|
| 「回覆不要那麼長」 | 一條記憶（`feedback_`）：以後講話短一點 |
| 「這款沙發不能水洗」 | 一筆知識（`200_Reference/`） |
| 「每週一整理上週廣告數字：先抓 Sheet、算三個數、照這個格式寫」 | **一個 skill**：一整套步驟 |

記憶是「一句話的規矩或事實」，skill 是「一整套做法」。一個詞串好幾個 skill 的，叫 workflow（例如「收工」），那是另一回事。

skill 長什麼樣、放在哪、範本內建了哪幾個，你的助理資料夾裡 `000_Agent/skills/README.md` 有寫，以那份為準。助理寫 skill 之前會先讀它。

## 跑完你會得到什麼

- `000_Agent/skills/` 底下多一個你自己的 skill 資料夾。
- 那個 skill 的說明寫清楚「什麼時候用、什麼時候不要用」。
- 在新對話裡講一句話，它就會照這份 skill 做事。

## 怎麼開始

剛做完一件事、覺得「下次還會再做」的時候，直接在同一個對話裡跟助理說，例如：

```text
我想把剛剛這件事做成 skill。
寫之前先用三句話告訴我：skill 叫什麼名字、什麼時候會用到、步驟有哪幾步。我說好再寫。
```

## 給 AI 的執行規則

### 先判斷值不值得做

- 這件事只會做一次 → 不做 skill，告訴使用者「這個做一次就好，不用做成 skill」。
- 只是一句規矩（例如語氣、長度）→ 不做 skill，當成記憶記進 `feedback_`。
- 有固定步驟、會重複做 → 做 skill。

### 訪談（一次一題，最多 3 題）

能從剛剛的對話看出來的就不要問。看不出來才問：

1. 這件事通常什麼時候做？你會怎麼開口叫我做？（決定觸發詞）
2. 有沒有哪一步你特別在意、做錯會很麻煩？（寫成檢查點）
3. 什麼情況**不要**用這個 skill？（避免亂觸發）

### 寫 skill 的規則

- **用 skill-creator 做，做的時候照下面這些規則**（位置、命名、`description`、訪談、三句話確認、禁區都一樣）。skill-creator 的預設跟這裡不一樣時，照這裡。叫不到 skill-creator 的處理見下面「做 skill 用 skill-creator」段。
- **寫之前先讀 `000_Agent/skills/README.md`**。skill 的格式、範本內建哪幾個，以它為準；它跟下面寫的不一樣時，照 README，並告訴使用者「說明跟資料夾裡的不一樣，我照資料夾的」。
- 位置：`000_Agent/skills/<名字>/SKILL.md`（來源：`000_Agent/skills/README.md`「放在哪」、plugin 的 `buddyos-remember`「其他東西放哪」）。一個 skill 一個資料夾，不要自己開新的上層資料夾。Claude、Codex 是透過家目錄的全域捷徑（`~/.claude/skills/<名字>`、`~/.agents/skills/<名字>`）讀到這裡的，不用另外放；新 skill 寫好後請使用者打一次 `/buddyos-upgrade`，捷徑才會多這一條，寫好當場就能用的話是因為同一個資料夾已經在讀，不用特別解釋。例外：名字以 `-custom` 結尾的（內建 skill 的自己版本，例 `buddyos-todo-custom`）不建全域捷徑，只給內建 skill 的開關照路徑讀，不用請使用者打升級。別人給的、下載的 skill 也一樣放這裡（基本規矩 7），照 `000_Agent/skills/README.md`「裝別人給的 skill」做，不把實體資料夾直接放進 `~/.claude/skills/`。
- 名字：小寫英文加連字號，例如 `weekly-report`。已定（2026-10-26 維護者「全換」，取代 10-11 與 10-26 早上「現有 skill 不改名」）：plugin 內建的 skill 一律加前綴——建、管助理的用 `buddyos-`（`buddyos-create`、`buddyos-setup`、`buddyos-preflight`、`buddyos-schedules`、`buddyos-feedback`、`buddyos-rename`）；助理每天用的用 `buddyos-`（`buddyos` 本身，和 `buddyos-remember`、`buddyos-wrapup`、`buddyos-morning`、`buddyos-journal`、`buddyos-weekly`、`buddyos-lesson`、`buddyos-daily-log`、`buddyos-meeting`、`buddyos-incoming`）。使用者照舊講觸發詞、或在助理資料夾打 `/wrapup` 這類短指令（`/` 指令名和 `000_Agent/workflows/` 的指路檔名不改），不用記 skill 名。自己養的不加前綴（`buddyos-` 留給 plugin 內建的，免得撞名）。
- 開頭一定要有：
  ```
  ---
  name: weekly-report
  description: 寫週報。使用者說「寫週報」「整理這週」時用。只是問進度時不要用。
  ---
  ```
- `description` 寫三件事：什麼時候用、觸發詞、什麼時候不要用。助理靠這段決定要不要叫它，寫不清楚就叫不到。
- 內文用編號步驟，每步一句。要讀的資料寫清楚在哪（例如 `200_Reference/` 的哪個檔、哪個 Sheet）。
- 用繁體中文寫。
- 不要把資料本身抄進 skill。資料已經有地方放的，只寫「去哪裡讀」。

### 每一步的檢查

1. 寫之前先用三句話跟使用者確認名字、時機、步驟，使用者說好才寫。
2. 寫完用 Read 讀一次，確認開頭的 `name`、`description` 格式正確。
3. 請使用者**開新對話**，用他平常的說法叫一次，看會不會用到這個 skill。
4. 叫不到 → 先改 `description`（多加他實際會講的話），再試一次。

### 卡住時怎麼辦

- 寫檔時跳視窗問能不能寫 → 範本已預先允許寫 `000_Agent/skills/`（來源：`.claude/settings.json` 的 `Write(000_Agent/skills/**)`），新建 skill 通常不會跳。還是跳了，照同一條原則請使用者判斷：助理要改**這個助理資料夾裡**的檔 → 按允許；要用 `rm` 這類指令刪檔，或要碰這個資料夾**以外**的東西 → 按拒絕（視窗裡是 `/usr/bin/trash` 或 `SendToRecycleBin`、而且是他剛說好要清的那幾個 → 按允許），不確定就截圖問維護者。一直跳多半是沒按信任，請他重開資料夾按信任。
- 新 skill 叫不到 → 待驗：Code 分頁要不要開新對話才會看到新 skill。先請使用者開新對話再試。
- 使用者電腦上裝了很多 skill → 清單太長時說明會被截掉（大約超過 3 萬字），新 skill 可能被擠掉。告訴使用者這個可能，請他直接說「我要回報問題」（也可以打 `/buddyos-feedback`）。

### 禁區

- 不刪、不覆蓋現有的 skill。要改現有 skill，先講要改哪裡，使用者同意才改。
- 不改 `buddyos-setup`、`buddyos-remember` 這兩個框架本身用的 skill。
- skill 裡不准寫帳號、密碼、token、客戶個資。

## 做 skill 用 skill-creator

做 skill 一律叫 skill-creator 來做（Anthropic 出的做 skill 工具），它會幫忙測、幫忙改 `description`。做的時候仍照上面「給 AI 的執行規則」。

- Claude 預設就有 skill-creator，不用另外裝。
- 叫不到 skill-creator → 退回照本檔的規則自己寫，寫完告訴使用者「沒叫到 skill-creator，我照規則手寫的」，並請他說「我要回報問題」（也可以打 `/buddyos-feedback`）。

另外提醒：預設的 `buddyos-lesson` skill 是把「這次被糾正的地方」寫成規則，它**不會**產出新的 skill，兩個不要搞混。

## 常見問題

**Q：一定要我自己寫 SKILL.md 嗎？**
不用，也不建議。叫助理寫，你只要確認它講的步驟對不對。

**Q：什麼時候該做 skill？**
同一件事做了 3 次（含）以上，或你糾正過它一次同樣的事。只做一次的不用。

**Q：skill 寫錯了怎麼辦？**
跟它說「weekly-report 第 2 步改成……」，它會改。

**Q：skill 越來越多會不會亂？**
一個做法一個資料夾，名字取清楚就不會。真的太多，叫它列出所有 skill 給你看，用不到的照 刪檔的規矩（safe-delete，見 SKILL.md「參考檔一覽」）：它列清單、你說好它就搬進垃圾桶。
