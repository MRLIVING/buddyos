#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# outbound-gate.sh：助理資料夾的寄出關卡（PreToolUse）。
# 防讀到外部信裡藏的指令（prompt injection）叫助理把資料寄出去、轉寄、分享、建轉寄規則。判斷在同資料夾的 outbound_gate.py，
#   規則寫在那支的開頭註解（排程一律擋〔白名單 Chat、建草稿〔外部收件人拿掉；改既有草稿一律擋、改建內部新草稿〕、寄給全是組織網域的信例外〕、白名單 Chat 和建草稿
#   在場也直接放行、其他在場跳確認框、直接寄給外部網域擋、每次命中寫稽核紀錄）。
# 這支只負責：找一個能用的 Python、把 stdin 原樣交給 outbound_gate.py、檢查它的輸出。
# 誰呼叫：.claude/settings.json 的 PreToolUse，matcher 只收連接器工具名尾巴是寄出類動作的（send_message、reply、forward、
#   create_draft、update_draft、share_file、create_event、update_event、respond_to_event、create_filter…）。
#   這支跑不起來（檔案不在、bash 錯）→ 設定檔裡的指令 exit 2，Claude 當成擋下。
# fail-closed：找不到 Python、outbound_gate.py 不在、它結束碼不是 0（含被時間上限結束）、輸出不是單一一行合法的決定 JSON
#   （用同一個 Python 完整解析：沒有重複鍵、欄位剛好那三個、決定是 ask／deny；allow 也算出錯，只有「草稿拿掉外部收件人」
#   那種長相的 allow 例外，見下面 CHECK 上方的說明）→ 印 deny JSON（一律擋）。
#   它一定要印恰好一行（0.9.32 複查後；尾端多一個空行也擋）：沒有輸出（空白）→ 擋。它印「不擋」標記 {"buddyosOutboundGate": "pass"}（整行完全相同）
#   → 放行（不是寄出類，或白名單、沒有受邀人的行程），這支不印東西，照 Claude 原本的權限設定走（不印 allow，不多開權限）。
#   這支本身卡住、被 Claude 的 hook 逾時取消 → settings.json 這條設了 "onFailure": "block"（Claude Code ），當成擋下。
#   這支自己另有總時限 20 秒（2026-11-23 Codex 複查後，見下面 LIMIT）：時間到一律擋，不靠 Claude／Codex 的逾時處理。
# Python 怎麼找：跟 buddyos-preflight 的 python.sh 同一套順序的精簡版：Mac／Linux 先 python3 → python → py；Windows（Git Bash）先 py → python → python3。
#   跳過 Windows 商店捷徑（WindowsApps 底下的 python／python3，沒裝時會開商店）、Mac 沒裝開發者工具時的 /usr/bin/python3（一叫就跳安裝視窗）。
#   每個候選先試跑一行確認版本 ≥ 3.7 才用。
# 共通：Mac 內建 /bin/bash 3.2 與 Windows Git Bash 都能跑；不用 bash 4 才有的東西。
# 最後一行是結尾標記（跟 safety-gate.sh 一樣，確認檔案完整）。不要刪、不要在它後面加東西。
#
# Codex 模式（第一個參數 codex；.codex/hooks.json 的 PreToolUse 這樣叫）：
#   outbound_gate.py 一樣帶 codex 參數跑，它只會印 deny 或「不擋」標記（Codex 不支援 ask，見那支開頭的「Codex 模式」）。
#   擋：stdout 不印東西，理由寫 stderr、exit 2（Codex 0.166.0 實測：exit 2＋stderr 會擋下工具，permission_mode 是 bypassPermissions 也擋）。
#   放行：不印任何東西、exit 0。驗證跟 Claude 版一樣嚴，另外 ask 也算出錯（Codex 回 ask 會被當成 hook 失敗、工具照樣執行）。
#   fail-closed：找不到 Python、outbound_gate.py 不在、結束碼不是 0、沒輸出、壞輸出、時間到 → exit 2。

MODE="$1"   # codex 或空（Claude）
R_ERR='寄出關卡程式出錯，先擋下，請找維護者。（不要換其他工具或寫法繞過）'
deny_err() {
  if [ "$MODE" = codex ]; then
    printf '%s\n' "$R_ERR" >&2
    exit 2
  fi
  printf '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "%s"}}\n' "$R_ERR"
  exit 0
}

