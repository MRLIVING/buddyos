# 08 用 Codex 開同一個助理：檢查與排錯（進階、選配）

## 目錄

- 一句話 · 為什麼兩邊能共用 · 跑完你會得到什麼 · 怎麼開始
- 給 AI 的執行規則（9 項健檢）· 待驗（寫給維護者）
- 常見問題

## 一句話

install 已經把 Codex 要的設定放好，同一個助理資料夾 Claude、Codex 都能開。這份是**進階功能**，只給工程使用者，一般使用者**不用看**：Codex 那邊好像沒反應（不認得你、沒擋刪檔、hook 沒作用、被檔案工具擋下來）時，照下面 9 項的表一項一項檢查整個 Codex，只讀不改。觸發詞：「Codex 沒反應」「Codex 讀不到」「Codex sync」「檢查 Codex」「ChatGPT 那邊缺什麼」。

## 為什麼兩邊能共用

規則只有一份 `AGENTS.md`，兩邊都讀；自動跑的小程式也只有一支，兩邊的 hook 都叫它。各自不一樣的只有「怎麼接上」的那幾個設定檔。

```
            ┌── Claude：CLAUDE.md（@AGENTS.md）、.claude/settings.json、
            │            .claude/commands（/wrapup、/journal、/weekly-review、/morning）、
            │            家目錄 ~/.claude/skills/<skill 名>（捷徑 → 000_Agent/skills/<skill 名>）
AGENTS.md ──┤
            └── Codex ：直接讀 AGENTS.md、.codex/hooks.json、.codex/rules/buddyos.rules、
                         .codex/config.toml、家目錄 ~/.agents/skills/<skill 名>（捷徑 → 同一處）
hook 程式（兩邊共用）：000_Agent/scripts/hooks/agent-hook.sh
安全關卡（兩邊共用）：000_Agent/scripts/hooks/safety-gate.sh（Claude 先看它最後一行是結尾標記才直接叫，不完整就改叫 agent-hook.sh pretool（照樣擋）；Codex 叫 agent-hook.sh pretool codex，由它轉交）
寄出關卡（兩邊共用，Codex 叫 outbound-gate.sh codex）：000_Agent/scripts/hooks/outbound-gate.sh ＋ outbound_gate.py
skill 母版（兩邊共用）：000_Agent/skills/<skill 名>/
```

（來源：`scripts/install.sh` 開頭註解、`scripts/codex-hooks.json`。）

