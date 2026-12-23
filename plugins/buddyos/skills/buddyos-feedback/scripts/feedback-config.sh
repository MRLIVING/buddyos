#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# feedback-config.sh — 讀 plugin 的 pack/pack.json 裡跟回報有關的兩欄（給 send.sh、buddyos-incoming 的 report.sh 共用；用 . 載入，不單獨跑）
#
# 為什麼要有這支（Codex 總審）：以前兩支各自用「逐行 grep」讀 pack.json，合法的單行 JSON
#   {"misjudge_auto_report":false,"feedback_endpoint":""} 對不上行首比對，兩欄都被當成沒寫 → 照舊讀 endpoint.env 送出去；
#   反過來 feedback_endpoint 型別寫錯（數字、陣列）又被當成刻意停用，回報就默默停掉。現在用真正的 JSON 解析＋型別檢查，分清楚：
#     沒寫這一欄（missing）→ 跟以前一樣；明確停用（disabled）→ 不送、不算錯；設定壞掉（bad）→ 停止送出、明確報錯。
#
# 用法：. feedback-config.sh；fc_read <pack.json 路徑>；之後看這些變數：
#   FC_PACK   none（pack.json 不在：跟以前一樣）｜ok｜bad（讀不到、不是 UTF-8、不是合法 JSON、有重複的鍵、最外層不是物件、太大）
#             ｜unverified（沒有可用的 Python 解析 JSON → 設定無法驗證；呼叫的腳本要跟 bad 一樣停止送出）
#   FC_WHY    FC_PACK=bad 時的原因（白話，給 ✗ 那行用）；unverified 時是 no_parser
#   FC_EP     feedback_endpoint：missing（沒寫）｜disabled（空字串或 null）｜set（非空字串，值在 FC_EPV）｜bad（型別不對、有控制字元）
#   FC_EPV    FC_EP=set 時的值（相對 plugins/buddyos/ 的路徑；是不是相對路徑由呼叫的腳本檢查，跟以前一樣）
#   FC_AUTO   misjudge_auto_report：missing｜true｜false｜bad（不是 true／false）
#   FC_HOW    python（真正的 JSON 解析）｜hash（沒有 Python，整份檔的雜湊等於已知的 pack.json）｜none（無法驗證）
#
# 有 Python 就用 Python（略過的規則跟 buddyos-preflight 的 python.sh 一樣：Mac 沒裝開發者工具時不叫 /usr/bin/python3，
#   免得跳安裝視窗；Windows 商店捷徑不叫）：json 模組完整解析，重複的鍵算壞掉；鍵名有跳脫（反斜線 u005f 這類）也照 JSON 規則解碼。
# 沒有 Python 時（Codex 第三輪起）：不再用文字搜尋推斷欄位（以前 {broken} 會被當成有效只是缺欄位、跳脫的鍵名會被讀成沒寫，
#   有 endpoint.env 就照樣送出）。改成比對整份 pack.json 的 sha256（只把行尾 CRLF 換成 LF，Windows 換行不影響、其他位置的 CR 會讓雜湊對不上；shasum -a 256，
#   沒有就 sha256sum、openssl）：
#   - 等於下面寫死的 FC_KNOWN_SHA256（這個 repo 發出去的 pack.json 原樣）→ 當成那份設定，欄位值用下面寫死的 FC_KNOWN_*，
#     跟有 Python 時讀到的一樣（照 feedback_endpoint 找同一個 endpoint.env 送出，跟拆分前一樣）。
#   - 不一樣（這個版本的 pack.json、改過的、壞掉的）或算不出雜湊 → FC_PACK=unverified，send.sh、report.sh 停止送出
#     （結束碼 4、RESULT: NO_CONFIG）：看不懂設定就不送，判錯摘要、回報都停送（send.sh 也不存本機單，✗ 那行寫原因）。
#   會走到沒有 Python 的情況：Mac 沒裝開發者工具、也沒有自己裝的 Python（Homebrew、python.org…）；Windows 沒裝 Python。
#   改 pack/pack.json 時要同步改 FC_KNOWN_SHA256 和 FC_KNOWN_*（tests/company_pack 會檢查兩邊一致；這個版本的 pack.json
#   雜湊不同，沒 Python 時本來就該停送，所以這裡不用換值）。
# 測試用：BUDDYOS_FEEDBACK_NO_PYTHON=1 當成沒有 Python。
# 原則：Mac 內建 bash 3.2 能跑；不寫任何檔。

