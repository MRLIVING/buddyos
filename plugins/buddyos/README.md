# buddyos

BuddyOS 個人助理 plugin。

- Claude、Codex 都能用
- 跟其他名字相近的專案（例如其他叫 BuddyOS、Buddy OS 的軟體）無關

## 這是什麼

在自己電腦上建一個「助理資料夾」，助理住在裡面：記東西、記待辦、早安整理、收工寫日誌、每週回顧。基本規矩跟著這個 plugin 走，你自己的設定（名字、講話方式、個人規則）放在助理資料夾。平常說「助理」就叫得到。

## 怎麼裝

在 Claude Code 裝：

```
/plugin marketplace add MRLIVING/buddyos
/plugin install buddyos@buddyos
```

不用指令的話，到 [Releases](https://github.com/MRLIVING/buddyos/releases) 下載 `buddyos-<版本>.zip`，在 Claude 桌面 App 管理 plugin 的地方選上傳。有新版時在 Claude Code 打 `/plugin`，找到 buddyos 更新（用上傳的就下載新的 zip 再上傳一次）。Codex 用同一個 repo（根目錄的 `.agents/plugins/marketplace.json`）。

## 裝完要做的事

1. **建助理**：在 Claude Code 開一個空資料夾，跟它說「建立助理」（也可以打 `/buddyos-create`），助理會一題一題問，替你寫好設定。
2. **升級**：plugin 更新了、或懷疑版本不對，打 `/buddyos-upgrade`，它會先列出要改什麼，你說好才動手。
3. **建立我的辦公室**（選用）：在 Claude 桌面 App 的 Code 分頁、助理資料夾裡說「建立我的辦公室」，助理會幫你做一頁自己的辦公室（私人 Artifact），看你的排程和正在進行的對話在做什麼，每 30 秒自己更新。前提：用 Claude 桌面 App 打開（手機、瀏覽器讀不到）、裝好助理擴充、每人一頁自己的（別人看不到）。之後說「打開辦公室」「辦公室壞了」。

## 功能

平常直接用講的就好（例如說「早安」「收工」「記一下」），助理會自己挑對的功能；下面的指令是想直接叫某個功能時用。標「需要你自己的連接器」的，要先在 Claude 接好你自己的 Gmail、Google 行事曆或 Google Chat；沒接的部分助理會跳過，並跟你說沒讀到。

**建立與升級**

- `/buddyos-create` 建立助理：看你的資料夾狀況安裝，問 6 題建好；也能把舊助理的資料整理進新的。建好之後要接專案、做 skill、接行事曆／信箱／雲端硬碟、搬資料夾或換電腦，也找它。
- `/buddyos-setup` 第一次設定：問稱呼、工作、最想幫忙的事、講話方式、要不要寫日記、助理叫什麼，再帶你備份到自己的 GitHub 私有 repo、用 Obsidian 打開助理資料夾。通常由建立助理接著叫，不用自己打。
- `/buddyos-upgrade` 升級與檢查：plugin 更新了、或懷疑版本不對時，把各處的版本和設定查一遍，一次講一件要你處理的事，你說好才動手。
- `/buddyos-rename` 幫助理改名字：先檢查新名字會不會跟數字、時間、常用詞撞或容易聽錯，你定案才改，改完逐項核對。
- `buddyos-preflight` 建助理前的電腦健檢：建助理、升級時自動跑，查電腦缺什麼、能幫忙裝的幫忙裝，不用自己叫。

**每天的節奏**

- `/buddyos-morning` 早安整理：今天的行程、重要的未讀信、還沒做完的待辦、有幾題等你回答，最後建議今天先做什麼。行程和信需要你自己的連接器（Google 行事曆、Gmail）。
- `/buddyos-wrapup` 收工：整理今天、標做完的待辦、寫日誌，把這場被糾正的事記成規則。
- `/buddyos-journal` 寫日記：一次問一題陪你寫今天的心得，存進助理資料夾。
- `buddyos-daily-log` 每小時日誌：由排程每小時自動跑，讀你和助理的對話紀錄，在當天日誌加摘要、更新專案名片，再備份到你自己的 GitHub。不用自己叫。
- `/buddyos-schedules` 排程：建好每小時日誌、每週回顧、早安整理、每小時整理訊息這幾個自動排程，也能建、改、關任何排程，或設「週四三點提醒我」這種只響一次的提醒。

**記東西與待辦**

- `/buddyos` 叫助理：照你自己的規則回答、查你以前記過的東西。平常說「助理」就是它。
- `/buddyos-remember` 記東西：你說「記下來」，或糾正做法、交代事情、講只有你知道的事、說資料放在哪時，助理判斷該記什麼、放哪裡，記完說一句記在哪。
- `/buddyos-todo` 待辦：記一件待辦、標做完、改成「等某人回」、對帳（有哪些過期、在等誰）、整理。
- `/buddyos-names` 查人名：把同事的名字、叫法、英文名、綽號、逐字稿錯字對到正確的人；對不上就標「待確認」，不亂猜。
- `/buddyos-project-card` 專案名片：每個專案一張名片，記「東西放在哪」和「現在的狀態」，日誌和記東西時會順手更新。

**問你的問題**

- `/buddyos-ask-god` 等你回答的問題：助理要你拍板的事一題一張，排在一起等你有空回答；說「有什麼要問我的」就一題一題列出來，你的答案會寫回相關的地方。

**整理與回顧**

- `/buddyos-lesson` 單場回顧：把這場對話被糾正、來回好幾輪才講清楚的地方，整理成 0～3 條以後要照做的規則，先給你看再寫進去。
- `/buddyos-weekly` 每週回顧：整理最近 7 天做了什麼、被糾正了什麼、建議加的規則和可以做成 skill 的事，也列出可以瘦身的規則（只列不改）。
- `/buddyos-memory-tidy` 記憶整理：把日誌裡重要的事收進長期記錄、到期的資料重新查證、合併重複、處理說法打架；只新增和搬動，不刪檔。
- `/buddyos-wiki-lint` wiki 整理：照顧整理好的知識庫（決策、概念、人和工具、專案），修過時的句子和斷掉的連結，挑值得收進去的主題問你。

**會議與訊息**

- `/buddyos-incoming` 整理收進來的訊息：讀 Gmail 和 Google Chat 的新訊息，挑出別人交代你的事記成待辦、講定時間的會議先建成行事曆草稿、對方回了你在等的事就接上。只讀不回。需要你自己的連接器（Gmail、Google Chat、Google 行事曆）。
- `/buddyos-meeting` 建會議：換算日期、查以前談過的時間和議程、照過去同類會議的格式、查重複、加 Google Meet，受邀人對成全名，你確認了才寄出。需要你自己的連接器（Google 行事曆）。

**辦公室**

- `/buddyos-office` 我的辦公室：把你的排程畫成像素辦公室裡的員工、正在進行的對話是會議室裡的臨時工，每 30 秒自己更新。只在 Claude 桌面 App 用，要先裝擴充（.mcpb）。

**回報問題**

- `/buddyos-feedback` 回報問題或求助：一次問一題，整理成一張回報單、預覽給你確認；回報單會存成你電腦裡的檔，請貼到這個 repo 的 [GitHub Issues](https://github.com/MRLIVING/buddyos/issues)。

## 擴充（buddyos-mcp）

想在 Claude Desktop 的一般聊天、Cowork 也叫得到助理，要另外裝「助理擴充」`buddyos-mcp`（`.mcpb` 檔）：到 [Releases](https://github.com/MRLIVING/buddyos/releases) 下載 `buddyos-mcp-<版本>.mcpb`（或在這個 repo 的 `mcp/buddyos-mcp/` 跑 `npm ci` 再 `node build.mjs` 自己打包），在 Claude Desktop 的設定 > Extensions 安裝。它能做什麼見 `mcp/buddyos-mcp/README.md`。Claude Code、Codex 本來就直接讀寫助理資料夾，記東西用不到它；終端機的 Claude Code 也借得到 App 裝好的這一份（plugin 自己帶 `.mcp.json` 和啟動檔 `scripts/ext-launch.mjs`，不另外裝、不複製）：要先在 Claude App 裝好、打開擴充，電腦要有 node 18 以上；App 的 Code 分頁裡不會多出第二份。辦公室頁也靠它讀本機的點名資料。

## 預設設定

設定值在 `pack/pack.json`：

- 寄出關卡不分網域：你在看的對話裡，每次寄出、分享、邀請都跳確認框；排程一律擋。Codex 沒有確認框：你在場時，收件人寫清楚的寄信和回信直接放行（助理會先在對話裡給你看收件人和內容），轉寄、分享、邀請一律擋。例外：白名單的 Chat 對話不跳框直接發（排程也可以）；建或改草稿不會寄出，直接放行。
- 查人名只讀你自己的 `200_Reference/人名對照.md`。
- 回報問題（`/buddyos-feedback`）沒有設定回報的地方：整張單存成本機檔，請貼到這個 repo 的 GitHub Issues；整理訊息的判錯摘要不自動送出。
- 時間用電腦的時區。

## 開發（維護者看）

| 位置 | 是什麼 |
|---|---|
| `skills/`、`agents/`、`hooks/` | plugin 本體 |
| `pack/pack.json` | 這個版本的設定值 |
| `tests/` | 測試。Python 的在 repo 根目錄跑 `python3 plugins/buddyos/tests/<組>/test_*.py -v`，都只在暫存資料夾跑；輸入框上方提示的在 `tests/mods/`，跑 `claude plugin test plugins/buddyos` |
| `scripts/skill_calls.py` | skill 互相引用的矛盾檢查（A 叫 B、B 的「不適用」卻寫了 A） |
| `../../mcp/buddyos-mcp/` | Claude Desktop 助理擴充的原始碼，說明看它的 README |
| `.mcp.json`、`scripts/ext-launch.mjs` | 終端機的 Claude Code 借用 Claude App 裝好的助理擴充：在終端機才開，找 App 裝的那份；App 裡、沒裝、停用、node 不到 18 時只給一個回白話原因的工具 |

## 作者與授權

作者：Dio Hsu（[@diohsu](https://github.com/diohsu)）、Mr.Living 居家先生

授權：MIT，全文見同資料夾的 [`LICENSE`](LICENSE)。
