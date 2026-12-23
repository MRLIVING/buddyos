#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# backup.sh：把助理資料夾推到使用者自己 GitHub 上的私有 repo（取代 0.5.45 的 `git -C <位置> push origin HEAD`）。
# 0.5.50（Codex 第二輪審查）：AI 直接 git push 一律被自動關卡擋下（只擋推助理資料夾），這支是推助理資料夾唯一的推法；它在 Bash 工具裡只是
#   「bash 000_Agent/scripts/backup.sh」這一條指令，裡面自己跑的 git push 不是工具呼叫，不經過 hook／權限清單。
#
# 用法（一律在助理資料夾裡、照這四種固定寫法跑；.claude/settings.json 只允許這四種，別的寫法會跳權限確認）：
#   bash 000_Agent/scripts/backup.sh          推：下面的檢查全過才推（每小時日誌排程、主人說「幫我備份」時用）
#   bash 000_Agent/scripts/backup.sh check    只檢查：存檔點的整個歷史有沒有密碼金鑰檔名、.gitignore 三行在不在；不連網、不需要 origin（接備份前用）
#   bash 000_Agent/scripts/backup.sh status   看備份狀態：上次推成功的存檔點與時間、還有幾個存檔點沒推；不連網
#   bash 000_Agent/scripts/backup.sh init     記下要備份到哪個 repo：000_Agent/.backup-repo 還不存在、origin 已經接好時，
#                                             從 origin 的網址取出 <帳號>/<名稱> 寫進去（只寫這一次；已經有就拒絕，不覆寫）；不連網
# 結束碼：0 推好了／本來就是最新／check 通過／status／init 記好了；1 沒推、check 沒過或 init 拒絕（原因印在輸出；推的模式也追加一句到今天的日誌）；
#         2 沒接備份（沒有 .git、沒有 origin：安靜結束，不寫日誌）；3 用法不對
#
# 推之前一定要全部通過（任何一項不過 → 不推，寫一句原因）：
#   1. 只有一份在跑：鎖是資料夾 .git/buddyos-backup.lockdir（mkdir 建得起來才繼續，原子操作；裡面 owner 記行程號與開始時間）。
#      建不起來：那個行程還活著、而且不到 15 分鐘 → 這次跳過；否則當陳舊鎖接手。鎖或 owner 被換成連結 → 不推。
#   2. 要推去的 repo = 接備份時記下的那個：000_Agent/.backup-repo 第一行（格式 <帳號>/<repo 名稱>；這個檔是連結 → 不推）。
#      remote.origin.url、remote.origin.pushurl（git config --get-all）和 git remote get-url --all／--push --all
#      （這兩個會把 insteadOf／pushInsteadOf 換算出來）每一個網址都要是 github.com 上的這個 repo
#      （https://github.com/<帳號>/<名稱>[.git]、git@github.com:<帳號>/<名稱>[.git]、ssh://git@github.com/<帳號>/<名稱>[.git]，不分大小寫）。
#      測試用：.backup-repo 也可以寫本機 bare repo 的絕對路徑（/ 開頭、要是已存在的資料夾），網址要完全等於它（推到本機，不出網）。
#      remote.origin.mirror、remote.origin.push、remote.origin.receivepack 有設任何值 → 不推。
#      推之前（掃完內容之後）再算一次全部網址，要跟第一次一模一樣而且照樣通過，才推。
#   3. 不受外部設定影響：一開始就清掉所有 GIT_*、GCM_* 環境變數（含 GIT_CONFIG_COUNT／KEY／VALUE、GIT_CONFIG_PARAMETERS、
#      GIT_CONFIG_GLOBAL、GIT_DIR…），git 一律用這支程式自己寫死的參數呼叫，不收任何外部參數。
#   4. 沒有密碼金鑰檔：一開始記下要推的那個存檔點（SHA），掃它的「整個歷史」（不看 refs/remotes/origin/<分支>：那個 ref 在本機，
#      可以被改成指向 HEAD，讓增量掃描什麼都不看）：每個 commit 動過的檔名（git log -m --no-renames --name-only）、
#      所有物件的路徑（git rev-list --objects），加上目前已追蹤的檔（git ls-files），任何一個檔名符合 secret_name
#      （.env*、*.pem、*.key、*.p12、*.pfx、*.keystore、*.jks、*.ppk、id_rsa*、id_dsa*、id_ecdsa*、id_ed25519*、credentials*.json、
#      client_secret*.json、.netrc、_netrc、.git-credentials；不分大小寫；git 加了引號的檔名先去掉頭尾引號再看）→ 不推。
#      只看檔名，不看內容；個資沒有自動檢查。
#   5. .gitignore 有 .env*、*.pem、*.key 這三行（各自獨立一行）。
#   6. 在一個分支上（不是 detached HEAD）。
# 推法固定：git -c remote.origin.mirror=false -c remote.origin.receivepack=git-receive-pack push --porcelain --no-verify --no-signed
#   --no-follow-tags --recurse-submodules=no origin <第 4 點記下的 SHA>:refs/heads/<目前分支>
#   （不 force、沒有 + 號；推的正是掃過的那個 SHA，掃完之後 HEAD 再動也不影響；--no-verify 不跑 pre-push hook）。
#   推到 origin 而不是直接推到網址：git push <網址> 一樣會套 insteadOf／pushInsteadOf（-c 拿不掉，只能加值），而且不會更新
#   refs/remotes/origin/<分支>，「已是最新」與 status 會失準；所以改成推之前再比對一次 origin 換算後的所有網址（第 2 點），
#   -c 再把 mirror、receivepack 這兩個單值設定蓋成安全值（命令列的 -c 比設定檔優先）；pushurl 是多值、-c 蓋不掉，靠第 2 點比對。
# 非互動：GIT_TERMINAL_PROMPT=0、GCM_INTERACTIVE=never、GIT_SSH_COMMAND 帶 BatchMode=yes／ConnectTimeout=20、SSH_ASKPASS_REQUIRE=never；
#   整個 push 有逾時（預設 120 秒；BUDDYOS_BACKUP_TIMEOUT 可設 5～600，測試用）。macOS 沒有 timeout 指令，用背景行程＋看門狗（純 bash）：
#   逾時先送 TERM 給整個行程群組，3 秒後送 KILL；逾時的時候主程式會等看門狗把 KILL 送完才往下走（不會先把看門狗收掉）。
# 暫存檔：每次推用 mktemp -d 建一個專屬暫存資料夾，放 push 的輸出、逾時記號、狀態檔的新版；結束時只清這個資料夾裡這三個固定檔名
#   和資料夾本身（不碰別的檔）。狀態檔是連結 → 不寫。
# 推成功的判斷：push 結束碼 0，而且 --porcelain 那一行是成功的（* 新分支、空白 快轉、= 本來就一樣）指向 refs/heads/<分支>；
#   再比對 refs/remotes/origin/<分支> 等於這次推的 commit（有這個 ref 才比）。成功 → 寫狀態檔 .git/buddyos-backup-state
#   （last_ok_sha、last_ok_time、last_ok_branch；放在 .git 裡，不會被存檔點收進去、不會每小時多一個變更）。
#   上次推成功的 commit 跟 refs/remotes/origin/<分支> 都等於 HEAD → 已是最新，這次不連網。
# 沒推的原因寫進「000_Agent/memory/daily/<今天>.md」最後一行「- HH:MM （自動備份沒推：<原因>）」；同一天同一個原因只寫一次。
#   原因是固定的白話句子，不抄 git 的錯誤訊息（裡面可能有網址、帳號）。
# 限制（防呆，不是防一個存心改檔的 AI）：這支程式、.backup-repo、hook、.claude/settings.json 有權限清單擋 Edit／Write、
#   Codex 的 apply_patch 也擋，但擋不住用終端機指令硬改；防的是「不小心推錯地方、推出機密檔、排程卡住」。
# 共通：Mac 內建 /bin/bash 3.2 與 Windows Git Bash 都能跑（不用 bash 4 的寫法）；除了上面自己的暫存資料夾與鎖，不刪任何檔。

