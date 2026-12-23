# 02 助理資料夾的結構：固定骨架先裝好，選配照答案建

## 目錄

- 一句話 · 跑完你會得到什麼 · 怎麼開始
- 固定骨架：總覽 · 為什麼這樣分 · 每一格的 README · 東西放哪（哪類事去哪一格） · 根目錄 `README.md`、`AGENTS.md` · `.git/` 存檔點 · `.buddyos.env` 身分牌 · `000_Agent/`（profile、memory、knowledge、skills、workflows、scripts、incoming） · `100_Todo/`（drafts、archive、ask_god） · `200_Reference/`（人名對照、寫作範例、過去作品、模板） · `400_Project/` · `401_Project_Archive/` · `999_wiki/`
- 照答案才建的部分（日記）
- 給 AI 的執行規則：什麼時候用這份 · 建資料夾的步驟 · 對照 README · 禁區
- 常見問題

## 一句話

建助理時 install 先裝好每個人都有的固定骨架，6 題答完再照答案建選配的部分。這份是建資料夾的依據：每個人都有的固定骨架（每格是什麼、放什麼、不放什麼、為什麼要有），加上照答案才建的部分（目前只有日記）。

前提：照 01 建助理（見 SKILL.md「參考檔一覽」） 安裝腳本跑完是 `RESULT: OK`（固定骨架已裝好），6 題也答完、寫進 `profile/` 了。

下面每段的「來源：`files/…`、`scripts/…`」是給維護的人對照用的出處，做事時照這份寫的做，不用再去讀那些檔。

## 跑完你會得到什麼

- 一份每個人都一樣的骨架：`README.md`、`AGENTS.md`、`000_Agent/`（含空的專案總清單 `knowledge/REPOS.md`）、`100_Todo/`（含 `drafts/` 長草稿、`archive/` 做完的待辦和草稿、`00_待辦總表.md` 一頁看全部待辦，只能看）、`200_Reference/`（含 `寫作範例/`、`過去作品/`、`模板/`）、`400_Project/`、`401_Project_Archive/`（結束的專案）、`999_wiki/`（整理過的知識頁），每格門口有一份 README；這台電腦有 git 的話，再加一個存檔點（`.git/`，預設只在本機），每小時的日誌排程自動存。
- 照你的答案多出來的格子：第 5 題日記選「要」才有 `300_Journal/`（含 README 和這個月的資料夾）；選「不要」或跳過就沒有。
- 你的答案寫進 `000_Agent/profile/user.md`、`soul.md`，助理開場就認得你。
- 想知道某一格放什麼，隨時問「這些資料夾是做什麼的」，我照這份和你資料夾的 README 回答。

## 怎麼開始

不用另外叫。打 `/buddyos-create 我要建立我的助理`，我先把固定骨架裝好，6 題答完再照這份把照答案才有的格子建好、驗過。

事後想知道每一格放什麼，在助理資料夾開 Code 分頁直接問：

```text
這些資料夾是做什麼的？
```

## 固定骨架：每個人都有

先講結論：這段是每一格的定義。安裝腳本照 `files/` 把骨架原樣放好，所以骨架的內容以 `files/` 為準，這裡寫得比各格的 README 完整（多了「不放什麼」「為什麼要有」「誰會寫進去」）。可是**使用者手上那份資料夾的 README 才是現況**，兩邊對不上時以使用者的 README 為準。

每一項的說法都來自 skill 的 `files/`（助理資料夾的固定內容），來源標在每一項最後。`files/` 改了，這段要跟著對帳（見 buddyos 根目錄 `playbooks-meta/AGENTS.md` 撰寫規範的「對帳」；那份不隨 plugin 發）。

### 總覽

```
助理資料夾/
├── README.md          資料夾地圖
├── AGENTS.md          助理的規則地圖（CLAUDE.md 只是指到它）
├── 000_Agent/         助理自己的東西，平常不用動
│   ├── profile/       你是誰、助理是誰（user.md、soul.md 開場讀；writing-style.md、working-style.md 用到才讀）
│   ├── memory/        記憶：MEMORY.md、參考資料清單.md、feedback_、daily/（說「整理記憶」時另建 tidy/ 報告、archive/ 封存）
│   ├── knowledge/     穩定的索引：REPOS.md（常用工作目錄、快查表、專案總清單）
│   ├── skills/        技能（SOP）的母版；家目錄 ~/.claude/skills/<名字>、~/.agents/skills/<名字> 的捷徑指到這裡
│   ├── workflows/     固定流程（收工、寫日記、每週回顧、早安、建排程、每小時日誌、記憶整理、wiki 整理，內建八份指路檔；personal/ 放早安、整理訊息、收工、每週回顧的個人加段）
│   ├── config/        你自己的設定：寄出關卡的白名單 outbound-allow.txt（剛建好是空的，助理不能改）
│   ├── logs/          程式自動寫的紀錄：outbound/ 寄出關卡的稽核紀錄，一個月一檔（助理不能改）
│   └── scripts/       自動跑的小程式（hook、寄出關卡、備份程式、待辦程式 todo/）
├── 100_Todo/          待辦（一件一個檔）、臨時草稿、還沒歸到專案的東西（drafts/ 長草稿、archive/ 做完的待辦和草稿；todo總表.md 程式產生的總表、00_待辦總表.md 在 Obsidian 看它，只能看；ask_god/ 要你回答的問題、Ask_God.md 它的總表，只能看）
├── 200_Reference/     給助理學的素材、暫存區（口述知識、參考素材、東西在哪、人名對照.md〔人的事〕；寫作範例/、過去作品/、模板/ 三格放整份的檔）
├── 300_Journal/       你自己的日記（照答案才建，見下面「照答案才建的部分」）
├── 400_Project/       跨好幾天的專案（待辦放各專案的 todo/、決定寫 決定紀錄.md，草稿、計畫、成果直接放各專案資料夾）
├── 401_Project_Archive/  結束的專案（整個專案資料夾從 400_Project/ 搬過來；以後還會再做的名稱加年份）
├── 999_wiki/          助理整理過、會一再查的知識頁（說「整理 wiki」時助理維護；見下面「`999_wiki/`」）
├── .git/              存檔點（這台電腦有 git 才有，預設只在本機，見下面「`.git/`、`.gitignore`」）
├── .gitignore         存檔點不收的東西
├── .obsidian/         Obsidian 的設定（用 Obsidian 打開過這個資料夾才有，Obsidian 自己建）
└── .buddyos.env     身分牌：裝的版本、安裝／升級時間、OS、你的 email（見下面「`.buddyos.env`」）
```

（來源：`files/README.md`、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、`files/000_Agent/README.md`；`.claude/`（含 `commands/` 的 `/wrapup`、`/journal`、`/weekly-review`、`/morning`，來源 `scripts/commands/`）、`.codex/`、`.git/`、`.gitignore`、`.buddyos.env` 與 `000_Agent/memory/daily/` 由安裝腳本另外建；技能捷徑不在助理資料夾裡，安裝腳本建在家目錄 `~/.claude/skills/<skill 名>`、`~/.agents/skills/<skill 名>`，每個 skill 一條、都指到 `000_Agent/skills/<skill 名>`。來源：`scripts/install.sh` 開頭註解。）

| 位置 | 誰會寫進去 | 你平常要看嗎 |
|---|---|---|
| `README.md` | 範本內建 | 想不起哪格放什麼時看 |
| `AGENTS.md` | 基本規則段：安裝、升級時整段換掉；「我的 NEVER／ALWAYS 清單」：你自己、`buddyos-lesson` | 想加自己的規則時看檔尾 |
| `000_Agent/` | 助理、hook | 不用（README 明寫平常不用動） |
| `100_Todo/` | 助理自動記、做完當下打勾；你也可以自己改 | 會常看 |
| `200_Reference/` | 助理自動記；寫作範例、過去作品、模板你也可以自己放 | 想查、想整理知識時看 |
| `300_Journal/` | 你自己；助理只在陪你寫日記時寫 | 你的日記，你想看就看 |
| `400_Project/` | 照 03 把專案接進來、或 `100_Todo/` 同一個主題累積到第三件事時你同意開專案，助理寫名片（你確認過才寫）；專案的待辦、草稿助理直接寫進專案資料夾 | 有專案時看 |
| `401_Project_Archive/` | 你說專案結束時，助理把整個專案資料夾搬進來（搬之前先問沒勾的待辦怎麼處理、以後還會不會再做） | 想翻舊專案、明年要參考時看 |
| `.git/`、`.gitignore` | 安裝腳本建；之後每小時的日誌排程自動存（對話結束時 hook 也補存）、升級前後各存一次；搬檔前助理存一次；建助理時接到你自己 GitHub 的私有 repo，之後每小時排程存完順便推上去 | 不用 |
| `.buddyos.env` | 安裝腳本建、升級時換版本與時間；回報問題時第一次問到的 email 寫進來 | 不用 |

「平常要看嗎」只有 `000_Agent/`（平常不用動）和 `CLAUDE.md`、`.claude/`、`.git/`、`.gitignore`（系統設定／存檔點，不用打開）是 README 明寫的；其他格 README 沒寫，是我照用途給的建議。

### 為什麼這樣分

- **編號只是排序**：000、100、200……讓資料夾在 Finder（Windows 是檔案總管）裡永遠同一個順序，助理自己的東西排最上面。不代表先後，也不代表重要性。
- **格子少、不預先建**：第一層就這幾格。`400_Project/` 平常只有 README，專案照 03 接專案（見 SKILL.md「參考檔一覽」） 接進來才開子資料夾；`300_Journal/` 選了日記才建。空格子一多，反而不知道東西該放哪。（來源：`files/400_Project/README.md`「不放什麼」、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」）
- **全部是看得到的一般文字檔**：規則、記憶、技能都在這個資料夾裡，任何文字編輯器都打得開。技能的母版只有 `000_Agent/skills/` 一份；家目錄的 `~/.claude/skills/<skill 名>`、`~/.agents/skills/<skill 名>` 只是指到這裡的捷徑（每個 skill 一條），Claude、Codex 讀的是同一份技能，在別的資料夾開對話也看得到。（來源：`scripts/install.sh` 開頭註解、`files/000_Agent/skills/README.md`「放在哪」）

### 每一格的 README 是做什麼的

- **是什麼**：每一格門口的說明卡。打開資料夾第一眼就知道這格放什麼，不用先問助理。
- **哪些地方有**：根目錄 `README.md`（整份地圖）；`000_Agent/`、`000_Agent/skills/`、`000_Agent/workflows/`、`100_Todo/`、`100_Todo/drafts/`、`100_Todo/archive/`、`100_Todo/ask_god/`、`200_Reference/`、`200_Reference/寫作範例/`、`200_Reference/過去作品/`、`200_Reference/模板/`、`400_Project/`、`401_Project_Archive/` 各一份；`300_Journal/README.md` 選了日記才由 buddyos-setup 建。`profile/`、`rules/`、`memory/`、`knowledge/`、`scripts/` 沒有自己的 README，寫在 `000_Agent/README.md` 那張表裡。
- **長怎樣**：`000_Agent/`、`100_Todo/`、`200_Reference/`、`400_Project/` 的 README 是同一個格式：一句話、放什麼、不放什麼、例子，開頭一句「這個資料夾的規則看這裡，你和助理都照這份」。`400_Project/README.md` 另外有專案的待辦檔、找專案、接專案、什麼時候開專案、專案結束、重新開始做幾段。
- **跟 `AGENTS.md` 的分工**（地圖＋漸進式揭露）：README 是**那一格的小地圖兼規則**，使用者和助理都照它（語氣白話、稱使用者「你」）；`AGENTS.md` 是整個助理的地圖，只放每次都要做的事（基本規矩、開場讀哪 3 檔、當下就記（問 4 題、有一題是就記）、觸發詞、精簡的「東西放哪」）和「遇到什麼，先讀什麼」對照表，不重複 README 的細節。同一套規則只寫在一個地方。
- **升級會換新**：`/buddyos-upgrade` 會把範本裡的每一份 README 換成新版（舊的先備份）。所以自己的筆記不要寫在 README 裡，另開一個檔，或寫進 `AGENTS.md` 檔尾的「我的 NEVER／ALWAYS 清單」。`300_Journal/README.md` 不在範本裡，升級不動。
- 來源：`files/` 各 README、`scripts/install.sh` 開頭註解（升級會覆蓋的固定檔含 `**/README.md`；`300_Journal/` 升級不碰）、`files/000_Agent/skills/setup/SKILL.md.tmpl`「日記資料夾」

### 東西放哪：哪類事去哪一格

先講結論：使用者說了一件事、或要找一件事，照這張表就知道去哪一格。要找東西，先看 `000_Agent/memory/MEMORY.md` 的「索引」，記過的檔都會在那裡掛一行（專案的 `決定紀錄.md` 也掛；`200_Reference/` 的檔列在 `000_Agent/memory/參考資料清單.md`，索引只留一行指到這份；待辦一件一個檔不掛，總表 `100_Todo/todo總表.md` 就是索引）。寫入的規則以 plugin 的 `buddyos-remember`（「判斷類型」「其他東西放哪」）、基本規矩 company.md「當下就記」和那一格的 `README.md` 為準，對不上照使用者的。

