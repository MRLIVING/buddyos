#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# agent-hook.sh：助理資料夾的 hook 合成一支，用第一個參數分：
#   start   → SessionStart：只送提醒，不餵檔案內容（開場的 3 個檔由助理照 AGENTS.md 自己讀，日誌 用到才讀）
#             提醒有三種：每週回顧（Claude、Codex 一樣）
#             ＋ MEMORY.md 的「排程：」是空的或沒有這行 → 請助理照 000_Agent/workflows/schedules.md 建排程（Claude、Codex 各一段文字）
#             ＋ MEMORY.md 超過 5000 字 → 加一句索引變長的提醒（見下面 (3.5)）
#             ＋ MEMORY.md 的「給 Claude 的指示：」是空的或沒有這行（只有 Claude）→ 請助理帶使用者到 claude.ai 貼那一行（見下面 (3.6)，0.6.10）
#             ＋ 來源是 compact（壓縮後）且 100_Todo/handoffs/ 有交接檔 → 最前面帶一句「先讀最新一份交接檔」（見下面 (3.7)）
#             ＋ 近期重點：最近 3 份日誌標【高】的條目，2000 字內（見下面 (3.8)；fork 不帶）
#               原本一起帶的記憶整理「要問主人的」拿掉，改成 (3.85) 只說一句 Ask_God 幾題沒答
#             ＋ Ask_God（100_Todo/ask_god/）有沒答的題、或答了還沒寫回的 → 一句話（見下面 (3.85)；只數檔、不叫 Python）
#             ＋ 舊格式待辦還沒轉成一件一個檔 → 提醒一句（見下面 (3.9)）
#               同一天有新條目寫「取代 HH:MM」→ 那個時段的【高】待辦不帶（見 (3.8)）
#               寫入端補上：buddyos-daily-log 第 7 步、buddyos-wrapup 第 3 步交代新條目寫「（取代 HH:MM 待辦）」（這支程式沒改）
#             都沒有 → 什麼都不印
#   end     → SessionEnd（備援）：助理資料夾有 .git 就順手存一個本機存檔點；排程自己跑的對話不做；一進來就走自己的分支（SessionEnd 預算很短）
#   pretool → PreToolUse 安全關卡：搬到同資料夾的 safety-gate.sh（判斷一字未改，細節見那支的註解）；
#             這裡只在檔案最前面轉交給它，safety-gate.sh 不在、不完整或執行失敗 → 擋（見下面「pretool：轉交」那段）
#   schedgate → PreToolUse（只有 Claude）：建、改 Routine（排程）之前，這場對話沒讀過 000_Agent/workflows/schedules.md 就擋（讀不到對話紀錄 → 放行；見 schedgate 分支的註解）
#   postcompact → PostCompact（0.8.6，只有 Claude）：壓縮摘要存成 000_Agent/memory/compact/<日期>-<對話前 8 碼>.md（見 postcompact 分支的註解）
#   prompt  → UserPromptSubmit：(d) 對話 context 用到 40%／70% 時，提醒助理請使用者「收工」再開新對話（見 prompt 分支的註解）
#             (e) 每則訊息都帶一句記憶提醒：有糾正／肯定、待辦、知識、東西在哪、參考素材、人和分工或同事的叫法就照 buddyos-remember skill 當下記；加查證或比較出的結論
#             (f) MEMORY.md 有「今天要改：」開頭的行、冒號後有字 → 記憶提醒後面再帶一句「（今天要改）<內容>」（範本不寫這行，使用者自己有才帶）
#             日誌摘要和存檔點改由每小時的排程（daily-log-<代號>，見 000_Agent/workflows/schedules.md）做：桌面版的對話幾乎不會被關掉、SessionEnd 很少跑。
#   其他或沒參數 → 什麼都不做，exit 0
# 第二個參數 codex（給 .codex/hooks.json 用）：
#   start codex → 跟 Claude 一樣；排程提醒另寫 Codex 版（請助理照 schedules.md 的「Codex 路徑」用 Codex 內建的排程〔automation〕建）
#   prompt codex → 用量改讀 Codex 對話紀錄（rollout）的 token_count，算法照 Codex 畫面的「% context left」；所有狀態檔另放 .codex/hooks/state/
#   end codex → 跟 Claude 一樣（只是不判斷排程對話，見 end 分支註解）
#   pretool codex → 轉交 safety-gate.sh codex（它會認 Codex 的 apply_patch 與陣列形狀的 command）
# Claude 用的時候不帶第二個參數。
#
# 位置：<助理資料夾>/000_Agent/scripts/hooks/agent-hook.sh
# 找助理資料夾（專案根）：CLAUDE_PROJECT_DIR → 這支腳本往上三層（有 000_Agent 才算）→ stdin JSON 的 cwd
#
# ---- 存檔點（每小時排程為主、end 分支備援）----
# hook 不寫日誌：這天做了什麼的摘要由每小時排程讀對話紀錄寫 `## HH:MM 摘要`、助理在使用者說「收工」時寫 `## 收工摘要`（見 000_Agent/workflows/schedules.md、wrapup.md）。
# hook 不讀對話紀錄、不存使用者或助理的任何原話（避免客戶姓名、電話被寫進任何檔）。
#   例外：postcompact 分支把 Claude Code 給的壓縮摘要（模型寫的整場摘要）存進 000_Agent/memory/compact/，只在本機助理資料夾。
# end 分支：助理資料夾有 .git（install 時 git 能用才會有）→ git add -A、有變更才 commit「自動存檔 YYYY-MM-DD HH:MM」（見 git_checkpoint）。
# end 分支：純 bash（存檔點另外叫 git），不呼叫 node、python、模型；一律 exit 0、不印任何東西。
# end 分支不 push：SessionEnd 預算很短、push 要連網可能卡住；推到 GitHub 只在每小時排程呼叫 000_Agent/scripts/backup.sh 時做，這裡存的存檔點下一次排程會一起推上去。
#
# ---- start 分支 ----
# 不餵 user.md、soul.md、MEMORY.md、日誌全文（0.5.17 拿掉）：助理照 AGENTS.md「開場先讀」自己讀。
#   0.8.6 部分改回：只帶 (3.8) 的近期重點（2000 字內的標【高】段落和整理報告要問的），不帶全文。
# (2) 檢查上次回顧是否超過 7 天
#     超過 → 請助理開場問一句要不要現在做每週回顧（做法在 000_Agent/workflows/weekly-review.md），不叫使用者打指令
# 回顧提醒「一天只提一次」：
#    今天的日誌檔（000_Agent/memory/daily/<今天>.md）已存在（每小時排程寫摘要時會建）= 今天已經提醒過，就不再提；
#    或狀態資料夾的 review-reminded 記著今天的日期（提醒時寫入；日誌檔還沒建的那一小時內，同一天不重複提）。
# 「上次回顧：」留空時不提醒（新助理第一天不吵）；建助理時 buddyos-setup skill 會自動填上當天日期。
# (3) 排程（Claude、Codex 都提醒，文字不同）：MEMORY.md 沒有「排程：」這行、或冒號後面是空的 → 請助理照 000_Agent/workflows/schedules.md
#     在這場對話建排程（Folder 就是這個助理資料夾）。建好或確定建不了，那份會在「排程：」後面寫字，之後就不再提。
#     hook 只在助理資料夾裡開的對話才會跑（選 No folder 的對話根本讀不到這裡的設定），所以排程一定是在助理資料夾裡建的。
#     0.5.43 拿掉 0.5.42 加的「建好但沒有 morning → 補建早安整理」提醒（還沒有同事在用，不用替舊助理補建）。
# (3.5) MEMORY.md 超過 5000 字元 → 加一段短提醒，請助理建議在每週回顧瘦身索引（同意就現在做）。
#     字元數靠 UTF-8 語系：start 分支開頭先試 en_US.UTF-8 → C.UTF-8 → zh_TW.UTF-8，設到了 ${#var} 就照字元算（中文一字算 1）；
#     一個都設不到就退回 LC_ALL=C 照位元組算（中文一字算 3，會比較早提醒，但不會壞）。
# (3.6) 給 Claude 的指示（0.6.10，只有 Claude）：MEMORY.md 沒有「給 Claude 的指示：」這行、或冒號後面是空的 → 請助理帶使用者到
#     Claude Desktop「設定 → 帳號（Account）→ 給 Claude 的指示（Instructions for Claude）」貼助理那一行（不貼的話 chat／Cowork 不會主動叫 buddyos skill；2026-10-26 實測）。
#     判斷跟 (3) 排程同一套（讀第一個「給 Claude 的指示：」開頭的行、去 \r 和前面空白）。使用者說好了／跳過，助理在那行寫日期和結果，之後就不再提；
#     沒回或說等一下 → 不寫，下次開場再提。這個設定存在 claude.ai 帳號（雲端），程式寫不進去，只能請使用者自己貼。
#     Codex 不提：Codex 的開場跟 claude.ai 的設定無關（使用者也用 Claude 的話，在 Claude 開對話時會提）。
# (3.7) 壓縮後（source=compact）先讀交接檔、(3.8) 近期重點：見程式那兩段的註解。
# (4) 有提醒才輸出 SessionStart 的 JSON；一個提醒都沒有 → 不印任何東西。
#
# 共通：Mac 內建 /bin/bash 3.2 與 Windows Git Bash 都能跑；不用 bash 4 才有的東西（關聯陣列、${var,,}、mapfile、readarray）。
#   bash 3.2 的坑：`local n=${#s}` 跟 `local s="$1"` 寫同一行會先展開再指派（n 變 0）；`${s:i:1}` 逐字走長字串是 O(i)，長字串用 ${s%%[…]*} 整段吃。
#   寫檔要把 2>/dev/null 放在 > 前面（`printf … 2>/dev/null > 檔`）：反過來寫時，檔案開不了的錯誤訊息會漏到 stderr。
# 任何錯誤都不能讓 hook 失敗：一律 exit 0。