| 東西 | Claude | Codex |
|---|---|---|
| 規則 `AGENTS.md` | 透過 `CLAUDE.md` 讀 | 直接讀 |
| 開場要讀的 3 個檔（`user.md`、`soul.md`、`MEMORY.md`）；日誌用到才讀 | `AGENTS.md`「開場先讀」叫它開場自己讀 3 個檔、日誌用到才讀（開場 hook 不餵整份檔案；只帶 2000 字內的「近期重點」：最近 3 份日誌標【高】的條目〔同一天有「取代 HH:MM」的那個時段待辦不帶；寫日誌的 `buddyos-daily-log` 第 7 步、`buddyos-wrapup` 第 3 步會寫這個標記〕；不再帶記憶整理的「要問主人的」，改成另一句「Ask_God 有 N 題沒答」〔只數檔〕） | 一樣：照「開場先讀」自己讀，不用信任也有效；近期重點由 `start codex` 帶（同一段程式，要信任 hook 才會跑）。`AGENTS.md` 已經沒有 `@` 匯入（Codex 本來就不展開） |
| 助理擴充（Claude App 裝的「BuddyOS 個人助理」） | Claude App 的 chat、Cowork、Code 分頁用 App 裝的；終端機的 Claude Code 由 plugin 的 `.mcp.json`＋`scripts/ext-launch.mjs` 借用同一份（只給工具，App 要裝好擴充 0.9.30 以上、要有 node 18 以上） | 沒有（Codex 不讀 plugin 的 `.mcp.json`〔推的，沒實測〕；啟動檔就算被開到，沒有 `CLAUDE_CODE_ENTRYPOINT` 也不開工具） |
| skills | 家目錄 `~/.claude/skills/<skill 名>` 捷徑，每個 skill 一條 | 家目錄 `~/.agents/skills/<skill 名>` 捷徑，每個 skill 一條（都指到助理資料夾的 `000_Agent/skills/<skill 名>`；在別的資料夾開也看得到；名字以 `-custom` 結尾的不建） |
| 開場提醒（每週回顧、索引變長）、每則訊息的記憶提醒 | `.claude/settings.json` 的 hook（記憶提醒在送訊息時〔UserPromptSubmit〕帶，`MEMORY.md` 有「今天要改：」那行時多帶一句；對話結束〔SessionEnd〕只是備援存檔） | `.codex/hooks.json` 的 hook（**要信任才會跑**；同上，狀態另存 `.codex/hooks/state/`） |
| 每小時寫日誌摘要、自動存檔、每週回顧、早安整理、整理訊息排程（記憶整理、wiki 整理 不預設排程，說觸發詞才跑） | Claude 桌面版的排程（第一次在助理資料夾開對話時，開場 hook 請助理照 `000_Agent/workflows/schedules.md` 建） | Codex 桌面版有內建排程（automation，側邊欄 Scheduled，時間用 RRULE）：`start codex` 在「排程：」空的時候提醒助理照 `schedules.md` 的「Codex 路徑」（`buddyos-schedules` 的 `references/codex-and-fallback.md`）建；Codex CLI／IDE 沒有 Scheduled，找不到工具就請使用者到桌面版手動建，「排程：」寫「Codex 待手動建」。沒建好時，日誌摘要在說「收工」時寫，每週回顧靠開場提醒；在 Claude 那邊建好的排程會連 Codex 的對話紀錄一起讀（待驗） |
| 每小時推到 GitHub 備份（用備份程式） | 每小時日誌排程跑 `bash 000_Agent/scripts/backup.sh`（`daily-log.md` 第 4.5、10 步；`.claude/settings.json` 只允許這支的四種固定寫法；AI 直接 `git push` 推助理資料夾一律擋〔hook 整句判斷，判斷不出推哪個 repo 也擋〕，推別的專案一般 push 放行、force 這類照擋〔hook、settings.json、`.codex/rules/buddyos.rules`〕；推到網址或路徑不擋，靠規矩）；接備份照 `safety.md`「備份到 GitHub」（`gh` 建私有 repo、用 `backup.sh init` 記下 `000_Agent/.backup-repo`） | 一樣：Codex 的每小時排程照同一份 `daily-log.md` 跑同一支程式（`.codex/rules/buddyos.rules` 沒有另外放行它，照 Codex 自己的核准設定）。待驗：Codex 預設沙盒可能沒有網路、推不上去；推不上去只在日誌寫一句、不擋別的，不另外放寬沙盒。在 Codex 裡接備份（`gh auth login --web` 背景執行讀代碼）也還沒驗 |
| 每小時日誌沒新對話就用程式先結束 | 指路檔 `daily-log.md` 第 0 步先跑 `bash 000_Agent/scripts/daily-log/has-new.sh "<位置>"`（Windows 用 PowerShell、沒有 bash 時改跑同一套的 Python 版 `has-new.py`）：印 `NONE` 就由程式補推備份、更新 `.last-log` 後結束，不叫 skill、不讀規矩；印 `RUN` 才叫 `buddyos-daily-log`。`.claude/settings.json` 放行跑它（排程跑時不跳權限視窗）、禁止改寫它 | 一樣跑同一支程式（它也看 `~/.codex/sessions`，跳過 `thread_source` 是 subagent／guardian_review／automation 的）。`.codex/rules/buddyos.rules` 沒有另外放行它，照 Codex 自己的核准設定；Codex 排程無人值守時會不會卡在核准，待驗 |
| 對話 context 快滿時提醒「收工」 | `.claude/settings.json` 的 hook（UserPromptSubmit） | `.codex/hooks.json` 的 hook（UserPromptSubmit，**要信任才會跑**；百分比照 Codex 畫面「% context left」的算法，狀態另存 `.codex/hooks/state/ctx-remind`） |
| 對話被壓縮後接續 | `.claude/settings.json` 的 hook：壓縮後（PostCompact，`agent-hook.sh postcompact`）把壓縮摘要存成 `000_Agent/memory/compact/<日期>-<對話前 8 碼>.md`；壓縮後的開場（SessionStart 來源 compact）提醒先讀 `100_Todo/handoffs/` 最新一份交接檔 | 沒接（`.codex/hooks.json` 沒加 PostCompact；Codex 有沒有對應事件沒查） |
| 指令執行前攔刪檔 | hook ＋ settings.json 的封鎖清單（也擋 Edit／Write 改備份程式、待辦程式 `todo.py`／`FORMAT.md`、`.backup-repo`、hook、`.claude/settings.json`） | hook（也攔改檔工具刪檔；也攔 apply_patch 改上面這幾個安全檔（含待辦程式），另外攔 apply_patch 改 `.codex/hooks.json`、整個 `000_Agent/config/`、`000_Agent/logs/`）＋ `.codex/rules/buddyos.rules`（**要信任才有效**） |
| 寄出關卡：連接器寄信、轉寄、建草稿、發 Chat、分享、行事曆邀請執行前把關 | `.claude/settings.json` 的 hook（PreToolUse，matcher 收連接器工具名尾巴是寄出類的）叫 `outbound-gate.sh`：排程一律擋（白名單 Chat、建草稿和改草稿、沒有受邀人的行程例外，參數要完全是 Google 連接器的長相）、有人在場跳確認框（不分網域，外部信箱也能寄；白名單 Chat、建草稿和改草稿直接放行，外部收件人照填）、公開分享和看不到收件人的直接擋（寄出設定讀 `000_Agent/config/outbound-domains.json`，不在、讀不到或格式不對一律擋，理由 `config_unreadable`）、每次記 `000_Agent/logs/outbound/`；hook 設 `onFailure: "block"`（Claude Code 逾時也擋）。已知限制：白名單和紀錄沒有作業系統層保護，安全關卡只擋終端機指令直接寫這兩處（整個 `000_Agent/config/`、`000_Agent/logs/` 資料夾） | `.codex/hooks.json` 的 hook（PreToolUse，matcher 只收寄出類連接器：Codex 內建連接器在 hook 看到的名字是 `mcp__codex_apps__gmail__send_email` 這種，`gmail_send_email` 單底線也認）叫 `outbound-gate.sh codex`（**要信任才會跑**）。**Codex 不能跳確認框**（PreToolUse 不支援 ask）。有人在場（確認得出來）、參數長相認得、收件人寫清楚的寄信和回信**直接放行**，不分網域（理由 `codex_any_domain_mail`；有設組織網域時只放行收件人全是組織網域的，理由 `codex_org_mail`），所以助理寄之前一定要先在對話裡給使用者看收件人和內容、得到同意。轉寄、寄出草稿、分享、改 ChatGPT Space／頁面的分享名單（`chatgpt_space` 的 `update_space_sharing`、`update_page_sharing`）、改 Sites 網站誰能看、分享外掛、分享寵物（`sites` 的 `update_site_access`〔舊名 `update_access`〕、`plugin_creator` 的 `share_plugin`、`pets` 的 `share_pet`）、雲端檔案留言（`google_drive` 的 `bulk_update_file_comments`，會寄通知）、建有受邀人的行程、改行程、回邀請**一律擋**，請使用者自己到 Gmail／雲端硬碟／行事曆操作，或改在 Claude 的助理對話做；排程（判斷不出也算）寄信、回信也擋。原本的放行例外照樣放行：白名單 Chat、建草稿和改草稿（外部收件人照填）、自己行事曆沒有受邀人的行程（Codex 版另外不能開自動拒絕邀請）。擋法是 exit 2＋理由（2026-11-23 用 Codex 0.166.0 在 維護者的助理資料夾實測，`bypassPermissions` 也擋得住）；理由第一句是「【寄出關卡】已擋下，不要重試或換方法繞過。」，整段壓在 1000 位元組內、在 UTF-8 字元邊界截斷（Codex 給模型看的擋下訊息曾被切壞中文）。程式不在、出錯、沒輸出、超過啟動器自己的 20 秒總時限 → 一樣 exit 2。排程判斷 metadata 優先：對話紀錄（rollout）的 `thread_source` 是 `automation` → 排程、`subagent` → 照 `parent_thread_id` 找主對話、`user` → 有人在場（訊息文字蓋不過）；只有完全沒有 `thread_source` 的舊紀錄才看第一則訊息「Automation:」；判斷不出照排程處理。稽核紀錄多一個 `client: "codex"`。終端機指令直接覆寫 `.codex/hooks.json`、`.codex/config.toml` 由安全關卡擋。已知限制：Codex 沒有 `onFailure`，hook 本身跑不起來（bash 不在）時會不會照樣執行工具沒驗；Windows 的 `commandWindows` 沒實測 |
| 叫固定流程（收工、寫日記、每週回顧、早安） | 打 `/wrapup`、`/journal`、`/weekly-review`、`/morning`（`.claude/commands/`），或講觸發詞；都是用 Skill 叫 plugin 對應的 skill（`buddyos-wrapup` 這類）：叫 `buddyos:<名>`，叫不到才說 plugin 沒裝或沒開。在助理資料夾外講也一樣，在那場對話直接做（路徑加助理資料夾位置當前綴），不用 SendMessage 轉給別的 session | 講觸發詞（「收工」「寫日記」「每週回顧」「早安」），助理叫 `$<名>`；Codex 沒有 `.claude/commands/` 這種指令。在助理資料夾外講也一樣，在那場對話直接做 |
| 關掉內建記憶 | 不關（Claude Code 內建記憶照常開著；`AGENTS.md`「當下就記」要助理把記憶寫進助理資料夾） | `.codex/config.toml` 的 `[features] memories = false`（**要信任才有效**） |