| 這類事 | 例子 | 去哪找／寫到哪 | 誰寫 | 來源 |
|---|---|---|---|---|
| 手上的待辦（還沒歸到專案的） | 「週五前要回廠商報價」 | `100_Todo/YYYY-MM-DD-HHMM-<標題>.md`（一件一個檔，助理叫待辦程式建；做完搬 `100_Todo/archive/`） | 助理自動記；做完當下標做完 | plugin 的 `buddyos-todo` skill、`files/000_Agent/scripts/todo/FORMAT.md`、`files/100_Todo/README.md` |
| 手上的待辦（屬於某個專案的） | 「雙11活動週五前要跟設計對稿」 | `400_Project/<專案名稱>/todo/YYYY-MM-DD-HHMM-<標題>.md`（一件一個檔；狀態「進行中／等回覆／要討論／想做」寫在檔頭，拿不準放「想做」；做完搬 `todo/archive/`） | 助理自動記；狀態變了改檔頭；做完當下標做完 | plugin 的 `buddyos-todo` skill、`files/400_Project/README.md`「專案的待辦」 |
| 專案裡拍板的決定 | 「雙11 的報價一律寫未稅，就這樣定」 | `400_Project/<專案名稱>/決定紀錄.md`（一條一個已拍板的決定、只有三欄、只往下加；專案分了主題子資料夾的寫進那個子資料夾的；名片狀態只寫「見決定紀錄 M/D」） | 助理自動記 | plugin 的 `buddyos/rules/record-format.md` 第 8 節 |
| 有時間點、到時要提醒的事 | 「週四下午三點提醒我打給廠商」 | 一次性提醒排程＋照上面兩列記一件待辦，兩邊互相註明 | 助理自動建一個只跑一次的排程、記待辦；建不了排程（例如 Codex）時說一句，待辦照記、內文註明「提醒排程沒建」 | plugin 的 `buddyos-todo` skill 第 1 節、`buddyos-schedules` skill「一次性提醒」（`references/one-time-reminder.md`） |
| 長草稿（還沒歸到專案的） | 企劃、報告、長回信的草稿 | `100_Todo/drafts/YYYY-MM-DD_主題.md`（對話裡先給摘要和要你選的地方） | 助理寫長草稿時順手存一份 | plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、`files/000_Agent/profile/working-style.md`「長的東西」、`files/100_Todo/drafts/README.md` |
| 草稿、計畫、成果（屬於某個專案的） | 雙11活動的企劃草稿 | `400_Project/<專案名稱>/YYYY-MM-DD_主題.md` | 助理寫長草稿時順手存一份 | plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、`files/000_Agent/profile/working-style.md`「長的東西」 |
| 做完的待辦與草稿 | 做完的待辦、定稿的草稿（沒歸專案的） | `100_Todo/archive/`（待辦由待辦程式搬）；專案的待辦搬 `400_Project/<專案名稱>/todo/archive/` | 助理直接搬（資料夾裡面的搬動，不先問），搬完說一句從哪 → 到哪 | plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、`files/100_Todo/archive/README.md` |
| 結束的專案 | 「雙11活動結束了」 | 整個 `400_Project/<專案名稱>/` 搬到 `401_Project_Archive/<專案名稱>/`（以後還會再做的加年份，例：`周年慶_2026/`） | 助理先問沒勾的待辦怎麼處理（搬 `100_Todo/`／打勾／不做了 `- [-]`）、以後還會不會再做，再直接搬（資料夾裡面的搬動），搬完說一句；名片、總清單、`MEMORY.md` 索引一起改。又要接著做 → 搬回 `400_Project/`；每年一次的 → 在 `400_Project/` 開新的、提醒參考去年的 | `files/400_Project/README.md`「專案結束」「重新開始做」、`files/401_Project_Archive/README.md` |
| 只在腦袋裡的知識 | 「這款沙發不能水洗」 | `200_Reference/<中文主題>.md` | 助理自動記 | `files/AGENTS.md`「當下就記」、`files/200_Reference/README.md` |
| 給助理學、參考的素材 | 「這篇文章不錯，之後參考」「我常看這個人的網站」、自己的部落格、內部分享簡報 | `200_Reference/<中文主題>.md`（同類追加進同一檔；記網址、標題、作者與日期、大概內容） | 助理自動記 | plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、company.md「當下就記」、`files/000_Agent/skills/remember/SKILL.md.tmpl`「判斷類型」、`files/200_Reference/README.md` |
| 東西在哪（不屬於任何專案的） | 「週報在這個 Sheet」 | `200_Reference/<中文主題>.md`（只記位置和大概內容，不抄內容） | 助理自動記 | `files/AGENTS.md`「當下就記」「東西放哪」、`files/000_Agent/skills/remember/SKILL.md.tmpl`「判斷類型」 |
| 分不出來該放哪的 | 分不進這張表其他列的事 | `200_Reference/<中文主題>.md`（不開新資料夾、不問你，助理自己判斷主題；記完一句話說放在哪） | 助理自動記 | plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、company.md「當下就記」、`files/000_Agent/skills/remember/SKILL.md.tmpl`「判斷類型」 |
| 查證或比較出來的結論、決定（含還沒拍板的建議） | 「這個網址能不能用」查完的答案、「兩家廠商比完選哪家」 | `200_Reference/<中文主題>.md`（屬於專案的寫進專案資料夾）；寫起因、事實和來源、選項和建議、狀態（還沒拍板標「待決」），不用回去讀對話也看得懂 | 助理自動記，結論一出來就記 | `files/AGENTS.md`「當下就記」、`files/000_Agent/skills/remember/SKILL.md.tmpl`「判斷類型」「檔案格式」 |
| 東西在哪（屬於某個專案的） | 「雙11活動的素材在雲端硬碟/行銷/雙11」 | 那個專案名片 `400_Project/<專案名稱>/README.md` 的「東西在哪」加一條（不另開檔；`REPOS.md` 那一行的主要位置要改就一起改） | 助理自動記 | plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、`files/400_Project/README.md`「專案名片的格式」、`files/000_Agent/skills/remember/SKILL.md.tmpl`「判斷類型」 |
| 糾正或肯定助理的做法 | 「回覆不要那麼長」 | `000_Agent/memory/feedback_<英文主題>.md` | 助理自動記 | `files/AGENTS.md`「當下就記」 |
| 誰負責什麼 | 「阿明負責物流」 | `200_Reference/人名對照.md` 的「誰負責什麼」段（追加一行；屬於專案的寫專案名片） | 助理自動記 | `files/AGENTS.md`「當下就記」、plugin 的 `buddyos-remember`「判斷類型」 |
| 同事的叫法、逐字稿的人名錯字 | 「我們都叫他阿德」「逐字稿的肯恩是 Ken」 | `200_Reference/人名對照.md` 的「人」「誤植」段（組織 Drive 上的人員對照表、共用誤植對照只讀不改，已有的不抄） | 助理在你確認後記 | plugin 的 `buddyos-names` skill 第 4 節、`files/200_Reference/README.md` |
| 寫給別人的風格：整篇範例 | 「這篇寫得好，留著當範例」 | `200_Reference/寫作範例/<中文主題>.md` | 你自己貼，或助理幫你存 | `files/000_Agent/skills/remember/SKILL.md.tmpl`「判斷類型」、`files/200_Reference/writing-samples/README.md`（裝出來在 `寫作範例/`） |
| 寫給別人的風格：整理出的短規則 | `- 開頭先謝謝對方` | `000_Agent/profile/writing-style.md`（`user.md` 裡如果有「我寫東西的風格」段，也照樣有效） | 助理問過、你同意才寫 | `files/000_Agent/profile/working-style.md`「幫我寫東西」 |
| 你做過、覺得好的整份成果 | 「去年那份週年慶企劃做得不錯，留著」 | `200_Reference/過去作品/<中文主題>.<原副檔名>`（整份原樣放，一份一檔） | 你自己放，或助理幫你存 | plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、company.md「當下就記」、`files/000_Agent/skills/remember/SKILL.md.tmpl`「判斷類型」、`files/200_Reference/past-works/README.md`（裝出來在 `過去作品/`） |
| 你常用的模板、表單、SOP 檔 | 「報價都用這份 Excel，留著」 | `200_Reference/模板/<中文主題>.<原副檔名>`（整份原樣放，一份一檔；已經有固定位置的不複製，只在 `200_Reference/` 第一層的知識檔記位置） | 你自己放，或助理幫你存 | 同上、`files/200_Reference/templates/README.md`（裝出來在 `模板/`） |
| 你是誰、你想要的助理 | 稱呼、本名和叫法、工作、講話方式、名字、怎麼跟你合作 | `000_Agent/profile/user.md`、`soul.md`；怎麼跟你合作在 `working-style.md` | 6 題的答案建助理時寫；其他內容你自己改 | `files/AGENTS.md`「你是誰」「開場先讀」「遇到什麼，先讀什麼」、`files/000_Agent/README.md` |
| 跨多天的專案（名片） | 雙11活動 | `400_Project/<專案名稱>/README.md`（目標、狀態、下一步、東西在哪） | 照 03 接專案時助理寫，你確認過才寫；`100_Todo/` 同一個主題累積到第三件事時助理會問一次要不要開（已定：第三件，跟 buddyos-remember、AGENTS.md 一致），你說好才開 | `files/400_Project/README.md`、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」 |
| 所有專案去哪找 | 「雙11活動的企劃在哪」 | 照順序找：記憶 → `000_Agent/knowledge/REPOS.md` 的「專案」表（有名片就照「東西在哪」找）→ 同一檔的「快查表」（常用工作目錄第一層的清單）→ 直接在常用工作目錄裡找（雲端硬碟、以前的對話也可以）→ `401_Project_Archive/`（結束的專案）→ 找不到才問；找到記回總清單 | 照 03 接專案時助理寫，跟名片一起改；快查表是照 03 記常用工作目錄時掃出來的（建助理時 buddyos-setup 第 5 步也照 03） | `files/000_Agent/knowledge/REPOS.md`、`files/400_Project/README.md`「助理怎麼找專案」、`references/03-project-intake.md` 第 2 步 |
| 每日工作日誌 | 今天做了什麼 | `000_Agent/memory/daily/<YYYY-MM-DD>.md` | 摘要由每小時的日誌排程寫 `## HH:MM 摘要`、18:00 以後收工時助理寫一段 `## 收工摘要`（18:00 以前收工寫 `## HH:MM 摘要`） | `files/AGENTS.md`「當下就記」、`files/000_Agent/workflows/wrapup.md`、`files/000_Agent/workflows/schedules.md`、`files/000_Agent/workflows/daily-log.md` |
| 日記（選配） | 今天卡在哪、學到什麼 | `300_Journal/<YYYY-MM>/<YYYY-MM-DD>.md` | 你自己；或說「寫日記」助理陪寫 | `files/000_Agent/rules/memory.md`「日記」、`files/000_Agent/skills/setup/journal-README.md` |
| 某類工作的做法（SOP） | 回廠商報價的固定步驟 | `000_Agent/skills/<名字>/SKILL.md`（母版；家目錄 `~/.claude/skills/<名字>`、`~/.agents/skills/<名字>` 的捷徑指到這裡，新 skill 打 `/buddyos-upgrade` 補捷徑；名字以 `-custom` 結尾的不建捷徑） | 你要求時助理寫 | plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、`files/000_Agent/skills/README.md` |
| 說觸發詞（或打 `/` 指令）就跑的流程 | 「收工」「寫日記」「每週回顧」「早安」「建排程」，或打 `/wrapup`、`/journal`、`/weekly-review`、`/morning` | `000_Agent/workflows/`（對照表在基本規矩 buddyos 的 `rules/triggers.md`；`/` 指令檔在 `.claude/commands/`，一行指到 workflow；`schedules.md`、`daily-log.md` 沒有 `/` 指令） | 內建六個（`wrapup`、`journal`、`weekly-review`、`morning`、`schedules`、`daily-log`，各指到 plugin 對應的 skill）；新的你要求時助理寫 | buddyos 的 `rules/triggers.md`、`scripts/commands/`、`scripts/install.sh` 開頭註解 |

- **不記**：閒聊、幾秒就能重查重算的問題（例如算數、查個字）、助理自己的推測、沒講清楚的事（已討論出建議但還沒拍板的不算，標「待決」記）。（來源：`files/AGENTS.md`「當下就記」）
- 同一句話有兩類事（「阿明負責物流，週五下午不收件」）→ 拆開各記各的格。（來源：同上）

### 根目錄的 `README.md`

- **是什麼**：資料夾地圖，一張表說每個位置放什麼。
- **放什麼**：第一層每一格的一句話用途，加上一句「`CLAUDE.md`、`.claude/` 是系統設定，不用打開」。
- **不放什麼**：細節。每一格放什麼、不放什麼，寫在那一格自己的 `README.md`。
- **為什麼要有**：使用者打開資料夾、想不起哪格放什麼時，不用問助理，看一張表就知道。
- **例子**：表裡 `100_Todo/` 那列寫「手上正在做的事」。
- **誰會寫進去**：範本內建。
- **平常要看嗎**：想不起哪格放什麼時看這張就好。
- 來源：`files/README.md`

### 根目錄的 `AGENTS.md`（`CLAUDE.md` 一句帶過）