MODE="$1"
SUB="$2"   # codex 或空

# ---- pretool：轉交給同資料夾的 safety-gate.sh（安全關卡搬到那支）----
# 還在用這個模式的：Codex（.codex/hooks.json 照舊呼叫 agent-hook.sh pretool codex，不改它免得使用者要重新信任）、
#   Claude 的新設定在 safety-gate.sh 不在時的退路、升級前的舊設定。
# 放在檔案最前面、case 之前：bash 讀到哪跑到哪，這段跑完就 exit，後面分支就算寫壞（語法錯）也不會連累關卡。
# fail-closed：safety-gate.sh 不在、讀不到、最後一行不是結尾標記（檔案不完整）、執行結束碼不是 0 → 印 deny JSON、exit 0（Claude、Codex 都當擋下）。
#   結束碼 0 → 原樣轉印它的輸出（擋 = 一份 deny JSON；放行 = 沒有輸出）。stdin 直接交給它。
if [ "$MODE" = pretool ]; then
  SG_DIR="${0%/*}"; [ "$SG_DIR" = "$0" ] && SG_DIR=.
  SG="$SG_DIR/safety-gate.sh"
  SG_OUT=""; SG_RC=1
  SG_END="$(tail -n 1 "$SG" 2>/dev/null)"; SG_END="${SG_END%$'\r'}"   # Windows 換行（CRLF）的尾巴不算
  if [ -f "$SG" ] && [ -r "$SG" ] && [ "$SG_END" = '# buddyos safety-gate: end of file' ]; then
    SG_OUT="$("${BASH:-bash}" "$SG" "$SUB" 2>/dev/null)"; SG_RC=$?
  fi
  if [ "$SG_RC" -eq 0 ]; then
    [ -n "$SG_OUT" ] && printf '%s\n' "$SG_OUT"
  else
    printf '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "%s"}}\n' \
      '安全關卡程式（000_Agent/scripts/hooks/safety-gate.sh）不在、不完整或執行失敗，為安全起見先擋下。不要換其他指令或寫法繞過；請使用者打 /buddyos-create 升級助理，或找維護者。'
  fi
  exit 0
fi

# 找助理資料夾：結果放 PA。$1 = stdin JSON（拿 cwd 當最後退路）
resolve_root() {
  local c
  if [ -n "$CLAUDE_PROJECT_DIR" ]; then PA="$CLAUDE_PROJECT_DIR"; return 0; fi
  PA="$(cd "$(dirname "$0")/../../.." 2>/dev/null && pwd)"
  if [ -n "$PA" ] && [ -d "$PA/000_Agent" ]; then return 0; fi
  c="${1#*\"cwd\"}"
  if [ "$c" != "$1" ]; then
    c="${c#*\"}"; c="${c%%\"*}"          # "cwd": "<這裡>"（路徑裡不會有雙引號）
    c="${c//\\\\/\\}"                     # JSON 的 \\ → \（Windows 路徑）
    if [ -n "$c" ] && [ -d "$c/000_Agent" ]; then PA="$c"; fi
  fi
  return 0
}

# ---- 下面幾個給 end、prompt 分支共用 ----
# json_str <鍵>：從 $IN 取出第一個 "鍵": "值" 的值（不解跳脫），放 JV；找不到或不是字串 → return 1
json_str() {
  local r="${IN#*\"$1\"}" sep
  [ "$r" != "$IN" ] || return 1
  sep="${r%%\"*}"
  case "$sep" in ''|*[!:[:space:]]*) return 1 ;; esac   # 鍵和值之間只能有冒號、空白
  r="${r#*\"}"
  JV="${r%%\"*}"
  return 0
}

# get_sid：這場對話的代號放 SID；SID_OK=1 表示是 stdin 的 session_id（context 提醒只認這種）。
#   沒有 session_id → 用 transcript_path 的檔名（Codex 的 rollout 檔名帶對話 id）只留英數、_、- → 都沒有就 nosid
get_sid() {
  SID=""; SID_OK=""
  if json_str session_id && [[ $JV =~ ^[A-Za-z0-9_-]+$ ]] && [ ${#JV} -le 200 ]; then SID="$JV"; SID_OK=1; return 0; fi
  if json_str transcript_path; then
    SID="${JV##*/}"; SID="${SID##*\\}"; SID="${SID%.*}"; SID="${SID//[!A-Za-z0-9_-]/}"
    [ ${#SID} -le 200 ] || SID="${SID:0:200}"
  fi
  [ -n "$SID" ] || SID=nosid
  return 0
}

# now_parts：只叫一次 date（跨午夜也不會日期、時間、秒數對不上）→ DAY=YYYY-MM-DD、HM=HH:MM、NOWS=epoch 秒；看不懂 → return 1
now_parts() {
  local a r
  a="$(date '+%Y-%m-%d %H:%M %s' 2>/dev/null)"
  DAY="${a%% *}"; r="${a#* }"; HM="${r%% *}"; NOWS="${r#* }"
  case "$DAY" in [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]) ;; *) return 1 ;; esac
  case "$HM" in [0-9][0-9]:[0-9][0-9]) ;; *) return 1 ;; esac
  case "$NOWS" in ''|*[!0-9]*) return 1 ;; esac
  return 0
}

# git_checkpoint <說明>：助理資料夾有 .git、git 能用 → git add -A，有變更才 commit「<說明>」。
# 找 git 的方法跟 scripts/install.sh 的 find_git 一樣（Mac 先找 Homebrew git；/usr/bin/git 要先確認 xcode-select -p，
# 免得跳「安裝開發者工具」視窗）。index.lock 在（別的 git 正在跑，或上次被中斷）、任何一步失敗 → 安靜跳過。
# 不簽章、不跑 git 的 commit hook；repo 沒設身分時只在這一次用 -c 帶 my-agent，不改 config。輸出全部丟掉。
git_checkpoint() {
  local G="" c XD ID=""
  [ -n "$PA" ] && [ -e "$PA/.git" ] && [ ! -e "$PA/.git/index.lock" ] || return 0
  if [ "$(uname -s 2>/dev/null)" = "Darwin" ]; then
    for c in ${BUDDYOS_AGENT_GIT_CANDIDATES-/opt/homebrew/bin/git /usr/local/bin/git}; do
      if [ -x "$c" ]; then G="$c"; break; fi
    done
    if [ -z "$G" ]; then
      G="$(command -v git 2>/dev/null)"
      if [ "$G" = "/usr/bin/git" ]; then
        XD="$(xcode-select -p 2>/dev/null)" && [ -n "$XD" ] && [ -d "$XD" ] || G=""
      fi
    fi
  else
    G="$(command -v git 2>/dev/null)"
  fi
  [ -n "$G" ] || return 0
  export GIT_TERMINAL_PROMPT=0
  if "$G" -C "$PA" add -A </dev/null >/dev/null 2>&1 \
     && ! "$G" -C "$PA" diff --cached --quiet </dev/null >/dev/null 2>&1; then
    "$G" -C "$PA" config user.email </dev/null >/dev/null 2>&1 || ID="-c user.name=my-agent -c user.email=my-agent@localhost"
    "$G" -C "$PA" -c commit.gpgsign=false $ID commit -q --no-verify -m "$1" </dev/null >/dev/null 2>&1
  fi
  return 0
}

