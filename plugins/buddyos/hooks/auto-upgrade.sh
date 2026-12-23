#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# auto-upgrade.sh：plugin 的 SessionStart hook，開場自動把「版本較舊的助理資料夾」升級到 plugin 的版本（版號相同但固定檔內容跟 plugin 不同的也升，見規則 8）。
#
# 規則：
#   1. 工作資料夾 = CLAUDE_PROJECT_DIR；沒有就用 stdin JSON 的 cwd；再沒有用 PWD。
#   2. 只有「有 000_Agent、且有身分牌 .buddyos.env（裡面有 TEMPLATE_VERSION）」才繼續；其他資料夾什麼都不做、不印、exit 0。
#   3. 資料夾版本 < plugin 版本（plugin 版本來自 $CLAUDE_PLUGIN_ROOT/.claude-plugin/plugin.json）才跑
#        bash "$CLAUDE_PLUGIN_ROOT/skills/buddyos-create/scripts/install.sh" upgrade "<資料夾>"
#      較新、版本讀不出來 → 不動；相同 → 看第 8 點（固定檔內容不同才升）。
#   4. 升級失敗不擋開場：一律 exit 0；失敗留一行訊息讓人看到。
#   5. 防併發：用系統暫存區的 lock 資料夾（mkdir 是原子的）；別場對話正在升級 → 安靜結束。lock 超過 10 分鐘視為殘留。
#   6. 輸出：SessionStart 的 JSON（additionalContext 給助理看、systemMessage 給使用者看）。沒升級就什麼都不印。
#      install.sh 印 CODEX_HOOK_CHANGED=1 才帶「Codex 要重新信任」那句（只有 .codex/hooks.json 換了才印：
#      Codex 的信任只算 hooks.json 的設定內容，hook 程式換了不用重新信任）；
#      印 MIGRATE_NOTE=…（基本規矩搬進 plugin、哪些使用者改過的檔沒動）就把那一行放進訊息。
#      印 RENAME_NOTE=…（skill 改名、使用者自己的檔還寫著舊名字）也放進訊息。
#      印 FOLLOWUP_NOTE=…（舊待辦要轉、記錄要補資料卡、working-style 有新版，要使用者打 /buddyos-upgrade）也放進訊息。
#   7. 測試版也照數字部分比——資料夾版本（TEMPLATE_VERSION）和 plugin 版本都先拿掉「-」後面的尾巴（例：測試包的 0.8.4-<尾巴> → 0.8.4）再比，
#      去尾巴後是空的、或還有數字和點以外的字（讀不出來）→ 不比、不升（older_than 回 1）。
#      0.7.1～0.8.3 測試版一律不自動升、要打 /buddyos-upgrade。失敗訊息請使用者打 /buddyos-upgrade。
#   8. 版號完全一樣（連「-」尾巴都一樣，例：同一個 0.9.32-dev 重新打包好幾次）→ 跑 install.sh diff（只讀）比固定檔內容，
#      印 NEEDS_UPGRADE=1 而且 RESULT: OK 才照第 3 點升級，訊息講「plugin 內容有更新（版號相同）」。比對失敗、印別的、
#      舊的 install.sh 沒有 diff → 照原本不升、不印。數字一樣但尾巴不同（資料夾 0.9.33-dev、plugin 0.9.33）不比、不升：
#      正式版和測試版同時開著時，兩邊會輪流把資料夾蓋成自己的內容。）。
# 不刪任何使用者檔案；只會 rmdir 自己建的空 lock 資料夾。
# Mac 內建 bash 3.2 能跑（不用關聯陣列、${var,,}）。

trap 'exit 0' EXIT

IN=""
[ -t 0 ] || IN="$(cat 2>/dev/null)"

# ---- 1. 找資料夾 ----
DIR="$CLAUDE_PROJECT_DIR"
if [ -z "$DIR" ] && [ -n "$IN" ]; then
  DIR="$(printf '%s' "$IN" | sed -n 's/.*"cwd"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
fi
[ -n "$DIR" ] || DIR="$PWD"
[ -d "$DIR" ] || exit 0

