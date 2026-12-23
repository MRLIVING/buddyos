---
name: buddyos-daily-log
description: 個人助理的每小時日誌：讀助理和其他專案的對話紀錄，在當天日誌追加摘要、更新專案名片，存本機存檔點並用備份程式推到 GitHub。由每小時排程（daily-log-代號）透過助理資料夾的指路檔 000_Agent/workflows/daily-log.md 叫，沒有觸發詞，不用自己叫。只在 Claude Code／Codex 用（要跑指令、讀對話紀錄）。
---

# 每小時日誌

## 開始前：讀規矩、找家

skill 資料夾在 `${CLAUDE_SKILL_DIR}`（沒被換成實際路徑時，例如在 Codex 裡，就是這份 SKILL.md 所在的資料夾）。

0. **第一件事：跑「有沒有新對話」程式，什麼都還不要讀**（每小時跑一次、大多數時候沒新對話；寫成文字「先別讀規矩」模型常照樣先讀，所以改由程式判斷）。用 Bash 原樣跑 `bash 000_Agent/scripts/daily-log/has-new.sh "<位置>"`（`<位置>` 照第 2 點；排程的工作資料夾就是助理資料夾，所以用這個相對寫法，權限檔才放行、不跳視窗）。Windows 用 PowerShell 跑指令（Codex）、沒有 bash 時，改跑同資料夾的 Python 版 `py 000_Agent/scripts/daily-log/has-new.py "<位置>"`（沒有 py 換 python），做的事和輸出跟 has-new.sh 一樣。指路檔 `000_Agent/workflows/daily-log.md` 已經跑過、prompt 或這場對話裡已經有它的輸出 → 不要再跑一次，用那份輸出。
   - 輸出第一行是 `NONE` → 程式已經做完下面「步驟」第 2～5 步（寫 `.last-log.new`、補推備份、更新 `.last-log`），**直接結束**：不讀 company.md、AGENTS.md，不寫任何檔、不回報。
   - 第一行是 `RUN` → 第 2～4.5 步程式已經做完（`.last-log.new` 寫好了；第二行起一行一個新對話檔「<檔>⇥<cwd>」，已經跳過排程自己跑的、子代理、別的助理資料夾的）。這時才做下面第 1 點讀基本規矩、「步驟」第 1 步讀 AGENTS.md，再從第 6 步接著做；第一行寫「今天第一次跑：是」就要做第 8 步。清單是 0 個、只是今天第一次跑 → 只做第 8、9、10、11 步。
   - 家裡沒有這支程式（還沒升級）、或跑不起來（印 `ERROR`）→ 照舊從第 1 點開始、「步驟」第 1 步一步一步做。
   安全規矩不因此放寬：不寫日誌以外的檔、不刪檔。
1. 這場對話還沒讀過基本規矩 → 用 Read 讀 `${CLAUDE_SKILL_DIR}/../buddyos/rules/company.md`，照著做；讀過就不用重讀。（第 0 點印 `NONE` 就不讀。）
2. `<位置>`＝排程 prompt 給的助理資料夾；沒有（一般對話叫到）→ 照 `${CLAUDE_SKILL_DIR}/../buddyos/rules/find-home.md` 找到家，當 `<位置>`；找不到就照實寫一句「找不到助理資料夾」，結束（排程沒人看著，不問問題）。
3. 下面寫的 `000_Agent/…` 這類路徑，一律是 `<位置>/` 底下的。寫到 `000_Agent/workflows/wrapup.md` 第 3 步的，是 plugin 的 `buddyos-wrapup` skill（`${CLAUDE_SKILL_DIR}/../buddyos-wrapup/SKILL.md`）「做法」第 3 步；其他位置照基本規矩 `${CLAUDE_SKILL_DIR}/../buddyos/rules/paths.md`（說明裡寫的位置）。第 1 步「先讀 AGENTS.md」＝讀 company.md 和 `<位置>/AGENTS.md`。

## 做法