case "$MODE" in
  pretool)
    # 走不到這裡（上面轉交那段一定 exit）；保險：真的走到就擋，不放行。
    printf '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "%s"}}\n' \
      '安全關卡程式（000_Agent/scripts/hooks/safety-gate.sh）不在、不完整或執行失敗，為安全起見先擋下。不要換其他指令或寫法繞過；請使用者打 /buddyos-create 升級助理，或找維護者。'
    exit 0
    ;;
  schedgate)
    # PreToolUse（只有 Claude；matcher 是建、改 Routine 的兩個工具 mcp__scheduled-tasks__create_scheduled_task|update_scheduled_task）：
    # 這場對話之前沒用 Read 讀過 000_Agent/workflows/schedules.md → 擋下，請助理先讀再照做。讀過 → 放行（不印東西）。
    # 怎麼判斷讀過：對話紀錄（transcript_path）裡有一行同時含 "name":"Read" 和 "file_path":"…000_Agent/workflows/schedules.md"
    #   （路徑分隔 / 或 \\ 都算；使用者打的字裡的引號會被跳脫成 \"，對不上，所以只認真的工具呼叫）。
    # fail-open：stdin 沒有 transcript_path、檔案不在或讀不到 → 放行。這跟 start／end／prompt 分支一樣「hook 出問題不擋使用者」；
    #   這道關卡只是確保助理照 schedules.md 做，不是安全關卡（安全關卡是 safety-gate.sh，那邊才 fail-closed）。
    # 跟安全關卡分開，不動 Bash 那道關卡的程式。
    IN="$(cat 2>/dev/null)"
    export LC_ALL=C
    json_str transcript_path || exit 0
    TP="${JV//\\\\/\\}"                     # JSON 的 \\ → \（Windows 路徑）
    [ -n "$TP" ] && [ -f "$TP" ] && [ -r "$TP" ] || exit 0
    if grep -E '"file_path"[[:space:]]*:[[:space:]]*"[^"]*000_Agent[/\\]+workflows[/\\]+schedules\.md"' "$TP" 2>/dev/null \
       | grep -qE '"name"[[:space:]]*:[[:space:]]*"Read"' 2>/dev/null; then
      exit 0
    fi
    printf '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "%s"}}\n' \
      '要建或改 Routine（排程）前，先讀 000_Agent/workflows/schedules.md，照裡面做。讀完再重來一次。'
    exit 0
    ;;
  end)
    # SessionEnd（備援）：桌面版的對話幾乎不會被關掉，存檔點主要靠每小時排程（schedules.md）；這裡只在有變更時補存一個存檔點。
    # 排程自己跑的對話（Claude 才有；對話紀錄第一筆 "type":"user" 那行含 <scheduled-task）→ 不存、直接結束：
    #   不跳過的話每小時多一個存檔點；排程自己會存「自動存檔」。
    #   判斷跟每小時日誌排程同一條：grep -m1 '"type":"user"' <紀錄檔> | grep -q '<scheduled-task'。沒有 transcript_path、讀不到檔 → 照常存。
    #   end codex 不做這個判斷（Codex 排程對話有沒有類似標記、rollout 格式是否相同都未驗），其他照舊。
    IN="$(cat 2>/dev/null)"   # stdin 只拿來找 cwd、session_id、transcript_path，內容不存
    export LC_ALL=C
    resolve_root "$IN"
    [ -n "$PA" ] && [ -d "$PA/000_Agent" ] || exit 0
    if [ "$SUB" != codex ] && json_str transcript_path; then
      TP="${JV//\\\\/\\}"                   # JSON 的 \\ → \（Windows 路徑）
      if [ -n "$TP" ] && [ -f "$TP" ] && [ -r "$TP" ] \
         && grep -m1 '"type":"user"' "$TP" 2>/dev/null | grep -q '<scheduled-task' 2>/dev/null; then
        exit 0
      fi
    fi
    now_parts || exit 0
    git_checkpoint "自動存檔 $DAY $HM"
    exit 0
    ;;
  prompt)
    # UserPromptSubmit（Claude、Codex 都用）：做下面 3 件事，要跟助理說的話合成一份 JSON（一個 additionalContext）輸出；沒話要說就什麼都不印。
    # （0.5.1 的 (b) 摘要提醒、(c) 每小時存檔點在 0.5.2 拿掉，改由每小時排程 daily-log-<代號> 做，見 000_Agent/workflows/schedules.md；代號 (d) 沿用。）
    # 狀態資料夾：Claude 是 .claude/hooks/state/，Codex 是 .codex/hooks/state/（兩邊分開，同一個資料夾兩邊各開一場也不會互蓋；.gitignore 不收）。
    # ---- (d) context 用量提醒（ctx_remind）----
    # 對話的 context 快滿時，提醒助理請使用者「收工」；收工做完後由助理用 mcp__ccd_session__start_session 開新 session 接著做，
    # 舊對話留著（沒有這個工具才請使用者自己開新對話），不叫使用者 /clear。提醒文字沒有雙引號、反斜線（直接放進 JSON 字串）。
    # Claude（不帶第二個參數）：
    # 用量從對話紀錄（transcript）讀：Claude 桌面版的 Code 分頁不跑 statusline、hook 的 stdin 也沒有模型或視窗大小，
    # 所以視窗預設 1,000,000（環境變數 CLAUDE_CONTEXT_WINDOW 可改）。
    # 門檻：CLAUDE_HANDOFF_SOFT（預設 40%）、CLAUDE_HANDOFF_HARD（預設 70%）；低於 30%（/compact、/clear 之後）歸零重來（SOFT 設得比 30 低時，歸零線跟著降到 SOFT）。
    # 每一級在同一場對話只提一次；記在 <狀態資料夾>/ctx-remind 一個檔（「<session_id> <級數>」），換一場對話就從 0 算。
    # 同一個資料夾同時開兩場對話時，兩場會互相蓋掉這個檔，提醒可能重複出現（可以接受）。stdin 沒有 session_id → 不做這件。
    # Codex（prompt codex）：
    # stdin 的 transcript_path 是 Codex 的對話紀錄（rollout）；讀最後一筆 token_count 事件，
    # 照 Codex 自己畫面上「% context left」的算法（codex-rs/tui 的 percent_of_context_window_remaining）：
    #   用 last_token_usage.total_tokens、視窗用 model_context_window，兩邊都先扣 12000（Codex 的 BASELINE_TOKENS），
    #   剩餘% 四捨五入成整數，已用% = 100 − 剩餘%（跟 Codex 畫面上的數字一樣）。
    # 紀錄裡沒有 model_context_window 時才用環境變數 CODEX_CONTEXT_WINDOW（再沒有就 258400）。
    # 門檻：CODEX_HANDOFF_SOFT／CODEX_HANDOFF_HARD（沒設就沿用 CLAUDE_HANDOFF_SOFT／HARD，再沒有就 40／70）；歸零線一樣是 30%（或 SOFT，取小的）。
    # ---- (e) 記憶提醒 ----
    # 每則使用者打的訊息都帶一句短提醒（放在 (d) 後面），請助理照 buddyos-remember skill 當下記，不用等使用者說「記下來」。
    # 不改用 Stop hook：那樣每則回覆都要多跑一輪，太重。提醒文字沒有雙引號、反斜線（直接放進 JSON 字串）。
    # ---- (f) 今天要改----
    # MEMORY.md 第一個「今天要改：」開頭的行（行首空白不算），冒號後有字 → 放在 (e) 後面帶一句；沒檔、沒這行、冒號後空的 → 不帶。
    # 範本沒有流程會寫這行（通用機制：使用者自己的日記排程之類寫了才有）。內容來自檔案，先拿掉雙引號、反斜線、控制字元再放進 JSON。
    # ---- 共通 ----
    # 不是使用者打的字（系統提醒、背景任務回報、其他 agent／session 傳來的訊息、Codex 的子 agent〔stdin 帶 agent_id〕）→ 都不做。
    # 排程自己跑的對話（訊息開頭是 <scheduled-task …>）也不做：不該塞記憶提醒。
    # 環境變數 BUDDYOS_AGENT_CTX_ONLY=1（scripts/install.sh check 用）→ 只做 (d)，不帶記憶提醒、今天要改（(e)、(f)）。
    # 不刪檔、不清檔；只用 cat、tail、grep、mkdir、mv、printf、date。任何狀況都 exit 0、不擋使用者送出。
    export LC_ALL=C
    IN="$(cat 2>/dev/null)"
    [ -n "$IN" ] || exit 0

    # 不是使用者打的字（系統提醒、背景任務回報、其他 agent／session 傳來的訊息）→ 不做
    case "$IN" in
      *'<task-notification'*|*'<agent-message'*|*'<teammate-message'*|*'<cross-session-message'*) exit 0 ;;
    esac
    # Codex 的子 agent（stdin 帶 agent_id）不是使用者在打字 → 不做
    if [ "$SUB" = codex ] && json_str agent_id; then exit 0; fi

    # prompt 開頭：去掉前面的空白（含跳脫過的 \n \t \r），再看是不是系統塞進來的（stdin 沒有 prompt 這個鍵就不看，照常往下）
    r="${IN#*\"prompt\"}"
    if [ "$r" != "$IN" ]; then
      sep="${r%%\"*}"
      case "$sep" in
        ''|*[!:[:space:]]*) : ;;
        *)
          P="${r#*\"}"
          i=0
          while [ $i -lt 200 ]; do
            case "$P" in
              ' '*) P="${P# }" ;;
              '\n'*|'\t'*|'\r'*) P="${P#??}" ;;
              *) break ;;
            esac
            i=$((i+1))
          done
          case "$P" in
            '<system-reminder>'*|'<scheduled-task'*|'Another Claude session sent a message'*) exit 0 ;;
          esac ;;
      esac
    fi

    get_sid
    resolve_root "$IN"
    [ -n "$PA" ] && [ -d "$PA/000_Agent" ] || exit 0
    if [ "$SUB" = codex ]; then SD="$PA/.codex/hooks/state"; else SD="$PA/.claude/hooks/state"; fi

    OUT=""   # 要跟助理說的話（已是 JSON 字串內容；各段之間空一行）
    add_out() { if [ -n "$OUT" ]; then OUT="$OUT\\n\\n$1"; else OUT="$1"; fi; }

    # ---- (d) context 用量提醒：要提醒就把話放進 OUT；任何讀不到、算不出來 → return（不影響上面幾件）----
    ctx_remind() {
    [ -n "$SID_OK" ] || return 0
    # 對話紀錄的路徑：JSON 的 \\ → \、\/ → /；Windows 的 C:\… 換成 C:/…（Git Bash 讀得到）
    json_str transcript_path || return 0
    TP="$JV"
    PSL='\\/'                       # 樣式：一個反斜線接 /（寫成變數，bash 3.2 直接寫在 ${//} 裡對不到）
    TP="${TP//$PSL//}"
    TP="${TP//\\\\/\\}"
    case "$TP" in [A-Za-z]:\\*) TP="${TP//\\//}" ;; esac
    [ -n "$TP" ] && [ -f "$TP" ] || return 0

    num_of() {   # num_of <鍵>：U 裡第一個 "鍵": 數字，放 NV（沒有就 0）
      local r="${U#*\"$1\":}"
      NV=0
      [ "$r" != "$U" ] || return 0
      r="${r#"${r%%[! ]*}"}"
      r="${r%%[!0-9]*}"
      r="${r#"${r%%[!0]*}"}"                   # 去掉開頭的 0（免得被當八進位）
      [ -n "$r" ] && [ ${#r} -le 12 ] && NV="$r"
      return 0
    }
    env_int() {   # env_int <值> <預設>：正整數才用，否則用預設，放 EV
      local v="$1"
      v="${v#"${v%%[!0]*}"}"
      case "$v" in ''|*[!0-9]*) EV="$2"; return 0 ;; esac
      [ ${#v} -le 9 ] && EV="$v" || EV="$2"
      return 0
    }

    if [ "$SUB" = codex ]; then
      # Codex：最後一筆有用量的 token_count 事件（info 是 null 的那種沒有 last_token_usage，篩掉）。
      # 先看檔尾 2MB；單一筆工具輸出很大時可能整段都沒有 token_count，再放寬到 8MB 看一次。
      for TB in 2097152 8388608; do
        LINE="$(tail -c $TB "$TP" 2>/dev/null | grep -F '"type":"event_msg"' | grep -F '"payload":{"type":"token_count"' \
          | grep -F '"last_token_usage":{' | tail -n 1)"
        [ -n "$LINE" ] && break
      done
      [ -n "$LINE" ] || return 0
      U="${LINE#*\"last_token_usage\":}"
      num_of total_tokens; TOK=$NV
      [ "$TOK" -gt 0 ] || return 0
      U="$LINE"
      num_of model_context_window; WIN=$NV
      if [ "$WIN" -le 0 ]; then env_int "$CODEX_CONTEXT_WINDOW" 258400; WIN=$EV; fi
      env_int "$CLAUDE_HANDOFF_SOFT" 40; env_int "$CODEX_HANDOFF_SOFT" "$EV"; SOFT=$EV
      env_int "$CLAUDE_HANDOFF_HARD" 70; env_int "$CODEX_HANDOFF_HARD" "$EV"; HARD=$EV
      # Codex 的算法：扣掉 12000 基準，剩餘% 四捨五入（正數的 .round() = 加 0.5 取整）
      BASE=12000
      [ "$WIN" -gt $BASE ] || return 0
      EFF=$(( WIN - BASE ))
      USED=$(( TOK - BASE )); [ $USED -lt 0 ] && USED=0
      REM=$(( EFF - USED )); [ $REM -lt 0 ] && REM=0
      PCT=$(( 100 - (REM * 200 + EFF) / (2 * EFF) ))
      [ $PCT -lt 0 ] && PCT=0; [ $PCT -gt 100 ] && PCT=100
      # 比門檻就用這個整數（跟 Codex 畫面一致）：下面的 TOTAL*100 vs 門檻*WIN 變成 PCT*100 vs 門檻*100
      TOTAL=$PCT; WIN=100
    else
      # Claude：最後一筆主對話（不是子 agent）的助理回覆用量：只看檔尾 2MB，用 grep 篩、不逐字掃
      LINE="$(tail -c 2097152 "$TP" 2>/dev/null | grep -F '"usage"' | grep -F '"type":"assistant"' \
        | grep -v -F '"type":"user"' | grep -v -E '"isSidechain": ?true' | tail -n 1)"
      [ -n "$LINE" ] || return 0
      U="${LINE#*\"usage\":}"
      num_of input_tokens; T1=$NV
      num_of cache_creation_input_tokens; T2=$NV
      num_of cache_read_input_tokens; T3=$NV
      TOTAL=$(( T1 + T2 + T3 ))
      [ "$TOTAL" -gt 0 ] || return 0
      env_int "$CLAUDE_CONTEXT_WINDOW" 1000000; WIN=$EV
      env_int "$CLAUDE_HANDOFF_SOFT" 40; SOFT=$EV
      env_int "$CLAUDE_HANDOFF_HARD" 70; HARD=$EV
      PCT=$(( (TOTAL * 100 + WIN / 2) / WIN ))   # 給人看的百分比（四捨五入）；比門檻用下面的精確比較
      [ $PCT -gt 100 ] && PCT=100
    fi

    # 讀狀態：同一場對話才沿用級數
    SF="$SD/ctx-remind"
    LVL=0
    if [ -r "$SF" ]; then
      read -r s_sid s_lvl < "$SF" 2>/dev/null
      if [ "$s_sid" = "$SID" ]; then
        case "$s_lvl" in 1|2) LVL=$s_lvl ;; esac
      fi
    fi
    save_lvl() {   # 先寫 .tmp 再換名，蓋掉原本那一個檔
      mkdir -p "$SD" 2>/dev/null || return 1
      printf '%s %s\n' "$SID" "$1" 2>/dev/null > "$SF.tmp" || return 1
      mv -f "$SF.tmp" "$SF" 2>/dev/null
    }

    RST=30; [ "$SOFT" -lt 30 ] && RST=$SOFT   # 歸零線：30%，SOFT 更低時用 SOFT（不然低門檻永遠跳不出來）
    if [ $(( TOTAL * 100 )) -lt $(( RST * WIN )) ]; then
      [ "$LVL" != 0 ] && save_lvl 0
      return 0
    fi
    TEXT=""
    if [ $(( TOTAL * 100 )) -ge $(( HARD * WIN )) ] && [ "$LVL" -lt 2 ]; then
      NEWL=2
      TEXT="【收工提醒】⚠️ 已用約 ${PCT}%，接近自動壓縮，細節會丟。這輪答完就請使用者說「收工」，不要再開新工作。收工做完後，有 mcp__ccd_session__start_session 工具就用它幫使用者開新 session（initiation 用 user_asked、context 用 fresh，prompt 寫要接著做的事，並請新 session 先讀 000_Agent/memory/daily/ 最新一份日誌），舊對話留著；沒有這個工具才請使用者自己開新對話。不要叫使用者 /clear。（hook 自動注入；使用者說不要就尊重。）"
    elif [ $(( TOTAL * 100 )) -ge $(( SOFT * WIN )) ] && [ "$LVL" -lt 1 ]; then
      NEWL=1
      TEXT="【收工提醒】這場對話已用掉 context 約 ${PCT}%。先把手上這段做完、正常回答；在下一個段落點提醒使用者說「收工」把今天的進度記下來。收工後由助理用 mcp__ccd_session__start_session 開新 session 接著做、舊對話留著（沒有這個工具才請使用者自己開新對話），不要叫使用者 /clear。（hook 自動注入；使用者說不要就尊重。）"
    fi
    [ -n "$TEXT" ] || return 0
    # 狀態存不了就不提醒（免得每一則都提醒一次）
    save_lvl "$NEWL" || return 0
    add_out "$TEXT"
    return 0
    }
    ctx_remind

    # ---- (e) 記憶提醒：每則都帶（install.sh check 的 BUDDYOS_AGENT_CTX_ONLY=1 不帶）----
    [ "$BUDDYOS_AGENT_CTX_ONLY" = 1 ] || add_out '（記憶提醒）這則若有糾正或肯定你的做法、待辦、他腦袋裡的知識、東西在哪、參考素材、人和分工或同事的叫法、查證或比較出的結論（沒拍板的標待決），當下照 buddyos-remember skill 記；閒聊不記。'

    # ---- (f) 今天要改：MEMORY.md 有「今天要改：」那行、冒號後有字 → 每則都帶（跟 (e) 一樣 BUDDYOS_AGENT_CTX_ONLY=1 不帶）----
    # 只讀第一行；去 \r、前後空白；內容要直接放進 JSON 字串，先拿掉雙引號、反斜線、控制字元（跟 hooks/auto-upgrade.sh 同一套 tr -d）。
    if [ "$BUDDYOS_AGENT_CTX_ONLY" != 1 ] && [ -r "$PA/000_Agent/memory/MEMORY.md" ]; then
      tval=""
      while IFS= read -r line || [ -n "$line" ]; do
        line="${line#"${line%%[![:space:]]*}"}"
        case "$line" in
          "今天要改："*) tval="${line#"今天要改："}"; break ;;
        esac
      done < "$PA/000_Agent/memory/MEMORY.md"
      tval="$(printf '%s' "$tval" | LC_ALL=C tr -d '"\\' | LC_ALL=C tr -d '\000-\037\177')"
      tval="${tval#"${tval%%[![:space:]]*}"}"
      tval="${tval%"${tval##*[![:space:]]}"}"
      [ -n "$tval" ] && add_out "（今天要改）${tval}（每則都看：回覆前先照這件做）"
    fi

    # 合成一份輸出：沒話要說就什麼都不印（文字裡沒有雙引號、反斜線，換行已寫成 \n）
    [ -n "$OUT" ] && printf '{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "%s"}}\n' "$OUT"
    exit 0
    ;;
  postcompact)
    # PostCompact（0.8.6，只有 Claude）：把 stdin 的 compact_summary（壓縮摘要全文）存成
    #   000_Agent/memory/compact/<YYYY-MM-DD>-<session_id 前 8 碼>.md（沒有 session_id → nosid）；資料夾沒有就 mkdir -p。
    #   同名已存在 → 加 -2、-3…（set -C 開檔，已存在就換下一個名字，不蓋檔；最多試到 -99）。排程自己跑的對話也照存。
    #   檔頭一行「# 壓縮摘要 <日期> <時間>（對話 <8 碼>，<trigger>）」，空一行接摘要原文（解開 \n \t \" \\ \/；\uXXXX 原樣留著）。
    #   沒有 compact_summary 或是空的 → 不寫。任何狀況 exit 0、不輸出（PostCompact 不能影響對話，只做存檔）。
    #   這是 hook 唯一會存對話內容的地方（壓縮摘要由模型寫，可能有客戶名字）：只存本機助理資料夾，跟日誌一樣由存檔點／備份帶走。
    #   摘要可能有幾十 KB：bash 3.2 對長字串做 ${x#*…}、${x//…} 會慢到幾分鐘（實測），所以長字串一律交給 awk（照位元組跑）：
    #     第 1 趟印「摘要有沒有字（1／0）」＋拿掉摘要後的短 JSON（session_id、trigger、cwd 從這份取）；第 2 趟把摘要解跳脫直接寫進檔。
    IN="$(cat 2>/dev/null)"
    export LC_ALL=C
    [ -n "$IN" ] || exit 0
    ORIG="$IN"
    # pc_awk <模式 meta|body>：從 stdin 的 JSON 找 "compact_summary": "…"
    #   meta → 第一行 1（摘要有非空白字）或 0（沒有這個鍵、不是字串、空的），接著印拿掉摘要值的其餘 JSON
    #   body → 印解開跳脫的摘要（\n \t \" \\ \/ \b \f；\r 拿掉；\uXXXX 原樣留著）
    pc_awk() {
      awk -v mode="$1" 'BEGIN { RS = "\001" } { s = s $0 } END {
        key = "\"compact_summary\""; k = index(s, key)
        if (!k) { if (mode == "meta") printf "0\n%s", s; exit }
        i = k + length(key); n = length(s)
        while (i <= n && index(" \t\r\n", substr(s, i, 1))) i++
        if (substr(s, i, 1) != ":") { if (mode == "meta") printf "0\n%s", s; exit }
        i++
        while (i <= n && index(" \t\r\n", substr(s, i, 1))) i++
        if (substr(s, i, 1) != "\"") { if (mode == "meta") printf "0\n%s", s; exit }
        i++; st = i; has = 0
        while (i <= n) {
          c = substr(s, i, 1)
          if (c == "\"") break
          if (c == "\\") {
            if (mode == "body") {
              printf "%s", substr(s, st, i - st)
              e = substr(s, i + 1, 1)
              if (e == "n") printf "\n"; else if (e == "t") printf "\t"; else if (e == "r") ;
              else if (e == "b" || e == "f") ; else if (e == "u") printf "\\u"; else printf "%s", e
            }
            if (substr(s, i + 1, 1) != "n" && substr(s, i + 1, 1) != "t" && substr(s, i + 1, 1) != "r") has = 1
            i += 2; st = i; continue
          }
          if (c !~ /[ \t\r\n]/) has = 1
          i++
        }
        if (mode == "body") { printf "%s", substr(s, st, i - st); exit }
        printf "%d\n%s%s", has, substr(s, 1, k - 1), substr(s, i + 1)
      }' 2>/dev/null
    }
    META="$(printf '%s' "$IN" | pc_awk meta)"
    case "$META" in 1*) ;; *) exit 0 ;; esac
    IN="${META#*$'\n'}"                       # 之後只用拿掉摘要的短 JSON（get_sid、json_str、resolve_root 都讀 $IN）
    get_sid
    S8="${SID:0:8}"
    TRG=""; json_str trigger && TRG="${JV//[!A-Za-z]/}"
    resolve_root "$IN"
    [ -n "$PA" ] && [ -d "$PA/000_Agent" ] || exit 0
    now_parts || exit 0
    CD="$PA/000_Agent/memory/compact"
    mkdir -p "$CD" 2>/dev/null || exit 0
    set -C                                    # 開檔時同名已存在就失敗（不蓋檔），換下一個名字
    k=1
    while [ $k -le 99 ]; do
      if [ $k -eq 1 ]; then CF="$CD/$DAY-$S8.md"; else CF="$CD/$DAY-$S8-$k.md"; fi
      if [ ! -e "$CF" ] && { : 2>/dev/null > "$CF"; } 2>/dev/null; then
        { printf '# 壓縮摘要 %s %s（對話 %s，%s）\n\n' "$DAY" "$HM" "$S8" "${TRG:-unknown}"
          printf '%s' "$ORIG" | pc_awk body
          printf '\n'; } 2>/dev/null >> "$CF"
        break
      fi
      k=$((k+1))
    done
    exit 0
    ;;
  start) ;;
  # 認不得的模式 → 什麼都不做（0.6.3 檢查過，維持放行）：設定檔只會用 start／end／prompt／schedgate／pretool，
  #   安全關卡的 pretool 在檔案最前面就轉交走了，走不到這裡；改成擋反而會讓之後新增的提醒模式在舊程式上卡住使用者。
  *) exit 0 ;;