## 跑完你會得到什麼

- 一張健檢表：每一項 ✓／✗、證據（哪個檔、哪一行）、建議怎麼修。
- 沒有任何檔案被改。要修的，助理列出來，你說好才另外動手（多半是「打 `/buddyos-upgrade`」或「在 Codex 裡信任 hook」）。

## 怎麼開始

在助理資料夾開 Claude 或 Codex，說上面任一個觸發詞，或直接說：

```text
我的助理在 Codex 裡好像沒作用，請照 08 幫我做健檢：只讀、不改任何檔案。
```

## 給 AI 的執行規則

1. **全程唯讀**。只看、不改、不建捷徑、不裝東西、不信任任何東西（信任要使用者自己按）。
2. 先跑一次檢查：`bash "<skill 資料夾>/scripts/install.sh" check "<助理資料夾>"`（skill 資料夾 = SKILL.md 給的路徑；在 Codex 裡沒被換掉時，就是 SKILL.md 所在的資料夾）。有 ✗ → 建議使用者打 `/buddyos-upgrade`（Codex 是 `$buddyos-upgrade`），升級會補上缺的 Codex 設定與家目錄的 `~/.agents/skills/<skill 名>` 捷徑。
3. 再照下表一項一項看，每項寫：現況、證據、建議。