- **是什麼**：這個助理的規則入口，是一張**地圖**，寫給助理看的（用「你」稱助理、用「主人」稱你），採「地圖＋漸進式揭露」：每次都要做的寫在這裡，遇到某個情境才要的細節拆到 `000_Agent/rules/`、`000_Agent/profile/` 的子檔和各格的 `README.md`，這裡只留一張「遇到什麼，先讀什麼」對照表指過去。分三塊：最上面一行標題（範本是「你是主人的助理（……）」，建助理時 buddyos-setup 換成「你是<稱呼>的助理「<名字>」」）、基本規則（`buddyos 基本規則:START`～`END` 之間）、檔尾的「我的 NEVER／ALWAYS 清單」。
- **放什麼**：基本規則段只放每次都要做的事，依序：你是誰（名字、講話方式照 `soul.md`，主人是誰照 `user.md`，衝突時照基本規矩）、一定要守的規矩（7 條，每條一兩行加一句原因：繁中、刪檔只搬垃圾桶與搬進搬出要先同意（助理資料夾裡面的搬動和改檔直接做、做完說一句）、客戶資料不外傳與個資不寫進檔案、不弄壞存檔點、被擋就停不繞過、排程照固定做法、裝 skill 統一放助理資料夾與全域用 link（步驟在 `000_Agent/skills/README.md`）；具體指令在 `000_Agent/rules/safety.md`）、開場先讀（3 個檔；日誌、總清單、名片用到才讀；在別的專案資料夾怎麼做）、遇到什麼，先讀什麼（對照表：刪檔搬檔存檔點 → `rules/safety.md`；合作方式、幫主人寫東西 → `profile/working-style.md`、`profile/writing-style.md`；專案 → `400_Project/README.md`；東西放哪 → 那一格的 `README.md`；索引日誌日記每週回顧 → `rules/memory.md`；被糾正、寫成規則或 skill → `rules/self-improve.md`；加一行檔不在或是空的時候怎麼辦）、當下就記（5 種情況）、東西放哪（精簡表，一格一句話）、觸發詞（含對應的 `/` 指令）。用 `#`／`##`／`###` 標題分段（規矩 7 條各一個 `###`；開場先讀、當下就記也分小標），不用條列裡的粗體當小標。沒有 `@` 匯入：開場要讀的 3 個檔，由助理照「開場先讀」自己讀（開場 hook 不餵檔案內容）；日誌開場不讀，用到才讀（同一段）。「我的 NEVER／ALWAYS 清單」放你自己的規則、`buddyos-lesson` 學到的規則、你自己新增的 workflow 觸發詞；只在早安、整理訊息、收工、每週回顧用的「多做一段」不放這裡，放 `000_Agent/workflows/personal/<流程>.md`（見下面 `000_Agent/workflows/`）。助理的合作習慣（身份與協作方式、幫主人寫東西、草稿輸出規則）在 `profile/working-style.md`（見 `000_Agent/profile/`）。
- **升級時**：升級只換 START～END 之間，標題和 END 後面原樣保留；標題或檔尾段名跟範本不一樣（例如段名是 `## 我的規則`）也照常有效，想改名可以自己改那一行。
- **不放什麼**：你自己的規則不要寫進基本規則段，升級時那段會整段被覆蓋；你新增的觸發詞也不要加在基本規則段那張對照表。
- **為什麼要有**：助理每次開場都會讀它，每次都要做的規則寫在這裡才會每次生效；寫成短的地圖，助理不會被一大份百科稀釋注意力，細節用到才讀。分成兩段，升級才能只換基本規則、不動你自己的。
- **例子**：你想加一個「週報」流程 → 在「我的 NEVER／ALWAYS 清單」加一行 `- 觸發詞「週報」→ 讀 000_Agent/workflows/weekly.md 照做`。
- **誰會寫進去**：基本規則段由 `/buddyos-create` 安裝、升級時整段覆蓋；「我的 NEVER／ALWAYS 清單」是你自己和 `buddyos-lesson`。
- **平常要看嗎**：不用常看；想加自己的規則時看檔尾。
- `CLAUDE.md` 只有一行 `@AGENTS.md`，讓 Claude 讀 `AGENTS.md`；跟 `.claude/` 一樣是系統設定，不用打開。
- 來源：`files/AGENTS.md`（開頭描述、START 那行註解、各 `##` 段、「我的 NEVER／ALWAYS 清單」）、`files/000_Agent/rules/`、`files/CLAUDE.md`、`files/README.md`、`scripts/install.sh`（upgrade 只換 START～END）

### `.git/`、`.gitignore` — 存檔點

- **是什麼**：這個助理資料夾自己的 git 存檔點，預設只在這台電腦。每存一次，就記下當下整個資料夾的樣子，之後改壞了才有東西可以對照。
- **放什麼**：`.git/` 是 git 自己的資料；`.gitignore` 是存檔點**不收**的清單：`.DS_Store` 這類系統雜檔、`.claude/settings.local.json`（個人設定）、`.claude/`／`.codex/` 底下 hook 的暫存狀態、助理資料夾裡的技能捷徑路徑（`/.claude/skills`、`/.agents/skills`；捷徑掛在家目錄，這兩行防資料夾裡有殘留）、升級備份 `000_Agent/.upgrade-bak-*/`、每小時日誌排程的時間記號 `000_Agent/memory/daily/.last-log*`（`.last-log`、`.last-log.new`，每小時都會變，收了只會多出沒意義的存檔點）、Obsidian 的版面檔 `.obsidian/workspace*.json`（開了哪些分頁、視窗多大，一直在變；每小時自動存檔不要被它吵到）、`.env*`、`*.pem`、`*.key`（密碼金鑰類）。升級時只補它沒有的行（見下面「升級」）；已經被存進存檔點的 `.last-log` 不會因此拿掉，之後照樣跟著存。
- **備份到 GitHub**：存檔點本身不是備份，電腦壞了它跟著一起不見。所以建助理時（buddyos-setup 第 6.5 步），助理會用你**自己的** GitHub 帳號建一個**私有** repo（名稱用助理資料夾名稱），接成 `origin`、用 `backup.sh init` 把 repo 記在 `000_Agent/.backup-repo`（一行 `<帳號>/<名稱>`，只寫一次、不覆寫）、推第一次。每次推都走備份程式 `000_Agent/scripts/backup.sh`（固定檔，升級換新；AI 直接 `git push` 推助理資料夾一律被自動關卡擋下〔判斷不出推哪個 repo 也擋；推別的專案一般 push 放行，force 這類照擋；推到網址或路徑不擋、靠規矩〕，備份程式、`.backup-repo`、hook、`.claude/settings.json` 改檔工具也擋，這是防呆、不是防存心改檔）：每小時的日誌排程一開始先補推一次（在「沒有新對話就結束」之前，斷網那幾個小時沒推的會在這裡補上），存完檔再推一次（`daily-log.md` 第 4.5、10 步）。程式推之前會確認：origin 的網址（含 pushurl、insteadOf 換算後的）都是 `.backup-repo` 記的那個 repo；要推的存檔點的整個歷史和目前的檔裡沒有像密碼金鑰的檔名（`.env*`、`*.pem`、`*.key`、`*.p12`、`id_rsa*`、`credentials*.json`……）；`.gitignore` 有 `.env*`、`*.pem`、`*.key`。有一項不過就不推、在日誌寫一句；推失敗（沒網路、沒登入、逾時、GitHub 上有別台推過的新版本）也只寫一句、不擋別的。只推目前分支到 `origin`、絕不 force push；不吃外部的 `-c`／`GIT_CONFIG_*`；不會跳出輸入密碼的視窗（非互動，整個推最多等 2 分鐘）。上次推成功的存檔點與時間記在 `.git/buddyos-backup-state`（不會被存檔點收進去），問「備份有沒有在跑」時用 `backup.sh status` 看。gh 和 GitHub 登入由建助理前的健檢（`buddyos-preflight`）擋在前面，新建時一定接；真的接不上（例如同名 repo、建 repo 失敗）照 buddyos-setup 第 6.5 步照實說、請使用者回報，之後說「幫我備份到 GitHub」再接（步驟在 `000_Agent/rules/safety.md`「備份到 GitHub」）。升級不會自動接。**機密檔名有自動檢查，個資沒有**：push 前不做自動個資檢查（規矩本來就不准把個資寫進檔案、repo 是私有的）。
- **不放什麼**：remote 只有建助理時、或你說要備份時接的那一個 `origin`（你自己帳號的私有 repo），助理不另外加別的 remote、不推到別的地方。
- **為什麼要有**：助理會自己寫檔、搬檔，升級也會換檔；有存檔點，萬一哪裡被改壞，至少看得到每個存檔點前後差了什麼。
- **什麼時候存**（都是有變更才存）：
  - install：git 能用 → `git init`、只設這個資料夾自己的身分（`my-agent`／`my-agent@localhost`，不動電腦的全域設定）、放 `.gitignore`、存「初始安裝」。
  - 每小時：日誌排程（`daily-log-<代號>`，每天 10:30～19:30 每小時一次、一天 10 次〔晚上和半夜的對話隔天 10:30 那次一起補〕，排程見 `000_Agent/workflows/schedules.md`、步驟見 `000_Agent/workflows/daily-log.md`）寫完摘要就存「自動存檔 YYYY-MM-DD HH:MM」，有變更才存；接好 GitHub 備份的再推上去；沒有新對話的那一小時什麼都不做。Claude 桌面版的對話幾乎不會被關掉、「對話結束」的 hook 很少跑，所以改由排程存；真的關掉對話時 hook 也會補存一次（別的 git 正在跑〔`index.lock` 在〕或任何一步出錯，就安靜跳過）。
  - 升級：升級前有沒存的變更先存「升級前存檔」，升級完存「升級到最新版（日期 時間）」。助理資料夾沒有 `.git` → 升級時補建（git 能用才做）。
  - 搬檔：搬進或搬出這個資料夾之前，助理先存一次（照 03）。
- **git 不能用的電腦**：Mac 沒裝開發者工具、也沒有 Homebrew 的 git 時，安裝腳本**不會**去叫 `/usr/bin/git`（那會跳「安裝開發者工具」視窗），只印一行「這台電腦沒有可以用的 git，略過存檔點，其他功能照常」，`RESULT` 照常是 OK；之後也就沒有 `.git/`，hook 什麼都不做。
- **已經是 git repo 的資料夾**（使用者自己弄的）：不重新 init、不改它的設定，只照上面的時機在有變更時存。資料夾放在**別的** git repo 裡面（自己沒有 `.git`）→ 不建，免得兩個 repo 疊在一起，印一行說明。
- **升級**：`.gitignore` **不整份覆蓋**（使用者可能自己加了行），只補範本有、它沒有的行；`.git/` 升級不動，只照上面存兩次。
- **回到上一版**：已定：助理不提供自動還原的功能（2026-10-11 維護者）。使用者要回上一版時，助理只列出最近幾個存檔點給他看，不自己還原，請他找維護者。`git reset --hard`、`git clean`、`git checkout`／`git restore` 蓋回舊版、force push 不管誰說都不准。
- **誰會寫進去**：安裝腳本、每小時的日誌排程（存檔＋推到 GitHub 備份）、hook（對話結束時，只存不推）、助理（搬檔前；建助理時或你說要備份時接 GitHub）。你不用自己動。
- **平常要看嗎**：不用。Finder 預設看不到點開頭的檔，正常。
- 來源：`scripts/install.sh` 開頭註解與 `git_checkpoint`、`scripts/gitignore`、`files/000_Agent/scripts/hooks/agent-hook.sh` 的 `git_checkpoint` 與 end 分支、`files/000_Agent/workflows/schedules.md`、`files/000_Agent/workflows/daily-log.md`（第 4.5 步補推、第 9 步存檔、第 10 步備份到 GitHub）、`files/000_Agent/scripts/backup.sh`（備份程式）、`files/000_Agent/skills/setup/SKILL.md.tmpl`（第 6.5 步）、`files/AGENTS.md`「一定要守的規矩」（不准弄壞存檔點、搬進搬出助理資料夾要使用者同意）、`files/000_Agent/rules/safety.md`「搬檔」「存檔點」「備份到 GitHub」、`files/README.md`

### `.buddyos.env` — 身分牌

- **是什麼**：一張小卡，記這個助理是用哪一版裝的、什麼時候裝／升級、在什麼作業系統、主人的 email。安裝程式和回報問題（`/buddyos-feedback`）會讀它。
- **放什麼**：一行一個 `KEY=value`：`TEMPLATE_VERSION`（裝的版本）、`INSTALLED_AT`、`UPGRADED_AT`、`OS`、`OWNER_EMAIL`（安裝時空白，第一次回報問題時問到 email 才寫）。
- **不放什麼**：密碼、token，以及 email 以外的個資。
- **為什麼要有**：回報問題時要知道使用者裝的是哪一版、是誰回報的；以前靠 git 的 email 猜，Mac 沒裝開發者工具時叫 git 會跳安裝視窗，而且常常只拿到存檔點的假身分。
- **升級**：只換 `TEMPLATE_VERSION`、`UPGRADED_AT`、`OS`，其他行（安裝時間、email）原樣保留；沒有這張卡就在升級時補一份（安裝時間留空）。檢查時找不到只印一行「－」說明，不算失敗。存檔點會收它。
- **誰會寫進去**：安裝腳本、回報問題的 skill。你不用自己動。
- **平常要看嗎**：不用。Finder 預設看不到點開頭的檔，正常。
- 來源：`scripts/install.sh` 開頭註解與 `write_identity`；buddyos-feedback 的 `scripts/send.sh`（`set-email`）

### `000_Agent/` — 助理自己的東西

