#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# has-new.sh：每小時日誌的「有沒有新對話」先用程式判斷。
# 為什麼：把「沒新對話就別讀基本規矩」寫在 skill 文字裡，試做時 2 次只照做 1 次（模型被開場習慣拉回去讀規矩）；
#   改成程式判斷，沒新對話就由這支把收尾做完，排程直接結束，不叫 skill、不讀任何規矩。
#   試做實測：沒新對話的一次，成本從約 0.36 美元降到約 0.19 美元。
# 固定檔：install 裝、upgrade 換新（install.sh 的 FIXED_LIST）；.claude/settings.json 範本放行跑它、禁止改寫它。
# 判斷跟 buddyos-daily-log 第 4 步同一套（改其中一邊，另一邊一起改）；測試 tests/daily_log/test_has_new.py。
# 同資料夾的 has-new.py 是同一套的 Python 版（給 Windows 用 PowerShell、沒有 bash 時跑），改這支要一起改那支；
#   兩支輸出比對在 tests/daily_log/test_has_new_py.py。
#
# 用法（在助理資料夾裡跑，或第一個參數給助理資料夾的完整路徑）：
#   bash 000_Agent/scripts/daily-log/has-new.sh [<助理資料夾>]
# 輸出第一行固定是下面兩種之一（排程照第一行決定要不要往下做）：
#   NONE …   沒有新對話、也不是今天第一次跑 → 這支已經補推備份、把 .last-log 更新好了，排程直接結束。
#   RUN …    有新對話，或今天第一次跑 → 第二行起一行一個新對話檔（<檔案>\t<cwd>），叫 buddyos-daily-log 從第 6 步接著做
#            （.last-log.new 已寫好；.last-log 還沒動，由 skill 第 11 步更新）。
# 結束碼一律 0（找不到助理資料夾才 1），不讓排程把它當錯誤重試。
# 做的事＝buddyos-daily-log 第 2～5 步：寫 .last-log.new、第一次跑時建 .last-log、判斷今天第一次跑、找新的對話紀錄
#   （Claude：~/.claude/projects/*/*.jsonl 第一層；Codex：~/.codex/sessions），跳過排程自己跑的對話、子代理、
#   別的助理資料夾的對話（cwd 或它往上任何一層同時有 000_Agent/ 和 .buddyos.env，而且不在這個助理資料夾底下）。
# 只讀對話紀錄、只寫 <日誌>/.last-log、.last-log.new；不刪檔、不上網（NONE 時跑的 backup.sh 推主人自己的備份除外）。
# Mac 內建 bash 3.2 能跑。

