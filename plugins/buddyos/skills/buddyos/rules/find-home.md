# 找家：找到主人的助理資料夾

<!-- 官方固定檔：跟著 buddyos plugin 發，不要改。hook 用的在 plugin 的 hooks/lib/find-home.sh，順序跟這份一樣（先往上找、不在助理資料夾才看地址卡）。 -->

「家」＝主人的助理資料夾：底下同時有 `000_Agent/` 資料夾和身分牌 `.buddyos.env`。下面叫它 `<家>`。照順序找，找到就停：

1. **這場在不在某個助理資料夾裡**（先看這個）：用 Bash 跑 `pwd` 拿目前資料夾，從它開始一層一層往上看，第一個同時有 `000_Agent/` 和 `.buddyos.env` 的資料夾就是 `<家>`，找到就停，**不看地址卡**（一台電腦可能有好幾個助理，地址卡只記得其中一個；開在哪個助理資料夾就用哪個）。
   - 也可以直接跑 plugin 附的小程式：`bash "<plugin 資料夾>/hooks/lib/find-home.sh"`（`<plugin 資料夾>` 是 `skills/` 的上一層），有找到會印出路徑；順序跟這份一樣（先往上找，不在任何助理資料夾才看地址卡），沒找到什麼都不印。
   - 排程 prompt 有給助理資料夾位置時，用 prompt 給的。
2. **地址卡**：不在任何助理資料夾裡（在別的專案資料夾開對話）才看：用 Bash 跑 `cat "$HOME/.buddyos/home"`（一行，助理資料夾的完整路徑；安裝、升級助理時寫的）。有這個檔，而且那個路徑底下有 `000_Agent/` 和 `.buddyos.env`（用 `ls -d "<路徑>/000_Agent" "<路徑>/.buddyos.env"` 確認）→ 那就是 `<家>`。
3. **問主人**：上面都沒有 → 先看這場叫不叫得到「BuddyOS 個人助理」擴充的 `read_rules`：叫得到就**不問**，直接照下面「沒有家」第 1 點做；叫不到才問一次：「你的助理資料夾在哪？（例如 ~/Agent/my-agent）」。他給的路徑照第 2 步的方法確認底下有 `000_Agent/` 和 `.buddyos.env` 才算。

## 地址卡指錯、或一台電腦有好幾個助理

- 地址卡（第 2 步）的路徑不在了（搬過、改過名）→ 照第 3 步找；找到後跟主人說一句「助理資料夾的位置變了，打一次 /buddyos-upgrade會把新位置記下來」，不自己改地址卡。
- 這場對話開在某個助理資料夾裡、但地址卡指到另一個助理 → 用這場所在的那個（第 1 步的結果，本來就先看這個）。

## 沒有家

上面第 1、2 步找不到家時，看這場叫不叫得到「BuddyOS 個人助理」擴充的 `read_rules`（工具清單裡沒直接看到、要先搜尋載入工具的，搜過、載入得到也算叫得到），照順序判斷：

1. **找不到家、但叫得到 `read_rules`**（網頁版、手機、Claude Desktop 的聊天、雲端 Cowork 這類；不管有沒有檔案工具、能不能跑指令）→ 不問主人助理資料夾在哪（第 3 步跳過：雲端容器、遠端電腦上本來就沒有它，問了也接不到），也不帶去建助理；照同一個資料夾的 `no-home.md` 做（`read_rules` 讀規則、拿通行碼；`search_memory`／`read_note` 查記憶；照 buddyos-remember 判斷放哪後用 `write_file`／`edit_file` 寫到該放的地方，分不出放哪才 `add_note`；`delete_note` 刪掉待整理裡記錯的那一筆；`list_todos`／`complete_todo` 待辦；`list_questions`／`answer_question` Ask_God（要主人回答的問題）；`write_journal` 寫日記；改檔的工具都帶通行碼）。
   - 叫你來的是別的 skill：記東西（buddyos-remember）照 buddyos-remember 判斷後用 `write_file`／`edit_file` 寫（分不出放哪才 `add_note`）、寫日記（buddyos-journal）用 `write_journal`；收工、buddyos-lesson、每週回顧、建排程這類要跑指令、存檔點或建排程的做不了，照那段的「收工」說一句要回 Claude Code 的助理資料夾做，今天要留的先照 buddyos-remember 記；早安的待辦改用 `list_todos` 看，行事曆、信照常查，專案名片這類家裡的檔略過並說一句。
2. **找不到家、也叫不到 `read_rules`** → 照第 3 步問主人一次；還是沒有：
   - Claude Code、Codex → 說一句「你還沒有個人助理，我們先建一個」，帶他走 `/buddyos-create`（Codex 用 `$buddyos-create`）。
   - 其他地方（網頁版、手機、Claude Desktop 的聊天、雲端 Cowork）→ 說一句「要先在 Claude Code 建好助理才能用」，不改用 Todoist、Notion 或內建記憶硬記。