FC_SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 這個 repo 發出去的 pack/pack.json 原樣（行尾 CRLF 換成 LF 後）的 sha256，和那份檔裡這兩欄的值（沒有 Python 時用）
FC_KNOWN_SHA256=af722b7d5f6457b28edff2d6219fe4ccf3a297db52900cb5da3468e426ab341c
FC_KNOWN_EP="skills/buddyos-feedback/scripts/endpoint.env"
FC_KNOWN_AUTO=true

fc_call() (   # 用 FC_PY 跑（不讓 Windows 的 py 啟動器自動去裝 Python）
  unset PYLAUNCHER_ALLOW_INSTALL
  export PYTHON_MANAGER_AUTOMATIC_INSTALL=false PYTHON_MANAGER_CONFIRM=false PYTHONUTF8=1 PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1
  "${FC_PY[@]}" "$@"
)

fc_python() {   # 找可用的 Python 3；找到 → FC_PY 設好、return 0。略過的規則跟 buddyos-preflight 的 python.sh 一樣
  [ "${BUDDYOS_FEEDBACK_NO_PYTHON:-}" = 1 ] && return 1
  local os c resolved v
  os="$(uname -s 2>/dev/null)"
  local cands=(python3 python py)
  case "$os" in MINGW*|MSYS*|CYGWIN*) cands=(py python python3) ;; esac
  FC_PY=()
  for c in "${cands[@]}"; do
    resolved="$(command -v "$c" 2>/dev/null)" || continue
    # Mac 沒裝開發者工具時 /usr/bin/python3 只是殼，叫它會跳安裝視窗 → 不叫
    if [ "$os" = Darwin ] && [ "$resolved" = /usr/bin/python3 ]; then xcode-select -p >/dev/null 2>&1 || continue; fi
    # Windows 商店捷徑（沒裝時會開商店）→ 不叫
    case "$resolved" in */WindowsApps/python|*/WindowsApps/python.exe|*/WindowsApps/python3|*/WindowsApps/python3.exe) continue ;; esac
    FC_PY=("$c"); [ "$c" != py ] || FC_PY=(py -3)
    v="$(fc_call -c 'import sys, json; print("FC_OK" if sys.version_info >= (3, 5) else "")' </dev/null 2>/dev/null)"
    case "$v" in FC_OK*) return 0 ;; esac
  done
  FC_PY=()
  return 1
}

# 程式碼走 -c、pack.json 的內容走 stdin（Windows 的 Python 看不懂 Git Bash 的 /c/… 路徑，所以由 bash 開檔）
FC_PYSRC="$(cat <<'PY'
import json, sys
MAX = 65536

def emit(**kw):
    for k, v in kw.items():
        sys.stdout.write("%s=%s\n" % (k, v))

def pairs(ps):
    d = {}
    for k, v in ps:
        if k in d:
            raise KeyError(k)
        d[k] = v
    return d

try:
    raw = sys.stdin.buffer.read(MAX + 1)
except OSError:
    emit(FC_PACK="bad", FC_WHY="unreadable"); sys.exit(0)
if len(raw) > MAX:
    emit(FC_PACK="bad", FC_WHY="too_big"); sys.exit(0)
try:
    text = raw.decode("utf-8-sig")
except UnicodeDecodeError:
    emit(FC_PACK="bad", FC_WHY="not_utf8"); sys.exit(0)
try:
    data = json.loads(text, object_pairs_hook=pairs)
except KeyError:
    emit(FC_PACK="bad", FC_WHY="duplicate_key"); sys.exit(0)
except ValueError:
    emit(FC_PACK="bad", FC_WHY="invalid_json"); sys.exit(0)
if not isinstance(data, dict):
    emit(FC_PACK="bad", FC_WHY="not_object"); sys.exit(0)
emit(FC_PACK="ok")
if "feedback_endpoint" not in data:
    emit(FC_EP="missing")
