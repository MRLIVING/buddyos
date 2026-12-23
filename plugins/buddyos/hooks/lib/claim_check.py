#!/usr/bin/python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# claim_check.py：claim-check.sh（Stop hook「回覆前檢查關卡」）的判斷本體。
# 只用標準庫；不叫模型、不上網、不寫檔（只有環境變數 CLAIM_CHECK_DEBUG=<檔案路徑> 時才把判斷結果追加到那個檔）。
# 任何錯誤都放行（印空字串、exit 0）。
#
# 擋兩種（要開哪種看 CLAIM_CHECK_MODE，預設只開 (b) 英文）：
#   (a) 狀態話：回覆裡講「修好了／已記到／找不到／不一致／是…造成的」這類狀態，
#       但從「最後一則真人訊息」之後，這一輪一次工具都沒用（含派 agent）。
#       → 預設關（程式碼保留）。2026-10-29 離線測過誤擋太多：關鍵字版擋不到基準 9 筆（0/9）、正常回覆誤擋 5/60；
#         改叫小模型判斷誤擋 38～54/60。離線測試紀錄在
#         repo test-runs/2026-10-29/claim-check、claim-check-llm（只留本機）。
#   (b) 英文：扣掉程式碼區塊、行內 code、網址、路徑、指令後，中文字比例低於門檻。
#       → 預設開（離線：該擋 6/6、不該擋 60 筆誤擋 0）。
# 放行：stop_hook_active=true（這輪已擋過一次）、子 agent（stdin 有 agent_id）、
#       排程對話（對話第一則使用者訊息開頭是 <scheduled-task，或這一輪是排程叫醒的）。
#
# 可調參數（環境變數，給離線測試用；正式用預設值）：
#   CLAIM_CHECK_MODE   = english（預設）| claim | both   只開英文／只開狀態話／兩種都開
#   CLAIM_CHECK_TIER   = strict（預設）| broad   狀態話清單要不要含「沒有／不能／無法」這類常見字
#   CLAIM_CHECK_MIN    = 1（預設）                 至少幾句狀態話才擋
#   CLAIM_CHECK_ZH     = 0.3（預設）               中文字比例低於這個值算「幾乎都是英文」
#   CLAIM_CHECK_ZH_MIN = 20（預設）                扣完程式碼後字數（中文字＋英文字母/4）少於這個值不檢查英文

import json, os, re, sys

# ---------- 參數 ----------
def _f(name, default):
    try:
        return float(os.environ.get(name, default))
    except Exception:
        return float(default)

TIER = os.environ.get('CLAIM_CHECK_TIER', 'strict')
MIN_HITS = int(_f('CLAIM_CHECK_MIN', 1))
ZH_THRESHOLD = _f('CLAIM_CHECK_ZH', 0.3)
ZH_MIN_UNITS = _f('CLAIM_CHECK_ZH_MIN', 20)
MODE = os.environ.get('CLAIM_CHECK_MODE', 'english')   # 預設只開英文；狀態話預設關（見檔頭）

# ---------- 狀態話清單 ----------
# strict：說「做完了／確認過」或「確定沒有／不一致／原因是」這類，一說出口就等於宣稱查過的話。
STRICT = [
    # 做完、改好（這一輪沒用工具卻說做完，幾乎一定是沒做或憑前幾輪記憶）
    '修好了', '已修好', '修正好了', '已上線', '上線了', '已記到', '記好了', '已經記下', '已記下',
    '已寄出', '已寄', '寄出了', '寄出去了', '已發出', '發出去了', '已送出', '送出了',
    '做完了', '已做完', '已完成', '改好了', '已改好', '已更新', '更新好了', '已部署', '部署好了',
    '已刪除', '刪好了', '已搬', '搬好了', '裝好了', '已安裝', '設定好了', '建好了', '已建立',
    '測過了', '驗過了', '已驗證', '驗證過', '驗完了', '確認過', '檢查過', '我查過', '查過了', '我看過',
    # 確定沒有、對不上
    '找不到', '叫不到', '搜不到', '查不到', '讀不到', '打不開', '不存在', '不一致', '對不上',
    '還沒做', '還沒發', '還沒寄', '還沒上線', '沒有做', '沒有發',
    # 原因
    '造成的', '導致的', '原因是', '是因為',
]
# broad：再加上日常也很常用、誤擋風險高的字
BROAD_EXTRA = ['沒有', '不能', '無法', '做不到', '辦不到', '沒辦法', '不支援', '不會', '不一樣']

