# Ask_God 題目格式（程式和 AI 都照這份）

Ask_God 放「要主人回答／拍板的問題」，一題一個 md 檔。`ask.py` 照這份寫檔、讀檔、檢查；AI 能跑程式時一律叫程式，不能跑時照第 9 節手動做，做出來的檔要跟程式做的一樣。

- 要主人回答的問題 → Ask_God；主人要去問別人、等別人回的 → 待辦（`000_Agent/scripts/todo/`，status 等回覆），不進 Ask_God。
- 下面的路徑都是助理資料夾（「家」＝底下同時有 `000_Agent/` 和 `.buddyos.env` 的資料夾）底下的。

## 1. 位置

| 哪種 | 放哪 |
|---|---|
| 還沒答 | `100_Todo/ask_god/` 第一層 |
| 答完 | `100_Todo/ask_god/archive/` |
| 總表 | `100_Todo/Ask_God.md`（程式產生、唯讀） |

- 「答了沒」看檔案在哪個資料夾。
- `ask_god/` 底下只放題目檔、`README.md` 和 `archive/`。

## 2. 檔名

`YYYY-MM-DD-HHMM-<短標題>.md`，例：`2026-10-31-1700-參考資料清單要不要建.md`

- 開頭是建立當下的日期和時間（24 小時制、4 位數），建好就不改。
- `<短標題>` 取檔頭 `title`，去掉 `\ / : * ? " < > | # ^ [ ]`、tab、換行和其他控制字元；連續空白壓成一個；開頭結尾的空白和句點拿掉；超過 20 字只取前 20 字。
- 同一處（含 `archive/`）已有一樣的檔名 → 不建、不蓋。

## 3. 檔頭（YAML）

檔案第一行是 `---`，照這個順序寫，再一行 `---` 收尾。前 7 個每題都寫（沒有值就只寫 `鍵:`）；`written_back`、`todo` 答完才有：

| 鍵 | 寫什麼 | 允許的值 |
|---|---|---|
| `title` | 短標題，20 字內，看標題就知道問什麼 | 不能空 |
| `from` | 誰問的：助理的名字、skill 名（`buddyos-memory-tidy`、`buddyos-wiki-lint`）或排程名 | 不能空 |
| `asked` | 建立日 | `YYYY-MM-DD`，等於檔名開頭的日期 |
| `by` | 最晚哪天要答（選填） | `YYYY-MM-DD` 或空 |
| `about` | 背景在哪個檔（主人答了要寫回這裡） | 助理資料夾裡的相對路徑，或空 |
| `seen` | 又遇到這題的日期（和來源） | `[2026-11-07 buddyos-wiki-lint, 2026-11-14]`；沒有就空 |
| `answered` | 答的日期 | 還沒答要空；答時寫當天 |
| `written_back` | 答案寫回 `about` 指的檔或決定紀錄了沒 | 答完、`about` 有值時寫 `no`；寫回後改 `yes` |
| `todo` | 答案要接著做事、建了待辦時，那件待辦的檔案路徑（選填） | 相對路徑 |

- **不要寫 `status` 鍵**：待辦程式（`todo.py check`）會把有 `status` 的檔當成放錯位置的待辦。
- 鍵名一律英文小寫；值裡有 `: # [ ] { } & * ! | > ' " % @ ,` 或開頭結尾有空白，就用雙引號包起來（`seen` 例外，照上面的中括號寫法）。
- 日期一律 `YYYY-MM-DD`。
- 不寫個資（電話、地址、身分證字號、帳號密碼、信用卡號、email），用代稱；程式會照格式擋。

## 4. 內文

```markdown
---
title: 參考資料清單要不要建
from: buddyos-memory-tidy
asked: 2026-10-31
by:
about: 000_Agent/memory/MEMORY.md
seen:
answered:
---

# 參考資料清單要不要建

## 問題

記憶索引裡有 12 行是參考資料，越來越長；要不要搬到另一份清單？

## 選項

- A：建參考資料清單，索引只留一行指過去
- B：先照舊掛在索引

## 我推

A：開場要讀的索引會變短，參考資料一份一句話也比較好找。
```

- `## 問題`：哪件事、為什麼助理不能自己定。`## 選項`：A／B（可以更多）各一句。`## 我推`：推哪個、為什麼。
- 不要用 `- [ ]`（會被當成舊格式的待辦）。

## 5. 去重

- 新增前比對還沒答的題：`about` 指同一個檔、而且標題相近（去掉空白和標點後一方包含另一方，或很像）→ 不新增，在原題 `seen` 加「今天 來源」。`about` 都空的，才看「同一個 `from`＋標題相近」。確定是不同題可以強制新增。
- 沒有題數上限：還沒答的再多，新題（有沒有填 `by` 都一樣）照常新增。

## 6. 答完