每小時排程自動跑（第一次在助理資料夾開對話時照 `000_Agent/workflows/schedules.md` 排好的 `daily-log-<代號>`；預設每天 10:30～19:30，一天 10 次）。沒有觸發詞，不用自己叫。兩次之間隔多久都一樣做：一律從 `.last-log` 記的時間接著讀（第 2、6 步），晚上、半夜、電腦睡著沒跑到的對話，下一次（通常是隔天 10:30）一起補；比今天早的訊息寫進那一天的日誌（第 7 步），前一天的收工摘要由當天第一次跑補（第 8 步）。

一律繁體中文、白話、短句。這是自動排程，沒人在看：不問問題、不等回覆；沒有新東西就什麼都不改、馬上結束。

- `<位置>`＝助理資料夾的完整路徑：排程跑的時候是 prompt 給的路徑；一般對話用 Bash 跑 `pwd`。下面寫成「<位置>/…」的路徑已經是完整路徑，不用再加前綴；指令一律用 Bash 跑，`<位置>`、`<日誌>`、`<檔>` 換成實際的值。
- 下面的 <日誌> 指「<位置>/000_Agent/memory/daily」。
- 下面的 <對話工具> 指 `python3 "${CLAUDE_SKILL_DIR}/scripts/chatlog.py"`（Windows 把 python3 換成 py 或 python）。找對話紀錄、比對欄位一律用它，不用 grep、find：Windows 的 Codex 用 PowerShell 跑指令，沒有 grep、find 不一樣、`~` 和 `*.jsonl` 不會展開；這支程式 Mac、Windows（PowerShell、Git Bash）同一行都能跑，輸出跟原本的 grep／find 一樣。