# 句子裡有這些字 → 這句是保留、推測、問句、引用或規則說明，不算狀態話
HEDGE = [
    '還沒查', '要查', '沒查', '先查', '去查', '待查', '再查', '查一下', '沒驗', '還沒驗', '待驗', '要驗', '先驗',
    '不確定', '不知道', '推測', '猜', '可能', '應該', '也許', '大概', '似乎', '好像', '看起來', '多半',
    '待確認', '要確認', '先確認', '如果', '假如', '若是', '萬一', '是否', '嗎', '？', '?', '會不會', '是不是',
    '有沒有', '能不能', '可不可以', '要不要', '理解成', '你說', '你剛', '你問', '規定', '規則', '不要', '別',
    '就會', '才會', '的話', '之後', '以後', '下次', '每次', '一律', '例如', '比方', '像是',
    '前幾輪', '上一輪', '前面', '剛才', '稍早', '之前', '上次', '早上', '昨天',
]

QUOTE_PAIRS = [('「', '」'), ('『', '』'), ('“', '”'), ('"', '"')]


def _strip_code(text):
    t = re.sub(r'```.*?```', ' ', text, flags=re.S)          # 程式碼區塊
    t = re.sub(r'```.*$', ' ', t, flags=re.S)                # 沒關的區塊
    t = re.sub(r'`[^`\n]*`', ' ', t)                         # 行內 code
    t = re.sub(r'https?://\S+', ' ', t)                      # 網址
    t = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', t)           # markdown 連結只留字
    return t


def _strip_quotes(s):
    for a, b in QUOTE_PAIRS:
        if a == b:
            s = re.sub(re.escape(a) + r'[^' + re.escape(a) + r'\n]*' + re.escape(b), ' ', s)
        else:
            s = re.sub(re.escape(a) + r'[^' + re.escape(b) + r'\n]*' + re.escape(b), ' ', s)
    return s


def find_claims(text, human_text=''):
    """回傳 [(狀態話, 句子)]；已排除程式碼、引號內、引用區塊、保留語氣、跟使用者原話重複的句子。"""
    phrases = STRICT + (BROAD_EXTRA if TIER == 'broad' else [])
    t = _strip_code(text)
    lines = []
    for ln in t.split('\n'):
        s = ln.strip()
        if s.startswith('>'):            # 引用區塊（常是使用者原話或別人的文字）
            continue
        if s.startswith('|'):            # 表格列（多半是清單、說明、對照，不是這一輪的狀態回報）
            continue
        lines.append(ln)
    t = _strip_quotes('\n'.join(lines))
    sents = [x for x in re.split(r'[。！!；;\n]+', t) if x.strip()]
    hs = re.sub(r'\s+', '', human_text or '')
    hits = []
    for s in sents:
        ss = s.strip()
        if any(h in ss for h in HEDGE):
            continue
        for p in phrases:
            idx = ss.find(p)
            if idx < 0:
                continue
            # 跟使用者原話重複（前後各取 4 字比對）→ 是引用，不算
            ctx = re.sub(r'\s+', '', ss[max(0, idx - 4): idx + len(p) + 4])
            if hs and len(ctx) >= 4 and ctx in hs:
                continue
            hits.append((p, ss[:80]))
            break
    return hits


CJK_RE = re.compile(r'[㐀-䶿一-鿿豈-﫿]')
LATIN_RE = re.compile(r'[A-Za-z]')