else:
    v = data["feedback_endpoint"]
    if v is None or v == "":
        emit(FC_EP="disabled")
    elif isinstance(v, str) and not any(ord(c) < 32 or ord(c) == 127 for c in v):
        emit(FC_EP="set", FC_EPV=v)
    else:
        emit(FC_EP="bad")
if "misjudge_auto_report" not in data:
    emit(FC_AUTO="missing")
else:
    v = data["misjudge_auto_report"]
    emit(FC_AUTO=("true" if v else "false") if isinstance(v, bool) else "bad")
PY
)"

fc_read_python() {
  local out line
  out="$(fc_call -c "$FC_PYSRC" < "$1" 2>/dev/null)" || return 1
  out="${out//$'\r'/}"
  case "$out" in FC_PACK=*) ;; *) return 1 ;; esac
  while IFS= read -r line; do
    case "$line" in
      FC_PACK=*) FC_PACK="${line#FC_PACK=}" ;;
      FC_WHY=*) FC_WHY="${line#FC_WHY=}" ;;
      FC_EP=*) FC_EP="${line#FC_EP=}" ;;
      FC_EPV=*) FC_EPV="${line#FC_EPV=}" ;;
      FC_AUTO=*) FC_AUTO="${line#FC_AUTO=}" ;;
    esac
  done <<EOF
$out
EOF
  FC_HOW=python
  return 0
}

fc_sha256() {   # fc_sha256 <檔>：只把行尾的 CRLF 換成 LF（其他位置的 CR 保留）後算 sha256（小寫 64 字）；工具都沒有或算失敗 → 印空的
  local h="" cr=$'\r'
  # 不能用 tr -d 刪掉所有 CR（Codex 確認審查）：字串中間插一個 CR 讓 JSON 不合法，刪掉後雜湊還是對得上
  if command -v shasum >/dev/null 2>&1; then h="$(sed "s/${cr}\$//" "$1" 2>/dev/null | shasum -a 256 2>/dev/null)"
  elif command -v sha256sum >/dev/null 2>&1; then h="$(sed "s/${cr}\$//" "$1" 2>/dev/null | sha256sum 2>/dev/null)"
  elif command -v openssl >/dev/null 2>&1; then h="$(sed "s/${cr}\$//" "$1" 2>/dev/null | openssl dgst -sha256 2>/dev/null)"; h="${h##*= }"
  fi
  h="${h%% *}"
  case "$h" in [0-9a-f]*) [ ${#h} -eq 64 ] && echo "$h" ;; esac
}

fc_why_text() {   # FC_WHY → 白話
  case "$FC_WHY" in
    unreadable) echo "讀不到" ;;
    too_big) echo "檔案太大" ;;
    not_utf8) echo "不是 UTF-8" ;;
    duplicate_key) echo "同一個鍵寫了兩次" ;;
    not_object) echo "最外層不是 {…} 物件" ;;
    no_parser) echo "這台電腦沒有可用的 Python 讀 plugin 的 pack/pack.json" ;;
    *) echo "不是合法的 JSON" ;;
  esac
}

fc_read() {   # fc_read <pack.json 路徑>
  FC_PACK=none; FC_WHY=""; FC_EP=missing; FC_EPV=""; FC_AUTO=missing; FC_HOW=""
  [ -e "$1" ] || return 0
  if fc_python && fc_read_python "$1"; then return 0; fi
  # 沒有可用的 Python（或 Python 跑壞、讀不到檔）：不用文字搜尋猜欄位；整份檔跟已知的 pack.json 一模一樣才照它的值
  if [ -n "$FC_KNOWN_SHA256" ] && [ "$(fc_sha256 "$1")" = "$FC_KNOWN_SHA256" ]; then
    FC_PACK=ok; FC_WHY=""; FC_EP=set; FC_EPV="$FC_KNOWN_EP"; FC_AUTO="$FC_KNOWN_AUTO"; FC_HOW=hash
    return 0
  fi
  # 其他一律當「設定無法驗證」、停止送出（失敗即擋，Codex 第三輪）
  FC_PACK=unverified; FC_WHY=no_parser; FC_EP=missing; FC_EPV=""; FC_AUTO=missing; FC_HOW=none
  return 0
}