| # | 檢查什麼 | 怎麼看 | ✗ 的時候 |
|---|---|---|---|
| 1 | Codex 有沒有信任這個資料夾 | 問使用者：第一次開時有沒有按信任。不要自己去讀或改 `~/.codex/config.toml` | 沒信任 → `.codex/` 底下全部不載入（hook、規則、關記憶都失效，而且**不會有任何提示**）。請使用者在 Codex 信任這個資料夾 |
| 2 | 5 支 hook 有沒有各自信任 | 請使用者在 Codex CLI 打 `/hooks`，看開場、結束、指令檢查、檢查寄出（寄出關卡）、context 提醒 5 支的狀態（Codex app 的畫面待驗） | 沒信任或「待審」→ 請使用者按信任。**升級之後 hook 設定（`.codex/hooks.json`）改了，要再信任一次**（Codex 的信任只認 hooks.json 那一條的設定內容；只換 hook 程式不用重新信任，查證過 Codex 0.159.2 原始碼） |
| 3 | 認不認得你 | 開新對話問「我是誰？你叫什麼？」 | 答不出來 → 看它開場有沒有照 `AGENTS.md`「開場先讀」讀 3 個檔（這項跟 hook 信任無關；hook 有沒有跑看第 4 項） |
| 4 | hook 有沒有跑 | 開一場新對話、送一則訊息，請助理說有沒有收到「（記憶提醒）」開頭那句（送訊息時 hook 帶進來的） | 沒有 → 第 1、2 項 |
| 5 | 刪檔有沒有被擋 | 請使用者自己判斷要不要試；要試就叫助理跑 `rm 100_Todo/README.md`，應該被擋、檔案還在 | 沒擋 → 第 1、2 項；只靠規則擋時，換個寫法（例如 `git push origin main --force`）規則比不到，要靠 hook。在助理資料夾跑 `git push origin HEAD` 應該被 hook 擋（助理資料夾只能用備份程式推），規則（`.codex/rules/buddyos.rules`）本來就不擋一般 push；`git -C <別的專案> push` 一般 push 放行，不算沒擋 |
| 6 | skills 看不看得到 | Codex 打 `/skills` 或 `$`，看得到 `buddyos-setup`、`buddyos-remember`、`buddyos-lesson` | 看不到 → check 的全域 skill 捷徑那幾行（家目錄 `~/.agents/skills/<skill 名>` 有沒有、指到哪）：不在 → 升級會補；壞掉（指到不存在的地方）→ check 列 ✗，升級會自動搬進備份夾重建；被別的東西佔住 → 升級不動它、印 `－`；Windows 捷徑還沒實測 |
| 7 | Codex 的「檔案工具」讓不讓讀助理資料夾（使用者有在 `~/.codex/config.toml` 設 `[mcp_servers.filesystem]` 白名單才會發生） | 請使用者開新對話說「早安」：讀得到 `user.md`、今日日誌就通；回「檔案工具拒絕讀取／不在允許讀取的目錄內」→ ✗（助理會照規矩停下來；這時 hook 信任、`AGENTS.md` 都沒問題，別往那邊查）。不要自己去讀或改 `config.toml` | 請使用者自己把助理資料夾（要核對的專案資料夾，如 `.pa-work` 所在，也一併）的絕對路徑加進該白名單的 `args` 清單，底下子資料夾都算；改完**完全關掉 Codex 再開**才生效。沒設這個白名單的使用者不會遇到 |
| 8 | Codex 內建記憶有沒有關（`AGENTS.md` 規定記憶只寫進助理資料夾；Codex 全域設定開著 `memories` 就會另外偷記一份） | 只看 `~/.codex/memories`（和 `~/.codex/memories_v2`）資料夾的**修改時間**，不讀裡面的內容、不讀 `config.toml`；再請使用者看 Codex 設定裡記憶開關是開還是關（畫面位置待驗）。修改時間是最近幾天、而且使用者沒關 → ✗（專案層 `.codex/config.toml` 的 `memories = false` 只在信任這個資料夾、且全域沒蓋過它時才有效，所以光有那行不代表關了） | 請使用者自己在 Codex 設定關掉記憶，或確認第 1 項已信任；關掉後開新對話、再看資料夾修改時間有沒有停止更新。AI 不替使用者關，也不刪 `~/.codex/memories` 裡的東西（要清走垃圾桶那套，使用者說好才搬） |
| 9 | 排程有沒有建 | 看 `000_Agent/memory/MEMORY.md` 的「排程：」那一行（建好／Codex 待手動建／空的），再請使用者看 Codex 桌面版 Scheduled 清單有沒有 `daily-log-<代號>`、`weekly-review-<代號>`、`morning-<代號>`、`incoming-<代號>`（每小時整理訊息；CLI／IDE 看不到這個清單） | 空的或「待手動建」→ 請助理照 `schedules.md` 的「Codex 路徑」（`references/codex-and-fallback.md`）建，或照它給的卡片到 Scheduled 手動建；MEMORY 寫建好但 Scheduled 沒有 → 以 Scheduled 為準、請助理重建（只有前兩個、缺早安整理 → 請助理照 `schedules.md`「升級時補建早安整理」補；缺每小時整理訊息 → 說「建排程」，已經有的不會重建、只補沒有的） |

