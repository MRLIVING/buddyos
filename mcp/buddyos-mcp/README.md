# buddyos-mcp

BuddyOS 個人助理的 Claude Desktop 擴充（本機 MCP server，打包成 `buddyos-mcp.mcpb`）。

## 這是什麼、誰要裝

助理平常住在「助理資料夾」，在 Claude Code、Codex 裡開這個資料夾時，助理會直接讀寫裡面的檔。但在 Claude Desktop 的一般聊天、Cowork 裡，Claude 碰不到你電腦上的檔，叫不到助理。裝了這個擴充，這些地方也能叫助理、記東西、查記憶、看待辦、回答問題、寫日記。

- **只用 Claude Code（或 Codex）的話不用裝**：它們本來就直接讀寫助理資料夾。
- 要 Claude Desktop 開著才能用；網頁版和手機版的 Claude 用不到本機的擴充。
- 它用 Claude Desktop 自己帶的 node，電腦不用另外裝 node。
- 要先用 plugin 建好助理資料夾，擴充才找得到東西。

## 功能（12 個工具）

| 你想做的事 | 工具 | 說明 |
|---|---|---|
| 叫助理 | `read_rules` | 說「助理」「記一下」時第一步：讀你的資料和個人規則，回一組通行碼；會改檔的工具都要帶這組通行碼，沒讀過規則就寫不進去 |
| 查以前記過的東西 | `search_memory`、`read_note` | 先用關鍵字在記憶、待辦、參考資料、專案裡找，再讀整份檔 |
| 看待辦、標做完 | `list_todos`、`complete_todo` | 列出還沒做完的待辦；做完的搬進封存、重產總表 |
| 看和回答等你拍板的問題 | `list_questions`、`answer_question` | 列出還沒答的題（有期限的排前面）；答完寫上答案、搬進封存 |
| 寫日記 | `write_journal` | 寫進當天的日記檔，同一天只往後補；助理資料夾裡有日記資料夾才寫 |
| 記東西 | `write_file`、`edit_file` | 照 plugin 的記東西規則，把內容寫到該放的地方：建新檔、接在檔尾、換掉或拿掉一段 |
| 分不出放哪時先記下 | `add_note` | 先記到「待整理」，之後由助理歸檔 |
| 刪掉記錯的一筆 | `delete_note` | 只刪「待整理」裡那一筆，先核對標題才動 |

規則只有一套：記什麼、放哪、格式全照 plugin 的 buddyos-remember skill 與 buddyos skill 的 `rules/`。這個擴充只當「手」，只守硬性安全線：只在助理資料夾裡、不碰隱藏檔與 .git、不刪檔（做完的待辦是搬進封存）、不整檔覆寫、只處理文字檔、擋個資和密鑰、大小上限、原子寫入。它不會在背景另外叫 AI。收工、整理、排程這類要跑程式的事，還是回 Claude Code 做。

原始碼在這個 repo 的 `mcp/buddyos-mcp/`，跟 buddyos plugin 一起發版。

## 時區

寫日記的「今天」、待整理每一筆的時間用 `manifest.json` 的 `server.mcp_config.env.BUDDYOS_TIMEZONE`：預設是 `system`（電腦的時區）。要固定某個時區就改成時區名（例：`Asia/Taipei`），重打包。`node build.mjs --check-config` 會檢查它跟 plugin 的 `pack/pack.json` 的 `timezone` 一致（`pack.json` 的 `timezone` 空字串對應 `system`）。

## 打包、安裝

```
npm ci                     # 第一次先裝依賴（esbuild、SDK、zod）
node build.mjs             # 打包 dist/buddyos-mcp.mcpb（用 npx @anthropic-ai/mcpb 驗證、打包，要網路）
node build.mjs --check     # 解開打好的 .mcpb，對包裡的 server 跑 smoke 測試
```

裝：到 [Releases](https://github.com/MRLIVING/buddyos/releases) 下載打好的 `buddyos-mcp-<版本>.mcpb`（或用上面的指令自己打包出 `dist/buddyos-mcp.mcpb`），在 Claude Desktop 設定 > Extensions 安裝。不用填設定：擴充自己找助理資料夾（讀建助理時寫的地址卡 `~/.buddyos/home`）；一台電腦有好幾個助理、要指定時才填「助理資料夾」。

### 終端機的 Claude Code 借用這一份

buddyos plugin 根目錄的 `.mcp.json` 在終端機開 `node ${CLAUDE_PLUGIN_ROOT}/scripts/ext-launch.mjs`（細節在那支檔開頭）。它不複製、不重寫擴充，找 Claude App 裝好的這一份、用 import 在同一個程序跑：

- 在哪裡開：`CLAUDE_CODE_ENTRYPOINT` 只認 `cli`、`sdk-cli`（`claude -p`）；App 的 Code 分頁（`claude-desktop`）、Cowork 裡不開，不會多出第二份同名工具。`claude -p` 每跑一次就多一個擴充程序，跑完就結束。
- 找哪一份：Mac `~/Library/Application Support/Claude`；Windows `%APPDATA%\Claude`、Store 版 `%LOCALAPPDATA%\Packages\Claude*\LocalCache\Roaming\Claude`、`%LOCALAPPDATA%\Claude-Data\claude_*`。先看 App 的安裝紀錄 `extensions-installations.json`，沒有才掃 `Claude Extensions`；`manifest.json` 的 `name` 是 `buddyos-mcp` 才算，好幾份取版本大的。入口照裝好那份 manifest 的 `server.entry_point`，要在資料夾裡、不是連結。
- 找不到時：App 沒裝、停用、版本太舊、入口檔怪、node 不到 18、不是 Mac／Windows → 只開一個 `extension_help` 工具回白話。
- 已知限制：同一個帳號的程式可以在 `Claude Extensions` 放一個假資料夾冒充最大版；App 設定檔讀不到時當成啟用；Windows、Cowork 的 `CLAUDE_CODE_ENTRYPOINT` 沒實測。

## 測試

```
node test/smoke.mjs                    # 用暫存的假助理資料夾跑全部工具（不碰真的助理資料夾）
SMOKE_TZ=system node test/smoke.mjs    # 照 manifest 預設的時區設定跑
```

## 作者與授權

作者：Dio Hsu（[@diohsu](https://github.com/diohsu)）、Mr.Living 居家先生

授權：MIT，全文見同資料夾的 [`LICENSE`](LICENSE)，打包時會放進 `.mcpb`。`.mcpb` 裡打包的第三方套件，授權聲明在 `.mcpb` 裡的 `THIRD_PARTY_NOTICES.txt`（`node build.mjs` 從實際打包進去的套件收，自動產生）。
