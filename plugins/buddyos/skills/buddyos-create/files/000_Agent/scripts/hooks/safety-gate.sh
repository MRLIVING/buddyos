#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# safety-gate.sh：助理資料夾的安全關卡（PreToolUse）：指令執行前攔刪檔與救不回來的指令、Codex 的 apply_patch 刪檔或改安全檔。
# 從 agent-hook.sh 的 pretool 分支原樣搬出來（判斷邏輯、擋下的訊息、deny.log 一字未改）。
#   為什麼分開：agent-hook.sh 的其他分支（開場提醒、記憶提醒、存檔點）常改；bash 會先讀完整個 case 才執行，
#   以前任何一個分支寫壞（語法錯）→ 整支 exit 2 → 關卡跟著壞。分開後改提醒碰不到這支。
#
# 用法：bash safety-gate.sh            （Claude）
#       bash safety-gate.sh codex      （Codex：deny.log 記到 .codex/hooks/state/）
#   第一個參數是 pretool 時略過它（safety-gate.sh pretool codex 也照 Codex 算），免得照舊寫法呼叫時認錯。
# 誰呼叫：
#   Claude：.claude/settings.json 先看這支最後一行是不是結尾標記，是才直接呼叫；不在或不完整（升級複製到一半）→ 退回
#     agent-hook.sh pretool（它也查結尾標記，不完整就 deny）；兩支都跑不了 → exit 2（Claude 當成擋下）。
#   Codex：.codex/hooks.json 照舊呼叫「agent-hook.sh pretool codex」，由 agent-hook.sh 最前面那段轉交過來（不改 Codex 設定：
#     Codex 的信任綁在 hooks.json 那一條的設定內容上，改了要使用者重新信任，信任之前關卡不跑）。
#   舊版設定（還指著 agent-hook.sh pretool）一樣由 agent-hook.sh 轉交，轉交不了就擋（見 agent-hook.sh 開頭）。
# 位置：<助理資料夾>/000_Agent/scripts/hooks/safety-gate.sh。找助理資料夾、寫 deny.log 都靠「這支腳本往上三層」，
#   所以一定要跟 agent-hook.sh 放在同一個資料夾。
# 最後一行是結尾標記：agent-hook.sh 轉交前看它在不在，確認這支檔案完整（升級複製到一半、被截斷 → 擋）。不要刪、不要在它後面加東西。
# 共通：Mac 內建 /bin/bash 3.2 與 Windows Git Bash 都能跑。擋下時輸出 deny JSON（Claude、Codex 同一格式）、exit 0；放行時沒有輸出、exit 0。