1. 檔頭 `answered` 寫當天；`about` 有值 → 加 `written_back: no`；建了待辦 → 加 `todo: <待辦檔路徑>`。
2. 內文最後加一段 `## 答案`，下面寫主人的答案（不要了就寫「不用了」）。
3. 搬進 `100_Todo/ask_god/archive/`，**檔名不變、不覆蓋**。
4. 重產總表。
5. 答案寫回 `about` 指的檔或決定紀錄後，`written_back` 改 `yes`。
- 已經在 `archive/` 的題再答一次：不重寫，只說「這題 <日期> 已經答過：<答案>」。

## 7. 總表

`100_Todo/Ask_God.md`：掃所有**還沒答**的題產生，唯讀，不手改。

```markdown
# Ask_God

> 唯讀，程式產生、不要手改；要回答跟助理說（「Ask_God」「回答問題」），或用助理擴充的 answer_question。
> 由 `000_Agent/scripts/ask_god/ask.py index` 產生；一題一個檔，放在 `100_Todo/ask_god/`，答完搬 `100_Todo/ask_god/archive/`。

共 N 題沒答，其中 M 題 3 天內要答（或已過）。

- <title>（誰問：<from>｜問了：<asked>｜掛 <天數> 天｜最晚：<by>（快到期）｜又遇到 <seen 個數> 次）（[ask_god/<檔名>](ask_god/<檔名，空白寫 %20、( 寫 %28、) 寫 %29、% 寫 %25>)）
```

- 排序：有 `by` 的先（越早到期越前面），再照檔名（建立時間）由舊到新。
- 「最晚」沒有 `by` 就不寫；`by` 在今天起 3 天內標「（快到期）」、已過標「（已過）」；「又遇到」沒有就不寫；「其中 M 題…」那段 M 是 0 就不寫。
- 一般條列，**不放勾選框**。沒有題目時寫「目前沒有要你回答的問題。」。

## 8. 程式指令（能跑 Python 時一律用）

```bash
python3 <ask.py> new --title "<短標題>" --from <誰問> [--about <路徑>] [--by YYYY-MM-DD] [--question "<問題>"] [--option "<A>" --option "<B>"] [--recommend "<我推>"] [--body "<補充>"] [--force-new]
python3 <ask.py> answer "<路徑或標題片段>" --text "<答案>" [--todo <待辦檔路徑>]
python3 <ask.py> written "<路徑或標題片段>"
python3 <ask.py> list [--json] [--older-than N] [--from X] [--answered [--since YYYY-MM-DD]] [--unwritten]
python3 <ask.py> count [--soon|--unwritten]
python3 <ask.py> index
python3 <ask.py> check [--fix]
```

- 找家：`--root <路徑>` → 環境變數 `BUDDYOS_AGENT_HOME` → 從目前資料夾往上找 → 從程式所在位置往上找 → 地址卡 `~/.buddyos/home`；都沒有就報錯。
- Windows 用 `py` 或 `python` 代替 `python3`。

## 9. 沒有 Python 時 AI 怎麼手動做

先確定真的跑不了（`python3 --version`、Windows 試 `py --version`、`python --version`）。手動做時每一步都照上面的規則，做完在回覆說一句「這次是手動做的，之後能跑程式時先跑 `check --fix`」。

**新增**
1. 先列 `100_Todo/ask_god/` 第一層的題目，照第 5 節比對有沒有同一題；有 → 不新增，在原題 `seen` 加「今天 來源」（照第 3 節的中括號寫法）。沒有題數上限，沒答的再多也照常新增。
2. 用指令取現在時間：Mac／Linux `date +%Y-%m-%d-%H%M`；Windows PowerShell `Get-Date -Format yyyy-MM-dd-HHmm`。不要心算。
3. 照第 2 節組檔名；先查 `ask_god/` 和 `ask_god/archive/` 有沒有同名檔。
4. 照第 3、4 節寫檔：前 7 個鍵全寫、順序一樣，`asked` 寫今天，`answered` 空著。用 UTF-8 存。
5. 重產總表（下面）。

**回答**
1. 照第 6 節第 1、2 點改檔頭、加 `## 答案` 段（只改這幾處）。
2. 搬進 `archive/`，不覆蓋：Mac／Linux `mkdir -p "<archive>" && mv -n "<檔>" "<archive>/"`；Windows PowerShell 先 `Test-Path "<archive>\<檔名>"`，是 `False` 才 `Move-Item "<檔>" "<archive>\"`（不加 `-Force`）。
3. 確認來源不在、目的地在；目的地本來就有同名 → 停，跟主人說。
4. 重產總表。

**重產總表**
1. 列出 `100_Todo/ask_god/` 第一層、檔名是 `YYYY-MM-DD-HHMM-` 開頭的 `.md`（不含 `archive/`、`README.md`）。
2. 每題讀檔頭，照第 7 節的格式和排序整份重寫 `100_Todo/Ask_God.md`。
3. 題目太多手動做不完 → 不改總表，跟主人說「總表沒更新，之後跑 `index`」。

**之後能跑程式時**：先跑 `ask.py check --fix`（補缺的空欄位、從檔名補 `asked`、正規化日期和 `seen`、補 `written_back: no`、把檔頭整理成程式的寫法、重產總表），再看它列出的其他問題逐題手動修。