# Windows 路徑換成 Git Bash 的寫法再比（2026-11 Windows 使用者回報：日誌整天沒寫）：
#   對話紀錄裡的 cwd 是 C:\\Users\\...（JSON 跳脫成兩個反斜線），pwd 是 /c/Users/...，原本一律比不到；
#   而且沒有 / 的路徑 dirname 會變成「.」，排程又是在助理資料夾裡跑，「.」就被當成「別的助理資料夾」
#   → Windows 上每個對話都被跳過、印 NONE。
#   反斜線（一個或兩個）→ /；開頭盤符 C: 或 c: → /c（盤符一律小寫）；不是 Windows 寫法的原樣不動。
#   只有盤符轉小寫，其他部分大小寫照原樣比（C:\Users\Ming 跟 /c/users/ming 算不同；Windows 不分大小寫，但對話紀錄的 cwd 通常跟實際寫法一樣）。
norm_path() {
  local p="$1" d
  case "$p" in *\\*) p="$(printf '%s' "$p" | sed 's#\\\\#/#g; s#\\#/#g')" ;; esac
  case "$p" in
    [A-Za-z]:|[A-Za-z]:/*)
      d="$(printf '%s' "${p:0:1}" | tr 'A-Z' 'a-z')"
      p="/$d${p:2}" ;;
  esac
  while [ "${#p}" -gt 1 ] && [ "${p%/}" != "$p" ]; do p="${p%/}"; done
  printf '%s' "$p"
}
# 測試用：只印正規化結果，不做別的
if [ "${1:-}" = "--norm-path" ]; then norm_path "${2:-}"; echo; exit 0; fi

LOC="$(norm_path "${1:-$(pwd)}")"
if [ ! -d "$LOC/000_Agent" ]; then
  echo "ERROR 找不到助理資料夾（$LOC 底下沒有 000_Agent/）"
  exit 1
fi
LOG="$LOC/000_Agent/memory/daily"
mkdir -p "$LOG" 2>/dev/null

date -u +%Y-%m-%dT%H:%M:%SZ > "$LOG/.last-log.new"
if [ ! -f "$LOG/.last-log" ]; then
  touch -t "$(date +%Y%m%d)0000" "$LOG/.last-log"
fi
FIRST="否"
if [ "$(date -r "$LOG/.last-log" +%F 2>/dev/null)" != "$(date +%F)" ]; then FIRST="是"; fi

# cwd 是不是「別的助理資料夾」（不在 LOC 底下，而且它或往上任何一層同時有 000_Agent/ 和 .buddyos.env）
is_other_agent() {
  local c
  c="$(norm_path "$1")"
  case "$c/" in "$LOC"/*) return 1 ;; esac
  while [ -n "$c" ] && [ "$c" != "/" ] && [ "$c" != "." ]; do   # 「.」是相對路徑走到底，不是助理資料夾
    if [ -d "$c/000_Agent" ] && [ -f "$c/.buddyos.env" ]; then return 0; fi
    c="$(dirname "$c")"
  done
  return 1
}

scan() {
# Claude：每個專案資料夾第一層的 .jsonl（不看 subagents）
if [ -d "$HOME/.claude/projects" ]; then
  find "$HOME/.claude/projects" -mindepth 2 -maxdepth 2 -name '*.jsonl' -newer "$LOG/.last-log" 2>/dev/null |
  while IFS= read -r f; do
    if grep -m1 '"type":"user"' "$f" 2>/dev/null | grep -q '<scheduled-task'; then continue; fi
    cwd="$(grep -m1 -o '"cwd":"[^"]*"' "$f" 2>/dev/null | head -1 | sed 's/^"cwd":"//; s/"$//')"
    if [ -n "$cwd" ] && is_other_agent "$cwd"; then continue; fi
    printf '%s\t%s\n' "$f" "${cwd:-（不知道）}"
  done
fi

# Codex：有 ~/.codex/sessions 才看
if [ -d "$HOME/.codex/sessions" ]; then
  find "$HOME/.codex/sessions" -name '*.jsonl' -newer "$LOG/.last-log" 2>/dev/null |
  while IFS= read -r f; do
    meta="$(head -1 "$f" 2>/dev/null | head -c 20000)"
    src="$(printf '%s' "$meta" | grep -m1 -o '"thread_source":"[^"]*"' | sed 's/^"thread_source":"//; s/"$//')"
    case "$src" in subagent|guardian_review|automation) continue ;; esac
    cwd="$(printf '%s' "$meta" | grep -m1 -o '"cwd":"[^"]*"' | sed 's/^"cwd":"//; s/"$//')"
    if [ -n "$cwd" ] && is_other_agent "$cwd"; then continue; fi
    printf '%s\t%s\n' "$f" "${cwd:-（不知道）}"
  done
fi
}

LIST="$(scan)"
N=0
[ -n "$LIST" ] && N=$(printf '%s\n' "$LIST" | grep -c .)

if [ "$N" = "0" ] && [ "$FIRST" = "否" ]; then
  # 第 4.5 步：補推之前沒推上去的存檔點（沒接備份會安靜結束）；第 5 步：更新 .last-log
  if [ -d "$LOC/.git" ] && [ -f "$LOC/000_Agent/scripts/backup.sh" ]; then
    (cd "$LOC" && bash 000_Agent/scripts/backup.sh >/dev/null 2>&1)
  fi
  cp -p "$LOG/.last-log.new" "$LOG/.last-log"
  echo "NONE 沒有新對話、也不是今天第一次跑；已補推備份、更新 .last-log，排程到這裡結束。"
else
  echo "RUN 新對話檔 $N 個；今天第一次跑：${FIRST}（上次那天：$(date -r "$LOG/.last-log" +%F 2>/dev/null)）"
  [ -n "$LIST" ] && printf '%s\n' "$LIST"
fi
exit 0
