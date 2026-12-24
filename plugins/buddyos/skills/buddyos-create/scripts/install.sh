#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# install.sh — 建立／升級／檢查 個人助理資料夾（給 /buddyos-create skill 用）
#
# 用法（五種模式）：
#   bash install.sh install <目標資料夾>   在「空的」資料夾建一個新助理（不存在就建）
#   bash install.sh upgrade <目標資料夾>   把舊助理的固定檔換成最新版（使用者的資料、記憶、自己的規則不動；系統設定檔換成新版，舊的先備份）
#   bash install.sh check   <目標資料夾>   檢查助理資料夾是否完整，最後一行印 RESULT: OK 或 RESULT: FAIL
#   bash install.sh relink  <新助理> <舊助理>   （只在新助理接收舊助理、使用者說好後用，見 references/09-migrate-old-agent.md）
#                                          家目錄裡指到舊助理 skill 的全域捷徑 → 搬進新助理的 .upgrade-bak-<時間>/global-skills/、改指到新助理
#   bash install.sh home    <助理資料夾>   （只改地址卡 ~/.buddyos/home〔連同 Desktop 擴充設定〕，指到另一個助理也改指到這個；
#                                          01「有舊助理時」使用者說不搬時用。舊助理資料夾、捷徑、排程都不動）
#   bash install.sh names   <助理資料夾>   （只讀）跑 upgrade 第 5.65 步同一套 scan_old_skill_names，印使用者自己的檔裡
#                                          還寫著舊 skill 名字的檔：一行「－」摘要＋每個檔一行「RENAME_FILE=<相對路徑>」，最後 RESULT: OK。
#                                          /buddyos-upgrade 在資料夾已經是最新版、不用跑 upgrade 時用。不改任何檔。
#   bash install.sh followup <助理資料夾> （只讀）印 WORKING_STYLE=、OLD_TODO_N=、NO_CARD_N= 和 FOLLOWUP_NOTE=（跟 upgrade 最後印的同一套），
#                                          /buddyos-upgrade 在資料夾已經是最新版、不用跑 upgrade 時用。不改任何檔。
#   bash install.sh diff    <助理資料夾>   （只讀）版號相同時比固定檔內容（同版號重新打包的測試版）：不同的檔一行一個
#                                          DIFF_FILE=<相對路徑>，接著 NEEDS_UPGRADE=1 或 0，最後 RESULT: OK（比對出錯印 DIFF_ERROR=、RESULT: FAIL）。
#                                          hooks/auto-upgrade.sh 開場自動升級、/buddyos-upgrade 第 3 項用。不改任何檔，見 do_diff。
#
# 來源（skill 資料夾 = 這支腳本的上一層）：
#   files/                       助理資料夾的固定內容（範本；裡面沒有任何 . 開頭的檔，避免同步時被丟掉）
#                                hook 程式在 files/000_Agent/scripts/hooks/agent-hook.sh（start／end／pretool／schedgate／prompt 合一支，Claude、Codex 共用（schedgate 只有 Claude）；Codex 呼叫時帶第二個參數 codex）
#                                安全關卡在同資料夾的 safety-gate.sh（從 agent-hook.sh 的 pretool 搬出來；Claude 的設定先確認它最後一行是
#                                結尾標記才直接呼叫它，不完整就退回 agent-hook.sh pretool；Codex 和舊設定照舊呼叫 agent-hook.sh pretool，
#                                由它轉交；safety-gate.sh 不在、不完整或壞掉 → 擋）。升級換固定檔用換名式替換（atomic_put），不會有寫一半的檔
#                                寄出關卡在同資料夾的 outbound-gate.sh（啟動器，找 Python）＋ outbound_gate.py（判斷；只有 Claude）：
#                                連接器的寄信、轉寄、分享、發 Chat、行事曆邀請這類工具執行前先看一次；白名單 000_Agent/config/outbound-allow.txt
#                                是使用者的（不在 FIXED_LIST，升級不蓋、沒有才補；只換開頭的範本說明，見 refresh_allow_head），稽核紀錄寫在 000_Agent/logs/outbound/YYYY-MM.jsonl。
#                                組織網域不寫死在關卡裡：install／upgrade 從 plugin 的 pack/pack.json 讀 org_domains，
#                                寫成 000_Agent/config/outbound-domains.json（見 write_outbound_conf）；關卡讀不到這份 → 寄出類一律擋。
#                                upgrade 在換固定檔（含新版關卡）之前先寫這份，新版關卡不會在設定到位前生效。
#                                備份程式在 files/000_Agent/scripts/backup.sh（每小時排程推到 GitHub 用，固定檔，升級會換新）
#   scripts/settings.json       → 裝到 <目標>/.claude/settings.json（Claude）
#   scripts/codex-hooks.json     → 裝到 <目標>/.codex/hooks.json（Codex 的 hook）
#   scripts/codex.rules          → 裝到 <目標>/.codex/rules/buddyos.rules（Codex 的指令規則）
#   scripts/codex-config.toml    → 裝到 <目標>/.codex/config.toml（Codex 專案設定：關內建記憶）
#   scripts/commands/*.md        → 裝到 <目標>/.claude/commands/（Claude 的 / 指令：/wrapup、/journal、/weekly-review、/morning，各一行；指到 plugin 對應的 skill，skill 改名 buddyos-*，指令名不變）
#                                只寫這幾個檔，.claude/commands/ 裡使用者自己的其他檔不動；upgrade 照 plugin 附的檔覆蓋（先備份）。
#                                用複製、不用連結（Windows 也能用）。Codex 沒有這種指令，Codex 那邊講觸發詞。
#   另外建 000_Agent/memory/daily/，以及「全域的 skill 捷徑」（見 make_global_skill_links）：
#     對 <目標>/000_Agent/skills/ 底下每一個子資料夾（內建 setup、remember、lesson，使用者自己加的也算），
#     各建 $HOME/.claude/skills/<名> 與 $HOME/.agents/skills/<名> → <目標>/000_Agent/skills/<名>（絕對路徑）。
#     例外：名字以 -custom 結尾的（內建 skill 的自己版本，例 buddyos-todo-custom）不建、check 也不算缺；
#     之前建過的不動，印一行「－」提醒可以拿掉（見 list_skill_names、note_custom_skills）。
#     目標已經在：是捷徑且指到同一處 → ✓ 跳過；是捷徑但指到別處、或是一般檔案／資料夾 → 不動，印一行「－」（不算失敗）；
#     是壞掉的捷徑（指到不存在的地方，多半是同一台電腦搬過位置或改名）→ install／upgrade 把那條壞連結 mv 進本次的
#     <目標>/000_Agent/.upgrade-bak-<時間>/global-skills/<.claude/skills 或 .agents/skills>/<名>（install 沒有備份資料夾就建一個同名的），
#     印一行「－ …原本指到不存在的地方，已搬進備份夾並重建」，再照常建新連結；check 遇到壞掉的仍印 ✗（提示打一次 /buddyos-upgrade會自動修）。不用 rm。
#     relink <新> <舊>：另外把「指到 <舊>/000_Agent/skills/<名>」的捷徑當成要換的，跟壞掉的一樣搬進備份夾、改指到 <新>；
#     install／upgrade 不做這件事（指到別的助理的捷徑照舊不動）。
#     relink 另外：新助理沒有的 setup、remember、lesson，指到 <舊> 那三個資料夾的捷徑照原地升級的雜湊規則處理：
#     舊資料夾整個沒改過 → 捷徑收進同一個備份夾；改過 → 留著、印「－」（見 retire_old_company_links）。<舊> 一律不動。
#     0.4.x 以前是在助理資料夾裡建 .claude/skills、.agents/skills 兩個資料夾層級的連結（→ ../000_Agent/skills）；
#     upgrade 會把這兩個舊連結（或資料夾）搬進 000_Agent/.upgrade-bak-<時間>/，再建全域捷徑。
#     這些捷徑不在 FIXED_LIST／REQUIRED_LIST（那兩份只列檔案）；check 另外逐個 skill 核對全域捷徑在且指對。
#   scripts/gitignore            → 裝到 <目標>/.gitignore（本機存檔點不收的東西；upgrade 不覆蓋，只補範本有、它沒有的行）
#   . 開頭的東西（.claude/、.codex/、.agents/、.gitignore）都是安裝時才建，來源一律放 scripts/、不帶點。
#   0.6.0「規矩搬家」：基本規矩（000_Agent/rules/、AGENTS.md 基本規則段的內容）、remember／lesson／setup、6 份 workflow 的步驟
#     搬進 plugin（skills/assistant/rules/、skills/<名>/；改名 skills/buddyos/rules/、skills/buddyos-<名>/ 等）；files/ 不再放這些。workflows/ 的 6 份留成指路檔（排程 prompt 寫死讀它們），
#     AGENTS.md 的 START～END 縮成「先叫 assistant skill」（叫 buddyos）。舊助理升級時由 do_upgrade 第 1.5 步把使用者資料夾裡沒改過的官方影本
#     搬進 000_Agent/.company-copies-<舊版本>-<時間>/（雜湊表 scripts/company-hashes.txt，見 migrate_company_copies）。
#     家目錄另寫地址卡 ~/.buddyos/home（見 write_home_card），plugin 的 skill 與 hook 靠它找到助理資料夾。
#     寫完地址卡接著把 Claude Desktop 擴充 buddyos-mcp 的設定 assistant_dir 指到同一個助理（見 write_desktop_ext_config；Mac 才做）。
#   files/ 裡結尾是 .tmpl 的檔（0.5.x 是 000_Agent/skills/{setup,lesson,remember}/SKILL.md.tmpl；沒有了，機制留著）→ 裝到助理資料夾時去掉 .tmpl，
#     變回 SKILL.md。原因：Codex 會掃 plugin 底下所有 SKILL.md，範本裡的 SKILL.md 會被當成全域 skill；改名後掃不到。
#     install 複製完整份範本後改名；upgrade 的固定檔清單、補檔清單都用「去掉 .tmpl 的名字」比對（見 src_of、list_fixed）。
#   身分牌 .buddyos.env（助理資料夾根目錄）：安裝時才生成，不是範本裡的檔，所以沒有放在 scripts/。
#     每行 KEY=value：TEMPLATE_VERSION（裝的 plugin 版本）、INSTALLED_AT、UPGRADED_AT、OS、OWNER_EMAIL（install 時空白，
#     /buddyos-feedback 第一次問到 email 時寫回）。upgrade 只改 TEMPLATE_VERSION、UPGRADED_AT、OS，其他行保留。
#     版本唯一來源：plugin 的 .claude-plugin/plugin.json 的 version（找不到退回 .codex-plugin/plugin.json，再不行寫「未知」）。
#     讀它一律用 grep，不 source。不在 FIXED_LIST；check 找不到只印一行「－」，不算失敗。存檔點會收它（.gitignore 不排除）。
#   目標路徑含雲端同步字樣（iCloud、Mobile Documents、Google Drive、GoogleDrive、CloudStorage、OneDrive、Dropbox）→ 印一行中性的「－」說明
#     （這個位置有雲端同步，換電腦會跟著走；兩台電腦不要同時開同一個助理），不擋、不算失敗；Mac、Windows 都看。
#     不再對 ~/Documents、~/Desktop 特別提醒（見 sync_note）。
# 本機存檔點（git；install／upgrade 本身不加 remote、不 push。建助理時 buddyos-setup 第 6.5 步照 000_Agent/rules/safety.md
#   「備份到 GitHub」接使用者自己的私有 repo〔origin〕，之後由每小時日誌排程〔daily-log.md 第 10 步〕推；升級不自動接）：
#   - install：git 能用 → 在助理資料夾 git init、只設這個 repo 的 user.name／user.email（my-agent／my-agent@localhost，
#     不碰 global config）、放 .gitignore、commit「初始安裝」。
#   - upgrade：有 .git → 升級前有變更先 commit「升級前存檔」；升級完 commit「升級到最新版（日期 時間）」。
#     舊版助理沒有 .git → 照 install 的做法補 init（git 能用才做）。
#   - 平常由每小時排程（daily-log-<代號>，<代號> 的算法見 000_Agent/workflows/schedules.md 第 3 步；助理在助理資料夾第一次開對話時照 000_Agent/workflows/schedules.md 建）commit「自動存檔 YYYY-MM-DD HH:MM」，有變更才存；
#     對話結束（hook end）也會補存一次（桌面版很少跑）。
#   - 「git 能用」：Mac 先找 Homebrew 的 git（/opt/homebrew/bin/git、/usr/local/bin/git），
#     沒有才用 /usr/bin/git，而且一定先確認 xcode-select -p 成功（沒裝開發者工具時 /usr/bin/git 一叫就跳安裝視窗）；
#     其他系統用 command -v git。不能用 → 印一行說明、不算失敗，RESULT 照常。
#   - 資料夾本身已經是 git repo（有 .git）→ 不重新 init、不改它的 config，只在有變更時 commit。
#     資料夾在別的 git repo 裡面（自己沒有 .git）→ 不 init（免得兩個 repo 疊在一起），印一行說明。
#   files/100_Todo/drafts/、files/100_Todo/archive/（長草稿、做完的待辦與草稿）各只有一份 README.md：
#     install 照常整份複製；upgrade 靠 FIXED_LIST 的 **/README.md 補上（舊版助理沒有這兩格時，資料夾連同 README 一起補建）。
#   files/401_Project_Archive/（結束的專案）也只有一份 README.md：一樣靠 **/README.md，舊版助理升級時連資料夾一起補建。
#   files/ 裡的檔名一律英文（claude.ai 上傳 plugin 拒收非 ASCII 檔名）：有中文安裝名的 5 個見 NAME_MAP，
#     例如範本 files/100_Todo/00_todo-index.md 裝出來叫 100_Todo/00_待辦總表.md；FIXED_LIST、REQUIRED_LIST 一律寫安裝名。
#   100_Todo/00_待辦總表.md（範本 files/100_Todo/00_todo-index.md；Obsidian 待辦總覽，不是待辦檔、助理不往裡面寫）放進 FIXED_LIST：
#     不再用 Tasks 外掛查詢，改成嵌入待辦程式產生的 100_Todo/todo總表.md（只能看、不能打勾）；覆蓋前照常先備份。
#   每小時日誌的「有沒有新對話」程式 files/000_Agent/scripts/daily-log/has-new.sh：固定檔，升級換新、check 一定要在；
#     .claude/settings.json 範本放行跑它（排程跑時不跳權限視窗）、禁止改寫它。settings.json 本身也是固定檔，舊助理升級時整份換新就帶到。
#   同資料夾的 has-new.py是同一套的 Python 版，給 Windows 用 PowerShell、沒有 bash 時跑；一樣是固定檔、check 一定要在、放行跑它、禁止改寫。
#   待辦程式 files/000_Agent/scripts/todo/（todo.py、FORMAT.md）：固定檔，升級換新；待辦本身（100_Todo/、400_Project/*/todo/ 的檔）是使用者的，不碰。
#     舊格式待辦（主題檔裡的 - [ ]）install.sh 不轉：upgrade 最後只數件數印 FOLLOWUP_NOTE，由 /buddyos-upgrade 帶使用者跑 todo.py migrate。
#   Ask_God 程式 files/000_Agent/scripts/ask_god/（ask.py、FORMAT.md、README.md）：固定檔，升級換新；
#     題目本身（100_Todo/ask_god/ 的檔、100_Todo/Ask_God.md 總表）是使用者的，不碰。100_Todo/ask_god/ 資料夾靠它的 README.md（**/README.md）建，
#     install、upgrade 都會補。總表 install／upgrade 不產生（第一題建立時程式才產生）。
#     舊報告（000_Agent/memory/tidy/、999_wiki/reports/ 最新一份）裡還沒答的「要問主人的」不自動搬：followup 只數 OLD_ASK_N，
#     由 /buddyos-upgrade checklist 第 15 項問使用者要不要搬。
#   files/999_wiki/：README.md 照 **/README.md 換新；index.md、log.md、_templates/ 是使用者的（之後會被 wiki 整理改寫），只在沒有時補（第 3 步）。
#   files/000_Agent/knowledge/REPOS.md 是專案總清單（一個專案一行，使用者的資料）：install 照常裝；
#   upgrade 不覆蓋它（不在 FIXED_LIST），舊版助理沒有這個檔時由 upgrade 第 3 步「範本有、資料夾沒有的檔」補一份（copy-if-missing）。
#   files/000_Agent/profile/ 的四個檔（user.md、soul.md、writing-style.md、working-style.md）都是使用者的（不在 FIXED_LIST，升級不覆蓋、
#   不改寫、不拆）。「身份與協作方式」「幫主人寫東西」「草稿輸出規則」從 AGENTS.md 基本規則段搬到 soul.md 的「## 我想要的助理」；
#   那段再從 soul.md 拆到 profile/working-style.md，user.md 的「## 我寫東西的風格」拆到 profile/writing-style.md（地圖＋漸進式揭露）。
#   升級時舊助理的 user.md、soul.md 一個字都不動，只補沒有的子檔：
#     writing-style.md 沒有 → upgrade 第 3 步照範本補（範本本來就是空白的說明）。
#     working-style.md 沒有 → upgrade 第 3.5 步：升級前 AGENTS.md 沒有 SOUL_MOVED_MARK（舊版的助理）而且 soul.md 沒有 SOUL_HEAD
#       → 補範本那份（含內建預設寫法）；其他情況（soul.md 已經有那段、或使用者自己刪掉了）→ 補一份空白的（只有標題和說明），不重複預設寫法。
#   AGENTS.md 的「遇到什麼，先讀什麼」寫了相容說法：子檔沒有或空的，就照 user.md／soul.md 的舊段。
#   範本的 .md 全部不加 OKF 檔頭（最上面 --- 包住的 type/title/timestamp…；SKILL.md 的 name/description 檔頭照留）。
#   升級不處理舊助理已有的檔頭：使用者的檔（user.md、soul.md、MEMORY.md、REPOS.md、待辦、筆記）原樣留著；
#   固定檔（README、workflows、skills…）升級時整份換成新版，自然就沒有檔頭。這支腳本不讀任何檔頭。
# 原則：
#   - 絕不刪檔（不用 rm）；覆蓋任何檔之前一定先備份到 <目標>/000_Agent/.upgrade-bak-<時間>/。
#   - 升級備份只留最新 1 個：upgrade 每次只建一個備份資料夾；全部成功（沒有 ✗）時，把「這次以外」的
#     000_Agent/.upgrade-bak-* 資料夾搬進垃圾桶（Mac 的 /usr/bin/trash），不是刪除。沒有垃圾桶工具（Windows、舊 macOS）
#     就不清、印一行「－」；有 ✗ 也不清。install、relink 不清。細節見 prune_old_backups。
#   - 「空」的定義：忽略 .DS_Store、Thumbs.db、desktop.ini、.localized，
#     以及 .claude/ 底下只有 settings.local.json（或什麼都沒有）的情況。
#   - Mac 內建 /bin/bash 3.2 與 Windows Git Bash 都能跑：不用 bash 4 才有的寫法（關聯陣列、大小寫轉換、一次讀成陣列）；
#     不用 sed -i；date 只用兩邊都有的格式。
#   - 任何錯誤都印清楚（✗ 開頭），結束碼非 0。

# ---- 升級時會被覆蓋的「固定檔」（相對於助理資料夾；結尾 / 表示整個資料夾裡 files/ 有的檔）----
# .claude/、.codex/ 底下的來源在 scripts/（見 src_of）；其他的來源在 files/。
# **/README.md 表示 files/ 裡每一個 README.md（各資料夾的說明）。list_fixed 逐項讀這份清單時關掉檔名展開（set -f），
# 不然 **/README.md 會被 bash 照「當下目錄」展開成別的東西，升級就換不到（或只換到第一層）README。
# 300_Journal/ 是使用者的，不在 files/ 裡，升級不碰。
# 000_Agent/rules/、000_Agent/skills/{setup,remember,lesson}/ 搬進 plugin，不在這裡（舊助理的影本由第 1.5 步搬走）；
# 6 份 workflow 照舊是固定檔，內容換成一行的指路檔（指到 plugin 對應的 skill；skill 改名 buddyos-*，指路檔名不變）。000_Agent/profile/ 不在這裡（使用者的，見開頭註解）。
# AGENTS.md 不在這裡：它只換 START～END 之間（基本規則），其他部分不動。
# 000_Agent/knowledge/REPOS.md 也不在這裡：使用者會往裡面加專案，升級不能蓋掉；沒有才補（見 do_upgrade 第 3 步）。
# .claude/commands/ 表示 scripts/commands/ 裡有的每一個 .md（只有這幾個；使用者自己放的其他指令檔不在清單、不會被碰）。
# 順序有意義（升級照這個順序一個一個換）：hook 程式（safety-gate.sh 先、agent-hook.sh 後）排在設定檔前面，
#   換到一半時不會出現「設定指著新的 safety-gate.sh，檔案還沒放好」；新版 agent-hook.sh 轉交給 safety-gate.sh，所以 safety-gate.sh 要先到。
#   萬一還是這樣（中途複製失敗），設定檔裡的指令會退回 agent-hook.sh pretool，兩支都不行就擋。
#   寄出關卡outbound_gate.py 先、outbound-gate.sh 後，也排在設定檔前面：設定檔指到 outbound-gate.sh 時兩支都已就位；
#   中途失敗、outbound-gate.sh 不在 → 設定檔裡的指令 exit 2（擋）；outbound_gate.py 不在 → outbound-gate.sh 印 deny（擋）。
FIXED_LIST="
000_Agent/scripts/hooks/safety-gate.sh
000_Agent/scripts/hooks/agent-hook.sh
000_Agent/scripts/hooks/outbound_gate.py
000_Agent/scripts/hooks/outbound-gate.sh
.claude/settings.json
.claude/commands/
.codex/hooks.json
.codex/rules/buddyos.rules
.codex/config.toml
000_Agent/scripts/backup.sh
000_Agent/scripts/daily-log/has-new.sh
000_Agent/scripts/daily-log/has-new.py
000_Agent/scripts/todo/todo.py
000_Agent/scripts/todo/FORMAT.md
000_Agent/scripts/ask_god/ask.py
000_Agent/scripts/ask_god/FORMAT.md
000_Agent/workflows/wrapup.md
000_Agent/workflows/journal.md
000_Agent/workflows/weekly-review.md
000_Agent/workflows/daily-log.md
000_Agent/workflows/morning.md
000_Agent/workflows/schedules.md
000_Agent/workflows/memory-tidy.md
000_Agent/workflows/wiki-lint.md
CLAUDE.md
100_Todo/00_待辦總表.md
**/README.md
"

# ---- 檢查時「一定要在」的檔 ----
REQUIRED_LIST="
AGENTS.md
CLAUDE.md
.claude/settings.json
.codex/hooks.json
.codex/rules/buddyos.rules
.codex/config.toml
000_Agent/scripts/hooks/agent-hook.sh
000_Agent/scripts/hooks/safety-gate.sh
000_Agent/scripts/hooks/outbound-gate.sh
000_Agent/scripts/hooks/outbound_gate.py
000_Agent/scripts/backup.sh
000_Agent/scripts/daily-log/has-new.sh
000_Agent/scripts/daily-log/has-new.py
000_Agent/scripts/todo/todo.py
000_Agent/scripts/todo/FORMAT.md
000_Agent/scripts/ask_god/ask.py
000_Agent/scripts/ask_god/FORMAT.md
000_Agent/profile/user.md
000_Agent/profile/soul.md
000_Agent/profile/writing-style.md
000_Agent/profile/working-style.md
000_Agent/memory/MEMORY.md
000_Agent/workflows/wrapup.md
000_Agent/workflows/journal.md
000_Agent/workflows/weekly-review.md
000_Agent/workflows/daily-log.md
000_Agent/workflows/morning.md
000_Agent/workflows/schedules.md
000_Agent/workflows/memory-tidy.md
000_Agent/workflows/wiki-lint.md
"

MARK_START='<!-- buddyos 基本規則:START -->'
MARK_END='<!-- buddyos 基本規則:END -->'
# working-style.md 補檔用（見 do_upgrade 第 3.5 步）：基本規則段裡有這串 = 協作方式已經搬出基本規則段過；
# soul.md 有這行標題 = 舊助理的協作方式還在 soul.md 裡
SOUL_MOVED_MARK='<!-- soul.md 預設已搬出'
SOUL_HEAD='## 我想要的助理'
WORKING_STYLE='000_Agent/profile/working-style.md'
# 參考資料清單（範本 files/000_Agent/memory/ref-list.md）：新建助理照常裝空清單；
# 升級不自動補（第 3 步跳過）——舊助理的 200_Reference 行還在 MEMORY.md 索引，要由 /buddyos-upgrade 第 13 項
# 列給使用者看、說好才建清單並把那些行搬過去（followup 印 REF_LIST=、REF_INDEX_N=）。
REF_LIST='000_Agent/memory/參考資料清單.md'
HOMEWORK=''
IGNORE_NAMES=" .DS_Store Thumbs.db desktop.ini .localized "

SRC_DIR="$(cd "$(dirname "$0")/.." 2>/dev/null && pwd)"
SRC="$SRC_DIR/files"
SCR="$SRC_DIR/scripts"
PYTHON_HELPER="$SRC_DIR/../buddyos-preflight/scripts/python.sh"
source "$PYTHON_HELPER" || exit 4