- **是什麼**：助理做事需要的身分、記憶、技能和固定流程。
- **放什麼**：`profile/`、`rules/`、`memory/`、`knowledge/`、`skills/`、`workflows/`、`scripts/` 七個子資料夾（各自見下面）。這一格的檔名一律用英文。
- **不放什麼**：手上正在做的事（放 `100_Todo/`）、還沒整理的知識（放 `200_Reference/`）、你自己的日記（放 `300_Journal/`）。
- **為什麼要有**：把助理自己要用的東西收在同一格、排在最上面，跟使用者的東西分開；使用者平常不用打開它。
- **例子**：你說「回覆不要那麼長」→ 記到 `000_Agent/memory/feedback_reply_length.md`。
- **誰會寫進去**：助理自己讀、自己寫；`memory/daily/` 的摘要由排程自動寫，`scripts/` 的小程式是自動跑的。
- **平常要看嗎**：不用，平常不用動。
- 來源：`files/000_Agent/README.md`、`files/README.md`、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」

#### `000_Agent/profile/` — 你是誰、助理是誰

- **是什麼**：四個檔，平放在一起。`user.md`（你是誰）、`soul.md`（助理是誰）是地圖，助理每次開場都會先讀；另外兩份用到才讀：`writing-style.md`（你寫給別人的東西的習慣，幫你寫回信、文案、公告時讀）、`working-style.md`（怎麼跟你合作、幫你寫東西、長的東西怎麼給；需求不清楚、有好幾種做法、要改檔、要說找不到、要幫你寫東西之前讀）。`user.md`、`soul.md` 底下各有一段指向子檔、寫清楚什麼時候讀。
- **放什麼**：`user.md` 有名字（你的中文本名和大家常叫你的叫法，用／分開，例：`王小明／小明`；不是 6 題之一，buddyos-setup 在第 1 題後追問，舊助理由 buddyos-upgrade 第 20 項帶填）、稱呼、工作、最想幫忙的事、日記（要／不要），和一段「其他關於我的」：收工的顯示開關 `- 收工：精簡`（預設精簡，改成「詳細」收工會一直顯示完整回覆，只想看一次就說「收工 詳細」；不是 6 題之一，buddyos-setup 不問）和指到 `writing-style.md` 的一行。`writing-style.md` 放你寫給別人的習慣（一行一條，例如 `- 開頭先謝謝對方`），範本只有標題和說明。`working-style.md` 是先放好的預設寫法（怎麼跟你合作、幫你寫東西、長的東西），可改可刪。`soul.md` 是你想要的助理。最上面幾行是建助理時 buddyos-setup 照 6 題的答案填的：`- 你是<稱呼>的專屬助理「<名字>」`、`- 自稱：對話中以「<名字>」自稱`、`- 對主人的稱呼：一律稱「<稱呼>」`、`- 講話方式：<你選的那一項>`（下一行縮排是那一項展開成的幾條具體規則，例如選「直接、先講結論、越短越好」就展開成「先給答案再解釋；能一句講完不要三句；…」；你自己打的講話方式不展開）、`- 名字：<名字>`。範本裡只先放 `- 講話方式：`、`- 名字：` 兩行空的，其他三行和展開是 buddyos-setup 寫入時才補的；稱呼跳過就寫「主人」、名字跳過就不補那三行。下面一段「其他關於你的」指到 `working-style.md`。四份都想寫什麼都可以，都能改、刪、往下加；跟「一定要守的規矩」衝突時照基本規矩。
- **不放什麼**：寫作範例的原文（放 `200_Reference/寫作範例/`，`writing-style.md` 只放整理出來的短規則）。「講話方式」也不是你寫給別人的風格，那是 `writing-style.md`。
- **例子**：你同意把寫法整理成規則 → `writing-style.md` 多一行 `- 開頭先謝謝對方`。
- **誰會寫進去**：建助理時 `buddyos-setup` 問你 6 題、答一題寫一題（`soul.md` 只動最上面那幾行：第 4 題寫 `- 講話方式：` 並在下一行加展開，第 6 題寫 `- 名字：` 並在 `- 講話方式：` 上面補「你是…」「自稱」「對主人的稱呼」三行；判斷題目答了沒只看 `- 講話方式：`、`- 名字：` 兩行；不動下面的段落）；`writing-style.md` 助理問過你、你同意才寫；你說「日記先不要了」，助理會把日記設定改成不寫；想讓收工一直顯示完整的，跟助理說或自己把 `- 收工：精簡` 改成 `詳細`；其他內容你自己改。
- **升級**：四個檔都不在 FIXED_LIST，升級不覆蓋、不改寫、不拆。`user.md` 沒有 `- 收工：` 這行 → 當作精簡，不用補。`user.md` 裡有「我寫東西的風格」、`soul.md` 裡有「我想要的助理」段的，留在原處、照樣有效（基本規矩「檔不在或是空的」那段叫助理兩邊都看）。升級只補沒有的子檔：`writing-style.md` 補範本（本來就是空白說明）；`working-style.md` 看情況補：`soul.md` 沒有「## 我想要的助理」而且升級前的 `AGENTS.md` 沒有 `soul.md 預設已搬出` 那行註解 → 補含內建預設寫法的範本；其他（`soul.md` 已經有那段，或你自己刪掉了）→ 補一份空白的（只有標題和說明），不重複預設、刪掉的也不加回來（來源：`scripts/install.sh` upgrade 第 3、3.5 步）。升級不改 `soul.md`，也不會補最上面的「你是…」「自稱」「對主人的稱呼」三行和講話方式的展開：想補，跟助理說「把我的稱呼和你的名字補進你的設定」就好，它會照 `soul.md` 的格式補。
- **平常要看嗎**：不用常看。
- 來源：`files/000_Agent/README.md`、`files/000_Agent/profile/`（四個檔）、`files/AGENTS.md`「你是誰」「開場先讀」「遇到什麼，先讀什麼」、`files/200_Reference/writing-samples/README.md`（裝出來在 `寫作範例/`）「跟 writing-style.md 的關係」、`files/000_Agent/skills/setup/SKILL.md.tmpl`「第 2 步」、`files/000_Agent/skills/setup/journal-README.md`「不想寫了」

#### （家裡沒有 `000_Agent/rules/`）— 基本規則的細節在 plugin

- **是什麼**：`AGENTS.md` 地圖指過去的基本規矩細節，不在助理資料夾，跟著 plugin 走（`buddyos` skill 的 `rules/`），遇到那種情況助理才讀：`company.md`（基本規矩本體，每次都讀）、`paths.md`（說明裡寫的位置怎麼對）、`triggers.md`（觸發詞對照表、在助理資料夾外聽到觸發詞）、`personal.md`（流程的個人加段）、`safety.md`（刪檔、搬檔、存檔點、備份到 GitHub、回到上一版、被擋下來的具體做法）、`memory.md`（索引、日誌、日記、每週回顧）、`self-improve.md`（收工和每週回顧的回顧、被糾正到第 3 次、規則還是 skill、重複做的事）、`record-format.md`（資料卡、決定紀錄）、`find-home.md`、`no-home.md`。說明、README 裡寫到 `000_Agent/rules/<檔>` 的，照 `paths.md`（說明裡寫的位置）讀 plugin 裡同名的那份。
- **不放什麼**：你自己的規則（寫在 `AGENTS.md` 檔尾）；某一格放什麼（寫在那一格的 `README.md`）；找專案、接專案（寫在 `400_Project/README.md`）。
- **誰會寫進去**：plugin 自己；更新 plugin 就換新，助理不改。舊助理資料夾裡還有 `000_Agent/rules/` 影本的，升級時沒改過的搬進 `000_Agent/.company-copies-*`，改過的不動、列給你看。
- **平常要看嗎**：不用。
- 來源：plugin 的 `skills/buddyos/rules/`、`files/000_Agent/README.md`（開頭的說明）、`scripts/install.sh` 開頭註解（第 1.5 步搬官方影本）

#### `000_Agent/memory/` — 助理的記憶

記憶分兩層：`MEMORY.md` 索引底下掛 `feedback_` 檔（和參考資料清單 `參考資料清單.md`），另外一層是 `daily/` 每日日誌。`memory/` 只放這幾樣（索引太長時搬出來的長清單，例：排程明細，也放這裡、索引留一行指過去），不自創其他檔名開頭。人跟事的關係（誰負責什麼）、東西在哪、參考素材不在這裡，寫在 `200_Reference/`。（來源：`files/000_Agent/README.md`、`files/AGENTS.md`「當下就記」）

- **`MEMORY.md`**
  - 是什麼：記憶的索引，開場就讀，要保持精簡（上限 200 行，見 `record-format.md` 第 9 節）（助理開場要整份讀，太長會佔掉對話空間；超過 5000 字開場 hook 會提醒助理建議瘦身，每週回顧會列瘦身建議：先拿掉做完、不會再問的，長清單搬到 `memory/` 自己的檔、索引留一行指過去，不把好幾個檔併成一行；你說好才改）。
  - 放什麼：「上次回顧：」日期；「排程：」（空的 = 排程還沒建，開場 hook 會請助理照 `workflows/schedules.md` 建；建好或確定建不了，助理會寫上日期和結果）；「給 Claude 的指示：」（空的 = 使用者還沒在 Claude Desktop「設定 → 帳號（Account）→ 給 Claude 的指示（Instructions for Claude）」貼助理那一行，建完時 `/buddyos-create` 會帶貼、升級的人開場 hook 會提醒；貼好或跳過，助理會寫上日期和結果）；和「索引」：指路牌，一個檔一行、一句話寫什麼時候讀它，指到 `memory/` 裡的檔、專案的 `決定紀錄.md`（開場才知道有這份）；`200_Reference/` 的檔不逐份掛，索引只留一行指到 `參考資料清單.md`。
  - 不放什麼：內容本身。索引只有一行摘要，內容在各自的檔；同一個檔追加內容不重複加索引。
  - 例子：`- [feedback_reply_length.md](feedback_reply_length.md) — 回覆長度怎麼抓`、`- [參考資料清單.md](參考資料清單.md) — 200_Reference/ 每份檔一句話；找參考先看這份`。
  - 誰會寫進去：助理（記東西時加索引）；「上次回顧」建助理時 `buddyos-setup` 填當天，跑完每週回顧（`000_Agent/workflows/weekly-review.md`）助理更新；「排程」由助理照 `schedules.md` 寫（沒有這行時開場當作空的，建好時補在「上次回顧：」下面）。
  - 升級：不在 FIXED_LIST，升級不覆蓋使用者的 `MEMORY.md`（沒有這個檔才補一份範本）（來源：`scripts/install.sh` upgrade 第 3 步）。裡面如果有一行「建立完成：」，不用理它、不用刪；「上次沒建完」看 `user.md`、`soul.md` 有沒有空白欄位（見 01 情況 2）。
  - 平常要看嗎：不用。
  - 來源：`files/000_Agent/memory/MEMORY.md`、`files/AGENTS.md`「當下就記」、`files/000_Agent/skills/setup/SKILL.md.tmpl`「第 0 步」
- **`參考資料清單.md`**
  - 是什麼：`200_Reference/` 每份檔一行、一句話寫裡面有什麼；`MEMORY.md` 索引只留一行指到這份，索引才不會越來越長。
  - 例子：`- [沙發保養](../../200_Reference/沙發保養.md) — 哪幾款不能水洗、怎麼清`。
  - 誰會寫進去：助理（記新的參考檔時加一行；封存時那行改墓碑）；記憶整理（說「整理記憶」時）對一次有沒有漏。
  - 升級：新建助理範本就附空的一份（範本檔名 `files/000_Agent/memory/ref-list.md`，裝出來改成中文名）；舊助理升級時不自動補，`buddyos-upgrade` 第 13 項先把索引裡的參考檔行列給你看，你說好才建、才搬。
  - 平常要看嗎：不用；想知道記過哪些參考資料時可以翻。
  - 來源：plugin 的 `buddyos/rules/memory.md`「索引」、`buddyos-remember` 第 4 步
- **`feedback_<英文主題>.md`**
  - 是什麼：你糾正或肯定助理做法的紀錄。
  - 放什麼：被糾正、被肯定的做法。
  - 不放什麼：待辦、知識、東西在哪、參考素材（各有各的格）；分不出來放哪的（放 `200_Reference/`）；不要自創其他檔名開頭。
  - 例子：「回覆不要那麼長」→ `feedback_reply_length.md`。
  - 誰會寫進去：助理自動記，不用等你說「記下來」。
  - 平常要看嗎：不用。
  - 來源：`files/AGENTS.md`「當下就記」、`files/000_Agent/README.md`「兩個例子」
- **資料卡**：`feedback_*.md` 和 `200_Reference/` 的檔（`raw/` 底下原檔轉出來的 md 不用），開頭有一塊資料卡（類型七選一：偏好、決定、事實、推論、暫時、待驗證、參考；重要度高／中／低；記錄日、最後確認、失效），記憶整理（說「整理記憶」時）照它把到期的拿出來重查，只搬不刪。新記、這次動到的才補；升級時舊的一次補（先算份數、你說好才補）。
  - 來源：plugin 的 `buddyos/rules/record-format.md`、`buddyos-remember` skill 第 3 步、`buddyos-upgrade` 的 `checklist.md` 第 10 項
