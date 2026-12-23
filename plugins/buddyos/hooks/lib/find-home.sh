#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# find-home.sh：找「家」＝使用者的助理資料夾（底下同時有 000_Agent/ 和身分牌 .buddyos.env）。
# 給 plugin 的 hook（memory-reminder.sh）source 用，也可以直接跑：
#   bash find-home.sh [起點資料夾]   → 找到就印出絕對路徑、exit 0；找不到什麼都不印、exit 1
# 順序（跟 skills/buddyos/rules/find-home.md 同一套）：
#   ① 從起點（沒給就用目前資料夾）往上找：開在哪個助理資料夾就用哪個，找到就停、不看設定和地址卡
#      （一台電腦可能有好幾個助理，地址卡只記得其中一個）
#   ② 不在任何助理資料夾裡才看：Claude Code plugin 設定 assistant_dir（環境變數 CLAUDE_PLUGIN_OPTION_ASSISTANT_DIR，未驗）
#   ③ ~/.buddyos/home（安裝、升級助理時寫的地址卡，一行絕對路徑）
# 舊版是 ①設定 ②地址卡 ③往上找。
# 每一步都要「同時有 000_Agent/ 和 .buddyos.env」才算家（buddyos_is_home），只有其中一個不算。
# 給 AI 讀的同一套步驟在 skills/buddyos/rules/find-home.md。
# 只讀不寫；不用 bash 4 才有的寫法（Mac 內建 bash 3.2、Windows Git Bash 都能跑）。

# buddyos_is_home <資料夾>：是助理資料夾 → 0
buddyos_is_home() {
  [ -n "$1" ] && [ -d "$1/000_Agent" ] && [ -f "$1/.buddyos.env" ]
}

# buddyos_abs <資料夾>：印實體路徑（跟著連結走）；拿不到就失敗
buddyos_abs() {
  (cd "$1" 2>/dev/null && pwd -P)
}

# buddyos_home_above <起點>：從起點往上找第一個助理資料夾，印出路徑；沒有 → 1
buddyos_home_above() {
  local d
  d="$(buddyos_abs "$1")" || return 1
  [ -n "$d" ] || return 1
  while :; do
    if buddyos_is_home "$d"; then printf '%s\n' "$d"; return 0; fi
    [ "$d" = "/" ] && return 1
    case "$d" in [A-Za-z]:/|/[A-Za-z]) return 1 ;; esac   # Windows 磁碟根目錄
    d="$(dirname "$d")"
    [ -n "$d" ] || return 1
  done
}

# buddyos_home_card：讀地址卡（~/.buddyos/home）；路徑在、是助理資料夾才印出來
buddyos_home_card() {
  local f p
  [ -n "$HOME" ] || return 1
  f="$HOME/.buddyos/home"
  [ -f "$f" ] && [ -r "$f" ] || return 1
  p="$(head -n 1 "$f" 2>/dev/null | tr -d '\r')"
  buddyos_is_home "$p" || return 1
  buddyos_abs "$p"
}

# buddyos_home_config：Claude Code 的 plugin 設定 assistant_dir（有填、而且是助理資料夾才算）
buddyos_home_config() {
  local p="${CLAUDE_PLUGIN_OPTION_ASSISTANT_DIR:-$CLAUDE_PLUGIN_OPTION_assistant_dir}"
  [ -n "$p" ] || return 1
  case "$p" in '~/'*) p="$HOME/${p#\~/}" ;; esac
  buddyos_is_home "$p" || return 1
  buddyos_abs "$p"
}

# buddyos_find_home [起點]：①往上找 ②設定 ③地址卡
buddyos_find_home() {
  buddyos_home_above "${1:-$PWD}" && return 0
  buddyos_home_config && return 0
  buddyos_home_card
}

# 直接執行（不是被 source）時才跑
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  buddyos_find_home "$1" || exit 1
  exit 0
fi
