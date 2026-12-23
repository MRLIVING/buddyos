---
name: buddyos-lesson
description: 個人助理的單場回顧（PDCA 小迴圈 Check+Act）：回顧當前這場對話被糾正、來回好幾輪才講清、繞遠路的地方，蒸餾成 0～3 條可執行的規則，先給 diff 再寫進助理資料夾 AGENTS.md 的「我的 NEVER／ALWAYS 清單」段、流程的個人加段或 000_Agent/memory/feedback_*.md（絕對不改 AGENTS.md 的 START／END 之間）。使用者說「回顧這場」「這場被糾正了什麼」「把剛剛學到的寫成規則」「寫成規則」「記成教訓」「lesson」或打 /lesson 時用；就算沒講 lesson，只要意圖是把這一場對話的糾正固化成以後要照做的規則就適用；收工（buddyos-wrapup 第 4 步）和每週回顧放進 Ask_God 的規則題答要的也照這份寫。不適用：回顧最近 7 天、跨好幾場對話（那是每週回顧）；只記一件糾正或偏好、不用回顧整場（用 buddyos-remember）；收工本身的整理今天、寫日誌（那是收工；收工第 4 步才轉來這份）。
---

# /Lesson — 單次任務回顧

## 開始前：讀規矩、找家

skill 資料夾在 `${CLAUDE_SKILL_DIR}`（沒被換成實際路徑時，例如在 Codex 裡，就是這份 SKILL.md 所在的資料夾）。

1. 這場對話還沒讀過基本規矩 → 用 Read 讀 `${CLAUDE_SKILL_DIR}/../buddyos/rules/company.md`，照著做；讀過就不用重讀。
2. 照 `${CLAUDE_SKILL_DIR}/../buddyos/rules/find-home.md` 找到助理資料夾（`<家>`）；找不到就照那份「沒有家」做，停。
3. 下面寫的 `AGENTS.md`、`000_Agent/…` 一律是 `<家>/` 底下的（規則寫進家裡的 `AGENTS.md` 檔尾清單，不寫目前這個專案資料夾的 AGENTS.md）。寫到 `000_Agent/workflows/<名>.md` 的，照基本規矩 `${CLAUDE_SKILL_DIR}/../buddyos/rules/paths.md`（說明裡寫的位置）換成對應的 skill。

剛完成一段任務，趁記憶還熱，把這場對話的教訓固化進 `AGENTS.md` 檔尾的「我的 NEVER／ALWAYS 清單」段或 `000_Agent/memory/feedback_*.md`。
這是 PDCA 一次任務內的 **Check → Act**（跨 session 的版本是每週回顧，見 `000_Agent/workflows/weekly-review.md`）。

**收工時會自動跑**：使用者說「收工」時，`000_Agent/workflows/wrapup.md` 第 4 步會照這份第 1～3 步蒸餾出 0～3 條規則，**不問、直接**照第 4 步寫進去，再在收工回覆裡告訴使用者記了什麼（精簡模式一條一行「學到：…」，詳細模式連寫到哪個檔一起列）；使用者回「那條不用」「第 N 條不用」就撤掉、記進 `feedback_rule-declined.md`（照 buddyos-wrapup 第 4 步）。每週回顧放進 Ask_God 的規則題、使用者答要的，照第 4 步寫（題目裡寫的就是 diff，不用再給一次）。使用者平常自己叫 buddyos-lesson 時，照下面第 4 步先給 diff 再寫。每週回顧會再讀最近 7 天的對話紀錄，補抓收工沒跑到的那幾場，並檢查這裡寫進去的規則有沒有再犯。

## 步驟

1. **回顧本場對話**，找出：
   - 我（Claude）一開始做錯、被你糾正的地方
   - 來回好幾輪才講清楚的需求 → 代表有個隱含規則沒寫下來
   - 我繞遠路、用錯工具、過度設計的地方
   - 你重複講過不只一次的偏好

2. **蒸餾成規則**。每條教訓變成一句**可執行、可驗證**的指令，不是模糊感想。
   - ✗「要更小心」
   - ✓「回廠商報價信之前，先讀 200_Reference/ 的報價規則，不要憑印象寫價格」

3. **決定放哪裡**：
   - `AGENTS.md` 的「我的 NEVER／ALWAYS 清單」段（檔尾 `## 我的 NEVER／ALWAYS 清單` 底下，一條一行 `- ...`，例如 `- NEVER：…`、`- ALWAYS：…`；標題是 `## 我的規則` 的也一樣，就寫在那段，不用改標題）— 做錯會出事的規則（例如不准用 rm 刪檔、不准外傳資料）
   - **絕對不改** `<!-- buddyos 基本規則:START -->` 到 `<!-- buddyos 基本規則:END -->` 之間：那段是基本規則，升級時會整段覆蓋，改了也會被蓋掉。覺得基本規則該改 → 跟使用者說「這條要改基本規則，請找維護者」。
   - `000_Agent/workflows/personal/<流程>.md` — 只在早安、整理訊息、收工、每週回顧其中一個流程跑的時候才用得到的（例如「收工時對一次今天清單」「每週回顧多列 token 花費」），一條一行 `- …`；檔名、格式照基本規矩 `${CLAUDE_SKILL_DIR}/../buddyos/rules/personal.md`。不寫進清單，因為清單每一輪都載入。
   - `000_Agent/memory/feedback_<主題>.md` — 其他：被糾正或被肯定的做法、偏好；寫完在 `000_Agent/memory/MEMORY.md` 的「索引」加一行（格式照 `buddyos-remember` skill）
   - 不要寫進 CLAUDE.md（它只有一行 `@AGENTS.md`），也不要寫 Claude Code 內建記憶

4. **寫進去**。使用者自己叫 buddyos-lesson 時，先給我看 diff 再寫；收工第 4 步不給 diff、不問，直接寫，寫完在收工回覆裡說記了什麼；每週回顧放進 Ask_God 的規則題、使用者答要的，題目裡寫的就是 diff，不用再給一次，直接寫他答要的那幾條；同主題已有規則就改寫，別堆疊重複條目（只改「我的 NEVER／ALWAYS 清單」段裡的，或流程的個人加段檔裡的）。新開的 `feedback_` 檔照 `buddyos-remember` skill 第 3 節的格式：開頭先放一塊資料卡（照基本規矩 `${CLAUDE_SKILL_DIR}/../buddyos/rules/record-format.md`；`類型: 偏好`、`失效: 主人改口時`，重要度、記錄日、最後確認照那份寫，冒號一律半形），再來 `# <主題>` 標題、一行一件事；並在 `MEMORY.md` 索引加一行。改寫既有的 `feedback_` 檔時，照 `buddyos-remember` 第 3 節「追加或修改既有檔時」補資料卡或更新「最後確認」。

## 原則

- 一場對話通常只值 0–3 條教訓。沒學到就老實說「這場沒有要記的」，別硬湊。
- 只記非顯而易見、會重犯的。一次性的瑣事不記。
- 加規則前先問:能不能改現有規則就好?
