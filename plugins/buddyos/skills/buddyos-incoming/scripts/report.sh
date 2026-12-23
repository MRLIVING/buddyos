#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# report.sh — buddyos-incoming 判錯摘要自動回報（不送原文）
#
# 用法：
#   bash report.sh send <管道> <訊息類型> <判成> <主人說> <判錯原因> <Claude|Codex> [--dry-run]
#     管道：Chat／信（之後 LINE）
#     訊息類型：私訊／群組點名／群組@全部／寄給主人／副本…（一句話，不放名字以外的個資）
#     判成：交辦／相關／無關
#     主人說：不是交辦／其實是交辦／刪掉了
#     判錯原因：一句話（200 字內）
#     --dry-run：只印要送的內容，不送
#
# 送到哪：跟 buddyos-feedback 同一個 Google Sheet 的同一個 Web App（讀 ../../buddyos-feedback/scripts/endpoint.env），
#   寫進「回報」分頁，步驟欄 buddyos-incoming、類型欄「判錯摘要」、影響欄「自動回報」。
#   不改 buddyos-feedback 的 send.sh（它照舊是「使用者說送出才送」）。
# 只送摘要：任何欄位看起來有 email、電話、網址、像密碼或代碼的字串 → 不送（RESULT: INPUT_ERROR）。
#
# 結束碼／最後一行：
#   0 RESULT: OK row=<列號>      送到了
#   0 RESULT: DRY_RUN            只印沒送
#   2 RESULT: INPUT_ERROR        參數不對或含個資，什麼都沒送
#   3 RESULT: FAIL <原因>        確定沒送到（可以下次再試）
#   3 RESULT: UNSURE <原因>      不確定有沒有送到（不要重送，以免重複）
#   4 RESULT: NO_CONFIG          找不到 endpoint.env，什麼都沒送
#   4 RESULT: NO_CONFIG          pack/pack.json 壞掉、或這兩欄型別不對（✗ 那行寫原因），什麼都沒送
#   4 RESULT: NO_CONFIG          pack/pack.json 在、但這台電腦沒有可用的 Python 解析它（設定無法驗證，刻意失敗即擋），什麼都沒送
#   0 RESULT: NO_CONFIG          這個版本沒開判錯自動回報（不算錯，什麼都沒送）：
#                                plugin 的 pack/pack.json 的 misjudge_auto_report 是 false，或 feedback_endpoint 是空字串／null（這個版本）
# 設定：送到哪照 pack/pack.json 的 feedback_endpoint（相對 plugins/buddyos/ 的路徑，例：
#   skills/buddyos-feedback/scripts/endpoint.env）；pack.json 不在、或沒寫這兩欄 → 跟以前一樣。
# 原則：Mac 內建 bash 3.2 能跑；不用 jq；讀 pack.json 要 Python（feedback-config.sh；沒有 Python 就不送）；
#   不寫任何檔（暫存檔放 TMPDIR）。

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CONF="$SCRIPT_DIR/../../buddyos-feedback/scripts/endpoint.env"
MAX_REASON=200

die_input() { echo "✗ $1"; echo "RESULT: INPUT_ERROR"; exit 2; }

json_str() {
  printf '%s' "$1" | LC_ALL=C tr -d '\000-\010\013\014\016-\037' | LC_ALL=C awk '
    BEGIN { ORS = "" }
    { gsub(/\\/, "\\\\"); gsub(/"/, "\\\""); gsub(/\t/, "\\t"); gsub(/\r/, "\\r");
      if (NR > 1) print "\\n"; print }'
}

# 有個資或原文痕跡就回 0（不送）
looks_private() {
  printf '%s' "$1" | grep -Eq '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' && return 0           # email
  printf '%s' "$1" | grep -Eq '(^|[^0-9])(09[0-9]{2}[- ]?[0-9]{3}[- ]?[0-9]{3}|0[2-8][- ]?[0-9]{6,8}|\+886)' && return 0  # 電話
  printf '%s' "$1" | grep -Eqi 'https?://' && return 0                                               # 網址
  printf '%s' "$1" | grep -Eq '[A-Z][0-9]{9}' && return 0                                            # 身分證字號
  printf '%s' "$1" | grep -Eq '[0-9]{4}[- ]?[0-9]{4}[- ]?[0-9]{4}[- ]?[0-9]{4}' && return 0         # 卡號
  return 1
}