esac

# ===== start =====
# 語系：(3.5) 要照「字元數」量 MEMORY.md（中文一字算 1），${#var} 只有在 UTF-8 語系下才照字元算。
# 依序試 en_US.UTF-8、C.UTF-8、zh_TW.UTF-8（含小寫 utf8 寫法，Git Bash 有時只認這種）；在子殼先設再量「中」的長度，等於 1 才算設到
# （語系不存在時 bash 會在 stderr 警告並退回 C，子殼吞掉警告）。一個都設不到 → LC_ALL=C 照位元組算。
IN="$(cat 2>/dev/null)"   # stdin 只拿來找 cwd（最後退路）
UTF8=""
for loc in en_US.UTF-8 C.UTF-8 zh_TW.UTF-8 en_US.utf8 C.utf8 zh_TW.utf8; do
  if ( export LC_ALL="$loc"; t="中"; [ "${#t}" -eq 1 ] ) 2>/dev/null; then
    export LC_ALL="$loc"; UTF8=1; break
  fi
done
[ -n "$UTF8" ] || export LC_ALL=C
resolve_root "$IN"
NL=$'\n'
D="$PA/000_Agent/memory/daily"
ctx=""   # 要注入的提醒；一個提醒都沒有 → 什麼都不印
add_ctx() { if [ -n "$ctx" ]; then ctx="${ctx}${NL}${NL}$1"; else ctx="$1"; fi; }

