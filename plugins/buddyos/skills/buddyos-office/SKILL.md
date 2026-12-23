---
name: buddyos-office
description: 個人助理的辦公室：把使用者自己的排程畫成像素辦公室的員工、進行中的 Claude 對話是會議室的臨時工；人資點名程式（Python，不花用量）每 30 秒（Windows 1 分鐘）寫 csv 到助理資料夾，私人 Artifact 頁用「BuddyOS 個人助理」桌面擴充的 read_note 讀。使用者說「建立我的辦公室」「打開辦公室」「辦公室壞了」「辦公室沒更新」「辦公室讀不到」「我的辦公室在哪」時用；就算沒講「辦公室」，想看自己的助理和排程在做什麼、或那頁不動了也用。只在桌面 App 的 Code 分頁、助理資料夾裡做。不適用：本機所有 agent 看板（別的工具）、建或改排程（buddyos-schedules）、裝 Python 或檢查電腦（buddyos-preflight）、擴充以外的升級（buddyos-upgrade）。
---

# 辦公室（建立／打開／修）

一律繁體中文、白話、短句。跟使用者講話不丟程式名、欄位名；非用不可就括號白話解釋。

## 這是什麼（先懂再做）

```
使用者的電腦                                     Claude 桌面 App（使用者自己登入）
定時執行（Mac launchd 每 30 秒／               使用者自己的辦公室頁（Artifact，私人）
Windows 工作排程器每 1 分鐘＋登入時）           每 30 秒用本機工具 read_note 讀 csv
  └▶ 人資點名程式 roll_call.py  ──寫──▶  <家>/000_Agent/office/office.csv  ◀──讀──┘
       讀：Claude 對話紀錄、Claude Desktop 排程清單、助理資料夾的 wiki／參考資料數量
```

