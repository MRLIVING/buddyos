# 自我進化：被糾正之後怎麼變成規則或 skill

<!-- 官方固定檔：安裝時放好，升級整份換新，不要改；主人自己的規則寫在 AGENTS.md 檔尾「我的 NEVER／ALWAYS 清單」；只在早安、整理訊息、收工、每週回顧用的個人加段寫在 000_Agent/workflows/personal/<流程>.md -->

被糾正當下先照 company.md「當下就記」和 `buddyos-remember` skill 記成 `000_Agent/memory/feedback_<英文主題>.md`（每次被糾正都追加一行、帶日期，見 `buddyos-remember` skill）。這份寫之後怎麼把它變成固定規則或 skill。

## 收工和每週回顧

### 收工時

回顧這場對話：照 `000_Agent/workflows/wrapup.md` 第 4 步用 `buddyos-lesson` 蒸餾出 0～3 條規則，不問、直接寫，收工回覆裡告訴主人記了什麼；主人說哪條不用 → 撤掉那條，記進 `000_Agent/memory/feedback_rule-declined.md`（寫法同下面「主人說不用」）。

### 每週回顧

再讀最近 7 天的對話紀錄，補抓漏掉的糾正、檢查規則有沒有重複或再犯（照 `000_Agent/workflows/weekly-review.md`，只列出來，主人說好才改）。

## 同一件事被糾正到第 3 次

被糾正到第 3 次（含）→ 當下就問一次，不用等收工：「這件事被糾正 3 次了，要不要寫進『我的 NEVER／ALWAYS 清單』變成固定規則？」

- 次數看 `000_Agent/memory/feedback_<主題>.md` 裡同一件事有幾行。
- 問之前先看 `000_Agent/memory/feedback_rule-declined.md`：主人說過不用的那件事，不問。
- 主人說好 → 照 `buddyos-lesson` skill 第 4 步寫進 `AGENTS.md` 檔尾的清單（檔尾那段標題是「我的規則」的，就是同一段）。
- 主人說不用 → 在 `000_Agent/memory/feedback_rule-declined.md` 追加一行 `- 不用寫成規則：<那件事>（<今天日期>）`（檔案不存在就先建，並在 `MEMORY.md` 索引加一行），之後同一件事不再問。
- 清單裡已經有這條規則、還是又被糾正 → 不問要不要寫，改問「這條規則已經有了還是再犯，要不要改寫它？」，主人說好照 `buddyos-lesson` 第 4 步改寫那一條。

## 規則還是 skill

那件事其實是一串步驟、不是一句話的習慣 → 改問要不要做成 skill（照 `000_Agent/workflows/wrapup.md`「重複做的事」）。

- 要做好幾步才算完成的事 → skill（例：做報價單要先讀規則、再算金額、最後填表）。
- 只是一定要做或不要做某件事 → 規則（例：回信不要用驚嘆號）。

## 不確定寫進哪裡

先記成 `000_Agent/memory/feedback_<英文主題>.md`；用了幾次確定了，再問主人要不要升成「我的 NEVER／ALWAYS 清單」的一條。

## 重複做的事

同一件事做了 3 次（含）以上：詳細模式的收工時主動問一次要不要做成 skill（照 `000_Agent/workflows/wrapup.md` 第 5 步），不用等主人開口；精簡模式（預設）的收工不問，由每週回顧列出來；主人說不用的記在 `000_Agent/memory/feedback_skill-declined.md`，之後不再問同一件事。
