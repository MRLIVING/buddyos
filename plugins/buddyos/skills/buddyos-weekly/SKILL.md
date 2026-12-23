---
name: buddyos-weekly
description: 個人助理的每週回顧：整理最近 7 天做了什麼，讀助理資料夾的對話紀錄找被糾正的事、建議加的規則、要做成 skill 的事，並列出可以瘦身的規則、200_Reference 暫存區裡建議升級或刪掉的檔（只列不改）。使用者說「每週回顧」「關掉每週回顧」「打開每週回顧」、打 /weekly-review、開場提醒後使用者說好，或每週排程（weekly-review-代號）跑的時候使用。只在 Claude Code／Codex 用（要跑指令讀對話紀錄）。
---

# 每週回顧

## 開始前：讀規矩、找家

skill 資料夾在 `${CLAUDE_SKILL_DIR}`（沒被換成實際路徑時，例如在 Codex 裡，就是這份 SKILL.md 所在的資料夾）。

1. 這場對話還沒讀過基本規矩 → 用 Read 讀 `${CLAUDE_SKILL_DIR}/../buddyos/rules/company.md`，照著做；讀過就不用重讀。
2. 照 `${CLAUDE_SKILL_DIR}/../buddyos/rules/find-home.md` 找到助理資料夾（`<家>`）；找不到就照那份「沒有家」做，停。下面的 `<位置>` 就是 `<家>`（排程跑的時候是 prompt 給的路徑）。
3. 下面寫的 `000_Agent/…`、`100_Todo/…`、`200_Reference/…`、`400_Project/…`、`AGENTS.md` 這類路徑，一律是 `<家>/` 底下的；用 Bash 跑的指令先 `cd` 到 `<家>` 再跑，或把路徑寫完整。寫到 `000_Agent/rules/*.md`、`000_Agent/workflows/<名>.md`、`000_Agent/skills/{remember,lesson,setup}/` 的，照基本規矩 `${CLAUDE_SKILL_DIR}/../buddyos/rules/paths.md`（說明裡寫的位置）換成實際的位置（第 1 步的「先讀 `AGENTS.md`」＝讀 company.md 和 `<家>/AGENTS.md`）。
4. **個人加段**（主人要每週回顧多做的事）：用 Glob 看 `<家>/000_Agent/workflows/personal/weekly-review.md` 在不在；在 → 用 Read 讀，裡面每一條都跟下面的步驟一樣要做完，結果照第 8 步「個人加段」那點放進報告；不在 → 跳過這步。`AGENTS.md` 個人清單裡寫「每週回顧多一段…」這類的（舊寫法）也一樣照做。跟基本規矩衝突時照基本規矩。格式和為什麼放這裡，見 基本規矩 `${CLAUDE_SKILL_DIR}/../buddyos/rules/personal.md`。

## 做法

觸發詞：「每週回顧」。另外兩種情況也照這份做：
- 每週排程自動跑（第一次在助理資料夾開對話時照 `000_Agent/workflows/schedules.md` 排好的）。
- 開場提醒「上次回顧是 X 天前，要我現在幫你做一次每週回顧嗎？」，使用者說好。

一律繁體中文、白話、短句。

## 步驟
1. 先讀 `AGENTS.md`，照基本規則做事（刪檔只搬垃圾桶且先問、個資不寫進檔案、被擋就停）。再讀 `000_Agent/profile/user.md`、`000_Agent/profile/soul.md`、`000_Agent/memory/MEMORY.md`。（排程跑的時候是全新開始，一定要先讀；一般對話裡已經讀過就不用重讀。）
2. 拿日期和位置：
   - 用 `date +%F`（PowerShell：`Get-Date -Format yyyy-MM-dd`）拿今天日期，自己往回推 6 天，列出最近 7 天的日期（例：今天 2026-10-10 → 2026-10-04～2026-10-10）。組成 `<日期式>`：`2026-10-04,2026-10-05,2026-10-06,2026-10-07,2026-10-08,2026-10-09,2026-10-10`（逗號分開，中間不空格；對話紀錄的時間是 UTC，跟本地差幾小時沒關係）。
   - `<位置>`＝助理資料夾的完整路徑：排程跑的時候是 prompt 給的路徑；一般對話用 Bash 跑 `pwd`。下面的指令一律用 Bash 跑，`<位置>`、`<日期式>`、`<檔>` 換成實際的值。
   - `<對話工具>`＝`python3 "${CLAUDE_SKILL_DIR}/../buddyos-daily-log/scripts/chatlog.py"`（Windows 把 `python3` 換成 `py` 或 `python`）。下面列檔、找對話紀錄、抽字一律用它，不用 grep、find、sed：Windows 的 Codex 用 PowerShell 跑指令，沒有 grep、find 不一樣、`~` 和 `*.md` 不會展開；這支程式 Mac、Windows（PowerShell、Git Bash）同一行都能跑，輸出跟原本的 grep／find 一樣（跟每小時日誌共用同一支）。