- 程式只寫數字、時間、專案名、對話標題，不寫對話內容。csv 只在使用者自己電腦，不上傳；`.gitignore` 加一行，不進存檔點。
- 頁面宣告本機工具 `host:BuddyOS_____`（「BuddyOS 個人助理」桌面擴充），**只開 `read_note` 一個工具**。不用 Google 試算表、不用登入。
- 每人一頁、只有擁有者讀得到本機（Artifact 的規定），使用者之間互相看不到。只在 Claude 桌面 App 打開、頁面在畫面上時才讀；手機、瀏覽器讀不到。
- 擴充要 **0.7.1 以上**（唯讀工具有「只讀」標記），App 才肯讓頁面每 30 秒自己讀；舊版只會在剛點頁面時讀一次。
- **Windows：資料夾位置已在一台 Windows 11 實機確認（11/5 使用者回報），其他步驟待驗**：Claude 桌面 App 的資料夾在那台是 `%LOCALAPPDATA%\Claude-Data\claude_<一串英數>\`（不是程式原本猜的 `%APPDATA%\Claude`）。工作排程器、編碼照官方文件寫、在 Mac 上用測試模擬過，第一次在 Windows 使用者電腦跑時，每一步都要看輸出、對照下面「Windows 會卡的地方」。
- Claude 桌面 App 的資料夾（排程清單、擴充）各台可能不同：建立時小幫手在使用者電腦上**搜出來、寫進設定檔**（`claude_sessions_dir`、`claude_extensions_dir`），之後點名程式和擴充檢查都照設定檔讀，跟助理資料夾一樣。

| 東西 | 位置 |
|---|---|
| 小幫手（偵測、安裝、搜 Claude 資料夾、定時執行、擴充檢查、對帳） | `<skill 資料夾>/scripts/office_setup.py` |
| 人資點名程式（抄進助理資料夾後由定時執行跑） | `<skill 資料夾>/scripts/roll_call.py` → `<家>/000_Agent/office/roll_call.py` |
| 設定檔（代號、助理名、主人名、csv、班表、頁面網址、Claude 資料夾位置） | `<家>/000_Agent/office/office_config.json` |
| 點名 csv | `<家>/000_Agent/office/office.csv`（頁面讀的路徑：`000_Agent/office/office.csv`） |
| 頁面範本、產頁程式 | `<skill 資料夾>/assets/office_template.html`、`<skill 資料夾>/scripts/make_page.py` |
| 產好的頁面 | `<家>/000_Agent/office/office_page.html` |
| log、鎖、快取 | Mac `~/.local/state/buddyos-office/<代號>/`；Windows `%LOCALAPPDATA%\buddyos-office\<代號>\`（`roll_call.log`、Windows 另有 `office-task.xml`） |
| 定時執行 | Mac launchd `local.buddyos.office.<代號>`（`~/Library/LaunchAgents/` 裡同名 .plist）；Windows 工作排程器 `\buddyos\office-<代號>` |

## 先決定要做哪一段

- 「建立我的辦公室」，或「打開辦公室」但設定檔 `<家>/000_Agent/office/office_config.json` 不在 → **建立（10 步）**。
- 「打開辦公室」「我的辦公室在哪」，設定檔在、裡面有 `page_url` → **打開**。
- 「辦公室壞了」「沒更新」「讀不到」「員工不對」 → **辦公室壞了（排查）**。

## 共用：怎麼跑 Python 和小幫手

1. `<家>`：先照 `buddyos` skill 找到助理資料夾。要在 `<家>` 裡開的對話才做（`<家>/000_Agent` 要在）；不是 → 跟使用者說「請在 Code 分頁開新對話、選你的助理資料夾，再說一次『建立我的辦公室』」，停。
2. Python 指令：用 Bash 跑 `bash "<skill 資料夾>/../buddyos-preflight/scripts/python.sh" check`。印 `PYTHON=ok|<版本>|<指令>|<執行檔>` → 後面都用那個 `<指令>`（Mac 多半是 `python3`；Windows 依序是 `py -3`、`python`、`python3`，跳商店的假捷徑不算）。沒過 → 照 `buddyos-preflight` 的檢查清單第 3.5 項帶使用者裝（Windows 有 winget 就由你用 winget 裝 Python 管理器和執行環境，先講檔名、來源、大小，使用者說好才裝；跳出「是否允許變更」由**使用者按**「是」），裝好請使用者完全關掉 Claude 再打開，回來重說「建立我的辦公室」。
3. 小幫手一律這樣叫（`<py>`＝上一步的指令）：
   - Mac：`<py> -I "<skill 資料夾>/scripts/office_setup.py" <指令> --agent-dir "<家>"`
   - Windows（Code 分頁的 Bash 是 Git Bash）：`PYTHONUTF8=1 <py> -I "<skill 資料夾>/scripts/office_setup.py" <指令> --agent-dir "$(cd "<家>" && pwd -W)"`。`pwd -W` 給 `C:/Users/...` 這種 Windows 路徑，中文、空白照樣，**整串一定要包雙引號**。
   - 指令有 `detect`、`install`、`locate`、`schedule`、`ext`、`check`，都接 `--agent-dir`（`ext` 可不給，給了就照設定檔的擴充位置讀）。
   - 每個指令最後一行是「結果：OK」或「結果：要處理：<原因>」。要處理 → 照原因和下面排查表處理，不換寫法繞過；被權限或管理政策擋就停下來照實說。

## 建立（10 步）

照順序做。標「**使用者按**」的步驟先用一句話告訴使用者會跳什麼、按哪個，再做。

1. **使用者說「建立我的辦公室」**（**使用者自己說**）。在 `<家>` 開的對話裡才往下。
2. **檢查 Python**：照「共用」第 2 點。Windows 跳安裝確認時**使用者按**。
3. **讀身分、寫設定（不問使用者）**：
   - 跑 `detect`。它從助理資料夾讀：代號（照 `buddyos-schedules` 第 3 步的算法，用資料夾名算）、助理名（`000_Agent/profile/soul.md` 的「- 名字：」）、主人名（`000_Agent/profile/user.md` 的「- 稱呼：」），也列出 Claude 資料夾的候選（`claude_dirs`）、排程清單和對話紀錄找到哪裡。只讀，不寫設定檔。
   - 資料夾名算出來的代號對不上任何排程時，`detect` 會從排程名（`morning-<代號>`、`daily-log-<代號>`…）推代號：認得的排程全部同一個代號才推。推到了就印「注意：代號照排程名推成 X…也可能是別的助理的排程」，輸出的 `code_source` 是「排程名」、`code_from_folder` 是資料夾名算的那個 → 跟使用者確認是這個助理的排程，第 4 步加 `--code X`。排程裡有兩個以上代號（一台電腦好幾個助理）就不推，印「排程裡有好幾個代號」→ 跟使用者確認哪個是這個助理的，再用 `--code`。已經知道代號也可以直接 `detect --code X` 看。
   - 印「注意：排程清單裡沒有名字結尾是 -<代號> 的排程」（推不出來：一個都對不上、或有好幾個代號）→ 看它列的排程名，找出使用者排程共同的結尾當代號，第 4 步加 `--code <代號>`；看不出來就照實跟使用者說「辦公室會只有人資，因為找不到你的排程」，照樣往下。
   - 名字讀不到就先用「助理」「主人」，不問使用者；最後回報時提一句「想改名字就在 soul.md／user.md 補上，再說『辦公室壞了』，我重產頁面」。
4. **裝人資點名程式、搜尋並記下 Claude 資料夾位置**：跑 `install`（需要時加 `--code <代號>`）。它把 `roll_call.py` 抄進 `<家>/000_Agent/office/`、寫 `office_config.json`（csv 固定 `000_Agent/office/office.csv`、固定班表預設 10:00–19:00、Mac 30 秒／Windows 60 秒），`.gitignore` 補一行讓 csv 不進存檔點。重跑會蓋掉程式但保留使用者改過的班表和頁面網址。
   - 同一步會在使用者電腦上**搜 Claude 桌面 App 的資料夾**，把位置寫進設定檔：`claude_sessions_dir`（排程清單 `scheduled-tasks.json` 所在的 `claude-code-sessions`）、`claude_extensions_dir`（有「BuddyOS 個人助理」擴充的 `Claude Extensions`）。先看已知位置（Mac `~/Library/Application Support/Claude*`；Windows `%APPDATA%\Claude`、`%LOCALAPPDATA%\Packages\Claude*\LocalCache\Roaming\Claude`、`%LOCALAPPDATA%\Claude-Data\claude_*`），都沒有排程清單才往 `%LOCALAPPDATA%`、`%APPDATA%`（Mac：`Application Support` 底下 Claude 開頭的資料夾）往下搜，有深度（4 層）、時間（15 秒）、資料夾數上限，不會卡住。找到好幾份時選有 `claude-code-sessions`、有排程清單、最近改過的那份；擴充看 `manifest.json` 的 name 是不是 `buddyos-mcp`，不看資料夾名。輸出會列出全部候選和選了哪個。
   - **設定檔原本就有值、而且那個資料夾在 → 保留**，不蓋掉（使用者或維護者手動改過的）；原本的值資料夾不在才換成搜到的。
   - 印「注意：找不到 Claude 桌面 App 的排程清單」→ 照樣往下，第 5 步會退回資料夾模式；之後照排查表 B 第一點處理。
5. **第一次跑**：
   - Mac：`<py> -I "<家>/000_Agent/office/roll_call.py" -v`
   - Windows：`PYTHONUTF8=1 <py> -I "$(cd "<家>" && pwd -W)/000_Agent/office/roll_call.py" -v`
   - 看輸出：「排程來源」是 desktop（讀到排程清單）最好；是 folders／none 會寫原因（見排查表 B）。最後一行「人資點名 HH:MM：員工 N 位…輸出 <路徑>」就是成功；這場對話應該算在臨時工裡。
6. **裝定時執行**：先跑 `schedule ... --dry-run` 看要做什麼，再跑一次不帶 `--dry-run`。
   - Mac：寫 `~/Library/LaunchAgents/local.buddyos.office.<代號>.plist`，`launchctl bootout`（沒裝過會印錯，不要緊）再 `launchctl bootstrap`。每 30 秒、開機登入後自己跑。可能跳「背景項目已加入」通知，**使用者按**看過就好、不要關掉它。
   - Windows：寫 `%LOCALAPPDATA%\buddyos-office\<代號>\office-task.xml`（UTF-16），跑 `schtasks /Create /TN \buddyos\office-<代號> /XML <那個檔> /F`，再 `/Run` 一次、`/Query` 看狀態。觸發是「登入時」＋「今天 00:00 起」，都每 1 分鐘重複、不設結束（重開機登入後會自己跑）；用電池也跑；上一輪沒跑完不疊；程式用 Python 旁邊的 `pythonw.exe`（不跳黑視窗）。不用系統管理員權限；受管理的電腦跳確認時**使用者按**。Windows 最短只能 1 分鐘，頁面判斷「人資多久沒回報」會照 csv 裡的間隔自動放寬。
   - 失敗 → 排查表 C（Windows）／D（Mac）。
7. **確認擴充版本**：跑 `ext`（**擴充 ≥ 0.7.1**，或程式裡找得到唯讀標記）。
   - 「結果：OK」→ 往下。
   - 沒裝／版本舊／關著 → 請**使用者按**：Claude 桌面 App「設定 > Extensions（擴充功能）」找「BuddyOS 個人助理」，有更新就更新、關著就打開；清單裡沒有新版 → 請他找維護者（新版由管理員在組織設定 Connectors > Desktop 提供），**先照樣做完第 8–10 步**，頁面會先寫「本機擴充還沒升級」，升級後自己好。
   - 查不到 → 先跑 `locate` 重搜一次再跑 `ext`；還是查不到 → 請使用者在同一頁看版本，唸給你聽；0.7.1 以上就當通過。
8. **發布使用者自己的辦公室頁**（私人 Artifact）：
   1. 產頁：`<py> "<skill 資料夾>/scripts/make_page.py" --config "<家>/000_Agent/office/office_config.json" --out "<家>/000_Agent/office/office_page.html"`（Windows 路徑照「共用」第 3 點換成 `pwd -W` 的寫法）。
   2. 用 Artifact 工具發布（新頁，不帶 `url`）：`file_path` 是上面的 `office_page.html`、`icon` 寫 `office`、`description` 寫「<助理名>的辦公室：排程員工和進行中的對話，每 30 秒讀本機點名資料。」、`capabilities` 照抄：
      ```json
      {"mcp":{"servers":[{"server":"host:BuddyOS_____","tools":["read_note"]}]},
       "db":{"rules":[{"path":"","read":"view","write":"admin"},{"path":"checkins","read":"view","write":"owner"},{"path":"checkins/{self}","read":"view","write":"interact"}]},
       "user":{"scopes":["profile","email"]}}
      ```
      mcp 只開 `read_note`，不加別的工具；db 只放打卡（`checkins`）；user 用來認出擁有者（Boss 打卡）。發布、權限確認跳出來時**使用者按**允許。
   3. 拿到網址後帶網址再產一次：同一行加 `--url <網址>`（會把網址記進設定檔的 `page_url`，打卡 QR 換成這頁；這台沒有 `qrencode` 就不放 QR，頁面自動藏起來），再用 Artifact 工具發到**同一個網址**（同一個 `file_path`）。
   4. 頁面是私人的，**不要分享**給別人（別人打開也讀不到他的本機）。
9. **在 App 打開、按允許**：用 Artifact 工具 `open` 那個網址，跟使用者說：「辦公室頁打開了。第一次會問要不要讓這頁讀『個人助理』，請按允許；頁面上如果出現『允許讀取本機點名資料』按鈕，也按一下。」（**使用者按**）
10. **讀回對帳**：等一分鐘（Windows 兩分鐘）後跑 `check`，再請使用者看一眼頁面：
    - `check` 要「結果：OK」：csv 剛更新（不超過 3 輪）、員工名單＝使用者的排程（停用的算休假）、會議室有這場對話（專案名是「<助理名>（助理）」）、定時執行查得到。
    - 頁面地圖下方小字寫「點名資料：本機 csv，HH:MM 讀到…」、看到自己的員工、會議室有人 → 完成。小字寫「讀不到：…」→ 照排查表 A。
    - 最後跟使用者講三件事：網址（記在設定檔，之後說「打開辦公室」就好）、只在 Claude 桌面 App 打開才會動、他自己按過哪幾步。

## 打開

1. 讀 `<家>/000_Agent/office/office_config.json` 的 `page_url`。沒有 → 走「建立」第 8 步（已裝的程式和定時執行不用重裝）。
2. 跑 `check`。不是「結果：OK」→ 先照排查表修，再打開。
3. 用 Artifact 工具 `open` 那個網址；提醒一句「要在 Claude 桌面 App 開才會自己更新」。
4. 使用者問到寵物：地圖下方的寵物工具列可以勾選要哪幾隻（2 狗 3 貓）、按「隨機」挑幾隻，勾選只記在那台裝置；想換名字、毛色，改範本開頭的寵物名單 `PETS` 再重產頁面（`make_page.py`）、發到同一個網址。

## 辦公室壞了（排查）

先跑三個：`check`、`ext`、`detect`，看哪裡不是 OK，再照下表。改完再跑 `check` 對帳，跟使用者講改了什麼。

### A. 頁面小字寫「點名資料讀不到：…」

| 小字 | 原因 | 怎麼修 |
|---|---|---|
| 這個畫面不能用本機工具 | 不是在 Claude 桌面 App 打開（手機、瀏覽器） | 請使用者在桌面 App 打開 |
| 沒接上／找不到本機的「BuddyOS 個人助理」擴充 | 擴充沒裝、關著、或名字不同 | 跑 `ext`；請**使用者按**設定 > Extensions 打開或安裝。擴充被改過名字，頁面寫死的 `host:BuddyOS_____` 就對不上，請他裝回組織提供的那個 |
| 要先允許這頁讀本機點名資料 | 還沒按允許 | 請使用者按頁面上的按鈕、在 App 的確認視窗按允許 |
| 這頁沒被允許用本機工具 | 頁面的權限選單把擴充關了 | 請使用者在頁面右上的權限選單把「BuddyOS 個人助理」打開 |
| 本機擴充還沒升級 | 擴充 < 0.7.1 | 照建立第 7 步升級 |
| 讀不到點名檔 | csv 不在（程式沒跑過、路徑不對） | 跑 `check`；csv 不在 → 重跑建立第 5、6 步 |
| 點名檔格式不對 | csv 被別的程式改過、或寫一半 | 重跑建立第 5 步；還是一樣 → 看 `roll_call.log` |
| 人資點名 HH:MM 之後就沒更新 | 定時執行停了 | Mac 看排查表 D、Windows 看排查表 C |
| 頁面不在畫面上，暫停讀取 | 頁面被收起來或切到背景 | 正常，回到畫面就會讀 |
| 有兩個同名的本機擴充 | 裝了兩份 | 請使用者在設定 > Extensions 留一份 |

### B. 員工、會議室不對

- **員工只有人資**：`detect` 看 `schedule_source`。
  - `none`／`folders` → 找不到 Claude Desktop 的排程清單（`schedule_note` 會寫找過哪裡；退回資料夾模式時全部員工當上班、沒有班表時間）。先跑 `locate`：它重搜一次（同建立第 4 步），把位置寫進設定檔（已有效的值保留），再跑 `check`。位置參考：Mac `~/Library/Application Support/Claude/claude-code-sessions/<帳號>/<組織>/scheduled-tasks.json`；Windows 一般是 `%APPDATA%\Claude\claude-code-sessions`，Microsoft Store 版在 `%LOCALAPPDATA%\Packages\Claude*\LocalCache\Roaming\Claude\claude-code-sessions`，**實機確認過的那台 Windows 11 在 `%LOCALAPPDATA%\Claude-Data\claude_<一串英數>\claude-code-sessions`**。`locate` 還是找不到 → 請使用者在 Claude 桌面 App 打開排程頁面確認排程還在，再照排查表 C「手動指定 Claude 資料夾」寫設定檔。
  - `desktop` 但 `my_schedules` 是空的 → 代號不對，照建立第 3 步用 `--code` 重跑 `install`。
  - 根本還沒建排程 → 照 `buddyos-schedules` 建，建好下一輪點名就會出現。
- **停用的排程顯示休假、在茶水間**：照辦公室的規則，不是壞掉。
- **會議室一直空的**：對話紀錄資料夾不對。Mac `~/.claude/projects`；Windows `%USERPROFILE%\.claude\projects`（`detect` 的 `projects_dir`、`projects_dir_exists`）。使用者有設環境變數 `CLAUDE_CONFIG_DIR` 時程式會改讀那裡；都不對 → 設定檔加 `claude_projects_dir`。只算 Claude 的對話，Codex 對話不進會議室（規則如此）。
- **名字、標題不對**：改 `soul.md`「- 名字：」／`user.md`「- 稱呼：」後重跑 `install`、建立第 8 步第 1、3 點（帶原本的 `--url`，發到同一個網址）。
- **固定班表不是 10–19**：改設定檔 `company_in`／`company_out`（例 `"09:00"`），下一輪點名生效，不用重發頁面。

### C. Windows 會卡的地方（Claude 資料夾位置已在一台 Windows 11 實機確認，其他項目**待驗**，第一次照做時把實際畫面、輸出記下來回報）

- **找不到 Python／跳出 Microsoft Store**：`python` 是商店的假捷徑。照「共用」第 2 點用 `python.sh check` 找真的那個（`py -3` 優先）；`detect` 印「Microsoft Store 版」→ 建議照 preflight 3.5 用 winget 裝 python.org 版再重跑第 4–6 步。
- **中文變亂碼、程式印到一半掛掉（UnicodeEncodeError）**：指令前面加 `PYTHONUTF8=1`。csv 程式一律用 UTF-8 寫（不帶 BOM、換行 `\n`），跟主控台編碼無關。
- **路徑有中文或空白**：路徑一律包雙引號；工作排程器用 XML 定義，程式和參數分開放（參數裡的 roll_call.py 路徑有雙引號），不會被空白切斷。
- **Git Bash 把 `/Create` 這類參數改成路徑**：小幫手用 Python 呼叫 schtasks 不會遇到；你自己在 Bash 直接打 schtasks 時要在前面加 `MSYS_NO_PATHCONV=1`，例：`MSYS_NO_PATHCONV=1 schtasks /Query /TN "\buddyos\office-<代號>" /V /FO LIST`。
- **schtasks 建立失敗**：看錯誤字。
  - 「存取被拒／Access is denied」→ 管理政策不准建排程工作：停下來回報，請使用者找維護者，不改用系統管理員繞過。
  - XML 格式錯誤 → 把 `office-task.xml` 的錯誤行回報；退路是 `schedule` 失敗時印出的那行 `/SC MINUTE /MO 1` 簡單版（缺點：用電池時不跑、`/TR` 超過 261 字會失敗）。
- **建好了但 csv 不更新**：`MSYS_NO_PATHCONV=1 schtasks /Query /TN "\buddyos\office-<代號>" /V /FO LIST` 看「上次執行時間」「上次結果」（中文 Windows 顯示中文欄名）。上次結果不是 0 → 看 `%LOCALAPPDATA%\buddyos-office\<代號>\roll_call.log`。沒有 log → 程式根本沒跑起來：多半是 pythonw 路徑不對（Python 升級或搬家），重跑 `schedule`。
- **只在登入時跑一次、之後不跑**：「今天 00:00 起每 1 分鐘」那個觸發沒建成，重跑 `schedule`；再不行用退路那行。
- **筆電用電池時停**：XML 已關掉這兩項；用了退路版才會有，提醒使用者插電或改回 XML 版。
- **排程清單、擴充資料夾找不到**：Claude 桌面 App 的資料夾不一定在 `%APPDATA%\Claude`。實機確認過的那台 Windows 11（Git Bash；哪天驗的見 `${CLAUDE_SKILL_DIR}/references/history.md`）在 `%LOCALAPPDATA%\Claude-Data\claude_<一串英數>\`：排程清單在它底下的 `claude-code-sessions\<帳號>\<組織>\scheduled-tasks.json`，擴充在 `Claude Extensions\`（組織派發的資料夾叫 `ant.dir.ant.<一串英數>.buddyos-mcp`，本機自己裝的叫 `local.mcpb.buddyos.buddyos-mcp`）。程式現在會找這裡；找不到先跑 `locate` 重搜（見 B 第一點、建立第 7 步「查不到」）。
- **手動指定 Claude 資料夾**（`locate` 搜不到時）：
  1. 用 Bash 找：`find "$LOCALAPPDATA" "$APPDATA" -maxdepth 6 -name scheduled-tasks.json 2>/dev/null`（Mac 換成 `find ~/Library/Application\ Support -maxdepth 6 -name scheduled-tasks.json 2>/dev/null`）。
  2. 取它上兩層的 `claude-code-sessions` 資料夾，用 `cygpath -w` 換成 Windows 寫法（例：`C:\Users\<帳號>\AppData\Local\Claude-Data\claude_xxx\claude-code-sessions`）。
  3. 寫進 `<家>/000_Agent/office/office_config.json` 的 `"claude_sessions_dir"`（JSON 裡反斜線要寫兩個 `\\`，或改用 `/`）；擴充也找不到時同樣把 `Claude Extensions` 資料夾寫進 `"claude_extensions_dir"`。
  4. 跑 `check`、`ext --agent-dir ...` 對帳。之後重跑 `install`／`locate` 不會蓋掉（資料夾在就保留）。
- **鎖**：程式用 Windows 內建的檔案鎖（鎖 `roll_call.lock` 第一個位元組），上一輪沒跑完這輪會印「上一輪還在跑，這輪跳過」，正常；一直跳過 → 看工作管理員有沒有卡住的 pythonw，請使用者結束它。

### D. Mac 會卡的地方

- **launchctl bootstrap 失敗**：先 `launchctl print gui/$(id -u)/local.buddyos.office.<代號>` 看在不在；在的話重跑 `schedule`（會先卸下）。
- **csv 不更新、log 寫 PermissionError／Operation not permitted**：Mac 不讓背景的 Python 讀「文件」資料夾。請**使用者按**：系統設定 > 隱私權與安全性 > 檔案和資料夾（或完整磁碟取用權），允許 `detect` 印的 `python_for_schedule` 那個 Python；改完重跑 `schedule`。
- **看 log**：`~/.local/state/buddyos-office/<代號>/roll_call.log`（程式自己寫）、`launchd.err`（程式沒跑起來時的錯誤）。

## 不做的事

- 不分享使用者的頁面、不把 csv 上傳到任何地方、不在頁面多開 `read_note` 以外的工具。
- 不動別人的辦公室、不動使用者自己建的其他排程和定時執行。
- 不刪檔：舊的 plist、XML、log 都是覆寫或改名，不刪；要停掉辦公室 → Mac `launchctl bootout gui/$(id -u)/local.buddyos.office.<代號>`、Windows `MSYS_NO_PATHCONV=1 schtasks /Change /TN "\buddyos\office-<代號>" /DISABLE`，跟使用者講清楚再做。
- 被工具、權限、管理政策擋下就停，照實說擋了什麼，不換寫法繞過。