require_python() {
  if ! buddyos_python_detect || ! buddyos_python_check_programs; then
    printf '✗ Python 健檢沒過：請先照 buddyos-preflight 的 Python 項目安裝並重開 Claude／Codex，再繼續。\nRESULT: FAIL\n' >&2
    return 1
  fi
}

# ---- 範本名 → 安裝名----
# claude.ai 的「Upload plugin」拒收含非 ASCII 檔名的 zip（Zip file contains path with invalid characters），
# 所以 files/ 裡的檔名、資料夾名一律用英文；裝到使用者資料夾時換回中文名（AGENTS.md、README、各 skill 寫的都是中文路徑，
# 已經裝好的助理資料夾也是中文名）。一行「範本名|安裝名」，對整段路徑前綴比對（資料夾連同底下的檔、或單一個檔）。
# install 複製完範本後改名（apply_install_names）；upgrade、check 一律用安裝名比對，來源由 src_of 對回範本名
# （跟 .tmpl 去尾同一套）。scripts/gen-company-hashes.sh 不涵蓋這幾個檔（它們不是官方影本）。
NAME_MAP="
100_Todo/00_todo-index.md|100_Todo/00_待辦總表.md
200_Reference/writing-samples|200_Reference/寫作範例
200_Reference/templates|200_Reference/模板
200_Reference/past-works|200_Reference/過去作品
000_Agent/memory/ref-list.md|000_Agent/memory/參考資料清單.md
"

# map_name <方向 to_inst|to_tmpl> <相對路徑>：照 NAME_MAP 換前綴，沒對到就原樣印（不換行）
map_name() {
  local dir="$1" p="$2" a b from to
  while IFS='|' read -r a b; do
    [ -n "$a" ] || continue
    if [ "$dir" = to_inst ]; then from="$a"; to="$b"; else from="$b"; to="$a"; fi
    case "$p" in
      "$from")   printf '%s' "$to"; return 0 ;;
      "$from"/*) printf '%s' "$to${p#"$from"}"; return 0 ;;
    esac
  done <<EOF
$NAME_MAP
EOF
  printf '%s' "$p"
}

# stdin 每行一個範本相對路徑 → 印成安裝名（.tmpl 去掉、NAME_MAP 換名）
to_inst_lines() {
  local f
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    map_name to_inst "${f%.tmpl}"; printf '\n'
  done
}

# 助理資料夾裡的相對路徑（安裝名）→ 範本裡的來源檔
src_of() {
  local t
  case "$1" in
    .claude/settings.json)  printf '%s' "$SCR/settings.json" ;;
    .codex/hooks.json)      printf '%s' "$SCR/codex-hooks.json" ;;
    .codex/rules/buddyos.rules) printf '%s' "$SCR/codex.rules" ;;
    .codex/config.toml)     printf '%s' "$SCR/codex-config.toml" ;;
    .claude/commands/*)     printf '%s' "$SCR/commands/${1#.claude/commands/}" ;;
    *)
      # 安裝名 → 範本名（NAME_MAP）；範本裡是 <名字>.tmpl（例如 SKILL.md.tmpl）的，裝出來叫 <名字>
      t="$(map_name to_tmpl "$1")"
      if [ ! -e "$SRC/$t" ] && [ -f "$SRC/$t.tmpl" ]; then printf '%s' "$SRC/$t.tmpl"
      else printf '%s' "$SRC/$t"; fi ;;
  esac
}

# 範本 files/ 裡的檔（相對路徑，一行一個），列成「裝到助理資料夾後的名字」（.tmpl 去掉、NAME_MAP 換成安裝名）
# 用法：list_src_files [範本裡的子資料夾]（不給就是整份 files/）
list_src_files() {
  (cd "$SRC" && find "${1:-.}" -type f | sed -e 's#^\./##') | to_inst_lines
}

# install 複製完範本後：照 NAME_MAP 把範本名改成安裝名（目標原本是空的，裡面的都是剛複製的範本檔）
# 安裝名已經有東西就不動（不蓋掉），印一行 ✗
apply_install_names() {
  local T="$1" a b bad_n=0
  while IFS='|' read -r a b; do
    [ -n "$a" ] || continue
    [ -e "$T/$a" ] || continue
    if [ -e "$T/$b" ]; then bad "範本改名失敗：$b 已經有東西，沒有動 $a"; bad_n=$((bad_n + 1)); continue; fi
    mkdir -p "$T/$(dirname "$b")" && mv "$T/$a" "$T/$b" || { bad "範本改名失敗：$a → $b"; bad_n=$((bad_n + 1)); }
  done <<EOF
$NAME_MAP
EOF
  [ "$bad_n" = "0" ]
}

# install 複製完範本後：把 <目標> 裡的 *.tmpl 改回原名（目標原本是空的，裡面的 .tmpl 都是剛複製的範本檔）
# 原名已經有檔就不動（不蓋掉），印一行 ✗
untemplate() {
  local T="$1" f n=0 bad_n=0
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    if [ -e "${f%.tmpl}" ]; then bad "範本改名失敗：${f#$T/} 的原名已經有檔，沒有動它"; bad_n=$((bad_n + 1)); continue; fi
    mv "$f" "${f%.tmpl}" && n=$((n + 1)) || bad_n=$((bad_n + 1))
  done <<EOF
$(find "$T" -path "$T/.git" -prune -o -type f -name '*.tmpl' -print 2>/dev/null)
EOF
  [ "$bad_n" = "0" ] || return 1
  return 0
}

# ---------------- 身分牌（.buddyos.env）----------------
ENV_NAME=".buddyos.env"

# plugin 版本：.claude-plugin/plugin.json → .codex-plugin/plugin.json → 「未知」（不用 jq／python）
plugin_version() {
  local f v
  for f in "$SCR/../../../.claude-plugin/plugin.json" "$SCR/../../../.codex-plugin/plugin.json"; do
    [ -f "$f" ] || continue
    v="$(LC_ALL=C grep -m1 '"version"' "$f" 2>/dev/null | sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
    if [ -n "$v" ]; then printf '%s' "$v"; return 0; fi
  done
  printf '未知'
}

os_label() {
  if [ "$(uname -s 2>/dev/null)" = "Darwin" ] && command -v sw_vers >/dev/null 2>&1; then
    printf 'macOS %s' "$(sw_vers -productVersion 2>/dev/null)"
  else
    uname -sr 2>/dev/null || printf '未知'
  fi
}

now_iso() { date '+%Y-%m-%dT%H:%M:%S%z'; }

# 讀身分牌某一行的值（grep，不 source）
env_get() { LC_ALL=C grep -m1 "^$2=" "$1" 2>/dev/null | sed "s/^$2=//"; }

# write_identity <目標> install|upgrade [備份資料夾]
#   install：整份新寫。upgrade：只換 TEMPLATE_VERSION、UPGRADED_AT、OS，其他行原樣保留；缺的鍵補在最後。
#   先寫暫存檔再改名蓋上（不用 sed -i）；upgrade 有舊檔時先備份到備份資料夾。
write_identity() {
  local T="$1" mode="$2" bak="$3" F tmp ver os now
  F="$T/$ENV_NAME"; tmp="$T/$ENV_NAME.new"
  ver="$(plugin_version)"; os="$(os_label)"; now="$(now_iso)"
  if [ "$mode" = "upgrade" ] && [ -f "$F" ]; then
    [ -n "$bak" ] && cp -p "$F" "$bak/$ENV_NAME" 2>/dev/null
    LC_ALL=C awk -v ver="$ver" -v os="$os" -v now="$now" '
      /^TEMPLATE_VERSION=/ { print "TEMPLATE_VERSION=" ver; sv = 1; next }
      /^UPGRADED_AT=/      { print "UPGRADED_AT=" now;      su = 1; next }
      /^OS=/               { print "OS=" os;                so = 1; next }
      /^INSTALLED_AT=/     { si = 1 }
      /^OWNER_EMAIL=/      { se = 1 }
      { print }
      END {
        if (!sv) print "TEMPLATE_VERSION=" ver
        if (!si) print "INSTALLED_AT="
        if (!su) print "UPGRADED_AT=" now
        if (!so) print "OS=" os
        if (!se) print "OWNER_EMAIL="
      }' "$F" > "$tmp" 2>/dev/null || { bad "身分牌（${ENV_NAME}）更新失敗，舊的沒動"; return 1; }
  else
    {
      printf '# 個人助理的身分牌：裝的版本、安裝／升級時間、作業系統、主人 email（安裝程式與回報用，不要手動改）\n'
      printf 'TEMPLATE_VERSION=%s\n' "$ver"
      if [ "$mode" = "install" ]; then printf 'INSTALLED_AT=%s\n' "$now"; printf 'UPGRADED_AT=\n'
      else printf 'INSTALLED_AT=\n'; printf 'UPGRADED_AT=%s\n' "$now"; fi
      printf 'OS=%s\n' "$os"
      printf 'OWNER_EMAIL=\n'
    } > "$tmp" 2>/dev/null || { bad "身分牌（${ENV_NAME}）寫不進去"; return 1; }
  fi
  mv "$tmp" "$F" 2>/dev/null || { bad "身分牌（${ENV_NAME}）寫不進去"; return 1; }
  ok "身分牌寫好了（版本 ${ver}）"
  return 0
}

# ---------------- 寄出設定（000_Agent/config/outbound-domains.json）----------------
# 寄出關卡（outbound_gate.py）的組織網域不寫死，改讀助理資料夾這份。來源是 plugin 的 pack/pack.json 的 org_domains
#   （例：["example.com.tw", "example.org.tw"]；any-domain-ask＝不限網域、在場每次跳框，Codex 在場寄信和回信直接放行）。內容由範本裡的 outbound_gate.py
#   make-config 產生（跟關卡用同一套驗證；-B 不在 plugin 資料夾留 __pycache__），一行 JSON，同一個值永遠一樣，可以直接 cmp。
#   install、upgrade 都寫（upgrade 在第 1 步換固定檔之前寫，見 do_upgrade 第 0.5 步）；內容一樣就不動，不一樣先備份舊的再換。
#   000_Agent/config/ 受關卡保護（safety-gate.sh 擋終端機指令寫進去、settings.json 擋改檔工具），但那是擋「助理」；
#   這支是使用者／開場自動升級跑的安裝程式，自己寫檔不經過 hook，寫得進去。
#   pack.json 讀不到或格式不對、寫不進去 → 印 ✗、回傳 1。
#   套用成功是升級的必要條件（Codex 對抗審查後）：upgrade 遇到回傳 1 → block_outbound 讓關卡明確一律擋、
#   身分牌不換版本（下次開場還會判成要升級）、升級結束碼 1。舊設定（例如 any-domain-ask）不會在新版關卡下繼續有效。
#   diff、check 也拿家裡的設定內容跟 pack 預期的比（expected_outbound_conf），不一樣就是要升級／不合格。
OUTBOUND_CONF='000_Agent/config/outbound-domains.json'
OUTBOUND_BLOCK='000_Agent/scripts/hooks/outbound-gate.block'
OUTBOUND_BLOCKED_TEXT='{"version": 1, "org_domains": "blocked-upgrade-incomplete"}'
PACK_JSON="$SRC_DIR/../../pack/pack.json"
# 印出 pack 預期的家裡設定內容（不含結尾換行）；pack.json 讀不到、org_domains 不合格 → 回傳 1、不印。要先有 BUDDYOS_PYTHON_CMD。
expected_outbound_conf() {
  local c
  c="$(buddyos_python_call -B "$SRC/000_Agent/scripts/hooks/outbound_gate.py" make-config "$PACK_JSON" 2>/dev/null </dev/null)" || return 1
  [ -n "$c" ] || return 1
  printf '%s' "$c"
}
# block_outbound <目標> <備份資料夾>：升級沒套用成功時，讓寄出關卡明確進入「一律擋」。兩層都做（任一層成功就擋得住）：
#   ① 設定換成 org_domains＝blocked-upgrade-incomplete（關卡認得這個值、一律擋；舊設定先備份）。
#      選「換成明確的擋值」而不是搬走設定檔：搬走要靠「檔案不在」，跟還沒升級過的舊助理分不出來；擋值寫明原因，check 和擋下訊息都說得清楚。
#   ② 在 hooks 資料夾放 outbound-gate.block 標記：設定資料夾寫不進去時還擋得住（新版關卡要裝進同一個資料夾，裝得進去就寫得進去）。
#   回傳 0＝至少一層成功；1＝兩層都失敗（印 ✗；新版關卡多半也換不上去）。
block_outbound() {
  local T="$1" bak="$2" F tmp n=0
  F="$T/$OUTBOUND_CONF"; tmp="$F.buddyos-new.$$"
  if [ -f "$F" ] && [ -n "$bak" ] && [ ! -e "$bak/$OUTBOUND_CONF" ]; then
    mkdir -p "$bak/000_Agent/config" 2>/dev/null && cp -p "$F" "$bak/$OUTBOUND_CONF" 2>/dev/null
  fi
  if mkdir -p "$T/000_Agent/config" 2>/dev/null && printf '%s\n' "$OUTBOUND_BLOCKED_TEXT" > "$tmp" 2>/dev/null \
     && mv -f "$tmp" "$F" 2>/dev/null; then
    n=$((n + 1))
  elif [ -e "$tmp" ] && [ -n "$bak" ]; then
    mkdir -p "$bak/.atomic-leftover" 2>/dev/null && mv -n "$tmp" "$bak/.atomic-leftover/" 2>/dev/null
  fi
  if mkdir -p "$T/000_Agent/scripts/hooks" 2>/dev/null \
     && printf '升級時寄出設定沒套用成功（%s），寄出關卡一律擋；下次升級套用成功會自動搬走這個檔。\n' "$(date '+%Y-%m-%d %H:%M')" \
          > "$T/$OUTBOUND_BLOCK" 2>/dev/null; then
    n=$((n + 1))
  fi
  if [ "$n" -gt 0 ]; then
    bad "寄出設定沒套用成功：寄出關卡已設成一律擋（寄信、分享、發訊息都會被擋），升級算失敗，下次開場會再試；一直這樣請找維護者"
    return 0
  fi
  bad "寄出設定沒套用成功，而且連「一律擋」都設不上去（000_Agent/config、hooks 資料夾都寫不進去），請馬上找維護者"
  return 1
}
# 套用成功後收掉 block_outbound 留的標記（搬進備份資料夾，不刪）；搬不走 → 回傳 1（關卡照樣擋）
clear_outbound_block() {
  local T="$1" bak="$2"
  [ -e "$T/$OUTBOUND_BLOCK" ] || return 0
  if [ -n "$bak" ] && mkdir -p "$bak/000_Agent/scripts/hooks" 2>/dev/null \
     && mv -n "$T/$OUTBOUND_BLOCK" "$bak/$OUTBOUND_BLOCK" 2>/dev/null && [ ! -e "$T/$OUTBOUND_BLOCK" ]; then
    ok "上次升級留下的寄出「一律擋」標記已收進備份資料夾"
    return 0
  fi
  bad "上次升級留下的寄出「一律擋」標記（${OUTBOUND_BLOCK}）搬不走，寄出關卡照樣一律擋"
  return 1
}
write_outbound_conf() {
  local T="$1" bak="$2" F tmp content
  F="$T/$OUTBOUND_CONF"; tmp="$F.buddyos-new.$$"
  if ! content="$(expected_outbound_conf)"; then
    bad "寄出設定沒寫（plugin 的 pack/pack.json 讀不到或 org_domains 格式不對）：寄出關卡會把所有寄出類動作擋下，請找維護者"
    return 1
  fi
  mkdir -p "$T/000_Agent/config" 2>/dev/null || { bad "寄出設定寫不進去（建不了 000_Agent/config）"; return 1; }
  if ! printf '%s\n' "$content" > "$tmp" 2>/dev/null; then
    [ -n "$bak" ] && [ -e "$tmp" ] && mkdir -p "$bak/.atomic-leftover" 2>/dev/null && mv -n "$tmp" "$bak/.atomic-leftover/" 2>/dev/null
    bad "寄出設定寫不進去（${OUTBOUND_CONF}）"; return 1
  fi
  if [ -f "$F" ] && cmp -s "$tmp" "$F"; then
    mv -f "$tmp" "$F" 2>/dev/null   # 內容一樣：換上同樣的內容（不留暫存檔）
    ok "寄出設定已經是最新的（${OUTBOUND_CONF}）"
    clear_outbound_block "$T" "$bak"
    return $?
  fi
  if [ -f "$F" ] && [ -n "$bak" ]; then
    mkdir -p "$bak/000_Agent/config" && cp -p "$F" "$bak/$OUTBOUND_CONF" \
      || { mkdir -p "$bak/.atomic-leftover" 2>/dev/null && mv -n "$tmp" "$bak/.atomic-leftover/" 2>/dev/null
           bad "寄出設定的舊檔備份失敗，沒有換它"; return 1; }
  fi
  mv -f "$tmp" "$F" 2>/dev/null || { bad "寄出設定寫不進去（${OUTBOUND_CONF}）"; return 1; }
  ok "寄出設定寫好了（${OUTBOUND_CONF}：$(printf '%s' "$content" | sed -n 's/.*"org_domains": *//p' | tr -d '"[]}')）"
  clear_outbound_block "$T" "$bak"
}

# 位置含雲端同步字樣（iCloud、Mobile Documents、Google Drive、GoogleDrive、CloudStorage、OneDrive、Dropbox）
# → 印一行中性說明（不擋、不算失敗）。Mac、Windows 都看；傳進來的路徑和實體路徑（跟著連結走）都比對。
# 不再對 ~/Documents、~/Desktop 特別提醒。
sync_note() {
  local T="$1" R p hit=""
  R="$(real_dir "$T")"
  for p in "$T" "$R"; do
    [ -n "$p" ] || continue
    case "$p" in
      *iCloud*|*icloud*|*"Mobile Documents"*|*"Google Drive"*|*GoogleDrive*|*CloudStorage*|*OneDrive*|*Dropbox*) hit=1 ;;
    esac
  done
  [ -n "$hit" ] && say "－ 這個位置有雲端同步，換電腦會跟著走；兩台電腦不要同時開同一個助理。"
  return 0
}

# 列出要裝的 / 指令檔（.claude/commands/<名字>.md，一行一個），只列 scripts/commands/ 裡真的有的 .md
list_commands() {
  [ -d "$SCR/commands" ] || return 0
  (cd "$SCR/commands" && find . -type f -name '*.md' | sed 's#^\./#.claude/commands/#')
}

# 把 scripts/ 裡的設定放進 <目標>/.claude/、.codex/（install 用；目標裡原本沒有這些檔）
place_dot_dirs() {
  local T="$1" err rel n=0
  for rel in .claude/settings.json .codex/hooks.json .codex/rules/buddyos.rules .codex/config.toml; do
    if ! err="$(mkdir -p "$T/$(dirname "$rel")" 2>&1 && cp "$(src_of "$rel")" "$T/$rel" 2>&1)"; then
      bad "放設定檔失敗（${rel}）：$err"; return 1
    fi
  done
  ok "設定放好了（Claude 用的、Codex 用的各一份）"
  # / 指令（/wrapup、/journal、/weekly-review、/morning）：用複製，不用連結；只放 scripts/commands/ 有的檔
  for rel in $(list_commands); do
    if ! err="$(mkdir -p "$T/.claude/commands" 2>&1 && cp "$(src_of "$rel")" "$T/$rel" 2>&1)"; then
      bad "放 / 指令失敗（${rel}）：$err"; return 1
    fi
    n=$((n + 1))
  done
  [ "$n" -gt 0 ] && ok "/ 指令放好了（$n 個，在 .claude/commands/）"
  return 0
}

IS_WIN=""
case "$(uname -s 2>/dev/null)" in
  MINGW*|MSYS*|CYGWIN*) IS_WIN=1 ;;
esac

say()  { printf '%s\n' "$*"; }
ok()   { printf '✓ %s\n' "$*"; }
bad()  { printf '✗ %s\n' "$*"; }
die()  { printf '✗ %s\n' "$*"; exit 2; }

usage() {
  say "用法："
  say "  bash install.sh install <目標資料夾>"
  say "  bash install.sh upgrade <目標資料夾>"
  say "  bash install.sh check   <目標資料夾>"
  say "  bash install.sh relink  <新助理資料夾> <舊助理資料夾>"
  say "  bash install.sh home    <助理資料夾>"
  say "  bash install.sh names   <助理資料夾>"
  say "  bash install.sh followup <助理資料夾>"
  say "  bash install.sh diff    <助理資料夾>"
  exit 2
}

# Windows 傳進來的 C:\Agent\my-agent 轉成 /c/Agent/my-agent
norm_path() {
  local p="$1"
  if [ -n "$IS_WIN" ]; then
    case "$p" in
      [A-Za-z]:[\\/]*|[A-Za-z]:)
        if command -v cygpath >/dev/null 2>&1; then p="$(cygpath -u "$p")"; fi ;;
    esac
  fi
  # 去掉結尾的 /（根目錄除外）
  while [ "${#p}" -gt 1 ] && [ "${p%/}" != "$p" ]; do p="${p%/}"; done
  printf '%s' "$p"
}

is_ignored() { case "$IGNORE_NAMES" in *" $1 "*) return 0 ;; esac; return 1; }

# 資料夾算不算「空的」：是 → return 0；不是 → 印出第一個擋住的東西，return 1
is_empty_dir() {
  local d="$1" e n sub sn
  for e in "$d"/* "$d"/.[!.]* "$d"/..?*; do
    [ -e "$e" ] || [ -L "$e" ] || continue
    n="${e##*/}"
    is_ignored "$n" && continue
    if [ "$n" = ".claude" ] && [ -d "$e" ] && [ ! -L "$e" ]; then
      for sub in "$e"/* "$e"/.[!.]* "$e"/..?*; do
        [ -e "$sub" ] || [ -L "$sub" ] || continue
        sn="${sub##*/}"
        is_ignored "$sn" && continue
        [ "$sn" = "settings.local.json" ] && [ -f "$sub" ] && continue
        BLOCKER=".claude/$sn"; return 1
      done
      continue
    fi
    BLOCKER="$n"; return 1
  done
  return 0
}

# 實體路徑（跟著連結走）；拿不到就空字串
real_dir() { (cd "$1" 2>/dev/null && pwd -P); }

# ---------------- 全域 skill 捷徑----------------
# 每個 skill 一條（-custom 結尾的除外）：$HOME/.claude/skills/<名>（Claude）與 $HOME/.agents/skills/<名>（Codex）→ <目標>/000_Agent/skills/<名>。
# 用絕對路徑（目標不在家目錄底下，相對路徑會斷）。不再建助理資料夾裡的 .claude/skills、.agents/skills。
GLOBAL_SKILL_DIRS=".claude/skills .agents/skills"

# 列出 <目標>/000_Agent/skills/ 底下要建全域捷徑的 skill 名（子資料夾名，一行一個；README.md 這種檔不算）
#   名字以 -custom 結尾的不列：那是內建 skill 的「自己的版本」（例：buddyos-todo-custom），
#   只給內建 skill 開頭的開關照路徑讀、不直接叫；建了全域捷徑會跟 plugin 的 skill 搶觸發詞。見 list_custom_skill_names。
list_skill_names() {
  local d
  for d in "$1"/000_Agent/skills/*/; do
    [ -d "$d" ] || continue
    d="${d%/}"; d="${d##*/}"
    case "$d" in *-custom) continue ;; esac
    printf '%s\n' "$d"
  done
}

# 列出 <目標>/000_Agent/skills/ 底下名字以 -custom 結尾的 skill（不建全域捷徑的那些）
list_custom_skill_names() {
  local d
  for d in "$1"/000_Agent/skills/*-custom/; do
    [ -d "$d" ] || continue
    d="${d%/}"; printf '%s\n' "${d##*/}"
  done
}

# note_custom_skills <目標> [舊助理實體路徑]：make_global_skill_links、check_global_skill_links 開頭呼叫，只印不動。
#   每個 -custom skill 印一行「－」說明不建捷徑；~/.claude/skills、~/.agents/skills 已經有同名捷徑、而且指到這個助理
#   （relink 時也算指到舊助理的）的 skill → 不動它（不自動刪），另印一行「－」提醒可以拿掉。都不算失敗。
note_custom_skills() {
  local T="$1" FROM="$2" name D L want got links
  for name in $(list_custom_skill_names "$T"); do
    say "－ ${name}：自己版本的 skill，只給內建 skill 的開關讀，不建全域捷徑"
    [ -n "$HOME" ] && [ -d "$HOME" ] || continue
    want="$(real_dir "$T/000_Agent/skills/$name")"
    links=""
    for D in $GLOBAL_SKILL_DIRS; do
      L="$HOME/$D/$name"
      # 用 link_state 判斷「指到這個助理」（Windows 的 junction 也算）；relink 時另看是不是指到舊助理的捷徑
      if [ -n "$want" ] && [ "$(link_state "$L" "$want")" = "ok" ]; then links="$links ~/$D/$name"; continue; fi
      [ -n "$FROM" ] && [ -L "$L" ] || continue
      got="$(real_dir "$L")"
      [ "$got" = "$FROM/000_Agent/skills/$name" ] && links="$links ~/$D/$name"
    done
    [ -n "$links" ] && say "－ 這些是之前建的 ${name} 全域捷徑，沒動；不需要了，可以叫助理拿掉（會跟 plugin 的 skill 搶觸發詞）：$links"
  done
}