# ---- 2. 是不是助理資料夾 ----
ENVF="$DIR/.buddyos.env"
[ -d "$DIR/000_Agent" ] && [ -f "$ENVF" ] || exit 0
clean() { printf '%s' "$1" | LC_ALL=C tr -cd 'A-Za-z0-9._-'; }
OLDV="$(clean "$(LC_ALL=C grep -m1 '^TEMPLATE_VERSION=' "$ENVF" 2>/dev/null | sed 's/^TEMPLATE_VERSION=//')")"
[ -n "$OLDV" ] || exit 0

# ---- 3. plugin 版本，比較 ----
ROOT="$CLAUDE_PLUGIN_ROOT"
if [ -z "$ROOT" ]; then ROOT="$(cd "$(dirname "$0")/.." 2>/dev/null && pwd)"; fi
PJ="$ROOT/.claude-plugin/plugin.json"
INSTALL="$ROOT/skills/buddyos-create/scripts/install.sh"
[ -f "$PJ" ] && [ -f "$INSTALL" ] || exit 0
NEWV="$(clean "$(LC_ALL=C grep -m1 '"version"' "$PJ" 2>/dev/null | sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')")"
[ -n "$NEWV" ] || exit 0

# older_than A B：A 比 B 舊 → return 0。只認 數字.數字.數字…；其他（例如「未知」）→ 當作不比，return 1
older_than() {
  local a="$1" b="$2" x y
  case "$a$b" in *[!0-9.]*) return 1 ;; esac
  while [ -n "$a" ] || [ -n "$b" ]; do
    x="${a%%.*}"; y="${b%%.*}"
    [ "$a" = "$x" ] && a="" || a="${a#*.}"
    [ "$b" = "$y" ] && b="" || b="${b#*.}"
    x="${x:-0}"; y="${y:-0}"
    [ "$x" -lt "$y" ] 2>/dev/null && return 0
    [ "$x" -gt "$y" ] 2>/dev/null && return 1
  done
  return 1
}
# 兩邊都先拿掉「-」後面的尾巴，只比數字部分；拿掉後是空的 → 讀不出來，不動
OLDN="${OLDV%%-*}"; NEWN="${NEWV%%-*}"
[ -n "$OLDN" ] && [ -n "$NEWN" ] || exit 0
SAME=""
if ! older_than "$OLDN" "$NEWN"; then
  # （規則 8）：版號完全一樣才比固定檔內容；只認 NEEDS_UPGRADE=1 加 RESULT: OK，其他一律照原本不升
  [ "$OLDV" = "$NEWV" ] || exit 0
  DOUT="$(bash "$INSTALL" diff "$DIR" 2>/dev/null </dev/null)" || exit 0
  printf '%s\n' "$DOUT" | LC_ALL=C grep -q -x 'NEEDS_UPGRADE=1' || exit 0
  printf '%s\n' "$DOUT" | LC_ALL=C grep -q -x 'RESULT: OK' || exit 0
  SAME=1
fi
# 變數後面直接接中文時一律寫 ${名字}：有的語系下 bash 3.2 會把中文的第一個位元組當成變數名的一部分，變數就變空、中文被切壞（JSON 變成不合法的 UTF-8）
if [ -n "$SAME" ]; then FROMTO="${NEWV}（plugin 內容有更新，版號相同）"; else FROMTO="${OLDV} → ${NEWV}"; fi

# ---- 5. lock ----
TMP="${TMPDIR:-/tmp}"; TMP="${TMP%/}"
KEY="$(printf '%s' "$DIR" | cksum | cut -d' ' -f1)"
LOCK="$TMP/buddyos-autoupgrade-$(id -u 2>/dev/null)-$KEY.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  # 殘留的 lock（超過 10 分鐘沒動）→ 清掉重拿一次；否則別場正在升級，安靜結束
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +10 2>/dev/null)" ]; then
    rmdir "$LOCK" 2>/dev/null
    mkdir "$LOCK" 2>/dev/null || exit 0
  else
    exit 0
  fi
fi
trap 'rmdir "$LOCK" 2>/dev/null; exit 0' EXIT