# (2) 回顧提醒
today="$(date +%Y-%m-%d)"   # 本地時間
to_epoch() {   # 先試 BSD date（Mac），再試 GNU date（Git Bash）；換回日期要跟原字串一樣才算數（擋掉 2026-13-45 這種被自動進位的）
  local s
  s="$(date -j -f %Y-%m-%d "$1" +%s 2>/dev/null)" && [ "$(date -j -r "$s" +%Y-%m-%d 2>/dev/null)" = "$1" ] && { echo "$s"; return 0; }
  s="$(date -d "$1" +%s 2>/dev/null)" && [ "$(date -d "@$s" +%Y-%m-%d 2>/dev/null)" = "$1" ] && { echo "$s"; return 0; }
  return 1
}
if [ "$SUB" = codex ]; then RSF="$PA/.codex/hooks/state/review-reminded"; else RSF="$PA/.claude/hooks/state/review-reminded"; fi
rmark=""; [ -r "$RSF" ] && read -r rmark < "$RSF" 2>/dev/null
if [ ! -e "$D/$today.md" ] && [ "$rmark" != "$today" ]; then
  M="$PA/000_Agent/memory/MEMORY.md"
  if [ -r "$M" ]; then
    val=""; found=""
    while IFS= read -r line || [ -n "$line" ]; do
      case "$line" in
        "上次回顧："*) val="${line#"上次回顧："}"; found=1; break ;;
      esac
    done < "$M"
    val="${val//$'\r'/}"
    val="${val#"${val%%[![:space:]]*}"}"
    val="${val%"${val##*[![:space:]]}"}"
    if [ -n "$found" ] && [ -n "$val" ]; then
      last_s=""; today_s=""
      case "$val" in
        [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9])
          last_s="$(to_epoch "$val")"; today_s="$(to_epoch "$today")" ;;
      esac
      case "$last_s:$today_s" in
        :*|*:|*[!0-9:]*)
          add_ctx "（回顧日期檢查失敗：看不懂日期「${val}」）" ;;
        *)
          days=$(( (today_s - last_s + 43200) / 86400 ))   # 加半天再取整，避開日光節約時間
          if [ $days -gt 7 ]; then
            add_ctx "【提醒】距上次每週回顧（${val}）已 ${days} 天，超過 7 天。請在這場對話的第一個回答開頭用一句話問使用者：「上次回顧是 ${days} 天前，要我現在幫你做一次每週回顧嗎？」不要叫使用者打任何指令。使用者說好 → 讀 000_Agent/workflows/weekly-review.md 照「步驟」做（看最近 7 天日誌和 feedback_、整理、建議規則和要做成 skill 的事、只列不寫，最後更新 MEMORY.md 的上次回顧）；說不用 → 這場對話不再提。之後的回答不要再提。"
            # 記下今天已提醒（日誌檔現在不是 hook 建的，要靠這個才能做到一天只提一次）；寫不進去就算了
            if [ "$BUDDYOS_AGENT_CTX_ONLY" != 1 ] && mkdir -p "${RSF%/*}" 2>/dev/null; then printf '%s\n' "$today" 2>/dev/null > "$RSF"; fi
          fi ;;
      esac
    fi
  else
    add_ctx "（回顧日期檢查失敗：讀不到 MEMORY.md）"
  fi