# 身分牌（.buddyos.env）：從 $PWD 往上找，拿 OWNER_EMAIL 當回報人（跟 buddyos-feedback 一樣，只送到維護者的 Sheet）
reporter() {
  local d="$PWD" v=""
  while [ -n "$d" ]; do
    if [ -f "$d/.buddyos.env" ]; then
      v="$(grep -m1 '^OWNER_EMAIL=' "$d/.buddyos.env" 2>/dev/null | sed 's/^OWNER_EMAIL=//')"
      break
    fi
    [ "$d" = "/" ] && break
    d="$(dirname "$d")"
  done
  case "$v" in ''|my-agent@localhost) v="（沒記 email）" ;; esac
  printf '%s' "$v"
}

plugin_version() {
  local f v
  for f in "$SCRIPT_DIR/../../../.claude-plugin/plugin.json" "$SCRIPT_DIR/../../../.codex-plugin/plugin.json"; do
    [ -f "$f" ] || continue
    v="$(grep -m1 '"version"' "$f" 2>/dev/null | sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
    if [ -n "$v" ]; then echo "$v"; return; fi
  done
  echo "未知"
}

cmd="$1"; shift || true
[ "$cmd" = "send" ] || { echo "用法：bash report.sh send <管道> <訊息類型> <判成> <主人說> <判錯原因> <Claude|Codex> [--dry-run]"; echo "RESULT: INPUT_ERROR"; exit 2; }
[ $# -ge 6 ] || die_input "參數不夠：要 管道 訊息類型 判成 主人說 判錯原因 Claude|Codex"
CHANNEL="$1"; MSGTYPE="$2"; JUDGED="$3"; SAID="$4"; REASON="$5"; CLIENT="$6"; shift 6
DRY=0
[ "$1" = "--dry-run" ] && DRY=1

case "$JUDGED" in 交辦|相關|無關) ;; *) die_input "判成只能是 交辦／相關／無關：$JUDGED" ;; esac
[ -n "$CHANNEL" ] || die_input "管道是空的"
[ -n "$SAID" ] || die_input "主人說是空的"
[ -n "$REASON" ] || die_input "判錯原因是空的"
# 字數（UTF-8 字元）
n=$(printf '%s' "$REASON" | LC_ALL=en_US.UTF-8 wc -m | tr -d ' ')
[ "$n" -le $MAX_REASON ] || die_input "判錯原因太長（$n 字，上限 ${MAX_REASON}）：只寫一句原因，不貼原文"
for v in "$CHANNEL" "$MSGTYPE" "$SAID" "$REASON"; do
  if looks_private "$v"; then die_input "內容看起來有 email、電話、網址或號碼，不送：只送摘要，不送原文和個資"; fi
done

DESC="判錯摘要（buddyos-incoming 自動回報，不含原文）
管道：$CHANNEL
訊息類型：$MSGTYPE
判成：$JUDGED
主人說：$SAID
判錯原因：$REASON"
ENVLINE="工具: ${CLIENT:-未知}｜buddyos plugin $(plugin_version)"
REP="$(reporter)"

if [ $DRY -eq 1 ]; then
  echo "回報人: $REP"
  echo "步驟: buddyos-incoming｜類型: 判錯摘要｜影響: 自動回報"
  echo "$DESC"
  echo "環境: $ENVLINE"
  echo "RESULT: DRY_RUN"
  exit 0
fi