def zh_ratio(text):
    """回傳 (中文比例, 計算單位數)。英文以「字母數/4」約當一個詞，跟一個中文字等重。"""
    t = _strip_code(text)
    t = re.sub(r'\S*[/\\]\S*', ' ', t)                       # 路徑、含斜線的東西
    t = re.sub(r'\S+\.(md|py|sh|js|ts|json|html|css|txt|yml|yaml|toml|csv|jsonl|plist|env)\b', ' ', t)
    t = re.sub(r'(^|\n)\s*[$#]\s.*', ' ', t)                  # 看起來是指令的行
    t = re.sub(r'\b[\w.-]+@[\w.-]+\b', ' ', t)               # email
    t = re.sub(r'\b[\w]*[_\d][\w]*\b', ' ', t)               # snake_case、含數字的代號
    t = re.sub(r'--?[A-Za-z][\w-]*', ' ', t)                 # 指令參數
    cjk = len(CJK_RE.findall(t))
    lat = len(LATIN_RE.findall(t)) / 4.0
    units = cjk + lat
    if units <= 0:
        return 1.0, 0
    return cjk / units, units


# ---------- 讀對話紀錄 ----------
SYS_PREFIX = ('<system-reminder', '<task-notification', '<agent-message', '<teammate-message',
              '<cross-session-message', 'Another Claude session sent a message', '<scheduled-task',
              '<local-command-stdout', '<local-command-caveat', 'Base directory for this skill',
              '[Request interrupted', 'Caveat:')


def _user_kind(o):
    """human / scheduled / sys / tool_result / None（不是使用者那一側的訊息）"""
    t = o.get('type')
    if t == 'attachment':
        a = o.get('attachment') or {}
        if a.get('type') != 'queued_command':
            return None
        p = a.get('prompt')
        p = p if isinstance(p, str) else ''
        org = (a.get('origin') or {}).get('kind')
        if a.get('commandMode') == 'task-notification' or org in ('task-notification', 'peer'):
            return 'sys'
        if org == 'human' or (org is None and p and not p.lstrip().startswith(SYS_PREFIX)):
            return 'human'
        return 'sys'
    if t != 'user':
        return None
    c = (o.get('message') or {}).get('content')
    if isinstance(c, list):
        if any(isinstance(x, dict) and x.get('type') == 'tool_result' for x in c):
            return 'tool_result'
        s = '\n'.join(x.get('text', '') for x in c if isinstance(x, dict) and x.get('type') == 'text')
    elif isinstance(c, str):
        s = c
    else:
        return None
    if o.get('isMeta') or o.get('isCompactSummary'):
        return 'sys'
    st = s.lstrip()
    if st.startswith('<scheduled-task'):
        return 'scheduled'
    org = (o.get('origin') or {}).get('kind')
    if org == 'human':
        return 'human'
    if org is None and st and not st.startswith(SYS_PREFIX):
        return 'human'
    return 'sys'


def _user_text(o):
    if o.get('type') == 'attachment':
        p = (o.get('attachment') or {}).get('prompt')
        return p if isinstance(p, str) else ''
    c = (o.get('message') or {}).get('content')
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return '\n'.join(x.get('text', '') for x in c if isinstance(x, dict) and x.get('type') == 'text')
    return ''


