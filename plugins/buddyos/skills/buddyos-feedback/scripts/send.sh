#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# send.sh — 把 buddyos 的回報單（建助理、助理任何功能、日常使用的問題或建議，和「求助」）送到 Google Sheet
#           （給 /buddyos-feedback skill 用）
#
# 用法：
#   bash send.sh env  <Claude|Codex>
#       印出自動帶的資料：回報人（身分牌的 OWNER_EMAIL，沒有就空白）、時間、OS、版本（裝的／plugin）。
#   bash send.sh steps
#       印出「卡在哪一步」的清單，一行一個「代號｜目前編號｜標題」：
#         先是建助理的步驟（讀 buddyos-create 的 references/index.md），
#         再來是 buddyos 各 skill（skills/ 底下有 SKILL.md 的資料夾，一行「<名稱>｜－｜skill <名稱>」），
#         最後一行「日常使用｜－｜日常使用（不屬於哪個 skill）」。
#       寫進 Sheet 的是代號（例如 tools、buddyos-meeting、日常使用），不帶編號（編號會因為新增 playbook 順延）。
#       index.md 讀不到時照樣印 skill 清單＋日常使用（原因印到 stderr）；兩邊都沒東西才只印「未知」。
#   bash send.sh set-email <email>
#       把使用者的 email 寫進身分牌的 OWNER_EMAIL（下次回報就不用再問）。
#   bash send.sh send <回報人> <步驟> <類型> <影響> <描述> <Claude|Codex> [圖片路徑 ...]
#       送出。圖片最多 5 張、每張 5MB 以內（png/jpg/jpeg/gif/webp/heic）。
#
# 設定：同資料夾的 endpoint.env（BUDDYOS_FEEDBACK_URL、BUDDYOS_FEEDBACK_TOKEN），進 git、跟著 plugin 一起發。
#       送到哪看 plugin 的 pack/pack.json 的 feedback_endpoint：
#         值是相對 plugins/buddyos/ 的設定檔路徑（例：skills/buddyos-feedback/scripts/endpoint.env）；
#         空字串或 null＝這個版本沒設定回報的地方→ 不連網，整張單存成本機檔（RESULT: SAVED，結束碼 3）；
#         pack.json 不在、或沒寫這一欄 → 跟以前一樣讀同資料夾的 endpoint.env。
# 身分牌：助理資料夾根目錄的 .buddyos.env（install.sh 寫的，KEY=value 一行一個）。從目前資料夾（$PWD）往上找；
#         一律用 grep 讀，不 source。不呼叫 git（Mac 沒裝開發者工具時，叫 git 會跳安裝視窗）。
# 結束碼：0 送成功（最後一行 RESULT: OK row=<列號>）
#         2 輸入有問題（圖片不存在、太大、太多、參數不夠），什麼都沒送
#         3 送不出去，整張單已存成本機 markdown（最後一行 RESULT: SAVED <路徑>）
#         3 也用在「不確定有沒有送到」：伺服器回的不是 JSON（例如 Google 的 HTML 錯誤頁），
#           Sheet 可能已經寫進去了（最後一行 RESULT: UNSURE <路徑>）；這時不要重送，以免重複
#         4 找不到 endpoint.env（plugin 沒裝好），什麼都沒送（最後一行 RESULT: NO_CONFIG）
#         4 也用在 pack/pack.json 壞掉、或 feedback_endpoint 型別不對（✗ 那行寫原因），什麼都沒送、也不存本機單
#         4 也用在 pack/pack.json 在、但這台電腦沒有可用的 Python 解析它（設定無法驗證，刻意失敗即擋），什麼都沒送、也不存本機單
# 原則：Mac 內建 bash 3.2 能跑；不用 jq；讀 pack.json 要 Python（feedback-config.sh；沒有 Python 就不送）；不刪任何檔（暫存檔放 TMPDIR，系統會清）。
#       變數後面直接接全形字要寫 ${var}（bash 3.2 在 UTF-8 語系下，"$var）" 會把全形字的第一個 byte 當成變數名吃掉）。

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PACK_JSON="$SKILL_DIR/../../pack/pack.json"
MAX_IMAGES=5
MAX_BYTES=$((5 * 1024 * 1024))

die_input() { echo "✗ $1"; echo "RESULT: INPUT_ERROR"; exit 2; }