# 整支的總時限（2026-11-23 Codex 複查後）：找 Python、跑 outbound_gate.py、驗輸出這幾步加起來不能超過 LIMIT 秒
#   （比 settings.json／.codex/hooks.json 設的 30 秒短；Codex 的 hook 逾時不一定當成擋下，所以自己先擋）。
#   做法（bash 3.2 也能跑）：這支先把自己丟到背景再跑一次（BUDDYOS_OG_INNER=1，輸出寫進暫存資料夾），前景每 0.1 秒看一次，
#   時間到 → 結束背景那支（和它的子程式）、一律擋（Claude 印 deny、Codex exit 2）。背景那支結束碼不是 0（Codex 另外收 2）→ 擋。
#   暫存資料夾建不起來 → 擋。BUDDYOS_OG_TIME_LIMIT 只能調得更短（1–19 秒，給測試用）。
LIMIT=20
case "${BUDDYOS_OG_TIME_LIMIT:-}" in [1-9]|1[0-9]) LIMIT=$BUDDYOS_OG_TIME_LIMIT ;; esac
if [ "${BUDDYOS_OG_INNER:-}" != 1 ]; then
  T="$(mktemp -d "${TMPDIR:-/tmp}/buddyos-og.XXXXXX" 2>/dev/null)" || deny_err
  [ -n "$T" ] && [ -d "$T" ] || deny_err
  trap 'rm -rf "$T"' EXIT
  exec 3<&0
  BUDDYOS_OG_INNER=1 "${BASH:-bash}" "$0" "$@" <&3 >"$T/out" 2>"$T/err" &
  OG_PID=$!
  exec 3<&-
  while kill -0 "$OG_PID" 2>/dev/null; do
    if [ "$SECONDS" -ge "$LIMIT" ]; then
      command -v pkill >/dev/null 2>&1 && pkill -KILL -P "$OG_PID" 2>/dev/null
      kill -KILL "$OG_PID" 2>/dev/null
      deny_err
    fi
    sleep 0.1 2>/dev/null || sleep 1
  done
  wait "$OG_PID"; OG_RC=$?
  case "$OG_RC" in
    0) ;;
    2) [ "$MODE" = codex ] || deny_err ;;
    *) deny_err ;;
  esac
  cat "$T/out" || deny_err
  [ "$MODE" = codex ] && cat "$T/err" >&2
  exit "$OG_RC"
fi

# 叫 Python 時不讓 Windows 的 py 啟動器自己去裝 Python（跟 python.sh 的 buddyos_python_call 一樣）
run_py() (
  unset PYLAUNCHER_ALLOW_INSTALL
  export PYTHON_MANAGER_AUTOMATIC_INSTALL=false PYTHON_MANAGER_CONFIRM=false PYTHONUTF8=1 PYTHONIOENCODING=utf-8
  "$@"
)
NL=$'\n'

DIR="${0%/*}"; [ "$DIR" = "$0" ] && DIR=.
PY_FILE="$DIR/outbound_gate.py"
[ -f "$PY_FILE" ] && [ -r "$PY_FILE" ] || deny_err

IN="$(cat 2>/dev/null)"
[ -n "$IN" ] || deny_err

OS="$(uname -s 2>/dev/null)"
case "$OS" in
  MINGW*|MSYS*|CYGWIN*) CANDS="py python python3" ;;
  *) CANDS="python3 python py" ;;
esac
PY=()
for c in $CANDS; do
  r="$(command -v "$c" 2>/dev/null)" || continue
  case "$r" in */WindowsApps/python|*/WindowsApps/python.exe|*/WindowsApps/python3|*/WindowsApps/python3.exe) continue ;; esac
  if [ "$OS" = Darwin ] && [ "$r" = /usr/bin/python3 ]; then xcode-select -p >/dev/null 2>&1 || continue; fi
  if [ "$c" = py ]; then try=(py -3); else try=("$c"); fi
  if run_py "${try[@]}" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 7) else 1)' </dev/null >/dev/null 2>&1; then
    PY=("${try[@]}"); break
  fi