- **`tidy/`、`archive/`**（記憶整理建的）：`tidy/<日期>.md` 是記憶整理的報告（做了什麼、放進 Ask_God 的題目標題、下週到期的；要你定的事本身在 `100_Todo/ask_god/`）；`archive/` 收封存的舊記憶（`MEMORY.md` 或參考資料清單那行留墓碑找得回來）。
  - 來源：plugin 的 `buddyos-memory-tidy` skill
- **`reference_<英文主題>.md`**：`memory/` 不開這種檔；「東西在哪（不屬於任何專案的）」記 `200_Reference/<中文主題>.md`，屬於專案的記名片「東西在哪」。
  - 升級時看到記憶裡還有這種檔，助理照 01 情況 2 第 3 步把它搬到 `200_Reference/` 或專案名片、更新參考資料清單（還沒有清單的照舊更新 `MEMORY.md` 索引）。
  - 來源：`files/AGENTS.md`「當下就記」、`scripts/install.sh` upgrade 第 5.6 步
- **`daily/` — 每日日誌**
  - 是什麼：助理的工作日誌，一天一個檔。
  - 放什麼：「今天做了什麼」的摘要。摘要一天可以有好幾段：每小時的日誌排程讀對話紀錄追加 `## HH:MM 摘要`（你在其他專案資料夾開的 Claude、Codex 對話也算，寫在摘要底下的「其他資料夾」小段，一個資料夾一行；同一台電腦另一個助理資料夾裡開的對話不算，那個助理自己會寫；你說「今天先這樣」「先到這」，或 18:00 以前說「收工」時，助理也追加一段），18:00 以後收工時再追加一段 `## 收工摘要` 當總結（當天沒有收工摘要的話，隔天排程第一次跑時補一段，通常是 10:30）；每段最多 10 行（做了、決定、待辦；每條冒號後標【高】【中】【低】、最後附對話編號；一個決定一行、後面用括號帶一句為什麼；「決定」只寫你說了算的，助理的建議寫在待辦標「助理推」）。開場會把最近 3 天標【高】的帶給助理看。
  - 不放什麼：對話內容；摘要不寫客戶個資、金額明細、token、密碼。你自己的心得反思也不放這裡，那是 `300_Journal/`。
  - 例子：排程下午追加 `## 14:30 摘要`「做了：回廠商報價的初稿」，收工再追加 `## 收工摘要`，都不寫是哪位客戶。
  - 誰會寫進去：摘要是每小時的日誌排程（排程見 `000_Agent/workflows/schedules.md`，步驟見 `000_Agent/workflows/daily-log.md`）追加，你說「收工」「今天先這樣」時助理也追加。只追加，原有內容不改。開場不讀日誌；主人問到最近做了什麼、要接著之前的事做時，助理照 `AGENTS.md` 再讀最近幾天的日誌。
  - 平常要看嗎：不用。
  - 來源：`files/000_Agent/rules/memory.md`「日誌」、`files/000_Agent/README.md`、`files/000_Agent/workflows/schedules.md`、`files/000_Agent/workflows/daily-log.md`、`files/000_Agent/skills/setup/journal-README.md`「不放什麼」；資料夾由安裝腳本建（`scripts/install.sh`）

#### `000_Agent/knowledge/REPOS.md` — 專案總清單

- **是什麼**：所有專案去哪找的總清單，一個專案一行；上面另有「常用工作目錄」和「快查表」兩張表。是 `knowledge/` 目前唯一的檔。
- **放什麼**：三張表。
  - **常用工作目錄**（名稱｜位置｜備註）：使用者給的資料夾或 Google 雲端硬碟連結，一個一行，不做名片（連結的備註寫「Google 雲端硬碟連結」，不掃第一層；要找裡面的東西，有 Google Drive 連接器就用它）。助理在裡面隨便讀、隨便找；整片的範圍（整顆硬碟、`/Users`、`C:/Users`、家目錄本身）不收；密碼和金鑰不讀、不抄，例如 `.env`、私鑰。備註只寫一看就知道的類型（有 `.git` → 程式碼；有 `.obsidian` → Obsidian 筆記庫），看不出來就空著。
  - **快查表**（名稱｜位置｜備註）：助理記下常用工作目錄時，順手掃那個資料夾**第一層**自動列出來的（只列子資料夾名稱，不讀內容），沒有名片，一個子資料夾一行。備註不編：裡面有 `.git` → 「程式碼」＋ git 網址（拿掉帳號密碼）；最上層有 `README*` → 讀前 20 行抄一句用途；都看不出來 → 「（待補）」。第一層超過 60 個 → 只記有 `.git` 或 `README*` 的，並跟使用者說一句。接成專案後，那一行移到「專案」表（不留兩份）。
  - **專案**：欄位是 專案｜名片｜主要位置｜備註。名片指到 `400_Project/<專案名稱>/README.md`；主要位置是那個專案的東西最主要放在哪（資料夾路徑或網址）。備註寫這個資料夾是做什麼的：`<類型>。<用途一句話>；別名：…；注意：…；相關連結：…`，用不到的段省略。
  - 使用者提到專案表上沒有的東西時，助理照這個順序找：記憶 → 專案表 → 快查表 → 常用工作目錄裡找（雲端硬碟、以前的對話也可以）→ 找不到才問；找到記回總清單。
- **不放什麼**：專案的細節（目標、狀態、下一步、所有路徑寫在名片）；已經結束、沒接進來的專案（接進來之後才結束的留著那一行：名片欄改成 `401_Project_Archive/<專案名稱>/README.md`（加了年份的照新名稱）、備註最前面加「已結束」）；檔案內容、客戶個資、密碼；快查表不讀子資料夾裡面的內容。
- **為什麼要有**：使用者提到某個專案時，助理先查這一張就知道名片在哪、東西大概在哪，不用每次問「那個放哪」；快查表讓使用者只講一個名字（例如「看一下 campaign-site」）助理就找得到位置，不用每個都先做名片；表上沒有就自己找，找到記回這張。名片是一個專案一張，這張是全部專案的入口。
- **例子**：常用工作目錄 `| code | /Users/xiaoming/Documents/code | |`；快查表 `| campaign-site | /Users/xiaoming/Documents/code/campaign-site | 程式碼 https://github.com/<組織>/campaign-site |`；專案 `| 雙11活動 | 400_Project/雙11活動/README.md | 雲端硬碟/行銷/雙11 | 雲端資料夾。雙11活動企劃和素材，11/11 上線；別名：雙11頁 |`。
- **誰會寫進去**：照 03 接專案（見 SKILL.md「參考檔一覽」） 接專案、專案換地方時，助理列草稿、你確認過才寫；**名片和這一行一定一起改**。常用工作目錄是你告訴助理平常的東西放在哪幾個資料夾時，助理直接寫進去，寫完接著掃第一層寫快查表（Google 雲端硬碟連結不掃）（03 第 2 步；建助理時 buddyos-setup 第 5 步也照它）。開場不自動讀，提到專案才讀。
- **平常要看嗎**：不用；想看手上有哪些專案時看。
- **升級**：範本裡有一份空表，install 照常裝；升級**不覆蓋**（不在 FIXED_LIST），沒有這個檔時升級會補一份空表（來源：`scripts/install.sh` 開頭註解、upgrade 第 3 步）。`REPOS.md` 沒有「常用工作目錄」或「快查表」那段 → 助理真的要寫那張表時才默默補段，不跟使用者講（來源：`references/03-project-intake.md`「先讀這幾份」）。
- 來源：`files/000_Agent/knowledge/REPOS.md`、`files/000_Agent/README.md`（`knowledge/` 那列）、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、`files/400_Project/README.md`、`references/03-project-intake.md`

#### `000_Agent/skills/` — 助理的技能

- **是什麼**：skill 是一份「某類工作怎麼做」的步驟說明（SOP），遇到那類工作助理自己拿出來照做。
- **放什麼**：一個 skill 一個資料夾，`000_Agent/skills/<名字>/SKILL.md`，開頭要有 `name`、`description`。範本只放 `README.md`，剛建好沒有任何 skill；內建的 skill（`buddyos-setup` 第一次見面問 6 題、`buddyos-remember` 記東西、`buddyos-lesson` 把被糾正的地方變成規則，和收工、早安、待辦這些）都在 plugin 裡，不放這裡。這裡只放你自己的、別人給的、內建 skill 的自己版本（`-custom` 結尾）。
- **怎麼被讀到**：這裡是唯一的母版。安裝、升級時在家目錄建全域捷徑：`~/.claude/skills/<名字>`（Claude）、`~/.agents/skills/<名字>`（Codex），每個 skill 一條、都指到 `000_Agent/skills/<名字>`；所以在別的資料夾開對話也看得到這些 skill（規則和記憶則只有在助理資料夾才有）。新寫的 skill 要讓全域看得到，打一次 `/buddyos-upgrade`。升級對已經在的捷徑：指對 → 跳過；指到別的存在的地方（例如另一個助理的同名 skill）→ 不動、印一行 `－`、不算失敗；壞掉（指到不存在的地方，多半是同一台電腦搬過位置或改名）→ 自動搬進 `000_Agent/.upgrade-bak-*/global-skills/`（install 沒有備份資料夾就建一個）、重建新的，印一行 `－`、不算失敗；check 看到壞掉的只列 ✗ 提示打一次升級（來源：`scripts/install.sh` 的 `make_global_skill_links`、`check_global_skill_links`）。助理資料夾裡如果有 `.claude/skills`、`.agents/skills` 捷徑，升級時搬進 `000_Agent/.upgrade-bak-*/`，不刪。
- **不放什麼**：聽到觸發詞才跑的一串固定步驟，那是 `workflows/`。
- **例子**：回廠商報價每次都照同一套步驟做 → 跟助理說「把這個做法做成 skill」，它放進 `000_Agent/skills/<名字>/`（這是一般性的例子）。
- **誰會寫進去**：範本只帶 `README.md`（升級時整份換新）；新的由助理在你要求時寫，或照 `README.md`「裝別人給的 skill」裝。⏸️ 選配 skill 怎麼發還沒定。
- **平常要看嗎**：不用。
- 來源：`files/000_Agent/skills/README.md`「放在哪」、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、`scripts/install.sh` 開頭註解（家目錄捷徑）

#### `000_Agent/workflows/` — 固定流程

- **是什麼**：你打一個 `/` 指令或說一個觸發詞，助理就讀這裡對應的檔，照裡面的步驟做。兩種叫法效果一樣。
- **放什麼**：`wrapup.md`（`/wrapup` 或觸發詞「收工」）、`journal.md`（`/journal` 或「寫日記／日記」，選了寫日記才用）、`weekly-review.md`（`/weekly-review` 或「每週回顧」，平常由每週排程帶起來）、`morning.md`（`/morning` 或「早安／今天有什麼」：今天的行程、重要未讀信、待辦，只讀；預設每天 08:30 由早安整理排程帶起來）、`schedules.md`（「建排程」，沒有 `/` 指令：建每小時日誌、每週回顧、早安整理、每小時整理訊息這四個排程，建排程時另外補一份 `incoming.md`；也管「週四三點提醒我…」這種只跑一次的提醒；第一次在助理資料夾開對話時由開場 hook 帶起來）、`daily-log.md`（每小時日誌排程每次跑的步驟，沒有觸發詞、沒有 `/` 指令，排程的 prompt 只是指路卡、指到這份）、`memory-tidy.md`（「整理記憶」，不預設排程）、`wiki-lint.md`（「整理 wiki」，不預設排程）。觸發詞、`/` 指令和 skill 的對照表在基本規矩 buddyos 的 `rules/triggers.md`。
- **`/` 指令放哪**：`.claude/commands/wrapup.md`、`journal.md`、`weekly-review.md`、`morning.md`，內容只有一行：用 Skill 叫 plugin 對應的 skill（`buddyos-wrapup` 這類，跟指令檔名不一樣；寫 `buddyos:<名字>`，叫不到才說 plugin 沒裝或沒開）。`000_Agent/workflows/` 範本的 8 份固定流程（`wrapup`、`journal`、`weekly-review`、`morning`、`daily-log`、`schedules`、`memory-tidy`、`wiki-lint`）也是同樣寫法的一行指路檔，升級整份換新。安裝腳本從 `scripts/commands/` 複製過去（不用捷徑，Windows 也能用）；升級時照 plugin 附的檔覆蓋這幾個（舊的先備份），`.claude/commands/` 裡你自己加的其他檔不動。只有 Claude 有，Codex 講觸發詞。
- **個人加段**：`personal/morning.md`、`incoming.md`、`wrapup.md`、`weekly-review.md` 放你要早安、整理訊息、收工、每週回顧多做的段落（一段一行，寫明做什麼、放回覆哪一段）。四個 skill 的「開始前」會讀它，有就照做、結果放進回覆；收工另有第 5.5 步專門做加段、回覆格式留了位置。不放 `AGENTS.md` 清單是因為清單每輪都載入，流程專用的放那裡會把每輪都要守的規則淹掉。舊助理清單裡已經寫的照樣有效；`/buddyos-upgrade` 第 17 項列出建議、說好才搬（原文不改）。範本只放 `personal/README.md`（說明，升級換新），加段檔是使用者的，升級不碰。寫日記、每小時日誌、記憶整理、wiki 整理還不讀加段。做法在基本規矩 `buddyos/rules/personal.md`。
- **不放什麼**：單一類工作的做法（那是 `skills/`）。你新增的觸發詞不要加在 `AGENTS.md` 基本規則段那張表，要寫在「我的 NEVER／ALWAYS 清單」。
- **例子**：你說「收工」→ 助理照 `wrapup.md` 把 `100_Todo/` 做完的打勾、寫今天的摘要進日誌。
- **誰會寫進去**：內建八份指路檔隨範本來；`incoming.md`（每小時整理訊息排程的指路檔，指到 plugin 的 `buddyos-incoming`）由建排程時（`buddyos-schedules` 第 7.5 步）放；新的由助理在你要求時寫，並在「我的 NEVER／ALWAYS 清單」加一行觸發詞；要 `/` 指令就請助理在 `.claude/commands/<名字>.md` 放一行指到那個 workflow。
- **平常要看嗎**：不用。
- 來源：`files/000_Agent/workflows/README.md`、`files/000_Agent/workflows/personal/README.md`、buddyos 的 `rules/triggers.md`、`files/000_Agent/workflows/wrapup.md`（收工的步驟）、`scripts/commands/`、`scripts/install.sh` 開頭註解與 FIXED_LIST