4. 建議要修的，一次最多列 3 項給使用者決定，他說好才另外動手。
5. 查不到、不確定的就說不確定，附官方文件來源（Codex 文件：hooks、rules、agents-md、build-skills、config-reference），不要猜。
6. 禁區：不刪檔（照 刪檔的規矩（safe-delete，見 SKILL.md「參考檔一覽」））；token、密碼、Codex 的登入檔（`~/.codex/auth.json`）不讀不複製；不改使用者自己的 `~/.codex/config.toml`；正式機只查不改。

### 待驗（寫給維護者）

- Windows：`.codex/hooks.json` 的 `commandWindows` 寫成 `C:\PROGRA~1\Git\bin\bash.exe …`（Git for Windows 預設位置的短路徑，cmd 和 PowerShell 都能跑）。沒在 Windows 跑過；Git 裝在別處或關掉短檔名就會失效。
- Windows：Codex 在 Windows 用 PowerShell 跑指令。指令規則裡擋了 `powershell`／`pwsh`／`cmd`；如果 Codex 把自己的外殼也拿來比對，會變成所有指令都被擋。實測若發生，把 `buddyos.rules` 最後那條拿掉。
- Windows：每小時日誌、每週回顧找對話紀錄、列檔改叫 `buddyos-daily-log` 的 `scripts/chatlog.py`（不用 grep、find、sed、touch、date -r、cp -p、ls -d、wc -m，PowerShell 也能跑；Windows 把 `python3` 換成 `py` 或 `python`）。每小時日誌第 0 步的 `has-new.sh` 在 PowerShell 改跑同資料夾的 `has-new.py`（`py 000_Agent/scripts/daily-log/has-new.py "<位置>"`；NONE 時補推備份要找得到 Git Bash，找不到就跳過補推）。Mac 實測輸出跟原本的指令、has-new.sh 一樣；Windows 的 Codex 用 PowerShell 跑這兩支還沒實測。
- Codex app 信任資料夾、信任 hook 的畫面在哪、按鈕叫什麼。
- Codex 內建排程（automation）在對話裡的工具名稱與參數（第三方資料提到 `automation_update`、`automation_list`，未驗）、能不能從對話列出、停用／啟用現有排程。
- Codex 排程在 Windows 能不能跑；排程無人值守時用預設沙盒，讀寫助理資料夾、`git commit` 能不能成功；每小時備份（`bash 000_Agent/scripts/backup.sh`）在沙盒沒有網路時會失敗，目前做法是程式自己在日誌寫一句、不放寬沙盒；Codex 無人值守時跑這支程式要不要核准也還沒驗。
- Codex 排程自己跑的對話有沒有類似 `<scheduled-task` 的標記：`daily-log.md` 跳過排程對話、`agent-hook.sh` 的 prompt 分支與 end 分支都靠這個標記，Codex 沒有的話排程對話會被當成使用者的對話，會被塞記憶提醒、結束時多存一個存檔點。
- `schedgate`（建、改排程前要先讀 schedules.md）只擋 Claude 的 `scheduled-tasks`；Codex 的排程工具名未驗，所以還沒加擋。
- 一次性提醒（「週四三點提醒我…」）：Codex 排程能不能只跑一次沒驗，所以 Codex 不建，照 `buddyos-schedules`「一次性提醒」（`references/one-time-reminder.md`）第 7 步走退路：待辦照記、內文註明「提醒排程沒建」、期限寫進 `due`（早安整理會列）。
- 記憶整理、wiki 整理 不預設建排程（0.9.0～0.9.7 會建 `memory-tidy-<代號>`、`wiki-lint-<代號>`），Codex 一樣不建；使用者說「整理記憶」「整理 wiki」才跑。
- Codex 跑待辦程式（`python3 000_Agent/scripts/todo/todo.py …`）：`.codex/rules/buddyos.rules` 沒有特別放行，可能每次跳核准；Windows 的 Codex 叫 `py`／`python` 有沒有問題，沒驗。