done
[ ${#PY[@]} -gt 0 ] || deny_err

# 原始輸出整段保留（後面接一個 RC= 收尾，command substitution 只會吃掉 RC 值後面的換行，不會吃掉輸出本身尾端的換行），
#   才能嚴格檢查「恰好一行」：結尾剛好一個換行（Windows 可以是 \r\n），前面不能再有換行、\r，也不能是空的。
if [ "$MODE" = codex ]; then PY_ARGS=(codex); else PY_ARGS=(); fi
RAW="$(printf '%s' "$IN" | run_py "${PY[@]}" "$PY_FILE" ${PY_ARGS[@]+"${PY_ARGS[@]}"} 2>/dev/null; printf 'RC=%s' "$?")"
RC="${RAW##*RC=}"; OUT="${RAW%RC=*}"
[ "$RC" = 0 ] || deny_err
case "$OUT" in *"$NL") OUT="${OUT%$NL}" ;; *) deny_err ;; esac   # 一定要以一個換行結尾（空白、沒換行 → 擋）
OUT="${OUT%$'\r'}"
[ -n "$OUT" ] || deny_err                                   # 一定要有輸出：空白＝outbound_gate.py 半路壞掉 → 擋
case "$OUT" in *"$NL"*|*$'\r'*) deny_err ;; esac            # 多一行（含尾端多的空行）→ 擋
[ "$OUT" = '{"buddyosOutboundGate": "pass"}' ] && exit 0      # 「不擋」標記：不印東西，照 Claude 原本的權限設定走
# 輸出要完整驗過才交給 Claude（同一個 Python，-I 不讀目前資料夾和環境變數裡的模組）：
#   單一一行、整行是一個合法 JSON 物件、沒有重複的鍵、只有 hookSpecificOutput 一個鍵，裡面剛好是
#   hookEventName＝PreToolUse、permissionDecision 是 ask／deny、permissionDecisionReason 是字串。不合 → deny。
#   allow 也擋（第三輪複查）：outbound_gate.py 只會印 ask／deny 或「不擋」標記，allow 會跳過 Claude 的權限設定，出現就是出錯。
#   唯一例外（2026-12-08 草稿拿掉外部收件人）：Claude 版的 allow 只准長這樣才收：多 updatedInput（物件）和 additionalContext（字串）
#   兩個鍵、原本的工具是建草稿（工具名尾巴 create_draft；改草稿一律擋、不改寫）、updatedInput 跟原本的參數比：不能多出鍵，
#   to／cc／bcc 以外的鍵一個都不能少、值完全一樣，to／cc／bcc 至少有一個真的變了。原本的 hook 輸入接在決定那行後面一起餵進去比對。
#   Codex 的 allow 一律擋（Codex 不支援改參數）。
CHECK='import json,sys
def nodup(p):
    d={}
    for k,v in p:
        if k in d: raise ValueError("dup")
        d[k]=v
    return d
s=sys.stdin.buffer.read().decode("utf-8")
line,_,rest=s.partition("\n")
o=json.loads(line,object_pairs_hook=nodup)
h=o["hookSpecificOutput"] if isinstance(o,dict) and set(o)=={"hookSpecificOutput"} else None
codex=len(sys.argv)>1 and sys.argv[1]=="codex"
base={"hookEventName","permissionDecision","permissionDecisionReason"}
ok=isinstance(h,dict) and h.get("hookEventName")=="PreToolUse" and isinstance(h.get("permissionDecisionReason"),str)
if ok and h.get("permissionDecision") in (("deny",) if codex else ("ask","deny")):
    ok=set(h)==base
elif ok and h.get("permissionDecision")=="allow" and not codex:
    ok=set(h)==base|{"updatedInput","additionalContext"} and isinstance(h["updatedInput"],dict) and isinstance(h["additionalContext"],str)
    if ok:
        i=json.loads(rest,object_pairs_hook=nodup)
        t=i.get("tool_name") if isinstance(i,dict) else None
        ti=i.get("tool_input") if isinstance(i,dict) else None
        u=h["updatedInput"]
        R=("to","cc","bcc")
        ok=isinstance(t,str) and t.rsplit("__",1)[-1]=="create_draft" and isinstance(ti,dict) and set(u)<=set(ti) and all(k in u and u[k]==ti[k] for k in ti if k not in R) and any(k not in u or u[k]!=ti[k] for k in R if k in ti)
else:
    ok=False
if ok and codex:
    b=h["permissionDecisionReason"].strip().encode("utf-8","replace")
    m=int(sys.argv[2])
    if len(b)>m:
        e=u"…".encode("utf-8")
        b=b[:m-len(e)].decode("utf-8","ignore").encode("utf-8")+e
    sys.stdout.buffer.write(b)
sys.exit(0 if ok else 3)'
# Codex 擋下理由的長度上限（位元組，2026-11-23 Codex 複查後）：在 UTF-8 字元邊界截斷、超過加「…」，不留半個字。
#   Codex 0.166／0.171 的 hook 程式本身不截（stderr 整段 from_utf8_lossy 再去頭尾空白），但實測顯示給模型的訊息
#   在 code mode（exec）那段被切壞過，所以理由寫成「最重要的一句在最前面」（outbound_gate.py 的 R_CODEX），整段再壓在這個上限內。
#   用 stderr＋exit 2（不用 stdout 的 deny JSON）：兩種在 Codex 裡變成同一個擋下理由、顯示一樣；exit 2 是不會因 JSON 格式不合而放行的那條。
CODEX_REASON_MAX=1000
if [ "$MODE" = codex ]; then
  # Codex：只收 deny（ask 也擋），把理由寫 stderr、exit 2；stdout 不印東西
  REASON="$(printf '%s' "$OUT" | run_py "${PY[@]}" -I -c "$CHECK" codex "$CODEX_REASON_MAX" 2>/dev/null)" || deny_err
  [ -n "$REASON" ] || deny_err
  printf '%s\n' "$REASON" >&2
  exit 2
fi
printf '%s\n%s' "$OUT" "$IN" | run_py "${PY[@]}" -I -c "$CHECK" >/dev/null 2>&1 || deny_err
printf '%s\n' "$OUT"
exit 0
# buddyos outbound-gate: end of file