now_local() { date '+%Y-%m-%d %H:%M:%S %z'; }

os_name() {
  if command -v sw_vers >/dev/null 2>&1; then
    echo "macOS $(sw_vers -productVersion 2>/dev/null)"
  else
    uname -sr 2>/dev/null || echo "未知"
  fi
}

ENV_NAME=".buddyos.env"

# 從 $PWD 往上找身分牌；找到印完整路徑，找不到什麼都不印
find_env() {
  local d="$PWD"
  while [ -n "$d" ]; do
    if [ -f "$d/$ENV_NAME" ]; then printf '%s' "$d/$ENV_NAME"; return 0; fi
    [ "$d" = "/" ] && break
    d="$(dirname "$d")"
  done
  return 1
}

# 身分牌某一行的值
env_get() { grep -m1 "^$2=" "$1" 2>/dev/null | sed "s/^$2=//"; }

# plugin 目前的版本：.claude-plugin/plugin.json → .codex-plugin/plugin.json（不用 jq／python）
plugin_version() {
  local f v
  for f in "$SKILL_DIR/../../.claude-plugin/plugin.json" "$SKILL_DIR/../../.codex-plugin/plugin.json"; do
    [ -f "$f" ] || continue
    v="$(grep -m1 '"version"' "$f" 2>/dev/null | sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
    if [ -n "$v" ]; then echo "$v"; return; fi
  done
  echo "未知"
}

# 版本：裝的（身分牌 TEMPLATE_VERSION）／plugin（plugin.json version）
agent_version() {
  local f v=""
  f="$(find_env)"
  [ -n "$f" ] && v="$(env_get "$f" TEMPLATE_VERSION)"
  echo "裝的 ${v:-未知}／plugin $(plugin_version)"
}

# 回報人：身分牌的 OWNER_EMAIL；沒有就空白。my-agent@localhost（存檔點用的假身分）一律當空白。
reporter_guess() {
  local f v=""
  f="$(find_env)"
  [ -n "$f" ] && v="$(env_get "$f" OWNER_EMAIL)"
  case "$v" in my-agent@localhost) v="" ;; esac
  echo "$v"
}