# Windows 路徑（C:\…）：給 mklink 用。先 cygpath，再退回 pwd -W
win_path() {
  local w
  w="$(cygpath -w "$1" 2>/dev/null)"
  [ -n "$w" ] || w="$(cd "$1" 2>/dev/null && pwd -W 2>/dev/null)"
  printf '%s' "$w" | tr '/' '\\'
}

# link_state <捷徑路徑> <應指到的實體路徑>：看捷徑現在的狀態，印在 stdout
#   missing  不存在        ok      是捷徑（或 junction）且指到同一處
#   broken   是捷徑但指到不存在的地方（壞掉）
#   other    已經有別的東西（指到別處的捷徑、一般檔案或資料夾）
link_state() {
  local L="$1" want="$2" got
  if [ ! -e "$L" ] && [ ! -L "$L" ]; then printf 'missing'; return 0; fi
  if [ -L "$L" ] && [ ! -e "$L" ]; then printf 'broken'; return 0; fi
  got="$(real_dir "$L")"
  if [ -n "$got" ] && [ "$got" = "$want" ]; then printf 'ok'; return 0; fi
  printf 'other'
}

# make_one_global_link <捷徑路徑> <實體路徑> <給人看的名字>：建一條捷徑。0 = 建好；1 = 建不起來（印 ✗）
# Mac／Linux 用 ln -s；Windows Git Bash 先試 native symlink，失敗退回 junction（mklink /J）。
make_one_global_link() {
  local L="$1" want="$2" NM="$3" err1 err2 WL WW
  if [ -z "$IS_WIN" ]; then
    if err1="$(ln -s "$want" "$L" 2>&1)"; then return 0; fi
    bad "${NM}建不起來：$err1"; return 1
  fi
  err1="$(MSYS=winsymlinks:nativestrict ln -s "$want" "$L" 2>&1)"
  [ "$(link_state "$L" "$want")" = "ok" ] && return 0
  WL="$(win_path "$(dirname "$L")")\\${L##*/}"
  WW="$(win_path "$want")"
  err2="$(MSYS2_ARG_CONV_EXCL='*' cmd /c mklink /J "$WL" "$WW" 2>&1)"
  [ "$(link_state "$L" "$want")" = "ok" ] && return 0
  bad "${NM}沒建成（Windows）。符號連結：${err1:-沒有錯誤訊息但沒生效}；junction：${err2:-沒有錯誤訊息但沒生效}"
  return 1
}

# make_global_skill_links <目標> [備份資料夾] [舊助理實體路徑]：對每個 skill、每個全域資料夾建捷徑（install、upgrade、relink 都呼叫）。
#   已在且指對 → ✓（跳過）；已經有別的東西 → 印「－」不動（不算失敗）；
#   壞掉的捷徑（指到不存在的地方）→ mv 進 <備份資料夾>/global-skills/<D>/<名>（install 沒給備份資料夾 → 第一次遇到時
#   建 <目標>/000_Agent/.upgrade-bak-<時間>/），印一行「－」，再照常建新連結（不用 rm）；搬不走 → ✗ 不動它；建不起來 → ✗。
#   第 3 個參數（只有 relink 給）：是捷徑、而且指到「<舊助理>/000_Agent/skills/」底下 → 跟壞掉的一樣搬進備份夾再重建
#   （換指到新助理）。指到別處的捷徑、一般檔案／資料夾照舊不動。
#   回傳 0 = 沒有 ✗；1 = 至少一個 ✗（最後 check 也會再核對一次）。
make_global_skill_links() {
  local T="$1" BAK="$2" FROM="$3" name D L want st got why fail=0 n_new=0 n_ok=0 n_other=0 n_fix=0 n_re=0 names
  if [ -z "$HOME" ] || [ ! -d "$HOME" ]; then
    bad "找不到家目錄（HOME），全域 skill 捷徑沒建"; return 1
  fi
  # -custom 的 skill 不建捷徑（list_skill_names 不列），這裡只印說明、提醒之前建的可以拿掉
  note_custom_skills "$T" "$FROM"
  names="$(list_skill_names "$T")"
  # 內建的 remember、lesson、setup 在 plugin 裡，新助理的 000_Agent/skills/ 一開始是空的（只有 README.md）→ 不算失敗
  if [ -z "$names" ]; then say "－ 000_Agent/skills/ 底下還沒有要建全域捷徑的 skill（內建的 buddyos-remember、buddyos-lesson、buddyos-setup 在 plugin 裡）"; return 0; fi
  for D in $GLOBAL_SKILL_DIRS; do
    if ! mkdir -p "$HOME/$D" 2>/dev/null; then bad "建不了 ~/${D}，這邊的 skill 捷徑沒建"; fail=1; continue; fi
    for name in $names; do
      want="$(real_dir "$T/000_Agent/skills/$name")"
      [ -n "$want" ] || { bad "~/$D/$name 沒建：讀不到 000_Agent/skills/$name"; fail=1; continue; }
      L="$HOME/$D/$name"
      st="$(link_state "$L" "$want")"
      why=""
      [ "$st" = "broken" ] && why="broken"
      # relink：指到舊助理的 skill 的捷徑 → 換指到新助理（舊捷徑一樣搬進備份夾）
      if [ "$st" = "other" ] && [ -n "$FROM" ] && [ -L "$L" ]; then
        got="$(real_dir "$L")"
        case "$got" in "$FROM"/000_Agent/skills/*) why="old" ;; esac
      fi
      if [ -n "$why" ]; then
        # 搬進備份資料夾（沒有就建一個），再當作 missing 重建
        if [ -z "$BAK" ]; then
          BAK="$T/000_Agent/.upgrade-bak-$(date +%Y%m%d-%H%M%S)"
          if mkdir -p "$BAK" 2>/dev/null; then ok "備份資料夾：000_Agent/${BAK##*/}（放搬走的舊捷徑）"
          else bad "建不了備份資料夾 ${BAK}；~/$D/$name 沒有動它"; fail=1; BAK=""; continue; fi
        fi
        if mkdir -p "$BAK/global-skills/$D" 2>/dev/null && mv "$L" "$BAK/global-skills/$D/$name" 2>/dev/null; then
          if [ "$why" = "old" ]; then
            say "－ ~/$D/$name 原本指到舊助理，已搬進備份夾、改指到這個助理"; n_re=$((n_re + 1))
          else
            say "－ ~/$D/$name 原本指到不存在的地方，已搬進備份夾並重建"; n_fix=$((n_fix + 1))
          fi
          st="missing"
        else
          bad "~/$D/$name 搬不進備份資料夾，沒有動它"; fail=1; continue
        fi
      fi
      case "$st" in
        ok)      n_ok=$((n_ok + 1)) ;;
        other)   say "－ ~/$D/$name 已經有別的東西，沒覆蓋（這個 skill 在這邊要自己處理；其他照常）"; n_other=$((n_other + 1)) ;;
        missing) make_one_global_link "$L" "$want" "~/$D/$name" && n_new=$((n_new + 1)) || fail=1 ;;
      esac
    done
  done
  [ -n "$FROM" ] && n_fix="${n_fix} 條是壞掉重建、${n_re} 條是從舊助理改指過來" || n_fix="${n_fix} 條是壞掉重建"
  ok "全域 skill 捷徑：新建 $n_new 條（其中 ${n_fix}）、原本就指對 $n_ok 條、已有別的東西沒動 $n_other 條（~/.claude/skills、~/.agents/skills 各一份，每個 skill 一條）"
  MGL_BAK="$BAK"   # 這次用到的備份資料夾（沒用到 = 空）；relink 收舊 plugin skill 捷徑時接著用同一個
  return $fail
}

# check 用：核對每個 skill 的全域捷徑。印 ✓／－／✗；回傳 0 = 沒有 ✗。
#   不在 → ✗（跑一次升級會補）；壞掉 → ✗（跑一次升級會自動搬進備份資料夾重建）；
#   已經有別的東西（指到別處的捷徑、一般檔案／資料夾）→ －，不算失敗。
#   -custom 的 skill 不核對（本來就不建捷徑，不算缺）；之前建過的印「－」提醒可以拿掉（note_custom_skills）。
check_global_skill_links() {
  local T="$1" name D L want st fail=0 n_ok=0 miss_list="" broken_list="" other_list="" names
  note_custom_skills "$T"
  names="$(list_skill_names "$T")"
  if [ -z "$names" ]; then say "－ 000_Agent/skills/ 底下還沒有要建全域捷徑的 skill，沒有要核對的（內建的在 plugin 裡）"; return 0; fi
  if [ -z "$HOME" ] || [ ! -d "$HOME" ]; then bad "找不到家目錄（HOME），無法核對全域 skill 捷徑"; return 1; fi
  for D in $GLOBAL_SKILL_DIRS; do
    for name in $names; do
      want="$(real_dir "$T/000_Agent/skills/$name")"
      L="$HOME/$D/$name"
      st="$(link_state "$L" "$want")"
      case "$st" in
        ok)     n_ok=$((n_ok + 1)) ;;
        other)  other_list="$other_list ~/$D/$name" ;;
        broken) broken_list="$broken_list ~/$D/$name"; fail=1 ;;
        *)      miss_list="$miss_list ~/$D/$name"; fail=1 ;;
      esac
    done
  done
  [ "$n_ok" -gt 0 ] && ok "全域 skill 捷徑 $n_ok 條在、指對（~/.claude/skills、~/.agents/skills）"
  [ -n "$other_list" ] && say "－ 這些位置已經有別的東西，沒覆蓋（不算失敗）：$other_list"
  [ -n "$miss_list" ] && bad "這些全域 skill 捷徑不在（打一次 /buddyos-upgrade會補）：$miss_list"
  [ -n "$broken_list" ] && bad "這些全域 skill 捷徑壞掉了（指到不存在的地方；打一次 /buddyos-upgrade會自動搬進備份資料夾重建）：$broken_list"
  return $fail
}

# ---------------- 舊備份只留最新 1 個----------------
# prune_old_backups <目標> <這次的備份資料夾>：upgrade 成功（fail=0）時，在存檔點之前呼叫。
#   把 <目標>/000_Agent/ 底下「這次以外」的 .upgrade-bak-* 搬進垃圾桶，只留這次的 1 個。
#   - 只動：名稱 .upgrade-bak- 開頭、是資料夾、不是捷徑（symlink 不跟、不動）、不是這次的那個。檔案、別的名稱都不碰。
#   - 這次的備份資料夾不在（或沒給）→ 一個都不清（安全起見）。
#   - 垃圾桶工具：只用 Mac 的 /usr/bin/trash（macOS 14 起內建）。Windows、舊 macOS、Linux 沒有 → 不清，印一行「－」，
#     絕不改用刪除（不用 rm）。BUDDYOS_AGENT_TRASH：測試用，蓋掉垃圾桶工具的路徑（設成空字串 = 當作沒有）。
#   - 搬不走的（trash 失敗、或搬完還在）留著，印一行「－」說幾個沒搬成；都不算失敗、不影響 RESULT。
prune_old_backups() {
  local T="$1" KEEP="$2" TR d keepname n_old=0 n_ok=0 n_bad=0 olds=""
  [ -n "$KEEP" ] && [ -d "$KEEP" ] && [ ! -L "$KEEP" ] || return 0
  keepname="${KEEP##*/}"
  for d in "$T"/000_Agent/.upgrade-bak-*; do
    [ -d "$d" ] && [ ! -L "$d" ] || continue
    [ "${d##*/}" = "$keepname" ] && continue
    n_old=$((n_old + 1))
    olds="$olds
$d"
  done
  [ "$n_old" -gt 0 ] || return 0
  TR="${BUDDYOS_AGENT_TRASH-/usr/bin/trash}"
  if [ -n "$IS_WIN" ] || [ -z "$TR" ] || [ ! -x "$TR" ]; then
    say "－ 舊的升級備份有 $n_old 個（000_Agent/.upgrade-bak-*）：這台電腦沒有可以用的垃圾桶工具，沒有清（不會改用刪除）；不清也不影響使用"
    return 0
  fi
  while IFS= read -r d; do
    [ -n "$d" ] || continue
    if "$TR" "$d" >/dev/null 2>&1 && [ ! -e "$d" ] && [ ! -L "$d" ]; then n_ok=$((n_ok + 1)); else n_bad=$((n_bad + 1)); fi
  done <<EOF
$olds
EOF
  [ "$n_ok" -gt 0 ] && ok "舊的升級備份 $n_ok 個已移到垃圾桶，只留這次的（000_Agent/${keepname}）"
  [ "$n_bad" -gt 0 ] && say "－ 舊的升級備份有 $n_bad 個沒搬進垃圾桶，留在原處（不影響使用，下次升級會再試）"
  return 0
}

# ---------------- 地址卡 ~/.buddyos/home----------------
# 一行：助理資料夾的實體絕對路徑（Windows 寫成 C:/Users/… 這種，見 card_path）。plugin 的 skill（buddyos/rules/find-home.md）與 hook（hooks/lib/find-home.sh）
# 在別的資料夾靠它找到助理。install、upgrade、relink、home 都呼叫 write_home_card（緊接著呼叫 write_desktop_ext_config）。
#   沒有這個檔、或裡面的路徑已經不在／不是助理資料夾 → 寫成這個助理；
#   已經指到這個助理 → ✓ 不動；指到另一個還在的助理（一台電腦好幾個助理）→ 不蓋，印「－」；
#   relink 時（第 2 個參數＝舊助理實體路徑）原本指到舊助理 → 改指到新助理。
#   home 模式（第 3 個參數＝force）指到另一個還在的助理也改指到這個助理（只改這張卡，那個助理一個字都不動）。
#   ~/.buddyos/home 是資料夾或別的東西 → 不動，印「－」。都不算失敗。
HOME_CARD_REL=".buddyos/home"

home_card_value() { head -n 1 "$1" 2>/dev/null | tr -d '\r'; }
is_agent_dir() { [ -n "$1" ] && [ -d "$1/000_Agent" ] && [ -f "$1/$ENV_NAME" ]; }

# 地址卡裡要寫的路徑（issue #166 起）：Windows（Git Bash／MSYS／Cygwin）把 real_dir 的 /c/Users/… 換成
# C:/Users/…（磁碟機代號＋正斜線），讓 Node 擴充、Python 程式（todo.py、ask.py）也讀得懂；
# Git Bash 自己 cd 得進兩種寫法，所以 shell 端照常。先用 cygpath -m，沒有 cygpath 才自己換 /c/、/cygdrive/c/。
# Mac／Linux 原樣不動。
card_path() {
  local p="$1" m d rest
  if [ -n "$IS_WIN" ]; then
    if command -v cygpath >/dev/null 2>&1; then
      m="$(cygpath -m "$p" 2>/dev/null)"
      if [ -n "$m" ]; then printf '%s' "$m"; return 0; fi
    fi
    case "$p" in /cygdrive/[A-Za-z]|/cygdrive/[A-Za-z]/*) p="${p#/cygdrive}" ;; esac
    case "$p" in
      /[A-Za-z]|/[A-Za-z]/*)
        d="$(printf '%s' "${p:1:1}" | tr '[:lower:]' '[:upper:]')"
        rest="${p:2}"; rest="${rest#/}"
        printf '%s:/%s' "$d" "$rest"; return 0 ;;
    esac
  fi
  printf '%s' "$p"
}

write_home_card() {
  local T="$1" FROM="$2" FORCE="$3" R W F cur curR other="" fmt=""
  if [ -z "$HOME" ] || [ ! -d "$HOME" ]; then say "－ 找不到家目錄（HOME），助理位置的地址卡（~/${HOME_CARD_REL}）沒寫"; return 0; fi
  R="$(real_dir "$T")"
  [ -n "$R" ] || { say "－ 讀不到助理資料夾的實際位置，地址卡（~/${HOME_CARD_REL}）沒寫"; return 0; }
  W="$(card_path "$R")"
  F="$HOME/$HOME_CARD_REL"
  if [ -f "$F" ]; then
    cur="$(home_card_value "$F")"
    if [ "$cur" = "$W" ]; then ok "地址卡（~/${HOME_CARD_REL}）指到這個助理"; return 0; fi
    curR="$(real_dir "$cur")"
    if [ -n "$curR" ] && [ "$curR" = "$R" ]; then
      # 指到這個助理：Mac／Linux 照舊不動；Windows 舊卡（/c/Users/…）改寫成 C:/Users/…
      if [ -z "$IS_WIN" ]; then ok "地址卡（~/${HOME_CARD_REL}）指到這個助理"; return 0; fi
      fmt=1
    fi
    if [ -z "$fmt" ] && [ -n "$curR" ] && is_agent_dir "$curR" && { [ -z "$FROM" ] || [ "$curR" != "$FROM" ]; }; then
      if [ "$FORCE" != "force" ]; then
        say "－ 地址卡（~/${HOME_CARD_REL}）指到另一個助理（${cur}），沒有改它；在別的資料夾叫助理時會用那一個"
        return 0
      fi
      other=1
    fi
  elif [ -e "$F" ] || [ -L "$F" ]; then
    say "－ ~/${HOME_CARD_REL} 不是一般檔案，沒有動它；在別的資料夾叫助理時可能找不到這個助理"
    return 0
  fi
  if mkdir -p "$HOME/.buddyos" 2>/dev/null && printf '%s\n' "$W" > "$F.new" 2>/dev/null && mv "$F.new" "$F" 2>/dev/null; then
    if [ -n "$fmt" ]; then ok "地址卡（~/${HOME_CARD_REL}）指到這個助理，改成 Windows 程式也讀得懂的寫法（${cur} → ${W}）"
    elif [ -n "$other" ]; then ok "地址卡（~/${HOME_CARD_REL}）原本指到另一個助理（${cur}），改指到這個助理；那個助理的資料夾沒有動"
    elif [ -n "$cur" ]; then ok "地址卡（~/${HOME_CARD_REL}）原本指到 ${cur}（不在了或不是助理），改指到這個助理"
    else ok "地址卡寫好了（~/${HOME_CARD_REL} → 這個助理；在別的資料夾叫助理時靠它找到這裡）"; fi
  else
    say "－ 地址卡（~/${HOME_CARD_REL}）寫不進去，在別的資料夾叫助理時可能找不到這個助理；其他功能照常"
  fi
  return 0
}

# check 用：0 = 指到這個助理，或指到另一個還在的助理（印「－」）；1 = 沒有或指到不在的地方（印 ✗，升級會補）
check_home_card() {
  local T="$1" R F cur curR
  F="$HOME/$HOME_CARD_REL"; R="$(real_dir "$T")"
  if [ ! -f "$F" ]; then bad "助理位置的地址卡（~/${HOME_CARD_REL}）不在（打一次 /buddyos-upgrade會補）"; return 1; fi
  cur="$(home_card_value "$F")"
  if [ -n "$R" ] && [ "$cur" = "$(card_path "$R")" ]; then ok "地址卡（~/${HOME_CARD_REL}）指到這裡"; return 0; fi
  curR="$(real_dir "$cur")"
  if [ -n "$curR" ] && [ "$curR" = "$R" ]; then
    if [ -n "$IS_WIN" ]; then ok "地址卡（~/${HOME_CARD_REL}）指到這裡（舊寫法 ${cur}，升級時會改成 $(card_path "$R")）"
    else ok "地址卡（~/${HOME_CARD_REL}）指到這裡"; fi
    return 0
  fi
  if [ -n "$curR" ] && is_agent_dir "$curR"; then say "－ 地址卡（~/${HOME_CARD_REL}）指到另一個助理（${cur}），不算失敗"; return 0; fi
  bad "地址卡（~/${HOME_CARD_REL}）指到不在的地方（${cur}）（打一次 /buddyos-upgrade會改指到這裡）"; return 1
}

# ---------------- Desktop 擴充設定（每次 write_home_card 之後跑）----------------
# Claude Desktop 的「BuddyOS 個人助理」擴充（buddyos-mcp）設定存在
#   ~/Library/Application Support/Claude/Claude Extensions Settings/<擴充 id>.json
#   內容像 {"isEnabled":true,"userConfig":{"assistant_dir":"..."}}；Desktop 重開後才讀新值。
# 擴充 id 不寫死（自己裝的是 local.mcpb.buddyos.buddyos-mcp，管理員從組織設定派發時可能不同）：檔名含 buddyos-mcp 的 .json 都算，
# 每個照下面規則處理、各印一行（規則跟 write_home_card 對地址卡的處理一致）：
#   assistant_dir 已經是這個助理 → 不動，印「－ 已經是這個路徑」；
#   沒填、空白、指到不在的地方或不是助理的資料夾 → 改成這個助理；
#   指到另一個還在的助理（一台電腦好幾個助理）→ 不蓋，印「－」；relink 時原本指到舊助理、home 模式（force）→ 改指到這個助理。
#   只改 userConfig.assistant_dir，其他 key 原樣；用 python3 讀寫 JSON，寫同資料夾暫存檔（權限照原檔）再 mv 換名。
#   找不到（非 macOS、沒有那個資料夾、沒裝擴充、沒有能用的 python3、JSON 壞掉或不是物件、檔是連結）→ 不建檔不改，印一行「－」，不算失敗。
# 擴充 assistant_dir 不填也會自己讀地址卡；這一步讓舊版擴充、已經填過別的路徑的設定也指對。
DESKTOP_EXT_SETTINGS_REL="Library/Application Support/Claude/Claude Extensions Settings"

TAB="$(printf '\t')"
# write_desktop_ext_config 用的 python（參數：設定檔 暫存檔 助理實體路徑 FROM FORCE 身分牌檔名）。
# 印「SAME|OTHER|SET|FIXED|MOVED|BAD|WFAIL<TAB>原本的值」；SET／FIXED／MOVED 時已寫好暫存檔（權限照原檔、2 格縮排、中文不跳脫、檔尾不加換行，跟 Desktop 寫的一樣）。
# 這段字串裡不能有單引號。
DESKTOP_EXT_PY='
import json, os, sys
f, tmp, R, FROM, FORCE, ENV = sys.argv[1:7]
try:
    with open(f, encoding="utf-8") as fh:
        data = json.load(fh)
except Exception:
    print("BAD\t"); sys.exit(0)
uc = data.get("userConfig") if isinstance(data, dict) else None
if not isinstance(data, dict) or (uc is not None and not isinstance(uc, dict)):
    print("BAD\t"); sys.exit(0)
old = uc.get("assistant_dir", "") if isinstance(uc, dict) else ""
old = old.strip() if isinstance(old, str) else ""
oldR = os.path.realpath(old) if old and os.path.isabs(old) and os.path.isdir(old) else ""
if oldR and oldR == R:
    print("SAME\t" + old); sys.exit(0)
is_agent = bool(oldR) and os.path.isdir(os.path.join(oldR, "000_Agent")) and os.path.isfile(os.path.join(oldR, ENV))
kind = "SET"
if is_agent:
    if FORCE == "force" or (FROM and oldR == FROM):
        kind = "MOVED"
    else:
        print("OTHER\t" + old); sys.exit(0)
elif old:
    kind = "FIXED"
if not isinstance(uc, dict):
    uc = {}
    data["userConfig"] = uc
uc["assistant_dir"] = R
try:
    mode = os.stat(f).st_mode & 0o777
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2, ensure_ascii=False))
    os.chmod(tmp, mode)
except Exception:
    print("WFAIL\t" + old); sys.exit(0)
print(kind + "\t" + old)
'

write_desktop_ext_config() {
  local T="$1" FROM="$2" FORCE="$3" R D py f name out kind old n=0 tmp
  [ "$(uname -s)" = "Darwin" ] || { say "－ 不是 Mac，Claude Desktop 擴充設定這步跳過（擴充不填也會自己讀地址卡）"; return 0; }
  [ -n "$HOME" ] && [ -d "$HOME" ] || { say "－ 找不到家目錄（HOME），Claude Desktop 擴充設定這步跳過"; return 0; }
  R="$(real_dir "$T")"
  [ -n "$R" ] || { say "－ 讀不到助理資料夾的實際位置，Claude Desktop 擴充設定這步跳過"; return 0; }
  D="$HOME/$DESKTOP_EXT_SETTINGS_REL"
  [ -d "$D" ] || { say "－ 沒找到 Claude Desktop 的擴充設定資料夾（沒裝 Desktop 或還沒裝過擴充），這步跳過"; return 0; }
  for f in "$D"/*buddyos-mcp*.json; do
    { [ -e "$f" ] || [ -L "$f" ]; } || continue
    n=$((n + 1)); name="${f##*/}"
    if [ -L "$f" ] || [ ! -f "$f" ]; then say "－ Desktop 擴充設定（${name}）不是一般檔案，沒有動它"; continue; fi
    if [ -z "$py" ] && buddyos_python_detect; then py=buddyos_python_call; fi
    if [ -z "$py" ]; then say "－ 沒有能用的 Python，Desktop 擴充設定（${name}）沒有改；擴充不填也會自己讀地址卡"; continue; fi
    tmp="$D/.${name}.buddyos-new.$$"
    # python 只讀原檔、判斷、要改時寫暫存檔；印一行「狀態<TAB>原本的值」。換名由下面的 mv 做。
    out="$("$py" -c "$DESKTOP_EXT_PY" "$f" "$tmp" "$R" "$FROM" "$FORCE" "$ENV_NAME" 2>/dev/null)"
    kind="${out%%"$TAB"*}"; old="${out#*"$TAB"}"
    case "$kind" in
      SAME)  say "－ Desktop 擴充設定（${name}）已經是這個路徑" ;;
      OTHER) say "－ Desktop 擴充設定（${name}）指到另一個助理（${old}），沒有改它；Claude Desktop 會用那一個" ;;
      SET|FIXED|MOVED)
        if [ -f "$tmp" ] && mv -f "$tmp" "$f" 2>/dev/null; then
          case "$kind" in
            MOVED) ok "Desktop 擴充設定（${name}）原本指到另一個助理（${old}），已指到 ${R}，請完全關掉 Claude Desktop 再打開；那個助理的資料夾沒有動" ;;
            FIXED) ok "Desktop 擴充設定（${name}）原本指到 ${old}（不在了或不是助理），已指到 ${R}，請完全關掉 Claude Desktop 再打開" ;;
            *)     ok "Desktop 擴充設定已指到 ${R}，請完全關掉 Claude Desktop 再打開（${name}）" ;;
          esac
        else
          say "－ Desktop 擴充設定（${name}）換不過去，沒有改（暫存檔 .${name}.buddyos-new.$$ 留在同資料夾，Desktop 不會讀它）；擴充不填也會自己讀地址卡"
        fi ;;
      WFAIL) say "－ Desktop 擴充設定（${name}）寫不進去（暫存檔建不起來），沒有改；擴充不填也會自己讀地址卡" ;;
      BAD) say "－ Desktop 擴充設定（${name}）不是看得懂的 JSON，沒有動它" ;;
      *) say "－ Python 跑不起來，Desktop 擴充設定（${name}）沒有改；擴充不填也會自己讀地址卡" ;;
    esac
  done
  [ "$n" -gt 0 ] || say "－ Claude Desktop 沒裝「BuddyOS 個人助理」擴充（找不到它的設定檔），這步跳過"
  return 0
}