## 步驟
1. 先讀「<位置>/AGENTS.md」，照裡面「一定要守的規矩」做事（刪檔只搬垃圾桶且先問、個資不寫進檔案、被擋就停）。（「開始前」第 0 點的程式印 `RUN` 之後才做；印 `NONE` 就不做。第 2～5 步平常由那支程式做完，程式不在或跑不起來才照下面手動做。）
2. 記下這次從什麼時候開始：用 Bash 跑 date -u +%Y-%m-%dT%H:%M:%SZ > "<日誌>/.last-log.new"（PowerShell：`(Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ") | Set-Content "<日誌>/.last-log.new"`）。再看「<日誌>/.last-log」：裡面一行是上次整理到的時間（UTC，例 2026-10-10T01:30:00Z）。這個檔不在（第一次跑）→ 跑 <對話工具> touch-midnight "<日誌>/.last-log"（建這個檔、修改時間設成今天 00:00，＝ 原本的 touch -t），當作從今天 00:00（本地時間）開始算。
3. 看「今天第一次跑」：跑 <對話工具> mtime-date "<日誌>/.last-log"（印這個檔的修改日期，＝ 原本的 date -r），結果不是今天（date +%F；PowerShell：`Get-Date -Format yyyy-MM-dd`）就是今天第一次跑，那個日期叫「上次那天」。
4. 找上次之後有新內容的對話紀錄：
   - Claude：跑 ls ~/.claude/projects，在清單裡找名字等於「<位置>」把英文字母和數字以外的字都換成 - 的那個資料夾（例：/Users/xiaoming/Agent/my-agent → -Users-xiaoming-Agent-my-agent）。要在清單裡真的看到才算，不要自己猜；找不到就跑 <對話工具> cwd-files "<位置>"（＝ 在 ~/.claude/projects/*/*.jsonl 裡找 "cwd":"<位置>"，印出有中的檔），看檔案在哪個資料夾。Windows 要用 Windows 寫法換：Git Bash 的位置是 `/c/Users/xiaoming/Agent/my-agent`，先用 `pwd -W` 或 `cygpath -w "<位置>"` 拿 `C:\Users\xiaoming\Agent\my-agent`，再換成 `C--Users-xiaoming-Agent-my-agent`（盤符的冒號和反斜線都變 -；不是 `-c-Users-…`）；備用的 cwd-files 直接給位置就好（`C:\Users\xiaoming\Agent\my-agent`、`/c/Users/xiaoming/Agent/my-agent` 都可以；紀錄裡反斜線是兩個、盤符大小寫可能不同，程式會換成同一種寫法、不分大小寫再比）。再跑 <對話工具> find <那個資料夾> --maxdepth 1 --name '*.jsonl' --newer "<日誌>/.last-log"（只看第一層，不看 subagents）。
   - 跳過排程自己跑的對話：每個檔跑 <對話工具> is-scheduled <檔>（看第一則 "type":"user" 有沒有 <scheduled-task），印 scheduled（結束碼 0）就是排程跑的，跳過；印 not-scheduled 的留下。
   - 其他專案（Claude）：跑 <對話工具> find ~/.claude/projects --mindepth 2 --maxdepth 2 --name '*.jsonl' --newer "<日誌>/.last-log"（只看每個資料夾第一層，不看 subagents），跳過上一點那個助理資料夾自己的資料夾（上一點已處理）。每個檔跑 <對話工具> field <檔> cwd（印第一個 "cwd":"…"）拿它是在哪個資料夾開的（叫「<cwd>」）；<cwd> 在「<位置>」底下的算助理自己的，跟上一點一起寫進主摘要。同樣跳過排程自己跑的對話（同上一點的 <scheduled-task 判斷）。
   - 跳過別的助理資料夾的對話（一台電腦有好幾個助理時，免得互相把對方的對話寫進自己的日誌）：比之前先把 <cwd> 和「<位置>」都換成同一種寫法（Windows 的 cwd 是 `C:\\Users\\...`，Git Bash 的位置是 `/c/Users/...`）：反斜線（一個或兩個）都換成 `/`、開頭盤符 `C:` 或 `c:` 換成 `/c`（盤符一律小寫）、去掉結尾的 `/`；沒換就比，Windows 上每個對話都會被當成別的助理資料夾跳過。換好後：<cwd> 不在「<位置>」底下，而且 <cwd> 本身或它往上任何一層同時有 `000_Agent/` 和 `.buddyos.env`（跑 <對話工具> other-agent "<cwd>" "<位置>"：換寫法、比「在不在底下」、一層一層往上看都由它做，印 other-agent 就是）→ 那是另一個助理資料夾，它自己的每小時日誌會寫，這裡跳過：不寫進「其他資料夾」、不比對專案表、不更新名片。Codex 的 <cwd> 照同一條判斷。（這一步的「跳過排程自己跑的、子代理、別的助理資料夾」跟 `000_Agent/scripts/daily-log/has-new.sh` 是同一套（Windows 用的 `has-new.py` 也一樣），改一邊要全部一起改。）
   - Codex（跟 Claude 一樣跨專案，待驗）：有 ~/.codex/sessions 才看。跑 <對話工具> find ~/.codex/sessions --name '*.jsonl' --newer "<日誌>/.last-log"（所有資料夾的對話都在這底下，不只助理的）。每個檔的第一行是 session_meta（很長，不要整行讀進來），跑 <對話工具> field <檔> cwd thread_source --first-line（只看第一行，一次印出兩個欄位）拿兩個欄位：
     - "thread_source"：值是 subagent、guardian_review、automation 的跳過（子代理、自動審查、排程自己跑的）；是 user、voice_chat，或沒有這個欄位的留下。不確定就算進去。
     - "cwd"（叫「<cwd>」）：在「<位置>」底下的算助理自己的，跟上面 Claude 助理自己的對話一起寫進主摘要；其他 <cwd> 照上一點「其他專案」同一套處理（「其他資料夾」小段、專案表比對、名片更新）。同一個 <cwd> Claude、Codex 都有新內容，合併寫成一行，不重複寫。Windows 的 cwd 照上一點先換成同一種寫法再比，換了還是比不到就照實說「Codex 的紀錄沒比對到」。
4.5. 補推備份（每小時都做，在下一步「提早結束」之前；之前沒推上去的存檔點，例如斷網那幾個小時的，會在這裡補推）：「<位置>/.git」在 → 用 Bash 原樣跑 `bash 000_Agent/scripts/backup.sh`（就這個寫法，不加任何參數、不改寫成別的指令；排程的工作資料夾就是助理資料夾）。沒接備份它會安靜結束；推不上去它自己會在今天的日誌記一句原因。你不用看結果、不重試、不換寫法，直接下一步。找不到這支程式（舊助理還沒升級）→ 跳過。
5. 一個新檔都沒有、也不是今天第一次跑 → 跑 <對話工具> copy "<日誌>/.last-log.new" "<日誌>/.last-log"（連修改時間一起複製，＝ 原本的 cp -p），結束。不寫日誌、不存檔、不回報。
6. 有新檔 → 只讀新的部分：每一行有 "timestamp"（UTC），只看比上次時間晚的行（第一次跑看今天 00:00 本地時間以後的）；只看使用者打的字和助理回覆的文字，工具的呼叫和輸出、<system-reminder> 這類系統訊息跳過。檔案很大就用 <對話工具> find-line <檔> --text '<上次時間到小時，例 2026-11-15T01>' 找新內容大約從哪一行開始（參數裡不要放雙引號，PowerShell 會吃掉），再用 <對話工具> lines <檔> --from <行號> --to <行號+N> --width 0 一段一段讀（--width 0＝整行不切），不要整個讀進來。
7. 寫摘要（有新檔才做）：用 date +%F、date +%H:%M 拿今天日期和現在時間（PowerShell：`Get-Date -Format yyyy-MM-dd`、`Get-Date -Format HH:mm`）。在「<日誌>/<今天日期>.md」最後追加一段「## HH:MM 摘要」，格式照「<位置>/000_Agent/workflows/wrapup.md」第 3 步（做了／決定／待辦；每條冒號後緊接【高】【中】【低】；每條最後附「（對話 <對話紀錄檔名前 8 碼>）」，編號就是你在第 6 步讀的那個 .jsonl 檔名開頭 8 碼；一個決定一行，決定要帶一句為什麼，看不出理由就不寫、不自己編；「決定」只寫主人說了算的，助理的建議寫進「待辦」並標「助理推」；最多 10 行；只追加、不改原有的內容；檔案不在就先建，第一行寫「# <今天日期> 日誌」）。新內容裡有比今天早的訊息 → 那部分寫進那一天的日誌檔，格式一樣。只是閒聊、沒做什麼實質的工作 → 不寫。不寫客戶姓名、電話、地址、訂單上的個人資料、金額明細、token、密碼；要提到就用「一位客戶」「廠商報價」這種說法。
   - 取代標記：新條目把同一天較早某段的待辦定掉、做完或改掉 → 在新條目最後加「（取代 HH:MM 待辦）」。HH:MM 是那條舊待辦所在「## HH:MM 摘要」標題的時間（例：00:40 那段的待辦被這次定掉 → `- 決定：…（取代 00:40 待辦）`）；一條取代好幾段就寫好幾個。舊的那條不改（日誌只追加）。別天的舊待辦、「## 收工摘要」裡的待辦（標題沒時間）不用標：開場的近期重點只看同一天、有時間的那段，靠這個標記把已經定掉的待辦拿掉。
   - 其他專案（Claude 或 Codex）有新內容 → 在同一段摘要底下加一小段「其他資料夾」，一個資料夾一行：「- <名稱>：做了什麼（一句）」。<名稱> 用下面專案表那一行的「專案」；不在專案表就用 <cwd> 的最後一段。只是閒聊、沒做實質工作的資料夾不寫。個資規則同上。
   - 寫名片（一律照 `buddyos-project-card` skill 寫，不自己改名片）：先判斷每段新對話屬於哪個專案。讀「<位置>/000_Agent/knowledge/REPOS.md」的「專案」表（主要位置是網址、Sheet 這類不是資料夾路徑的不比對；備註最前面寫「已結束」的那一行不比對、那張名片不動），每個新對話檔跑 <對話工具> touched <檔> --since <上次時間>（列這段對話改過的檔、git -C／cd 的資料夾、開 PR 的 repo，只印路徑），照下面的證據判：
     - ① <cwd> 等於某一行的主要位置、或在它底下；② touched 印的路徑在某一行的主要位置底下；③ touched 印的 repo 對到某一行備註裡的 git 網址。④ 對話裡只是提到專案名稱或別名：只能當輔助，單獨不算。
     - <cwd> 在「<位置>」底下（在助理資料夾開的對話）只看 ②③：在助理資料夾做別的專案（例：在助理資料夾改某個 repo、開 PR）也記得到那個專案；touched 只碰到助理資料夾自己的檔就不寫名片。
     - 一個路徑同時在兩行主要位置底下（REPOS.md 一個資料夾對到兩個專案）→ 主要位置寫得比較深（路徑比較長）的那行算；一樣深 → 看 touched 碰到的子資料夾、備註的別名分得出就算那個；還是分不出 → 兩張都不寫，在「其他資料夾」那行最後寫「（<路徑> 對到 <A>、<B> 兩個專案，沒寫名片）」，不自己改 REPOS.md。
     - 一段對話碰到兩個專案 → 各寫各的名片，每張只放路徑屬於自己的東西。
     - 只有 ④、或判不出來 → 只寫日誌的「其他資料夾」，不寫名片。寧可漏寫名片，不寫錯名片。
   - 判到專案後，照 `buddyos-project-card` skill（名片程式 `python3 "${CLAUDE_SKILL_DIR}/../buddyos-project-card/scripts/card.py"`，Windows 換 py 或 python）：
     - 狀態：`status "<名片>" --text "<今天日期>：<最新進度>"`，例「2026-10-11：活動頁切版做完，等設計對稿」；狀態是換掉舊的，不是往下加。名片路徑是表上「名片」欄的路徑，加「<位置>/」前綴。
     - 這段對話新做出來「給人看」的東西：(a) 新建的文件檔，例如 docs/ 底下的檔、.html、.md 報告、簡報、.pptx、.pdf；(b) 助理回覆裡出現的 artifact 網址（https://claude.ai/artifact/… 或 https://claude.ai/code/artifact/…）→ 一個一個跑 `add "<名片>" --name "<一句話名稱>" --path "<路徑>" [--online "<網址>"]`（只有網址用 `--url`），有名片寫法就照那個 skill 用 `--text` 照它的欄位寫。程式會放進「新加的，待歸位」、查重複、確認路徑在、擋明顯個資；印 dup、missing、pii 的不加，不用重試。不加的東西（`.pa-work/`、scratchpad、tmp、測試檔、設定或金鑰檔、程式碼檔）照那個 skill。
   - <cwd> 不在專案表、touched 也沒對到 → 只寫進日誌的「其他資料夾」，不寫 100_Todo、不寫 200_Reference、不開名片。
8. 今天第一次跑 → 看「<日誌>/<上次那天>.md」：有內容、但沒有「## 收工摘要」→ 根據那天的摘要，在那個檔最後追加一段「## 收工摘要」（格式同上，第一行寫「- （排程隔天補寫）」）。
9. 存檔點：「<位置>/.git」在 → 跑 git -C "<位置>" add -A，再跑 git -C "<位置>" diff --cached --quiet；結束碼不是 0（有變更）才跑 git -C "<位置>" -c commit.gpgsign=false commit --no-verify -m "自動存檔 YYYY-MM-DD HH:MM"（換成現在的日期時間；不簽章、不跑 commit hook，免得無人值守時卡在等密碼）。沒有 .git 就跳過（第 10 步也跳過）。
10. 備份到 GitHub（把這次剛存的存檔點推上去）：用 Bash 原樣跑 `bash 000_Agent/scripts/backup.sh`，跟第 4.5 步同一個寫法（不加參數、不換寫法、不自己跑 git push）。這支程式自己會檢查：要推去的 repo 是不是接備份時記下的那個、要推的存檔點裡有沒有密碼金鑰檔名、排除清單齊不齊；有問題就不推，在今天的日誌記一句原因；推不上去（沒網路、沒登入、被拒絕、逾時）也一樣記一句，下一次排程的第 4.5 步會再補推。你不重試、不換寫法、不另外寫日誌，直接下一步。找不到這支程式（舊助理還沒升級）→ 跳過。
11. 最後跑 <對話工具> copy "<日誌>/.last-log.new" "<日誌>/.last-log"。
不刪檔、不搬檔、不上網（第 4.5、10 步的 backup.sh 推到主人自己的 GitHub 備份除外）、不把內容貼到外面、不改日誌以外的檔（.last-log、.last-log.new、存檔點、backup.sh 自己寫的 .git/buddyos-backup-state，和照 buddyos-project-card skill 寫 REPOS.md 專案表列到的名片除外）；讀不到或被擋就照實寫一句，不換方法繞過。