3. 看日誌和最近的 feedback（照舊）：
   - `000_Agent/memory/daily/` 裡最近 7 天的日誌（檔名就是日期）。
   - `000_Agent/memory/` 裡最近 7 天新增或改過的 `feedback_` 開頭的檔：跑 `<對話工具> find 000_Agent/memory --maxdepth 1 --name 'feedback_*.md' --mtime -7` 列出來（看檔案修改時間），再一個一個讀。
4. 找最近 7 天、**只限這個助理資料夾**的對話紀錄。找法跟每小時日誌排程同一套（`000_Agent/workflows/daily-log.md` 第 4 步），只是把「`--newer .last-log`」換成「`--mtime -7`」：
   - **Claude**：跑 `ls ~/.claude/projects`，在清單裡找名字等於 `<位置>` 把英文字母和數字以外的字都換成 `-` 的那個資料夾（例：`/Users/xiaoming/Agent/my-agent` → `-Users-xiaoming-Agent-my-agent`）。要在清單裡真的看到才算，不要自己猜；找不到就跑 `<對話工具> cwd-files "<位置>"`（在 `~/.claude/projects/*/*.jsonl` 裡找 `"cwd":"<位置>"`，Windows 的 `C:\Users\…`、`/c/Users/…` 寫法都能比），看檔案在哪個資料夾。（Windows（維護者 2026-12-02 確認已驗）：先跑 `pwd -W` 拿 `C:/Users/...` 的寫法，`C:/Users/x/Agent` 換成 `C--Users-x-Agent`。）再跑 `<對話工具> find <那個資料夾> --maxdepth 1 --name '*.jsonl' --mtime -7`（只看第一層，不看 subagents）。
   - 跳過排程自己跑的對話：每個檔跑 `<對話工具> is-scheduled <檔>`（看第一則 `"type":"user"` 有沒有 `<scheduled-task`），印 `scheduled`（結束碼 0）就跳過。
   - **Codex**（待驗）：有 `~/.codex/sessions` 才看。跑 `<對話工具> find ~/.codex/sessions --name '*.jsonl' --mtime -7`（所有資料夾的對話都在這底下，不只助理的）。每個檔的第一行是 session_meta（很長，不要整行讀進來），跑 `<對話工具> field <檔> cwd thread_source --first-line`（只看第一行，一次印出兩個欄位）拿兩個欄位：`"thread_source"` 值是 subagent、guardian_review、automation 的跳過（子代理、自動審查、排程自己跑的），是 user、voice_chat 或沒有這個欄位的留下，不確定就留；`"cwd"` 在 `<位置>` 底下的才留，其他資料夾的跟上一點 Claude 一樣不讀（它們已經由每小時日誌寫進「其他資料夾」小段）。Windows 的 cwd 是 `C:\\Users\\...` 的寫法，比不到就照實說「Codex 的紀錄沒比對到」。
   - 一個檔都沒有 → 第 5 步跳過，報告裡寫「這週沒有找到對話紀錄，只看了日誌」。