fi

# (3) 排程還沒建（Claude、Codex 文字不同）：MEMORY.md 沒有「排程：」這行、或後面是空的 → 請助理照 schedules.md 建
if [ -r "$PA/000_Agent/memory/MEMORY.md" ]; then
  sval=""
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      "排程："*) sval="${line#"排程："}"; break ;;
    esac
  done < "$PA/000_Agent/memory/MEMORY.md"
  sval="${sval//$'\r'/}"
  sval="${sval#"${sval%%[![:space:]]*}"}"
  if [ -z "$sval" ] && [ "$SUB" = codex ]; then
    add_ctx "【排程還沒建】這個助理的自動排程（每小時整理日誌和存檔、每週回顧、每天早安整理、平日每小時整理訊息）還沒建。請在這場對話先照常回答使用者的第一則訊息，接著讀 000_Agent/workflows/schedules.md，照裡面「Codex 路徑」做：用 Codex 內建的排程（automation）工具建好四個排程（先搜尋、列出可用的工具，工具可能延後載入；建之前先列現有排程、以名字去重；排程的資料夾就是這個助理資料夾）。建好後請使用者到 Codex 桌面版左邊的 Scheduled 裡各按一次 Run now。找不到排程工具、建失敗、或這裡是 Codex CLI／IDE（沒有 Scheduled）→ 不要換方法繞過，照「Codex 路徑」的退路，把名稱、RRULE、prompt、資料夾整理成一張卡片請使用者到桌面版 Scheduled 手動建，說一句就好。這場對話正在跑 buddyos-setup（建助理）→ 先把 buddyos-setup 做完再做這件。（hook 自動注入）"
  elif [ -z "$sval" ]; then
    add_ctx "【排程還沒建】這個助理的自動排程（每小時整理日誌和存檔、每週回顧、每天早安整理、平日每小時整理訊息）還沒建。請在這場對話先照常回答使用者的第一則訊息，接著讀 000_Agent/workflows/schedules.md 照做：用排程工具建好排程（排程工具可能要先搜尋、載入才看得到，搜過還是沒有才算沒有；排程的資料夾就是這場對話的資料夾，先用 pwd 確認是這個助理資料夾），建好後請使用者在左邊的 Routines（排程）裡每個各按一次「Run now（立即執行）」，之後自動跑才不會卡在允許視窗。搜過還是沒有排程工具、或建排程被擋 → 不要換方法繞過，照那份的退路做，說一句就好。這場對話正在跑 buddyos-setup（建助理）→ 先把 buddyos-setup 做完再做這件。（hook 自動注入）"
  fi
fi

# (3.5) 索引太長：MEMORY.md（去頭尾空白後）超過 MEMWARN 字元 → 提醒助理建議瘦身
MEMWARN=5000
MEMLEN=0
if [ -r "$PA/000_Agent/memory/MEMORY.md" ]; then
  c="$(cat "$PA/000_Agent/memory/MEMORY.md" 2>/dev/null)"
  c="${c#"${c%%[![:space:]]*}"}"
  c="${c%"${c##*[![:space:]]}"}"
  MEMLEN=${#c}
fi
if [ "$MEMLEN" -gt $MEMWARN ]; then
  add_ctx "【索引變長了】MEMORY.md 已經 ${MEMLEN} 字，再長每次開場要讀的就太多。請找適當時機跟使用者說一句：下次每週回顧時把索引瘦身（先拿掉做完、不會再問的；長清單搬到 000_Agent/memory/ 自己的檔、索引留一行指過去；不把好幾個檔併成一行）；他說現在就做，就照 000_Agent/workflows/memory-tidy.md 第 5 步「索引」那點列出建議，他說好才改。這場對話只提一次。（hook 自動注入）"
fi

# (3.6) 給 Claude 的指示還沒貼（只有 Claude）：MEMORY.md 沒有「給 Claude 的指示：」這行、或後面是空的 → 請助理帶使用者貼
if [ "$SUB" != codex ] && [ -r "$PA/000_Agent/memory/MEMORY.md" ]; then
  ival=""
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      "給 Claude 的指示："*) ival="${line#"給 Claude 的指示："}"; break ;;
    esac
  done < "$PA/000_Agent/memory/MEMORY.md"
  ival="${ival//$'\r'/}"
  ival="${ival#"${ival%%[![:space:]]*}"}"
  if [ -z "$ival" ]; then
    add_ctx "【給 Claude 的指示還沒貼】使用者還沒在 claude.ai 的「給 Claude 的指示」貼助理那一行：不貼的話，在 chat／Cowork 裡助理不會主動查他的資料夾、也不會照他的規則記。請在這場對話先照常回答使用者的第一則訊息（同時有【排程還沒建】就先把排程做完），接著照 /buddyos-create 的 01「建完之後」第 3 步帶他貼，只講一次：請他到 Claude Desktop「設定 → 帳號（Account）→ 給 Claude 的指示（Instructions for Claude）」，把下面這行貼上（原本已有內容就加在最上面一行），貼好回「好了」；只在 Code 分頁用、不用 chat／Cowork 的可以說「跳過」。這行用程式碼區塊原樣顯示給他：${NL}- 這場對話如果還沒叫過 buddyos skill，先叫它，照它的規則做；要查很多東西或改好幾個檔的大工作，再交給 buddyos agent 做。${NL}他說好了 → 在 000_Agent/memory/MEMORY.md 寫一行「給 Claude 的指示：<今天日期 date +%F> 貼好」；說跳過 → 寫「給 Claude 的指示：<今天日期> 跳過」（已經有這行就改那行；沒有就加在「排程：」那行下面，沒有「排程：」就加在「上次回顧：」下面）。寫了之後開場就不再提。他沒回、或說等一下 → 不寫、不追問，下次開場會再提。這場對話是排程自己跑的（第一則訊息開頭是 <scheduled-task）→ 不做也不提。這場對話正在跑 buddyos-setup（建助理）→ 不用另外做，/buddyos-create 的「建完之後」會帶。（hook 自動注入）"
  fi
fi

# (3.7) 壓縮後先讀交接檔：SessionStart 來源是 compact，且 100_Todo/handoffs/ 有 .md（README.md 不算）→ 放在最前面帶一句
SRCK=""; json_str source && SRCK="$JV"
if [ "$SRCK" = compact ]; then
  HO=""
  for f in "$PA/100_Todo/handoffs/"*.md; do
    [ -f "$f" ] || continue
    case "${f##*/}" in README.md) continue ;; esac
    HO="${f##*/}"                         # glob 照檔名排序，最後一個 = 檔名最新的
  done
  if [ -n "$HO" ]; then
    hline="【對話剛被壓縮】前面的細節可能沒留住。先讀 100_Todo/handoffs/${HO}（最新一份交接檔）再繼續；那份跟這場無關就照常做。（hook 自動注入）"
    if [ -n "$ctx" ]; then ctx="${hline}${NL}${NL}${ctx}"; else ctx="$hline"; fi
  fi