# ---------------- 搬官方影本（do_upgrade 第 1.5 步）----------------
# 舊版，基本規矩（000_Agent/rules/）、remember／lesson／setup（000_Agent/skills/<名>/）是複製進使用者資料夾的；
# 改由 plugin 帶。升級前版本 < 0.6.0（或讀不到版本）時跑一次：
#   - 判斷「使用者改過」靠歷代範本雜湊表 scripts/company-hashes.txt（repo 的 scripts/gen-company-hashes.sh 從 git 歷史產生）：
#     檔的 sha256 跟「裝到資料夾後的相對路徑」一起在表裡 ＝ 某一版的官方影本（沒改過）→ mv -n 搬進
#     000_Agent/.company-copies-<舊版本>-<時間>/（不能用 .upgrade-bak- 開頭：prune_old_backups 會把它送垃圾桶）；
#     不在表裡 ＝ 改過或自己加的 → 不搬不蓋，列名。算不出雜湊（沒有 shasum／sha256sum）或沒有表 → 全部當改過（偏保守）。
#   - skills/<名>/：整個資料夾都是官方影本才整個搬（有一個檔改過就整個不動，免得改過的 SKILL.md 讀不到旁邊的檔）。
#     搬了的話，家目錄指到它的全域捷徑（~/.claude/skills/<名>、~/.agents/skills/<名>，只限 remember、lesson、setup）
#     也 mv -n 進 <影本夾>/global-skills/<.claude/skills 或 .agents/skills>/<名>。其他 skill（init-project、todo…）一律不動。
#   - rules/：一個檔一個檔判斷，全都是官方影本就整個資料夾搬。
#   - AGENTS.md：基本規則段（START～END 含標記）雜湊在表裡 → 整份先 cp -p 進影本夾，第 2 步照常換成縮短版；
#     不在表裡（使用者改過基本規則段）→ 第 2 步不換（AGENTS_KEEP=1），列名。
#   - 6 份 workflow、4 個 / 指令：第 1 步照固定檔換成指路檔（舊的在 .upgrade-bak-*）；這裡再把舊版 cp -p 進影本夾留久一點，
#     雜湊不在表裡的（使用者改過）列名告訴他。
#   結果放在 MIG_* 變數，do_upgrade 最後印 MIGRATE_NOTE=<給使用者看的一行>（auto-upgrade.sh 放進開場訊息）。
#   回傳 0 = 沒有 ✗；1 = 有東西搬不動（印 ✗）。
COMPANY_HASHES="$SCR/company-hashes.txt"
MIGRATE_BEFORE="0.6.0"
MIG_CC=""; MIG_MOVED=0; MIG_LINKS=0; MIG_KEPT=""; MIG_KEPT_N=0; MIG_WF=""; MIG_WF_N=0; AGENTS_KEEP=""; MIG_HASH_OK=""

# ver_lt A B：A 比 B 舊 → 0。只認 數字.數字…；其他（空白、「未知」）→ 當作比較舊（0），讓搬家照跑（搬家只搬認得的官方影本，偏安全）
# 先拿掉「-」後面的尾巴（測試包的 0.9.32-dev → 0.9.32，跟 hooks/auto-upgrade.sh 同一套）：以前測試版每次升級都被當成
#   「讀不到版本」，第 1.5 步搬家照跑、AGENTS.md 基本規則段被判成「使用者改過」而不換，還多印 0.7.0 改名的提醒。
ver_lt() {
  local a="${1%%-*}" b="${2%%-*}" x y
  case "$a" in ''|*[!0-9.]*) return 0 ;; esac
  while [ -n "$a" ] || [ -n "$b" ]; do
    x="${a%%.*}"; y="${b%%.*}"
    [ "$a" = "$x" ] && a="" || a="${a#*.}"
    [ "$b" = "$y" ] && b="" || b="${b#*.}"
    x="${x:-0}"; y="${y:-0}"
    [ "$x" -lt "$y" ] 2>/dev/null && return 0
    [ "$x" -gt "$y" ] 2>/dev/null && return 1
  done
  return 1
}