5. **濃縮讀對話紀錄**：對話紀錄很大，**不要用 Read 或 cat 整個讀進來**，只用下面的指令抽「使用者自己打的字」（每則最多 200 字；工具的呼叫和輸出、系統訊息、指令展開都不要）。
   - Claude 每個檔的基本抽法（下面叫 `<抽 Claude>`；程式一行一行看懂對話紀錄，只抽時間在 `<日期式>` 那幾天、使用者自己打的字：訊息是一整段文字或一組（貼圖＋文字、工具結果旁邊打的話）都抓得到，一組的只拿文字那幾段；工具結果、圖片、子代理、對話壓縮後的接續摘要不算；系統塞進來的（系統提醒、背景工作通知、排程觸發、指令展開和輸出、純貼上的內容、中斷提示、別的對話傳來的、程式自己送的提示）不算；系統提醒接在使用者那句話前面的，拿掉提醒、留後面那句話。每則印成 `"content":"` 開頭、最多 200 字）：
     ```
     <對話工具> user-text <檔> --kind claude --dates <日期式>
     ```
   - Codex 每個檔的基本抽法（下面叫 `<抽 Codex>`；程式一行一行看懂對話紀錄，只抽時間在 `<日期式>` 那幾天、使用者送出的訊息裡的文字段（圖片旁邊打的字也算），`<` 開頭的環境說明和 `#` 開頭的 AGENTS.md 指示不算。每則印成 `"text":"` 開頭、最多 200 字）：
     ```
     <對話工具> user-text <檔> --kind codex --dates <日期式>
     ```
   - **A. 找糾正（每個檔都做）**：在基本抽法後面加 `--corrections --head 20`（只留有這些字的：不對、不是這、錯了、搞錯、說過、剛剛說、已經講、講過、重來、重做、改回、為什麼、為啥、怎麼沒、怎麼又、不該、應該要、不要再、別再、還是沒、還是不、沒做、漏了、又沒、又錯；最多 20 則）。這是關鍵字粗篩，會抓到雜訊：一則一則看，真的是使用者在推回、糾正、重講需求才算。看不出前因 → 跑 `<對話工具> find-line <檔> --text '<那句的前 15 個字>'` 拿行號（印「行號:那一行」），再跑 `<對話工具> lines <檔> --from <行號-6> --to <行號>` 看前面幾行（每行最多 400 字），不要整個檔讀。
   - **B. 抽樣（看重複的事、摩擦）**：基本抽法後面加 `--head 40`。檔超過 20 個 → 只抽 A 有命中的檔，其他檔改成 `--head 15`。
   - 同一句在兩個檔都出現（分岔出來的對話）只算一次。
   - 這一步讀到的東西只放在腦子裡整理，不寫進任何檔。
6. **規則瘦身**：
   - 讀 `AGENTS.md` 從 `## 我的 NEVER／ALWAYS 清單`（標題是 `## 我的規則` 的也算）到檔尾，和 `000_Agent/memory/` 裡所有 `feedback_*.md`（跑 `<對話工具> find 000_Agent/memory --maxdepth 1 --name 'feedback_*.md'`；`feedback_skill-declined.md`、`feedback_project-declined.md`、`feedback_rule-declined.md` 是「不用做」的清單，不算規則，不看）。
   - 找出：**重複**（兩條講同一件事）、**可合併**（幾條講的是同一類，可以併成一條）、**過時**（提到的檔、路徑、做法現在已經沒有，或跟現在的做法矛盾）、**跟基本規則段重複**（`<!-- buddyos 基本規則:START -->`～`END` 已經有的，個人清單那條可以拿掉）、**該搬去個人加段**（清單裡只在早安、整理訊息、收工、每週回顧其中一個流程用的那幾條，例如「每週回顧多一段…」，建議原文搬到 `000_Agent/workflows/personal/<流程>.md`，清單留一行指路；做法照 基本規矩 `${CLAUDE_SKILL_DIR}/../buddyos/rules/personal.md`）。
   - **最近寫進去的規則有沒有再犯**：有 `<位置>/.git` → 跑 `<對話工具> rule-history "<位置>"`（跑 `git log` 看最近 14 天 `AGENTS.md` 和 `feedback_*.md` 改了什麼，只印 `commit 日期 說明` 和新加的 `- `、`# ` 開頭那幾行），只看現在還在清單或 `feedback_` 檔裡的那幾條（說明是「初始安裝」「搬檔前存檔」的那幾筆不看）；沒有 `.git` → 用 `<對話工具> find 000_Agent/memory --maxdepth 1 --name 'feedback_*.md' --mtime -14` 找最近改過的 `feedback_` 檔，`AGENTS.md` 清單看不出哪天加的就寫「看不出加的日期」。每一條拿去對第 5 步 A 找到的糾正：規則加進去之後，同一件事又被糾正 → 算「再犯」。
   - **索引瘦身**：`MEMORY.md` 每次開場都要整份讀，太長會佔掉對話空間。跑 `<對話工具> count-chars 000_Agent/memory/MEMORY.md` 看字數（只印數字，中文一字算 1，＝ 原本的 `wc -m`），超過 5000 字（或開場有【索引變長了】提醒）才做，照基本規矩 `memory.md`「索引」的順序列建議（索引只當指路牌：一個檔一行、一句話寫什麼時候讀它；**不建議把好幾個檔併成一行**）：① 已經做完、不會再問的那幾行，建議拿掉；② 長清單建議搬到 `000_Agent/memory/` 自己的檔、索引留一行指過去，例如 `200_Reference/` 底下十幾行 → 搬進 `000_Agent/memory/參考資料清單.md`（每份一行），索引留 `- 參考資料清單.md — 200_Reference/ 每份檔一句話；找參考先看這份`；③ 寫了整段內容的行，建議縮成一句「什麼時候讀它」。指到的檔已經不在的那行，建議拿掉。內容不丟，只是搬到檔裡。