# ---- 升級 ----
emit() {   # emit <給使用者看的訊息> <給助理看的訊息>
  printf '{"systemMessage": "%s", "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "%s"}}\n' "$1" "$2"
}
OUT="$(bash "$INSTALL" upgrade "$DIR" 2>&1 </dev/null)"; RC=$?
AFTER="$(clean "$(LC_ALL=C grep -m1 '^TEMPLATE_VERSION=' "$ENVF" 2>/dev/null | sed 's/^TEMPLATE_VERSION=//')")"

# Codex 的提醒只在 install.sh 回報 hook 有換（印 CODEX_HOOK_CHANGED=1）時才講
CODEX_NOTE=""
if printf '%s\n' "$OUT" | LC_ALL=C grep -q -x 'CODEX_HOOK_CHANGED=1'; then
  CODEX_NOTE="若你也用 Codex，請在助理資料夾開 Codex 打 /hooks，把列出來的每一支都按信任（升級換了 hook 設定，含新的寄出關卡；不信任就不會生效）。"
fi
# 基本規矩搬進 plugin 的那一行（install.sh 印 MIGRATE_NOTE=…），放進給使用者看的訊息；去掉引號、反斜線、控制字元
MIG="$(printf '%s\n' "$OUT" | LC_ALL=C sed -n 's/^MIGRATE_NOTE=//p' | head -n 1 | LC_ALL=C tr -d '"\\' | LC_ALL=C tr -d '\000-\037')"
# skill 改名的那一行（install.sh 印 RENAME_NOTE=…），同上處理
REN="$(printf '%s\n' "$OUT" | LC_ALL=C sed -n 's/^RENAME_NOTE=//p' | head -n 1 | LC_ALL=C tr -d '"\\' | LC_ALL=C tr -d '\000-\037')"
# 升級後要助理帶著做的事（install.sh 印 FOLLOWUP_NOTE=…：舊待辦要轉、記錄要補資料卡、working-style 有新版），同上處理
FUP="$(printf '%s\n' "$OUT" | LC_ALL=C sed -n 's/^FOLLOWUP_NOTE=//p' | head -n 1 | LC_ALL=C tr -d '"\\' | LC_ALL=C tr -d '\000-\037')"

if [ "$RC" -eq 0 ] && [ "$AFTER" = "$NEWV" ]; then
  EXTRA=""
  [ -n "$MIG" ] && EXTRA="$EXTRA$MIG"
  [ -n "$REN" ] && EXTRA="$EXTRA$REN"
  [ -n "$FUP" ] && EXTRA="$EXTRA$FUP"
  [ -n "$CODEX_NOTE" ] && EXTRA="$EXTRA$CODEX_NOTE"
  if [ -n "$EXTRA" ]; then
    ASK="請在回覆最前面用一句話告訴主人這件事，並轉述：$EXTRA"
  else
    ASK="請在回覆最前面用一句話告訴主人這件事。"
  fi
  emit "助理已自動升級 ${FROMTO}，下一場對話起用新規則。$EXTRA" \
       "（系統訊息）這個助理資料夾剛由 plugin 自動升級（${FROMTO}）；本場對話已載入的規則還是舊的，下一場對話起才會用新規則。$ASK"
else
  # 失敗：留一行訊息（install.sh 最後一行摘要的前 120 字，去掉引號與控制字元）
  LAST="$(printf '%s' "$OUT" | LC_ALL=C tr -d '"\\\r' | LC_ALL=C tr '\n\t' '  ' | tail -c 160)"
  emit "助理自動升級沒成功（${FROMTO}，結束碼 ${RC}），這場照舊使用；請稍後打 /buddyos-upgrade，或找維護者。$MIG" \
       "（系統訊息）助理自動升級失敗（${FROMTO}，結束碼 ${RC}）。請在回覆最前面用一句話告訴主人：自動升級沒成功，這場照舊使用，請稍後打 /buddyos-upgrade 或找維護者。細節尾段：$(printf '%s' "$LAST" | LC_ALL=C tr -cd 'A-Za-z0-9 ._:/=()-')"
fi
exit 0