#### `000_Agent/scripts/` — 自動跑的小程式

- **是什麼**：助理自動跑的小程式。三支：hook `scripts/hooks/agent-hook.sh`（下面講的六件事，「攔刪檔」那件轉交給下一支）、安全關卡 `scripts/hooks/safety-gate.sh`（攔刪檔與救不回來的指令；跟 agent-hook.sh 分開，其他提醒改壞也不會連累它；它不在或壞掉一律擋），寄出關卡 `scripts/hooks/outbound-gate.sh`＋`outbound_gate.py`（Claude 和 Codex；Codex 沒有確認框，在 Codex 裡跳框的情況一律擋：連接器的寄信、轉寄、建草稿、發 Chat、分享、行事曆邀請、回邀請、建轉寄規則執行前先看參數；排程對話一律擋〔只放行 `config/outbound-allow.txt` 白名單的 Chat、建草稿（改既有草稿一律擋、改建只放組織網域的新草稿）、寄給全是組織網域的信、沒有受邀人的行程〕，有人在場跳確認框（白名單 Chat、建草稿不跳框直接放行；改既有草稿一律擋、改建只放組織網域的新草稿）、直接寄給組織網域以外的擋；草稿的外部收件人不幫你填（Claude 終端機由關卡自動拿掉；Code 分頁、Cowork、Codex 先擋下請助理拿掉重建，Code 分頁是還沒實測不是不支援），每次記到 `logs/outbound/`；程式壞掉一律擋），和備份程式 `scripts/backup.sh`（每小時排程呼叫它把助理資料夾推到你自己的 GitHub 私有 repo，見上面「存檔點」的「備份到 GitHub」）。另外還有每小時日誌先跑的 `scripts/daily-log/has-new.sh`（Windows 用 PowerShell、沒有 bash 時跑同一套的 Python 版 `has-new.py`；用程式看上次之後有沒有新對話，跳過排程自己跑的、子代理、同一台電腦別的助理資料夾的對話；沒有就由它補推備份、記下這次讀到哪後結束，排程不用叫 AI 讀規矩，省用量）、待辦程式 `scripts/todo/`、Ask_God 程式 `scripts/ask_god/`（見下面各自的段）。都是固定檔，升級換新。
- **放什麼**：六件事：開場只送提醒、不餵檔案內容（`user.md`、`soul.md`、`MEMORY.md` 由助理照 `AGENTS.md` 自己讀，日誌用到才讀）——上次每週回顧超過 7 天就請助理問要不要做（一天只提一次，Claude、Codex 都一樣）、`MEMORY.md` 的「排程：」是空的（只有 Claude）就請助理照 `workflows/schedules.md` 建排程、`MEMORY.md` 超過 5000 字就加一句提醒，請助理建議在每週回顧瘦身索引（照 UTF-8 字元算，中文一字算 1）、`MEMORY.md` 的「給 Claude 的指示：」是空的或沒有這行（只有 Claude）就請助理帶使用者到 claude.ai 貼助理那一行，四種都沒有就什麼都不送；送訊息時做的兩件事（每場對話每天第一則記一行時間、對話快滿時提醒收工；對話結束時另有備援，沒記過時間才補、有 `.git` 就存一個存檔點）；指令執行前攔刪檔與救不回來的指令；建、改 Routine（排程）之前，這場對話沒用 Read 讀過 `workflows/schedules.md` 就擋下、請助理先讀（只有 Claude；讀不到對話紀錄就放行）。日誌摘要和每小時存檔點不在這裡，是排程做的。
- **不放什麼**：README 沒寫。
- **例子**：今天第一次在一場對話裡送訊息 → 它在今天的日誌追加一行時間。
- **誰會寫進去**：範本內建，升級時會換新。
- **平常要看嗎**：不用動。
- 來源：`files/000_Agent/README.md`（`scripts/` 那列）、`files/000_Agent/scripts/hooks/agent-hook.sh` 開頭註解（start 分支）、`files/000_Agent/scripts/hooks/safety-gate.sh` 開頭註解、`files/000_Agent/scripts/hooks/outbound_gate.py` 開頭註解、`files/AGENTS.md`「一定要守的規矩」（終端機指令自動關卡）、`files/000_Agent/rules/memory.md`「日誌」

#### `000_Agent/incoming/` — 整理收進來的訊息的進度

- **是什麼**：每小時整理 Chat、信（`buddyos-incoming`）時記的進度和結果。第一次整理時才建。
- **放什麼**：`state.json`（每個管道上次讀到哪、處理過的訊息編號，Chat 留 14 天、信留 3 天，Chat 沒點名你的略過訊息、你自己發的不記；建過的［待確認］待辦）；`log/<YYYY-MM-DD>.md`（每次整理判出的交辦、相關、對方回了哪件等回覆的待辦）；`cases/`（你說「不是交辦」或刪掉的判錯題，含原文，只留在你的資料夾）。
- **不放什麼**：電話、email、地址、客戶資料；交辦的待辦本身（在 `100_Todo/` 一件一個檔，標題開頭「［待確認］」）。
- **例子**：林經理在群組點名你要文案 → 多一件待辦 `100_Todo/<日期時間>-［待確認］給雙11 banner 文案….md`（來源欄記這則的編號），`state.json` 記下這則的編號，下一輪不再重判。
- **誰會寫進去**：助理（整理訊息時）。
- **平常要看嗎**：不用；想看今天有誰找你，看 `log/` 當天那份，或說「看一下新訊息」。
- 來源：plugin 的 `skills/buddyos-incoming/SKILL.md`「狀態：記在家裡」

### `100_Todo/` — 手上正在做的事

- **是什麼**：你手上正在做的事（待辦）、臨時草稿、還沒歸到任何專案的東西。
- **放什麼**：待辦一件一個檔 `100_Todo/YYYY-MM-DD-HHMM-<標題>.md`，由助理叫待辦程式 `000_Agent/scripts/todo/todo.py` 建；檔頭記標題、狀態（進行中／等回覆／要討論／想做）、等誰、流程、期限、專案、建立日、完成日、來源，內文寫細節、原因、下一步、連結（`- ` 開頭，不用勾選框）。標題 20 字內、動詞＋對象。新的事一律先放這裡；同一個主題累積到第三件事（草稿、待辦合計 3 次）時，助理問你一次要不要開成專案。沒有 Python 時助理照 `FORMAT.md` 手寫同樣的檔。
- **不放什麼**：知識（例如產品怎麼保養，放 `200_Reference/`）；屬於某個專案的待辦（放 `400_Project/<專案名稱>/todo/`）、草稿（直接放 `400_Project/<專案名稱>/`）。
- **為什麼要有**：一件一個檔，程式記、搬、產生總表不會漏；早安、收工、整理訊息、Desktop 擴充都照同一套讀。
- **例子**：你說「週五前要回廠商報價，要先跟阿明確認運費」→ 多一個檔 `100_Todo/2026-10-26-1430-回廠商報價.md`，狀態「等回覆」、等「阿明」、期限那個週五，內文 `- 先跟阿明確認運費再回`。接好 Chat、信箱後，阿明回在那一串，整理訊息會在這件記一行「對方回了（M/D HH:MM）：<重點>」、改成「要討論」、開一題 Ask_God 問你下一步；建的時候講了「回了之後…」，內文多一行「- 收到後：<情況> → <要做什麼>」，不會傳到外面的照做，要發 Chat、寄信、建會議、在別的系統送出的先放 Ask_God 問你。
- **誰會寫進去**：助理自動記；你說做完了、或助理確定做完，當下用待辦程式標做完（寫完成日、搬進 `archive/`；沒把握不動）。收工時對一次帳，並列出這場對話裡你講過、還沒做完也還沒記的事，問你要不要記成待辦，你說好才記。
- **平常要看嗎**：會常看，你手上的事都在這。
- **待辦總表**：`100_Todo/todo總表.md` 由待辦程式產生（每次記、做完、改待辦自動重產），按「非專案」、各專案分組、照狀態排，一般條列、不放勾選框，**只能看、不手改**；`100_Todo/00_待辦總表.md` 把它嵌進 Obsidian 給你看，一樣只能看（不再用 Tasks 外掛，已裝的不用移除）。兩頁都不是待辦檔：助理不往裡面寫、不加進記憶索引、對帳時跳過。`00_待辦總表.md` 在固定檔清單：升級時整份換新（舊的先備份）。
- **舊版的舊格式**（主題檔裡一行一個 `- [ ]`、`<專案名稱>_待辦.md`）：升級時 `/buddyos-upgrade` 帶著一次轉完（先預覽、你說好才轉、再說好才把舊檔搬 `archive/`）。轉完前助理讀待辦兩邊都看，開場會提醒還沒轉。
- 來源：`files/100_Todo/README.md`、`files/100_Todo/00_todo-index.md`（裝出來叫 `00_待辦總表.md`）、`files/000_Agent/scripts/todo/FORMAT.md`、plugin 的 `buddyos-todo` skill、`files/000_Agent/workflows/wrapup.md`

#### `100_Todo/drafts/` — 長草稿

- **是什麼**：助理幫你寫的長草稿（企劃、報告、長回信），還沒歸到任何專案的，存一份在這裡，之後找得回來。屬於專案的草稿直接存進那個專案資料夾。
- **放什麼**：一篇一檔，檔名 `YYYY-MM-DD_主題.md`。對話裡助理會先給摘要、關鍵決定和要你選的地方，全文另存這裡。
- **不放什麼**：一句話就講完的短回覆；定稿或不用了的草稿（搬到 `archive/`）；客戶個資。
- **為什麼要有**：長草稿只留在對話裡，對話一關就找不到；集中放一格，下次說「上次那份企劃草稿」就找得到。
- **例子**：`100_Todo/drafts/2026-10-08_尾牙活動企劃.md`。
- **誰會寫進去**：助理寫長草稿時順手存。不加進 `MEMORY.md` 的索引（⏸️ 預設，維護者可改）。
- **平常要看嗎**：想找回草稿時看。
- 來源：`files/100_Todo/drafts/README.md`、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、`files/000_Agent/profile/working-style.md`「長的東西」

#### `100_Todo/archive/` — 做完的待辦和草稿

- **是什麼**：做完的待辦檔、定稿或不用了的草稿，收在這裡，`100_Todo/` 才不會越堆越亂。
- **放什麼**：整個檔搬進來，檔名不改。
- **不放什麼**：還在做的待辦、還在改的草稿；結束的專案（搬到 `401_Project_Archive/`，見下面；已經放在這裡的照舊留著）；要刪的東西（助理不用 rm 刪檔，要刪就列清單、你說好才搬進垃圾桶）。
- **為什麼要有**：不刪、只收起來，以後要翻還在。
- **例子**：你說「廠商報價做完了」→ 助理用待辦程式把 `100_Todo/2026-10-26-1430-回廠商報價.md` 搬到 `100_Todo/archive/`；草稿定稿了 → 從 `drafts/` 搬來，說一句從哪 → 到哪。
- **誰會寫進去**：助理。都是助理資料夾裡面的搬動，照 `files/000_Agent/rules/safety.md`「助理資料夾裡面的搬動」直接搬，不先問（目的地同名不搬、`mv -n`、搬完核對照舊）；搬進或搬出助理資料夾才要先列清單問你。
- **平常要看嗎**：想翻舊東西時看。
- 來源：`files/100_Todo/archive/README.md`、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、company.md「一定要守的規矩」

#### `100_Todo/ask_god/` — 要你回答的問題（Ask_God）