7. **整理 200_Reference 暫存區**（照 `200_Reference/README.md`「暫存區怎麼整理」）：
   - 只看第一層的檔：跑 `<對話工具> find 200_Reference --maxdepth 1 --type f --not-name README.md --not-name '人名對照.md'`。`寫作範例/`、`過去作品/`、`模板/` 三個子資料夾是主人自己的作品，不在這步範圍。
   - 每個檔看兩件事：
     - **放多久**：有 `<位置>/.git` → 跑 `<對話工具> first-added "<位置>" "200_Reference/<檔>"` 拿第一次存進來的日期；沒有 `.git` 或沒結果 → 跑 `<對話工具> find 200_Reference --maxdepth 1 --name '<檔>' --mtime +14`，有列出來就算放超過兩週。
     - **最近兩週有沒有用到**：檔最近 14 天改過（`<對話工具> find 200_Reference --maxdepth 1 --name '<檔>' --mtime -14` 有列出來），或檔名（去掉副檔名）出現在最近 14 天的日誌（`<對話工具> grep '<檔名>' '000_Agent/memory/daily/*.md' -l`，只算檔名日期在 14 天內的）或第 5 步抽出的對話裡 → 算有用到。光是被讀不會改修改時間，所以以日誌和對話為主。
   - 分兩類，其他的不列：
     - ①**建議升級**：最近有用到，而且看得出會一直重複用（這兩週用了 2 次以上，或內容本身就是步驟、格式）→ 建議做成 skill，或整理成一份放進 `200_Reference/模板/`。
     - ②**建議刪**：放超過兩週、這兩週都沒用到。