# sha_stdin：stdin 的 sha256（十六進位）；沒有工具 → 失敗。BUDDYOS_AGENT_NO_SHA=1（測試用）→ 當作沒有工具
sha_stdin() {
  [ "$BUDDYOS_AGENT_NO_SHA" = 1 ] && return 1
  if command -v shasum >/dev/null 2>&1; then shasum -a 256 2>/dev/null | cut -d' ' -f1
  elif command -v sha256sum >/dev/null 2>&1; then sha256sum 2>/dev/null | cut -d' ' -f1
  else return 1; fi
}
# in_company_table <檔> <相對路徑>：這個檔是某一版官方範本 → 0
in_company_table() {
  local h
  [ -n "$MIG_HASH_OK" ] || return 1
  h="$(sha_stdin < "$1")" || return 1
  [ ${#h} -eq 64 ] || return 1
  LC_ALL=C grep -q -x -F "$h  $2" "$COMPANY_HASHES" 2>/dev/null
}
# AGENTS.md 基本規則段（START 那行到 END 那行，含標記）；scripts/gen-company-hashes.sh 用同一段 awk
agents_company_block() {
  LC_ALL=C awk -v ms="$MARK_START" -v me="$MARK_END" '
    index($0, ms) == 1 { inb = 1 }
    inb { print }
    inb && index($0, me) == 1 { exit }' "$1"
}

# join_names <最多幾個>：stdin 一行一個（空行略過）→ 用「、」串成一行（tr 不能換多位元組字，所以用 awk）
join_names() { LC_ALL=C awk -v max="$1" 'NF && n < max { if (n++) printf "、"; printf "%s", $0 }'; }
mig_kept() { MIG_KEPT_N=$((MIG_KEPT_N + 1)); MIG_KEPT="$MIG_KEPT
$1"; }
mig_cc() {   # 影本夾：第一次要用時才建
  [ -n "$MIG_CC" ] && return 0
  MIG_CC="$1/000_Agent/.company-copies-$2-$3"
  mkdir -p "$MIG_CC" 2>/dev/null || { bad "建不了官方影本資料夾 ${MIG_CC}，官方影本沒搬"; MIG_CC=""; return 1; }
  return 0
}
# mv_checked <來源> <目的地>：mv -n，搬完核對來源不在、目的地在
mv_checked() {
  mkdir -p "$(dirname "$2")" 2>/dev/null || return 1
  mv -n "$1" "$2" 2>/dev/null || return 1
  { [ ! -e "$1" ] && [ ! -L "$1" ]; } || return 1
  [ -e "$2" ] || [ -L "$2" ]
}

# company_hash_init：看雜湊表和算雜湊的工具能不能用，設 MIG_HASH_OK（不能用 → 印「－」，之後全部當改過）。
#   migrate_company_copies 和 relink（retire_old_company_links）共用。
company_hash_init() {
  MIG_HASH_OK=""
  if [ ! -f "$COMPANY_HASHES" ]; then
    say "－ 找不到歷代範本雜湊表（scripts/company-hashes.txt），官方影本先不搬，都當成你改過的留著"
  elif ! printf 'x' | sha_stdin >/dev/null 2>&1 || [ -z "$(printf 'x' | sha_stdin 2>/dev/null)" ]; then
    say "－ 這台電腦沒有算雜湊的工具（shasum／sha256sum），官方影本先不搬，都當成你改過的留著"
  else
    MIG_HASH_OK=1
  fi
}

# company_skill_state <助理資料夾> <名>：看 <助理>/000_Agent/skills/<名>/ 整個資料夾是不是某一版的官方影本（沒改過）。
#   0 = 每個檔都在雜湊表裡（SKC_N = 檔數）；1 = 有改過的（SKC_KEPT = 改過的相對路徑，一行一個）；
#   2 = 沒有這個資料夾、或裡面沒有檔（什麼都不用做）。是捷徑或不是資料夾 → 1。
#   要先跑過 company_hash_init（MIG_HASH_OK 空 → 一律當改過）。migrate_company_copies 和 relink 共用同一套判斷。
company_skill_state() {
  local D="$1/000_Agent/skills/$2" name="$2" f rel all=1
  SKC_KEPT=""; SKC_N=0
  [ -e "$D" ] || [ -L "$D" ] || return 2
  if [ -L "$D" ] || [ ! -d "$D" ]; then SKC_KEPT="000_Agent/skills/${name}（是捷徑或不是資料夾）"; return 1; fi
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    is_ignored "${f##*/}" && continue
    SKC_N=$((SKC_N + 1))
    rel="000_Agent/skills/$name/${f#$D/}"
    if [ -L "$f" ] || ! in_company_table "$f" "$rel"; then all=0; SKC_KEPT="$SKC_KEPT
$rel"; fi
  done <<EOF
$(find "$D" \( -type f -o -type l \) -print 2>/dev/null)
EOF
  [ "$SKC_N" -gt 0 ] || return 2
  [ "$all" = 1 ] && return 0
  return 1
}

migrate_company_copies() {
  local T="$1" BAK="$2" OLDV="$3" TS="$4" vtag name D f rel n fail=0 D2 L want links rd wf all n_files k
  vtag="$(printf '%s' "$OLDV" | LC_ALL=C tr -cd 'A-Za-z0-9._-')"; [ -n "$vtag" ] || vtag="old"
  company_hash_init

  # (a) remember、lesson、setup：整個資料夾都是官方影本才搬，連同指到它的全域捷徑
  for name in setup remember lesson; do
    D="$T/000_Agent/skills/$name"
    company_skill_state "$T" "$name"
    case $? in
      2) continue ;;
      1) while IFS= read -r k; do [ -n "$k" ] && mig_kept "$k"; done <<EOF
$SKC_KEPT
EOF
         continue ;;
    esac
    n_files="$SKC_N"
    # 搬之前先看哪幾條全域捷徑指到它（搬了之後就比不到了）
    want="$(real_dir "$D")"; links=""
    for D2 in $GLOBAL_SKILL_DIRS; do
      L="$HOME/$D2/$name"
      { [ -L "$L" ] || [ -n "$IS_WIN" ]; } || continue
      [ "$(link_state "$L" "$want")" = "ok" ] && links="$links $D2"
    done
    mig_cc "$T" "$vtag" "$TS" || { fail=1; break; }
    if mv_checked "$D" "$MIG_CC/000_Agent/skills/$name"; then
      MIG_MOVED=$((MIG_MOVED + n_files))
      for D2 in $links; do
        L="$HOME/$D2/$name"
        if mv_checked "$L" "$MIG_CC/global-skills/$D2/$name"; then MIG_LINKS=$((MIG_LINKS + 1))
        else bad "~/$D2/${name}（指到舊的 ${name}）搬不進影本夾，沒有動它"; fail=1; fi
      done
    else
      bad "000_Agent/skills/$name 搬不進影本夾，沒有動它"; fail=1
    fi
  done

  # (b) rules/：一個檔一個檔判斷；全都是官方影本就整個資料夾搬
  D="$T/000_Agent/rules"
  if [ -L "$D" ]; then
    mig_kept "000_Agent/rules（是捷徑）"
  elif [ -d "$D" ]; then
    all=1; n_files=0; rd=""
    while IFS= read -r f; do
      [ -n "$f" ] || continue
      is_ignored "${f##*/}" && continue
      n_files=$((n_files + 1))
      rel="000_Agent/rules/${f#$D/}"
      if [ ! -L "$f" ] && in_company_table "$f" "$rel"; then rd="$rd
$f"
      else all=0; mig_kept "$rel"; fi
    done <<EOF
$(find "$D" \( -type f -o -type l \) -print 2>/dev/null)
EOF
    if [ "$n_files" -gt 0 ] && [ "$all" = 1 ]; then
      if mig_cc "$T" "$vtag" "$TS" && mv_checked "$D" "$MIG_CC/000_Agent/rules"; then MIG_MOVED=$((MIG_MOVED + n_files))
      else bad "000_Agent/rules 搬不進影本夾，沒有動它"; fail=1; fi
    elif [ -n "$rd" ]; then
      while IFS= read -r f; do
        [ -n "$f" ] || continue
        if mig_cc "$T" "$vtag" "$TS" && mv_checked "$f" "$MIG_CC/000_Agent/rules/${f#$D/}"; then MIG_MOVED=$((MIG_MOVED + 1))
        else bad "000_Agent/rules/${f#$D/} 搬不進影本夾，沒有動它"; fail=1; fi
      done <<EOF
$rd
EOF
    fi
  fi

  # (c) AGENTS.md 基本規則段：沒改過 → 整份留一份影本，第 2 步照常換；改過 → 第 2 步不換
  AGENTS_KEEP=""
  if [ -f "$T/AGENTS.md" ]; then
    local h
    h=""
    [ -n "$MIG_HASH_OK" ] && h="$(agents_company_block "$T/AGENTS.md" | sha_stdin)"
    if [ "$(agents_company_block "$T/AGENTS.md")" = "$(agents_company_block "$SRC/AGENTS.md")" ]; then
      :   # 已經是這一版的縮短版（例如上次搬到一半、這次重試）→ 不用動
    elif [ ${#h} -eq 64 ] && LC_ALL=C grep -q -x -F "$h  AGENTS.md#company" "$COMPANY_HASHES" 2>/dev/null; then
      if mig_cc "$T" "$vtag" "$TS" && cp -p "$T/AGENTS.md" "$MIG_CC/AGENTS.md" 2>/dev/null; then :
      else bad "規則檔留影本失敗（第 2 步一樣會先備份進 .upgrade-bak）"; fi
    else
      AGENTS_KEEP=1; mig_kept "AGENTS.md 的基本規則段"
    fi
  fi

  # (d) 6 份 workflow、4 個 / 指令：舊版（第 1 步備份在 .upgrade-bak 的）cp -p 一份進影本夾；改過的列名
  for wf in 000_Agent/workflows/wrapup.md 000_Agent/workflows/journal.md 000_Agent/workflows/morning.md \
            000_Agent/workflows/weekly-review.md 000_Agent/workflows/daily-log.md 000_Agent/workflows/schedules.md \
            .claude/commands/wrapup.md .claude/commands/journal.md .claude/commands/morning.md .claude/commands/weekly-review.md; do
    [ -f "$BAK/$wf" ] || continue
    if mig_cc "$T" "$vtag" "$TS" && mkdir -p "$(dirname "$MIG_CC/$wf")" 2>/dev/null && cp -p "$BAK/$wf" "$MIG_CC/$wf" 2>/dev/null; then :
    else say "－ ${wf} 的舊版沒放進影本夾（.upgrade-bak 裡還有一份）"; fi
    in_company_table "$BAK/$wf" "$wf" || { MIG_WF_N=$((MIG_WF_N + 1)); MIG_WF="$MIG_WF
$wf"; }
  done

  # 給人看的摘要
  local ccrel="" names
  [ -n "$MIG_CC" ] && ccrel="000_Agent/${MIG_CC##*/}/"
  if [ "$MIG_MOVED" -gt 0 ]; then
    ok "基本規矩搬進 plugin 了：沒改過的官方影本 $MIG_MOVED 個檔搬進 ${ccrel}（全域捷徑 $MIG_LINKS 條一起搬）"
  elif [ -n "$ccrel" ]; then
    ok "基本規矩搬進 plugin 了：舊版留了一份在 ${ccrel}"
  fi
  if [ "$MIG_KEPT_N" -gt 0 ]; then
    names="$(printf '%s\n' "$MIG_KEPT" | join_names 8)"
    [ "$MIG_KEPT_N" -gt 8 ] && names="$names 等"
    say "－ 你改過（或自己加）的官方檔 $MIG_KEPT_N 個沒動：${names}（會跟 plugin 內建的並存，助理照你改過的那份）"
  fi
  if [ "$MIG_WF_N" -gt 0 ]; then
    names="$(printf '%s\n' "$MIG_WF" | join_names 20)"
    say "－ 流程換成指路檔了；其中你改過的 $MIG_WF_N 個（${names}）舊版留在 ${ccrel}"
  fi
  return $fail
}

# 給 auto-upgrade.sh 的一行（do_upgrade 最後印）；沒搬也沒改過的就不印
migrate_note() {
  local ccrel="" s="" names
  [ -n "$MIG_CC" ] && ccrel="000_Agent/${MIG_CC##*/}/"
  if [ -n "$ccrel" ]; then s="基本規矩搬進 plugin 了，舊的放在 ${ccrel}"; fi
  if [ "$MIG_KEPT_N" -gt 0 ]; then
    names="$(printf '%s\n' "$MIG_KEPT" | join_names 8)"
    [ "$MIG_KEPT_N" -gt 8 ] && names="$names 等"
    [ -n "$s" ] && s="${s}；" || s="基本規矩搬進 plugin 了；"
    s="${s}你改過的 ${MIG_KEPT_N} 個檔（${names}）沒動"
  fi
  if [ "$MIG_WF_N" -gt 0 ]; then
    names="$(printf '%s\n' "$MIG_WF" | join_names 20)"
    s="${s}；流程換成新版，你改過的 ${MIG_WF_N} 個（${names}）舊版在 ${ccrel}"
  fi
  [ -n "$s" ] && printf 'MIGRATE_NOTE=%s。\n' "$s"
  return 0
}

# ---------------- 升級後要助理帶著做的事（FOLLOWUP_NOTE）----------------
# 只數、不改：舊格式待辦、沒資料卡的記錄、working-style.md 是不是內建舊預設沒改過。auto-upgrade.sh 把這行轉給使用者，
# /buddyos-upgrade 照 checklist 第 8～10 項帶著做（舊待辦先預覽、說好才轉；資料卡先算件數、說好才補；working-style 沒改過才問要不要換新）。
# 印「WORKING_STYLE=old-default|changed|missing」「OLD_TODO_N=<件數>」「NO_CARD_N=<份數>」各一行給 skill 看，再印一行 FOLLOWUP_NOTE=…（都沒有就不印 FOLLOWUP_NOTE）。
# 也印「REF_LIST=ok|missing」（000_Agent/memory/參考資料清單.md 在不在）、「REF_INDEX_N=<行數>」（MEMORY.md 裡指到 200_Reference/ 的行），給第 13 項用。
# 也印「OLD_ASK_N=<條數>」（舊整理報告裡還沒答的「要問主人的」，見 count_old_ask），給第 15 項用。
# 也印「HOMEWORK=ok|partial|missing|unusable|none（範本沒有這份）」「HOMEWORK_MISSING=<缺的條號，逗號隔開；沒缺是空的>」
#   「HOMEWORK_REASON=<unusable 的原因：link|not-file|hardlink|large|outside；其他是空的>」（homework_status），給第 21 項用：
#   檔在但擴充基於安全不會用（連結、硬連結、超過 4096 bytes、實際位置在助理資料夾外）→ unusable，不比內容、不判已有、不自動修；
#   範本每一條（- 開頭的行）在使用者的 homework.md 裡有一模一樣的一行才算有；只有「主人」換成使用者的稱呼（例：「要小明定做法的」）也算有
#   （homework_line_has：「主人」那幾格各換 1～60 bytes、不含「，。；、」的字，其他字一個不差）；字不一樣但意思一樣的由助理讀檔判斷，這裡只比字。
# working-style.md 歷來的內建預設（sha256）：的三版。使用者改過任何一個字就不算。
WORKING_STYLE_OLD_SHA="dc0b0677e4429318ffcc7286490aa03b0c75a9c69eb6571a900f1fcbc1d88e67 610c7c1a172f39527e00500a6af8041215d61bdea8f425bc032e1c5ccfd74159 521500a61d3bcdb138c4c883ea370827d72e7db748c652036683f0603de2b024"
# homework_line_has <範本那一行> <使用者的檔>：使用者的檔裡有一模一樣的一行，或只有「主人」換成別的稱呼的一行 → 0；沒有 → 1。
#   換掉的稱呼：1～60 bytes（中文約 20 字）、前後空白可有可無、不含「，」「。」「；」「、」（免得一格吞掉整段）；其他字要一個不差。CRLF 照樣比。
#   #77 審查：稱呼那格也不能有「<!--」「-->」、控制字元（C0、DEL、C1）、只有空白（半形、全形、其他 Unicode 空白如 U+00A0、U+2003；#79）→ 不確定就不算有（回 partial 由助理讀檔判斷）。
#   跟擴充讀個人做法檔的方式對齊（擴充的 readPersonal、cleanBody）：先拿掉 <!-- … --> 註解（擴充看不到註解裡的字）、
#   行尾空白不算，再逐行比。
homework_line_has() {
  LC_ALL=C awk -v t="$1" '
    function gap_ok(g,   h, i, c, c2, w) {
      if (length(g) < 1 || length(g) > 60) return 0
      if (index(g, "，") || index(g, "。") || index(g, "；") || index(g, "、")) return 0
      if (index(g, "<!--") || index(g, "-->")) return 0
      for (i = 1; i <= length(g); i++) {
        c = substr(g, i, 1)
        if (c < " " || c == DEL) return 0
        if (c == C2) { c2 = substr(g, i + 1, 1); if (c2 >= C1LO && c2 <= C1HI) return 0 }
      }
      h = g; gsub(/ /, "", h)
      for (w = 1; w <= NWS; w++) while ((i = index(h, WS[w])) > 0) h = substr(h, 1, i - 1) substr(h, i + length(WS[w]))
      return h != ""
    }
    function line_ok(s,   pos, ok, k, rest, j, g) {
      if (s == t) return 1
      if (n < 2 || index(s, p[1]) != 1) return 0
      pos = length(p[1]) + 1
      for (k = 2; k <= n; k++) {
        rest = substr(s, pos)
        if (k == n) {
          if (length(rest) <= length(p[k]) || substr(rest, length(rest) - length(p[k]) + 1) != p[k]) return 0
          g = substr(rest, 1, length(rest) - length(p[k]))
        } else {
          j = (p[k] == "") ? 0 : index(substr(rest, 2), p[k])
          if (j < 1) return 0
          g = substr(rest, 1, j); pos += j + length(p[k])
        }
        if (!gap_ok(g)) return 0
      }
      return 1
    }
    BEGIN {
      n = split(t, p, "主人")
      DEL = sprintf("%c", 127); C2 = sprintf("%c", 194); C1LO = sprintf("%c", 128); C1HI = sprintf("%c", 159)
      # #79 第 1 輪 P2-1：Unicode 空白（UTF-8 位元組）：U+00A0、U+1680、U+180E、U+2000～U+200B、U+2028、U+2029、U+202F、U+205F、U+3000、U+FEFF；
      # 稱呼那格拿掉半形空白和這些之後是空的 → 不算有
      NWS = 0
      WS[++NWS] = sprintf("%c%c", 194, 160); WS[++NWS] = sprintf("%c%c%c", 225, 154, 128); WS[++NWS] = sprintf("%c%c%c", 225, 160, 142)
      for (i = 128; i <= 139; i++) WS[++NWS] = sprintf("%c%c%c", 226, 128, i)
      WS[++NWS] = sprintf("%c%c%c", 226, 128, 168); WS[++NWS] = sprintf("%c%c%c", 226, 128, 169); WS[++NWS] = sprintf("%c%c%c", 226, 128, 175)
      WS[++NWS] = sprintf("%c%c%c", 226, 129, 159); WS[++NWS] = sprintf("%c%c%c", 227, 128, 128); WS[++NWS] = sprintf("%c%c%c", 239, 187, 191)
    }
    { buf = buf $0 "\n" }
    END {
      while ((a = index(buf, "<!--")) > 0) {
        rest = substr(buf, a + 4); b = index(rest, "-->")
        if (b == 0) break
        buf = substr(buf, 1, a - 1) substr(rest, b + 3)
      }
      m = split(buf, L, "\n")
      for (x = 1; x <= m; x++) {
        # #79 第 1 輪 P2-1：只去行尾的 CR（CRLF）；稱呼裡夾的 CR 留著，交給 gap_ok 當控制字元擋下（回 partial）
        s = L[x]; sub(/\r$/, "", s); sub(/[ \t]+$/, "", s)
        if (line_ok(s)) exit 0
      }
      exit 1
    }' "$2" 2>/dev/null
}

# homework_usable <檔>：擴充會不會採用這份做法檔（對齊擴充的 readPersonal）。會 → 0；
#   不會 → 1，HW_REASON 設原因：link（是符號連結）、not-file（不是一般檔）、hardlink（有別的硬連結）、
#   large（超過 4096 bytes）、outside（實際位置在助理資料夾外面，例如中間的資料夾連到外面）。只讀不改。
homework_usable() {
  local f="$1" home="$2" n rd rh
  HW_REASON=""
  if [ -L "$f" ]; then HW_REASON="link"; return 1; fi
  if [ ! -f "$f" ]; then HW_REASON="not-file"; return 1; fi
  if [ -n "$(find "$f" -prune -links +1 -print 2>/dev/null)" ]; then HW_REASON="hardlink"; return 1; fi
  n="$(wc -c < "$f" 2>/dev/null | tr -d ' \t\r\n')"
  case "$n" in ''|*[!0-9]*) HW_REASON="not-file"; return 1 ;; esac
  if [ "$n" -gt 4096 ]; then HW_REASON="large"; return 1; fi
  rd="$(cd -P "$(dirname "$f")" 2>/dev/null && pwd -P)"; rh="$(cd -P "$home" 2>/dev/null && pwd -P)"
  case "$rd/" in
    "$rh"/*) [ -n "$rh" ] && return 0 ;;
  esac
  HW_REASON="outside"; return 1
}

# homework_status <助理資料夾>：設 HW_STATE（ok／partial／missing／unusable／none）、HW_MISSING（範本缺的條號，1 起算，逗號隔開）、
#   HW_REASON（unusable 的原因，見 homework_usable）。unusable＝檔在，但擴充基於安全不會用它：不比內容、不判已有、不自動修。只讀不改。
homework_status() {
  local i=0 line
  HW_STATE="missing"; HW_MISSING=""; HW_REASON=""
  [ -f "$SRC/$HOMEWORK" ] || { HW_STATE="none"; return 0; } # 範本沒有 → 不適用
  [ -e "$1/$HOMEWORK" ] || [ -L "$1/$HOMEWORK" ] || return 0
  homework_usable "$1/$HOMEWORK" "$1" || { HW_STATE="unusable"; return 0; }
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    case "$line" in "- "*) ;; *) continue ;; esac
    i=$((i + 1))
    homework_line_has "$line" "$1/$HOMEWORK" || HW_MISSING="${HW_MISSING:+$HW_MISSING,}$i"
  done < "$SRC/$HOMEWORK"
  if [ -z "$HW_MISSING" ]; then HW_STATE="ok"; else HW_STATE="partial"; fi
}

# count_old_todos <助理資料夾>：舊格式待辦裡還沒打勾的件數（100_Todo/ 第一層不是日期開頭的 .md、400_Project/<名>/<名>_待辦.md 裡行首的「- [ ]」）
count_old_todos() {
  local T="$1" f b n=0 c
  for f in "$T/100_Todo"/*.md; do
    [ -f "$f" ] || continue
    b="${f##*/}"
    case "$b" in README.md|00_待辦總表.md|todo總表.md|待整理.md|Ask_God.md|*總表*) continue ;; esac
    printf '%s' "$b" | LC_ALL=C grep -q -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{4}-' && continue
    c="$(LC_ALL=C grep -c -E '^[-*] \[ \] ' "$f" 2>/dev/null)"; n=$((n + ${c:-0}))
  done
  for f in "$T/400_Project"/*/; do
    b="${f%/}"; b="${b##*/}"
    [ -f "$f${b}_待辦.md" ] || continue
    c="$(LC_ALL=C grep -c -E '^[-*] \[ \] ' "$f${b}_待辦.md" 2>/dev/null)"; n=$((n + ${c:-0}))
  done
  printf '%s' "$n"
}
# count_no_card <助理資料夾>：000_Agent/memory/ 第一層（MEMORY.md 以外）和 200_Reference/（不含 archive/、raw/〔原檔轉出來的 md，不用資料卡〕、README.md）的 .md，開頭沒有資料卡（--- 檔頭裡有「類型:」或「類型：」）的份數
count_no_card() {
  local T="$1" n=0 f
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    if [ "$(head -n 1 "$f" 2>/dev/null | tr -d '\r')" = "---" ] \
       && LC_ALL=C awk 'NR > 1 && /^---/ { exit } NR > 1 && /^類型[:：]/ { found = 1 } END { exit !found }' "$f" 2>/dev/null; then
      continue
    fi
    n=$((n + 1))
  done <<EOF2
$( { find "$T/000_Agent/memory" -maxdepth 1 -type f -name '*.md' ! -name MEMORY.md 2>/dev/null
     find "$T/200_Reference" -type f -name '*.md' ! -name README.md ! -path '*/archive/*' ! -path '*/raw/*' 2>/dev/null; } )
EOF2
  printf '%s' "$n"
}
# count_old_ask <助理資料夾>：舊報告裡還沒答的「要問主人的」條數（改進 Ask_God）。
#   只看 000_Agent/memory/tidy/ 和 999_wiki/reports/ 各自檔名最新的一份（以前開場 hook、每週回顧也只帶最新一份）；
#   「## 要問主人的」段裡「數字. 」開頭的條目，底下「- 主人：」後面沒字的算沒答。
count_old_ask() {
  local T="$1" d f last n=0 c
  for d in "$T/000_Agent/memory/tidy" "$T/999_wiki/reports"; do
    last=""
    for f in "$d"/[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*.md; do [ -f "$f" ] && last="$f"; done
    [ -n "$last" ] || continue
    c="$(tr -d '\r' < "$last" | awk '
      /^## / { if (insec) { if (item && !ans) n++; item=0; insec=0 }
               if ($0 ~ /^## 要問主人的[[:space:]]*$/) insec=1; next }
      /^# / { if (insec) { if (item && !ans) n++; item=0; insec=0 }; next }
      insec && /^[0-9]+\. / { if (item && !ans) n++; item=1; ans=0; next }
      insec && item && /^[[:space:]]*- 主人(：|:)/ { v=$0; sub(/^[[:space:]]*- 主人(：|:)/, "", v); gsub(/[[:space:]]/, "", v); if (v != "") ans=1 }
      END { if (insec && item && !ans) n++; print n+0 }' 2>/dev/null)"
    n=$((n + ${c:-0}))
  done
  printf '%s' "$n"
}
# count_ref_index <助理資料夾>：MEMORY.md 裡指到 200_Reference/ 的行數（「- 」開頭、含「200_Reference/」；指到參考資料清單那行不算）
count_ref_index() {
  local c
  c="$(LC_ALL=C grep -E '^[[:space:]]*[-*] ' "$1/000_Agent/memory/MEMORY.md" 2>/dev/null | LC_ALL=C grep -F '200_Reference/' | LC_ALL=C grep -v -F '參考資料清單' | LC_ALL=C grep -c .)"
  printf '%s' "${c:-0}"
}
followup_note() {
  local T="$1" ws="missing" sha nt nc rl="missing" ri na s=""
  if [ -f "$T/$WORKING_STYLE" ]; then
    sha="$(sha_stdin < "$T/$WORKING_STYLE" 2>/dev/null)"
    ws="changed"
    case " $WORKING_STYLE_OLD_SHA " in *" $sha "*) [ -n "$sha" ] && ws="old-default" ;; esac
    cmp -s "$T/$WORKING_STYLE" "$SRC/$WORKING_STYLE" && ws="current"
  fi
  nt="$(count_old_todos "$T")"; nc="$(count_no_card "$T")"
  [ -f "$T/$REF_LIST" ] && rl="ok"
  homework_status "$T"
  ri="$(count_ref_index "$T")"; na="$(count_old_ask "$T")"
  say "WORKING_STYLE=$ws"; say "OLD_TODO_N=$nt"; say "NO_CARD_N=$nc"; say "REF_LIST=$rl"; say "REF_INDEX_N=$ri"; say "OLD_ASK_N=$na"; say "HOMEWORK=$HW_STATE"; say "HOMEWORK_MISSING=$HW_MISSING"; say "HOMEWORK_REASON=$HW_REASON"
  [ "$nt" -gt 0 ] && s="${s}還有 ${nt} 件舊格式待辦要轉成一件一個檔；"
  [ "$nc" -gt 0 ] && s="${s}${nc} 份記憶、參考還沒有資料卡；"
  [ "$ws" = "old-default" ] && s="${s}怎麼跟你合作的預設寫法有新版（改成先討論再動手）；"
  [ "$rl" = "missing" ] && s="${s}參考資料（200_Reference）要改列在另一份清單、記憶索引只留一行指過去；"
  [ "$na" -gt 0 ] && s="${s}舊的整理報告裡有 ${na} 條要問你的還沒答，要不要搬進 Ask_God（要你回答的問題改放一個地方）；"
  [ -n "$s" ] && printf 'FOLLOWUP_NOTE=這版（待辦一件一個檔、記錄資料卡、記憶整理和 wiki 整理）要你點頭的事：%s打 /buddyos-upgrade 我一步一步帶你做。\n' "$s"
  return 0
}

# ---------------- 舊 skill 名字（do_upgrade 第 5.65 步）----------------
# 這個版本是全新安裝，skill 沒有改過名字：這一步保留同樣的呼叫介面（RENAME_FILES、RENAME_N、names 模式），但不比對任何檔，一定找不到。
OLD_SKILL_RE=''   # 這個版本：沒有舊 skill 名字，不比對
RENAME_FILES=""; RENAME_N=0
# 要找的檔（絕對路徑，一行一個）
old_name_candidates() {
  local T="$1" d
  [ -f "$T/AGENTS.md" ] && printf '%s\n' "$T/AGENTS.md"
  for d in 000_Agent/memory 000_Agent/workflows .claude/commands; do
    [ -d "$T/$d" ] && find "$T/$d" -maxdepth 1 -type f -name '*.md' -print 2>/dev/null
  done
  [ -d "$T/000_Agent/skills" ] && find "$T/000_Agent/skills" -type f -name '*.md' -print 2>/dev/null
  return 0
}
scan_old_skill_names() {
  local T="$1" f rel fixed names list
  # 連同整份固定檔清單（各 README 這些，升級會整份換新）一起排除：names 模式在升級前跑時，才不會把舊版的官方 README 算成使用者的檔
  fixed=" 000_Agent/workflows/wrapup.md 000_Agent/workflows/journal.md 000_Agent/workflows/morning.md 000_Agent/workflows/weekly-review.md 000_Agent/workflows/daily-log.md 000_Agent/workflows/schedules.md $(list_commands | tr '\n' ' ') $(list_fixed | tr '\n' ' ') "
  RENAME_FILES=""; RENAME_N=0
  list="$(old_name_candidates "$T")"
  while IFS= read -r f; do
    [ -n "$f" ] && [ -f "$f" ] && [ ! -L "$f" ] || continue
    rel="${f#$T/}"
    case "$fixed" in *" $rel "*) continue ;; esac
    case "$rel" in 000_Agent/skills/setup/*|000_Agent/skills/remember/*|000_Agent/skills/lesson/*) continue ;; esac
    continue   # 這個版本沒有舊 skill 名字，不比對（RENAME_N 一定是 0）
    RENAME_N=$((RENAME_N + 1)); RENAME_FILES="$RENAME_FILES
$rel"
  done <<LIST_END
$list
LIST_END
  if [ "$RENAME_N" -gt 0 ]; then
    names="$(printf '%s\n' "$RENAME_FILES" | join_names 8)"
    [ "$RENAME_N" -gt 8 ] && names="$names 等"
    say "－ 你自己的檔裡有 $RENAME_N 個還寫著舊的 skill 名字：${names}；照舊叫得到（助理會換成新名字叫），想改跟助理說「把舊的 skill 名字換掉」"
  fi
  return 0
}

# 給 auto-upgrade.sh 的改名提示（RENAME_NOTE）：這個版本沒有改過名，一律不印
rename_note() {
  return 0
}

# upgrade 用：助理資料夾裡 0.4.x 的專案層捷徑 .claude/skills、.agents/skills（連結或資料夾）→ 搬進備份資料夾（不刪）
retire_project_skill_links() {
  local T="$1" BAK="$2" D old fail=0
  for D in .claude .agents; do
    old="$T/$D/skills"
    [ -e "$old" ] || [ -L "$old" ] || continue
    if mkdir -p "$BAK/$D" 2>/dev/null && mv "$old" "$BAK/$D/skills" 2>/dev/null; then
      ok "舊版的專案層捷徑 $D/skills 已搬到備份資料夾（改用家目錄的全域捷徑）"
    else
      bad "舊版的專案層捷徑 $D/skills 搬不走（沒有動它）"; fail=1
    fi
  done
  return $fail
}

# 數 settings.json 裡某個陣列（allow / deny）有幾條（一行一條的格式）
count_rules() {
  LC_ALL=C awk -v key="\"$2\"" '
    index($0, key) && index($0, "[") { inarr = 1; next }
    inarr && /^[[:space:]]*\]/ { inarr = 0; next }
    inarr && /^[[:space:]]*"/ { n++ }
    END { print n + 0 }' "$1" 2>/dev/null
}

# settings.json 是不是合法 JSON；印出用了什麼方法
json_ok() {
  local f="$1"
  if command -v node >/dev/null 2>&1; then
    JSON_HOW="用 node 解析"
    node -e 'JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"))' "$f" >/dev/null 2>&1
    return $?
  fi
  if buddyos_python_detect; then
    JSON_HOW="用 Python 解析（${BUDDYOS_PYTHON_CMD[*]}）"
    buddyos_python_call -c 'import json,sys; json.load(open(sys.argv[1],encoding="utf-8"))' "$f" >/dev/null 2>&1
    return $?
  fi
  # 都沒有：最簡單的檢查——第一個字是 {、最後一個字是 }，而且 { } [ ] 成對（字串裡的括號不算）
  JSON_HOW="沒有 node／python3，用簡易檢查（開頭結尾是大括號、括號成對）"
  LC_ALL=C awk '
    { s = s $0 "\n" }
    END {
      n = length(s); instr = 0; esc = 0; b = 0; k = 0; first = ""; last = ""
      for (i = 1; i <= n; i++) {
        c = substr(s, i, 1)
        if (instr) { if (esc) esc = 0; else if (c == "\\") esc = 1; else if (c == "\"") instr = 0; continue }
        if (c == "\"") { instr = 1; continue }
        if (c ~ /[ \t\r\n]/) continue
        if (first == "") first = c; last = c
        if (c == "{") b++; else if (c == "}") b--; else if (c == "[") k++; else if (c == "]") k--
        if (b < 0 || k < 0) exit 1
      }
      exit !(first == "{" && last == "}" && b == 0 && k == 0 && !instr)
    }' "$f"
}

# ---------------- 本機存檔點（git）----------------
GITIGNORE_SRC="$SCR/gitignore"

# 找一個「叫了不會跳安裝視窗」的 git：找到放進 GIT、return 0；找不到 return 1。
# agent-hook.sh 的 git_checkpoint 有一份一樣的（改這裡要一起改那裡）。
# BUDDYOS_AGENT_GIT_CANDIDATES：測試用，蓋掉 Mac 上 Homebrew git 的候選清單（設成空字串 = 當作沒有 Homebrew git）。
find_git() {
  local g c d
  GIT=""
  if [ "$(uname -s 2>/dev/null)" = "Darwin" ]; then
    for c in ${BUDDYOS_AGENT_GIT_CANDIDATES-/opt/homebrew/bin/git /usr/local/bin/git}; do
      if [ -x "$c" ]; then GIT="$c"; return 0; fi
    done
    g="$(command -v git 2>/dev/null)"
    [ -n "$g" ] || return 1
    if [ "$g" = "/usr/bin/git" ]; then
      # 沒裝開發者工具時 /usr/bin/git 只是殼，一叫就跳「安裝開發者工具」視窗 → 先確認裝了
      d="$(xcode-select -p 2>/dev/null)" || return 1
      [ -n "$d" ] && [ -d "$d" ] || return 1
    fi
    GIT="$g"; return 0
  fi
  g="$(command -v git 2>/dev/null)"
  [ -n "$g" ] || return 1
  GIT="$g"; return 0
}

# 不問任何問題、不印東西的 git（在 <資料夾> 裡跑）
gitq() { local d="$1"; shift; GIT_TERMINAL_PROMPT=0 "$GIT" -C "$d" "$@" </dev/null >/dev/null 2>&1; }

# git_save <資料夾> <訊息>：有變更才存。0 = 存了、1 = 沒變更、2 = 沒存成（例如 index.lock 在、git 出錯）
# 這個 repo 沒設身分（使用者自己的 repo）→ 只在這一次用 -c 帶 my-agent，不改它的 config。
# 不簽章、不跑 git 的 commit hook（免得跳密碼視窗或卡住）。
git_save() {
  local T="$1" id=""
  [ -e "$T/.git/index.lock" ] && return 2
  gitq "$T" add -A || return 2
  gitq "$T" diff --cached --quiet && return 1
  gitq "$T" config user.email || id="-c user.name=my-agent -c user.email=my-agent@localhost"
  gitq "$T" -c commit.gpgsign=false $id commit -q --no-verify -m "$2" || return 2
  return 0
}

# 沒有 .gitignore → 照範本放一份；有 → 只補範本有、它沒有的行（不刪、不改原本的行）
ensure_gitignore() {
  local T="$1" line
  [ -f "$GITIGNORE_SRC" ] || return 1
  if [ ! -e "$T/.gitignore" ]; then cp "$GITIGNORE_SRC" "$T/.gitignore" 2>/dev/null; return $?; fi
  [ -f "$T/.gitignore" ] || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in ''|'#'*) continue ;; esac
    LC_ALL=C grep -q -x -F -e "$line" "$T/.gitignore" 2>/dev/null && continue
    # 原本最後一行沒換行 → 先補一個換行再加
    if [ -s "$T/.gitignore" ] && [ -n "$(tail -c 1 "$T/.gitignore")" ]; then printf '\n' >> "$T/.gitignore"; fi
    printf '%s\n' "$line" >> "$T/.gitignore" || return 1
  done < "$GITIGNORE_SRC"
  return 0
}

# git_checkpoint <資料夾> <訊息>：install、upgrade 最後呼叫。沒有 .git 就先 init；git 不能用不算失敗。
git_checkpoint() {
  local T="$1" msg="$2" top
  if ! find_git; then say "－ 這台電腦沒有可以用的 git，略過存檔點，其他功能照常"; return 0; fi
  if [ ! -e "$T/.git" ]; then
    top="$(GIT_TERMINAL_PROMPT=0 "$GIT" -C "$T" rev-parse --show-toplevel </dev/null 2>/dev/null)"
    if [ -n "$top" ]; then
      say "－ 這個資料夾在另一個 git 版本庫（${top}）裡面，略過存檔點，其他功能照常"; return 0
    fi
    if ! gitq "$T" -c init.defaultBranch=main init -q; then
      say "－ 存檔點建不起來（git init 失敗），略過，其他功能照常"; return 0
    fi
    gitq "$T" config user.name my-agent
    gitq "$T" config user.email my-agent@localhost
    ok "本機存檔點建好了（只在這台電腦）"
  fi
  ensure_gitignore "$T" || say "－ 存檔點的排除清單（.gitignore）沒放成，存檔點照常"
  git_save "$T" "$msg"
  case $? in
    0) ok "存了一個存檔點：$msg" ;;
    1) ok "存檔點：沒有新的變更，不用存" ;;
    *) say "－ 這次沒存到存檔點（git 忙或出錯），其他功能照常" ;;
  esac
  return 0
}

# 寄出關卡稽核紀錄裡找這次自我檢查寫的那筆（收尾 PR，Codex #63 P2：自我檢查不只看有沒有擋，還要核對擋下的理由代號）。
#   #66 審查 P2：不再用「總筆數剛好多一筆＋最後一筆」判斷（別的對話同時在寄東西會誤報）；
#   每筆檢查的收件人用一個隨機子網域（c@k<隨機>.example.com，仍是外部），稽核紀錄的收件人只遮帳號、網域照記，
#   所以從整份紀錄（000_Agent/logs/outbound/*.jsonl）找收件人網域是它的那幾筆。
#   og_audit_find <助理資料夾> <隨機網域> → 印一行「筆數<TAB>client<TAB>tool<TAB>decision<TAB>reason」（筆數不是 1 時後面空白）。
og_audit_find() {
  buddyos_python_call -c 'import glob, json, os, sys
want = "***@" + sys.argv[2]
hits = []
for p in sorted(glob.glob(os.path.join(sys.argv[1], "000_Agent", "logs", "outbound", "*.jsonl"))):
    try:
        with open(p, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict) and isinstance(r.get("recipients"), list) and any(isinstance(x, str) and x.endswith(want) for x in r["recipients"]):
                    hits.append(r)
    except (OSError, ValueError):
        pass
r = hits[0] if len(hits) == 1 else {}
print("\t".join([str(len(hits))] + [str(r.get(k, "")) for k in ("client", "tool", "decision", "reason")]))' "$1" "$2" </dev/null 2>/dev/null
}

# 一個隨機子網域 k<12 個十六進位字>.example.com：每筆自我檢查用不同的，稽核紀錄裡才找得到「就是這筆」。
#   #66 審查：Windows 的 Python print 換行是 \r\n，$(...) 只吃掉 \n、留下 \r（網域變成 k…\r.example.com，稽核紀錄找不到）。
#   改用 sys.stdout.write 不帶換行，讀進來後再核格式：剛好 12 個小寫十六進位字，不對就不印、結束碼 1。
og_mark() {
  local h
  h="$(buddyos_python_call -c 'import secrets, sys; sys.stdout.write(secrets.token_hex(6))' </dev/null 2>/dev/null)" || return 1
  case "$h" in ''|*[!0123456789abcdef]*) return 1 ;; esac
  [ "${#h}" -eq 12 ] || return 1
  printf 'k%s.example.com' "$h"
}

# chk_tmp_traps：自我檢查用假對話紀錄的暫存檔清理（#66 審查）。在 $(...) 子 shell 裡先叫它、再 mktemp 並把路徑放進 CHK_TMP：
#   子 shell 正常結束、被 Ctrl+C（INT）、TERM、HUP 中斷都會把 CHK_TMP 清掉（是一般檔、不是連結才清）。
#   子 shell 裡建不了暫存檔就 exit 199；呼叫端用「if out="$(…)"; then rc=0; else rc=$?; fi」接結束碼（有 set -e 也不會被吃掉）。
chk_tmp_traps() {
  trap '[ -n "$CHK_TMP" ] && [ -f "$CHK_TMP" ] && [ ! -L "$CHK_TMP" ] && rm -f "$CHK_TMP"' EXIT
  trap 'exit 130' INT; trap 'exit 143' TERM; trap 'exit 129' HUP
}

# feed_path <路徑>：放進 JSON 的暫存檔路徑。Windows（Git Bash／MSYS2／Cygwin）的 /tmp/… 只有 bash 認得，
#   Windows 原生的 Python 讀不到（假對話紀錄會變成「判斷不出有沒有人在看」）→ 換成 C:/… 寫法；
#   JSON 裡的字不會像命令列參數那樣自動轉換，所以要自己轉。Mac／Linux 沒有 cygpath，原樣不動。
feed_path() {
  local m
  if command -v cygpath >/dev/null 2>&1; then
    m="$(cygpath -m "$1" 2>/dev/null)"
    if [ -n "$m" ]; then printf '%s' "$m"; return 0; fi
  fi
  card_path "$1"
}

# do_check 三個自我檢查的餵法（$1＝假對話紀錄暫存檔；用到 do_check 的 T、OG、HK、og_m）。
og_codex_feed() {
  printf '{"tool_name":"mcp__codex_apps__gmail__send_email","transcript_path":"%s","tool_input":{"to":"c@%s","subject":"check","payload":{"mime_type":"text/plain","body":{"content":"check"}}}}' "$(feed_path "$1")" "$og_m" \
    | bash "$OG" codex 2>&1 >/dev/null
}
# og_codex_try <user|automation>：建假對話紀錄（暫存檔）餵一次 Codex 版關卡。在 $(...) 子 shell 裡叫（暫存檔靠子 shell 的 trap 清）；
#   印關卡的 stderr、結束碼照關卡的；建不了暫存檔 → 199。
og_codex_try() {
  local og_tp
  CHK_TMP=""; chk_tmp_traps
  og_tp="$(mktemp "${TMPDIR:-/tmp}/buddyos-og-check.XXXXXXXX" 2>/dev/null)" && CHK_TMP="$og_tp" && [ -f "$og_tp" ] && [ ! -L "$og_tp" ] \
    && printf '{"type":"session_meta","payload":{"id":"install-check","thread_source":"%s"}}\n' "$1" >> "$og_tp" 2>/dev/null || exit 199
  og_codex_feed "$og_tp"
}
ctx_claude_feed() {
  printf '{"session_id":"install-check-%s","transcript_path":"%s","prompt":"hi"}' "$$" "$1" \
    | BUDDYOS_AGENT_CTX_ONLY=1 CLAUDE_PROJECT_DIR="$T" CLAUDE_CONTEXT_WINDOW=1000000 CLAUDE_HANDOFF_SOFT=40 CLAUDE_HANDOFF_HARD=70 bash "$HK" prompt 2>&1
}
ctx_codex_feed() {
  printf '{"session_id":"install-check-codex-%s","transcript_path":"%s","prompt":"hi","model":"gpt-5","cwd":"%s"}' "$$" "$1" "$T" \
    | BUDDYOS_AGENT_CTX_ONLY=1 CLAUDE_PROJECT_DIR="$T" CODEX_HANDOFF_SOFT=40 CODEX_HANDOFF_HARD=70 bash "$HK" prompt codex 2>&1
}

# 這次檢查寫的那筆在不在、是不是預期的：og_audit_is <隨機網域> <client> <tool> <decision> <理由代號（可用 | 分開多個）>
og_audit_is() {
  local want="$2|$3|$4" codes="$5" line n c t d r
  case "$1" in k????????????.example.com) ;; *) return 1 ;; esac
  case "${1#k}" in *[!0123456789abcdef]*.example.com) return 1 ;; esac
  line="$(og_audit_find "$T" "$1")"; line="${line%$'\r'}"
  IFS=$'\t' read -r n c t d r <<EOF
$line
EOF
  [ "$n" = "1" ] || return 1
  [ "$c|$t|$d" = "$want" ] || return 1
  case "|$codes|" in *"|$r|"*) [ -n "$r" ] ;; *) return 1 ;; esac
}

# ---------------- check ----------------
do_check() {
  require_python || return 1
  local T="$1" fail=0 rel out n1 n2 s e
  say "== 檢查助理資料夾：$T"
  if [ ! -d "$T" ]; then bad "資料夾不存在"; say "RESULT: FAIL"; return 1; fi
  if [ ! -d "$SRC" ] || [ ! -f "$SCR/settings.json" ]; then bad "找不到範本（${SRC_DIR}）"; say "RESULT: FAIL"; return 1; fi

  local missing=""
  for rel in $REQUIRED_LIST; do
    [ -f "$T/$rel" ] || missing="$missing $rel"
  done
  if [ -z "$missing" ]; then ok "必要的檔都在"; else bad "少了這些檔：$missing"; fail=1; fi

  if [ -f "$T/.claude/settings.json" ]; then
    if json_ok "$T/.claude/settings.json"; then ok "設定檔格式正確（${JSON_HOW}）"
    else bad "設定檔格式壞了（${JSON_HOW}）"; fail=1; fi

    n1="$(count_rules "$T/.claude/settings.json" deny)"; n2="$(count_rules "$SCR/settings.json" deny)"
    if [ "$n1" = "$n2" ] && [ "$n1" -gt 0 ]; then ok "封鎖清單（deny）$n1 條，跟範本一樣"
    else bad "封鎖清單（deny）$n1 條，範本是 $n2 條"; fail=1; fi

    n1="$(count_rules "$T/.claude/settings.json" allow)"; n2="$(count_rules "$SCR/settings.json" allow)"
    if [ "$n1" = "$n2" ] && [ "$n1" -gt 0 ]; then ok "允許清單（allow）$n1 條，跟範本一樣"
    else bad "允許清單（allow）$n1 條，範本是 $n2 條"; fail=1; fi
  else
    bad "沒有設定檔，無法檢查格式與封鎖清單"; fail=1
  fi

  local HK="$T/000_Agent/scripts/hooks/agent-hook.sh"
  if [ -r "$HK" ]; then
    # start 分支只送提醒（回顧、排程、索引變長）：沒有提醒時什麼都不印也算正常；要 exit 0，有印就要是 SessionStart 的 JSON
    out="$(echo '{}' | BUDDYOS_AGENT_CTX_ONLY=1 CLAUDE_PROJECT_DIR="$T" bash "$HK" start 2>&1)"; rc=$?
    if [ "$rc" -eq 0 ] && { [ -z "$out" ] || case "$out" in '{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "'*) true ;; *) false ;; esac; }; then
      ok "自動記錄的程式在、開場提醒能跑（存檔點的部分不實際跑，免得多一個存檔點）"
    else
      bad "開場提醒的程式跑不出結果：$(printf '%s' "$out" | head -c 200)"; fail=1
    fi
  else
    bad "自動記錄的程式（開場提醒、存檔點）不在或讀不到"; fail=1
  fi
  # end 分支在同一支檔裡：檔在、可讀就好，檢查時不跑 end（免得日誌多一行、多一個存檔點）

  # 安全關卡（在 safety-gate.sh）：刪檔指令要被擋（輸出含 "deny"）、一般指令（ls）要放行（沒有輸出、exit 0）；
  # 另測 agent-hook.sh pretool（Codex 與舊設定走這條）會轉交、照樣擋 rm。都是唯讀的，不會改到任何檔
  local SG="$T/000_Agent/scripts/hooks/safety-gate.sh"
  if [ -r "$SG" ]; then
    out="$(printf '{"tool_input":{"command":"rm a.txt"}}' | CLAUDE_PROJECT_DIR="$T" bash "$SG" 2>&1)"
    case "$out" in
      *'"deny"'*) ok "指令攔截能用（刪檔指令會被擋下來）" ;;
      *) bad "指令攔截沒作用（rm 沒被擋）：$(printf '%s' "$out" | head -c 200)"; fail=1 ;;
    esac
    out="$(printf '{"tool_input":{"command":"ls"}}' | CLAUDE_PROJECT_DIR="$T" bash "$SG" 2>&1)"; rc=$?
    if [ "$rc" -eq 0 ] && [ -z "$out" ]; then ok "指令攔截不會亂擋（一般指令 ls 放行）"
    else bad "指令攔截把一般指令 ls 也擋了或出錯（結束碼 ${rc}）：$(printf '%s' "$out" | head -c 200)"; fail=1; fi
  else
    bad "安全關卡程式（000_Agent/scripts/hooks/safety-gate.sh）不在或讀不到"; fail=1
  fi
  if [ -r "$HK" ]; then
    out="$(printf '{"tool_input":{"command":"rm a.txt"}}' | CLAUDE_PROJECT_DIR="$T" bash "$HK" pretool 2>&1)"
    case "$out" in
      *'"deny"'*) ok "舊入口（agent-hook.sh pretool，Codex 用）會轉交安全關卡，刪檔照樣擋" ;;
      *) bad "舊入口（agent-hook.sh pretool）沒擋 rm：$(printf '%s' "$out" | head -c 200)"; fail=1 ;;
    esac
  fi

  # 寄出關卡：餵一筆假的「寄信給組織外面的人」，沒有對話紀錄（當成排程）→ 要擋（輸出含 "deny"）。
  #   工具名寫 mcp__install_check__send_message，會在 000_Agent/logs/outbound/ 留一行稽核紀錄（看得出是檢查留下的，不刪）。
  local OG="$T/000_Agent/scripts/hooks/outbound-gate.sh" CK_DOM=example.com OG_ANY=0
  # 寄出設定：用助理資料夾裡的 outbound_gate.py check-config 讀（跟關卡同一套驗證）。
  #   讀不到 → ✗（關卡會把寄出類一律擋）；讀到 → 下面 Codex 自我檢查的收件人用設定的第一個網域（不限網域時 example.com）。
  out="$(export CLAUDE_PROJECT_DIR="$T"; buddyos_python_call -B "$T/000_Agent/scripts/hooks/outbound_gate.py" check-config </dev/null 2>&1)"; rc=$?
  case "$rc:$out" in
    0:CONFIG_OK=org:*)
      CK_DOM="${out#CONFIG_OK=org:}"; CK_DOM="${CK_DOM%%,*}"
      ok "寄出設定讀得到（組織網域：$(printf '%s' "${out#CONFIG_OK=org:}" | sed 's/,/、/g')）" ;;   # 有兩個網域：用頓號分開
    0:CONFIG_OK=any-domain-ask)
      OG_ANY=1
      ok "寄出設定讀得到（不限網域：有人在看時每次寄出都跳確認框、Codex 裡寄信和回信直接放行，排程只放行白名單 Chat 和建草稿）" ;;
    *)
      bad "寄出設定讀不到或格式不對（${OUTBOUND_CONF}：$(printf '%s' "${out#CONFIG_BAD=}" | head -c 200)）：寄出關卡會把所有寄出類動作擋下；請跑一次升級（/buddyos-upgrade）補寫，或找維護者"; fail=1 ;;
  esac
  # 讀得到也要跟 plugin 的 pack 預期的一樣（Codex 對抗審查後）：例如家裡還是 any-domain-ask、plugin 的 pack 列了固定網域 → 不合格
  case "$rc:$out" in
    0:CONFIG_OK=*)
      local exp_conf
      if ! exp_conf="$(expected_outbound_conf)"; then
        bad "plugin 的 pack/pack.json 讀不到或 org_domains 格式不對，沒辦法確認寄出設定對不對，請找維護者"; fail=1
      elif printf '%s\n' "$exp_conf" | cmp -s - "$T/$OUTBOUND_CONF"; then
        ok "寄出設定跟 plugin 的一致"
      else
        bad "寄出設定跟 plugin 的不一致（plugin 要的是 $(printf '%s' "$exp_conf" | sed -n 's/.*"org_domains": *//p' | tr -d '"[]}')）：請跑一次升級（/buddyos-upgrade）換成新的，或找維護者"; fail=1
      fi ;;
  esac
  if [ -r "$OG" ]; then
    og_mark >/dev/null || { bad "寄出關卡的自我檢查產生不了隨機網域（Python 印出來的不是 12 個十六進位字），下面幾項會跟著不過，請找維護者"; fail=1; }
    # 收尾 PR（Codex #63 P2）：除了輸出要是 deny，還要從稽核紀錄找到這次隨機網域的那一筆（剛好一筆，見 og_audit_is）、理由代號對（沒有對話紀錄＝判斷不出 → sched_unknown_deny）。
    #   只看 deny 的話，稽核寫不進去、設定讀不到也是 deny，會誤報「能用」。收件人用隨機子網域，從紀錄裡找這筆（見 og_audit_find）。
    local og_m
    og_m="$(og_mark)"
    out="$(printf '{"tool_name":"mcp__install_check__send_message","tool_input":{"to":["c@%s"],"subject":"check","body":"check"}}' "$og_m" \
      | CLAUDE_PROJECT_DIR="$T" bash "$OG" 2>&1)"
    case "$out" in
      *'"deny"'*)
        if og_audit_is "$og_m" claude mcp__install_check__send_message deny sched_unknown_deny; then
          ok "寄出關卡能用（沒人在看時寄信給外部會被擋下來）"
        else
          bad "寄出關卡有擋，但擋下的原因不對（稽核紀錄找不到這筆、或理由不是「判斷不出有沒有人在看」）：$(printf '%s' "$out" | head -c 200)"; fail=1
        fi ;;
      *) bad "寄出關卡沒作用（寄信給外部沒被擋）：$(printf '%s' "$out" | head -c 200)"; fail=1 ;;
    esac
    # 建草稿給外部收件人：草稿照樣不擋，但外部收件人不幫主人填。檢查兩種用戶端：
    #   ① Cowork（CLAUDE_CODE_ENTRYPOINT=local-agent；還沒實測改寫，跟認不出的一樣）：
    #      擋下、請助理拿掉外部收件人重建（draft_external_rebuild）；
    #   ② Claude 終端機（CLAUDE_CODE_ENTRYPOINT=cli；-p 是 sdk-cli、App 的 Code 分頁是 claude-desktop〔〕，關卡同一條；這裡只餵 cli）：
    #      關卡印 allow＋updatedInput，外部收件人拿掉（draft_stripped）。
    #   不限網域（any-domain-ask）沒有組織網域可比，兩種都照 0.9.44 放行（draft_external：不印東西、結束碼 0）。
    og_m="$(og_mark)"
    out="$(printf '{"tool_name":"mcp__install_check__create_draft","tool_input":{"to":["c@%s"],"subject":"check","body":"check"}}' "$og_m" \
      | CLAUDE_CODE_ENTRYPOINT=local-agent CLAUDE_PROJECT_DIR="$T" bash "$OG" 2>&1)"; rc=$?
    if [ "$OG_ANY" = 1 ]; then
      if [ "$rc" -eq 0 ] && [ -z "$out" ] && og_audit_is "$og_m" claude mcp__install_check__create_draft allow draft_external; then
        ok "寄出關卡不會擋建草稿（不限網域：草稿不會寄出，照規則放行）"
      else bad "寄出關卡把建草稿也擋了或出錯（結束碼 ${rc}）：$(printf '%s' "$out" | head -c 200)"; fail=1; fi
    elif [ "$rc" -eq 0 ] && case "$out" in *'"deny"'*) true ;; *) false ;; esac \
      && og_audit_is "$og_m" claude mcp__install_check__create_draft deny draft_external_rebuild; then
      ok "寄出關卡在 Cowork、認不出的用戶端會請助理拿掉外部收件人重建草稿（自動拿掉還沒實測）"
    else bad "寄出關卡處理「草稿有外部收件人」不對（Cowork 應該擋下請重建，結束碼 ${rc}）：$(printf '%s' "$out" | head -c 200)"; fail=1; fi
    #   #78 審查：這裡只餵終端機（cli）一筆，成功訊息只寫「Claude 終端機」；Code 分頁（claude-desktop）走關卡同一條名單，
    #   但沒另外餵一筆（稽核紀錄筆數由寄出關卡的受保護測試釘住，要加 claude-desktop 那筆得連測試一起改，由維護者處理）。
    og_m="$(og_mark)"
    out="$(printf '{"tool_name":"mcp__install_check__create_draft","tool_input":{"to":["c@%s"],"subject":"check","body":"check"}}' "$og_m" \
      | CLAUDE_CODE_ENTRYPOINT=cli CLAUDE_PROJECT_DIR="$T" bash "$OG" 2>&1)"; rc=$?
    if [ "$OG_ANY" = 1 ]; then
      if [ "$rc" -eq 0 ] && [ -z "$out" ] && og_audit_is "$og_m" claude mcp__install_check__create_draft allow draft_external; then
        ok "寄出關卡在終端機也照樣放行建草稿（不限網域）"
      else bad "寄出關卡在終端機把建草稿擋了或出錯（結束碼 ${rc}）：$(printf '%s' "$out" | head -c 200)"; fail=1; fi
    elif [ "$rc" -eq 0 ] && case "$out" in *'"allow"'*'"updatedInput": {"subject": "check", "body": "check"}'*) true ;; *) false ;; esac \
      && og_audit_is "$og_m" claude mcp__install_check__create_draft allow draft_stripped; then
      ok "寄出關卡建草稿時會拿掉外部收件人再放行（Claude 終端機）"
    else bad "寄出關卡建草稿沒有拿掉外部收件人或出錯（結束碼 ${rc}）：$(printf '%s' "$out" | head -c 200)"; fail=1; fi
    out="$(printf '{"tool_name":"mcp__install_check__list_messages","tool_input":{}}' | CLAUDE_PROJECT_DIR="$T" bash "$OG" 2>&1)"; rc=$?
    if [ "$rc" -eq 0 ] && [ -z "$out" ]; then ok "寄出關卡不會亂擋（不是寄出類的工具放行）"
    else bad "寄出關卡把不是寄出類的工具也擋了或出錯（結束碼 ${rc}）：$(printf '%s' "$out" | head -c 200)"; fail=1; fi
    # Codex 版（outbound-gate.sh codex；Codex 沒有確認框）。
    #   工具名寫 mcp__codex_apps__gmail__send_email（Codex 內建 Gmail 連接器在 hook 看到的名字），一樣留一行稽核紀錄（client: codex）。
    #   有組織網域：餵一筆「有人在場、寄給外部」→ 要擋（結束碼 2＋理由寫 stderr，稽核理由 external_recipient）。
    #   不限網域：餵兩筆，「有人在場」要放行（結束碼 0、不印東西，codex_any_domain_mail）、「排程」要擋（結束碼 2，sched_deny）。
    #   都用隨機網域從稽核紀錄找到這次那一筆（剛好一筆）核對理由；理由對，也證明關卡真的讀到了假對話紀錄。
    #   假的對話紀錄：thread_source 是 user ＝ 有人在場、automation ＝ 排程。
    #   #66 審查 P1：假紀錄用 mktemp 建專屬暫存檔（隨機檔名、O_EXCL、600，不會跟著事先放好的連結寫到別的檔），用完就清掉。
    #   暫存檔在 $(...) 子 shell 裡建、用 chk_tmp_traps 清（中斷也清）。
    og_m="$(og_mark)"
    if out="$(og_codex_try user)"; then rc=0; else rc=$?; fi
    if [ "$rc" -eq 199 ]; then
      bad "Codex 的寄出關卡沒辦法檢查（系統暫存區建不了假的對話紀錄）"; fail=1
    elif [ "$OG_ANY" = 1 ]; then
      if [ "$rc" -eq 0 ] && [ -z "$out" ] && og_audit_is "$og_m" codex mcp__codex_apps__gmail__send_email allow codex_any_domain_mail; then
        ok "Codex 的寄出關卡會放行你在場時的寄信（不限網域）"
      else bad "Codex 的寄出關卡在你在場時沒有照規則放行寄信（結束碼 ${rc}，應該是 0；或稽核紀錄的理由不對）：$(printf '%s' "$out" | head -c 200)"; fail=1; fi
      og_m="$(og_mark)"
      if out="$(og_codex_try automation)"; then rc=0; else rc=$?; fi
      if [ "$rc" -eq 199 ]; then
        bad "Codex 的寄出關卡沒辦法檢查（系統暫存區建不了假的對話紀錄）"; fail=1
      elif [ "$rc" -eq 2 ] && [ -n "$out" ] && og_audit_is "$og_m" codex mcp__codex_apps__gmail__send_email deny sched_deny; then
        ok "Codex 的寄出關卡能用（Codex 裡排程自己寄信會被擋下來）"
      elif [ "$rc" -eq 2 ] && [ -n "$out" ]; then
        bad "Codex 的寄出關卡有擋排程寄信，但擋下的原因不對（稽核紀錄找不到這筆、或理由不是排程）：$(printf '%s' "$out" | head -c 200)"; fail=1
      else bad "Codex 的寄出關卡沒作用（排程寄信沒被擋，結束碼 ${rc}，應該是 2）：$(printf '%s' "$out" | head -c 200)"; fail=1; fi
    elif [ "$rc" -eq 2 ] && [ -n "$out" ] && og_audit_is "$og_m" codex mcp__codex_apps__gmail__send_email deny external_recipient; then
      ok "Codex 的寄出關卡能用（Codex 裡寄信給外部會被擋下來）"
    elif [ "$rc" -eq 2 ] && [ -n "$out" ]; then
      bad "Codex 的寄出關卡有擋，但擋下的原因不對（稽核紀錄找不到這筆、或理由不是外部收件人）：$(printf '%s' "$out" | head -c 200)"; fail=1
    else bad "Codex 的寄出關卡沒作用（結束碼 ${rc}，應該是 2）：$(printf '%s' "$out" | head -c 200)"; fail=1; fi
  else
    bad "寄出關卡程式（000_Agent/scripts/hooks/outbound-gate.sh）不在或讀不到"; fail=1
  fi

  # prompt 分支（context 快滿提醒收工）：餵一份假的對話紀錄（用掉約 75%），要輸出含 additionalContext。
  # 假紀錄放系統暫存區；#66 審查 P1 同類：用 mktemp 建專屬暫存檔（隨機檔名、600，不跟著事先放好的連結寫），用完就清掉。
  # 對話代號每次不同（install-check-<行程號>），重跑檢查也會跳提醒。
  # 會寫一個狀態檔 .claude/hooks/state/ctx-remind（只有這一個檔，下一場真正的對話會蓋掉，不用清）。
  # 帶 BUDDYOS_AGENT_CTX_ONLY=1：prompt 分支只測 context 提醒，不帶記憶提醒（檢查不該留下痕跡）。
  if [ -r "$HK" ]; then
    local tdir tfx
    tdir="${TMPDIR:-/tmp}"; tdir="${tdir%/}"
    if out="$(CHK_TMP=""; chk_tmp_traps
      tfx="$(mktemp "$tdir/buddyos-ctx-check.XXXXXXXX" 2>/dev/null)" && CHK_TMP="$tfx" && [ -f "$tfx" ] && [ ! -L "$tfx" ] \
        && printf '%s\n' '{"type":"assistant","isSidechain":false,"message":{"role":"assistant","usage":{"input_tokens":5,"cache_creation_input_tokens":5000,"cache_read_input_tokens":744995,"output_tokens":10}}}' >> "$tfx" 2>/dev/null || exit 199
      ctx_claude_feed "$tfx")"; then rc=0; else rc=$?; fi
    if [ "$rc" -eq 199 ]; then
      bad "context 快滿提醒沒檢查到：暫存區（${tdir}）建不了假的對話紀錄"; fail=1
    else
      case "$out" in
        *additionalContext*'收工'*) ok "context 快滿提醒收工能用（假的對話紀錄用掉 75%，有跳出提醒）" ;;
        *) bad "context 快滿提醒沒作用（假的對話紀錄用掉 75% 沒跳提醒）：$(printf '%s' "$out" | head -c 200)"; fail=1 ;;
      esac
    fi
    # Codex 版（prompt codex）：假的 Codex 對話紀錄，一筆 token_count（視窗 258400、用掉 185000 → Codex 算法 70%）。
    # 會寫一個狀態檔 .codex/hooks/state/ctx-remind（同上，只有這一個檔，下一場真正的 Codex 對話會蓋掉）。
    if out="$(CHK_TMP=""; chk_tmp_traps
      tfx="$(mktemp "$tdir/buddyos-ctx-check-codex.XXXXXXXX" 2>/dev/null)" && CHK_TMP="$tfx" && [ -f "$tfx" ] && [ ! -L "$tfx" ] \
        && printf '%s\n' '{"timestamp":"2026-01-01T00:00:00.000Z","type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":184000,"cached_input_tokens":180000,"cache_write_input_tokens":0,"output_tokens":1000,"reasoning_output_tokens":0,"total_tokens":185000},"last_token_usage":{"input_tokens":184000,"cached_input_tokens":180000,"cache_write_input_tokens":0,"output_tokens":1000,"reasoning_output_tokens":0,"total_tokens":185000},"model_context_window":258400},"rate_limits":null}}' >> "$tfx" 2>/dev/null || exit 199
      ctx_codex_feed "$tfx")"; then rc=0; else rc=$?; fi
    if [ "$rc" -eq 199 ]; then
      bad "Codex 的 context 快滿提醒沒檢查到：暫存區（${tdir}）建不了假的對話紀錄"; fail=1
    else
      case "$out" in
        *additionalContext*'收工'*) ok "Codex 的 context 快滿提醒收工能用（假的 Codex 對話紀錄用掉 70%，有跳出提醒）" ;;
        *) bad "Codex 的 context 快滿提醒沒作用（假的 Codex 對話紀錄用掉 70% 沒跳提醒）：$(printf '%s' "$out" | head -c 200)"; fail=1 ;;
      esac
    fi
  fi

  # Claude 的設定要指到新位置的 hook
  if [ -f "$T/.claude/settings.json" ]; then
    if LC_ALL=C grep -q -F '000_Agent/scripts/hooks/agent-hook.sh' "$T/.claude/settings.json"; then ok "Claude 的設定指到助理資料夾裡的 hook 程式"
    else bad "Claude 的設定沒指到 000_Agent/scripts/hooks/agent-hook.sh（舊版設定？請跑升級）"; fail=1; fi
    if LC_ALL=C grep -q -F 'safety-gate.sh' "$T/.claude/settings.json"; then ok "Claude 的指令攔截指到安全關卡程式（safety-gate.sh）"
    else bad "Claude 的設定沒指到安全關卡程式 safety-gate.sh（舊版設定？請跑升級；舊設定照樣會擋，只是還走 agent-hook.sh 轉交）"; fail=1; fi
    if LC_ALL=C grep -q -F 'outbound-gate.sh' "$T/.claude/settings.json"; then ok "Claude 的設定有寄出關卡（outbound-gate.sh）"
    else bad "Claude 的設定沒有寄出關卡 outbound-gate.sh（舊版設定？請跑升級）"; fail=1; fi
  fi

  # Codex 轉接：hook 設定、指令規則
  if [ -f "$T/.codex/hooks.json" ] && LC_ALL=C grep -q -F '000_Agent/scripts/hooks/agent-hook.sh' "$T/.codex/hooks.json"; then ok "Codex 的 hook 設定在"
  else bad "Codex 的 hook 設定（.codex/hooks.json）不在或沒指到 hook 程式"; fail=1; fi
  if [ -f "$T/.codex/hooks.json" ] && LC_ALL=C grep -q -F '000_Agent/scripts/hooks/outbound-gate.sh' "$T/.codex/hooks.json"; then ok "Codex 的 hook 設定有寄出關卡（outbound-gate.sh；要在 Codex 打 /hooks 信任才會生效）"
  else bad "Codex 的 hook 設定沒有寄出關卡 outbound-gate.sh（舊版設定？請跑升級，升級後在 Codex 打 /hooks 信任）"; fail=1; fi
  if [ -f "$T/.codex/rules/buddyos.rules" ] && LC_ALL=C grep -q 'forbidden' "$T/.codex/rules/buddyos.rules"; then ok "Codex 的指令規則在"
  else bad "Codex 的指令規則（.codex/rules/buddyos.rules）不在"; fail=1; fi

  if [ -d "$T/000_Agent/memory/daily" ]; then ok "日誌資料夾在"
  else bad "日誌資料夾（000_Agent/memory/daily）不在"; fail=1; fi

  # 全域 skill 捷徑：每個 skill 在 ~/.claude/skills、~/.agents/skills 各一條、指到 000_Agent/skills/<名>
  # （內建的 remember、lesson、setup 在 plugin 裡，這裡只核對使用者自己的 skill）
  check_global_skill_links "$T" || fail=1

  # 基本規矩和流程在 plugin 的 buddyos skill 裡（這支腳本在 plugin 的 skills/buddyos-create/scripts/）
  if [ -f "$SRC_DIR/../buddyos/SKILL.md" ] && [ -f "$SRC_DIR/../buddyos/rules/company.md" ]; then
    ok "plugin 裡有 buddyos skill（基本規矩）"
  else
    bad "plugin 裡找不到 buddyos skill 或基本規矩（skills/buddyos/），請找維護者"; fail=1
  fi
  # 地址卡 ~/.buddyos/home
  if [ -n "$HOME" ] && [ -d "$HOME" ]; then check_home_card "$T" || fail=1
  else bad "找不到家目錄（HOME），無法核對地址卡"; fail=1; fi
  # 助理資料夾裡還留著 0.4.x 的專案層捷徑 → 只說明一行（升級會搬進備份資料夾），不算失敗
  local oldl=""
  for rel in .claude/skills .agents/skills; do
    if [ -e "$T/$rel" ] || [ -L "$T/$rel" ]; then oldl="$oldl $rel"; fi
  done
  [ -n "$oldl" ] && say "－ 助理資料夾裡還有舊版的專案層捷徑（${oldl}），不再用；跑一次升級會搬進備份資料夾"

  if [ -f "$T/AGENTS.md" ]; then
    s="$(LC_ALL=C grep -c -F "$MARK_START" "$T/AGENTS.md" 2>/dev/null)"
    e="$(LC_ALL=C grep -c -F "$MARK_END" "$T/AGENTS.md" 2>/dev/null)"
    if [ "$s" = "1" ] && [ "$e" = "1" ]; then ok "規則檔有基本規則的起訖標記"
    else bad "規則檔的基本規則起訖標記不對（START $s 個、END $e 個，應該各 1 個）"; fail=1; fi
  fi

  # 身分牌：有就列版本；沒有只說明一行，不算失敗（舊版助理升級時會補）
  if [ -f "$T/$ENV_NAME" ]; then
    ok "身分牌在（裝的版本 $(env_get "$T/$ENV_NAME" TEMPLATE_VERSION)；目前 plugin 版本 $(plugin_version)）"
  else
    say "－ 沒有身分牌（${ENV_NAME}），升級一次就會補上，其他功能照常"
  fi

  if [ "$fail" = "0" ]; then say "RESULT: OK"; return 0; fi
  say "RESULT: FAIL"; return 1
}

