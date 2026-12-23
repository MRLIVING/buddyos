# skills/ — 助理的技能

一句話：skill 是一份「某類工作怎麼做」的步驟說明（SOP）。遇到那類工作，助理會自己拿出來照做。

## 放在哪

- 一個 skill 一個資料夾：`000_Agent/skills/<名字>/SKILL.md`
- `SKILL.md` 開頭要有 `name`（名字）和 `description`（什麼時候用）
- 這裡是**唯一的母版**。安裝、升級時會在你電腦上建全域捷徑：Claude 的 `~/.claude/skills/<名字>`、Codex 的 `~/.agents/skills/<名字>`，每個 skill 一條、都指回這裡。所以在別的資料夾開對話也看得到這些 skill（但助理的規則和記憶只有在助理資料夾才有）。新寫了一個 skill、裝了別人給的 skill、或換了電腦，打一次 `/buddyos-upgrade` 就會補它的捷徑。那個名字已經被別的東西佔住（例如另一個助理的同名 skill）→ 升級不動它、印一行說明，請直接說「我要回報問題」（也可以打 `/buddyos-feedback`）。同一台電腦上搬過助理資料夾或改過名 → 舊捷徑壞掉，升級會自動把它搬進備份夾（`000_Agent/.upgrade-bak-*/global-skills/`）、重建新的，不刪。
- 例外：名字以 `-custom` 結尾的（內建 skill 的自己版本，例：`buddyos-todo-custom`）**不建全域捷徑**，檢查時也不算缺。這類 skill 只給內建 skill 開頭的開關照路徑讀，不直接叫；建了捷徑會跟 plugin 的 skill 搶同一句話。之前已經建了的，升級不動它、印一行提醒可以拿掉。

## 剛建好時這裡是空的

這個資料夾一開始只有這份 `README.md`，沒有內建的 skill。內建的 skill（建助理 `buddyos-setup`、記東西 `buddyos-remember`、被糾正變規則 `buddyos-lesson`、收工、早安、待辦、排程這些）都在 buddyos plugin 裡，跟著 plugin 更新，不用放這裡，也不用建捷徑。

這裡只放你自己的：你請助理做的 skill、別人給的或下載的 skill（照下面「裝別人給的 skill」做）、內建 skill 的自己版本（`-custom` 結尾）。

## 想新增一個

把做法講給助理聽，跟它說「把這個做法做成 skill」，它會照上面的格式放進 `000_Agent/skills/<名字>/`。寫好後打一次 `/buddyos-upgrade`，全域捷徑才會多這一個。

做 skill 一律用 skill-creator（做 skill 的工具，Claude 預設就有，不用另外裝），做的時候仍照上面的格式。叫不到 skill-creator → 助理照上面的格式自己寫，並請你直接說「我要回報問題」（也可以打 `/buddyos-feedback`）。

## 裝別人給的 skill（zip、下載的）

實體一律放這裡，全域用 link 指回來；不把實體資料夾直接放進 `~/.claude/skills/`（基本規矩 7）。助理照下面做：

1. **先打開看內容**：確定只有說明檔（`SKILL.md` 等）和範本，沒有會自己執行的程式。`__MACOSX`、`.DS_Store` 這類系統雜檔不要放進來。有程式、看不懂在做什麼 → 先停下來問主人。
2. **確認沒有同名**：`000_Agent/skills/<名字>`、`~/.claude/skills/<名字>`、`~/.agents/skills/<名字>` 三個位置都看一次。任何一個已經有同名的 → 停下來告訴主人，不蓋掉、不改名硬裝。
3. **放進 `000_Agent/skills/<名字>/`**：這是從外面搬進助理資料夾，照基本規矩 2，先列清單（從哪 → 到哪），主人說好才搬。zip 先解開到別的地方看過，再只搬那個 skill 資料夾進來。
4. **建全域 link**（名字以 `-custom` 結尾的不建，見上面「放在哪」）：打一次 `/buddyos-upgrade`，會自動補上兩條捷徑（Mac、Windows 都適用，建議用這個）。要自己建的話（Mac）：

   ```
   ln -s "<助理資料夾>/000_Agent/skills/<名字>" ~/.claude/skills/<名字>
   ln -s "<助理資料夾>/000_Agent/skills/<名字>" ~/.agents/skills/<名字>
   ```

5. **新開一個對話才會載入**：裝好後在這個對話叫不到是正常的，開新對話再試。