8. 整理成六段，短短的：
   - **這週做了什麼**：幾行就好（主要看日誌）。
   - **被糾正了好幾次的同一件事**：第 5 步 A 和 `feedback_` 檔合起來看；已經有對應規則、而且這週沒再犯的不重提；被糾正到第 3 次時當下已經問過的（寫進清單、或 `000_Agent/memory/feedback_rule-declined.md` 記了不用）也不重提。沒有就寫「沒有」。
   - **建議加進「我的 NEVER／ALWAYS 清單」的規則**：一條一行，寫法照 `000_Agent/skills/lesson/SKILL.md` 第 2～3 步（可執行、可驗證，註明寫到清單還是 `feedback_<主題>.md`）；能改現有規則就寫「改寫哪一條」。收工時已經記過的不重提。最多 5 條，沒有就寫「沒有」。
   - **重複做的事**：同一類事這 7 天出現 3 次（含）以上的（日誌加上第 5 步 B），一件一行，寫「建議做成 skill：<那件事>（這週 N 次）」。`000_Agent/skills/` 裡已經有做這件事的 skill、或 `000_Agent/memory/feedback_skill-declined.md` 裡記了使用者說不用做的，不列。
     另外看最近 7 天日誌的「其他資料夾」小段（每小時日誌排程寫的）：同一個資料夾出現 3 天（含）以上、又不在 `000_Agent/knowledge/REPOS.md`「專案」表的，一個一行，寫「要不要接成專案：<資料夾名稱>（這週 N 天）」。`000_Agent/memory/feedback_project-declined.md` 記了不用開的不列。只列、不建；使用者說好才照 `400_Project/README.md`「接新專案、專案換地方」接專案。兩種都沒有就寫「沒有」。
   - **規則瘦身**：第 6 步找到的重複、可合併、過時、跟基本規則重複，一條一行，寫「哪一條 → 建議怎麼改（合併成什麼／拿掉／改寫成什麼）」；「再犯」的另外列，寫「<那條規則>：這週又被糾正 N 次，建議 <把話寫得更具體／從 feedback 升成清單的一條>」；索引瘦身另外列，寫「索引：<哪幾行> → 併成 <那一行>」。沒有就寫「沒有」。
   - **200_Reference 暫存區**：第 7 步的兩類，一個檔一行：「① 建議升級：`200_Reference/<檔>` → 做成 skill／放進 `模板/`（一句理由）」「② 建議刪：`200_Reference/<檔>`（放了 N 天，這兩週沒用到）」。沒有就寫「沒有」。
   - **這週整理**（六段之後多一行，有報告才寫）：用 Glob 看 `000_Agent/memory/tidy/`、`999_wiki/reports/` 第一層有沒有報告檔（`README.md` 不算）。有才列，只給最新一份的位置，各一句（例：「記憶整理：放進 Ask_God 2 題，報告 000_Agent/memory/tidy/<日期>.md」；做法在 `buddyos-memory-tidy`、`buddyos-wiki-lint`，主人說「整理記憶」「整理 wiki」才跑）；只有一邊有就只列那一邊；兩邊都沒有 → 不寫這行。
   - **Ask_God**（再多一段；要主人回答的問題都在這裡，不再讀報告的「要問主人的」）：照 `buddyos-ask-god` skill 做：
     - 跑 `python3 000_Agent/scripts/ask_god/ask.py list --json`（Windows 把 `python3` 換成 `py` 或 `python`；跑不了 Python 就照 `000_Agent/scripts/ask_god/FORMAT.md` 第 9 節自己列 `100_Todo/ask_god/` 第一層的題）。先寫一句總數（例：「Ask_God 有 4 題等你，其中 1 題 11/3 前要答」），沒有就寫「Ask_God：沒有要你回答的」。
     - **掛超過 14 天的**：`list --older-than 14 --json`，一題一行列標題和掛幾天，問一句「這幾題還要問嗎？不要的我關掉」；主人說不要的用 `ask.py answer "<那題>" --text "不用了"` 關掉（說了原因就寫原因）。
     - **答了還沒寫回的**：`ask.py count --unwritten` 大於 0 → 寫一句「有 N 題答了還沒寫回，我現在補寫」，照 `buddyos-ask-god` 第 4 節補寫（排程跑的時候也照做：答案是主人給的，寫回不用再問）。
     - 六段講完、主人在場（不是排程跑的）→ 照 `buddyos-ask-god` 第 2、3 節從第一題開始一次問一題；主人回答了當場 `answer`、寫回。排程跑的時候只列，不等回覆。
     - 舊報告（舊版）「要問主人的」還沒答的不在這裡列（升級時 `/buddyos-upgrade` 會問要不要搬進 Ask_God）。
   - **個人加段**（開始前第 4 步讀到才有）：加段一條一段，標題用加段裡寫的名字（例：「Token 花費」），放在 Ask_God 後面（加段寫了放哪就放那裡）。加段要寫的檔（例：存一份明細）照加段寫的寫，這是主人自己定的；刪檔、搬檔一樣照第 10 步先問。
   - **個資**：引用對話時用自己的話摘要，不抄原文；客戶姓名、電話、地址、訂單內容、金額一律換成代稱（例：「一位客戶」「廠商報價」）。token、密碼不出現。
   - 六段都**只列出來**：不寫進別的檔、不建 skill、不改規則、不刪檔（唯一要寫的是第 9 步 `MEMORY.md` 的上次回顧日期；Ask_God 的題照上面那點用 `ask.py` 關題、寫回；個人加段寫了要寫的檔照加段）。使用者說好才另外做：規則寫進 `AGENTS.md` 檔尾「我的 NEVER／ALWAYS 清單」或 `feedback_` 檔，照 `buddyos-lesson` 第 4 步，只寫使用者勾的那幾條（列出來的就是要寫的內容，不用再給一次 diff）；瘦身照使用者勾的改那幾條（只改清單段、`feedback_` 檔、`000_Agent/workflows/personal/` 的加段檔和 `MEMORY.md` 的「索引」；搬去個人加段的，原文一字不改搬過去、清單那條拿掉，清單還沒有指路那行就加一行 `- 流程的個人加段（早安、整理訊息、收工、每週回顧多做的）在 000_Agent/workflows/personal/<流程>.md，跑那個流程時才讀`；`feedback_` 檔要整個拿掉 → 列出完整路徑，使用者說好才照 `000_Agent/rules/safety.md`「刪檔」搬，Mac 用 `/usr/bin/trash`、Windows 送資源回收筒，不用 rm，搬完拿掉 `MEMORY.md` 索引那一行）；skill 照 `000_Agent/workflows/wrapup.md`「重複做的事」那步使用者說要時的做法。暫存區：升級成 skill 同上；放進 `模板/` 照 `000_Agent/rules/safety.md`「搬檔」；刪檔照 `000_Agent/rules/safety.md`「刪檔」，只搬使用者說好的那幾個，Mac 用 `/usr/bin/trash`、Windows 送資源回收筒，不用 rm，搬完拿掉 `MEMORY.md` 索引那一行。
