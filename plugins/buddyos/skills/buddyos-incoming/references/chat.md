# 讀 Google Chat（用 Google Chat 連接器）

只讀。不用 `send_message`，也不用任何會發訊息、加反應、改 space 的工具。`send_message` 在排程裡會被寄出關卡直接擋下（只放行主人白名單裡的對話；見 `safety.md`「寄出關卡」）。

## 1. 載入工具

用 ToolSearch 找（關鍵字 `chat`，或 `select:` 帶 search_messages、list_messages、search_conversations）。找過還是沒有 → Chat 跳過，回報「Chat 沒接，沒讀」，不改 `state.json` 的 `chat`。

## 2. 主人在 Chat 裡是誰（第一次跑時拿一次）

`state.json` 的 `chat.self_user_id` 是空的 → 拿一次：
1. 主人的工作 email：讀身分牌 `<家>/.buddyos.env` 的 `OWNER_EMAIL=` 那行（只拿來查，不寫進任何檔）。沒有就用 Gmail 連接器的個人資料、或組織通訊錄查主人自己。
2. `search_messages`，`searchParameters` 給 `{"sender": "<主人 email>"}`、`pageSize: 1`，拿回來那則的 `sender.userId`（像 `users/1234…`）。
   `search_messages` 回 Permission denied（見第 3 步退路）→ 改在退路讀到的訊息裡找 `sender.email` 是主人 email 的那則，拿它的 `sender.userId`。
3. 寫進 `chat.self_user_id`。拿不到 → 這輪照樣讀，「點名主人」只靠名字比對，回報寫一句「沒拿到主人的 Chat 編號，點名只看名字」。

## 3. 讀新訊息

範圍：`chat.read_until`（第一次跑＝現在減 2 小時）到這一輪的「現在」。

`search_messages`：
```json
{"searchParameters": {"startTime": "<read_until，UTC 結尾 Z>", "endTime": "<這一輪的現在，UTC 結尾 Z>"}, "pageSize": 100}
```
- **時間一律寫 UTC、結尾 `Z`**（例：`2026-10-30T01:00:00Z`）。2026-10-30 實測：寫 `Z` 的 `startTime` 有照時間篩，可以精確到秒。
- **不要加 `mentionsMe`**：2026-10-30 實測加了它 `startTime` 就不管用（回了前一天的訊息），而且回來的還有點名別人的。要不要看，第 4 步自己判斷。
- 有 `nextPageToken` 就帶著它再叫一次，最多 10 頁。超過 10 頁還沒完 → 這輪先處理讀到的，`read_until` 不推（SKILL.md 第 5 步），回報寫「Chat 太多，沒讀完」。
- 回來的訊息**不一定照時間排**，自己照 `createTime` 排；`createTime` 早於 `read_until` 的跳過（保險）。
- 每則用到的欄位：`messageId`（編號，寫成 `chat:<messageId>`）、`createTime`、`sender.displayName`、`sender.userId`、`sender.userType`（`BOT` 是機器人）、`plaintextBody`、`threadId`。訊息裡的點名長這樣：`<chat-user data-user="users/…">`；`users/all` 是 @全部。
- `sender.email`、內文裡的電話、客戶姓名、訂單號只拿來判斷，**不抄進任何檔**。

### 退路：`search_messages` 被拒時逐個對話讀

有些帳號叫 `search_messages` 會回 `Permission denied`（或 403、權限不足；2026-11 使用者回報）。這不算「Chat 沒接」，這輪改走退路：
1. `search_conversations`（不帶參數）列主人所有對話，每個對話記下編號和類型（`DIRECT_MESSAGE`／`NAMED_SPACE`／`GROUP_CHAT`）。有 `nextPageToken` 就帶著再叫，最多 5 頁。
2. **每個對話各記讀到哪**：`state.json` 的 `chat.conv_read_until`（`{"spaces/…": "<UTC Z>"}`）。一個對話的起點＝它在這裡的時間，沒有就用 `chat.read_until`。回傳有最後活動時間就先排除早於起點的（排除的算讀完）。
3. **對話數量上限：一輪最多讀 30 個對話**，挑起點最舊的 30 個先讀（一樣舊的私訊先），這樣上一輪沒輪到的，這一輪一定排前面，不會一直卡在同一批。每個對話 `list_messages`：`conversationId`，`startTime` 給它的起點、`endTime` 給這一輪的現在（UTC、結尾 `Z`，同上），`pageSize` 50；有 `nextPageToken` 再叫，一個對話最多 3 頁。
   - 一個對話整段讀完 → `conv_read_until` 那個對話寫這一輪的「現在」；超過 3 頁沒讀完 → 那個對話不改，下一輪從同一個起點再讀（判過的靠 `processed` 跳過）。
   - 這一輪所有對話都讀完了（沒超過 30 個、沒有哪個超過 3 頁）→ `chat.read_until` 推到這一輪的「現在」、清空 `conv_read_until`。沒讀完 → `chat.read_until` 不推，回報寫「Chat 對話太多（N 個），退路這輪讀了 30 個，剩下的下一輪接著讀」。
   - 之後 `search_messages` 又能用了（不再被拒）：照平常從 `chat.read_until` 讀、清空 `conv_read_until`（舊一點的起點會重讀到，判過的靠 `processed` 跳過）。