fi

# (3.8) 近期重點：來源是 startup／resume／clear／compact（stdin 沒有 source 也算，例：install.sh check）→ 帶一段；fork 等其他來源不帶
#   ① 000_Agent/memory/daily/ 檔名日期最新的 3 份（YYYY-MM-DD.md，不晚於今天）裡「- 標籤：【高】…」的條目（含續行），加「M/D HH:MM」出處；
#      相容舊寫法：標題（# 開頭的行）含【高】的整段（到下一個標題前）
#      同一份日誌有「取代 HH:MM」→ 那個時段的【高】待辦不帶（細節見下面讀日誌那段的註解）
#   （不再帶記憶整理報告的「要問主人的」：要主人回答的題改放 Ask_God，見 (3.85)）
#   合計 HL_MAX 字（UTF-8 語系照字元；設不到 UTF-8 就照位元組放寬成 3 倍）：超過先從最舊的日誌條目整條拿掉；只剩一段還超過 → 截斷加「…（後略）」
#   都沒有 → 不帶。內容放進 JSON 前由 (4) 統一跳脫。只用 bash 內建、不叫模型；讀不到的檔就跳過。
case "$SRCK" in
  ''|startup|resume|clear|compact) HL_ON=1 ;;
  *) HL_ON="" ;;
esac
if [ -n "$HL_ON" ]; then
  HL_MAX=2000; [ -n "$UTF8" ] || HL_MAX=6000
  # ① 日誌：先列出檔名日期最新的 3 份（由舊到新）
  DF=""; n=0
  for f in "$D/"[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].md; do
    [ -f "$f" ] && [ -r "$f" ] || continue
    b="${f##*/}"; b="${b%.md}"
    [[ "$b" > "$today" ]] && continue          # 未來日期的檔不算
    DF="${DF}${f}${NL}"; n=$((n+1))
  done
  if [ $n -gt 3 ]; then
    i=0; keep=""
    while IFS= read -r f; do
      [ -n "$f" ] || continue
      i=$((i+1)); [ $i -gt $((n-3)) ] && keep="${keep}${f}${NL}"
    done <<EOF
$DF
EOF
    DF="$keep"
  fi
  # 每個條目（或段）一個元素，由舊到新（日期舊的先、同一天照檔內順序）
  #   主要寫法：「- 標籤：【高】…」那一行（全形或半形冒號，冒號後緊接【高】），連同底下的續行（到下一個「- 」開頭的行或標題前）；
  #     前面加出處「M/D HH:MM 」（HH:MM 取自它所屬的「## HH:MM …」標題；沒有就只寫日期），【高】拿掉。例：「10/29 18:40 決定：…」
  #   相容：標題本身含【高】→ 整段（到下一個標題前）帶，前面加「（日誌 YYYY-MM-DD）」；這種段裡的條列不再另外抓。
  HLS=(); HLN=0
  hl_push() {   # 去尾端空白後放進 HLS
    local v="$1"
    v="${v%"${v##*[![:space:]]}"}"
    [ -n "$v" ] || return 0
    HLS[$HLN]="$v"; HLN=$((HLN+1))
  }
  #   0.8.7 被取代的待辦不帶：同一份日誌裡有任何一行寫「取代 HH:MM」（全形、半形括號都算，括號不看；「取代」和時間中間可有空白；
  #     例「（取代 00:40 待辦）」「取代 00:40」；一行可有好幾個「取代」）→ 同一天「## HH:MM …」那段裡標籤是「待辦」的【高】條目都不帶。
  #     取捨：標記只寫時段、沒指哪一條，所以那個時段的【高】待辦有幾條就全部拿掉（可能多拿掉沒被取代的那條，原文還在日誌裡）；
  #     只拿「待辦」，同時段的「決定」「做了」照帶；標記只看同一天（別天的「取代」不影響）；標題含【高】的舊寫法整段不受影響；
  #     「取代」這行本身照常判斷（它是【高】就照帶，標記文字不拿掉）。日誌只追加、舊條目不改，所以靠新條目的標記判斷。
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    b="${f##*/}"; b="${b%.md}"
    mo="${b:5:2}"; dd="${b:8:2}"; md="${mo#0}/${dd#0}"
    sec=""; insec=""; fence=""; item=""; tm=""; itm=""; ilab=""
    FB=(); FBT=(); FBL=(); FBN=0; RPL=" "    # 這份日誌先暫存（值、所屬時段、標籤），整份讀完再扣掉被取代的待辦
    fb_push() { FB[$FBN]="$1"; FBT[$FBN]="$2"; FBL[$FBN]="$3"; FBN=$((FBN+1)); }
    while IFS= read -r line || [ -n "$line" ]; do
      line="${line%$'\r'}"
      case "$line" in '```'*) if [ -n "$fence" ]; then fence=""; else fence=1; fi ;; esac
      if [ -z "$fence" ]; then                    # 收「取代 HH:MM」的時間
        rr="$line"
        while :; do
          case "$rr" in *'取代'*) ;; *) break ;; esac
          rr="${rr#*取代}"; x="${rr#"${rr%%[! ]*}"}"
          case "$x" in [0-9][0-9]:[0-9][0-9]*) RPL="${RPL}${x:0:5} " ;; esac
        done
      fi
      ishead=""; h=""
      if [ -z "$fence" ]; then
        case "$line" in
          '#'*)
            h="${line%%[!#]*}"
            case "${line#"$h"}" in ' '*|'') ishead=1 ;; esac ;;
        esac
      fi
      isbul=""
      if [ -z "$ishead" ] && [ -z "$fence" ] && [ -z "$insec" ]; then
        case "$line" in '- '*) isbul=1 ;; esac
      fi
      if [ -n "$ishead" ]; then                  # 標題：收掉上一段／上一條
        [ -n "$insec" ] && fb_push "（日誌 ${b}）${NL}${sec}" "" ""
        [ -n "$item" ] && fb_push "$item" "$itm" "$ilab"
        sec=""; insec=""; item=""
        case "$line" in *'【高】'*) insec=1 ;; esac
        if [ "$h" = '##' ]; then                 # 記下這個 ## 標題的 HH:MM（標題前面可有【x】）
          t="${line#\#\# }"; t="${t#【?】}"; t="${t#"${t%%[![:space:]]*}"}"
          case "$t" in [0-9][0-9]:[0-9][0-9]*) tm="${t:0:5}" ;; *) tm="" ;; esac
        fi
      elif [ -n "$isbul" ]; then                 # 新的一條：收掉上一條，看這條是不是「標籤：【高】」
        [ -n "$item" ] && fb_push "$item" "$itm" "$ilab"
        item=""
        r="${line#- }"
        for c in '：' ':'; do
          lab="${r%%"$c"*}"
          if [ "$lab" != "$r" ]; then
            aft="${r#*"$c"}"
            case "$aft" in '【高】'*)
              item="${md}${tm:+ $tm} ${lab}${c}${aft#【高】}${NL}"; itm="$tm"
              ilab="${lab#"${lab%%[![:space:]]*}"}"; ilab="${ilab%"${ilab##*[![:space:]]}"}" ;;
            esac
            break
          fi
        done
      elif [ -n "$item" ]; then                  # 續行
        item="${item}${line}${NL}"
      fi
      [ -n "$insec" ] && sec="${sec}${line}${NL}"
    done < "$f"
    [ -n "$insec" ] && fb_push "（日誌 ${b}）${NL}${sec}" "" ""
    [ -n "$item" ] && fb_push "$item" "$itm" "$ilab"
    k=0
    while [ $k -lt $FBN ]; do
      if [ "${FBL[$k]}" = '待辦' ] && [ -n "${FBT[$k]}" ]; then
        case "$RPL" in *" ${FBT[$k]} "*) k=$((k+1)); continue ;; esac
      fi
      hl_push "${FB[$k]}"
      k=$((k+1))
    done
  done <<EOF