SUB="$1"   # codex 或空
[ "$SUB" = pretool ] && SUB="$2"

    # PreToolUse：在終端機指令（Claude 的 Bash、Codex 的 shell）真的跑之前先攔一次；Codex 的 apply_patch 刪檔也擋。
    # 0.5.62 精簡版：防的是「AI 不小心做出救不回來的事」，不防刻意繞過。要刻意構造才成立的繞法（函式／alias 換名、PATH、變數拼指令名、
    #   直譯器程式碼裡呼叫 shell、echo 'rm x' | sh 之類）不再為它收緊。誤擋比漏掉更常發生，所以只看「真正會被執行的位置」。
    # 看哪些位置：最外層用 ; && || | 換行 切開的每一段、sh／bash／zsh／dash -c 的字串、eval、$( ) 和反引號（雙引號裡也會執行）、
    #   find -exec|-execdir|-ok|-okdir 後面、xargs 後面、sudo／doas／env／command／nohup／nice／time／timeout／exec 後面（包裝器剝掉再看）、
    #   沒加引號的 heredoc 內容裡的 $( )／反引號、餵給 shell（sh／bash 沒帶 -c）的 heredoc 內容。
    # 不看哪些位置：一般指令（grep、node、python、curl、gh…）引號裡的參數、heredoc／python／node 的程式碼內容、單引號裡的字、註解。
    #   所以 grep -nE "a|rm|unlink" f、grep -n "a)>b" f、python3 - <<'EOF' 改檔腳本、node 帶長長的英文說明都不再誤擋。
    # 擋什麼（其他一律放行）：
    #   1. 刪檔：rm、rmdir、unlink、shred、srm、truncate、dd、mkfs（含 mkfs.ext4）、Windows 的 Remove-Item／del／erase／rd、
    #      find -delete、rsync --delete 系列（--del*、--remove-source-files）。光一個指令名沒帶任何參數（rm、unlink）什麼都刪不到 → 放行
    #      （xargs rm 這種參數是後面餵進去的不算光一個）。
    #   2. git：reset --hard、clean -f（帶 -n 當預覽放行）、push --force／-f／--force-with-lease／+refspec／--mirror／--delete／-d／:分支、
    #      branch -D（或 -d 加 -f）、stash drop／clear、checkout --／checkout .／checkout -f、restore、switch -f。
    #      git push 推助理資料夾自己的 repo，或判斷不出推的是哪裡（變數、不存在的路徑、不知道在哪跑）→ 擋（R_PUSH，只能走 backup.sh）；
    #      確定是助理資料夾以外 → 一般 push 放行，上面的破壞性寫法照擋。判斷用 cwd、前面的 cd、git -C、--git-dir／--work-tree／GIT_DIR。
    #   3. 一段指令開頭就是 > 檔案、: > 檔案（清空檔案；> /dev/null 放行）。date -u > f.new 這種前面有指令的不算。
    #   4. 助理的備份 repo（.backup-repo 記的 <帳號>/<repo>，加上助理資料夾 .git/config 的 github 網址）：
    #      gh repo delete／archive／rename、gh repo edit --visibility、gh repo sync --force；gh api 只擋非 GET（-X 不是 GET，或沒寫 -X 但帶 -f／-F／--input
    #      會變 POST；graphql 只擋含 mutation 或從檔案讀內容的）；gh alias 只擋展開內容指到上面這些或 api、shell alias（--shell／! 開頭）、import、從 stdin 讀。
    #      對象是助理 repo、或判斷不出對象（變數、GH_REPO、repositories/<id> 這類路徑）才擋；確定是別的 repo（-R、位置參數、repos/<帳號>/<repo>）→ 放行。
    #      gh repo create 不再管（建新 repo 傷不到備份）。
    #   5. mv（0.5.62 恢復，沿用 0.5.61 的訊息 R_MV）：mv -f／--force、沒加 -n（--no-clobber）的 mv（會蓋掉同名檔）、任何參數是 /dev/null 都擋；
    #      mv -n（沒帶 -f）放行、目的地是 ~/.Trash 放行；光一個 mv 沒帶參數放行。xargs mv、find -exec mv、sudo mv、sh -c 'mv …' 一樣看。
    #   6. Codex 的 apply_patch：*** Delete File、新增／修改／搬到 backup.sh、.backup-repo、hooks/、.claude/settings.json、
    #      .codex/hooks.json、整個 000_Agent/config/ 和 000_Agent/logs/。
    #   7. 寄出關卡的白名單和稽核紀錄（同版複查後改成只看實際寫入目的地，細節見 RE_OG_PATH 那段）：
    #      保護整個 000_Agent/config/ 和 000_Agent/logs/ 資料夾（第三輪複查起）。整條指令（去掉引號和反斜線後）提到
    #      outbound-allow、000_Agent/config 或 000_Agent/logs 才看。有直譯器（python、node、perl、ruby…）又有 open(…, 'a'／'w'…)、write_text 這類 → 擋；
    #      shell 的寫入目的地（引號外的 > 和 >> 轉向、tee、cp／install／rsync 的最後一個參數或 -t 的資料夾、mv／ln 的參數、sed -i／perl -i 的參數；
    #      dd 本來就整個擋）落在這兩個資料夾、就是資料夾本身、或看不出來（變數、合併短選項）→ 擋（R_PROT）。
    #      只讀（cat、grep、tail）、引號裡的搜尋字串、寫到別處（cat 稽核紀錄 > /tmp/x）放行。
    #      2026-11-23 Codex 複查起，hook 設定檔 .codex/hooks.json、.codex/config.toml、.claude/settings.json、.claude/settings.local.json
    #      的寫入目的地也一樣擋（printf x > .codex/hooks.json 這類直接覆寫）。
    #      這條是盡力而為：路徑用變數拼出來、或寫在另一支腳本檔裡就看不到（作業系統層沒有保護，見 safety.md 已知限制）。
    #   8. 受保護的路徑（hooks／config／logs 和它們的上層、hook 設定檔）當「來源」被搬走、丟進垃圾桶、壓縮掉、改權限（第 ⑨ 項，og_move）。
    # 不再擋（0.5.62 之前會擋）：cp /dev/null、直譯器刪檔 API（os.remove、fs.rm…）、PowerShell 資源回收筒模板（Remove-Item 直接擋，
    #   Microsoft.VisualBasic 的 DeleteFile 因為不是上面的指令名所以放行）、git remote／config 的設定類、git -c alias、GIT_CONFIG、gh repo create。
    # 切法：照 shell 的引號規則（單引號、雙引號、$'…'、反斜線）只在引號外的 ; & | ( ) 換行 切段；`>&`、`&>`、`2>&1` 的 & 不切；# 開頭的註解不看；
    #   $( ) 和反引號先抽出來另外看，原位換成 $_。heredoc 的內容在換行之後才讀（<<、<<-、'EOF'、"EOF"、\EOF 都認得；看不懂的分隔詞照一般文字）。
    #   包裝器：sudo／doas（-u X 這類帶值的選項）、env（-i、-u X、-S 字串、VAR=val）、command（-v／-V 只是查路徑，放行）、nohup、nice、time、timeout、
    #   stdbuf、ionice、setsid、exec、builtin、xargs（-I {}、-n N…）。指令名一律取 basename（/bin/rm、\rm、"rm"、C:\…\rm.exe 都是 rm），不分大小寫。
    # 擋下時記一行到助理資料夾的 deny.log（Claude：.claude/hooks/state/deny.log、Codex：.codex/hooks/state/deny.log；.gitignore 不收）：
    #   「# 時間<TAB>理由代號（R_DANGER／R_PUSH…）<TAB>指令名稱」。只記名稱（rm、git push、gh api、redirect、apply_patch…，程式裡寫死的字），
    #   不記任何參數（參數可能有密碼、客戶資料，也避免截斷切壞中文）。行首的 # 讓這行就算被連結寫進別的設定檔也只是註解。
    #   盡力而為：資料夾不存在、不可寫、log 是連結或不是一般檔案 → 安靜跳過，不建資料夾、不影響判斷、不印東西。
    #   時間用 bash 內建 printf %()T；Mac 內建 bash 3.2 沒有這個 → 背景子殼叫一次 date。
    # fail-closed：stdin 空、JSON 不完整或壞掉（括號沒收平衡、字串沒收尾、最外層物件後面還有東西）、原文含 \u 轉義、找不到 tool_input.command → 一律 deny。
    #   整段在子殼裡跑（stderr 丟掉）：任何執行期錯誤只會結束子殼，由 EXIT trap 補一個 deny，不會掉到下面的 start 分支、也不會印兩份 JSON。
    # 上限（超過就 deny「指令太長」，最壞情況幾秒內做出決定；bash 3.2 對長字串的 ${s%%[…]*} 很慢，所以掃描一律切成 256 字元的小窗）：
    #   stdin 64KB、指令 32KB、JSON 結構符號 4000 個、JSON 跳脫字元 5000 個、掃描迴圈 20000 圈、切出來的段數（含遞迴）1500、一段的字數 2000、巢狀 8 層。
    #   只用參數展開、[[ =~ ]] 與陣列，不開暫存檔、不呼叫外部程式（只有判斷 git 推哪裡時用 cd／pwd 的子殼）。
    # 擋下時輸出 deny JSON（Claude、Codex 同一格式）、exit 0；放行時沒有輸出、exit 0。
    (
    export LC_ALL=C
    unset CDPATH                           # cd 只照字面路徑走
    set -f                                 # 不展開萬用字元
    shopt -u nocasematch 2>/dev/null       # 預設分大小寫；要不分大小寫的地方用 lc／imatch
    NL=$'\n'; CR=$'\r'; TAB=$'\t'; SQ="'"; DQ='"'; BT='`'; BS='\'
    WIN=256; MAX_JSON=65536; MAX_CMD=32768; MAX_PTOK=4000; MAX_SEG=1500; MAX_WORDS=2000; MAX_JESC=5000; MAX_ITER=20000; MAX_DEPTH=8; JESC=0

    DECIDED=""; NAMELOG=""; AP_LOG=""; RN=""
    emit_deny() {   # emit_deny <reason>：只印 JSON，不結束
      printf '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "%s"}}\n' "$1"
    }
    deny()  { DECIDED=1; emit_deny "$1"; deny_log "$1"; exit 0; }   # deny <reason>（先印 JSON 再記 log；log 失敗也照樣 exit 0）
    allow() { DECIDED=1; exit 0; }
    R_READ='指令檢查失敗（讀不到或解析不完要執行的指令內容），為安全起見先擋下。請把指令講清楚再試一次；要刪檔請照基本規則列出完整路徑清單，使用者說好後搬進垃圾桶（Mac 用 /usr/bin/trash）。'
    R_ESC='指令含轉義字元（反斜線 u），為安全起見先擋下。請用一般文字重寫這條指令再試一次。'
    R_LONG='指令太長，為安全起見先擋下，請拆成小段再試一次。'
    R_DANGER='這是用指令刪檔或無法復原的高風險指令，依基本規則擋下來（AI 不用 rm 刪檔、不做不可逆破壞）。不要換其他指令或寫法繞過；要刪檔就列出完整路徑清單，使用者說好後搬進垃圾桶（Mac 用 /usr/bin/trash）。'
    R_PATCH='這是用改檔工具刪掉檔案，依基本規則擋下來（AI 不直接刪檔）。不要換其他工具或寫法繞過；要刪檔就列出完整路徑清單，使用者說好後搬進垃圾桶（Mac 用 /usr/bin/trash）。'
    R_PROT='這是助理的安全設定檔（備份程式、備份 repo 紀錄、自動關卡、權限設定），依基本規則 AI 不改。不要換其他工具或寫法繞過；真的需要改請使用者找維護者。'
    R_MV='搬檔要用 mv -n（不加 -f，不會蓋掉同名檔），或搬進垃圾桶。搬檔一律用這個寫法，照這樣重下一次不算繞過。改檔請用改檔工具，不要和搬檔串成一條指令；要刪檔請照刪檔規則（列出完整路徑清單，使用者說好後搬進垃圾桶）。'
    R_PUSH='這是推助理資料夾的 git push，或判斷不出推的是哪個 repo，依基本規則擋下來：助理資料夾只能用 bash 000_Agent/scripts/backup.sh 推到記下的私有 repo。不要換其他指令或寫法繞過。要推的是助理資料夾以外的專案：用 git -C <那個專案的完整路徑> push 重下一次（不加 force、路徑直接寫完整路徑不要用變數），這是規定的寫法，不算繞過。'
    reason_name() {   # reason_name <訊息>：對回理由代號放 RN
      case "$1" in
        "$R_READ") RN=R_READ ;; "$R_ESC") RN=R_ESC ;; "$R_LONG") RN=R_LONG ;; "$R_DANGER") RN=R_DANGER ;;
        "$R_PATCH") RN=R_PATCH ;; "$R_PROT") RN=R_PROT ;; "$R_PUSH") RN=R_PUSH ;; "$R_MV") RN=R_MV ;;
        *) RN=R_OTHER ;;
      esac
    }
    deny_log() {   # deny_log <訊息>：盡力而為；任何一步不行就安靜跳過，不建資料夾、不印東西、不改判斷
      local sd root d f s ts
      sd="${0%/*}"; [ "$sd" = "$0" ] && sd=.
      root="$sd/../../.."
      [ -d "$root/000_Agent" ] || return 0
      if [ "$SUB" = codex ]; then d="$root/.codex/hooks/state"; else d="$root/.claude/hooks/state"; fi
      f="$d/deny.log"
      { [ -d "$d" ] && [ ! -L "$d" ] && [ -w "$d" ]; } || return 0
      if [ -e "$f" ] || [ -L "$f" ]; then { [ -f "$f" ] && [ ! -L "$f" ] && [ -w "$f" ]; } || return 0; fi
      reason_name "$1"
      if [ -n "$AP_LOG" ]; then s="apply_patch"; else s="$NAMELOG"; fi
      s="${s//[!A-Za-z0-9._ -]/}"; s="${s:0:40}"          # 只留名稱用的字（保險：名稱本來就是程式裡寫死的）
      [ -n "$s" ] || s="-"
      ts=""; printf -v ts '%(%Y-%m-%d %H:%M:%S)T' -1 2>/dev/null
      case "$ts" in
        [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' '*)
          printf '# %s\t%s\t%s\n' "$ts" "$RN" "$s" 2>/dev/null >> "$f" ;;
        *)
          ( trap - EXIT; ts="$(date '+%Y-%m-%d %H:%M:%S' 2>/dev/null)"; printf '# %s\t%s\t%s\n' "$ts" "$RN" "$s" 2>/dev/null >> "$f" ) </dev/null >/dev/null 2>&1 & ;;
      esac
      return 0
    }
    # 沒走到 deny／allow 就結束（解析中途出錯）→ 當作檢查失敗，擋
    trap 'if [ -z "$DECIDED" ]; then emit_deny "$R_READ"; deny_log "$R_READ"; fi' EXIT
    block()      { NAMELOG="$1"; deny "$R_DANGER"; }   # block <記到 log 的指令名稱>
    block_push() { NAMELOG="$1"; deny "$R_PUSH"; }
    block_mv()   { NAMELOG="mv"; deny "$R_MV"; }
    # 搬進垃圾桶的目的地（~/.Trash、$HOME/.Trash、/Users/<人>/.Trash）；mv 搬進去放行
    RE_TRASH='^(~|\$HOME|\$\{HOME\}|/Users/[^/]+)/\.Trash/?$'

    # 原文含 JSON 的 \u 轉義（前面是奇數個反斜線的 u）→ 擋。Claude Code／Codex 正常不會這樣序列化；\\u（偶數個反斜線）是跳脫過的反斜線接 u，不算
    RE_U='(^|[^\\])(\\\\)*\\u'
    # Codex 的 apply_patch：鍵名是 JSON 真正的鍵才會長這樣（字串裡的引號會被跳脫成 \"，對不上）；冒號前後允許空白
    RE_AP='"tool_name"[[:space:]]*:[[:space:]]*"apply_patch"'
    RE_DEL='\*\*\*[[:space:]]*Delete[[:space:]]+File[[:space:]]*:'
    # apply_patch 新增、修改、搬到這幾個安全檔 → 擋（對應 .claude/settings.json 的 deny Edit／Write）：
    #   備份程式 000_Agent/scripts/backup.sh、待辦程式 000_Agent/scripts/todo/todo.py 和 FORMAT.md、Ask_God 程式 000_Agent/scripts/ask_god/ask.py 和 FORMAT.md、備份 repo 紀錄 000_Agent/.backup-repo、hook 資料夾 000_Agent/scripts/hooks/、.claude/settings.json、寄出關卡白名單 000_Agent/config/outbound-allow.txt 和稽核紀錄 000_Agent/logs/。
    #   2026-11-23 寄出關卡接上 Codex 起：整個 000_Agent/config/（跟終端機指令那邊一樣保護整個資料夾），
    #   和 Codex 自己的 hook 設定 .codex/hooks.json（改過的 hook 要使用者重新 /hooks 信任才會跑，改它等於關掉寄出關卡）。
    #   只看 patch 的檔頭那一行（*** Add File:／*** Update File:／*** Move to:，到 JSON 的 \n 為止）；路徑分隔 / 或 \（JSON 裡是 \\）都認得，不分大小寫。
    RE_PROT='\*\*\*[[:space:]]*(Add[[:space:]]+File|Update[[:space:]]+File|Move[[:space:]]+to)[[:space:]]*:([^\\]|\\\\)*(000_Agent(/|\\\\)+scripts(/|\\\\)+backup\.sh|000_Agent(/|\\\\)+scripts(/|\\\\)+todo(/|\\\\)+(todo\.py|FORMAT\.md)|000_Agent(/|\\\\)+scripts(/|\\\\)+ask_god(/|\\\\)+(ask\.py|FORMAT\.md)|000_Agent(/|\\\\)+\.backup-repo|000_Agent(/|\\\\)+scripts(/|\\\\)+hooks(/|\\\\)|\.claude(/|\\\\)+settings\.json|\.codex(/|\\\\)+hooks\.json|000_Agent(/|\\\\)+config(/|\\\\)|000_Agent(/|\\\\)+logs(/|\\\\))'

    # 寄出關卡的白名單、稽核紀錄（第 7 項；0.9.32 複查後改成只看「實際寫入目的地」）：
    #   ① 整條指令提到這兩個路徑才往下看（OG_HIT）；沒提到 → 這項什麼都不做。
    #   ② 直譯器程式碼（python -c、heredoc 裡的程式）看不到目的地：整條指令有 open(…, 'a'／'w'／'x'／'+')、write_text、
    #      write_bytes、writeFile、appendFile、createWriteStream → 擋（偏嚴：路徑可能放在變數裡）。
    #   ③ shell 的寫入目的地（process_seg 裡逐段看，引號裡的字不算）：引號外的 > 或 >> 轉向的對象（>&2、2>&1 這種 fd 不算）、
    #      tee 的每個檔、cp／install／rsync 的最後一個參數或 -t 的資料夾、mv／ln 的每個參數（搬走或連結稽核紀錄也算動到）、
    #      sed -i／perl -i 的每個參數。目的地符合路徑 → 擋；目的地看不出來（有 $ 變數、$( )、{}、xargs 餵進來、轉向後面沒東西）→ 擋；
    #      前面 cd 進了這兩個路徑 → 相對路徑的目的地一律擋。/dev/null、/dev/stdout、/dev/stderr 不算。
    #   所以 grep 'cp ' 000_Agent/logs/x、grep '>' 000_Agent/logs/x、cat 000_Agent/logs/x > /tmp/report 都放行。
    #   第三輪複查：
    #   ④ 比對前先「正規化」：去掉所有引號字元（' "）和反斜線（og_norm），outbound-''allow、"000_Agent/lo""gs"、000_Agent/lo\gs
    #      這種拆引號的寫法一樣認得。OG_HIT 和目的地都用正規化後的字比。
    #   ⑤ 保護範圍是整個 000_Agent/config/ 和 000_Agent/logs/ 資料夾（不只白名單那一個檔）：目的地落在這兩個資料夾裡、
    #      或就是資料夾本身（cp x 000_Agent/config/）→ 擋。這兩個資料夾裡沒有助理平常要用指令寫的檔（白名單由使用者手改、
    #      稽核紀錄由 outbound_gate.py 自己寫，不經過終端機指令）。
    #   ⑥ ② 只在指令裡有直譯器（python／python3／py／node／perl／ruby）時才看，grep write_text 000_Agent/logs/x 這種純搜尋放行。
    #   ⑦ 2026-11-23 Codex 複查（寄出關卡接上 Codex）：hook 設定檔也一起保護，用終端機直接覆寫會關掉寄出關卡：
    #      .codex/hooks.json、.codex/config.toml、.claude/settings.json、.claude/settings.local.json。
    #      寫法同上（去引號後比目的地；.codex\hooks.json 去掉反斜線變 .codexhooks.json，所以分隔可有可無）；只讀（cat、grep）照樣放行。
    #   ⑧ 整個 hook 資料夾 000_Agent/scripts/hooks/ 也一起保護，連同用檔名就認得的
    #      outbound-gate.block（升級沒套用成功時讓寄出關卡一律擋的標記；設定資料夾寫不進去時是唯一的擋）、寄出關卡本身
    #      outbound-gate.sh／outbound_gate.py、safety-gate.sh、agent-hook.sh（cd 進 hooks 再用相對路徑也擋：cd 的目的地符合 → OG_CD）。
    #      搬走、改名、蓋掉、清空它們（mv／mv -n 的來源或目的地、cp 的目的地、> 轉向、tee、ln、sed -i、python open(…,'w')）→ 擋；
    #      rm、truncate、dd 本來就整個擋。安裝程式 install.sh 自己寫這些檔不經過這支（這支只看助理下的終端機指令）。
    RE_OG_PATH='outbound-?allow|000_Agent[/\\.]*(config|logs)|\.codex[/\\]*(hooks\.json|config\.toml)|\.claude[/\\]*settings(\.local)?\.json|000_Agent[/\\.]*scripts[/\\.]*hooks|outbound[-_]?gate|safety-gate|agent-hook'
    #   ⑧ 起也算直譯器的刪檔、搬檔、截斷（指令提到受保護的路徑才看）：os.remove／unlink／rename／replace、shutil.move／rmtree、
    #      Path.unlink／rename、truncate、fs.rm／unlink／rename（含 Sync 版）→ 擋（偏嚴：路徑可能放在變數裡）。
    #      ⑨ 起再加：丟垃圾桶（send2trash、trash）、File.delete、FileUtils.mv、rmdir、chmod／chflags（拿掉權限）、
    #      shutil.copy／copyfile／fs.copyFile／cpSync（拿別的檔蓋掉寄出關卡）、symlink。
    RE_OG_CODE="open[[:space:]]*\\([^)]*,[[:space:]]*(mode[[:space:]]*=[[:space:]]*)?[rbft]{0,2}[\"'][^\"']*[awx+]|write_text|write_bytes|writeFile|appendFile|createWriteStream|remove[[:space:]]*\\(|unlink|rename|replace[[:space:]]*\\(|rmtree|shutil\\.move|truncate|rmSync|fs\\.rm|\\.rm[[:space:]]*\\(|\\.mv[[:space:]]*\\(|delete[[:space:]]*\\(|rmdir|send2trash|trash|chmod|chflags|shutil\\.copy|copyfile|cpSync|symlink"
    RE_OG_INTERP='(^|[^A-Za-z0-9_.-])(python[0-9.]*|py|node|perl|ruby)([^A-Za-z0-9_.-]|$)'
    OG_HIT=""; OG_CD=""; OGN=""
    og_deny() { NAMELOG="outbound-protect"; deny "$R_PROT"; }
    og_norm() {   # og_norm <字串>：去掉 ' " \ 放 OGN（一次取一個小窗，長字串不慢）
      local s="$1" p=0 n w chunk out=""
      n=${#s}
      while [ $p -lt $n ]; do
        w="${s:$p:$WIN}"; chunk="${w%%[\'\"\\]*}"; out="$out$chunk"; p=$((p+${#chunk}))
        [ ${#chunk} -lt ${#w} ] && p=$((p+1))
      done
      OGN="$out"
    }
    prot_outbound() {   # prot_outbound <整條指令>：① ② ④ ⑥
      og_norm "$1"
      imatch "$OGN" "$RE_OG_PATH" || return 0
      OG_HIT=1
      imatch "$1" "$RE_OG_INTERP" && imatch "$1" "$RE_OG_CODE" && og_deny
      return 0
    }
    # 目的地比對（正規化後）：000_Agent\logs 的反斜線被去掉會變 000_Agentlogs，所以斜線可有可無
    RE_OG_TGT='outbound-?allow|000_Agent[/\\.]*(config|logs)|\.codex[/\\]*(hooks\.json|config\.toml)|\.claude[/\\]*settings(\.local)?\.json|000_Agent[/\\.]*scripts[/\\.]*hooks|outbound[-_]?gate|safety-gate|agent-hook'
    og_target() {   # og_target <寫入目的地（已去引號）>：符合路徑、看不出來、cd 進去後的相對路徑 → 擋
      local t="$1"
      case "$t" in /dev/null|/dev/stdout|/dev/stderr) return 0 ;; esac
      case "$t" in ''|*'$'*|*'`'*|*'{}'*) og_deny ;; esac
      og_norm "$t"; t="$OGN"
      imatch "$t" "$RE_OG_TGT" && og_deny
      if [ -n "$OG_CD" ]; then case "$t" in /*) ;; *) og_deny ;; esac; fi
      return 0
    }
    og_redirs() {   # og_redirs <一段原文（引號還在）>：找引號外的 >，取它後面那個字當目的地
      local s="$1" n p=0 w chunk c nx
      n=${#s}
      while [ $p -lt $n ]; do
        w="${s:$p:$WIN}"; chunk="${w%%[\'\"\\\$>]*}"; p=$((p+${#chunk}))
        [ ${#chunk} -lt ${#w} ] || continue
        c="${s:$p:1}"
        case "$c" in
          "'")
            p=$((p+1))
            while [ $p -lt $n ]; do
              w="${s:$p:$WIN}"; chunk="${w%%\'*}"; p=$((p+${#chunk}))
              if [ ${#chunk} -lt ${#w} ]; then p=$((p+1)); break; fi
            done ;;
          '"')
            p=$((p+1))
            while [ $p -lt $n ]; do
              w="${s:$p:$WIN}"; chunk="${w%%[\"\\]*}"; p=$((p+${#chunk}))
              [ ${#chunk} -lt ${#w} ] || continue
              if [ "${s:$p:1}" = '"' ]; then p=$((p+1)); break; fi
              p=$((p+2))
            done ;;
          '\') p=$((p+2)) ;;
          '$')
            if [ "${s:$((p+1)):1}" = "$SQ" ]; then          # $'…'
              p=$((p+2))
              while [ $p -lt $n ]; do
                w="${s:$p:$WIN}"; chunk="${w%%[\'\\]*}"; p=$((p+${#chunk}))
                [ ${#chunk} -lt ${#w} ] || continue
                if [ "${s:$p:1}" = "$SQ" ]; then p=$((p+1)); break; fi
                p=$((p+2))
              done
            else p=$((p+1)); fi ;;
          '>')
            p=$((p+1)); nx="${s:$p:1}"
            if [ "$nx" = '>' ] || [ "$nx" = '|' ]; then p=$((p+1)); nx="${s:$p:1}"; fi
            TW_S="$s"; TW_N=$n
            if [ "$nx" = '&' ]; then                          # >&2、>&-：導到 fd，不是檔；>&檔名 才是寫檔
              p=$((p+1)); tw_skip $p; tw_at $WEND
              case "$W" in -|[0-9]|[0-9][0-9]) p=$WEND; continue ;; esac
              og_target "$W"; p=$WEND; continue
            fi
            tw_skip $p; p=$WEND
            [ $p -lt $n ] || { og_target ""; break; }
            tw_at $p; og_target "$W"; [ $WEND -gt $p ] && p=$WEND || p=$((p+1)) ;;
        esac
      done
      return 0
    }
    og_cmd() {   # og_cmd：process_seg 找到的指令名（b）是會寫檔的（tee／cp／install／rsync／mv／ln／sed -i／perl -i）→ 看它的目的地
      local j=$((i+1)) t last="" opts=1 all="" mode=""
      case "$b" in
        tee|mv|ln) all=1 ;;
        cp|install|rsync|ditto) : ;;                           # ditto：⑨ 起（Mac 的複製，最後一個參數是目的地）
        sed|perl)                                              # 只有帶 -i／--in-place（直接改檔）才算寫檔
          while [ $j -lt $SWN ]; do
            t="${SW[$j]}"; j=$((j+1))
            case "$t" in --in-place*) mode=1; break ;; --*) ;; -*i*) mode=1; break ;; esac
          done
          [ -n "$mode" ] || return 0
          all=1; j=$((i+1)) ;;
        *) return 0 ;;
      esac
      while [ $j -lt $SWN ]; do
        t="${SW[$j]}"; j=$((j+1))
        if [ -n "$opts" ]; then
          case "$t" in
            -*) og_norm "$t"; imatch "$OGN" "$RE_OG_TGT" && og_deny ;;   # 選項本身帶到路徑（-t000_Agent/logs、--x=…）→ 偏嚴擋
          esac
          case "$t" in
            --) opts=""; continue ;;
            --target-directory=*) og_target "${t#*=}"; continue ;;
            --target-directory) og_target "${SW[$j]}"; j=$((j+1)); continue ;;
            -t) [ "$b" = tee ] || [ "$b" = sed ] || [ "$b" = perl ] || { og_target "${SW[$j]}"; j=$((j+1)); }; continue ;;
            --*) continue ;;
            -*t?*)                                             # 合併短選項 t 後面還有字（cp -t000_Agent/logs、-at"$D"）：t 後面整串是目的資料夾
              case "$b" in cp|install|mv|ln) og_target "${t#*t}" ;; esac
              continue ;;
            -*t)                                               # 合併短選項最後是 t（cp -at、install -Dt）：下一個字是目的資料夾
              case "$b" in cp|install|mv|ln) og_target "${SW[$j]}"; j=$((j+1)) ;; esac
              continue ;;
            -*) continue ;;
          esac
        fi
        [ -n "$all" ] && og_target "$t"                        # tee／mv／ln／sed -i／perl -i：每個參數都看
        last="$t"
      done
      if [ -z "$all" ] && [ -n "$last" ]; then og_target "$last"; fi
      [ -n "$viax" ] && og_target ""                           # xargs 餵進來的參數看不到
      return 0
    }
    #   ⑨ Codex 總審（垃圾桶指令能移除擋下標記）：會把「來源」搬走、丟進垃圾桶、刪掉、壓縮掉、或讓它讀不到的指令（og_move），
    #      來源不能是受保護的檔或資料夾，也不能是它們的上層（hooks/、整個 000_Agent/scripts/、000_Agent/config/、000_Agent/logs/、
    #      000_Agent/ 本身、助理資料夾本身、.claude/、.codex/）。這項不看 OG_HIT：trash 000_Agent/scripts 根本沒提到受保護的名字。
    #      哪些指令：trash（/usr/bin/trash、trash 別名、trash-put、gtrash、rmtrash、gvfs-trash）、gio trash／remove／move／rename、
    #      mv 的來源、Windows 的 Move-Item／Rename-Item／move／ren／rename／robocopy、chmod／chown／chgrp／chflags／setfacl／
    #      icacls／attrib／takeown（拿掉資料夾的權限，寄出關卡就看不到標記）、gzip／bzip2／xz／lzma／compress／pigz（沒帶 -c／-k）、
    #      zstd／lz4 帶 --rm、zip 帶 -m（--move）、tar 帶 --remove-files、git rm／git mv；osascript 提到受保護的路徑或助理資料夾就擋
    #      （Finder 刪檔、搬檔看不到目的地）。rm、unlink、rsync --remove-source-files 這類本來就整個擋。
    #      怎麼比：a. 文字比對（去引號後）：來源是 000_Agent、000_Agent/scripts、000_Agent/config、000_Agent/logs（可帶結尾 / 或 /*），
    #        或 000_Agent 底下第一層、scripts 底下第一層有萬用字元（000_Agent/s*、000_Agent/scripts/h*）；
    #        b. 實體路徑比對：照 cwd 和前面的 cd 把來源換成實體路徑，是受保護的檔或資料夾、在它們裡面、或是它們的上層 → 擋；
    #        最後一層有萬用字元（trash *、trash 0*）就看它會不會對到通往受保護路徑的那一層名字（trash *.tmp 放行）；
    #        c. 前面有提到受保護的名字（OG_HIT）時，照第 7 項的 og_target 再看一次（變數、cd 進去後的相對路徑一樣擋）；
    #        d. find 的起點是受保護路徑或它的上層時，-exec trash {} 的 {} 也擋。
    #        e. 第三輪（Codex：git -C 000_Agent rm -r scripts 被放行）：來源一律照「改過位置之後」解析——git 先套用所有 -C（照順序疊）、
    #        --work-tree／--git-dir／GIT_WORK_TREE=；tar 的 -C／--directory 照順序疊；env -C；cd、pushd／popd、子殼 ( … ) 出來還原。
    #        改位置的參數看不出位置（變數、萬用字元）、進不去、或之後不知道在哪 → 相對來源一律擋；中間那層有萬用字元（*/hooks）
    #        看萬用字元之前那層是不是受保護路徑的上層；git 的 :/ 這類 pathspec、--pathspec-from-file 擋。
    #        已知限制：只照指令的先後順序走，if／函式裡的 cd 當成會執行（make -C 不算：make 自己不搬來源）。
    #      一般專案（來源不碰上面這些）照舊放行：trash /tmp/x、trash 000_Agent/memory/舊.md、trash *.tmp。
    RE_OG_ANC='000_agent([/\\.]*(scripts|config|logs))?[/\\.]*\*?$|000_agent[^/\\]*[*?[]|000_agent[/\\]+[^/\\]*[*?[]|000_agent[/\\]+scripts[/\\]+[^/\\]*[*?[]'
    OGP=(); NOGP=0; FIND_PROT=""; OPH=""
    og_init_prot() {   # 受保護的實體路徑清單 OGP：每個助理資料夾（PROOT，要有 000_Agent/）的 hooks、config、logs 和 hook 設定檔
      local k=0 r x
      OGP=(); NOGP=0
      while [ $k -lt $NPROOT ]; do
        r="${PROOT[$k]}"; k=$((k+1))
        [ -d "$r/000_Agent" ] || continue
        for x in 000_Agent/scripts/hooks 000_Agent/config 000_Agent/logs .claude/settings.json .claude/settings.local.json .codex/hooks.json .codex/config.toml; do
          OGP[$NOGP]="${r%/}/$x"; NOGP=$((NOGP+1))
        done
      done
      return 0
    }
    og_anc_hit() {   # og_anc_hit <來源>：是受保護的檔或資料夾、在裡面、或是它們的上層 → return 0
      local t="$1" f="" d k y rest comp rc=1 sa sc
      case "$t" in /*|'~'|'~/'*|*'$'*|*'`'*) ;; *)
        if [ -n "$OALT" ]; then                   # 第三輪：cd 到還不存在的資料夾時，原本的位置也看（cd 可能失敗、留在原地）
          sa="$OALT"; sc="$OCUR"; OALT=""
          og_anc_hit "$t"; rc=$?
          if [ $rc -ne 0 ]; then OCUR="$sa"; og_anc_hit "$t"; rc=$?; OCUR="$sc"; fi
          OALT="$sa"; return $rc
        fi ;;
      esac
      og_norm "$t"
      imatch "$OGN" "$RE_OG_ANC" && return 0
      case "$t" in ''|*'$'*|*'`'*|*"$NL"*|*"$CR"*) return 1 ;; esac
      case "$t" in '~'|'~/'*) t="$HOME${t#\~}" ;; esac
      case "$t" in
        /*) ;;
        *) [ -n "$OLOK" ] && [ -n "$OCUR" ] || return 0; t="${OCUR%/}/$t" ;;   # 第三輪：不知道在哪跑 → 相對路徑判斷不出來，擋
      esac
      while :; do case "$t" in ?*/) t="${t%/}" ;; *) break ;; esac; done
      d="${t%/*}"
      case "$d" in
        *[*?[]*)                                  # 第三輪：中間那層有萬用字元（*/hooks、0*/scripts/x）：看第一個萬用字元之前的那層
          d="${d%%[*?[]*}"; d="${d%/*}"; [ -n "$d" ] || d=/
          OPH="$(cd -P -- "$d" 2>/dev/null && pwd -P)"
          case "$OPH" in /*) ;; *) return 1 ;; esac
          shopt -s nocasematch 2>/dev/null
          k=0
          while [ $k -lt $NOGP ]; do
            y="${OGP[$k]}"; k=$((k+1))
            if [[ $OPH == "$y" ]] || [[ $OPH == "$y"/* ]] || [ "$OPH" = / ] || [[ $y == "$OPH"/* ]]; then rc=0; break; fi
          done
          shopt -u nocasematch 2>/dev/null
          return $rc ;;
      esac
      if [ -d "$t" ]; then
        OPH="$(cd -P -- "$t" 2>/dev/null && pwd -P)"
      else
        d="${t%/*}"; f="${t##*/}"; [ -n "$d" ] || d=/
        OPH="$(cd -P -- "$d" 2>/dev/null && pwd -P)"
      fi
      case "$OPH" in /*) ;; *) return 1 ;; esac
      shopt -s nocasematch 2>/dev/null
      k=0
      while [ $k -lt $NOGP ]; do
        y="${OGP[$k]}"; k=$((k+1))
        if [ -z "$f" ]; then
          if [[ $OPH == "$y" ]] || [[ $OPH == "$y"/* ]] || [ "$OPH" = / ] || [[ $y == "$OPH"/* ]]; then rc=0; break; fi
        else
          if [[ $OPH == "$y" ]] || [[ $OPH == "$y"/* ]]; then rc=0; break; fi            # 受保護資料夾裡的檔
          if [[ "$OPH/$f" == "$y" ]]; then rc=0; break; fi                              # 受保護的檔本身
          if [ "$OPH" = / ]; then rest="${y#/}"; elif [[ $y == "$OPH"/* ]]; then rest="${y:$((${#OPH}+1))}"; else continue; fi
          comp="${rest%%/*}"
          if [[ $comp == $f ]]; then rc=0; break; fi                                   # 名字或萬用字元對到通往受保護路徑的那一層
        fi
      done
      shopt -u nocasematch 2>/dev/null
      return $rc
    }
    og_src() {   # og_src <來源>：會被搬走、刪掉、改權限的來源
      [ -n "$OG_HIT" ] && og_target "$1"
      case "$1" in *'{}'*) [ -n "$FIND_PROT" ] && og_deny ;; esac
      og_anc_hit "$1" && og_deny
      return 0
    }
    # ---- 第三輪（Codex：git -C 用錯目錄）：第 ⑨ 項自己的「在哪跑」OCUR（實體）／OLCUR（邏輯）／OLOK（1＝知道）----
    #   跟 git push、gh 用的 LCUR／PCUR／LOK 分開（那邊的判斷一字不改）。哪些會改它：
    #   cd／chdir（跟 bash 一樣預設照邏輯路徑走，-P 照實體）、pushd（記進堆疊）、popd（從堆疊拿回）、env -C／--chdir（只對那一段）、
    #   子殼 ( … )（出來就還原；case 的 a) 不算）、$( ) 和 sh -c 這類（看完就還原）。git -C、--work-tree、--git-dir 在 og_move 裡另外套。
    #   cd 到還不存在的資料夾（mkdir x && cd x）：照字面接在最近一層存在的資料夾後面（新資料夾裡不會有受保護的檔），
    #     但 cd 可能失敗、留在原地（cd build; trash *），所以原本的位置記在 OALT，相對來源兩個位置都看；之後再相對 cd → 不知道在哪；
    #   看不懂的寫法（變數、萬用字元、cd -、pushd 不帶參數、~別人）→ OLOK 空，之後的相對來源一律擋（og_anc_hit）。
    OCUR=""; OLCUR=""; OLOK=""; OALT=""; CASE_N=0
    OPS_C=(); OPS_L=(); OPS_K=(); OPS_A=(); OPN=0           # pushd 的堆疊
    OSS_C=(); OSS_L=(); OSS_K=(); OSS_A=(); OSN=0           # 子殼的堆疊
    og_chdir() {   # og_chdir <目標> <phy> <strict>：把 OCUR／OLCUR 換到目標；看不懂 → OLOK 空、return 1。strict：不存在也算看不懂
      local tgt="$1" phy="$2" strict="$3" nl="" full pre rest="" prev="$OCUR" pk="$OLOK"
      case "$tgt" in
        '~'|'~/'*) tgt="$HOME${tgt#\~}" ;;
        '$HOME'|'$HOME/'*) tgt="$HOME${tgt#\$HOME}" ;;
        '${HOME}'|'${HOME}/'*) tgt="$HOME${tgt#\$\{HOME\}}" ;;
      esac
      case "$tgt" in ''|*'$'*|*'`'*|*'*'*|*'?'*|*'['*|*"$NL"*|*"$CR"*|'~'*) OLOK=""; return 1 ;; esac
      case "$tgt" in /*) ;; *) { [ -n "$OLOK" ] && [ -z "$OALT" ]; } || { OLOK=""; return 1; } ;; esac   # 不知道在哪、或有兩個可能的位置
      if [ -n "$phy" ]; then
        case "$tgt" in /*) nl="$(cd -P -- "$tgt" 2>/dev/null && pwd -P)" ;; *) nl="$(cd -P -- "$OCUR" 2>/dev/null && cd -P -- "$tgt" 2>/dev/null && pwd -P)" ;; esac
      else
        case "$tgt" in /*) nl="$(cd -L -- "$tgt" 2>/dev/null && pwd -L)" ;; *) nl="$(cd -L -- "$OLCUR" 2>/dev/null && cd -L -- "$tgt" 2>/dev/null && pwd -L)" ;; esac
      fi
      if [ -n "$nl" ] && phys "$nl"; then OLCUR="$nl"; OCUR="$PD"; OLOK=1; OALT=""; return 0; fi
      [ -z "$strict" ] || { OLOK=""; return 1; }
      case "/$tgt/" in */../*) OLOK=""; return 1 ;; esac           # 還不存在又有 ..：看不懂
      case "$tgt" in /*) full="$tgt" ;; *) full="${OLCUR%/}/$tgt" ;; esac
      while :; do case "$full" in *//*) full="${full%%//*}/${full#*//}" ;; */./*) full="${full%%/./*}/${full#*/./}" ;; *) break ;; esac; done
      while :; do case "$full" in */.) full="${full%/.}" ;; ?*/) full="${full%/}" ;; *) break ;; esac; done
      pre="$full"
      while [ ! -d "$pre" ]; do
        rest="${pre##*/}${rest:+/$rest}"; pre="${pre%/*}"; [ -n "$pre" ] || pre=/
        [ "$pre" = / ] && [ ! -d / ] && { OLOK=""; return 1; }
      done
      phys "$pre" || { OLOK=""; return 1; }
      [ -n "$pk" ] && [ -n "$prev" ] || { OLOK=""; return 1; }     # cd 失敗會留在原地，原地又不知道在哪
      OCUR="${PD%/}/$rest"; OLCUR="$full"; OLOK=1; OALT="$prev"
      return 0
    }
    og_cd() {   # cd／chdir／pushd／popd（SW[i]，b 是指令名）：更新 OCUR
      local k=$((i+1)) tk tgt="" cnt=0 phy="" opts=1
      if [ "$b" = popd ]; then
        if [ $((i+1)) -lt $SWN ] || [ $OPN -eq 0 ]; then OLOK=""; return 0; fi   # popd +N 這類、堆疊空了：看不懂
        OPN=$((OPN-1)); OCUR="${OPS_C[$OPN]}"; OLCUR="${OPS_L[$OPN]}"; OLOK="${OPS_K[$OPN]}"; OALT="${OPS_A[$OPN]}"
        return 0
      fi
      while [ $k -lt $SWN ]; do
        tk="${SW[$k]}"; k=$((k+1))
        if [ -n "$opts" ]; then
          case "$tk" in
            --) opts=""; continue ;;
            -P) phy=1; continue ;;
            -L) phy=""; continue ;;
            -e|-@) continue ;;
            -?*) OLOK=""; return 0 ;;                              # 其他選項（含 pushd -n、+N 以外的 -N）：看不懂
          esac
        fi
        tgt="$tk"; cnt=$((cnt+1))
      done
      if [ "$b" = pushd ]; then
        [ $cnt -eq 1 ] || { OLOK=""; return 0; }                 # 不帶參數＝對調頭兩個：看不懂
        case "$tgt" in '+'*|-) OLOK=""; return 0 ;; esac          # pushd +N：看不懂
        OPS_C[$OPN]="$OCUR"; OPS_L[$OPN]="$OLCUR"; OPS_K[$OPN]="$OLOK"; OPS_A[$OPN]="$OALT"; OPN=$((OPN+1))
      fi
      if [ $cnt -eq 0 ]; then tgt="$HOME"; cnt=1; fi
      [ $cnt -eq 1 ] || { OLOK=""; return 0; }
      [ "$tgt" = - ] && { OLOK=""; return 0; }
      [ -n "$tgt" ] || return 0                                    # cd ""：不動
      og_chdir "$tgt" "$phy" ""
      return 0
    }
    og_sub_push() { OSS_C[$OSN]="$OCUR"; OSS_L[$OSN]="$OLCUR"; OSS_K[$OSN]="$OLOK"; OSS_A[$OSN]="$OALT"; OSN=$((OSN+1)); }
    og_sub_pop() {   # 子殼的 ) ：還原進子殼前的位置（case 的 a) 不算；沒有對應的 ( 就不動）
      [ $CASE_N -eq 0 ] && [ $OSN -gt 0 ] || return 0
      OSN=$((OSN-1)); OCUR="${OSS_C[$OSN]}"; OLCUR="${OSS_L[$OSN]}"; OLOK="${OSS_K[$OSN]}"; OALT="${OSS_A[$OSN]}"
    }
    og_unsafe_loc() {   # og_unsafe_loc <改位置的參數值>：看不出位置（變數、萬用字元、反引號、~別人、換行）→ return 0
      case "$1" in *'$'*|*'`'*|*'*'*|*'?'*|*'['*|*"$NL"*|*"$CR"*) return 0 ;; '~'|'~/'*) return 1 ;; '~'*) return 0 ;; esac
      return 1
    }
    og_srcs_at() {   # og_srcs_at <實體資料夾>：把 og_move 收集的來源（args[0..n-1]）放在那個資料夾下面看一次
      local sc="$OCUR" sl="$OLCUR" sk="$OLOK" sa="$OALT" x=0
      OCUR="$1"; OLCUR="$1"; OLOK=1; OALT=""
      while [ $x -lt $n ]; do og_src "${args[$x]}"; x=$((x+1)); done
      OCUR="$sc"; OLCUR="$sl"; OLOK="$sk"; OALT="$sa"
    }
    og_move() {   # og_move：process_seg 找到的指令名（b）會搬走、刪掉來源或讓它失效 → 每個來源都看（第 ⑨ 項）
      local j=$((i+1)) t opts=1 skiplast="" hast="" need="" ok="" n=0 x sub=""
      local ngc=0 ngw=0 ngb=0 gsi=0 gsc="" gsl="" gsk="" gsa="" gb="" gcur="" galt="" tc="" tk="" ta="" v=""
      local -a args gcs gws gbs
      case "$b" in
        trash|trash-put|gtrash|rmtrash|gvfs-trash|trash-cli) ;;
        mv|move-item|mi|move|robocopy|rename-item|rni) skiplast=1 ;;
        ren|rename|chmod|chown|chgrp|chflags|setfacl|icacls|attrib|takeown) ;;
        gzip|bzip2|xz|lzma|compress|pigz) need=keep ;;
        zstd|lz4) need=rm ;;
        zip) need=zipm ;;
        tar) need=tarrm ;;
        gio)
          x=$((i+1)); while [ $x -lt $SWN ]; do case "${SW[$x]}" in -*) x=$((x+1)) ;; *) sub="${SW[$x]}"; break ;; esac; done
          case "$sub" in trash|remove|rename) ;; move) skiplast=1 ;; *) return 0 ;; esac
          j=$((x+1)) ;;
        git)
          # 第三輪：照 git 的語意先套用所有改位置的參數（-C 可以疊好幾個、照順序；--work-tree／--git-dir 和 GIT_WORK_TREE= 這類
          #   相對最後的 -C 位置），再解析來源。看不出位置（變數、萬用字元）、-C 進不去 → 擋。
          x=$((i+1)); ngc=0; ngw=0
          while [ $x -lt $SWN ]; do
            case "${SW[$x]}" in
              -C) gcs[$ngc]="${SW[$((x+1))]}"; ngc=$((ngc+1)); x=$((x+2)) ;;
              --work-tree|--git-dir) gws[$ngw]="${SW[$((x+1))]}"; ngw=$((ngw+1)); x=$((x+2)) ;;
              --work-tree=*|--git-dir=*) gws[$ngw]="${SW[$x]#*=}"; ngw=$((ngw+1)); x=$((x+1)) ;;
              -c|--namespace|--super-prefix|--config-env|--exec-path) x=$((x+2)) ;;
              -*) x=$((x+1)) ;;
              *) sub="${SW[$x]}"; break ;;
            esac
          done
          case "$sub" in rm) ;; mv) skiplast=1 ;; *) return 0 ;; esac
          gsi=$x; gsc="$OCUR"; gsl="$OLCUR"; gsk="$OLOK"; gsa="$OALT"
          x=0
          while [ $x -lt $ngc ]; do
            t="${gcs[$x]}"; x=$((x+1))
            [ -n "$t" ] || continue                                  # git -C "" 不換位置
            og_unsafe_loc "$t" && og_deny
            og_chdir "$t" 1 1 || og_deny                             # 進不去、或不知道從哪裡開始算 → 擋
          done
          x=0
          while [ $x -lt $NGP ]; do gws[$ngw]="${GP[$x]}"; ngw=$((ngw+1)); x=$((x+1)); done   # GIT_WORK_TREE=… 這類
          ngb=0
          x=0
          while [ $x -lt $ngw ]; do
            t="${gws[$x]}"; x=$((x+1))
            { [ -z "$t" ] || og_unsafe_loc "$t"; } && og_deny
            case "$t" in '~'|'~/'*) t="$HOME${t#\~}" ;; esac
            case "$t" in /*) gb="$(cd -P -- "$t" 2>/dev/null && pwd -P)" ;; *) [ -n "$OLOK" ] || og_deny; gb="$(cd -P -- "$OCUR" 2>/dev/null && cd -P -- "$t" 2>/dev/null && pwd -P)" ;; esac
            case "$gb" in /*) gbs[$ngb]="$gb"; ngb=$((ngb+1)) ;; *) og_deny ;; esac
          done
          gcur="$OCUR"; [ -n "$OLOK" ] || gcur=""; galt="$OALT"           # galt：cd 還不存在的資料夾時原本的位置（兩個都看）
          OCUR="$gsc"; OLCUR="$gsl"; OLOK="$gsk"; OALT="$gsa"
          j=$((gsi+1)) ;;
        osascript)
          og_norm "$JOINED"
          { [ -n "$OG_HIT" ] || imatch "$OGN" '000_agent'; } && og_deny
          x=0
          shopt -s nocasematch 2>/dev/null
          while [ $x -lt $NPROOT ]; do [[ $OGN == *"${PROOT[$x]}"* ]] && { shopt -u nocasematch 2>/dev/null; og_deny; }; x=$((x+1)); done
          shopt -u nocasematch 2>/dev/null
          return 0 ;;
        *) return 0 ;;
      esac
      while [ $j -lt $SWN ]; do
        t="${SW[$j]}"; j=$((j+1))
        if [ -n "$opts" ]; then
          case "$t" in
            --) opts=""; continue ;;
            --keep|--stdout|--to-stdout) [ "$need" = keep ] && return 0; continue ;;
            --rm) [ "$need" = rm ] && ok=1; continue ;;
            --move) [ "$need" = zipm ] && ok=1; continue ;;
            --remove-files) [ "$need" = tarrm ] && ok=1; continue ;;
            --target-directory=*) hast=1; continue ;;
            --target-directory) hast=1; j=$((j+1)); continue ;;
            --pathspec-from-file*) [ "$b" = git ] && og_deny; continue ;;   # git rm／mv 從檔案讀路徑：看不到 → 擋
            --*) continue ;;
            -?*)
              case "$need" in
                keep) case "$t" in *[ck]*) return 0 ;; esac ;;
                zipm) case "$t" in *m*) ok=1 ;; esac ;;
              esac
              case "$b" in mv) case "$t" in *t) hast=1; j=$((j+1)) ;; *t*) hast=1 ;; esac ;; esac
              continue ;;
          esac
        fi
        args[$n]="$t"; n=$((n+1))
      done
      case "$need" in rm|zipm|tarrm) [ -n "$ok" ] || return 0 ;; esac
      [ -n "$skiplast" ] && [ -z "$hast" ] && [ $n -gt 1 ] && n=$((n-1))
      if [ "$b" = git ]; then
        # 第三輪：來源照「套用完所有 -C 之後」的位置解析，--work-tree／--git-dir 指到的位置也各看一次
        x=0; while [ $x -lt $n ]; do case "${args[$x]}" in :*) og_deny ;; esac; x=$((x+1)); done   # :/、:(top) 這類 pathspec：位置不是字面
        og_srcs_at "$gcur"                                        # gcur 空（不知道在哪）→ 相對來源一律擋
        [ -n "$galt" ] && og_srcs_at "$galt"
        x=0; while [ $x -lt $ngb ]; do og_srcs_at "${gbs[$x]}"; x=$((x+1)); done
      else
        x=0; while [ $x -lt $n ]; do og_src "${args[$x]}"; x=$((x+1)); done
      fi
      if [ "$b" = tar ]; then
        # 第三輪：tar 的 -C／--directory 照順序疊（-C a -C b ＝ a/b），後面的檔案相對當下的位置；
        #   值看不出位置（變數、萬用字元）、進不去 → 擋；短選項合併又帶 C（-cfC）分不出哪個值是資料夾 → 擋
        tc="$OCUR"; tk="$OLOK"; ta="$OALT"; x=$((i+1)); opts=1
        while [ $x -lt $SWN ]; do
          t="${SW[$x]}"; x=$((x+1)); v=""
          if [ -n "$opts" ]; then
            case "$t" in
              --) opts=""; continue ;;
              -C|--directory) v="${SW[$x]}"; x=$((x+1)) ;;
              --directory=*) v="${t#*=}" ;;
              --*) continue ;;
              -*C*) og_deny ;;
              -?*) continue ;;
            esac
          fi
          if [ -n "$v" ] || [ "$t" = -C ] || [ "$t" = --directory ] || [ "$t" = --directory= ]; then
            { [ -z "$v" ] || og_unsafe_loc "$v"; } && og_deny
            gsc="$OCUR"; gsl="$OLCUR"; gsk="$OLOK"; gsa="$OALT"
            OCUR="$tc"; OLCUR="$tc"; OLOK="$tk"; OALT="$ta"
            og_chdir "$v" 1 1 || og_deny
            tc="$OCUR"; tk=1; ta="$OALT"
            OCUR="$gsc"; OLCUR="$gsl"; OLOK="$gsk"; OALT="$gsa"
            continue
          fi
          gsc="$OCUR"; gsl="$OLCUR"; gsk="$OLOK"; gsa="$OALT"
          OCUR="$tc"; OLCUR="$tc"; OLOK="$tk"; OALT="$ta"
          og_src "$t"
          OCUR="$gsc"; OLCUR="$gsl"; OLOK="$gsk"; OALT="$gsa"
        done
      fi
      [ -n "$viax" ] && [ -n "$OG_HIT" ] && og_target ""
      return 0
    }

    # ---- 純 bash 解析出 tool_input.command（字串；或 Codex 可能給的字串陣列）----
    STR=""; NEXT=0; UNTERM=""
    read_json_string() {   # read_json_string <開頭雙引號的索引>：解碼字串放 STR、結束索引放 NEXT；沒收尾引號 → UNTERM=1
      # bash 3.2 從長字串取子字串（${JSON:p:n}）每次都要 O(整個字串長)，所以一次取一個小窗、在窗裡把跳脫字元處理完再取下一窗
      local p=$(( $1 + 1 )) w wl q r chunk e closed="" out=""
      while [ $p -lt $JN ] && [ -z "$closed" ]; do
        w="${JSON:$p:$WIN}"; wl=${#w}; q=0
        while [ $q -lt $wl ]; do
          r="${w:$q}"; chunk="${r%%[\"\\]*}"
          out="$out$chunk"; q=$((q+${#chunk}))
          [ $q -lt $wl ] || break
          if [ "${w:$q:1}" = '"' ]; then q=$((q+1)); closed=1; break; fi
          [ $((q+1)) -lt $wl ] || break                 # 反斜線剛好是窗的最後一個字：留到下一窗
          JESC=$((JESC+1)); [ $JESC -gt $MAX_JESC ] && { PLONG=1; closed=1; break; }   # 跳脫字元太多 → 太長
          e="${w:$((q+1)):1}"
          case "$e" in
            n) out="$out$NL" ;;
            t) out="$out$TAB" ;;
            r) out="$out$CR" ;;
            '"') out="$out\"" ;;
            '\') out="$out\\" ;;
            '/') out="$out/" ;;
            b|f) : ;;                               # 控制字元：丟掉（指令不會用到）
            *) out="$out$e" ;;                      # \u 上面已經擋掉了
          esac
          q=$((q+2))
        done
        p=$((p+q))
      done
      [ -n "$closed" ] || UNTERM=1
      STR="$out"; NEXT=$p
    }

    CMD=""; CMD_FOUND=""; CMD_ARR=""; NARR=0; CARR=(); BAL=""; BAD=""; PLONG=""; JCWD=""; JCWD_FOUND=""
    parse_json() {   # 走完整份 JSON；最外層一定是物件、收尾後不能再有東西、括號要配對
      local i=0 c depth=-1 j inarr=-1 fin="" ntok=0 w chunk nc
      local -a akind akey apend
      while [ $i -lt $JN ]; do
        w="${JSON:$i:$WIN}"; chunk="${w%%[\{\}\[\],:\"]*}"      # 空白、數字、true／false／null：整段略過
        if [ -n "$chunk" ]; then
          if [ -n "$fin" ] || [ $depth -lt 0 ]; then
            case "$chunk" in *[![:space:]]*) BAD=1; return 0 ;; esac
          fi
          i=$((i+${#chunk})); continue
        fi
        c="${w:0:1}"
        ntok=$((ntok+1)); [ $ntok -gt $MAX_PTOK ] && { PLONG=1; return 0; }
        [ -n "$fin" ] && { BAD=1; return 0; }
        if [ $depth -lt 0 ] && [ "$c" != '{' ]; then BAD=1; return 0; fi
        case "$c" in
          '{'|'[')
            depth=$((depth+1)); [ $depth -gt 64 ] && { BAD=1; return 0; }
            if [ "$c" = '{' ]; then akind[$depth]=obj; apend[$depth]=""; else akind[$depth]=arr; fi
            if [ $depth -gt 0 ]; then akey[$depth]="${apend[$((depth-1))]}"; else akey[$depth]=""; fi
            # tool_input.command 是陣列（Codex 可能這樣給：["bash","-lc","…"]）
            if [ "$c" = '[' ] && [ $depth -gt 0 ] && [ "${akey[$depth]}" = command ] \
               && [ "${akind[$((depth-1))]}" = obj ] && [ "${akey[$((depth-1))]}" = tool_input ] && [ $inarr -eq -1 ] && [ -z "$CMD_FOUND" ]; then
              inarr=$depth
            fi
            i=$((i+1)) ;;
          '}'|']')
            if [ "$c" = '}' ]; then [ "${akind[$depth]}" = obj ] || { BAD=1; return 0; }
            else [ "${akind[$depth]}" = arr ] || { BAD=1; return 0; }; fi
            if [ "$c" = ']' ] && [ $depth -eq $inarr ]; then CMD_FOUND=1; CMD_ARR=1; inarr=-2; fi
            depth=$((depth-1)); i=$((i+1))
            [ $depth -lt 0 ] && fin=1 ;;
          ',')
            [ "${akind[$depth]}" = obj ] && apend[$depth]=""
            i=$((i+1)) ;;
          ':') i=$((i+1)) ;;
          '"')
            read_json_string "$i"; i=$NEXT
            { [ -n "$UNTERM" ] || [ -n "$PLONG" ]; } && return 0
            j=$i; nc=""
            while [ $j -lt $JN ]; do
              w="${JSON:$j:$WIN}"; chunk="${w%%[![:space:]]*}"; j=$((j+${#chunk}))
              if [ ${#chunk} -lt ${#w} ]; then nc="${w:${#chunk}:1}"; break; fi
            done
            if [ "$nc" = ":" ] && [ "${akind[$depth]}" = obj ]; then
              apend[$depth]="$STR"          # 這是一個鍵
            elif [ $depth -eq $inarr ]; then
              CARR[$NARR]="$STR"; NARR=$((NARR+1))
            elif [ -z "$CMD_FOUND" ] && [ "${akind[$depth]}" = obj ] \
               && [ "${apend[$depth]}" = command ] && [ "${akey[$depth]}" = tool_input ]; then
              CMD="$STR"; CMD_FOUND=1       # 找到了，但繼續走完確認 JSON 沒被截斷
            elif [ $depth -eq 0 ] && [ "${apend[0]}" = cwd ] && [ -z "$JCWD_FOUND" ]; then
              JCWD="$STR"; JCWD_FOUND=1     # 最外層的 cwd（指令在哪個資料夾跑；push 要知道推的是哪個 repo）
            fi ;;
        esac
      done
      [ -n "$fin" ] && BAL=1
      return 0
    }

    trim() { T="$1"; T="${T#"${T%%[![:space:]]*}"}"; T="${T%"${T##*[![:space:]]}"}"; }
    lc() {   # lc <s>：轉小寫放 LC（bash 3.2 沒有 ${var,,}；只用內建 printf）；超過 64 字元的不轉（不會是要擋的指令名）
      local s="$1" i=0 n c o="" k oct
      n=${#s}                           # 不能寫在 local 同一行：bash 3.2 會先展開再指派，${#s} 會是 0
      if [ $n -gt 64 ]; then LC="$s"; return 0; fi
      while [ $i -lt $n ]; do
        c="${s:$i:1}"
        case "$c" in [A-Z]) printf -v k '%d' "'$c"; printf -v oct '%03o' $((k+32)); printf -v c "\\$oct" ;; esac
        o="$o$c"; i=$((i+1))
      done
      LC="$o"
    }
    imatch() {   # imatch <字串> <regex>：不分大小寫比對
      local r
      shopt -s nocasematch 2>/dev/null
      [[ $1 =~ $2 ]]; r=$?
      shopt -u nocasematch 2>/dev/null
      return $r
    }
    base_of() {   # base_of <字>：去掉路徑（/ 和 \ 都算）放 B；只看最後 256 字元（${s##*/} 在長字串上很慢）
      local s="$1"
      [ ${#s} -gt $WIN ] && s="${s:$(( ${#s} - WIN ))}"
      B="${s##*/}"; B="${B##*\\}"
    }
    # tw_at <起點>：在全域字串 TW_S（長度 TW_N）從起點取一個 shell 字（引號可以在字中間；'…' 原樣、"…" 裡只有 \$ \` \" \\ \換行 會跳脫、$'…'、引號外的 \），
    #   去掉引號後放 W，有沒有引號放 WQ，字結束的位置放 WEND（不複製整個字串：長字串上逐字切會很慢）
    tw_at() {
      local p="$1" w chunk c out="" hadq=""
      while [ $p -lt $TW_N ]; do
        w="${TW_S:$p:$WIN}"; chunk="${w%%[\"\'\\\$[:space:]]*}"
        out="$out$chunk"; p=$((p+${#chunk}))
        [ ${#chunk} -lt ${#w} ] || continue
        c="${TW_S:$p:1}"
        case "$c" in
          "'")
            hadq=1; p=$((p+1))
            while [ $p -lt $TW_N ]; do
              w="${TW_S:$p:$WIN}"; chunk="${w%%\'*}"; out="$out$chunk"; p=$((p+${#chunk}))
              if [ ${#chunk} -lt ${#w} ]; then p=$((p+1)); break; fi
            done ;;
          '"')
            hadq=1; p=$((p+1))
            while [ $p -lt $TW_N ]; do
              w="${TW_S:$p:$WIN}"; chunk="${w%%[\"\\]*}"; out="$out$chunk"; p=$((p+${#chunk}))
              [ ${#chunk} -lt ${#w} ] || continue
              if [ "${TW_S:$p:1}" = '"' ]; then p=$((p+1)); break; fi
              c="${TW_S:$((p+1)):1}"
              case "$c" in '$'|'`'|'"'|'\') out="$out$c" ;; "$NL") : ;; *) out="$out\\$c" ;; esac
              p=$((p+2))
            done ;;
          '$')
            if [ "${TW_S:$((p+1)):1}" = "$SQ" ]; then        # $'…'：反斜線跳脫下一個字（\x72 這種不解；當指令名時呼叫端直接擋）
              hadq=1; p=$((p+2))
              while [ $p -lt $TW_N ]; do
                w="${TW_S:$p:$WIN}"; chunk="${w%%[\'\\]*}"; out="$out$chunk"; p=$((p+${#chunk}))
                [ ${#chunk} -lt ${#w} ] || continue
                if [ "${TW_S:$p:1}" = "$SQ" ]; then p=$((p+1)); break; fi
                out="$out${TW_S:$((p+1)):1}"; p=$((p+2))
              done
            else
              out="$out\$"; p=$((p+1))
            fi ;;
          '\') c="${TW_S:$((p+1)):1}"; [ "$c" = "$NL" ] || out="$out$c"; p=$((p+2)) ;;
          *) break ;;                                       # 空白：這個字結束
        esac
      done
      [ $p -gt $TW_N ] && p=$TW_N
      W="$out"; WQ="$hadq"; WEND=$p
    }
    tw_skip() {   # tw_skip <位置>：跳過空白，結果放 WEND
      local p="$1" w chunk
      while [ $p -lt $TW_N ]; do
        w="${TW_S:$p:$WIN}"; chunk="${w%%[![:space:]]*}"; p=$((p+${#chunk}))
        [ ${#chunk} -lt ${#w} ] && break
      done
      WEND=$p
    }
    # take_word <字串>：取開頭一個字放 W／WQ，原文放 WRAW，剩下的（去掉開頭空白）放 WREST
    take_word() {
      local e
      TW_S="$1"; TW_N=${#1}
      tw_at 0; e=$WEND
      WRAW="${TW_S:0:$e}"
      tw_skip $e
      WREST="${TW_S:$WEND}"
    }

    requote() {   # requote <字>：包成單引號字串放 RQ（裡面的 ' 寫成 '\''）
      local s="$1" p=0 n w chunk out="'"
      n=${#s}
      while [ $p -lt $n ]; do
        w="${s:$p:$WIN}"; chunk="${w%%\'*}"; out="$out$chunk"; p=$((p+${#chunk}))
        if [ ${#chunk} -lt ${#w} ]; then out="$out'\\''"; p=$((p+1)); fi
      done
      RQ="$out'"
    }

    phys() {   # phys <路徑>：實體路徑放 PD；不存在或進不去 → return 1
      PD=""
      case "$1" in ''|*"$NL"*) return 1 ;; esac
      PD="$(cd -P -- "$1" 2>/dev/null && pwd -P)"
      case "$PD" in /*) return 0 ;; esac
      PD=""; return 1
    }
    in_proot() {   # in_proot <實體路徑>：在任何一個助理資料夾裡（含本身）→ return 0；不分大小寫（Mac 的檔案系統不分）
      local k=0 r p="$1" rc=1
      shopt -s nocasematch 2>/dev/null
      while [ $k -lt $NPROOT ]; do
        r="${PROOT[$k]}"; k=$((k+1))
        if [ "$r" = / ] || [[ $p == "$r" ]] || [[ $p == "$r"/* ]]; then rc=0; break; fi
      done
      shopt -u nocasematch 2>/dev/null
      return $rc
    }

    # repo_outside <實體路徑>：往上找 repo；找到、而且 git 資料夾（含 commondir）不在助理資料夾裡 → return 0
    repo_outside() {
      local d="$1" g="" l
      while :; do
        if [ -e "$d/.git" ]; then
          if [ -d "$d/.git" ]; then
            phys "$d/.git" || return 1; g="$PD"
          elif [ -f "$d/.git" ]; then
            l=""; IFS= read -r l < "$d/.git" 2>/dev/null; l="${l%$CR}"
            case "$l" in 'gitdir: '?*) l="${l#gitdir: }" ;; *) return 1 ;; esac
            case "$l" in /*) ;; *) l="$d/$l" ;; esac
            phys "$l" || return 1; g="$PD"
          else
            return 1
          fi
          break
        fi
        if [ -f "$d/HEAD" ] && [ -d "$d/objects" ] && [ -d "$d/refs" ]; then g="$d"; break; fi   # 位置本身就是 git 資料夾（bare repo）
        [ "$d" = / ] && return 1                                                            # 找不到 repo → 判斷不出來
        d="${d%/*}"; [ -n "$d" ] || d=/
      done
      in_proot "$g" && return 1
      if [ -e "$g/commondir" ]; then                                                       # worktree：真正的 repo 在 commondir
        l=""; IFS= read -r l < "$g/commondir" 2>/dev/null; l="${l%$CR}"
        [ -n "$l" ] || return 1
        case "$l" in /*) ;; *) l="$g/$l" ;; esac
        phys "$l" || return 1
        in_proot "$PD" && return 1
      fi
      return 0
    }

    # ---- 判斷指令用的小工具 ----
    TOKS=(); TOKN=0; SEGTOT=0; ITER=0; HD_SHELL=""; JOINED=""; CLOSE=0; LINE=""
    RE_ASSIGN='^[A-Za-z_][A-Za-z0-9_]*='
    RE_SHC='^-[A-Za-z]*c[A-Za-z]*$'
    RE_PSC='^-c(o|om|omm|omma|ommand)?$'
    RE_ALIAS_BAD='^(api|repo[[:space:]]+(delete|archive|rename|edit|sync))([[:space:]]|$)'
    tokenize() {   # tokenize <文字>：切成字（去掉引號）放 TOKS[0..TOKN-1]；字太多 → 太長
      local p
      TW_S="$1"; TW_N=${#1}
      TOKS=(); TOKN=0
      tw_skip 0; p=$WEND
      while [ $p -lt $TW_N ]; do
        tw_at $p
        [ $WEND -gt $p ] || break
        TOKS[$TOKN]="$W"; TOKN=$((TOKN+1))
        [ $TOKN -gt $MAX_WORDS ] && deny "$R_LONG"
        tw_skip $WEND; p=$WEND
      done
    }

    # ---- 指令在哪裡跑、助理資料夾在哪（git push、gh 判斷對象用）----
    PROOT=(); NPROOT=0; LOK=""; LCUR=""; PCUR=""; PD=""
    loc_init() {   # 助理資料夾 PROOT（CLAUDE_PROJECT_DIR、腳本往上三層、cwd）；指令跑的位置 LCUR／PCUR（LOK=1 表示知道在哪）
      local sd
      PROOT=(); NPROOT=0
      if [ -n "$CLAUDE_PROJECT_DIR" ] && phys "$CLAUDE_PROJECT_DIR"; then PROOT[$NPROOT]="$PD"; NPROOT=$((NPROOT+1)); fi
      sd="${0%/*}"; [ "$sd" = "$0" ] && sd=.
      if phys "$sd/../../.." && [ -d "$PD/000_Agent" ]; then PROOT[$NPROOT]="$PD"; NPROOT=$((NPROOT+1)); fi
      if [ $NPROOT -eq 0 ] && [ -n "$JCWD" ] && phys "$JCWD" && [ -d "$PD/000_Agent" ]; then PROOT[$NPROOT]="$PD"; NPROOT=$((NPROOT+1)); fi
      if [ -n "$JCWD" ]; then
        LCUR="$(cd -L -- "$JCWD" 2>/dev/null && pwd -L)"
        if phys "$LCUR"; then PCUR="$PD"; LOK=1; fi
      fi
      [ -n "${GIT_DIR+x}${GIT_WORK_TREE+x}${GIT_COMMON_DIR+x}" ] && LOK=""
      # 第 ⑨ 項自己的位置（第三輪）：cwd 沒給就用這支 hook 跑的資料夾；GIT_DIR 這類環境變數不影響（只跟 git push 有關）
      OCUR=""; OLCUR=""; OLOK=""; OALT=""
      if [ -n "$JCWD" ]; then OLCUR="$(cd -L -- "$JCWD" 2>/dev/null && pwd -L)"; else OLCUR="$(pwd -L 2>/dev/null)"; fi
      if phys "$OLCUR"; then OCUR="$PD"; OLOK=1; fi
      return 0
    }
    do_cd() {   # cd／pushd（SW[i]）：認得就更新 LCUR／PCUR，認不得 → LOK 空（之後要看位置的 push、gh 就當判斷不出）
      local k=$((i+1)) tk tgt="" cnt=0 phy="" opts=1 nl
      [ -n "$LOK" ] || return 0
      while [ $k -lt $SWN ]; do
        tk="${SW[$k]}"; k=$((k+1))
        if [ -n "$opts" ]; then
          case "$tk" in
            --) opts=""; continue ;;
            -P) phy=1; continue ;;
            -L) phy=""; continue ;;
            -e|-@) continue ;;
            -?*) LOK=""; return 0 ;;
          esac
        fi
        tgt="$tk"; cnt=$((cnt+1))
      done
      if [ $cnt -eq 0 ]; then tgt="$HOME"; cnt=1; fi
      [ $cnt -eq 1 ] || { LOK=""; return 0; }
      case "$tgt" in
        '~'|'~/'*) tgt="$HOME${tgt#\~}" ;;
        '$HOME'|'$HOME/'*) tgt="$HOME${tgt#\$HOME}" ;;
        '${HOME}'|'${HOME}/'*) tgt="$HOME${tgt#\$\{HOME\}}" ;;
      esac
      case "$tgt" in ''|-|*'$'*|*'~'*|*'*'*|*'?'*|*'['*|*'\'*|*"$NL"*|*"$CR"*|'+'*) LOK=""; return 0 ;; esac
      if [ -n "$phy" ]; then
        nl="$(cd -P -- "$PCUR" 2>/dev/null && cd -P -- "$tgt" 2>/dev/null && pwd -P)"
      else
        nl="$(cd -L -- "$LCUR" 2>/dev/null && cd -L -- "$tgt" 2>/dev/null && pwd -L)"
      fi
      if [ -n "$nl" ] && phys "$nl"; then LCUR="$nl"; PCUR="$PD"; else LOK=""; fi
      return 0
    }

    # ---- gh：對象是不是助理的備份 repo ----
    # 助理 repo 清單 GHB：每個助理資料夾（PROOT）的 000_Agent/.backup-repo 第一行（格式 <帳號>/<repo>；/ 開頭的本機路徑是測試用，不算），
    #   加上那個助理資料夾 .git/config 裡 url／pushurl 指到的 repo（寧可多認）。只用內建 read、最多讀 500 行；讀不到就當沒有。
    # gh_scope <api|rename|other> <從 A 的第幾個開始>：return 0 = 對象是助理 repo 或判斷不出來（擋）、return 1 = 確定是別的 repo（放行）。
    #   判斷順序：找不到助理資料夾 → 判斷不出來；環境或指令裡有 GH_REPO → 判斷不出來；
    #   任何參數裡出現助理的 <帳號>/<repo>、或整個參數就是助理 repo 的名字 → 助理；
    #   有指定 repo（-R／--repo、delete／archive／edit／sync 的位置參數、gh api 路徑的 repos/<帳號>/<repo>）→ 照名字比；看不懂（有 $、萬用字元…）→ 判斷不出來；
    #   gh repo rename 的位置參數是新名字、不是 repo，不拿來比；沒指定 repo → 看工作目錄（在助理資料夾裡〔或它的 repo、worktree〕、或不知道在哪 → 助理；往上沒有 repo → 別的）；
    #   gh api 的路徑不是 repos/<帳號>/<repo>（repositories/<id>、orgs/…、user…）→ 判斷不出來。
    #   帶值的選項預設吃掉下一個字（只有 gh_bool 列的才當開關）：認錯的話只會少認到位置參數，不會誤放行。
    GHB=(); NGHB=0; GHB_DONE=""; GREF=""; A=(); an=0
    gh_norm() {   # gh_norm <字>：網址、git@host:o/r、[HOST/]o/r、o/r、r → 放 GREF（o/r 或 r）；看不懂 → return 1
      local s="$1" r
      s="${s%$CR}"; trim "$s"; s="$T"
      case "$s" in ''|-*|*[\$\`\*\?\{\}\[\]]*|*[[:space:]]*) return 1 ;; esac
      case "$s" in
        *://*) s="${s#*://}"; s="${s#*@}" ;;
        *@*:*) s="${s#*@}"; s="${s%%:*}/${s#*:}" ;;
      esac
      s="${s%/}"; s="${s%.git}"; s="${s%/}"
      case "$s" in */*/*) r="${s##*/}"; s="${s%/*}"; s="${s##*/}/$r" ;; esac   # HOST/o/r、github.com/o/r → o/r
      [[ $s =~ ^([A-Za-z0-9._-]+/)?[A-Za-z0-9._-]+$ ]] || return 1
      GREF="$s"; return 0
    }
    gh_binit() {   # 讀助理 repo 清單（一次就好）
      local k=0 r l n
      [ -z "$GHB_DONE" ] || return 0
      GHB_DONE=1
      while [ $k -lt $NPROOT ]; do
        r="${PROOT[$k]}"; k=$((k+1))
        l=""
        if [ -f "$r/000_Agent/.backup-repo" ] && [ ! -L "$r/000_Agent/.backup-repo" ]; then
          IFS= read -r l < "$r/000_Agent/.backup-repo"
          case "$l" in /*|'') ;; *) gh_norm "$l" && { GHB[$NGHB]="$GREF"; NGHB=$((NGHB+1)); } ;; esac
        fi
        if [ -f "$r/.git/config" ]; then
          n=0; l=""
          while IFS= read -r l || [ -n "$l" ]; do
            n=$((n+1)); [ $n -gt 500 ] && break
            trim "$l"
            if imatch "$T" '^(url|pushurl)[[:space:]]*='; then
              l="${T#*=}"; gh_norm "$l" && { GHB[$NGHB]="$GREF"; NGHB=$((NGHB+1)); }
            fi
            l=""
          done < "$r/.git/config"
        fi
      done
      return 0
    }
    gh_is_agent_ref() {   # gh_is_agent_ref <o/r 或 r>：是助理 repo → return 0（不分大小寫；只有 r 時比 repo 名）
      local k=0 b rc=1
      shopt -s nocasematch 2>/dev/null
      while [ $k -lt $NGHB ]; do
        b="${GHB[$k]}"; k=$((k+1))
        case "$1" in
          */*) [[ $1 == "$b" ]] && { rc=0; break; } ;;
          *) [[ $1 == "${b##*/}" ]] && { rc=0; break; } ;;
        esac
      done
      shopt -u nocasematch 2>/dev/null
      return $rc
    }
    gh_mentions_agent() {   # gh_mentions_agent <字>：字裡出現助理的 o/r、或整個字就是助理 repo 的名字 → return 0
      local k=0 b rc=1
      shopt -s nocasematch 2>/dev/null
      while [ $k -lt $NGHB ]; do
        b="${GHB[$k]}"; k=$((k+1))
        case "$b" in */*) [[ $1 == *"$b"* ]] && { rc=0; break; } ;; esac
        [[ $1 == "${b##*/}" ]] && { rc=0; break; }
      done
      shopt -u nocasematch 2>/dev/null
      return $rc
    }
    gh_path_agent() {   # gh_path_agent <實體路徑>：在助理資料夾裡、或它所在的 repo 是助理的（含 worktree、gitdir 指進去）、或 repo 讀不懂 → return 0；往上沒有 repo → return 1
      local d="$1"
      in_proot "$d" && return 0
      repo_outside "$d" && return 1
      while :; do
        if [ -e "$d/.git" ] || { [ -f "$d/HEAD" ] && [ -d "$d/objects" ] && [ -d "$d/refs" ]; }; then return 0; fi
        [ "$d" = / ] && return 1
        d="${d%/*}"; [ -n "$d" ] || d=/
      done
    }
    gh_cwd_agent() {   # 沒指定 repo：看這個指令跑之前的位置；不知道在哪 → return 0
      [ -n "$LOK" ] || return 0
      gh_path_agent "$PCUR"
    }
    gh_bool() {   # gh_bool <選項>：確定是開關（不吃下一個字）→ return 0；其他選項一律當成會吃掉下一個字
      case "$1" in
        -y|--yes|--force|--paginate|--slurp|--include|-i|--silent|--verbose|--help|--accept-visibility-change-consequences|--delete-branch-on-merge|--enable-*|--allow-*) return 0 ;;
      esac
      return 1
    }
    gh_scope() {   # 用 A[0..an-1]
      local kind="$1" i="$2" k tk pf="" pos="" ep="" exp="" nofl="" rest o r
      [ $NPROOT -gt 0 ] || return 0
      gh_binit
      [ -n "${GH_REPO+x}" ] && return 0
      [[ $JOINED =~ GH_REPO ]] && return 0
      k=$i; while [ $k -lt $an ]; do gh_mentions_agent "${A[$k]}" && return 0; k=$((k+1)); done
      while [ $i -lt $an ]; do
        tk="${A[$i]}"; i=$((i+1))
        if [ -n "$pf" ]; then
          case "$pf" in
            -R|--repo) gh_norm "$tk" || return 0; gh_is_agent_ref "$GREF" && return 0; exp=1 ;;
          esac
          pf=""; continue
        fi
        if [ -z "$nofl" ]; then
          case "$tk" in
            --) nofl=1; continue ;;
            --repo=*) gh_norm "${tk#*=}" || return 0; gh_is_agent_ref "$GREF" && return 0; exp=1; continue ;;
            -R?*) gh_norm "${tk#-R}" || return 0; gh_is_agent_ref "$GREF" && return 0; exp=1; continue ;;
            --*=*) continue ;;
            -?*) gh_bool "$tk" || pf="$tk"; continue ;;
          esac
        fi
        [ -z "$pos" ] || continue
        pos=1
        case "$kind" in
          api) ep="$tk" ;;
          rename) : ;;
          *) gh_norm "$tk" || return 0; gh_is_agent_ref "$GREF" && return 0; exp=1 ;;
        esac
      done
      case "$kind" in
        api)
          if [ -n "$ep" ]; then
            case "$ep" in *://*) ep="${ep#*://}"; ep="${ep#*/}" ;; esac
            ep="${ep#/}"; ep="${ep#api/v3/}"
            case "$ep" in
              repos/*)
                rest="${ep#repos/}"; o="${rest%%/*}"; r="${rest#*/}"
                [ "$r" != "$rest" ] || return 0                          # 只有 repos/<帳號>：看不懂
                r="${r%%[/?#]*}"
                case "$o" in '{owner}') case "$r" in '{repo}') gh_cwd_agent && return 0; return 1 ;; esac ;; esac
                gh_norm "$o/$r" || return 0
                gh_is_agent_ref "$GREF" && return 0
                return 1 ;;
            esac
          fi
          return 0 ;;                                                    # repositories/<id>、orgs/…、user… 看不出對象 → 擋
        *)
          [ -n "$exp" ] && return 1
          gh_cwd_agent && return 0
          return 1 ;;
      esac
    }
    # gh_alias_bad <從 A 的第幾個開始>（A[i] 是 set／import／list…）：展開內容指到 api 或 repo delete／archive／rename／edit／sync、shell alias、import、從 stdin 讀 → return 0
    gh_alias_bad() {
      local i="$1" sub="" tk pos=0 ex="" hasex="" shell=""
      while [ $i -lt $an ]; do
        tk="${A[$i]}"; i=$((i+1))
        if [ -z "$sub" ]; then case "$tk" in -*) continue ;; *) sub="$tk"; continue ;; esac; fi
        case "$tk" in
          --shell|--shell=true|-s) shell=1 ;;
          -) pos=$((pos+1)); [ $pos -eq 2 ] && { ex="-"; hasex=1; } ;;
          -*) : ;;
          *) pos=$((pos+1)); [ $pos -eq 2 ] && { ex="$tk"; hasex=1; } ;;
        esac
      done
      case "$sub" in
        set)
          [ -n "$shell" ] && return 0
          [ -n "$hasex" ] || return 0                                   # 沒給展開內容：從 stdin 讀，看不到 → 擋
          [ "$ex" = - ] && return 0
          trim "$ex"
          case "$T" in '!'*) return 0 ;; esac                            # ! 開頭 = shell alias
          imatch "$T" "$RE_ALIAS_BAD" && return 0
          return 1 ;;
        import) return 0 ;;                                              # 從檔案或 stdin 匯入，看不到內容 → 擋
      esac
      return 1
    }
    # chk_gh：gh 在 SW[i]（process_seg 的位置）
    chk_gh() {
      local k=$((i+1)) grp="" sub="" gi=-1 si=-1 t j meth="" body="" ep="" u bad="" M
      A=(); an=0
      while [ $k -lt $SWN ]; do A[$an]="${SW[$k]}"; an=$((an+1)); k=$((k+1)); done
      k=0
      while [ $k -lt $an ]; do
        t="${A[$k]}"
        case "$t" in
          -R|--repo) k=$((k+1)) ;;                       # -R 的值不是子命令（gh -R o/r repo rename x、gh repo -R o/r rename x 都合法）
          -*) ;;
          *) if [ -z "$grp" ]; then grp="$t"; gi=$k; elif [ -z "$sub" ]; then sub="$t"; si=$k; break; fi ;;
        esac
        k=$((k+1))
      done
      case "$grp" in
        repo)
          # 把 repo 和子命令那兩個字拿掉，剩下的（含放在它們前面的 -R）整個交給 gh_scope 看
          local -a B; local nb=0
          k=0; while [ $k -lt $an ]; do if [ $k -ne $gi ] && [ $k -ne $si ]; then B[$nb]="${A[$k]}"; nb=$((nb+1)); fi; k=$((k+1)); done
          A=(); an=0; k=0; while [ $k -lt $nb ]; do A[$an]="${B[$k]}"; an=$((an+1)); k=$((k+1)); done
          case "$sub" in
            delete|archive) gh_scope other 0 && block "gh repo $sub" ;;
            rename) gh_scope rename 0 && block "gh repo rename" ;;
            edit)
              j=0
              while [ $j -lt $an ]; do
                case "${A[$j]}" in --visibility|--visibility=*) gh_scope other 0 && block "gh repo edit"; break ;; esac
                j=$((j+1))
              done ;;
            sync)
              j=0
              while [ $j -lt $an ]; do
                case "${A[$j]}" in --force) gh_scope other 0 && block "gh repo sync"; break ;; esac
                j=$((j+1))
              done ;;
          esac ;;
        alias)
          gh_alias_bad $((gi+1)) && block "gh alias" ;;
        api)
          # 找 endpoint（第一個不是選項、也不是選項值的字）、方法、有沒有帶內容（-f／-F／--input 會讓 gh 改用 POST）
          j=$((gi+1))
          while [ $j -lt $an ]; do
            t="${A[$j]}"; j=$((j+1))
            case "$t" in
              -X|--method) meth="${A[$j]}"; j=$((j+1)) ;;
              --method=*) meth="${t#*=}" ;;
              -X?*) meth="${t#-X}" ;;
              -f|-F|--field|--raw-field|--input) body=1; j=$((j+1)) ;;
              -f?*|-F?*|--field=*|--raw-field=*|--input=*) body=1 ;;
              -H|--header|--jq|-q|-t|--template|--cache|--hostname|-p|--preview|-R|--repo) j=$((j+1)) ;;
              -*) : ;;
              *) [ -n "$ep" ] || ep="$t" ;;
            esac
          done
          if [ -n "$meth" ]; then lc "$meth"; M="$LC"; elif [ -n "$body" ]; then M=post; else M=get; fi
          case "$M" in
            get|head) : ;;
            *)
              u="$ep"
              case "$u" in *://*) u="${u#*://}"; u="${u#*/}" ;; esac
              u="${u#/}"
              if [ "$u" = graphql ]; then
                # graphql 一律是 POST：只擋含 mutation 的、或內容從檔案／--input 讀（看不到內容）的
                j=$((gi+1))
                while [ $j -lt $an ]; do
                  t="${A[$j]}"; j=$((j+1))
                  imatch "$t" 'mutation' && bad=1
                  case "$t" in *=@*|@*|--input|--input=*) bad=1 ;; esac
                done
                [ -n "$bad" ] && block "gh api"
              else
                gh_scope api $((gi+1)) && block "gh api"
              fi ;;
          esac ;;
      esac
      return 0
    }

    # ---- git ----
    GP=(); NGP=0
    popt() {   # popt <字> <完整長選項> <最少幾個字>：字是完整選項的縮寫（git 認唯一縮寫；= 後面的值不算）→ return 0
      local t="${1%%=*}"
      [ ${#t} -ge $3 ] && [[ $2 == "$t"* ]]
    }
    # push_is_agent（用 chk_git 的 gdirs[0..cdn-1]、GP[0..NGP-1]）：推的是助理資料夾、或判斷不出推哪裡 → return 0（擋）
    push_is_agent() {
      local d x nd k=0
      [ $NPROOT -gt 0 ] || return 0
      [ -n "$LOK" ] || return 0
      d="$PCUR"
      while [ $k -lt $cdn ]; do
        x="${gdirs[$k]}"; k=$((k+1))
        [ -n "$x" ] || continue                                   # git -C "" 什麼都不做
        case "$x" in '~'|'~/'*) x="$HOME${x#\~}" ;; esac
        case "$x" in *'$'*|*'~'*|*'`'*|*'*'*|*'?'*|*'['*|*"$NL"*) return 0 ;; esac
        nd="$(cd -P -- "$d" 2>/dev/null && cd -P -- "$x" 2>/dev/null && pwd -P)"
        phys "$nd" || return 0
        d="$PD"
      done
      gh_path_agent "$d" && return 0
      k=0
      while [ $k -lt $NGP ]; do                                   # --git-dir／--work-tree／GIT_DIR／GIT_WORK_TREE
        x="${GP[$k]}"; k=$((k+1))
        case "$x" in '~'|'~/'*) x="$HOME${x#\~}" ;; esac
        case "$x" in ''|*'$'*|*'~'*|*'`'*|*'*'*|*'?'*|*'['*|*"$NL"*) return 0 ;; esac
        nd="$(cd -P -- "$d" 2>/dev/null && cd -P -- "$x" 2>/dev/null && pwd -P)"
        phys "$nd" || return 0
        gh_path_agent "$PD" && return 0
      done
      return 1
    }
    # chk_git：git 在 SW[i]（process_seg 的位置）。先跳過 git 自己的全域選項找子指令，再看子指令的參數
    chk_git() {
      local k=$((i+1)) t sub="" cdn=0 np=0 nl=0 short="" hasdd="" dd="" bad="" x
      local -a gdirs pos longs
      while [ $k -lt $SWN ]; do
        t="${SW[$k]}"
        case "$t" in
          -C) gdirs[$cdn]="${SW[$((k+1))]}"; cdn=$((cdn+1)); k=$((k+2)) ;;
          -c|--namespace|--super-prefix|--config-env) k=$((k+2)) ;;
          --git-dir|--work-tree) GP[$NGP]="${SW[$((k+1))]}"; NGP=$((NGP+1)); k=$((k+2)) ;;
          --git-dir=*|--work-tree=*) GP[$NGP]="${t#*=}"; NGP=$((NGP+1)); k=$((k+1)) ;;
          -*) k=$((k+1)) ;;
          *) sub="$t"; k=$((k+1)); break ;;
        esac
      done
      [ -n "$sub" ] || return 0
      while [ $k -lt $SWN ]; do
        t="${SW[$k]}"; k=$((k+1))
        if [ -n "$dd" ]; then pos[$np]="$t"; np=$((np+1)); continue; fi
        case "$t" in
          --) hasdd=1; dd=1 ;;
          --*) longs[$nl]="$t"; nl=$((nl+1)) ;;
          -?*) short="$short${t#-}" ;;
          *) pos[$np]="$t"; np=$((np+1)) ;;
        esac
      done
      case "$sub" in
        push)
          has_long --force 5 && bad=1
          has_long --delete 5 && bad=1
          has_long --mirror 5 && bad=1
          has_long --prune 5 && bad=1
          x=0; while [ $x -lt $nl ]; do case "${longs[$x]}" in --force-*) bad=1 ;; esac; x=$((x+1)); done
          { has_short f || has_short d; } && bad=1
          x=0; while [ $x -lt $np ]; do case "${pos[$x]}" in '+'*|':'*) bad=1 ;; esac; x=$((x+1)); done
          if push_is_agent; then block_push "git push"; fi
          [ -n "$bad" ] && block "git push" ;;
        reset) has_long --hard 4 && block "git reset" ;;
        clean)
          if has_short f || has_long --force 4; then
            if has_short n || has_long --dry-run 5; then :; else block "git clean"; fi
          fi ;;
        branch)
          has_short D && block "git branch"
          if { has_short d || has_long --delete 5; } && { has_short f || has_long --force 4; }; then block "git branch"; fi ;;
        stash) case "${pos[0]}" in drop|clear) block "git stash" ;; esac ;;
        checkout)
          if [ -n "$hasdd" ] || has_short f || has_long --force 4; then block "git checkout"; fi
          x=0; while [ $x -lt $np ]; do [ "${pos[$x]}" = . ] && block "git checkout"; x=$((x+1)); done ;;
        restore) block "git restore" ;;
        switch) if has_short f || has_long --force 4 || has_long --discard-changes 6; then block "git switch"; fi ;;
      esac
      return 0
    }
    has_long() {   # has_long <完整長選項> <最少幾個字>（找 chk_git 的 longs[0..nl-1]）
      local x=0
      while [ $x -lt $nl ]; do popt "${longs[$x]}" "$1" "$2" && return 0; x=$((x+1)); done
      return 1
    }
    has_short() { case "$short" in *"$1"*) return 0 ;; esac; return 1; }   # 所有短選項串在一起（-fd -x → fdx）

    # ---- find、shell、包裝器 ----
    sk_opts() {   # sk_opts <帶值的選項，用 | 隔開>：從 SW[i] 起跳過包裝器自己的選項（帶值的連值一起跳）
      local t
      while [ $i -lt $SWN ]; do
        t="${SW[$i]}"
        case "$t" in
          --) i=$((i+1)); return 0 ;;
          -*) case "|$1|" in *"|$t|"*) i=$((i+2)) ;; *) i=$((i+1)) ;; esac ;;
          *) return 0 ;;
        esac
      done
      return 0
    }
    chk_mv() {   # mv 在 SW[i]：照 0.5.61 的語意——沒帶 -n 一律擋、帶 -f 擋、任何參數是 /dev/null 擋；-n（沒 -f）放行；目的地是垃圾桶放行；光一個 mv 沒參數放行
      local j=$((i+1)) t rem c opts=1 tgt="" last="" hasn="" hasf=""
      [ $j -lt $SWN ] || [ -n "$viax" ] || return 0
      while [ $j -lt $SWN ]; do
        t="${SW[$j]}"; j=$((j+1))
        [ "$t" = /dev/null ] && block "mv"                   # 搬到 /dev/null＝丟掉：照 0.5.61 用一般危險訊息
        if [ -n "$opts" ]; then
          case "$t" in
            --) opts=""; continue ;;
            --target-directory=*) tgt="${t#*=}"; continue ;;
            --target-directory) tgt="${SW[$j]}"; j=$((j+1)); continue ;;
            --no-clobber) hasn=1; continue ;;
            --force) hasf=1; continue ;;
            --verbose|--interactive) continue ;;
            --*) block "mv" ;;                                # 不認得的長選項：看不懂目的地，照 0.5.61 用一般危險訊息擋
            -?*)
              rem="${t#-}"
              while [ -n "$rem" ]; do
                c="${rem:0:1}"; rem="${rem:1}"
                case "$c" in
                  n) hasn=1 ;;
                  f) hasf=1 ;;
                  t) if [ -n "$rem" ]; then tgt="$rem"; else tgt="${SW[$j]}"; j=$((j+1)); fi; rem="" ;;
                  S) [ -n "$rem" ] || j=$((j+1)); rem="" ;;   # -S 備份字尾
                esac
              done
              continue ;;
          esac
        fi
        last="$t"
      done
      [ -n "$tgt" ] || tgt="$last"
      [[ $tgt =~ $RE_TRASH ]] && return 0
      if [ -n "$hasn" ] && [ -z "$hasf" ]; then return 0; fi
      block_mv
    }
    chk_find() {   # find 在 SW[i]：-delete 擋；-exec／-execdir／-ok／-okdir 後面到 ; 或 + 為止當指令另外看
      local j=$((i+1)) t x cmd fp="$FIND_PROT" nst=0
      # 第 ⑨ 項：起點（第一個 - ( ! 開頭的字之前；沒寫起點＝.）是受保護路徑或它的上層 → -exec 裡的 {} 當受保護的來源
      while [ $j -lt $SWN ]; do
        t="${SW[$j]}"
        case "$t" in -*|'('|'!') break ;; esac
        og_anc_hit "$t" && FIND_PROT=1
        nst=$((nst+1)); j=$((j+1))
      done
      [ $nst -eq 0 ] && og_anc_hit . && FIND_PROT=1
      j=$((i+1))
      while [ $j -lt $SWN ]; do
        t="${SW[$j]}"; j=$((j+1))
        case "$t" in
          -delete) block "find -delete" ;;
          -exec|-execdir|-ok|-okdir)
            cmd=""
            while [ $j -lt $SWN ]; do
              x="${SW[$j]}"; j=$((j+1))
              if [ "$x" = ';' ] || [ "$x" = '+' ]; then break; fi
              requote "$x"; cmd="$cmd $RQ"
            done
            sub_scan "$cmd" $dep ;;
        esac
      done
      FIND_PROT="$fp"
      return 0
    }
    chk_shell() {   # sh／bash／zsh…（SW[i]）：-c 後面那個字串另外看；沒有 -c（從 stdin 讀）→ 後面的 heredoc 內容也要看
      local j=$((i+1)) t found="" k cmdstr=""
      while [ $j -lt $SWN ]; do
        t="${SW[$j]}"; j=$((j+1))
        case "$b" in
          cmd)
            lc "$t"
            case "$LC" in /c|/k) k=$j; while [ $k -lt $SWN ]; do cmdstr="$cmdstr${cmdstr:+ }${SW[$k]}"; k=$((k+1)); done; sub_scan "$cmdstr" $dep; found=1; break ;; esac ;;
          powershell|pwsh)
            lc "$t"
            if [[ $LC =~ $RE_PSC ]]; then k=$j; while [ $k -lt $SWN ]; do cmdstr="$cmdstr${cmdstr:+ }${SW[$k]}"; k=$((k+1)); done; sub_scan "$cmdstr" $dep; found=1; break; fi ;;
          *)
            if [[ $t =~ $RE_SHC ]]; then sub_scan "${SW[$j]}" $dep; found=1; break; fi ;;
        esac
      done
      [ -n "$found" ] || HD_SHELL=1
      return 0
    }

    # process_seg <一段> <深度>：一段指令（已經用 ; & | 換行 切開）。先看開頭是不是 > 檔案，再剝掉 VAR=val 和包裝器找到真正的指令名，再照指令名檢查
    process_seg() {   # 包一層：env -C 只改那一段的位置，這段看完還原（OENV 用 local，巢狀的 sh -c 不會蓋掉）
      local esc="$OCUR" esl="$OLCUR" esk="$OLOK" esa="$OALT" OENV=""
      process_seg_body "$@"
      if [ -n "$OENV" ]; then OCUR="$esc"; OLCUR="$esl"; OLOK="$esk"; OALT="$esa"; fi
      return 0
    }
    og_env_cd() {   # env -C <資料夾>（第三輪）：這一段的位置換過去（實體路徑）；看不懂 → 這一段不知道在哪
      OENV=1
      if [ -z "$1" ] || og_unsafe_loc "$1"; then OLOK=""; return 0; fi
      og_chdir "$1" 1 ""
      return 0
    }
    process_seg_body() {
      local seg="$1" dep="$2" i=0 t b rd tgt viax="" j cmdstr
      local -a SW
      local SWN=0
      trim "$seg"; seg="$T"
      [ -n "$seg" ] || return 0
      SEGTOT=$((SEGTOT+1)); [ $SEGTOT -gt $MAX_SEG ] && deny "$R_LONG"
      NGP=0
      case "$seg" in
        '>'*)                                   # 開頭就是 > 檔案（清空）；>>（附加）、>&（導到別的 fd）、> /dev/null 不算
          rd="${seg#>}"
          case "$rd" in
            '>'*|'&'*) ;;
            *) trim "$rd"; take_word "$T"; [ "$W" = /dev/null ] || block "redirect" ;;
          esac ;;
      esac
      [ -n "$OG_HIT" ] && og_redirs "$seg"     # 第 7 項：這段的轉向目的地
      tokenize "$seg"
      SWN=$TOKN; j=0
      while [ $j -lt $SWN ]; do SW[$j]="${TOKS[$j]}"; j=$((j+1)); done
      if [ "${SW[0]}" = ":" ]; then             # : > 檔案
        rd="${SW[1]}"
        case "$rd" in
          '>>'*|'>&'*) ;;
          '>'*) if [ "$rd" = '>' ]; then tgt="${SW[2]}"; else tgt="${rd#>}"; fi; [ "$tgt" = /dev/null ] || block "redirect" ;;
        esac
      fi
      case "${SW[0]}" in
        ':>>'*|':>&'*) ;;
        ':>'*) tgt="${SW[0]#:>}"; [ -n "$tgt" ] || tgt="${SW[1]}"; [ "$tgt" = /dev/null ] || block "redirect" ;;
      esac
      while [ $i -lt $SWN ]; do
        t="${SW[$i]}"
        if [[ $t =~ $RE_ASSIGN ]]; then
          case "$t" in GIT_DIR=*|GIT_WORK_TREE=*|GIT_COMMON_DIR=*) GP[$NGP]="${t#*=}"; NGP=$((NGP+1)) ;; esac
          i=$((i+1)); continue
        fi
        base_of "$t"; lc "$B"; b="$LC"
        case "$b" in *.exe) b="${b%.exe}" ;; esac
        case "$b" in
          if|then|elif|else|while|until|do|'!'|'{'|'}') i=$((i+1)); continue ;;
          'case') CASE_N=$((CASE_N+1)); return 0 ;;                 # 第三輪：case 的 a) 不是子殼（og_sub_pop 不還原）
          'esac') [ $CASE_N -gt 0 ] && CASE_N=$((CASE_N-1)); i=$((i+1)); continue ;;
          time|nohup|setsid|builtin) i=$((i+1)); sk_opts ""; continue ;;
          nice) i=$((i+1)); sk_opts "-n|--adjustment"; continue ;;
          ionice) i=$((i+1)); sk_opts "-c|-n|-p|-P|-u|--class|--classdata"; continue ;;
          stdbuf) i=$((i+1)); sk_opts "-i|-o|-e|--input|--output|--error"; continue ;;
          exec) i=$((i+1)); sk_opts "-a"; continue ;;
          sudo) i=$((i+1)); sk_opts "-u|-g|-C|-h|-p|-r|-t|-D|-R|-T|-U|--user|--group|--prompt|--host"; continue ;;
          doas) i=$((i+1)); sk_opts "-u|-C"; continue ;;
          timeout) i=$((i+1)); sk_opts "-s|-k|--signal|--kill-after"; i=$((i+1)); continue ;;
          command)
            case "${SW[$((i+1))]}" in -v|-V|-pv|-pV|-vp|-Vp) return 0 ;; esac    # 只是查路徑，不執行
            i=$((i+1)); sk_opts ""; continue ;;
          xargs)
            viax=1; i=$((i+1))
            sk_opts "-I|-n|-L|-P|-s|-d|-E|-a|-J|--max-args|--max-procs|--max-lines|--max-chars|--delimiter|--eof|--arg-file|--process-slot-var"
            continue ;;
          env)
            i=$((i+1))
            while [ $i -lt $SWN ]; do
              t="${SW[$i]}"
              case "$t" in
                -S|--split-string|--split-string=*)    # env -S '字串' 後面還有參數：env 會把它們接在字串後面一起執行
                  if [ "$t" = "-S" ] || [ "$t" = "--split-string" ]; then cmdstr="${SW[$((i+1))]}"; j=$((i+2)); else cmdstr="${t#*=}"; j=$((i+1)); fi
                  while [ $j -lt $SWN ]; do requote "${SW[$j]}"; cmdstr="$cmdstr $RQ"; j=$((j+1)); done
                  sub_scan "$cmdstr" $dep; i=$SWN ;;
                -C|--chdir) LOK=""; og_env_cd "${SW[$((i+1))]}"; i=$((i+2)) ;;   # env -C 換了資料夾：之後要看位置的（git push、gh）當判斷不出
                --chdir=*) LOK=""; og_env_cd "${t#*=}"; i=$((i+1)) ;;
                -C?*) LOK=""; og_env_cd "${t#-C}"; i=$((i+1)) ;;
                -[!-]*C*) LOK=""; OENV=1; OLOK=""; i=$((i+2)) ;;         # -iC dir 這類合併寫法：當不知道在哪
                -u|-P|--unset) i=$((i+2)) ;;
                --) i=$((i+1)); break ;;
                -*) i=$((i+1)) ;;
                *) break ;;
              esac
            done
            continue ;;
          *) break ;;
        esac
      done
      [ $i -lt $SWN ] || return 0
      if [ -n "$OG_HIT" ]; then                 # 第 7 項：會寫檔的指令看目的地；cd 進白名單或稽核紀錄的資料夾 → 之後的相對路徑都算
        og_cmd
        case "$b" in
          cd|pushd|chdir) j=$((i+1)); while [ $j -lt $SWN ]; do og_norm "${SW[$j]}"; imatch "$OGN" "$RE_OG_TGT" && OG_CD=1; j=$((j+1)); done ;;
        esac
      fi
      og_move                                   # 第 ⑨ 項：搬走、丟垃圾桶、刪掉、改權限的來源（不看 OG_HIT）
      case "$b" in
        rm|rmdir|unlink|shred|srm|truncate|dd|mkfs|mkfs.*|remove-item|del|erase|rd)
          # 光一個指令名沒帶任何參數什麼都刪不到（`rm` 寫在文字裡的反引號）→ 放行；xargs 後面的參數是餵進去的，不算光一個
          if [ $((i+1)) -lt $SWN ] || [ -n "$viax" ]; then block "${b%%.*}"; fi ;;
        mv) chk_mv ;;
        find) chk_find ;;
        rsync)
          j=$((i+1))
          while [ $j -lt $SWN ]; do
            case "${SW[$j]}" in --del|--del=*|--delete*|--remove-source-files|--remove-sent-files) block "rsync" ;; esac
            j=$((j+1))
          done ;;
        git) chk_git ;;
        gh) chk_gh ;;
        cd|pushd|chdir) og_cd; do_cd ;;
        popd) og_cd; LOK="" ;;
        sh|bash|zsh|dash|ksh|ash|csh|tcsh|fish|powershell|pwsh|cmd) chk_shell ;;
        eval)
          j=$((i+1)); cmdstr=""
          while [ $j -lt $SWN ]; do cmdstr="$cmdstr${cmdstr:+ }${SW[$j]}"; j=$((j+1)); done
          sub_scan "$cmdstr" $dep ;;
      esac
      return 0
    }

    # ---- 切段 ----
    # sub_scan <文字> <深度>：另外看一段會被執行的字串（sh -c 的字串、eval、$( )、find -exec…）；裡面 cd 改的位置、heredoc 旗標看完還原
    sub_scan() {
      local sl="$LCUR" sp="$PCUR" so="$LOK" sh="$HD_SHELL"
      local oc="$OCUR" ol="$OLCUR" ok="$OLOK" oa="$OALT" osn=$OSN opn=$OPN cn=$CASE_N
      scan_cmd "$1" $(($2+1))
      LCUR="$sl"; PCUR="$sp"; LOK="$so"; HD_SHELL="$sh"
      OCUR="$oc"; OLCUR="$ol"; OLOK="$ok"; OALT="$oa"; OSN=$osn; OPN=$opn; CASE_N=$cn
      return 0
    }
    find_close() {   # find_close <文字> <起點（$( 之後的第一個字）>：配對的 ) 的位置放 CLOSE（只認引號、反斜線）；找不到 → CLOSE=文字長度
      local s="$1" p="$2" n d=1 w chunk c q dl rest after
      n=${#s}
      while [ $p -lt $n ]; do
        w="${s:$p:$WIN}"; chunk="${w%%[()\'\"\\<]*}"; p=$((p+${#chunk}))
        [ ${#chunk} -lt ${#w} ] || continue
        c="${s:$p:1}"
        case "$c" in
          '<')
            # heredoc（<<'EOF'、<<EOF、<<-EOF）：內容整段跳過，免得裡面不成對的 ) 或引號把 $( ) 提早結束（git commit -m "$(cat <<'EOF' … EOF)"）
            if [ "${s:$((p+1)):1}" = '<' ] && [ "${s:$((p+2)):1}" != '<' ]; then
              q=$((p+2)); [ "${s:$q:1}" = '-' ] && q=$((q+1))
              while [ "${s:$q:1}" = ' ' ] || [ "${s:$q:1}" = "$TAB" ]; do q=$((q+1)); done
              w="${s:$q:$WIN}"
              case "${w:0:1}" in
                "$SQ") w="${w:1}"; dl="${w%%\'*}" ;;
                "$DQ") w="${w:1}"; dl="${w%%\"*}" ;;
                '\') w="${w:1}"; dl="${w%%[[:space:];|&<>()\'\"\\\$\`]*}" ;;
                *) dl="${w%%[[:space:];|&<>()\'\"\\\$\`]*}" ;;
              esac
              if [ -n "$dl" ] && [ ${#dl} -lt $WIN ] && [[ ! $dl =~ ^[0-9] ]]; then   # $((1<<2)) 的 << 後面是數字，不是 heredoc
                rest="${s:$q}"; after="${rest#*"$NL$dl$NL"}"
                if [ "$after" != "$rest" ]; then p=$((n-${#after})); continue; fi
                p=$n; continue                                     # 找不到結束行：整段當 heredoc 內容
              fi
            fi
            p=$((p+1)) ;;
          '(') d=$((d+1)); p=$((p+1)) ;;
          ')') d=$((d-1)); if [ $d -eq 0 ]; then CLOSE=$p; return 0; fi; p=$((p+1)) ;;
          "'")
            p=$((p+1))
            while [ $p -lt $n ]; do
              w="${s:$p:$WIN}"; chunk="${w%%\'*}"; p=$((p+${#chunk}))
              if [ ${#chunk} -lt ${#w} ]; then p=$((p+1)); break; fi
            done ;;
          '"')
            p=$((p+1))
            while [ $p -lt $n ]; do
              w="${s:$p:$WIN}"; chunk="${w%%[\"\\]*}"; p=$((p+${#chunk}))
              [ ${#chunk} -lt ${#w} ] || continue
              if [ "${s:$p:1}" = '"' ]; then p=$((p+1)); break; fi
              p=$((p+2))
            done ;;
          '\') p=$((p+2)) ;;
        esac
      done
      CLOSE=$n
      return 0
    }
    find_bt() {   # find_bt <文字> <起點（反引號之後）>：下一個沒被跳脫的反引號的位置放 CLOSE；找不到 → 文字長度
      local s="$1" p="$2" n w chunk
      n=${#s}
      while [ $p -lt $n ]; do
        w="${s:$p:$WIN}"; chunk="${w%%[\`\\]*}"; p=$((p+${#chunk}))
        [ ${#chunk} -lt ${#w} ] || continue
        if [ "${s:$p:1}" = '`' ]; then CLOSE=$p; return 0; fi
        p=$((p+2))
      done
      CLOSE=$n
      return 0
    }
    scan_subs() {   # scan_subs <文字> <深度>：只抽出 $( ) 和反引號來看（沒加引號的 heredoc 內容：shell 會展開裡面的 $( )）
      local s="$1" dep="$2" n p=0 w chunk c inner
      n=${#s}
      while [ $p -lt $n ]; do
        ITER=$((ITER+1)); [ $ITER -gt $MAX_ITER ] && deny "$R_LONG"
        w="${s:$p:$WIN}"; chunk="${w%%[\\\$\`]*}"; p=$((p+${#chunk}))
        [ ${#chunk} -lt ${#w} ] || continue
        c="${s:$p:1}"
        case "$c" in
          '\') p=$((p+2)) ;;
          '$')
            if [ "${s:$((p+1)):1}" = '(' ]; then
              find_close "$s" $((p+2)); inner="${s:$((p+2)):$((CLOSE-p-2))}"
              sub_scan "$inner" $dep; p=$((CLOSE+1))
            else p=$((p+1)); fi ;;
          '`')
            find_bt "$s" $((p+1)); inner="${s:$((p+1)):$((CLOSE-p-1))}"
            sub_scan "$inner" $dep; p=$((CLOSE+1)) ;;
        esac
      done
      return 0
    }
    rd_line() {   # 從 scan_cmd 的 s（長度 n）的 p 讀一行放 LINE，p 移到下一行開頭；沒讀到換行就到結尾
      local w chunk
      LINE=""
      while [ $p -lt $n ]; do
        w="${s:$p:$WIN}"; chunk="${w%%"$NL"*}"; LINE="$LINE$chunk"; p=$((p+${#chunk}))
        if [ ${#chunk} -lt ${#w} ]; then p=$((p+1)); return 0; fi
      done
      return 0
    }
    seg_end() { process_seg "$out" "$dep"; out=""; }   # 給 scan_cmd 用（動態範圍：直接用 scan_cmd 的 out、dep）
    # scan_cmd <文字> <深度>：照 shell 的引號規則只在引號外的 ; & | ( ) 換行 切段，一段一段交給 process_seg。
    #   引號裡的 $( ) 和反引號（雙引號裡會執行）抽出來另外看、原位換成 $_；單引號裡的字不看；# 開頭的註解不看；
    #   heredoc 內容在換行之後讀：沒加引號的只看裡面的 $( )；餵給 sh／bash（沒帶 -c）的整段當指令看；其他不看。
    scan_cmd() {
      local s="$1" dep="$2" n p=0 w chunk c out="" st="" inner nh=0 k body nx pc q dl hq ht nxt l2
      local -a hdl hquo htab
      n=${#s}
      [ $dep -le $MAX_DEPTH ] || deny "$R_LONG"
      while [ $p -lt $n ]; do
        ITER=$((ITER+1)); [ $ITER -gt $MAX_ITER ] && deny "$R_LONG"
        case "$st" in
          S)
            w="${s:$p:$WIN}"; chunk="${w%%\'*}"; out="$out$chunk"; p=$((p+${#chunk}))
            [ ${#chunk} -lt ${#w} ] || continue
            out="$out'"; p=$((p+1)); st=""; continue ;;
          A)
            w="${s:$p:$WIN}"; chunk="${w%%[\'\\]*}"; out="$out$chunk"; p=$((p+${#chunk}))
            [ ${#chunk} -lt ${#w} ] || continue
            if [ "${s:$p:1}" = "$SQ" ]; then out="$out'"; p=$((p+1)); st=""; else out="$out${s:$p:2}"; p=$((p+2)); fi
            continue ;;
          D)
            w="${s:$p:$WIN}"; chunk="${w%%[\"\\\$\`]*}"; out="$out$chunk"; p=$((p+${#chunk}))
            [ ${#chunk} -lt ${#w} ] || continue
            c="${s:$p:1}"
            case "$c" in
              '"') out="$out\""; p=$((p+1)); st="" ;;
              '\') out="$out${s:$p:2}"; p=$((p+2)) ;;
              '$')
                if [ "${s:$((p+1)):1}" = '(' ]; then
                  find_close "$s" $((p+2)); inner="${s:$((p+2)):$((CLOSE-p-2))}"
                  sub_scan "$inner" $dep; out="$out\$_"; p=$((CLOSE+1))
                else out="$out\$"; p=$((p+1)); fi ;;
              '`')
                find_bt "$s" $((p+1)); inner="${s:$((p+1)):$((CLOSE-p-1))}"
                sub_scan "$inner" $dep; out="$out\$_"; p=$((CLOSE+1)) ;;
            esac
            continue ;;
        esac
        w="${s:$p:$WIN}"; chunk="${w%%[;&|()\`\'\"\\\$#<$NL$CR]*}"
        out="$out$chunk"; p=$((p+${#chunk}))
        [ ${#chunk} -lt ${#w} ] || continue
        c="${s:$p:1}"
        case "$c" in
          "'") out="$out'"; p=$((p+1)); st=S ;;
          '"') out="$out\""; p=$((p+1)); st=D ;;
          '\')
            [ "${s:$((p+1)):1}" = "$NL" ] || out="$out${s:$p:2}"
            p=$((p+2)) ;;
          '$')
            nx="${s:$((p+1)):1}"
            if [ "$nx" = '(' ]; then
              find_close "$s" $((p+2)); inner="${s:$((p+2)):$((CLOSE-p-2))}"
              sub_scan "$inner" $dep; out="$out\$_"; p=$((CLOSE+1))
            elif [ "$nx" = "$SQ" ]; then out="$out\$'"; p=$((p+2)); st=A
            else out="$out\$"; p=$((p+1)); fi ;;
          '`')
            find_bt "$s" $((p+1)); inner="${s:$((p+1)):$((CLOSE-p-1))}"
            sub_scan "$inner" $dep; out="$out\$_"; p=$((CLOSE+1)) ;;
          '#')
            case "$out" in
              ''|*[[:space:]])                       # 字的開頭才是註解：到換行為止都不看
                while [ $p -lt $n ]; do
                  w="${s:$p:$WIN}"; chunk="${w%%"$NL"*}"; p=$((p+${#chunk}))
                  [ ${#chunk} -lt ${#w} ] && break
                done ;;
              *) out="$out#"; p=$((p+1)) ;;
            esac ;;
          '<')
            if [ "${s:$((p+1)):1}" != '<' ]; then out="$out<"; p=$((p+1)); continue; fi
            if [ "${s:$((p+2)):1}" = '<' ]; then out="$out<<<"; p=$((p+3)); continue; fi   # here-string：照一般文字
            q=$((p+2)); ht=""; hq=""
            if [ "${s:$q:1}" = '-' ]; then ht=1; q=$((q+1)); fi
            while [ "${s:$q:1}" = ' ' ] || [ "${s:$q:1}" = "$TAB" ]; do q=$((q+1)); done
            c="${s:$q:1}"
            case "$c" in
              "$SQ"|"$DQ")
                w="${s:$((q+1)):$WIN}"; dl="${w%%"$c"*}"
                if [ ${#dl} -ge ${#w} ]; then dl=""; else hq=1; q=$((q+${#dl}+2)); fi ;;
              '\')
                w="${s:$((q+1)):$WIN}"; dl="${w%%[[:space:];|&<>()\'\"\\\$\`]*}"; hq=1; q=$((q+1+${#dl})) ;;
              *)
                w="${s:$q:$WIN}"; dl="${w%%[[:space:];|&<>()\'\"\\\$\`]*}"; q=$((q+${#dl})) ;;
            esac
            nxt="${s:$q:1}"
            case "$nxt" in ''|' '|"$TAB"|"$NL"|"$CR"|';'|'&'|'|'|'<'|'>'|'('|')') ;; *) dl="" ;; esac   # E"OF"、EOF'x' 這種混寫：看不懂，照一般文字
            case "$dl" in *[\'\"\\\$\`[:space:]]*) dl="" ;; esac
            if [ -z "$dl" ]; then out="$out<<"; p=$((p+2)); continue; fi
            hdl[$nh]="$dl"; hquo[$nh]="$hq"; htab[$nh]="$ht"; nh=$((nh+1))
            out="$out "; p=$q ;;
          '&')
            nx="${s:$((p+1)):1}"; pc="${out: -1}"
            if [ "$pc" = '>' ] || [ "$pc" = '<' ] || [ "$nx" = '>' ]; then out="$out&"; p=$((p+1))   # 2>&1、>&2、&>f 的 & 不是分隔
            else seg_end; p=$((p+1)); fi ;;
          ';'|'|') seg_end; p=$((p+1)) ;;
          '(') seg_end; og_sub_push; p=$((p+1)) ;;                 # 子殼：記下進去前的位置（第 ⑨ 項）
          ')') seg_end; og_sub_pop; p=$((p+1)) ;;
          "$NL")
            seg_end; p=$((p+1))
            if [ $nh -gt 0 ]; then
              k=0
              while [ $k -lt $nh ]; do
                dl="${hdl[$k]}"; body=""
                while [ $p -lt $n ]; do
                  rd_line
                  l2="$LINE"
                  [ -n "${htab[$k]}" ] && l2="${l2#"${l2%%[!$TAB]*}"}"
                  l2="${l2%$CR}"
                  [ "$l2" = "$dl" ] && break
                  body="$body$LINE$NL"
                done
                if [ -n "$HD_SHELL" ]; then sub_scan "$body" $dep
                elif [ -z "${hquo[$k]}" ]; then scan_subs "$body" $dep; fi
                k=$((k+1))
              done
              nh=0
            fi
            HD_SHELL="" ;;
          "$CR") out="$out "; p=$((p+1)) ;;
        esac
      done
      seg_end
      return 0
    }

    pretool_main() {
      local k el joined
      JSON="$(cat)"                       # 讀 stdin 全部
      JSON="${JSON#$'\xef\xbb\xbf'}"      # 去掉 UTF-8 BOM
      [ -n "$JSON" ] || deny "$R_READ"
      [[ $JSON =~ $RE_U ]] && deny "$R_ESC"
      # Codex 的 apply_patch（改檔工具）：內容有「*** Delete File:」、或動到安全檔 就擋，其他放行
      if [[ $JSON =~ $RE_AP ]]; then
        AP_LOG=1                          # log 只記「apply_patch」，不記 patch 內容
        [[ $JSON =~ $RE_DEL ]] && deny "$R_PATCH"
        imatch "$JSON" "$RE_PROT" && deny "$R_PROT"
        allow
      fi
      [ ${#JSON} -le $MAX_JSON ] || deny "$R_LONG"
      JN=${#JSON}
      parse_json
      [ -n "$PLONG" ] && deny "$R_LONG"
      # 解析沒完成（壞掉、截斷、字串沒收尾）或找不到 command → 擋（能到這裡的只有 Bash／shell 這類工具，一定要有 command）
      if [ -n "$BAD" ] || [ -z "$BAL" ] || [ -n "$UNTERM" ] || [ -z "$CMD_FOUND" ]; then deny "$R_READ"; fi
      if [ -n "$CMD_ARR" ]; then
        [ $NARR -le $MAX_WORDS ] || deny "$R_LONG"
        # 陣列：每個元素包成單引號接起來當一條指令看（["bash","-lc","rm x"] → 'bash' '-lc' 'rm x'）
        k=0; joined=""
        while [ $k -lt $NARR ]; do
          el="${CARR[$k]}"
          requote "$el"; joined="$joined${joined:+ }$RQ"
          k=$((k+1))
        done
      else
        joined="$CMD"
      fi
      JOINED="$joined"
      [ ${#joined} -le $MAX_CMD ] || deny "$R_LONG"
      prot_outbound "$joined"
      loc_init
      og_init_prot
      scan_cmd "$joined" 0
      allow
    }
    pretool_main
    ) 2>/dev/null
exit 0
# buddyos safety-gate: end of file