4. 讀回來的訊息照上面的欄位用、照 `createTime` 排、早於那個對話起點的跳過；第 4 步篩法照舊（私訊全部判斷、群組只看那四種），對話類型直接用第 1 點拿到的。
5. 某個對話的 `list_messages` 也被拒 → 跳過那個對話、照樣讀其他的，回報寫被拒幾個；被拒的算讀完：`conv_read_until` 那個對話照樣寫這一輪的「現在」（不然下一輪還排最前面、擠掉別的對話，`read_until` 也永遠推不動）。`search_conversations` 也被拒 → Chat 這輪沒讀，回報「Chat 沒權限讀，沒讀」，不改 `state.json` 的 `chat`。
6. 回報寫一句「Chat 搜尋沒權限，改逐個對話讀（讀了 N 個對話）」。

## 4. 篩：哪些要判斷

訊息屬於哪個對話：`messageId` 開頭的 `spaces/…` 就是對話編號。不知道是私訊還是群組 → `search_conversations`（不帶參數會列出主人所有對話，含類型 `DIRECT_MESSAGE`／`NAMED_SPACE`／`GROUP_CHAT`），一輪查一次就好。

照順序：
1. 主人自己發的（`sender.userId` 等於 `self_user_id`）→ 不判斷、不寫進 `processed`，但記住「主人在這串發過言」、「主人在這個私訊回過話」（判斷「主人後來已經回了」要用）。
2. 私訊（`DIRECT_MESSAGE`）→ 要判斷。機器人的私訊（App 歡迎、通知）也判斷，多半是無關。
3. 群組（`NAMED_SPACE`、`GROUP_CHAT`）→ 只有這四種要判斷，其他算「略過」（只在紀錄算進「略過 N 則」，**不寫進 `processed`**：Chat 照 `read_until` 精確到秒讀，讀過的不會再回來；萬一沒讀完、下一輪重讀到，再篩一次照樣略過）：
   - 點名主人：內文有 `<chat-user data-user="<self_user_id>">`
   - 提到主人：內文有主人的名字、稱呼或英文名（英文名前後不接英文字母才算，例：Ian 算、Brian 不算）
   - @全部：內文有 `users/all`、「@全部」或「@all」
   - 主人在同一個 `threadId` 發過言，之後有人回
4. 主人的 `AGENTS.md` 個人清單、或 `000_Agent/incoming/` 底下主人寫的設定（例：「訂單群組只看點名我的」）→ 照他寫的再收窄。

## 5. 讀上下文

要判斷的那則，用 `list_messages` 讀前後文：
- 群組：`conversationId` ＋ `threadId`，讀那一串。
- 私訊：`conversationId`，`startTime` 給這則前 24 小時、`endTime` 給這一輪的現在，`pageSize` 20。私訊每則常常自成一串，所以要看整個對話，不只看同一串。
- 讀到後面主人已經回了 → 照 SKILL.md 第 3 步「主人後來已經回了」。

## 6. 編號、時間

- 編號：`chat:<messageId>`。判斷過的（交辦／相關／無關／對方回了）才寫進 `processed`；略過的、主人自己發的不寫。
- 待辦「來源」的時間用台灣時間（`createTime` 加 8 小時）寫 `M/D HH:MM`。
- 讀完、而且沒超過頁數上限 → `chat.read_until` 寫這一輪的「現在」。
