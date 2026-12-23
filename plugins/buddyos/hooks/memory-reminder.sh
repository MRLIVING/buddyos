#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# memory-reminder.sh：plugin 的 UserPromptSubmit hook。
# 使用者在「助理資料夾以外」的地方開對話時，每則訊息帶一句記憶提醒：要記的東西寫進助理資料夾（家），不寫內建記憶。
#
# 規則：
#   1. 不是使用者打的字（系統提醒、背景任務回報、其他 agent／session 傳來的訊息、排程自己跑的、子 agent）→ 不做。
#      判斷照抄助理資料夾 agent-hook.sh 的 prompt 分支（0.6.3 版 :243-272；舊版安全關卡還在同一支時是 :1437-1466）。
#   2. 工作資料夾 = stdin JSON 的 cwd → CLAUDE_PROJECT_DIR → PWD。
#   3. 工作資料夾在某個助理資料夾裡（往上找到 000_Agent＋.buddyos.env）→ 不做：那裡的 agent-hook.sh 已經在提醒，不重複。
#   4. 找家（hooks/lib/find-home.sh 的 ②③：plugin 設定 assistant_dir → ~/.buddyos/home）；找不到 → 不做。
#      第 3 點就是 find-home.sh 的 ①（往上找），所以這裡跟 buddyos_find_home 同一個順序（find-home.sh 也改成先往上找）。
#   5. 一律提醒「寫進助理資料夾 <家>，照 buddyos-remember」（專案有沒有 .pa-work/ 都一樣；寫進 .pa-work/ 是個人規則，不是基本規矩）。
# 不讀對話紀錄（transcript）；不寫任何檔；任何錯誤都 exit 0、不擋使用者送出（hooks.json timeout 5 秒）。
# Mac 內建 bash 3.2 能跑。

trap 'exit 0' EXIT
export LC_ALL=C

IN=""
[ -t 0 ] || IN="$(cat 2>/dev/null)"
[ -n "$IN" ] || exit 0

# ---- 1. 不是使用者打的字 → 不做 ----
case "$IN" in
  *'<task-notification'*|*'<agent-message'*|*'<teammate-message'*|*'<cross-session-message'*) exit 0 ;;
esac
# 子 agent（stdin 帶非空的 agent_id）
if printf '%s' "$IN" | grep -q -E '"agent_id"[[:space:]]*:[[:space:]]*"[^"]'; then exit 0; fi
# prompt 開頭（去掉前面的空白和跳脫過的 \n \t \r）是系統塞進來的 → 不做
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

# ---- 2. 工作資料夾 ----
json_str() {   # json_str <鍵>：印出 stdin JSON 裡第一個 "鍵": "字串" 的值（\\ → \、\/ → /、\" → "）
  printf '%s' "$IN" | tr '\n' ' ' \
    | sed -n -E "s/^.*\"$1\"[[:space:]]*:[[:space:]]*\"(([^\"\\\\]|\\\\.)*)\".*\$/\\1/p" \
    | head -n 1 | sed -e 's#\\/#/#g' -e 's#\\"#"#g' -e 's#\\\\#\\#g'
}
CWD="$(json_str cwd)"
[ -n "$CWD" ] && [ -d "$CWD" ] || CWD="$CLAUDE_PROJECT_DIR"
[ -n "$CWD" ] && [ -d "$CWD" ] || CWD="$PWD"
[ -d "$CWD" ] || exit 0

# ---- 3、4. 在助理資料夾裡就不做；找家 ----
LIB="$(cd "$(dirname "$0")" 2>/dev/null && pwd)/lib/find-home.sh"
[ -f "$LIB" ] || exit 0
. "$LIB" || exit 0
buddyos_home_above "$CWD" >/dev/null 2>&1 && exit 0
HOMEDIR="$(buddyos_home_config 2>/dev/null || buddyos_home_card 2>/dev/null)"
[ -n "$HOMEDIR" ] || exit 0

# ---- 5. 提醒寫進家 ----
jesc() { printf '%s' "$1" | tr -d '\000-\037' | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }
H="$(jesc "$HOMEDIR")"
KINDS='糾正或肯定你的做法、待辦、他腦袋裡的知識、東西在哪、參考素材、人和分工或同事的叫法、查證或比較出的結論（沒拍板的標待決）'
MSG="（記憶提醒）這則若有${KINDS}，當下照 buddyos-remember skill 記，寫進助理資料夾 ${H}（不寫這個專案資料夾、不寫內建記憶）；閒聊不記。"
printf '{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "%s"}}\n' "$MSG"
exit 0