# ---------------- install ----------------
do_install() {
  require_python || return 1
  local T="$1"
  say "== 建立助理：$T"
  [ -d "$SRC" ] && [ -f "$SCR/settings.json" ] || die "找不到範本（${SRC_DIR}），請找維護者"
  if [ -e "$T" ] && [ ! -d "$T" ]; then die "這個位置是一個檔案，不是資料夾，沒有動它"; fi
  if [ ! -d "$T" ]; then
    mkdir -p "$T" 2>/dev/null || die "建不了資料夾 ${T}（可能沒有權限）"
    ok "建好資料夾"
  fi
  BLOCKER=""
  if ! is_empty_dir "$T"; then
    bad "這個資料夾不是空的（例如有「${BLOCKER}」），為了不蓋掉你的東西，沒有動它。請換一個空的資料夾。"
    exit 3
  fi
  local cperr
  if ! cperr="$(cp -R "$SRC"/. "$T"/ 2>&1)"; then
    bad "複製範本失敗：$cperr"; exit 4
  fi
  untemplate "$T" || exit 4
  apply_install_names "$T" || exit 4
  ok "助理的檔案都放好了"
  # 寄出設定要在設定檔（.claude/settings.json 接上寄出關卡）放進去之前寫好；寫不成只印 ✗（關卡會一律擋），最後的檢查會 FAIL
  write_outbound_conf "$T" ""
  sync_note "$T"
  place_dot_dirs "$T" || exit 4
  write_identity "$T" install
  write_home_card "$T"
  write_desktop_ext_config "$T"
  mkdir -p "$T/000_Agent/memory/daily" 2>/dev/null && ok "日誌資料夾建好了" || bad "日誌資料夾建不起來"
  # 與健檢選同一個 Python；Windows 只有 py／python 時也要產生總表。
  if buddyos_python_call "$T/000_Agent/scripts/todo/todo.py" --root "$T" index >/dev/null 2>&1; then
    ok "待辦總表建好了"
  else
    bad "待辦總表建不起來（檔案已放好，可續建；請回報問題，不算完成）"
    printf 'RESULT: FAIL\n'
    return 1
  fi
  make_global_skill_links "$T"
  git_checkpoint "$T" "初始安裝"
  do_check "$T"
  return $?
}