# ---- 先清掉會改變 git 行為的外部環境變數 ----
for _v in $(compgen -e); do
  case "$_v" in GIT_*|GCM_*) unset "$_v" ;; esac
done
unset _v SSH_ASKPASS
export GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never SSH_ASKPASS_REQUIRE=never
export GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=20'
export LC_ALL=C

USAGE="用法：bash 000_Agent/scripts/backup.sh [check|status|init]"
MODE="${1:-push}"
[ $# -le 1 ] || { echo "$USAGE"; exit 3; }
case "$MODE" in push|check|status|init) ;; *) echo "$USAGE"; exit 3 ;; esac

PA="$(cd "$(dirname "$0")/../.." 2>/dev/null && pwd)"
[ -n "$PA" ] && [ -d "$PA/000_Agent" ] || { echo "找不到助理資料夾（這支程式要放在 <助理資料夾>/000_Agent/scripts/）"; exit 3; }
GD="$PA/.git"
[ -d "$GD" ] || { echo "沒有存檔點（.git），沒接備份"; exit 2; }
STATE="$GD/buddyos-backup-state"
LOCKD="$GD/buddyos-backup.lockdir"
BREPO="$PA/000_Agent/.backup-repo"
TMPD=""; HAVE_LOCK=""

TO="${BUDDYOS_BACKUP_TIMEOUT:-120}"
case "$TO" in ''|*[!0-9]*) TO=120 ;; esac
[ "$TO" -ge 5 ] && [ "$TO" -le 600 ] || TO=120