# 建助理的步驟：讀 index.md 的 okf:auto-index 區塊，一行一個「代號｜目前編號｜標題」
#   代號 = 檔名去掉編號與 .md（05-tools.md → tools；safe-delete.md → safe-delete）；沒編號的編號欄寫「－」。
#   標題取 index 那行 [ ] 裡的字，去掉開頭的編號、「：」後面的副標。
#   讀不到就什麼都不印到 stdout（原因印到 stderr）。
create_steps() {
  local idx="$SKILL_DIR/../buddyos-create/references/index.md"
  if [ ! -f "$idx" ]; then
    echo "（原因：讀不到步驟清單 ${idx}）" >&2
    return 0
  fi
  local out
  out="$(awk '
    /<!-- okf:auto-index -->/ { on = 1; next }
    /<!-- \/okf:auto-index -->/ { on = 0; next }
    on && /^- \[/ {
      line = $0
      t = line; sub(/^- \[/, "", t); sub(/\]\(.*/, "", t)
      f = line; sub(/^[^(]*\(/, "", f); sub(/\).*/, "", f); sub(/^\//, "", f)
      if (f == "AGENTS.md" || f !~ /\.md$/) next
      base = f; sub(/\.md$/, "", base)
      num = "－"; code = base
      if (base ~ /^[0-9][0-9]-/) { num = substr(base, 1, 2); code = substr(base, 4) }
      sub(/^[0-9][0-9] /, "", t); i = index(t, "："); if (i > 1) t = substr(t, 1, i - 1)
      print code "｜" num "｜" t
    }' "$idx")"
  if [ -z "$out" ]; then
    echo "（原因：$idx 裡找不到 okf:auto-index 清單）" >&2
    return 0
  fi
  echo "$out"
}

# buddyos 各 skill：skills/ 底下有 SKILL.md 的資料夾，一行「<名稱>｜－｜skill <名稱>」（照名稱排序，LC_ALL=C 讓順序固定）
#   先排名稱再組字，免得「｜」參與比較讓 buddyos 排到 buddyos-* 後面
skill_steps() {
  local d
  for d in "$SKILL_DIR"/../*/; do
    [ -f "$d/SKILL.md" ] || continue
    basename "$d"
  done | LC_ALL=C sort | while IFS= read -r name; do
    # 用 printf 帶參數：bash 3.2 在 UTF-8 語系下，"$name｜" 這種變數後面直接接全形字會把字吃壞
    printf '%s｜－｜skill %s\n' "$name" "$name"
  done
}

# 「卡在哪一步」清單：建助理的步驟 → 各 skill → 日常使用；兩邊都沒東西才只印「未知」
steps_list() {
  local a b
  a="$(create_steps)"
  b="$(skill_steps)"
  if [ -z "$a" ] && [ -z "$b" ]; then
    echo "未知"
    return 0
  fi
  [ -n "$a" ] && echo "$a"
  [ -n "$b" ] && echo "$b"
  echo "日常使用｜－｜日常使用（不屬於哪個 skill）"
}

# 把 email 寫進身分牌的 OWNER_EMAIL（先寫暫存檔再改名蓋上；沒有這行就補在最後）
set_email() {
  local email="$1" f tmp
  case "$email" in
    ''|*' '*|*'|'*) echo "✗ email 格式不對：$email"; echo "RESULT: INPUT_ERROR"; exit 2 ;;
    *@*.*) ;;
    *) echo "✗ email 格式不對：$email"; echo "RESULT: INPUT_ERROR"; exit 2 ;;
  esac
  f="$(find_env)"
  if [ -z "$f" ]; then
    echo "－ 找不到身分牌（${ENV_NAME}），可能不是在助理資料夾裡；這次照常回報，email 沒有存"
    echo "RESULT: NO_ENV"
    exit 0
  fi
  tmp="$f.new"
  awk -v e="$email" '
    /^OWNER_EMAIL=/ { print "OWNER_EMAIL=" e; done = 1; next }
    { print }
    END { if (!done) print "OWNER_EMAIL=" e }' "$f" > "$tmp" && mv "$tmp" "$f" \
    || { echo "✗ 身分牌寫不進去：$f"; echo "RESULT: FAIL"; exit 3; }
  echo "✓ 記下了，下次回報不用再問 email（${f}）"
  echo "RESULT: OK"
  exit 0
}

env_line() { echo "OS: $(os_name)｜工具: ${1:-未知}｜buddyos: $(agent_version)"; }

# JSON 字串跳脫（含換行、tab、引號、反斜線；其他控制字元直接拿掉）
json_str() {
  printf '%s' "$1" | LC_ALL=C tr -d '\000-\010\013\014\016-\037' | LC_ALL=C awk '
    BEGIN { ORS = "" }
    { gsub(/\\/, "\\\\"); gsub(/"/, "\\\""); gsub(/\t/, "\\t"); gsub(/\r/, "\\r");
      if (NR > 1) print "\\n"; print }'
}

mime_of() {
  local ext
  ext="$(echo "${1##*.}" | tr 'A-Z' 'a-z')"
  case "$ext" in
    png) echo image/png ;;
    jpg|jpeg) echo image/jpeg ;;
    gif) echo image/gif ;;
    webp) echo image/webp ;;
    heic) echo image/heic ;;
    *) echo "" ;;
  esac
}

save_local() {
  # $1 原因；$2 給 UNSURE 表示「可能已經寫進 Sheet」；其餘用全域變數
  local unsure="$2"
  local dir="$HOME/buddyos-回報"   # 存在本機的回報單放這裡
  mkdir -p "$dir" || { echo "✗ 連本機都存不了：$dir"; echo "RESULT: FAIL"; exit 3; }
  local out="$dir/回報-$(date '+%Y%m%d-%H%M%S').md"
  {
    if [ "$unsure" = "UNSURE" ]; then
      echo "# buddyos 回報（不確定有沒有送到，請維護者先查 Sheet 再補）"
    elif [ "$unsure" = "LOCAL" ]; then
      echo "# buddyos 回報（這個版本沒有設定回報的地方，請自己交給維護者，例如貼到放 plugin 的 repo 的 issue）"
    else
      echo "# buddyos 回報（沒送出，請手動貼到 Sheet）"
    fi
    echo
    echo "- 原因：$1"
    echo "- 時間：$STAMP"
    echo "- 回報人：$REPORTER"
    echo "- 步驟：$STEP"
    echo "- 類型：$TYPE"
    echo "- 影響：$IMPACT"
    echo "- 環境：$ENVLINE"
    echo
    echo "## 描述"
    echo
    echo "$DESC"
    echo
    echo "## 圖片（本機路徑，請手動上傳）"
    echo
    if [ ${#IMAGES[@]} -eq 0 ]; then echo "（沒有）"; else for i in "${IMAGES[@]}"; do echo "- $i"; done; fi
  } > "$out"
  if [ "$unsure" = "UNSURE" ]; then
    echo "✗ 不確定有沒有送到（$1），可能已經寫進 Sheet；請不要重送。整張單存在：$out"
    echo "RESULT: UNSURE $out"
  elif [ "$unsure" = "LOCAL" ]; then
    echo "－ 沒有送出去（$1），整張單存在：$out"
    echo "RESULT: SAVED $out"
  else
    echo "✗ 送不出去（$1），整張單存在：$out"
    echo "RESULT: SAVED $out"
  fi
  exit 3
}

cmd="$1"; shift || true
case "$cmd" in
  env)
    echo "回報人: $(reporter_guess)"
    echo "時間: $(now_local)"
    echo "環境: $(env_line "$1")"
    exit 0
    ;;
  steps)
    steps_list
    exit 0
    ;;
  set-email)
    set_email "$1"
    ;;
  send) ;;
  *) echo "用法：bash send.sh env <Claude|Codex> ｜ bash send.sh steps ｜ bash send.sh set-email <email> ｜ bash send.sh send <回報人> <步驟> <類型> <影響> <描述> <Claude|Codex> [圖片...]"; exit 2 ;;
esac

[ $# -ge 6 ] || die_input "參數不夠：要 回報人 步驟 類型 影響 描述 Claude|Codex"
REPORTER="$1"; STEP="$2"; TYPE="$3"; IMPACT="$4"; DESC="$5"; CLIENT="$6"; shift 6
IMAGES=()
for p in "$@"; do IMAGES+=("$p"); done
STAMP="$(now_local)"
ENVLINE="$(env_line "$CLIENT")"

[ -n "$REPORTER" ] || die_input "回報人是空的"
[ ${#IMAGES[@]} -le $MAX_IMAGES ] || die_input "圖片最多 $MAX_IMAGES 張，現在有 ${#IMAGES[@]} 張"
for img in "${IMAGES[@]}"; do
  [ -f "$img" ] || die_input "找不到圖片：$img"
  [ -n "$(mime_of "$img")" ] || die_input "不是支援的圖片格式（png/jpg/gif/webp/heic）：$img"
  size=$(wc -c < "$img" | tr -d ' ')
  [ "$size" -le $MAX_BYTES ] || die_input "圖片超過 5MB：${img}（$size bytes）"
done

CONF="$SCRIPT_DIR/endpoint.env"
# pack.json 的 feedback_endpoint：有寫這一欄才照它；空字串或 null → 沒設定，存本機
# 讀法（Codex 總審起）：用同資料夾的 feedback-config.sh 真正解析 JSON（單行、多行都認得）並檢查型別；
#   pack.json 壞掉或 feedback_endpoint 型別不對 → 不送、不存本機單，✗ 寫原因，RESULT: NO_CONFIG、結束碼 4。
if [ -e "$PACK_JSON" ]; then
  if [ -f "$SCRIPT_DIR/feedback-config.sh" ]; then
    # shellcheck disable=SC1090
    . "$SCRIPT_DIR/feedback-config.sh"
  else
    echo "✗ 讀不了回報設定（feedback-config.sh 不見了），可能是 buddyos plugin 沒裝好，請找維護者"; echo "RESULT: NO_CONFIG"; exit 4
  fi
  fc_read "$PACK_JSON"
  if [ "$FC_PACK" = bad ]; then
    echo "✗ plugin 的 pack/pack.json 壞掉了（$(fc_why_text)），為安全起見不送，請找維護者"; echo "RESULT: NO_CONFIG"; exit 4
  fi
  if [ "$FC_PACK" != ok ]; then   # unverified（沒有 Python 解析 JSON）或其他沒想到的值：一律當無法驗證、不送
    echo "✗ 沒辦法確認回報設定（$(fc_why_text)），為安全起見不送，請找維護者"; echo "RESULT: NO_CONFIG"; exit 4
  fi
  if [ "$FC_EP" = bad ]; then
    echo "✗ plugin 的 pack/pack.json 的 feedback_endpoint 要是字串（空字串或 null＝沒設定），為安全起見不送，請找維護者"; echo "RESULT: NO_CONFIG"; exit 4
  fi
  if [ "$FC_EP" = disabled ]; then
    save_local "這個版本沒有設定回報的地方（plugin 的 pack/pack.json 的 feedback_endpoint 是空的）" LOCAL
  fi
  if [ "$FC_EP" = set ]; then
    FE_VAL="$FC_EPV"
    case "$FE_VAL" in
      /*|*..*) echo "✗ pack/pack.json 的 feedback_endpoint 要是 plugin 裡的相對路徑：$FE_VAL"; echo "RESULT: NO_CONFIG"; exit 4 ;;
    esac
    CONF="$SKILL_DIR/../../$FE_VAL"
  fi
fi
if [ ! -f "$CONF" ]; then
  # 沒有設定檔：endpoint.env 跟著 plugin 一起發（進 git），不見了就是 plugin 沒裝好；什麼都不送、也不存本機單
  echo "✗ 找不到回報的設定檔（endpoint.env），可能是 buddyos plugin 沒裝好，請找維護者"
  echo "RESULT: NO_CONFIG"
  exit 4
fi
BUDDYOS_FEEDBACK_URL=""; BUDDYOS_FEEDBACK_TOKEN=""
# shellcheck disable=SC1090
. "$CONF"
[ -n "$BUDDYOS_FEEDBACK_URL" ] || save_local "還沒設定送出網址（endpoint.env 的 BUDDYOS_FEEDBACK_URL 是空的）"
[ -n "$BUDDYOS_FEEDBACK_TOKEN" ] || save_local "還沒設定 token（endpoint.env 的 BUDDYOS_FEEDBACK_TOKEN 是空的）"
command -v curl >/dev/null 2>&1 || save_local "這台電腦沒有 curl"

PAYLOAD="$(mktemp "${TMPDIR:-/tmp}/buddyos-feedback.XXXXXX")" || save_local "建不了暫存檔"
{
  printf '{"token":"%s",' "$(json_str "$BUDDYOS_FEEDBACK_TOKEN")"
  printf '"reporter":"%s",' "$(json_str "$REPORTER")"
  printf '"step":"%s",' "$(json_str "$STEP")"
  printf '"type":"%s",' "$(json_str "$TYPE")"
  printf '"impact":"%s",' "$(json_str "$IMPACT")"
  printf '"description":"%s",' "$(json_str "$DESC")"
  printf '"env":"%s",' "$(json_str "$ENVLINE")"
  printf '"images":['
  first=1
  for img in "${IMAGES[@]}"; do
    [ $first -eq 1 ] || printf ','
    first=0
    printf '{"name":"%s","mimeType":"%s","data":"' "$(json_str "$(basename "$img")")" "$(mime_of "$img")"
    base64 < "$img" | tr -d '\n\r'
    printf '"}'
  done
  printf ']}'
} > "$PAYLOAD"

# Apps Script 回 302 轉址；curl -L 會把 POST 轉成 GET 去拿結果，這是 Apps Script 要的行為
RESP="$(curl -sS -L --max-time 180 -H 'Content-Type: application/json' --data-binary "@$PAYLOAD" "$BUDDYOS_FEEDBACK_URL" 2>&1)"
CODE=$?
if [ $CODE -ne 0 ]; then save_local "連線失敗（curl ${CODE}）：$(echo "$RESP" | head -c 200)"; fi
if echo "$RESP" | grep -q '"ok":true'; then
  ROW="$(echo "$RESP" | sed -n 's/.*"row":\([0-9]*\).*/\1/p')"
  echo "✓ 送出成功：Sheet 第 $ROW 列"
  echo "RESULT: OK row=$ROW"
  exit 0
fi
# 回的是 JSON 但 ok 不是 true：Code.gs 在寫入前就擋下了（token、圖片），確定沒寫進去
if echo "$RESP" | head -c 1 | grep -q '{'; then
  save_local "伺服器拒絕：$(echo "$RESP" | head -c 200)"
fi
# 回的不是 JSON（例如 Google 的 HTML 錯誤頁）：實測過一次寫入成功但回 HTML，所以只能說「不確定」
save_local "伺服器回的不是 JSON：$(echo "$RESP" | tr -d '\n' | head -c 200)" UNSURE