$DF
EOF
  TQ=""   # 不帶整理報告（見 (3.85)）；hl_join 照舊認 TQ，留空
  # 合計上限：從最舊的日誌段拿掉
  hl_join() {   # 把 HLS[s..] 和 TQ 接成 HL
    local k=$1
    HL=""
    while [ $k -lt $HLN ]; do
      if [ -n "$HL" ]; then HL="${HL}${NL}${NL}${HLS[$k]}"; else HL="${HLS[$k]}"; fi
      k=$((k+1))
    done
    if [ -n "$TQ" ]; then
      if [ -n "$HL" ]; then HL="${HL}${NL}${NL}${TQ}"; else HL="$TQ"; fi
    fi
  }
  s=0; hl_join $s
  while [ ${#HL} -gt $HL_MAX ] && [ $s -lt $((HLN-1)) ]; do
    s=$((s+1)); hl_join $s
  done
  # 還超過：只剩一段日誌（或沒有日誌）卻還太長 → 有日誌又有整理報告就先拿掉最後那段日誌，再不行就截斷
  if [ ${#HL} -gt $HL_MAX ] && [ $s -lt $HLN ] && [ -n "$TQ" ] && [ ${#TQ} -le $HL_MAX ]; then
    s=$HLN; hl_join $s
  fi
  if [ ${#HL} -gt $HL_MAX ]; then HL="${HL:0:$HL_MAX}…（後略）"; fi
  if [ -n "$HL" ]; then
    add_ctx "【近期重點】（hook 自動帶入：最近 3 份日誌標【高】的條目，合計約 ${HL_MAX} 字內，超過時舊的先拿掉；要細節再讀原檔。這是背景，不用逐條回報給使用者。）${NL}${HL}"
  fi
fi

# (3.85) Ask_God：來源同 (3.8)（startup／resume／clear／compact，stdin 沒有 source 也算）時，
#   數 100_Todo/ask_god/ 第一層檔名是 YYYY-MM-DD-HHMM-*.md 的檔（＝沒答的題）、檔頭 by 在今天起 3 天內（含已過）的題、
#   100_Todo/ask_god/archive/ 裡檔頭 written_back: no 的題（答了、答案還沒寫回）。只用 bash 內建讀檔頭（前 40 行內），不叫 Python、不列題目內容。
#   3 天＝ask.py 的 SOON_DAYS；算「3 天後」用 date -v+3d（Mac）或 date -d '+3 days'（GNU／Git Bash），兩個都不行就不數快到期。
#   都是 0 → 不說。
if [ -n "$HL_ON" ]; then
  AG="$PA/100_Todo/ask_god"; AGN=0; AGS=0; AGW=0
  AGSOON="$(date -v+3d +%F 2>/dev/null || date -d '+3 days' +%F 2>/dev/null)"
  case "$AGSOON" in [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]) ;; *) AGSOON="" ;; esac
  ag_head() {   # ag_head <檔> <鍵> → AGV（檔頭裡那個鍵的值，去空白和引號；沒有就空）
    AGV=""; local n=0 line
    while IFS= read -r line || [ -n "$line" ]; do
      line="${line%$'\r'}"; n=$((n+1))
      if [ $n -eq 1 ]; then line="${line#$'\xef\xbb\xbf'}"; [ "$line" = "---" ] || return 0; continue; fi
      case "$line" in
        ---*) return 0 ;;
        "$2:"*) AGV="${line#"$2:"}"; AGV="${AGV//[[:space:]\"\']/}"; return 0 ;;
      esac
      [ $n -gt 40 ] && return 0
    done < "$1"
    return 0
  }
  for f in "$AG/"[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]-[0-9][0-9][0-9][0-9]-*.md; do
    [ -f "$f" ] && [ -r "$f" ] || continue
    AGN=$((AGN+1))
    if [ -n "$AGSOON" ]; then
      ag_head "$f" by
      case "$AGV" in [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]) [[ "$AGV" > "$AGSOON" ]] || AGS=$((AGS+1)) ;; esac
    fi
  done
  for f in "$AG/archive/"[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]-[0-9][0-9][0-9][0-9]-*.md; do
    [ -f "$f" ] && [ -r "$f" ] || continue
    ag_head "$f" written_back
    [ "$AGV" = no ] && AGW=$((AGW+1))
  done
  AGL=""
  if [ $AGN -gt 0 ]; then
    AGL="Ask_God 有 ${AGN} 題沒答"
    [ $AGS -gt 0 ] && AGL="${AGL}（其中 ${AGS} 題 3 天內要答）"
    AGL="${AGL}，要看就叫 buddyos-ask-god skill（或說「Ask_God」）。"
  fi
  [ $AGW -gt 0 ] && AGL="${AGL}有 ${AGW} 題答了還沒寫回（答案還沒寫進題目 about 指的檔或決定紀錄），請照 buddyos-ask-god「答完寫回」補寫。"
  if [ -n "$AGL" ]; then
    add_ctx "【Ask_God】${AGL}（hook 自動注入：先照常回答使用者的第一則訊息，最後用一句話提一下；不列題目內容。這場是排程自己跑的〔第一則訊息開頭是 <scheduled-task〕→ 不提。）"
  fi
fi

# (3.9) 舊格式待辦還沒轉：來源是 startup／resume／clear（stdin 沒有 source 也算）時，100_Todo/ 第一層不是日期開頭的 .md
#   （README.md、00_待辦總表.md、todo總表.md、待整理.md、Ask_God.md〔0.9.2〕不算）或 400_Project/<名>/<名>_待辦.md 裡有行首「- [ ] 」→ 帶一句，請助理建議主人打 /buddyos-upgrade 轉。
#   只數到第一個就停（不讀整個資料夾的內容）；只用 bash 內建＋grep。
case "$SRCK" in
  ''|startup|resume|clear)
    OLDTODO=""
    for f in "$PA/100_Todo/"*.md "$PA/400_Project/"*/*_待辦.md; do
      [ -f "$f" ] || continue
      b="${f##*/}"
      case "$b" in README.md|00_待辦總表.md|todo總表.md|待整理.md|Ask_God.md) continue ;; esac
      case "$f" in "$PA/100_Todo/"[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]-[0-9][0-9][0-9][0-9]-*) continue ;; esac
      case "$f" in "$PA/400_Project/"*) d="${f%/*}"; [ "$b" = "${d##*/}_待辦.md" ] || continue ;; esac
      if LC_ALL=C grep -q -E '^[-*] \[ \] ' "$f" 2>/dev/null; then OLDTODO="$f"; break; fi
    done
    if [ -n "$OLDTODO" ]; then
      add_ctx "【舊格式待辦還沒轉】這個助理還有舊格式的待辦（例：${OLDTODO#"$PA/"}，主題檔裡一行一個 - [ ]），新版改成一件一個檔。請在這場對話先照常回答使用者的第一則訊息，最後用一句話建議他打 /buddyos-upgrade，你會先列出要轉哪些、他說好才轉（不刪舊檔、搬進 archive/）。轉完前讀待辦兩邊都看（照 buddyos-todo「過渡」）。這場是排程自己跑的（第一則訊息開頭是 <scheduled-task）→ 不提。（hook 自動注入）"
    fi
    ;;
esac

# (4) 輸出 JSON（自己跳脫；中文原樣）；一個提醒都沒有 → 什麼都不印
[ -n "$ctx" ] || exit 0
ctx="$(printf '%s' "$ctx" | LC_ALL=C tr -d '\000-\010\013\014\016-\037')"   # 拿掉其他控制字元（保留 tab、換行、\r 下面處理）；tr 照位元組跑，免得 UTF-8 語系下遇到壞位元組報 Illegal byte sequence
ctx="${ctx//\\/\\\\}"
ctx="${ctx//\"/\\\"}"
ctx="${ctx//$'\r'/}"
ctx="${ctx//$'\t'/\\t}"
ctx="${ctx//$NL/\\n}"
printf '{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "%s"}}\n' "$ctx"
exit 0