# ---- 找 git（跟 install.sh 的 find_git 一樣：Mac 先找 Homebrew 的；/usr/bin/git 要先確認裝了開發者工具，免得跳安裝視窗）----
G=""
if [ "$(uname -s 2>/dev/null)" = "Darwin" ]; then
  for c in /opt/homebrew/bin/git /usr/local/bin/git; do [ -x "$c" ] && { G="$c"; break; }; done
  if [ -z "$G" ]; then
    G="$(command -v git 2>/dev/null)"
    if [ "$G" = "/usr/bin/git" ]; then XD="$(xcode-select -p 2>/dev/null)" && [ -n "$XD" ] && [ -d "$XD" ] || G=""; fi
  fi
else
  G="$(command -v git 2>/dev/null)"
fi
[ -n "$G" ] || { echo "這台電腦沒有可用的 git，沒接備份"; exit 2; }

g() { "$G" -C "$PA" -c core.quotepath=false "$@" </dev/null; }

now_parts() { local a; a="$(date '+%Y-%m-%d %H:%M %Y-%m-%dT%H:%M:%S%z')"; DAY="${a%% *}"; a="${a#* }"; HM="${a%% *}"; ISO="${a#* }"; }
now_parts

# ---- 結束時清自己的暫存資料夾（只清這三個固定檔名）、放掉鎖 ----
cleanup() {
  if [ -n "$TMPD" ] && [ -d "$TMPD" ] && [ ! -L "$TMPD" ]; then
    rm -f -- "$TMPD/out" "$TMPD/timeout" "$TMPD/state.new" 2>/dev/null
    rmdir -- "$TMPD" 2>/dev/null
  fi
  if [ -n "$HAVE_LOCK" ] && [ -d "$LOCKD" ] && [ ! -L "$LOCKD" ]; then
    [ -L "$LOCKD/owner" ] || rm -f -- "$LOCKD/owner" 2>/dev/null
    rmdir -- "$LOCKD" 2>/dev/null
  fi
}
trap cleanup EXIT