# pack.json：沒開自動回報、或沒設定回報的地方 → 不送、不算錯；有寫 feedback_endpoint 就照它找設定檔
#   讀法（Codex 總審起）：跟 send.sh 共用 buddyos-feedback/scripts/feedback-config.sh，真正解析 JSON（單行、多行都認得）並檢查型別。
#   pack.json 壞掉（不是合法 JSON、重複的鍵…）或這兩欄型別不對 → 什麼都不送，✗ 寫原因，RESULT: NO_CONFIG、結束碼 4
#   （misjudge.md：寫「沒送出（plugin 的回報設定不見了）」、不重試）。沒寫這兩欄 → 跟以前一樣送。
PACK_JSON="$SCRIPT_DIR/../../../pack/pack.json"
FC_LIB="$SCRIPT_DIR/../../buddyos-feedback/scripts/feedback-config.sh"
if [ -e "$PACK_JSON" ]; then
  if [ -f "$FC_LIB" ]; then
    # shellcheck disable=SC1090
    . "$FC_LIB"
  else
    echo "✗ 讀不了回報設定（buddyos-feedback 的 feedback-config.sh 不見了），可能是 plugin 沒裝好"; echo "RESULT: NO_CONFIG"; exit 4
  fi
  fc_read "$PACK_JSON"
  if [ "$FC_PACK" = bad ]; then
    echo "✗ plugin 的 pack/pack.json 壞掉了（$(fc_why_text)），為安全起見不送判錯摘要"; echo "RESULT: NO_CONFIG"; exit 4
  fi
  if [ "$FC_PACK" != ok ]; then   # unverified（沒有 Python 解析 JSON）或其他沒想到的值：一律當無法驗證、不送
    echo "✗ 沒辦法確認回報設定（$(fc_why_text)），為安全起見不送判錯摘要"; echo "RESULT: NO_CONFIG"; exit 4
  fi
  if [ "$FC_AUTO" = bad ]; then
    echo "✗ plugin 的 pack/pack.json 的 misjudge_auto_report 要是 true 或 false，為安全起見不送判錯摘要"; echo "RESULT: NO_CONFIG"; exit 4
  fi
  if [ "$FC_EP" = bad ]; then
    echo "✗ plugin 的 pack/pack.json 的 feedback_endpoint 要是字串（空字串或 null＝沒設定），為安全起見不送判錯摘要"; echo "RESULT: NO_CONFIG"; exit 4
  fi
  if [ "$FC_AUTO" = false ]; then
    echo "－ 這個版本沒開判錯自動回報，摘要只留在本機（plugin 的 pack/pack.json 的 misjudge_auto_report 是 false）"
    echo "RESULT: NO_CONFIG"; exit 0
  fi
  if [ "$FC_EP" = disabled ]; then
    echo "－ 這個版本沒有設定回報的地方，摘要只留在本機（plugin 的 pack/pack.json 的 feedback_endpoint 是空的）"
    echo "RESULT: NO_CONFIG"; exit 0
  fi
  if [ "$FC_EP" = set ]; then
    FE_VAL="$FC_EPV"
    case "$FE_VAL" in
      /*|*..*) echo "✗ pack/pack.json 的 feedback_endpoint 要是 plugin 裡的相對路徑"; echo "RESULT: NO_CONFIG"; exit 4 ;;
    esac
    CONF="$SCRIPT_DIR/../../../$FE_VAL"
  fi
fi

[ -f "$CONF" ] || { echo "✗ 找不到回報設定（buddyos-feedback 的 endpoint.env），可能是 plugin 沒裝好"; echo "RESULT: NO_CONFIG"; exit 4; }
BUDDYOS_FEEDBACK_URL=""; BUDDYOS_FEEDBACK_TOKEN=""
# shellcheck disable=SC1090
. "$CONF"
[ -n "$BUDDYOS_FEEDBACK_URL" ] && [ -n "$BUDDYOS_FEEDBACK_TOKEN" ] || { echo "RESULT: FAIL 回報設定是空的"; exit 3; }
command -v curl >/dev/null 2>&1 || { echo "RESULT: FAIL 這台電腦沒有 curl"; exit 3; }

PAYLOAD="$(mktemp "${TMPDIR:-/tmp}/buddyos-incoming-report.XXXXXX")" || { echo "RESULT: FAIL 建不了暫存檔"; exit 3; }
{
  printf '{"token":"%s",' "$(json_str "$BUDDYOS_FEEDBACK_TOKEN")"
  printf '"reporter":"%s",' "$(json_str "$REP")"
  printf '"step":"buddyos-incoming",'
  printf '"type":"判錯摘要",'
  printf '"impact":"自動回報",'
  printf '"description":"%s",' "$(json_str "$DESC")"
  printf '"env":"%s",' "$(json_str "$ENVLINE")"
  printf '"images":[]}'
} > "$PAYLOAD"

RESP="$(curl -sS -L --max-time 60 -H 'Content-Type: application/json' --data-binary "@$PAYLOAD" "$BUDDYOS_FEEDBACK_URL" 2>&1)"
CODE=$?
if [ $CODE -ne 0 ]; then echo "RESULT: FAIL 連線失敗（curl ${CODE}）"; exit 3; fi
if echo "$RESP" | grep -q '"ok":true'; then
  ROW="$(echo "$RESP" | sed -n 's/.*"row":\([0-9]*\).*/\1/p')"
  echo "✓ 送出：Sheet 第 $ROW 列"
  echo "RESULT: OK row=$ROW"
  exit 0
fi
if echo "$RESP" | head -c 1 | grep -q '{'; then
  echo "RESULT: FAIL 伺服器拒絕：$(echo "$RESP" | head -c 120)"
  exit 3
fi
echo "RESULT: UNSURE 伺服器回的不是 JSON"
exit 3