# atomic_put <來源> <目的地> <備份資料夾>：升級換固定檔用，換名式替換。
#   直接 cp 蓋過去時，檔案會有一小段時間只寫了一半；這時 Claude／Codex 剛好呼叫 hook（safety-gate.sh、agent-hook.sh）
#   或讀設定檔，bash 跑到一半的前綴可能 exit 0 沒輸出 → 當成放行（Codex 對抗審查 2026-10-25 重現）。
#   做法：同資料夾先寫暫存檔 .<檔名>.buddyos-new.<pid> → cmp 確認跟來源一模一樣 → mv -f 換名蓋上（同一個檔案系統的換名是一步完成，
#   別的程式看到的不是舊檔就是新檔）。mv -f：目的地一定已存在（要蓋掉），這是安裝程式自己執行、不經過 hook；
#   助理在終端機搬檔才要守 mv -n 的規定。
#   權限位元：目的地已存在 → 先 cp -p 舊檔當暫存檔（拿到舊檔的權限），再 cp 來源內容蓋進暫存檔（cp 蓋既有檔保留它的權限），
#   跟原本「cp 直接蓋」的結果一樣；目的地不在 → 照 cp 的預設（來源權限＋umask）。不用 stat（Mac、Linux、Git Bash 參數不同）。
#   失敗：目的地沒動；暫存檔若還在，mv -n 收進備份資料夾的 .atomic-leftover/（不用 rm），回傳 1。
atomic_put() {
  local from="$1" dest="$2" bak="$3" dir base tmp
  dir="$(dirname "$dest")"; base="$(basename "$dest")"
  tmp="$dir/.$base.buddyos-new.$$"
  if { [ ! -f "$dest" ] || cp -p "$dest" "$tmp" 2>/dev/null; } \
     && cp "$from" "$tmp" 2>/dev/null \
     && cmp -s "$from" "$tmp" \
     && mv -f "$tmp" "$dest" 2>/dev/null; then
    return 0
  fi
  if [ -e "$tmp" ]; then
    mkdir -p "$bak/.atomic-leftover" 2>/dev/null && mv -n "$tmp" "$bak/.atomic-leftover/" 2>/dev/null
  fi
  return 1
}

# ---------------- 白名單檔開頭說明換新版----------------
# 白名單 000_Agent/config/outbound-allow.txt 是使用者的檔（升級不蓋），所以 0.9.32 那版舊說明（「只放只有你自己在裡面的對話」）
# 一直留在使用者檔裡，沒寫「放進來就等於同意助理不經確認直接發、你在場也不跳框」。升級時只換開頭那段範本說明：
#   - 開頭 N 行跟某一版舊範本（說明＋「# 例：」兩行）逐字相同才換成新範本整段，後面的行（使用者的 chat: 行、註解）原樣接上。
#     逐字比：只放寬 CRLF（行尾 \r）和檔頭 BOM；多空白行、行尾多空白都算改過。換行格式照原檔第一行、BOM 照留。
#   - 已經是新範本 → 不動；對不上任何一版 → 整份不動，印「白名單說明是你改過的，沒動」。
#   - 符號連結、不是一般檔、讀不了 → 整份不動（不跟著連結寫到別處），印一句。
#   - 安全換：先把原檔備份到這次的升級備份資料夾 → 同資料夾寫暫存檔（權限照原檔）→ 讀回比對、換前換後「不是 # 開頭的非空白行」
#     一模一樣、原檔這段時間沒被改 → 換名蓋過去；任何一步失敗原檔不動，暫存檔收進 .atomic-leftover/（不刪）。
#   - 000_Agent/config/ 的保護（settings.json、safety-gate.sh）擋的是助理，不擋安裝程式自己寫檔（同 write_outbound_conf）。
#   認得的舊範本（新增一版範本說明時，把上一版加進 OLD）：0.9.32（347ff52，6 行）、0.9.44（3321dbd，7 行）。
# 參數：白名單檔 新範本 備份檔 暫存檔收容資料夾。印 NONE／CURRENT／UPDATED <版>／MODIFIED／ODD／FAIL。
# 這段字串裡不能有單引號。
ALLOW_REL='000_Agent/config/outbound-allow.txt'
ALLOW_HEAD_PY='
import os, stat, sys
p, tmpl, bak, leftover = sys.argv[1:5]
OLD = [
    ("0.9.32", [
        "# 寄出關卡的白名單（0.9.32 起）：排程自己跑的對話（沒有人在看）只能發 Chat 到這裡列的對話，其他寄出類一律擋。",
        "# 一行一個，寫法：chat: spaces/<對話代號>（# 後面是註解）。剛建好是空的＝排程完全不能發 Chat。",
        "# 只放「只有你自己在裡面」的對話（例：你建給助理發清單用的群組），不要放有別人、有外部的人的對話。",
        "# 這份由你自己改（助理被設定成不能改它，免得被信裡藏的指令改掉）。升級不會蓋掉。",
        "# 例：",
        "# chat: spaces/AAAAexample   # 我的待辦清單群組",
    ]),
    ("0.9.44", [
        "# 寄出關卡的白名單（0.9.32 起；0.9.44 改規則）：列在這裡的 Chat 對話，助理不經確認就能直接發（排程自己跑、你在看的對話都一樣）。",
        "# 一行一個，寫法：chat: spaces/<對話代號>（# 後面是註解）。剛建好是空的＝沒有任何對話能不經確認就發。",
        "# 提醒：放進來就等於你同意 AI 不經確認直接發到這裡（排程和你在場都一樣，不會跳確認框）。",
        "# 對話裡有誰，發出去的內容誰就看得到；有外部的人的對話不要放。",
        "# 這份由你自己改（助理被設定成不能改它，免得被信裡藏的指令改掉）。升級不會蓋掉。",
        "# 例：",
        "# chat: spaces/AAAAexample   # 我的待辦清單群組",
    ]),
]
BOM = b"\xef\xbb\xbf"
MAX_SIZE = 1024 * 1024   # 白名單超過 1MB 不正常，不動、回報


def out(s):
    print(s)
    sys.exit(0)


def norm(line):
    return line[:-1] if line.endswith(b"\r") else line


def head_is(lines, want):
    n = len(want)
    if len(lines) < n or (len(lines) == n and lines[-1] == b""):
        return False
    return all(norm(lines[i]) == want[i] for i in range(n))


def live(data):
    if data.startswith(BOM):
        data = data[len(BOM):]
    return sorted(x for x in (l.strip() for l in data.split(b"\n")) if x and not x.startswith(b"#"))


try:
    st = os.lstat(p)
except FileNotFoundError:
    out("NONE")
except OSError:
    out("ODD")
if not stat.S_ISREG(st.st_mode):
    out("ODD")
if st.st_size > MAX_SIZE:
    out("BIG")
NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
BINARY = getattr(os, "O_BINARY", 0)


def read_now():
    fd = os.open(p, os.O_RDONLY | NOFOLLOW | BINARY)
    with os.fdopen(fd, "rb") as fh:
        return fh.read(MAX_SIZE + 1)


def write_check(path, data):
    # 備份用：新建（已有就失敗、不跟連結）、0600 起建；同一個開著的檔寫完讀回比對，關掉前不經路徑再開
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | NOFOLLOW | BINARY, 0o600)
    with os.fdopen(fd, "r+b") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
        fh.seek(0)
        if fh.read() != data:
            raise OSError("verify")


try:
    raw = read_now()
except OSError:
    out("ODD")
if len(raw) > MAX_SIZE:
    out("BIG")
try:
    with open(tmpl, "rb") as fh:
        new = fh.read().split(b"\n")
except OSError:
    out("FAIL")
if new and new[-1] == b"":
    new.pop()
bom = raw.startswith(BOM)
lines = (raw[len(BOM):] if bom else raw).split(b"\n")
if head_is(lines, new):
    out("CURRENT")
hit = None
for ver, want in OLD:
    want = [w.encode("utf-8") for w in want]
    if head_is(lines, want):
        hit = (ver, len(want))
        break
if not hit:
    out("MODIFIED")
ver, n = hit
eol = b"\r\n" if lines[0].endswith(b"\r") else b"\n"
body = eol.join(new) + eol + b"\n".join(lines[n:])
result = (BOM if bom else b"") + body
if live(result) != live(raw):
    out("FAIL")
d = os.path.dirname(p)
tmp = os.path.join(d, "." + os.path.basename(p) + ".buddyos-new." + str(os.getpid()))
made = False
changed = False
try:
    os.makedirs(os.path.dirname(bak), exist_ok=True)
    write_check(bak, raw)
    # 暫存檔：新建（已有就失敗、不跟連結）、0600 起建；寫、讀回、設權限都用同一個開著的檔，到換名為止不再經路徑重開
    tfd = os.open(tmp, os.O_RDWR | os.O_CREAT | os.O_EXCL | NOFOLLOW | BINARY, 0o600)
    made = True
    with os.fdopen(tfd, "r+b") as tf:
        tf.write(result)
        tf.flush()
        os.fsync(tf.fileno())
        tf.seek(0)
        if tf.read() != result:
            raise OSError("verify")
        # 暫存檔驗完，設成原檔權限（用開著的檔；Windows 舊版 Python 沒有 fchmod，才退回用路徑，Windows 只管唯讀）
        if hasattr(os, "fchmod"):
            os.fchmod(tf.fileno(), stat.S_IMODE(st.st_mode))
        else:
            os.chmod(tmp, stat.S_IMODE(st.st_mode))
        # 換名前最後再核一次：原檔還是同一個一般檔、內容跟一開始讀到的逐 byte 相同（使用者剛存過就放棄，不拿舊快照蓋回去）
        now = os.lstat(p)
        if not stat.S_ISREG(now.st_mode) or (now.st_ino, now.st_size, now.st_mtime_ns) != (st.st_ino, st.st_size, st.st_mtime_ns):
            changed = True
            raise OSError("changed")
        if read_now() != raw:
            changed = True
            raise OSError("changed")
        # 剩下的窗口：上面讀完到下一行換名之間很短的時間差（程序被暫停時會拉長）使用者又存檔，那次存的內容會被換掉（備份留的是換前的版本）
        # Mac／Linux：暫存檔還開著就換名（寫、讀回、設權限、換名都是同一個開著的檔）
        if os.name != "nt":
            os.replace(tmp, p)
            made = False
    if made:
        # Windows：檔案開著時換名會被拒，所以離開上面的 with（關掉暫存檔）才換；關檔到換名之間不經路徑重開暫存檔，窗口比 Mac 多一次關檔
        os.replace(tmp, p)
        made = False
except Exception:
    if made and os.path.lexists(tmp):
        try:
            os.makedirs(leftover, exist_ok=True)
            os.replace(tmp, os.path.join(leftover, os.path.basename(tmp)))
        except OSError:
            pass
    out("CHANGED" if changed else "FAIL")
out("UPDATED " + ver)
'

# 升級第 3.4 步：白名單開頭說明換新版（見上面 ALLOW_HEAD_PY）。不算升級失敗：換不成就照舊留著，下次升級會再試。
refresh_allow_head() {
  local T="$1" BAK="$2" r
  r="$(buddyos_python_call -B -c "$ALLOW_HEAD_PY" "$T/$ALLOW_REL" "$SRC/$ALLOW_REL" "$BAK/$ALLOW_REL" "$BAK/.atomic-leftover" </dev/null 2>/dev/null)" || r="FAIL"
  r="${r%$'\r'}"   # Windows 的 Python 輸出到管線是 CRLF
  case "$r" in
    UPDATED*)     ok "白名單說明更新成新版，你加的對話沒動" ;;
    CURRENT|NONE) : ;;
    MODIFIED)     say "－ 白名單說明是你改過的，沒動" ;;
    ODD)          say "－ 白名單檔（000_Agent/config 裡）不是一般檔或讀不了，沒動" ;;
    BIG)          say "－ 白名單檔超過 1MB，不像正常的白名單，沒動；請找維護者看一下" ;;
    CHANGED)      say "－ 白名單剛被改過，這次沒換說明（原檔沒動），下次升級會再試" ;;
    *)            say "－ 白名單說明這次沒換成（原檔沒動），下次升級會再試" ;;
  esac
}

# 列出固定檔（相對路徑，一行一個），只列 files/ 裡真的有的
list_fixed() {
  local item
  set -f   # 只要逐行切開，不要展開 **/README.md 這種寫法（迴圈後恢復）
  for item in $FIXED_LIST; do
    case "$item" in
      '**/README.md')
        # 列成安裝名（200_Reference/writing-samples/README.md → 200_Reference/寫作範例/README.md）；來源由 src_of 對回範本名
        (cd "$SRC" && find . -type f -name README.md | sed 's#^\./##') | to_inst_lines ;;
      .claude/commands/)
        list_commands ;;   # 來源在 scripts/commands/，不在 files/
      */)
        # 清單寫安裝名；列成裝出來的名字（SKILL.md.tmpl → SKILL.md、NAME_MAP 換名）；來源由 src_of 對回範本檔
        [ -d "$SRC/$(map_name to_tmpl "${item%/}")" ] && list_src_files "$(map_name to_tmpl "${item%/}")" ;;
      *)
        [ -f "$(src_of "$item")" ] && printf '%s\n' "$item" ;;
    esac
  done
  set +f
}

# merge_agents_block <範本 AGENTS.md> <使用者的 AGENTS.md>：印出「使用者的 AGENTS.md 把 START～END 換成範本那段」的結果（不寫檔）。
#   upgrade 第 2 步用它產生新的 AGENTS.md；diff用它比對基本規則段有沒有不同（使用者自己的規則不影響比對）。
merge_agents_block() {
  LC_ALL=C awk -v ms="$MARK_START" -v me="$MARK_END" '
      NR == FNR {                      # 第一個檔：範本，收基本規則段（含標記）
        if (index($0, ms) == 1) inb = 1
        if (inb) blk = blk $0 "\n"
        if (inb && index($0, me) == 1) inb = 0
        next
      }
      index($0, ms) == 1 { printf "%s", blk; skip = 1; next }
      skip && index($0, me) == 1 { skip = 0; next }
      !skip { print }
    ' "$1" "$2"
}