# ---- 狀態檔（key=value，一行一個；不 source，用 grep 讀；是連結就當沒有、也不寫）----
st_get() { [ -f "$STATE" ] && [ ! -L "$STATE" ] && grep -m1 "^$1=" "$STATE" 2>/dev/null | cut -d= -f2-; }
st_write() {   # st_write key=value ...：把這幾個鍵換成新值，其他鍵保留；新版先寫在自己的暫存資料夾，再換上去
  local k line out="" kv
  [ -n "$TMPD" ] && [ -d "$TMPD" ] || return 0
  [ -L "$STATE" ] && return 0
  if [ -f "$STATE" ]; then
    while IFS= read -r line; do
      k="${line%%=*}"
      for kv in "$@"; do [ "$k" = "${kv%%=*}" ] && continue 2; done
      out="$out$line
"
    done < "$STATE"
  fi
  for kv in "$@"; do out="$out$kv
"; done
  printf '%s' "$out" > "$TMPD/state.new" 2>/dev/null && mv -f "$TMPD/state.new" "$STATE" 2>/dev/null
}

# ---- 沒推：印一句、寫進今天的日誌（同一天同一個原因只寫一次）、記狀態、exit 1 ----
fail_out() {
  local why="$1" LOG="$PA/000_Agent/memory/daily/$DAY.md"
  echo "沒推：$why"
  if [ "$MODE" = push ]; then
    if [ "$(st_get last_fail_day)" != "$DAY" ] || [ "$(st_get last_fail_reason)" != "$why" ]; then
      if [ -d "$PA/000_Agent/memory/daily" ] && [ ! -L "$LOG" ]; then
        [ -f "$LOG" ] || printf '# %s 日誌\n\n' "$DAY" > "$LOG" 2>/dev/null
        printf -- '- %s （自動備份沒推：%s）\n' "$HM" "$why" >> "$LOG" 2>/dev/null
      fi
    fi
    st_write "last_try_time=$ISO" "last_result=fail" "last_fail_day=$DAY" "last_fail_reason=$why"
  fi
  exit 1
}

# ---- 檔名像密碼金鑰（參數已轉小寫的 basename）----
secret_name() {
  case "$1" in
    .env*|*.pem|*.key|*.p12|*.pfx|*.keystore|*.jks|*.ppk|id_rsa*|id_dsa*|id_ecdsa*|id_ed25519*|credentials*.json|client_secret*.json|.netrc|_netrc|.git-credentials) return 0 ;;
  esac
  return 1
}

# ---- 分支與要推的 SHA：一次記下，之後掃描、推送都用這一個 ----
BR=""; HEADSHA=""
find_branch() {
  BR="$(g symbolic-ref -q --short HEAD 2>/dev/null)"
  [ -n "$BR" ] || return 1
  case "$BR" in *[!A-Za-z0-9._/-]*|-*|*..*) BR=""; return 1 ;; esac
  HEADSHA="$(g rev-parse -q --verify 'HEAD^{commit}' 2>/dev/null)"
  case "$HEADSHA" in ''|*[!0-9a-f]*) HEADSHA=""; return 1 ;; esac
  return 0
}

# 檢查要推的東西：.gitignore 三行、機密檔名（HEADSHA 的整個歷史）。過了 return 0；沒過 → WHY 放原因、return 1
WHY=""
check_content() {
  local gi="$PA/.gitignore" l n=0 hits="" ex="" f b
  for l in '.env*' '*.pem' '*.key'; do
    grep -q -x -F -- "$l" "$gi" 2>/dev/null || { WHY="存檔點的排除清單（.gitignore）少了密碼金鑰那幾行，請找維護者"; return 1; }
  done
  # HEADSHA 整個歷史的 commit 動過的檔名＋所有物件的路徑＋目前追蹤的檔，全部轉小寫後一行一個看 basename
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    case "$f" in '"'*'"') f="${f#\"}"; f="${f%\"}" ;; esac      # git 幫特殊字元（換行、引號、反斜線）檔名加的引號
    b="${f##*/}"
    if secret_name "$b"; then
      n=$((n+1))
      case "