9. 用 Edit 把 `000_Agent/memory/MEMORY.md` 的「上次回顧：」那一行改成「上次回顧：<今天日期>」，其他行不動。
10. 不刪檔、不搬檔（使用者看完清單說好的，照第 8 步最後一點做；Ask_God 的題由 `ask.py` 關題搬進 `archive/` 不算）、不改 `AGENTS.md` 的基本規則段（`<!-- buddyos 基本規則:START -->`～`END`）、不上網、不把內容貼到外面。讀不到或被擋就照實說，不換方法繞過。

## 關掉、打開每週回顧
使用者說「關掉每週回顧」（或「不要每週回顧了」這類意思）：
1. 先用 Read 讀 `000_Agent/workflows/schedules.md`（改排程之前一定要讀，沒讀過 hook 會擋）。
2. 找排程：排程叫 `weekly-review-<代號>`（`<代號>` 的算法照 `schedules.md` 第 3 步；從舊助理搬過來、新舊資料夾同名的，可能是 `weekly-review-<代號>-<6 碼>`，見 `schedules.md`「從舊助理搬過來」（`buddyos-schedules` 的 `references/from-old-agent.md`））。先搜尋可用的工具（排程工具可能要先載入才看得到），有 `mcp__scheduled-tasks__list_scheduled_tasks` 就列一次，照 `taskId` 找。照 `taskId` 找不到 → 改找標題是「每週回顧（<助理名字>）」的那個，再用 Read 讀它的 `path`，prompt 裡寫的位置是**這個助理資料夾**才算；是別的資料夾（例如舊助理）的不動。
3. 有 `mcp__scheduled-tasks__update_scheduled_task` → 用它把那個排程的 `enabled` 設成 `false`。這個工具不在預先允許的清單裡，會跳一次允許視窗，先說「如果有跳出允許的審核視窗，是要關掉每週回顧的排程，請按允許。」做完說一句：「關掉了。想再打開跟我說『打開每週回顧』。超過 7 天沒回顧時，開新對話我還是會問一句，你說不用就好。」
4. 搜過還是沒有這個工具、找不到那個排程、或被擋 → 照實說一句，不換方法繞過（例如不自己去改排程的檔）。
   目前是 Codex → 用 Codex 內建的排程（automation）工具（先搜尋、列出可用的工具；名稱未驗）列出、找到 `weekly-review-<代號>`，停用（打開 = 啟用），不刪；沒有工具或在 Codex CLI／IDE → 請使用者到 Codex 桌面版左邊的 Scheduled 手動切換，說一句就好。
5. **不刪排程**（不用 `delete_scheduled_task`）、不刪任何檔。

使用者說「打開每週回顧」→ 一樣先讀 `schedules.md`、照上面第 2 步找到排程，`enabled` 設成 `true`（一樣會跳允許視窗，先提醒），說一句「打開了，每週一早上 10 點 45 分會自己跑。」；找不到排程 → 照 `schedules.md` 重建。