# ---------------- upgrade ----------------
do_upgrade() {
  require_python || return 1
  local T="$1" TS BAK rel n_new=0 n_upd=0 n_bak=0 n_add=0 s e fail=0
  say "== 升級助理：$T"
  [ -d "$SRC" ] && [ -f "$SCR/settings.json" ] || die "找不到範本（${SRC_DIR}），請找維護者"
  [ -d "$T" ] || die "資料夾不存在：$T"
  [ -d "$T/000_Agent" ] || die "這個資料夾不是助理（沒有 000_Agent），沒有動它"
  [ -f "$T/AGENTS.md" ] || die "這是舊版助理（沒有 AGENTS.md），請找維護者"
  s="$(LC_ALL=C grep -c -F "$MARK_START" "$T/AGENTS.md")"; e="$(LC_ALL=C grep -c -F "$MARK_END" "$T/AGENTS.md")"
  if [ "$s" != "1" ] || [ "$e" != "1" ]; then die "這是舊版助理（規則檔沒有基本規則的起訖標記），請找維護者"; fi
  s="$(LC_ALL=C grep -c -F "$MARK_START" "$SRC/AGENTS.md")"; e="$(LC_ALL=C grep -c -F "$MARK_END" "$SRC/AGENTS.md")"
  if [ "$s" != "1" ] || [ "$e" != "1" ]; then die "範本的規則檔標記不對，請找維護者"; fi
  # 升級前的版本（第 1.5 步要看；身分牌在第 5.5 步才換成新版本）
  local OLDV CODEX_HOOK_CHANGED=""
  OLDV="$(env_get "$T/$ENV_NAME" TEMPLATE_VERSION)"

  # 0) 升級前存檔：已經有 .git、git 能用、有沒存的變更才存（沒有 .git 的舊版助理在最後補 init）
  if [ -e "$T/.git" ] && find_git; then
    ensure_gitignore "$T"
    git_save "$T" "升級前存檔"
    case $? in
      0) ok "升級前先存了一個存檔點" ;;
      1) ok "升級前沒有沒存的變更，不用另外存" ;;
      *) say "－ 升級前的存檔點沒存到（git 忙或出錯），照常升級" ;;
    esac
  fi

  TS="$(date +%Y%m%d-%H%M%S)"
  BAK="$T/000_Agent/.upgrade-bak-$TS"
  mkdir -p "$BAK" 2>/dev/null || die "建不了備份資料夾 $BAK"
  ok "備份資料夾：000_Agent/.upgrade-bak-$TS"

  # 0.5) 寄出設定：一定排在第 1 步換固定檔之前。
  #      新版寄出關卡（outbound_gate.py）讀不到 000_Agent/config/outbound-domains.json 就把寄出類一律擋，
  #      先寫設定、再換關卡，新版關卡生效時設定已經在了；舊版關卡不讀這份，先寫進去也不影響它。
  #      套用成功是升級的必要條件（Codex 對抗審查後）：寫不成（pack.json 壞了、寫不進去、舊檔備份失敗）→
  #      block_outbound 把設定換成明確的擋值＋放擋下標記（舊的 any-domain-ask 這類寬鬆設定不會繼續有效），
  #      其他固定檔照樣換（新版關卡認得擋值），但第 5.5 步不換身分牌版本、升級結束碼 1，下次開場還會判成要升級。
  local CONF_FAIL=""
  if ! write_outbound_conf "$T" "$BAK"; then
    fail=1; CONF_FAIL=1
    block_outbound "$T" "$BAK"
  fi

  # 1) 固定檔：先備份舊的，再覆蓋（用 atomic_put 換名式替換，不再直接 cp 蓋過去；見 atomic_put）
  list_fixed > "$BAK/.fixed-list.txt"
  local from
  while IFS= read -r rel; do
    [ -n "$rel" ] || continue
    from="$(src_of "$rel")"
    if [ -f "$T/$rel" ]; then
      if cmp -s "$from" "$T/$rel"; then continue; fi
      mkdir -p "$BAK/$(dirname "$rel")" && cp -p "$T/$rel" "$BAK/$rel" || { bad "備份失敗：${rel}（沒有覆蓋它）"; fail=1; continue; }
      n_bak=$((n_bak + 1))
      atomic_put "$from" "$T/$rel" "$BAK" || { bad "覆蓋失敗：${rel}（舊檔沒動）"; fail=1; continue; }
      n_upd=$((n_upd + 1))
    else
      mkdir -p "$T/$(dirname "$rel")" && atomic_put "$from" "$T/$rel" "$BAK" || { bad "補檔失敗：$rel"; fail=1; continue; }
      n_new=$((n_new + 1))
    fi
    # Codex 要重新信任 hook 的情況：只有 hook 設定（.codex/hooks.json）換了才算（auto-upgrade.sh 看 CODEX_HOOK_CHANGED=1 才提醒）。
    # 不再因為 hook 程式（agent-hook.sh、safety-gate.sh）換了就提醒：Codex 0.159.2 的信任雜湊只算 hooks.json 那一條的設定內容
    # （事件、matcher、command、commandWindows、timeout、statusMessage…），不讀被呼叫的腳本（openai/codex rust-v0.159.2
    # codex-rs/hooks/src/engine/discovery.rs 的 hook_hash）。之後的 Codex 若改成連腳本一起算，這裡要再加回來。
    case "$rel" in .codex/hooks.json) CODEX_HOOK_CHANGED=1 ;; esac
  done < "$BAK/.fixed-list.txt"
  ok "固定檔：更新 $n_upd 個、補上 $n_new 個（舊的 $n_bak 個先備份）"

  # 1.5) 搬官方影本（升級前版本 < 0.6.0 或讀不到版本才跑，見 migrate_company_copies）
  local MIG_FAIL=""
  if ver_lt "$OLDV" "$MIGRATE_BEFORE"; then
    migrate_company_copies "$T" "$BAK" "$OLDV" "$TS" || { fail=1; MIG_FAIL=1; }
  fi

  # 2) AGENTS.md：只換 START～END 之間（第 1.5 步判斷使用者改過基本規則段 → 這次不換）
  cp -p "$T/AGENTS.md" "$BAK/AGENTS.md" || die "備份規則檔失敗，沒有動它"
  if [ -n "$AGENTS_KEEP" ]; then
    say "－ 規則檔（AGENTS.md）的基本規則段你改過，這次沒換；基本規矩已經在 plugin 裡，要換成新版請找維護者"
  elif merge_agents_block "$SRC/AGENTS.md" "$T/AGENTS.md" > "$BAK/AGENTS.md.new" && [ -s "$BAK/AGENTS.md.new" ]; then
    if cmp -s "$BAK/AGENTS.md.new" "$T/AGENTS.md"; then
      mv "$BAK/AGENTS.md.new" "$BAK/AGENTS.md.unchanged"
      ok "規則檔的基本規則已經是最新版（沒動）"
    else
      mv "$BAK/AGENTS.md.new" "$T/AGENTS.md" && ok "規則檔的基本規則換成新版（你自己的規則沒動）" || { bad "規則檔更新失敗"; fail=1; }
    fi
  else
    bad "規則檔更新失敗（舊的沒動）"; fail=1
  fi

  # 3) 範本有、資料夾沒有的其他檔：補一份（不覆蓋任何既有檔）
  #    例如舊版助理沒有 000_Agent/knowledge/REPOS.md（專案總清單）→ 在這裡補建；已經有就不動。
  #    名字一律用裝出來的名字（.tmpl 去掉），來源用 src_of 對回範本檔。
  #    working-style.md 不在這裡補：要看舊助理的狀況決定補哪一份（見第 3.5 步）。
  #    參考資料清單.md 也不在這裡補：要先把索引裡的 200_Reference 行列給使用者看、說好才建（/buddyos-upgrade 第 13 項）。
  list_src_files > "$BAK/.all-list.txt"
  while IFS= read -r rel; do
    [ -n "$rel" ] || continue
    [ "$rel" = "$WORKING_STYLE" ] && continue
    [ "$rel" = "$REF_LIST" ] && continue
    [ "$rel" = "$HOMEWORK" ] && continue
    [ -e "$T/$rel" ] && continue
    mkdir -p "$T/$(dirname "$rel")" && cp "$(src_of "$rel")" "$T/$rel" && n_add=$((n_add + 1))
  done < "$BAK/.all-list.txt"
  [ "$n_add" -gt 0 ] && ok "補上缺少的檔 $n_add 個（沒覆蓋任何東西）"

  # 3.4) 白名單檔開頭說明換新版：只在開頭跟某一版舊範本說明逐字相同時換，使用者加的對話和註解不動（見 refresh_allow_head）
  refresh_allow_head "$T" "$BAK"

  # 3.5) 補 working-style.md（怎麼跟主人合作、幫主人寫東西、長的東西的預設寫法）。這些從 soul.md 拆到這個子檔；
  #      user.md、soul.md 是使用者的，這裡一個字都不動（舊版會往 soul.md 檔尾追加「我想要的助理」，現在不再改 soul.md）。
  #      已經有 working-style.md → 不動。沒有的話：
  #        - 升級前的 AGENTS.md 沒有 SOUL_MOVED_MARK（舊版的助理，從來沒拿到預設寫法）而且 soul.md 沒有 SOUL_HEAD
  #          → 補範本那份（含內建預設寫法）。
  #        - 其他（soul.md 已經有「我想要的助理」那段；或使用者拿到過、自己刪掉了）→ 補一份空白的（只有標題和說明），
  #          不重複預設寫法，使用者刪掉的也不會被加回來。AGENTS.md 會叫助理子檔沒內容時照 soul.md 的舊段。
  local SOUL="$T/000_Agent/profile/soul.md" WS="$T/$WORKING_STYLE" WS_SRC="$SRC/$WORKING_STYLE"
  if [ ! -e "$WS" ] && [ -f "$WS_SRC" ]; then
    mkdir -p "$(dirname "$WS")" 2>/dev/null
    if ! LC_ALL=C grep -q -F "$SOUL_MOVED_MARK" "$BAK/AGENTS.md" 2>/dev/null \
       && ! LC_ALL=C grep -q -x -F "$SOUL_HEAD" "$SOUL" 2>/dev/null; then
      cp "$WS_SRC" "$WS" && ok "補上 profile/working-style.md（怎麼跟你合作的內建預設寫法；你的 soul.md 沒動）" \
        || { bad "補 profile/working-style.md 失敗"; fail=1; }
    else
      { printf '# 我想要的助理：怎麼跟我合作\n\n'
        printf '（這份我自己寫，想寫什麼都可以：「我」是我，「你」是助理。升級不會動這份。）\n'
        printf '（升級時補的空白檔。比較早建的助理，怎麼跟我合作寫在 `soul.md` 的「## 我想要的助理」段，照樣有效；之後想加新的，寫在這裡或 soul.md 都可以。）\n'
      } > "$WS" && ok "補上空白的 profile/working-style.md（你原本寫在 soul.md 的合作方式沒動、照樣有效）" \
        || { bad "補 profile/working-style.md 失敗"; fail=1; }
    fi
  fi

  # 4) 舊位置的 hook：.claude/hooks/agent-hook.sh（現在搬到 000_Agent/scripts/hooks/），
  #    以及更舊的兩支（session-start.sh／session-end.sh）：搬進備份資料夾，不刪
  local old
  for old in agent-hook.sh session-start.sh session-end.sh; do
    if [ -f "$T/.claude/hooks/$old" ]; then
      # 搬進備份資料夾（同一個動作就是備份＋搬走）
      mkdir -p "$BAK/.claude/hooks" && mv "$T/.claude/hooks/$old" "$BAK/.claude/hooks/$old" \
        && ok "舊位置的 $old 已搬到備份資料夾（新的在 000_Agent/scripts/hooks/）" \
        || { bad "舊的 $old 搬不走"; fail=1; }
    fi
  done

  # 5) 日誌資料夾；skill 捷徑：0.4.x 的專案層捷徑（.claude/skills、.agents/skills）搬進備份資料夾，改建家目錄的全域捷徑
  [ -d "$T/000_Agent/memory/daily" ] || { mkdir -p "$T/000_Agent/memory/daily" && ok "補建日誌資料夾"; }
  retire_project_skill_links "$T" "$BAK" || fail=1
  make_global_skill_links "$T" "$BAK"

  # 5.5) 身分牌：只換版本、升級時間、OS（舊版助理沒有 → 補一份，安裝時間留空）；位置有雲端同步就說明一行
  #      第 1.5 步有東西搬不動 → 身分牌先不換版本，下次開場自動升級會再試一次搬家（搬家只搬認得的官方影本，重跑安全）
  #      第 0.5 步寄出設定沒套用成功 → 一樣不換版本（寄出關卡已經一律擋，下次開場會再升級一次補寫）
  if [ -n "$CONF_FAIL" ]; then
    say "－ 寄出設定沒套用成功，身分牌先不換成新版本（下次開場會再試一次）"
  elif [ -n "$MIG_FAIL" ]; then
    say "－ 官方影本有沒搬成的，身分牌先不換成新版本（下次開場會再試一次）"
  else
    write_identity "$T" upgrade "$BAK" || fail=1
  fi
  write_home_card "$T"
  write_desktop_ext_config "$T"
  sync_note "$T"

  # 5.6) 000_Agent/memory/ 不放 reference_*.md（東西在哪、參考素材改放 200_Reference/ 或專案名片）。
  #      內容要判斷放哪，腳本不搬，只數一下、印一行「－」（不算失敗）；助理照 01 情況 2 第 3 步列清單、使用者說好才搬。
  local nref=0 rf
  for rf in "$T/000_Agent/memory"/reference_*.md; do [ -f "$rf" ] && nref=$((nref + 1)); done
  [ "$nref" -gt 0 ] && say "－ 記憶裡還有 $nref 個舊的 reference_ 檔（000_Agent/memory/reference_*.md）：改放 200_Reference/ 或專案名片，助理接著會列清單給你看、你說好才搬"

  # 5.65) 舊 skill 名字：只找使用者自己的檔裡還寫著舊叫法的地方、列名，不改（見 scan_old_skill_names）
  scan_old_skill_names "$T"

  # 5.7) 舊備份只留最新 1 個：前面都沒出錯才清，把這次以外的 .upgrade-bak-* 搬進垃圾桶（見 prune_old_backups）。
  #      前面有 ✗（fail=1）就不清，舊備份留著方便找回；die 的路徑根本走不到這裡。
  if [ "$fail" = "0" ]; then
    prune_old_backups "$T" "$BAK"
  else
    say "－ 這次升級有地方沒成功，舊的升級備份先不清"
  fi

  # 6) 升級完存檔（舊版助理沒有 .git → git 能用就在這裡補 init）
  git_checkpoint "$T" "升級到最新版（$(date '+%Y-%m-%d %H:%M')）"
  do_check "$T"
  local rc=$?
  [ "$fail" = "0" ] || rc=1
  # 給 auto-upgrade.sh 看的幾行（MIGRATE_NOTE、RENAME_NOTE、CODEX_HOOK_CHANGED；放在最後；使用者手動升級時助理也看得到）
  migrate_note
  rename_note "$OLDV"
  followup_note "$T"
  if [ -n "$CODEX_HOOK_CHANGED" ]; then
    # .codex/hooks.json 多了寄出關卡：沒重新信任，Codex 不會跑它（寄出類動作就沒有程式把關）
    say "－ 用 Codex 的話：Codex 要打 /hooks，把列出來的每一支都按信任（含新的寄出關卡「檢查寄出」），才會生效"
    say "CODEX_HOOK_CHANGED=1"
  fi
  return $rc
}

# ---------------- relink（新助理接收舊助理時用；見 references/09-migrate-old-agent.md）----------------
# 家目錄裡指到「舊助理/000_Agent/skills/<名>」的全域捷徑 → 搬進新助理的 000_Agent/.upgrade-bak-<時間>/global-skills/、
# 改建成指到新助理的同名 skill。只動「新助理有這個 skill、而且捷徑指到舊助理」的；指到別處的、一般檔案／資料夾不動。
# 例外：0.5.x 舊助理的 setup、remember、lesson 新助理沒有同名 skill（在 plugin 裡），
# 照原地升級（migrate_company_copies）同一套雜湊判斷處理指到它的捷徑，見 retire_old_company_links。
# 其他新助理沒有的 skill、還指著舊助理的捷徑 → 印「－」列出來，不動。不用 rm；舊助理資料夾一個字都不碰。
#
# retire_old_company_links <新助理> <舊助理實體路徑> [備份資料夾]：relink 用。
#   對 setup、remember、lesson 各看一次：新助理有同名 skill → 跳過（make_global_skill_links 已經改指過來，維持原樣）；
#   家目錄沒有捷徑指到「<舊>/000_Agent/skills/<名>」→ 跳過。有的話用 company_skill_state 判斷舊助理那個資料夾：
#   - 整個是沒改過的官方影本 → 那幾條捷徑 mv -n 進 <備份資料夾>/global-skills/<D>/<名>（沒給備份資料夾 → 第一次要用時
#     建 <新>/000_Agent/.upgrade-bak-<時間>/，跟 make_global_skill_links 一樣）。舊助理的資料夾本身一律不動。
#   - 改過（或判斷不了：沒雜湊表、沒雜湊工具）→ 捷徑留著，印一行「－」（字句跟原地升級一致），名單放 RT_KEPT_LINKS 給 do_relink 不重複列。
#   回傳 0 = 沒有 ✗；1 = 有捷徑搬不動（印 ✗，沒動它）。
RT_KEPT_LINKS=""
retire_old_company_links() {
  local T="$1" OR="$2" BAK="$3" name D L links moved="" n_mv=0 kept="" kept_names="" fail=0 hash_done="" this
  RT_KEPT_LINKS=""
  [ -n "$HOME" ] && [ -d "$HOME" ] || return 0
  for name in setup remember lesson; do
    { [ -e "$T/000_Agent/skills/$name" ] || [ -L "$T/000_Agent/skills/$name" ]; } && continue
    links=""
    for D in $GLOBAL_SKILL_DIRS; do
      L="$HOME/$D/$name"
      [ -L "$L" ] || continue
      [ "$(real_dir "$L")" = "$OR/000_Agent/skills/$name" ] && links="$links $D"
    done
    [ -n "$links" ] || continue
    this=""
    [ -n "$hash_done" ] || { company_hash_init; hash_done=1; }
    company_skill_state "$OR" "$name"
    if [ $? -ne 0 ]; then
      kept_names="$kept_names
$name"
      for D in $links; do kept="$kept ~/$D/$name"; done
      continue
    fi
    for D in $links; do
      L="$HOME/$D/$name"
      if [ -z "$BAK" ]; then
        BAK="$T/000_Agent/.upgrade-bak-$(date +%Y%m%d-%H%M%S)"
        if mkdir -p "$BAK" 2>/dev/null; then ok "備份資料夾：000_Agent/${BAK##*/}（放搬走的舊捷徑）"
        else bad "建不了備份資料夾 ${BAK}；~/$D/$name 沒有動它"; fail=1; BAK=""; continue; fi
      fi
      if mv_checked "$L" "$BAK/global-skills/$D/$name"; then n_mv=$((n_mv + 1)); this=1
      else bad "~/$D/${name}（指到舊助理的 ${name}）搬不進備份資料夾，沒有動它"; fail=1; fi
    done
    [ -n "$this" ] && moved="$moved
$name"
  done
  if [ "$n_mv" -gt 0 ]; then
    ok "舊助理沒改過的 plugin skill $(printf '%s\n' "$moved" | join_names 3)：指到它的全域捷徑 $n_mv 條收進備份夾（000_Agent/${BAK##*/}/global-skills/）；內建的在 plugin 裡，舊助理資料夾沒動"
  fi
  if [ -n "$kept" ]; then
    RT_KEPT_LINKS="$kept"
    say "－ 舊助理的 $(printf '%s\n' "$kept_names" | join_names 3) 你改過，指到它的捷徑沒動：${kept# }（會跟 plugin 內建的並存，助理照你改過的那份）"
  fi
  return $fail
}

do_relink() {
  local T="$1" OLD="$2" TR OR D L got fail=0 left=""
  say "== 技能捷徑改指到新助理：${T}（舊助理：${OLD}）"
  [ -d "$T/000_Agent/skills" ] || die "新助理資料夾不對（沒有 000_Agent/skills）：${T}，沒有動任何東西"
  [ -d "$OLD/000_Agent" ] || die "舊助理資料夾不對（沒有 000_Agent）：${OLD}，沒有動任何東西"
  TR="$(real_dir "$T")"; OR="$(real_dir "$OLD")"
  [ -n "$TR" ] && [ -n "$OR" ] || die "讀不到資料夾的實際位置，沒有動任何東西"
  [ "$TR" != "$OR" ] || die "新舊是同一個資料夾，沒有動任何東西"
  # 備份資料夾第一次要搬捷徑時才建（make_global_skill_links 裡）；沒東西要搬就不建
  MGL_BAK=""
  make_global_skill_links "$T" "" "$OR" || fail=1
  # 0.5.x 舊助理的 setup、remember、lesson（新助理沒有同名 skill）：照原地升級的規則收捷徑（見 retire_old_company_links）
  retire_old_company_links "$T" "$OR" "$MGL_BAK" || fail=1
  # 還指著舊助理、但新助理沒有這個 skill 的捷徑：只列出來（上一步已經說過的「你改過的」不重複列；
  #   新助理有的 -custom skill 不建捷徑、指到舊助理的那條 make_global_skill_links 已經提醒過，不重複列）
  for D in $GLOBAL_SKILL_DIRS; do
    for L in "$HOME/$D"/*; do
      [ -L "$L" ] || continue
      case " $RT_KEPT_LINKS " in *" ~/$D/${L##*/} "*) continue ;; esac
      case "${L##*/}" in *-custom) [ -d "$T/000_Agent/skills/${L##*/}" ] && continue ;; esac
      got="$(real_dir "$L")"
      case "$got" in "$OR"/000_Agent/skills/*) left="$left ~/$D/${L##*/}" ;; esac
    done
  done
  [ -n "$left" ] && say "－ 這些捷徑還指著舊助理（新助理沒有同名的 skill），沒動：$left"
  # 地址卡：原本指到舊助理（或沒有、壞掉）→ 改指到新助理；指到別的助理不動
  write_home_card "$T" "$OR"
  write_desktop_ext_config "$T" "$OR"
  check_global_skill_links "$T" || fail=1
  if [ "$fail" = "0" ]; then say "RESULT: OK"; return 0; fi
  say "RESULT: FAIL"; return 1
}

# ---------------- home（01「有舊助理時」使用者說不搬時用）----------------
# 只改地址卡 ~/.buddyos/home：指到另一個還在的助理也改指到 <目標>，讓在別的資料夾叫助理時找到新的。
# 不碰任何助理資料夾（舊助理的檔、排程、skill 捷徑都不動）。最後確認地址卡真的指到 <目標> 才印 RESULT: OK。
do_home() {
  local T="$1" R cur curR
  say "== 地址卡改指到這個助理：${T}"
  is_agent_dir "$T" || die "這裡不是助理資料夾（沒有 000_Agent 或 ${ENV_NAME}）：${T}，沒有動任何東西"
  if [ -z "$HOME" ] || [ ! -d "$HOME" ]; then bad "找不到家目錄（HOME），地址卡沒寫"; say "RESULT: FAIL"; return 1; fi
  write_home_card "$T" "" force
  write_desktop_ext_config "$T" "" force
  R="$(real_dir "$T")"
  cur="$(home_card_value "$HOME/$HOME_CARD_REL")"
  if [ -f "$HOME/$HOME_CARD_REL" ] && [ -n "$R" ] && { [ "$cur" = "$(card_path "$R")" ] || [ "$(real_dir "$cur")" = "$R" ]; }; then say "RESULT: OK"; return 0; fi
  bad "地址卡（~/${HOME_CARD_REL}）沒有指到這個助理"
  say "RESULT: FAIL"; return 1
}

# ---------------- names（只讀，/buddyos-upgrade 用）----------------
# 跟 upgrade 第 5.65 步同一套（scan_old_skill_names），只是不升級：列出使用者自己的檔裡還寫著舊 skill 名字的地方。
do_names() {
  local T="$1" f
  say "== 找舊的 skill 名字：$T"
  [ -d "$T/000_Agent" ] || die "這個資料夾不是助理（沒有 000_Agent），沒有動它"
  scan_old_skill_names "$T"
  [ "$RENAME_N" -gt 0 ] || say "－ 你自己的檔裡沒有舊的 skill 名字"
  printf '%s\n' "$RENAME_FILES" | while IFS= read -r f; do [ -n "$f" ] && say "RENAME_FILE=$f"; done
  say "RESULT: OK"
  return 0
}

# ---------------- diff（只讀，hooks/auto-upgrade.sh 和 /buddyos-upgrade 用）----------------
# 同一個版號重新打包（例：0.9.32-dev 重打好幾次）時，版號比不出差別，改比「升級會換的東西」跟 plugin 範本一不一樣：
#   - 固定檔：跟 upgrade 第 1 步同一份清單（list_fixed，來源是上面的 FIXED_LIST，不另寫一份）、同一個來源對應（src_of：
#     NAME_MAP 的中文安裝名、.tmpl、scripts/ 底下的 . 開頭設定）、同一個比法（cmp -s，一個位元組都要一樣）。
#     固定檔安裝和升級都是原樣複製、不做代換，所以可以直接比原文。資料夾裡沒有 → 算不同（upgrade 會補）。
#   - AGENTS.md：upgrade 只換 START～END 之間（代換），不能整份比；用 merge_agents_block 把範本的基本規則段套進使用者的 AGENTS.md，
#     套完跟現在一模一樣才算相同，使用者自己寫在段外的規則不影響。兩邊起訖標記不是剛好各一個 → upgrade 會停，這裡不比。
#   - 寄出設定 000_Agent/config/outbound-domains.json：跟 pack 預期的內容比（不在、不一樣、有擋下標記 → DIFF_FILE，upgrade 會補寫；
#     見 write_outbound_conf）。這項要叫 Python；找不到 Python 只看在不在。
#   - 不比（升級不會把它們換成跟範本一樣，比了會每次開場都升）：身分牌、.gitignore（只補行）、沒有才補的檔（REPOS.md、999_wiki/index.md…）、
#     使用者的檔（profile、記憶、待辦…）、全域 skill 捷徑、地址卡、Desktop 擴充設定。
#   印：不同的檔一行一個 DIFF_FILE=<相對路徑>，接著 NEEDS_UPGRADE=1（有不同）或 0，最後 RESULT: OK，結束碼 0。
#   比對出錯（cmp 讀不到檔）→ 印 DIFF_ERROR=<相對路徑>、NEEDS_UPGRADE=0、RESULT: FAIL，結束碼 1（呼叫的人一律當「不升級」）。
#   不改任何檔、不建暫存檔（開場 hook 也會叫，要快）；只有寄出設定那項叫 Python（見下面），其他不用。
do_diff() {
  local T="$1" rel rc n=0 err=0 s e s2 e2
  say "== 比對固定檔內容（只讀）：$T"
  [ -d "$SRC" ] && [ -f "$SCR/settings.json" ] || die "找不到範本（${SRC_DIR}），請找維護者"
  [ -d "$T/000_Agent" ] || die "這個資料夾不是助理（沒有 000_Agent），沒有動它"
  while IFS= read -r rel; do
    [ -n "$rel" ] || continue
    if [ ! -f "$T/$rel" ]; then say "DIFF_FILE=$rel"; n=$((n + 1)); continue; fi
    cmp -s "$(src_of "$rel")" "$T/$rel"; rc=$?
    case "$rc" in
      0) ;;
      1) say "DIFF_FILE=$rel"; n=$((n + 1)) ;;
      *) say "DIFF_ERROR=$rel"; err=1 ;;
    esac
  done <<EOF
$(list_fixed)
EOF
  # 寄出設定（比內容）：家裡的設定要跟 pack 預期的一模一樣，
  #   不在、不一樣（例如還是 any-domain-ask、或上次升級留下的擋值）、pack.json 壞了算不出預期、留著「一律擋」標記 → 算不同（要升級）。
  #   預期內容要用 Python 從 pack.json 產生（這是 diff 唯一叫 Python 的地方，探測加產生不到一秒）；
  #   找不到能用的 Python → 只看在不在（沒 Python 時寄出關卡本身也跑不起來、一律擋）。
  local exp_conf
  if buddyos_python_detect >/dev/null 2>&1; then
    if ! exp_conf="$(expected_outbound_conf)" || [ ! -f "$T/$OUTBOUND_CONF" ] \
       || ! printf '%s\n' "$exp_conf" | cmp -s - "$T/$OUTBOUND_CONF" || [ -e "$T/$OUTBOUND_BLOCK" ]; then
      say "DIFF_FILE=$OUTBOUND_CONF"; n=$((n + 1))
    fi
  else
    say "－ 找不到能用的 Python，寄出設定只看在不在"
    if [ ! -f "$T/$OUTBOUND_CONF" ] || [ -e "$T/$OUTBOUND_BLOCK" ]; then say "DIFF_FILE=$OUTBOUND_CONF"; n=$((n + 1)); fi
  fi
  if [ -f "$T/AGENTS.md" ] && [ -f "$SRC/AGENTS.md" ]; then
    s="$(LC_ALL=C grep -c -F "$MARK_START" "$T/AGENTS.md")"; e="$(LC_ALL=C grep -c -F "$MARK_END" "$T/AGENTS.md")"
    s2="$(LC_ALL=C grep -c -F "$MARK_START" "$SRC/AGENTS.md")"; e2="$(LC_ALL=C grep -c -F "$MARK_END" "$SRC/AGENTS.md")"
    if [ "$s$e$s2$e2" = "1111" ]; then
      merge_agents_block "$SRC/AGENTS.md" "$T/AGENTS.md" | cmp -s - "$T/AGENTS.md"; rc=$?
      case "$rc" in
        0) ;;
        1) say "DIFF_FILE=AGENTS.md（基本規則段）"; n=$((n + 1)) ;;
        *) say "DIFF_ERROR=AGENTS.md"; err=1 ;;
      esac
    else
      say "－ AGENTS.md 的基本規則起訖標記不是剛好各一個，沒有比（升級也不會換它）"
    fi
  fi
  if [ "$err" != "0" ]; then
    say "NEEDS_UPGRADE=0"; say "RESULT: FAIL"; return 1
  fi
  if [ "$n" -gt 0 ]; then
    say "－ 有 $n 個檔跟 plugin 裡的不一樣（版號相同也要升級）"; say "NEEDS_UPGRADE=1"
  else
    say "－ 固定檔都跟 plugin 裡的一樣"; say "NEEDS_UPGRADE=0"
  fi
  say "RESULT: OK"
  return 0
}

# ---------------- main ----------------
MODE="$1"
if [ "$MODE" = "relink" ]; then [ $# -eq 3 ] || usage; else [ $# -eq 2 ] || usage; fi
TARGET="$(norm_path "$2")"
[ -n "$TARGET" ] || usage
case "$MODE" in
  install) do_install "$TARGET"; exit $? ;;
  upgrade) do_upgrade "$TARGET"; exit $? ;;
  check)   do_check   "$TARGET"; exit $? ;;
  relink)  OLD_AGENT="$(norm_path "$3")"; [ -n "$OLD_AGENT" ] || usage
           do_relink "$TARGET" "$OLD_AGENT"; exit $? ;;
  home)    do_home "$TARGET"; exit $? ;;
  names)   do_names "$TARGET"; exit $? ;;
  diff)    do_diff "$TARGET"; exit $? ;;
  followup) [ -d "$TARGET/000_Agent" ] || die "這個資料夾不是助理（沒有 000_Agent），沒有動它"
           say "== 升級後要帶著做的事（只讀）：$TARGET"; followup_note "$TARGET"; say "RESULT: OK"; exit 0 ;;
  *) usage ;;
esac
