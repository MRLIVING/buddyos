# wiki 整理（指路檔：做法在 buddyos plugin 的 buddyos-wiki-lint skill）

## 步驟
1. Claude 用 Skill 叫 `buddyos-wiki-lint` skill（`buddyos:buddyos-wiki-lint`）；Codex 叫 `$buddyos-wiki-lint`。照那個 skill 做，裡面寫的路徑一律加這個助理資料夾的位置當前綴（排程 prompt 給的位置就是助理資料夾）。
2. 叫不到 → 照實說「buddyos plugin 沒裝或沒開，讀不到 wiki 整理的做法」，不自己編步驟。
