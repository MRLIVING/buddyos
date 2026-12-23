# BuddyOS：你的個人助理作業系統

- 介紹（影片、安裝步驟、示範對話）：https://mrliving.github.io/buddyos/
- 圖解（8 張圖看懂）：https://mrliving.github.io/buddyos/visual.html

BuddyOS 是給 Claude Code（也能用在 Codex）的個人助理 plugin：在自己電腦上建一個「助理資料夾」，助理住在裡面，幫你記東西、記待辦、早安整理、收工寫日誌、每週回顧。基本規矩跟著 plugin 走，你自己的設定（名字、講話方式、個人規則）放在助理資料夾。

> 這個專案跟其他名字相近的專案（例如別的 BuddyOS、Buddy OS、buddy-os）沒有關係。

版本：0.10.0

## 下載

到 [Releases](https://github.com/MRLIVING/buddyos/releases) 下載：

| 檔案 | 是什麼 | 誰要裝 |
|---|---|---|
| `buddyos-<版本>.zip` | plugin 本體（下面「plugin 能做什麼」列的功能都在這裡） | 不用指令、想用上傳的方式裝 plugin 的人 |
| `buddyos-mcp-<版本>.mcpb` | Claude Desktop 擴充（見下面「擴充能做什麼」） | 想在 Claude Desktop 的一般聊天、Cowork 也叫得到助理的人；只用 Claude Code 不用裝 |

## 安裝

三種裝法：plugin 用第 1 或第 2 種裝一次就好；擴充（第 3 種）是另外選裝的。

**1. 用指令裝（Claude Code，推薦）**

```
/plugin marketplace add MRLIVING/buddyos
/plugin install buddyos@buddyos
```

有新版時在 Claude Code 打 `/plugin`，找到 buddyos 更新。

**2. 上傳 zip**

從 Releases 下載 `buddyos-<版本>.zip`，在 Claude 桌面 App 管理 plugin 的地方選上傳，選這個 zip。有新版時下載新的 zip 再上傳一次。

**3. 裝擴充 .mcpb（選用）**

從 Releases 下載 `buddyos-mcp-<版本>.mcpb`，在 Claude Desktop 的「設定 > Extensions」安裝。不用填設定，擴充會自己找到你的助理資料夾，所以要先用第 1 或第 2 種裝好 plugin、建好助理再裝。

**裝好之後**：在 Claude Code 開一個空資料夾，跟它說「建立助理」（也可以打 `/buddyos-create`），助理會一題一題問、替你寫好設定。之後平常說「助理」就叫得到；plugin 更新後打 `/buddyos-upgrade` 檢查並升級。

**Codex**：這個 repo 根目錄的 `.agents/plugins/marketplace.json` 列了同一個 plugin，照 Codex 加 plugin 的方式加進來後，叫 `$buddyos`。

## plugin 能做什麼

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

## 擴充能做什麼（.mcpb，選用）

plugin 只在 Claude Code、Codex 裡用得到。裝了擴充之後，在 Claude Desktop 的一般聊天、Cowork 裡也能叫助理、記東西。只用 Claude Code 的話不用裝。擴充要 Claude Desktop 開著才能用，網頁版和手機版的 Claude 用不到。

它帶 12 個工具：

| 你想做的事 | 工具 |
|---|---|
| 叫助理：先讀你的資料和個人規則 | `read_rules` |
| 查以前記過的東西 | `search_memory`、`read_note` |
| 看還沒做完的待辦、標做完 | `list_todos`、`complete_todo` |
| 看等你回答的問題、回答它 | `list_questions`、`answer_question` |
| 寫日記（助理資料夾裡有日記資料夾時） | `write_journal` |
| 記東西：建新檔、接在檔尾、改掉一段 | `write_file`、`edit_file` |
| 分不出放哪時先記到「待整理」；記錯的那一筆可以刪掉 | `add_note`、`delete_note` |

它只當助理的「手」：只在助理資料夾裡讀寫、不刪檔、不整份覆寫、只處理文字檔、擋電話和身分證字號這類個資和密碼，也不會在背景另外叫 AI。收工、整理、排程這類要跑程式的事，還是回 Claude Code 做。

## 自己打包（開發者看）

```
cd mcp/buddyos-mcp
npm ci
node build.mjs            # 產生 dist/buddyos-mcp.mcpb
node build.mjs --check    # 解開檢查、跑 smoke 測試
```

| 位置 | 是什麼 |
|---|---|
| `plugins/buddyos/` | plugin 本體（skills、agents、hooks、測試），說明看它的 README |
| `mcp/buddyos-mcp/` | Claude Desktop 擴充的原始碼，說明看它的 README |
| `.claude-plugin/marketplace.json` | Claude Code 的 marketplace |
| `.agents/plugins/marketplace.json` | Codex 的 marketplace |

## 授權與開源

作者：Dio Hsu（[@diohsu](https://github.com/diohsu)）、Mr.Living 居家先生

```
Copyright (c) 2026 Dio Hsu (diohsu)
Copyright (c) 2026 Mr.Living 居家先生
```

- **授權**：MIT（全文見根目錄的 [`LICENSE`](LICENSE)；plugin 的資料夾和 `.mcpb` 裡也各帶一份）。
- **第三方套件**：`.mcpb` 裡打包了別人寫的開源套件，它們的授權聲明在 `.mcpb` 裡的 `THIRD_PARTY_NOTICES.txt`。
- **可以怎麼用**：使用、修改、再發佈、拿去商用都可以，條件是保留原本的版權聲明和授權文字。
- **不提供保證**：照現況提供，不保證適合任何用途；用了出問題，作者不負責。
- **跟同名專案無關**：跟其他叫 BuddyOS、Buddy OS 的專案或產品沒有關係。
- **回報問題**：到這個 repo 的 GitHub Issues 開一張單。
- **歡迎 PR**：歡迎送 Pull Request；要不要合併由維護者決定。