- **是什麼**：助理要你回答、拍板的問題，一題一個檔；答完搬到 `100_Todo/ask_god/archive/`。名字統一叫 Ask_God。
- **放什麼**：`100_Todo/ask_god/YYYY-MM-DD-HHMM-<短標題>.md`，由助理叫 Ask_God 程式 `000_Agent/scripts/ask_god/ask.py` 建；檔頭記標題、誰問的、哪天問的、最晚哪天要答（選填）、背景在哪個檔、又遇到幾次、哪天答的、答案寫回了沒、接著建的待辦（選填），內文寫問題、A／B 選項、助理推哪個，答完加「答案」段。沒有 Python 時助理照 `FORMAT.md` 手寫同樣的檔。
- **不放什麼**：對話中當場就能問的（助理直接問你）；你要去問別人、等別人回的（那是待辦，放 `100_Todo/` 第一層，狀態「等回覆」）。
- **為什麼要有**：以前要你回答的問題散在記憶整理、wiki 整理的報告裡，容易漏；放一個地方，早安、每週回顧、開場都看同一處。
- **例子**：記憶整理發現「報價含稅」「報價未稅」兩條都是你說的 → 多一個檔 `100_Todo/ask_god/2026-10-31-1700-報價含稅還是未稅.md`，A／B 和助理推哪個；你說「Ask_God」，助理一次問一題，你答「含稅」→ 寫進題目、搬進 `archive/`、把答案寫回那份參考檔。
- **誰會寫進去**：助理（排程裡、你不在、這場問不完的才放）、記憶整理、wiki 整理。同一件事（同一份背景檔、標題差不多）不重複放，只記又遇到幾次；沒有題數上限，沒答的再多新題也照放。
- **平常要看嗎**：不用打開；說「Ask_God」「有什麼要問我的」助理會一題一題問。早安會列題數和最舊幾題，開場會提一句「有 N 題沒答」。
- **總表**：`100_Todo/Ask_God.md` 由程式產生（建、答題目時自動重產），一般條列、不放勾選框，**只能看、不手改**；它不是待辦檔，助理對帳待辦時跳過。
- 來源：`files/100_Todo/ask_god/README.md`、`files/000_Agent/scripts/ask_god/FORMAT.md`、plugin 的 `buddyos-ask-god` skill

### `200_Reference/` — 給助理學的素材、暫存區

- **是什麼**：給助理「學」的素材，也是暫存區：你口述的一行一件知識、參考的文章和網站、東西放在哪、你過去的作品、常用模板、寫作範例；最近發現但還沒想清楚怎麼用的，也先放這裡一兩週。之後整理成 skill、模板，或交給知識庫；一兩週都沒再用到的，助理提醒你要不要刪。
- **放什麼**：第一層放知識檔 `200_Reference/<中文主題>.md`，一行一件；同一類追加進同一個檔（主題取「一類東西」，不是「一句話」）。第一層的知識檔也收：參考素材（別人的文章、技術來源、你常看的網站、你自己的部落格、內部分享簡報：記網址、標題、作者與日期、大概內容）、東西在哪（不屬於任何專案的：只記位置和大概內容，不抄內容）、分不出來該放哪的（不開新資料夾、不問你，助理自己判斷主題）。整份的檔放三個子資料夾：`寫作範例/`（你寫得好的回信、文案、公告）、`過去作品/`（你做過覺得好的企劃、報告、簡報、文案）、`模板/`（常用的模板、表單、SOP 檔），一份一檔，各自見下面。
- **不放什麼**：已經有地方放的資料本身（Sheet、系統、文件不搬、不複製，只在知識檔記位置）、機密資料、客戶個資、待辦（放 `100_Todo/`）。別人寫的東西只記在第一層知識檔，不放進三個子資料夾。
- **為什麼要有**：知識先有地方落腳，之後才有原料整理成 skill 或交給知識庫；也讓助理幫你寫東西、做東西時，有你自己的範例、作品、模板可以照著做，不用憑空想像。
- **建助理時**：buddyos-setup 第 1.5 步讀你給的現成資料，除了預填題目，也會把用得到的列成「這些我想幫你留下來：從哪 → 到哪」跟題目一起給你確認，你說好才寫：部落格、常看的網站 → 第一層知識檔（記網址和大概內容）；你寫得好的範例 → `寫作範例/`；過去作品 → `過去作品/`；模板 → `模板/`；履歷、自我介紹 → 也是第一層的知識檔（只寫重點，不寫電話、住址這類個資）。網頁、雲端文件只記位置；電腦裡的檔預設也只記位置，你說要放一份進來才搬或複製（搬要你看過清單說好）。
- **例子**：你說「這款沙發不能水洗」→ `200_Reference/沙發保養.md`；你說「週報在這個 Sheet」→ `200_Reference/週報位置.md`；你丟一篇技術文章說「之後參考」→ `200_Reference/<文章主題>.md`；你說「去年那份週年慶企劃做得不錯，留著」→ `200_Reference/過去作品/2025週年慶企劃.md`。
- **誰會寫進去**：知識檔助理自動記（記完一句話說放在哪）；三個子資料夾你自己放，或跟助理說「留著」它幫你存。
- **平常要看嗎**：想查、想整理成 skill 時看；想讓助理更像你時放幾份進子資料夾。
- 來源：`files/200_Reference/README.md`、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、company.md「當下就記」、`files/000_Agent/skills/remember/SKILL.md.tmpl`「判斷類型」、`files/000_Agent/profile/working-style.md`「幫我寫東西」

#### `200_Reference/人名對照.md`

- **是什麼**：人的事全部記在這一個檔：你自己的叫法、會議逐字稿的人名錯字、誰負責什麼。範本裡沒有這個檔，第一次記到才建（格式照 plugin 的 `buddyos-names` skill 第 4 節）。以前的 `人和分工.md` 已經廢掉，舊的由升級（`buddyos-upgrade` 第 16 項）列給你看、你說好才搬進來。
- **放什麼**：三段。「人」`| 寫法 | 對到誰 | 說明 |`（你的叫法、組織表不收的外部人士）；「誤植」`| 錯的寫法 | 正確 | 出處 |`（共用誤植對照還沒有的）；「誰負責什麼」一人或一件事一行 `- 阿明（王大明）：負責物流（日期、來源）`。可以有其他段（例如常見專案代稱）。
- **不放什麼**：組織 Drive 上的人員對照表、共用誤植對照已經有的（全名、英文名、職稱、別名、已收的誤植）；email、電話；屬於某個專案的分工（寫那個專案名片）；同一句話裡的其他事（「阿明負責物流，週五下午不收件」，分工那一行寫這裡，「週五下午不收件」照知識另外記）。
- **例子**：你說「阿明負責物流」→「誰負責什麼」段追加一行；你說「我們都叫他阿德」→「人」段加一列。
- **誰會寫進去**：助理（分工自動記；叫法、誤植你確認後記）。寫之前先查組織人員表，組織已有的不抄（記東西、派助理記都照 `buddyos-names` 第 4 節）。
- **平常要看嗎**：想不起誰負責什麼、某個叫法是誰時看；助理查人名時第 3 層讀它（建會議時你用綽號講要邀誰，也會先對這份）。
- 來源：plugin 的 `buddyos-names` 第 4 節、`buddyos-remember`「判斷類型」、`files/200_Reference/README.md`

#### `200_Reference/寫作範例/`

- **是什麼**：你自己寫、自己覺得寫得好的整篇原文。助理幫你寫回信、文案、公告時，會翻這裡學你的寫法。
- **放什麼**：你自己寫的回信、文案、公告，一篇一檔（例如 `寫作範例/延遲出貨回信.md`），3～5 篇就夠，挑不同情境的。
- **不放什麼**：別人寫的東西（同事、廠商、網路範文）；含客戶個資的原文（電話、地址、身分證字號、訂單編號先刪掉或改成代稱再放）。
- **例子**：你說「這篇寫得好，留著當範例」→ 存成 `寫作範例/<中文主題>.md`。
- **誰會寫進去**：你自己貼；或你跟助理說「留著當範例」，它幫你存。整理出來的短規則不放這裡，放 `000_Agent/profile/writing-style.md`。
- **平常要看嗎**：不用常看，想讓助理更像你時放幾篇進來。
- 來源：`files/200_Reference/writing-samples/README.md`（裝出來在 `寫作範例/`）、`files/200_Reference/README.md`「子資料夾」、`files/000_Agent/profile/working-style.md`「幫我寫東西」

#### `200_Reference/過去作品/`

- **是什麼**：你自己做過、覺得做得好的整份成果。助理幫你做同類的東西（企劃、報告、簡報）時，會翻這裡照你以前的架構和水準做。
- **放什麼**：你自己做的企劃、報告、簡報、文案，一份一檔（例如 `過去作品/2025週年慶企劃.md`、`過去作品/門市月報.pptx`）。原檔是 Word、PowerPoint、PDF 就原樣放，不先轉文字；對話裡寫出來的存 `.md`。
- **不放什麼**：別人做的（同事、廠商、網路範本）；含客戶個資的原檔（先刪掉或改代稱）；還在做的草稿（放 `100_Todo/drafts/` 或專案資料夾）；寫給別人看的短文（那是 `寫作範例/`）。
- **例子**：你說「去年那份週年慶企劃做得不錯，留著」→ 存成 `過去作品/2025週年慶企劃.md`；你說「幫我寫今年的週年慶企劃」→ 助理先翻這裡照去年的架構寫。
- **誰會寫進去**：你自己放；或你跟助理說「這份做得不錯，留著」，它幫你存（整份原樣、不抄進知識檔）。
- **平常要看嗎**：不用常看，想讓助理照你的水準做事時放幾份進來。
- 來源：`files/200_Reference/past-works/README.md`（裝出來在 `過去作品/`）、`files/200_Reference/README.md`「子資料夾」、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、company.md「當下就記」、`files/000_Agent/skills/remember/SKILL.md.tmpl`「判斷類型」、`files/000_Agent/profile/working-style.md`「幫我寫東西」

#### `200_Reference/模板/`

- **是什麼**：你常用的模板、表單、SOP 檔。你說「照那個模板」「用那份表單」時，助理直接拿這裡的來用。
- **放什麼**：你常用的模板、表單、SOP，一份一檔（例如 `模板/報價單.xlsx`、`模板/週報格式.md`）。原檔是 Word、Excel、PowerPoint 就原樣放。
- **不放什麼**：已經有固定位置的模板（共用雲端、系統裡的）→ 不複製，只在 `200_Reference/` 第一層的知識檔記位置；填好、含客戶個資的檔（這裡只放空白模板）；一次性的檔；給助理照做的固定步驟（那是 skill，放 `000_Agent/skills/`）。
- **例子**：你說「報價都用這份 Excel，留著」→ 存成 `模板/報價單.xlsx`；你說「照報價單模板幫我填一份」→ 助理從這裡拿模板，填好存進專案資料夾或 `100_Todo/drafts/`。
- **誰會寫進去**：你自己放；或你跟助理說「這是我常用的模板」，它幫你存。
- **平常要看嗎**：不用常看，要用模板時助理自己來拿。
- 來源：`files/200_Reference/templates/README.md`（裝出來在 `模板/`）、`files/200_Reference/README.md`「子資料夾」、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、company.md「當下就記」、`files/000_Agent/skills/remember/SKILL.md.tmpl`「判斷類型」

### `400_Project/` — 跨好幾天的專案

- **是什麼**：跨好幾天的專案，一個專案一個子資料夾，裡面的 `README.md` 是「專案名片」。平常只有一份 README。
- **放什麼**：`400_Project/<專案名稱>/README.md` 名片，最多四段：目標（要做到什麼）、狀態（現在做到哪）、下一步（接下來要做什麼，可以連到專案裡的待辦）、東西在哪（路徑清單，一定要有）；只寫有內容的段，不寫「（待補）」；狀態只留現在做到哪幾行（進度歷史靠日誌、事實寫「東西在哪」），遇到決定寫「見決定紀錄 M/D」；這個專案的待辦 `todo/`（一件一個檔，跟 `100_Todo/` 同格式，檔頭 `project` 寫專案名，做完搬 `todo/archive/`）；決定紀錄 `決定紀錄.md`（一條一個已拍板的決定、只往下加：日期一句話，底下只有為什麼／根據／誰定的；待決、過程、文字稿放附檔、決定裡放連結）；專案大了照主題開的子資料夾 `<主題>/`（各寫自己的 `決定紀錄.md`、檔頭寫上層；不另開名片和 `todo/`，要單獨追進度才升級成平行專案；見 `record-format.md` 第 9 節）；這個專案新產生的草稿、計畫、成果；那個專案只給自己和助理用的筆記、規劃、會議、決定。已經在別的地方的東西照舊留原地、名片只記位置。所有專案的總清單在 `000_Agent/knowledge/REPOS.md`。
- **不放什麼**：還沒歸到專案的待辦、臨時草稿（放 `100_Todo/`）；要跟程式碼一起給別人看的文件（留在 repo 的 `docs/`，名片只記路徑）；空資料夾，專案接進來才建；已經結束的專案（不特地接進來；做到結束的整個搬到 `401_Project_Archive/`）。
- **為什麼要有**：跨好幾天的事放在待辦裡會越拉越長，給它一格，目標、狀態、下一步才找得到。先只放 README，不預先建空的專案；專案照 03 一個一個接進來。
- **例子**：`400_Project/雙11活動/README.md`。
- **誰會寫進去**：照 03 接專案（見 SKILL.md「參考檔一覽」）：你說「幫我整理一下正在做的專案」「有新專案」「這個專案改放到某某」，助理列名片草稿、總清單那一行、搬家清單給你確認，確認後才寫名片、改 `REPOS.md`（兩邊一起改）；你說好的才搬。另外 `100_Todo/` 同一個主題累積到第三件事時，助理會問你一次要不要開成專案，你說好才建資料夾、寫名片、加總清單那一行（原本在快查表上的那一行移過來），再列清單把那個主題的檔搬進來；你說不用就記在 `000_Agent/memory/feedback_project-declined.md`，之後同一個主題不再問。助理不會沒問就自己開專案。
- **平常要看嗎**：有專案在跑時看。
- 來源：`files/400_Project/README.md`（含「專案太大：照主題分子資料夾」）、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、company.md「當下就記」、plugin 的 `buddyos-todo` skill、`buddyos/rules/record-format.md` 第 8、9 節

