#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# claim-check.sh：plugin 的 Stop hook「回覆前檢查關卡」（接進 hooks.json，先只在測試版試）。
# 助理要結束這一輪回覆前跑一次，擋下來、請它改寫：
#   (b) 整則幾乎都是英文（扣掉程式碼、網址、路徑、指令後，中文字比例低於 0.3、字數 20 以上）→ 預設開。
#   (a) 狀態話：回覆講了狀態（修好了、已記到、找不到、不一致、是…造成的…），但從使用者最後一則訊息之後，
#       這一輪一次工具都沒用（含派 agent）→ 程式碼保留，預設關。離線測過誤擋太多（關鍵字版擋不到基準 9 筆、
#       誤擋 5/60；改叫小模型判斷誤擋 38～54/60），細節見 hooks/lib/claim_check.py 檔頭。
#   要開哪種由環境變數 CLAIM_CHECK_MODE 決定：english（預設）| claim | both。
# 放行：這輪已擋過一次（stop_hook_active=true，每輪最多擋一次）、子 agent（stdin 有 agent_id）、排程自己跑的對話。
# 擋法：stdout 印 {"decision":"block","reason":"..."}、exit 0（Claude Code Stop hook 的 JSON 擋法；reason 會交給助理照著改）。
# 判斷本體在 hooks/lib/claim_check.py（只用標準庫）。Python 用健檢同一套找法
#   （skills/buddyos-preflight/scripts/python.sh：python3 → python → py，Windows 是 py → python → python3；
#   排除 Windows Store 假 python、Mac 沒裝開發者工具時的 /usr/bin/python3 殼），找不到就放行。
#   不叫模型、不上網、不寫任何檔（除非設了 CLAIM_CHECK_DEBUG=<檔案路徑>）；任何錯誤都 exit 0、不擋
#   （hooks.json timeout 5 秒，python 自己 4 秒就收手）。
# Mac 內建 bash 3.2、Windows Git Bash 都能跑。

trap 'exit 0' EXIT
export LC_ALL=C

IN=""
[ -t 0 ] || IN="$(cat 2>/dev/null)"
[ -n "$IN" ] || exit 0

# 便宜的先擋掉：這輪已擋過一次、子 agent → 放行（細判斷在 python 再做一次）
if printf '%s' "$IN" | grep -q -E '"stop_hook_active"[[:space:]]*:[[:space:]]*true'; then exit 0; fi
if printf '%s' "$IN" | grep -q -E '"agent_id"[[:space:]]*:[[:space:]]*"[^"]'; then exit 0; fi

HOOKS_DIR="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
LIB="$HOOKS_DIR/lib/claim_check.py"
[ -f "$LIB" ] || exit 0
PY_SH="$HOOKS_DIR/../skills/buddyos-preflight/scripts/python.sh"
[ -f "$PY_SH" ] || exit 0
# shellcheck source=/dev/null
. "$PY_SH" 2>/dev/null || exit 0
buddyos_python_detect 2>/dev/null || exit 0

OUT="$(printf '%s' "$IN" | LC_ALL=en_US.UTF-8 buddyos_python_call -I "$LIB" 2>/dev/null)"
case "$OUT" in
  '{"decision": "block"'*) printf '%s\n' "$OUT" ;;
esac
exit 0