def scan_transcript(path, max_lines=None, lines=None):
    """回傳 dict(scheduled=bool, found_human=bool, tools=int, human_text=str)。
    由後往前讀到最後一則真人訊息為止；開頭只讀到第一則使用者訊息。"""
    res = dict(scheduled=False, found_human=False, tools=0, human_text='')
    if lines is None:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()
    if max_lines is not None:
        lines = lines[:max_lines]
    # 開頭：第一則使用者訊息是不是排程
    for l in lines[:400]:
        if '"user"' not in l and 'queued_command' not in l:
            continue
        try:
            o = json.loads(l)
        except Exception:
            continue
        if o.get('isSidechain'):
            continue
        k = _user_kind(o)
        if k in ('human', 'scheduled'):
            res['scheduled'] = (k == 'scheduled')
            break
        if k == 'sys' and _user_text(o).lstrip().startswith('<scheduled-task'):
            res['scheduled'] = True
            break
    if res['scheduled']:
        return res
    # 由後往前
    for l in reversed(lines):
        if not l.strip():
            continue
        try:
            o = json.loads(l)
        except Exception:
            continue
        if o.get('isSidechain'):
            continue
        if o.get('type') == 'assistant':
            c = (o.get('message') or {}).get('content')
            if isinstance(c, list):
                res['tools'] += sum(1 for x in c if isinstance(x, dict) and x.get('type') == 'tool_use')
            continue
        k = _user_kind(o)
        if k == 'scheduled':        # 這一輪是排程叫醒的
            res['scheduled'] = True
            return res
        if k == 'human':
            res['found_human'] = True
            res['human_text'] = _user_text(o)
            return res
    return res


def decide(inp, transcript_max_lines=None, transcript_lines=None):
    """回傳 (block: bool, reason: str, info: dict)"""
    info = {}
    if inp.get('stop_hook_active') is True:
        return False, '', {'skip': 'stop_hook_active'}
    if inp.get('agent_id'):
        return False, '', {'skip': 'subagent'}
    msg = inp.get('last_assistant_message')
    if not isinstance(msg, str) or not msg.strip():
        return False, '', {'skip': 'no_message'}
    tp = inp.get('transcript_path')
    sc = None
    if isinstance(tp, str) and os.path.isfile(tp):
        sc = scan_transcript(tp, transcript_max_lines, transcript_lines)
        if sc['scheduled']:
            return False, '', {'skip': 'scheduled'}
    reasons = []
    # (b) 英文
    r, units = zh_ratio(msg)
    info['zh_ratio'] = round(r, 3); info['zh_units'] = units
    if units >= ZH_MIN_UNITS and r < ZH_THRESHOLD:
        if MODE in ('both', 'english'):
            reasons.append('這則幾乎都是英文，請改用繁體中文。')
        info['english'] = True
    # (a) 狀態話：要讀得到對話紀錄、找得到最後一則真人訊息，而且之後一次工具都沒用
    if sc is not None and sc['found_human'] and sc['tools'] == 0:
        hits = find_claims(msg, sc['human_text'])
        info['claims'] = hits
        if len(hits) >= MIN_HITS:
            p = hits[0][0]
            if MODE in ('both', 'claim'):
                reasons.append('這則回覆有「%s」，但這一輪沒用工具查。先查再講；查不了就改寫成「還沒查，要查 X」；根據是前幾輪查的，就寫出是哪一步。' % p)
            info['claim'] = True
    elif sc is not None:
        info['tools'] = sc['tools']; info['found_human'] = sc['found_human']
    if reasons:
        return True, '（回覆前檢查）' + ''.join(reasons), info
    return False, '', info


def main():
    try:
        import signal
        signal.signal(signal.SIGALRM, lambda *a: os._exit(0))
        signal.alarm(4)
    except Exception:
        pass
    try:
        raw = sys.stdin.read()
        inp = json.loads(raw) if raw.strip() else {}
        if not isinstance(inp, dict):
            return
        block, reason, info = decide(inp)
        dbg = os.environ.get('CLAIM_CHECK_DEBUG')
        if dbg:
            try:
                with open(dbg, 'a', encoding='utf-8') as f:
                    f.write(json.dumps({'block': block, 'reason': reason, 'info': info}, ensure_ascii=False) + '\n')
            except Exception:
                pass
        if block:
            sys.stdout.write(json.dumps({'decision': 'block', 'reason': reason}, ensure_ascii=False) + '\n')
    except Exception:
        return


if __name__ == '__main__':
    main()