$hits" in *"
$f
"*) ;; *) hits="$hits$f
"; [ -z "$ex" ] && ex="$b" ;; esac
    fi
  done <<EOF
$( { g log -m --no-renames --name-only --format= "$HEADSHA" -- 2>/dev/null
     g rev-list --objects "$HEADSHA" -- 2>/dev/null | sed -n 's/^[0-9a-f]\{40,64\} //p'
     g ls-files 2>/dev/null; } | tr 'A-Z' 'a-z' )
EOF
  if [ "$n" -gt 0 ]; then
    WHY="要推的存檔點裡有像密碼金鑰的檔（例：${ex}），為了安全不推，請找維護者"
    return 1
  fi
  return 0
}

# ---- 網址比對 ----
EXP=""; EXPL=""
read_expected() {
  local f="$BREPO" line
  [ -f "$f" ] && [ ! -L "$f" ] || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"; line="${line#"${line%%[![:space:]]*}"}"; line="${line%"${line##*[![:space:]]}"}"
    case "$line" in ''|'#'*) continue ;; esac
    EXP="$line"; break
  done < "$f"
  if [[ $EXP =~ ^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$ ]]; then
    EXP="${EXP%.git}"; EXPL="$(printf '%s' "$EXP" | tr 'A-Z' 'a-z')"; return 0
  fi
  case "$EXP" in /*) [ -d "$EXP" ] && { EXPL=""; return 0; } ;; esac
  EXP=""; return 1
}
REPO_ID=""
repo_id() {   # repo_id <網址>：github.com 上的 repo → REPO_ID=<帳號>/<名稱>（保留原本大小寫、去掉 .git）；本機已存在資料夾的絕對路徑 → 原樣
  local u="$1" l p
  REPO_ID=""
  [ -n "$u" ] || return 1
  l="$(printf '%s' "$u" | tr 'A-Z' 'a-z')"
  for p in "https://github.com/" "git@github.com:" "ssh://git@github.com/"; do
    case "$l" in
      "$p"*)
        REPO_ID="${u:${#p}}"; REPO_ID="${REPO_ID%.git}"; REPO_ID="${REPO_ID%.GIT}"
        [[ $REPO_ID =~ ^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$ ]] && return 0
        REPO_ID=""; return 1 ;;
    esac
  done
  case "$u" in /*) [ -d "$u" ] && { REPO_ID="$u"; return 0; } ;; esac
  return 1
}
url_ok() {   # url_ok <網址>：是不是記下的那個 repo
  local u="$1" l p
  [ -n "$u" ] || return 1
  if [ -z "$EXPL" ]; then [ "$u" = "$EXP" ]; return $?; fi
  l="$(printf '%s' "$u" | tr 'A-Z' 'a-z')"
  for p in "https://github.com/" "git@github.com:" "ssh://git@github.com/"; do
    case "$l" in
      "$p$EXPL"|"$p$EXPL.git") return 0 ;;
    esac
  done
  return 1
}
ALLU=""
collect_urls() {   # origin 設定的網址＋git 換算 insteadOf／pushInsteadOf 之後的網址，全部放 ALLU（一行一個）
  ALLU="$(g config --get-all remote.origin.url 2>/dev/null)
$(g config --get-all remote.origin.pushurl 2>/dev/null)
$(g remote get-url --all origin 2>/dev/null)
$(g remote get-url --push --all origin 2>/dev/null)"
}
bad_remote_keys() {   # mirror／push／receivepack 有設任何值 → 印出是哪一個、return 0
  local k
  for k in mirror push receivepack; do
    [ -n "$(g config --get-all "remote.origin.$k" 2>/dev/null)" ] && { printf '%s' "$k"; return 0; }
  done
  return 1
}
verify_urls() {   # 過了 return 0；沒過 → WHY 放原因、return 1
  local k u nu=0
  if k="$(bad_remote_keys)"; then WHY="備份的設定被改過（remote.origin.${k}），為了安全不推，請找維護者"; return 1; fi
  collect_urls
  while IFS= read -r u; do
    [ -n "$u" ] || continue
    nu=$((nu+1))
    url_ok "$u" || { WHY="備份的網址跟接備份時記下的 repo 不一樣，為了安全不推，請找維護者"; return 1; }
  done <<EOF
$ALLU
EOF
  [ "$nu" -gt 0 ] || { WHY="讀不到備份的網址，請找維護者"; return 1; }
  return 0
}

# ================= status =================
if [ "$MODE" = status ]; then
  find_branch || { echo "現在不在任何分支上（detached HEAD），請找維護者"; exit 0; }
  ok_sha="$(st_get last_ok_sha)"; ok_t="$(st_get last_ok_time)"; ok_b="$(st_get last_ok_branch)"
  rref="$(g rev-parse -q --verify "refs/remotes/origin/$BR^{commit}" 2>/dev/null)"
  if [ -n "$ok_sha" ]; then echo "上次推成功：${ok_t}（存檔點 ${ok_sha:0:7}，分支 ${ok_b}）"; else echo "上次推成功：還沒有紀錄"; fi
  echo "現在的存檔點：${HEADSHA:0:7}（分支 ${BR}）"
  if [ -n "$ok_sha" ] && g cat-file -e "$ok_sha^{commit}" 2>/dev/null; then
    n="$(g rev-list --count "$ok_sha..$HEADSHA" 2>/dev/null)"
    echo "還沒推上去的存檔點：${n:-看不出來} 個"
  else
    echo "還沒推上去的存檔點：看不出來（還沒推成功過）"
  fi
  if [ -n "$rref" ] && [ "$rref" = "$HEADSHA" ] && [ "$ok_sha" = "$HEADSHA" ]; then echo "結論：都推上去了"
  else echo "結論：還有存檔點沒推上去（下個整點的排程會再推）"; fi
  lt="$(st_get last_try_time)"; lr="$(st_get last_result)"
  [ -n "$lt" ] && { [ "$lr" = fail ] && echo "最後一次嘗試：$lt 沒推（$(st_get last_fail_reason)）" || echo "最後一次嘗試：$lt 成功"; }
  exit 0
fi

# ================= check =================
if [ "$MODE" = check ]; then
  find_branch || { echo "沒過：現在不在任何分支上（detached HEAD），請找維護者"; exit 1; }
  if check_content; then echo "可以推：沒有密碼金鑰檔名，排除清單也齊"; exit 0; fi
  echo "沒過：$WHY"; exit 1
fi

# ================= init =================
# 接備份（safety.md「備份到 GitHub」）建好 repo、接上 origin 之後跑一次：從 origin 的網址記下 <帳號>/<名稱>。
# 已經有 .backup-repo（或它是連結）→ 拒絕、不覆寫；origin 的每一個網址（含換算後的）都要指向同一個 github.com repo 才記。
if [ "$MODE" = init ]; then
  if [ -e "$BREPO" ] || [ -L "$BREPO" ]; then
    echo "沒記：已經記過要備份到哪個 repo（000_Agent/.backup-repo），不覆寫；要改請找維護者"; exit 1
  fi
  [ -n "$(g config --get-all remote.origin.url 2>/dev/null)" ] || { echo "沒記：還沒接備份（沒有 origin），要先建 repo、接上 origin"; exit 2; }
  if k="$(bad_remote_keys)"; then echo "沒記：備份的設定被改過（remote.origin.${k}），請找維護者"; exit 1; fi
  collect_urls
  rec=""; recl=""
  while IFS= read -r u; do
    [ -n "$u" ] || continue
    repo_id "$u" || { echo "沒記：origin 的網址不是 github.com 上的 repo，請找維護者"; exit 1; }
    l="$(printf '%s' "$REPO_ID" | tr 'A-Z' 'a-z')"
    case "$REPO_ID" in /*) l="$REPO_ID" ;; esac
    if [ -z "$rec" ]; then rec="$REPO_ID"; recl="$l"
    elif [ "$l" != "$recl" ]; then echo "沒記：origin 有不只一個不同的網址，請找維護者"; exit 1; fi
  done <<EOF
$ALLU
EOF
  [ -n "$rec" ] || { echo "沒記：讀不到 origin 的網址，請找維護者"; exit 1; }
  [ -d "$PA/000_Agent" ] && [ ! -L "$PA/000_Agent" ] || { echo "沒記：000_Agent 不是一般資料夾，請找維護者"; exit 1; }
  ( set -C; printf '%s\n' "$rec" > "$BREPO" ) 2>/dev/null || { echo "沒記：寫不進 000_Agent/.backup-repo（可能已經有了），請找維護者"; exit 1; }
  echo "記下了：備份只會推到 $rec"
  exit 0
fi

# ================= push =================
# 1. 鎖：mkdir 建得起來才繼續（原子操作）
NOWS="$(date +%s)"
[ -L "$LOCKD" ] && { echo "沒推：備份的鎖被改成連結，為了安全不推，請找維護者"; exit 1; }
if mkdir "$LOCKD" 2>/dev/null; then
  HAVE_LOCK=1
else
  opid=""; ots=""
  read -r opid ots < "$LOCKD/owner" 2>/dev/null
  if [ -z "$opid" ]; then sleep 1; read -r opid ots < "$LOCKD/owner" 2>/dev/null; fi   # 對方剛建好鎖、還沒寫 owner
  case "$opid$ots" in *[!0-9]*|'') ;; *)
    if kill -0 "$opid" 2>/dev/null && [ $((NOWS - ots)) -lt 900 ]; then echo "上一次備份還在跑，這次跳過"; exit 0; fi ;;
  esac
  # 陳舊鎖（行程不在、超過 15 分鐘、或讀不到）→ 接手
  [ -d "$LOCKD" ] && [ ! -L "$LOCKD" ] || { echo "沒推：備份的鎖不對勁，為了安全不推，請找維護者"; exit 1; }
  HAVE_LOCK=1
fi
[ -L "$LOCKD/owner" ] && { echo "沒推：備份的鎖被改成連結，為了安全不推，請找維護者"; exit 1; }
printf '%s %s\n' "$$" "$NOWS" > "$LOCKD/owner" 2>/dev/null

# 2. 自己的暫存資料夾
TMPD="$(mktemp -d "${TMPDIR:-/tmp}/buddyos-backup.XXXXXX" 2>/dev/null)"
[ -n "$TMPD" ] && [ -d "$TMPD" ] || { TMPD=""; fail_out "建不出暫存資料夾，下個整點會再推；一直這樣請找維護者"; }

# 3. 有沒有接備份
[ -n "$(g config --get-all remote.origin.url 2>/dev/null)" ] || { echo "沒接備份（沒有 origin）"; exit 2; }

# 4. 網址要是記下的那個 repo
read_expected || fail_out "沒有記下要備份到哪個 repo（000_Agent/.backup-repo），請跟助理說「幫我備份到 GitHub」"
verify_urls || fail_out "$WHY"
ALLU1="$ALLU"

# 5. 分支、要推的 SHA、內容（整個歷史）
find_branch || fail_out "現在不在任何分支上（detached HEAD），請找維護者"
check_content || fail_out "$WHY"

# 6. 已是最新就不連網
RREF="$(g rev-parse -q --verify "refs/remotes/origin/$BR^{commit}" 2>/dev/null)"
if [ -n "$RREF" ] && [ "$RREF" = "$HEADSHA" ] && [ "$(st_get last_ok_sha)" = "$HEADSHA" ]; then
  st_write "last_try_time=$ISO" "last_result=ok"
  echo "已是最新：存檔點 ${HEADSHA:0:7} 已經在 GitHub 上"
  exit 0
fi

# 7. 推之前再比對一次網址（跟第 4 步一模一樣、照樣通過才推）
verify_urls || fail_out "$WHY"
[ "$ALLU" = "$ALLU1" ] || fail_out "備份的網址在檢查途中被改了，為了安全不推，請找維護者"

# 8. 推（有逾時）
run_to() {   # run_to <秒> <指令…>：輸出寫進 $TMPD/out；逾時 → $TMPD/timeout 有內容
  local s="$1" pid w rc
  shift
  : > "$TMPD/timeout" 2>/dev/null
  set -m
  "$@" > "$TMPD/out" 2>&1 </dev/null &
  pid=$!
  set +m
  (
    n=0
    while [ $n -lt "$s" ]; do sleep 1; kill -0 "$pid" 2>/dev/null || exit 0; n=$((n+1)); done
    echo timeout > "$TMPD/timeout"
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
    sleep 3
    kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null
  ) >/dev/null 2>&1 &
  w=$!
  wait "$pid" 2>/dev/null; rc=$?
  if [ -s "$TMPD/timeout" ]; then
    wait "$w" 2>/dev/null                 # 逾時：等看門狗把 TERM→KILL 做完（忽略 TERM 的子行程也會被 KILL 收掉）
  else
    kill "$w" 2>/dev/null; wait "$w" 2>/dev/null
  fi
  return $rc
}
run_to "$TO" "$G" -C "$PA" -c core.quotepath=false -c remote.origin.mirror=false -c remote.origin.receivepack=git-receive-pack \
  push --porcelain --no-verify --no-signed --no-follow-tags --recurse-submodules=no origin "$HEADSHA:refs/heads/$BR"
rc=$?
OUT="$(cat "$TMPD/out" 2>/dev/null)"

if [ -s "$TMPD/timeout" ]; then
  fail_out "推太久沒反應（超過 $TO 秒，可能網路很慢或在等登入），下個整點會再推"
fi
okline=""
if [ "$rc" -eq 0 ]; then
  while IFS= read -r line; do
    case "$line" in
      "*	"*":refs/heads/$BR	"*|" 	"*":refs/heads/$BR	"*|"=	"*":refs/heads/$BR	"*) okline=1 ;;
    esac
  done <<EOF
$OUT
EOF
fi
if [ "$rc" -ne 0 ] || [ -z "$okline" ]; then
  case "$OUT" in
    *"[remote rejected]"*)
      fail_out "GitHub 拒收了這次推送，下個整點會再試；一直這樣請找維護者" ;;
    *non-fast-forward*|*"fetch first"*|*"[rejected]"*)
      fail_out "GitHub 上有這台電腦沒有的新版本（可能別台電腦推過），沒有硬推，請找維護者" ;;
    *"Authentication failed"*|*"could not read Username"*|*"terminal prompts disabled"*|*"Permission denied"*|*" 403"*|*" 401"*|*"not found"*|*"Repository not found"*)
      fail_out "沒登入 GitHub 或沒有權限，請跟助理說「幫我備份到 GitHub」重新登入" ;;
    *"Could not resolve host"*|*"Failed to connect"*|*"unable to access"*|*"timed out"*|*"Network is unreachable"*|*"Could not read from remote"*|*"does not appear to be a git repository"*)
      fail_out "連不上 GitHub（可能沒網路），下個整點會再推" ;;
    *)
      fail_out "推送失敗（原因看不懂），下個整點會再推；一直這樣請找維護者" ;;
  esac
fi
# 推成功：有遠端追蹤 ref 就再比一次
RREF="$(g rev-parse -q --verify "refs/remotes/origin/$BR^{commit}" 2>/dev/null)"
if [ -n "$RREF" ] && [ "$RREF" != "$HEADSHA" ]; then
  fail_out "推完對不上（GitHub 上的版本跟這次推的不一樣），請找維護者"
fi
st_write "last_ok_sha=$HEADSHA" "last_ok_time=$ISO" "last_ok_branch=$BR" "last_try_time=$ISO" "last_result=ok"
echo "推好了：存檔點 ${HEADSHA:0:7}（分支 ${BR}）已經在 GitHub 上"
exit 0
