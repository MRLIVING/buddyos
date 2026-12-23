#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# 新建、升級共用的 Python 探測／執行入口；不下載、不安裝、不改設定。
# bash python.sh check → PYTHON=ok|版本|指令|執行檔；失敗（missing／broken）結束碼 1。
# 候選要能跑範本程式（todo.py、ask.py）才選；新建、升級、安裝都用同一套，選到的一定跑得動。
# bash python.sh run <Python 參數...> → 用同一套探測選出的 Python 執行。
# 最低 3.7：todo.py / ask.py 使用 datetime.date.fromisoformat。
# 新裝請用官方目前支援的穩定版，不是請使用者安裝過時的 3.7。
BUDDYOS_PYTHON_SKILL_DIR="${BASH_SOURCE[0]%/scripts/python.sh}"

buddyos_python_call() (
  unset PYLAUNCHER_ALLOW_INSTALL
  export PYTHON_MANAGER_AUTOMATIC_INSTALL=false PYTHON_MANAGER_CONFIRM=false
  export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
  "${BUDDYOS_PYTHON_CMD[@]}" "$@"
)

# 設好 BUDDYOS_PYTHON_CMD 再叫：能啟動、版本夠、標準函式庫在 → 設 BUDDYOS_PYTHON_INFO=版本|sys.executable。
buddyos_python_probe() {
  local result
  result="$(buddyos_python_call -c 'import sys
if sys.version_info < (3, 7):
    sys.exit(1)
import argparse, datetime, difflib, json, os, re, unicodedata
from pathlib import Path
assert datetime.date.fromisoformat("2026-01-02").isoformat() == "2026-01-02"
assert json.loads("{\"ok\":true}")["ok"] is True
assert isinstance(Path.cwd(), Path)
print("BUDDYOS_PYTHON_OK|%s|%s" % (".".join(map(str, sys.version_info[:3])), sys.executable))' </dev/null 2>/dev/null)" || return 1
  # Windows 的 Python 輸出到管線是 CRLF，$(...) 只去掉 \n；不去 \r 的話執行檔路徑尾巴帶 \r，cygpath 和執行都會失敗。
  result="${result%$'\r'}"
  case "$result" in BUDDYOS_PYTHON_OK\|*) BUDDYOS_PYTHON_INFO="${result#BUDDYOS_PYTHON_OK|}"; return 0 ;; esac
  return 1
}

# 每個候選都要「探測過 ＋ 跑得動範本程式（todo.py、ask.py）」才算數；跑不動就試下一個。
# 至少有一個能啟動、但範本程式跑不動 → BUDDYOS_PYTHON_BROKEN 記第一個（check 印 broken，不是 missing）。
# 碰過 WindowsApps 底下的 python／py 但最後沒選到 → BUDDYOS_PYTHON_STORE 記那個路徑（check 多印一句，讓使用者知道不用重裝）。
buddyos_python_detect() {
  local os candidate resolved exe
  os="$(uname -s 2>/dev/null)"
  local candidates=(python3 python py)
  case "$os" in MINGW*|MSYS*|CYGWIN*) candidates=(py python python3) ;; esac
  BUDDYOS_PYTHON_CMD=(); BUDDYOS_PYTHON_INFO=""; BUDDYOS_PYTHON_BROKEN=""; BUDDYOS_PYTHON_STORE=""
  for candidate in "${candidates[@]}"; do
    resolved="$(command -v "$candidate" 2>/dev/null)" || continue
    # macOS 的開發者工具殼不算 Python，避免純檢查叫出安裝視窗。
    if [ "$os" = Darwin ] && [ "$resolved" = /usr/bin/python3 ]; then
      xcode-select -p >/dev/null 2>&1 || continue
    fi
    # WindowsApps 底下的 python／python3 是商店捷徑（沒裝時會開商店）→ 跳過，不執行。
    # 同一層的 py 不跳過：照健檢裝的 Python Install Manager（商店版）py 捷徑就在這裡；照樣探測，
    # 範本程式跑不動時走下面「改用 sys.executable」那段（2026-11 Windows 回報：py 能探測、範本跑不動）。
    case "$resolved" in */WindowsApps/*|*\\WindowsApps\\*) [ -n "$BUDDYOS_PYTHON_STORE" ] || BUDDYOS_PYTHON_STORE="$resolved" ;; esac
    case "$resolved" in */WindowsApps/python|*/WindowsApps/python.exe|*/WindowsApps/python3|*/WindowsApps/python3.exe) continue ;; esac
    BUDDYOS_PYTHON_CMD=("$candidate")
    [ "$candidate" != py ] || BUDDYOS_PYTHON_CMD=(py -3)
    buddyos_python_probe || continue
    buddyos_python_check_programs && return 0
    [ -n "$BUDDYOS_PYTHON_BROKEN" ] || BUDDYOS_PYTHON_BROKEN="${BUDDYOS_PYTHON_CMD[*]}"
    # py 是啟動器：探測過了但範本程式跑不動，改用它找到的真實執行檔（sys.executable）再試一次。
    if [ "$candidate" = py ]; then
      exe="${BUDDYOS_PYTHON_INFO#*|}"
      if [ -n "$exe" ] && command -v cygpath >/dev/null 2>&1; then exe="$(cygpath -u "$exe" 2>/dev/null || printf '%s' "$exe")"; fi
      case "$exe" in ''|*/WindowsApps/*|*\\WindowsApps\\*) ;; *)
        BUDDYOS_PYTHON_CMD=("$exe")
        buddyos_python_probe && buddyos_python_check_programs && return 0 ;;
      esac
    fi
  done
  BUDDYOS_PYTHON_CMD=(); BUDDYOS_PYTHON_INFO=""
  return 1
}

buddyos_python_check_programs() {
  local base="$BUDDYOS_PYTHON_SKILL_DIR/../buddyos-create/files/000_Agent/scripts"
  # --help 在 argparse 階段結束，不讀寫真正助理資料；同時驗語法與啟動。
  buddyos_python_call "$base/todo/todo.py" --help </dev/null >/dev/null 2>&1 &&
    buddyos_python_call "$base/ask_god/ask.py" --help </dev/null >/dev/null 2>&1
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  action="${1:-check}"
  case "$action" in check|run) ;; *) printf '用法：bash python.sh check 或 run <Python 參數...>\n' >&2; exit 2 ;; esac
  if ! buddyos_python_detect; then
    if [ -n "$BUDDYOS_PYTHON_STORE" ]; then
      printf 'PYTHON_STORE=%s（找到 Microsoft Store 版的 Python 捷徑，但不能用來跑助理程式；不用重裝它，照健檢 Python 那項處理）\n' "$BUDDYOS_PYTHON_STORE" >&2
    fi
    if [ -n "$BUDDYOS_PYTHON_BROKEN" ]; then
      printf 'PYTHON=broken（%s 能啟動，但待辦／Ask_God 範本程式啟動失敗，其他候選也不行；健檢未通過）\n' "$BUDDYOS_PYTHON_BROKEN" >&2
      exit 1
    fi
    printf 'PYTHON=missing（需要可執行的 Python 3.7 以上與標準函式庫；請照健檢安裝後重開 Claude／Codex 再查）\n' >&2
    exit 1
  fi
  if [ "$action" = check ]; then
    printf 'PYTHON=ok|%s|%s\n' "${BUDDYOS_PYTHON_INFO%%|*}" "${BUDDYOS_PYTHON_CMD[*]}|${BUDDYOS_PYTHON_INFO#*|}"
  else
    shift
    buddyos_python_call "$@"
    exit $?
  fi
fi