### `401_Project_Archive/` — 結束的專案

- **是什麼**：做完的專案，整個資料夾從 `400_Project/` 搬過來收著，不刪；以後要參考（明年再辦周年慶翻去年的）或重新開始做，都從這裡找。不放在 `400_Project/archive/`，是因為很多流程會掃 `400_Project/*/`，放在裡面會被當成一個專案；也不再放 `100_Todo/archive/`，免得跟做完的一般待辦混在一起。
- **放什麼**：`401_Project_Archive/<專案名稱>/`（名片、待辦檔、草稿、成果原樣）；以後還會再做的，資料夾名加年份（`周年慶_2026/`），裡面的檔不改名。本體在別處、只有名片的專案（名片「東西在哪」寫了 `.pa-work/`）只搬名片，專案本身不動。
- **不放什麼**：還在進行的專案；做完的一般待辦、草稿（`100_Todo/archive/`）；沒在助理這裡做過的舊專案。
- **專案結束怎麼搬**：① 用待辦程式列出這個專案還沒做完的，一件一件問：搬到 `100_Todo/` 繼續做／標做完／不做了（內文註明再標做完）；② 問「以後還會再做嗎？」會 → 名稱加年份；③ 目的地同名就不搬；④ 還沒搬前先改名片（狀態「已結束」、路徑改新位置）；⑤ `mv -n` 搬、核對；⑥ `REPOS.md` 那行名片欄改新位置、備註加「已結束」，`MEMORY.md` 索引裡指到舊路徑的行改新位置。`.pa-work/` 的專案另外提醒使用者：自己的總表有列那個 `.pa-work/` 要拿掉。
- **重新開始**：同一件事又要接著做 → 搬回 `400_Project/`、拿掉年份、名片改回進行中、`REPOS.md` 和索引改回來；每年一次的（周年慶）→ 不搬回，在 `400_Project/` 開新的，開的時候助理提醒「401 有去年的，要不要參考」。
- **誰會寫進去**：助理（資料夾裡面的搬動，直接搬、搬完說一句）。早安、收工、待辦總表、每小時日誌都不看這裡；助理要說「找不到」專案之前會翻這裡（`working-style.md`、`400_Project/README.md`「助理怎麼找專案」第 5 步）。
- **升級**：範本裡只有一份 `README.md`，靠 FIXED_LIST 的 `**/README.md`，升級時沒有這個資料夾就連資料夾一起補建。放在 `100_Todo/archive/<專案>/` 的專案不自動搬，照舊留著。
- **平常要看嗎**：想翻舊專案時看。
- 來源：`files/401_Project_Archive/README.md`、`files/400_Project/README.md`「專案結束」「重新開始做」、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、`scripts/install.sh` 開頭註解

### `999_wiki/` — 整理過的知識頁

- **是什麼**：助理整理過、會一再查的知識頁（為什麼、怎麼運作），從決定紀錄、參考、日誌提煉；每頁連回原文（`sources/` 來源卡）。
- **放什麼**：`index.md`（目錄）、`log.md`（改了什麼）、`decisions/`、`concepts/`、`entities/`、`syntheses/`、`projects/`、`sources/`、`reports/`（wiki 整理報告），`_templates/` 是各類頁的範本。規則在它自己的 `README.md`。
- **不放什麼**：待辦、原始檔（不轉檔：原文改了助理直接讀原文）、客戶個資。
- **誰會寫進去**：你說「整理 wiki」時跑的 wiki 整理（`buddyos-wiki-lint`，只新增和搬動、不刪；要你決定的放進 Ask_God〔`100_Todo/ask_god/`〕）；預設不建排程。
- **查資料順序**：理解類問題先查 `999_wiki/`（從 `index.md` 找頁）→ `200_Reference/` → 原文，原文比 wiki 新就讀原文；現況先看專案名片、待辦；都先讀目錄再抓那一條（基本規矩 company.md「查資料照問題類型找」）。
- **升級**：README 照 `**/README.md` 換新；`index.md`、`log.md`、`_templates/` 是你的，只在沒有時補。
- 來源：`files/999_wiki/README.md`、plugin 的 `buddyos-wiki-lint` skill、`buddyos/rules/company.md`

## 照答案才建的部分

先講結論：6 題裡目前只有第 5 題（日記）會決定要不要多建一格，其他題只寫進 `profile/`，不建資料夾。之後加題目、要照答案建新格子時，往這張表下面加一列，並在 buddyos-setup 寫清楚怎麼建。

| 題目 | 答案 | 建什麼 | 怎麼建 | 怎麼驗證 |
|---|---|---|---|---|
| 1 稱呼、2 工作、3 最想幫忙的事 | 任何答案 | 不建資料夾，只寫進 `000_Agent/profile/user.md` 對應的行 | 照 buddyos-setup 第 2 步第 2 點（答一題寫一題） | Read `user.md`，三行 `：` 後面都有字 |
| 4 講話方式、6 名字 | 任何答案 | 不建資料夾，只寫進 `000_Agent/profile/soul.md` 對應的行（第 4 題另在下一行加展開、第 6 題另在 `- 講話方式：` 上面補「你是…」「自稱」「對主人的稱呼」三行，照 buddyos-setup 那兩題的寫入規則） | 同上 | Read `soul.md`，兩行 `：` 後面都有字；三行和展開照 buddyos-setup 的規則該有的都在 |
| 5 日記 | `要` | `300_Journal/README.md`（照 buddyos-setup 資料夾裡的 `journal-README.md` 原樣複製）＋ `300_Journal/<這個月>/.gitkeep` | 照 buddyos-setup「日記資料夾」 | Bash `ls -A "<位置>/300_Journal"` 看得到 `README.md` 和 `<YYYY-MM>` 資料夾 |
| 5 日記 | `不要`／`（跳過）` | 不建 `300_Journal/`，之後也不催 | — | `300_Journal/` 不存在 |

（來源：`files/000_Agent/skills/setup/SKILL.md.tmpl`「6 題」「第 5 題 日記」「日記資料夾」、`files/000_Agent/skills/setup/journal-README.md`、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」。）

`300_Journal/` 的定義（同固定骨架的格式）：

- **是什麼**：你自己的心得反思。第 5 題日記選「要」才有這個資料夾。
- **放什麼**：你自己的每日／每週反思，用你自己的話；一個月一個子資料夾（`300_Journal/<YYYY-MM>/`）。
- **不放什麼**：助理的工作日誌（放 `000_Agent/memory/daily/`）、待辦（放 `100_Todo/`）、客戶個資。
- **為什麼要有**：反思是使用者自己的東西，跟助理的工作日誌分開放；不寫日記的人不需要這一格，所以照答案才建。
- **例子**：`300_Journal/<年-月>/<年-月-日>.md`：今天卡在哪、學到什麼。
- **誰會寫進去**：你自己；或你說「寫日記」，助理一次問一題、幫你整理成當天那篇。助理只在陪你寫日記時寫入。18:00 以後收工時它會問一句要不要寫，一天最多問一次（18:00 以前收工不問）。
- **平常要看嗎**：這是你的日記，想看就看。
- **升級**：不在範本裡，升級不碰（來源：`scripts/install.sh` FIXED_LIST 註解）。
- 來源：`files/000_Agent/skills/setup/journal-README.md`（建助理時複製成 `300_Journal/README.md`）、plugin 的 `buddyos-remember`「判斷類型」「其他東西放哪」、company.md「當下就記」（日記那條）

## 給 AI 的執行規則

<!-- 待驗：Code 分頁裡「跑 install 裝好骨架 → 6 題答一題寫一題 → 照答案建選配資料夾 → 驗證」是否順暢沒驗；目前只依 01 的流程設計。 -->
<!-- 待驗：Windows 上檔案總管的資料夾順序、有沒有顯示編號開頭的資料夾，沒驗。 -->

### 什麼時候用這份

- **建助理時**：照 01 建助理（見 SKILL.md「參考檔一覽」），install 是 `RESULT: OK`（固定骨架已裝好）、buddyos-setup 的 6 題答完寫進 `profile/` 之後，照下面「建資料夾的步驟」對一次。
- **使用者事後問**「這些資料夾是做什麼的」「某某要記在哪」：照「固定骨架」和「東西放哪」回答，同時讀使用者資料夾的 README 對照（見下面「對照 README」）。只回答，不建、不改任何檔。
- 事後單獨開的對話裡沒有這份 playbook（它只在 skill 的 `references/`，助理資料夾裡沒有），這時只能靠使用者資料夾裡的 README 和 `AGENTS.md` 回答，不用提這份檔。

### 建資料夾的步驟

1. **固定骨架不用自己建**：install 已經照 `files/` 放好，`000_Agent/memory/daily/`、`.claude/`（含 `commands/` 的 `/wrapup`、`/journal`、`/weekly-review`、`/morning`）、`.codex/`、`.git/`、`.gitignore`（git 能用才有），以及家目錄的技能捷徑 `~/.claude/skills/<skill 名>`、`~/.agents/skills/<skill 名>`，也是 install 建的（來源：`scripts/install.sh` 開頭註解）。**不要自己用 mkdir、cp 補骨架**；install 不是 `RESULT: OK` 就照 01「出錯時」處理，不往下做。
2. **寫答案**：buddyos-setup 第 2 步已經答一題寫一題，把答案寫進 `profile/`（寫法照 buddyos-setup 第 2 步第 2 點）；這裡不重寫，只在第 4 步驗證。情況 3 的路徑一律加 `<位置>/` 前綴。
3. **照答案建選配**：照上面「照答案才建的部分」那張表，一列一列對使用者的答案。目前只有日記：答案是 `要` → buddyos-setup 第 5 題答完當下已照「日記資料夾」建好，這裡確認；不在才照「日記資料夾」補建（已經有的不動）；`不要`／`（跳過）` → 什麼都不建。表上沒有的格子不要自己加。`400_Project/<專案>/` 不在這裡建：專案照 03 接專案（見 SKILL.md「參考檔一覽」） 建（建好助理後使用者說要整理專案時）。
4. **驗證都建好了**：照表上「怎麼驗證」那欄一項一項做，結果併進 01「建完之後」的自查，用白話一行一項 ✓／✗ 列給使用者，不講檔名：
   - install 最後一行是 `RESULT: OK`（固定骨架都在；install 最後自己會跑 check）。
   - `user.md`、`soul.md` 的 6 行都有字（含 `（跳過）`）。
   - 日記選了 `要` → `300_Journal/README.md` 和這個月的資料夾都在；選 `不要`／`（跳過）` → `300_Journal/` 不存在。
   - 有 ✗ → 照 01「出錯時」，不要自己換方法補。
5. 建完可以用 2～3 句話說一下每格的用途（例如「待辦會記在 100_Todo、知識記在 200_Reference，你的日記在 300_Journal」），不要逐格念完整份定義。使用者追問再照「固定骨架」講。

### 對照 README

- 使用者資料夾的 README 才是現況。回答時讀根目錄 `README.md`、plugin 的 `buddyos-remember`（「判斷類型」「其他東西放哪」）和基本規矩 company.md「當下就記」、相關那一格的 `README.md`。
- 一致 → 照定義講。不一致 → 以使用者的 README 為準，說一句「這份說明寫的是 A，你資料夾的 README 寫 B，我照你的講」。
- 定義有、使用者資料夾沒有的格（例如沒選日記就沒有 `300_Journal/`）→ 不講，不要說有。
- 定義和 README 都沒寫的就說「這點沒寫，我不確定」，不要猜。

### 禁區

- 照 刪檔的規矩（safe-delete，見 SKILL.md「參考檔一覽」）：不用 rm 刪使用者的檔案，要刪先列完整路徑清單，使用者說好才搬進垃圾桶。
- 個資、token、密碼不碰、不寫進檔案、不貼到外面。
- 只建表上列的東西；骨架只靠 install，不手動補。
- 一次只問一題；一律繁體中文，包括「好」「記下了」這種短句。
- 不知道、定義和 README 都沒寫的就說不知道，不要猜。

## 常見問題

**Q：為什麼有的格子一開始就有，日記那格要選了才有？**
每個人都用得到的格子（待辦、知識、專案）一開始就一次裝好；日記不是每個人都寫，所以照你第 5 題的答案才建，不會多出用不到的格子。

**Q：我沒選日記，之後想寫怎麼辦？**
跟助理說「我想開始寫日記」，它會把設定改成要、照 buddyos-setup 的做法建日記那格。⏸️ 目前 buddyos-setup 只寫了「日記先不要了」怎麼關，沒寫事後怎麼開；預設照「日記資料夾」那段建，維護者可改。

**Q：資料夾前面那些數字是什麼意思？**
只是排序。讓它們在 Finder（Windows 是檔案總管）裡永遠照同一個順序排，沒有別的意思。

**Q：有些資料夾裡面好像是空的？**
正常，剛建好的助理很多格都是空的，用久了才會慢慢有東西。`400_Project/` 平常只有一份 README，專案照 03 接進來才有子資料夾；`000_Agent/knowledge/REPOS.md` 一開始也是一張空表。

**Q：這些步驟都確定沒問題嗎？**
這份在 Code 分頁、Windows 都從頭完整走過一次（維護者 2026-12-02 確認已驗）。畫面可能隨版本更新不一樣，遇到跟說明不一樣的地方，請直接說「我要回報問題」（也可以打 `/buddyos-feedback`），截圖在第 3 題附上。
