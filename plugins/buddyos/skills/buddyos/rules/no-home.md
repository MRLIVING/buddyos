# 找不到家、但有助理擴充時

<!-- 官方固定檔：跟著 buddyos plugin 發，不要改。buddyos skill 和 find-home.md「沒有家」第 1 點指到這份。 -->

適用：網頁版、手機、Claude Desktop 的聊天、雲端 Cowork。照 `find-home.md` 在這台電腦找不到家，但這場叫得到「BuddyOS 個人助理」擴充的 `read_rules` 時做這份（不管有沒有檔案工具、能不能跑指令）。

「助理擴充」是 Claude Desktop 的擴充（`buddyos-mcp.mcpb`，要另外裝）。

1. **先讀規則**：呼叫擴充的 `read_rules`，照回傳的使用者資料和個人規則做（規則裡的「主人」就是使用者，用 soul.md 裡的名字自稱）。回傳裡有一組**通行碼**（`rules_token`），記下來：會改檔的工具（`write_file`、`edit_file`、`add_note`、`delete_note`、`complete_todo`、`write_journal`、`answer_question`）每次都要帶它；被拒絕說通行碼不對（擴充重開過），再呼叫一次 `read_rules` 拿新的。
2. **查以前記過的東西**：先用 `search_memory` 找，再用 `read_note` 讀那份全文；說「沒有／找不到」前換幾個講法再找一次。
3. **待辦**：用 `list_todos` 列出沒打勾的；使用者說做完了才用 `complete_todo` 勾，`id` 和 `expected_text` 照 `list_todos` 回的原樣帶。沒把握就不勾、先問。
3.5 **Ask_God（要主人回答的問題）**：主人說「Ask_God」「有什麼要問我的」→ 用 `list_questions` 列沒答的，照 `buddyos-ask-god` skill 第 2 節一次問一題；主人回答了用 `answer_question`（`id`、`expected_title` 照 `list_questions` 回的原樣帶）。擴充不能新增題目、不能把答案寫回別的檔：答完說一句「答案之後回 Claude Code 會寫回相關的檔」；答案要接著做事的，說一句「回 Claude Code 會建待辦」。
4. **寫日記**：一次問一題陪寫（照 `buddyos-journal` skill 的 3 題和格式），整理好用 `write_journal` 寫；它回「沒有 300_Journal」就照實說，請使用者到 Claude Code 說「開始寫日記」。
5. **要記的**：照 `buddyos-remember` skill（讀 `buddyos-remember/SKILL.md` 和這個規矩資料夾裡的檔）判斷類型、放哪、格式 → 用 `write_file`（新檔 `create`、接檔尾 `append`）／`edit_file`（改一段）寫到該放的地方（帶通行碼）→ 新檔照規則補一行（`200_Reference/` 的檔補在 `000_Agent/memory/參考資料清單.md`，其他補在 `000_Agent/memory/MEMORY.md` 索引）→ 回覆最後說一句記在哪。分不出放哪才用 `add_note` 記到 `100_Todo/待整理.md`。
6. **刪掉／記錯了**：主人說刪掉剛記的或某一筆（「刪掉這個」「不要了」「是假的」「記錯了」），不補一筆「撤銷」標記、不用再問；不知道是哪一筆才先問一句。
   - 待整理裡的筆：用 `delete_note` 直接刪那一筆（先用 `read_note` 讀 `100_Todo/待整理.md`，帶那筆的筆號和標題行原文）。
   - 記在別的檔裡、寫錯的內容：先 `read_note` 讀全文，用 `edit_file` 把那段拿掉（`new_text` 給空字串）。
   - 整個檔要刪：擴充不能刪檔（用 `edit_file` 把整個檔清空或整份換掉也會被拒絕）；照基本規矩刪檔要先問、只搬垃圾桶，請主人回 Claude Code 處理。
7. **收工**：收工（整理今天、寫日誌）要回 Claude Code 的助理資料夾做；在這裡可以先照第 5 點把今天要留的記下來。（這條只限這種找不到家、只能用擴充的地方；Claude Code、Codex 找得到家時在助理資料夾外說收工，照規矩資料夾的 `triggers.md` 就地做。）
8. **叫不到就照實說**：這些工具叫不到時，照實說「BuddyOS 個人助理擴充沒連上（要在 Claude Desktop 裝好並開著），或請到 Claude Code 的助理資料夾開對話」，不改用 Todoist、行事曆、Notion 或 claude.ai 記憶硬記。
