# 說明裡寫的位置（個人助理）

<!-- 官方固定檔：跟著 buddyos plugin 發，升級 plugin 就換新，不要改；從 company.md 拆出來，說明、README、開場提醒寫到舊位置、不知道現在在哪時才讀 -->

`000_Agent/…` 這類路徑一律是「<家>/」底下的（「家」和「規矩資料夾」是什麼，見同一個資料夾的 `company.md`「先講兩個詞」）。

說明、README、開場提醒裡寫到下面這些位置時，照右邊做：

| 寫的是 | 照這個 |
|---|---|
| `000_Agent/rules/safety.md`、`memory.md`、`self-improve.md` | 規矩資料夾裡同名的檔（家裡沒有 `000_Agent/rules/`） |
| `000_Agent/workflows/wrapup.md`、`journal.md`、`morning.md`、`weekly-review.md`、`daily-log.md`、`schedules.md`、`incoming.md`、`memory-tidy.md`、`wiki-lint.md` | 家裡那份是一行的指路檔，指到對應的 skill：`buddyos-wrapup`、`buddyos-journal`、`buddyos-morning`、`buddyos-weekly`、`buddyos-daily-log`、`buddyos-schedules`、`buddyos-incoming`、`buddyos-memory-tidy`、`buddyos-wiki-lint`（Claude 照 `company.md`「叫 plugin 的 skill」；Codex 叫 `$<名>`）。寫「照 daily-log.md 第 N 步」就是照那個 skill 的第 N 步 |
| `000_Agent/skills/remember/`、`lesson/`、`setup/` | plugin 的 `buddyos-remember`、`buddyos-lesson`、`buddyos-setup` skill |
| 家裡其他的 `000_Agent/workflows/<名>.md`、`000_Agent/skills/<名>/`（主人自己加的） | 讀家裡那份 |
| `000_Agent/workflows/personal/<流程>.md`（主人自己加的流程加段） | 讀家裡那份；早安、整理訊息、收工、每週回顧的 skill 開始前會自己讀，見規矩資料夾的 `personal.md` |