## 常見問題

**Q：Codex 能建「我的辦公室」嗎？**
不能。辦公室（`buddyos-office`）的頁面是 Claude 的 Artifact，只能在 Claude 桌面 App 的 Code 分頁說「建立我的辦公室」來建、在 Claude 桌面 App 打開；人資點名程式也只數 Claude 的對話，Codex 的對話和排程不會出現在辦公室裡。

**Q：一定要用 Codex 嗎？**
不用。只用 Claude 的話，這份完全可以跳過；多出來的 `.codex/` 和家目錄的 `~/.agents/skills/` 捷徑放著不影響 Claude。

**Q：兩邊同時開同一個資料夾會怎樣？**
可能互相改到同一個記憶檔。建議同一時間只開一邊。

**Q：為什麼沒信任的時候助理還認得我？**
`AGENTS.md` 不管有沒有信任都會讀，裡面「開場先讀」會叫它開場先自己讀你的資料。但 hook、指令規則、關記憶設定都要信任才有效，所以「認得你」不代表攔截有在跑。

**Q：升級之後要做什麼？**
升級有換到 `.codex/hooks.json`（升級訊息會提醒）時，Codex 會把改過的那幾條 hook 標成待審、先不跑。打 `/hooks` 再信任一次（升級到有寄出關卡的版本時，新的「檢查寄出」也要按信任，不然 Codex 裡寄出類動作沒有程式把關）。只換 hook 程式（`agent-hook.sh`、`safety-gate.sh`、`outbound-gate.sh`、`outbound_gate.py`）不用。
