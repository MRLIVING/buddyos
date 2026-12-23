#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""chatlog.py：每小時日誌（buddyos-daily-log）和每週回顧（buddyos-weekly）讀對話紀錄、列檔用的小程式。

為什麼有這支：
  兩份 skill 原本寫 grep／find／sed 串接的指令，Windows 的 Codex 用 PowerShell 跑不了（沒有 grep、find 是別的程式、
  `~` 和 `*.jsonl` 不會展開）；改寫成 `python3 -c "..."` 一行也不行：Windows PowerShell 5.1 傳給程式的參數裡，
  雙引號會被吃掉，而這些比對全都要找 `"cwd":"…"` 這種帶雙引號的字。所以收成一支程式，參數裡不必帶雙引號，
  Mac、Windows（PowerShell、Git Bash）同一行指令都能跑。
  每個子指令的輸出跟原本那串指令一樣（測試 tests/daily_log/test_chatlog.py 拿 grep／find 原指令比對）；
  只有「每則最多 200 字」「每行最多 400 字」一律算「字」，原本在 C 語系下 grep、cut 算的是位元組。

用法（python3；Windows 把 python3 換成 py 或 python）：
  chatlog.py find <資料夾> [--name 樣式] [--not-name 檔名]... [--type f|d] [--mindepth N] [--maxdepth N]
                            [--mtime -7|+14|N] [--newer <檔>]
      ＝ find（輸出排序過；`~` 自己展開）
  chatlog.py cwd-files <位置>
      ＝ grep -l -m1 -F '"cwd":"<位置>"' ~/.claude/projects/*/*.jsonl（Windows 寫法 C:\\…、/c/… 換成同一種再比，盤符不分大小寫）
  chatlog.py is-scheduled <檔>
      ＝ grep -m1 '"type":"user"' <檔> | grep -q '<scheduled-task'（是排程跑的：印 scheduled、結束碼 0；不是：印 not-scheduled、結束碼 1）
  chatlog.py field <檔> <欄位>... [--first-line]
      ＝ grep -m1 -o '"<欄位>":"[^"]*"' <檔>（--first-line：只看第一行，＝ head -1 <檔> | grep …）
  chatlog.py user-text <檔> --kind claude|codex --dates 2026-10-04,2026-10-05,... [--corrections] [--head N]
      ＝ 每週回顧第 5 步的「抽 Claude」「抽 Codex」（--corrections ＝ 再接糾正關鍵字那串 grep -E；--head ＝ | head -n N）
         改用 json 一行一行解析（不再比對字串），content 是陣列的也抽得到，系統塞進來的字排除；
         輸出格式不變（每行 "content":"…／"text":"… 開頭，最多 200 字）。
  chatlog.py find-line <檔> --text <字>
      ＝ grep -n -F '<字>' <檔>
  chatlog.py lines <檔> --from A --to B [--width 400]
      ＝ sed -n 'A,Bp' <檔> | cut -c1-400（A 小於 1 當 1）
  chatlog.py grep <字> <檔或樣式>... [-l]
      ＝ grep -F '<字>' <檔>…（-l ＝ grep -l -F；樣式如 000_Agent/memory/daily/*.md 自己展開）
  chatlog.py rule-history <位置> [--days 14]
      ＝ git -C <位置> log --since="14 days ago" --date=short --format='commit %ad %s' -p -- AGENTS.md '000_Agent/memory/feedback_*.md'
         | grep -E '^(commit |\\+- |\\+# )'
  chatlog.py first-added <位置> <路徑>
      ＝ git -C <位置> log --diff-filter=A --date=short --format=%ad -- <路徑> | tail -n 1
  chatlog.py touch-midnight <檔>
      ＝ touch -t "$(date +%Y%m%d)0000" <檔>（沒有就建空檔；修改時間設成今天 00:00 本地時間）
  chatlog.py mtime-date <檔>
      ＝ date -r <檔> +%F（印檔案修改日期，本地時間；檔不在：印錯誤、結束碼 1）
  chatlog.py copy <來源> <目的>
      ＝ cp -p <來源> <目的>（連修改時間一起複製）
  chatlog.py other-agent <cwd> <位置>
      ＝ 每小時日誌第 4 步「跳過別的助理資料夾」：兩邊先換成同一種寫法（跟 has-new.sh 的 norm_path 一樣），
         <cwd> 不在 <位置> 底下、而且它或往上任何一層同時有 000_Agent/ 和 .buddyos.env（原本用 ls -d 一層一層看）
         → 印 other-agent、結束碼 0；不是 → 印 not-other-agent、結束碼 1
  chatlog.py count-chars <檔>
      ＝ wc -m <檔>（UTF-8 字數，中文一字算 1、換行也算；只印數字）
  chatlog.py touched <檔> [--since 2026-12-17T01:00:00Z]
      ＝ 每小時日誌第 7 步判專案用：列這段對話「碰過」的資料夾和 repo，只印路徑、不印內容。
         一行一個、排序過、不重複：「path<Tab><路徑>」（Claude 的 Edit／Write／MultiEdit／NotebookEdit 改的檔、
         Bash 裡 git -C／cd 的資料夾、gh pr create 沒寫 --repo 時當下的 cwd；Codex 的 apply_patch 改的檔、shell 的 workdir）、
         「repo<Tab><owner/name>」（gh … --repo 指的 repo）。--since：只看 timestamp 比它晚的行。有印 0、沒有 1。
只讀檔、不刪檔、不上網；只有 touch-midnight、copy 會寫（寫的是參數給的那個檔）。結束碼：有找到 0、沒找到 1（跟 grep 一樣）；參數錯 2。
"""
import argparse
import fnmatch
import glob
import json
import os
import posixpath
import re
import shlex
import shutil
import subprocess
import sys
import time

CORRECTION_WORDS = ("不對|不是這|錯了|搞錯|說過|剛剛說|已經講|講過|重來|重做|改回|為什麼|為啥|怎麼沒|怎麼又|"
                    "不該|應該要|不要再|別再|還是沒|還是不|沒做|漏了|又沒|又錯")
CORRECTION_RE = re.compile(CORRECTION_WORDS)


def out(line):
    sys.stdout.write(line + "\n")


def read_lines(path):
    """一行一行讀（不整個讀進來）；去掉行尾換行。讀不到的字換成 �，不中斷。"""
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for line in f:
            yield line.rstrip("\r\n")


def expand(p):
    return os.path.expanduser(p)


def show(p):
    """印路徑一律用 /（Windows 也一樣），跟 Git Bash 的 find 長得一樣。"""
    return p.replace("\\", "/")


# ---------- find ----------
def parse_days(s):
    s = str(s).strip()
    if not re.fullmatch(r"[+-]?\d+", s):
        raise argparse.ArgumentTypeError("--mtime 要寫 -7、+14 或 7")
    return s


def mtime_ok(spec, mtime, now):
    # 跟 find -mtime 同一套：天數＝(現在-修改時間)/24 小時，捨去小數；-N 小於 N、+N 大於 N、N 等於 N
    days = int((now - mtime) // 86400)
    if spec.startswith("-"):
        return days < int(spec[1:])
    if spec.startswith("+"):
        return days > int(spec[1:])
    return days == int(spec)


def cmd_find(a):
    root = expand(a.dir)
    if not os.path.exists(root):
        sys.stderr.write("find: %s: 沒有這個資料夾\n" % a.dir)
        return 1
    newer = None
    if a.newer:
        try:
            newer = os.stat(expand(a.newer)).st_mtime
        except OSError:
            sys.stderr.write("find: %s: 沒有這個檔\n" % a.newer)
            return 1
    now = time.time()
    maxdepth = a.maxdepth if a.maxdepth is not None else 10 ** 6
    hits = []

    def keep(real, name, depth, is_dir):
        if depth < a.mindepth:
            return False
        if a.type == "f" and (is_dir or not os.path.isfile(real)):
            return False
        if a.type == "d" and not is_dir:
            return False
        if a.name and not fnmatch.fnmatchcase(name, a.name):
            return False
        if name in (a.not_name or []):
            return False
        try:
            st = os.stat(real)
        except OSError:
            return False
        if a.mtime is not None and not mtime_ok(a.mtime, st.st_mtime, now):
            return False
        if newer is not None and not st.st_mtime > newer:
            return False
        return True

    # 深度 0 是資料夾本身（跟 find 一樣，名字比對的是最後一段）
    if keep(root, os.path.basename(root.rstrip("/\\")) or root, 0, os.path.isdir(root)):
        hits.append(root)

    def walk(real, shown, depth):
        try:
            names = os.listdir(real)
        except OSError:
            return
        for n in names:
            rp = os.path.join(real, n)
            sp = shown.rstrip("/\\") + "/" + n
            is_dir = os.path.isdir(rp) and not os.path.islink(rp)
            if keep(rp, n, depth, is_dir):
                hits.append(sp)
            if is_dir and depth < maxdepth:
                walk(rp, sp, depth + 1)

    if os.path.isdir(root) and maxdepth >= 1:
        walk(root, root, 1)   # 印的路徑跟 find 一樣：給什麼就印什麼開頭，只有 ~ 先展開（PowerShell 不會幫忙展開）
    for h in sorted(hits):
        out(show(h))
    return 0


# ---------- 路徑正規化（跟 has-new.sh 的 norm_path 同一套）----------
def norm_path(p):
    p = re.sub(r"\\\\", "/", p)
    p = p.replace("\\", "/")
    m = re.match(r"^([A-Za-z]):(/.*)?$", p)
    if m:
        p = "/" + m.group(1).lower() + (m.group(2) or "")
    while len(p) > 1 and p.endswith("/"):
        p = p[:-1]
    return p


def is_windows_style(p):
    return bool(re.match(r"^([A-Za-z]:|/[A-Za-z]/|/[A-Za-z]$)", p)) or "\\" in p


CWD_RAW_RE = re.compile(r'"cwd":"((?:[^"\\]|\\.)*)"')


def json_unescape(raw):
    try:
        return json.loads('"' + raw + '"')
    except ValueError:
        return raw


def cmd_cwd_files(a):
    want_raw = a.location
    want = norm_path(want_raw)
    ci = is_windows_style(want_raw)
    if ci:
        want = want.lower()
    pattern = os.path.join(expand("~/.claude/projects"), "*", "*.jsonl")
    found = 0
    for f in sorted(glob.glob(pattern)):
        try:
            for line in read_lines(f):
                hit = False
                for m in CWD_RAW_RE.finditer(line):
                    got = norm_path(json_unescape(m.group(1)))
                    if (got.lower() if ci else got) == want:
                        hit = True
                        break
                if hit:
                    out(show(f))
                    found += 1
                    break
        except OSError:
            continue
    return 0 if found else 1


# ---------- is-scheduled ----------
def cmd_is_scheduled(a):
    try:
        for line in read_lines(expand(a.file)):
            if '"type":"user"' in line:
                if "<scheduled-task" in line:
                    out("scheduled")
                    return 0
                break
    except OSError as e:
        sys.stderr.write("讀不到 %s：%s\n" % (a.file, e))
        return 2
    out("not-scheduled")
    return 1


# ---------- field ----------
def cmd_field(a):
    path = expand(a.file)
    found = 0
    for name in a.names:
        rx = re.compile('"' + re.escape(name) + '":"[^"]*"')
        try:
            for i, line in enumerate(read_lines(path)):
                if a.first_line and i > 0:
                    break
                ms = rx.findall(line)
                if ms:   # 跟 grep -m1 -o 一樣：第一個有中的那行，印出那行裡每一個
                    for m in ms:
                        out(m)
                    found += 1
                    break
        except OSError as e:
            sys.stderr.write("讀不到 %s：%s\n" % (a.file, e))
            return 2
    return 0 if found else 1


# ---------- user-text ----------
# 改成一行一行用 json 解析（原本用 "content":" 字串比對）：Claude Code 的使用者訊息 content 很多是陣列
# [{"type":"text","text":"…"},{"type":"tool_result",…}]，字串比對抓不到，每週回顧大多數檔抽出 0 則。
# 輸出照舊：Claude 印 "content":"<文字>，Codex 印 "text":"<文字>，<文字> 是對話紀錄裡的寫法（JSON 跳脫過，
# 所以 find-line 拿前 15 個字還找得到那一行），最多 200 字（跳脫的 \n、\" 算一個字，跟原本的 grep -oE 一樣）。
UNIT_RE = re.compile(r'(?:[^"\\]|\\.){1,200}')
# 不是使用者打的字（看真實對話紀錄整理的）：<system-reminder>、<task-notification>、<scheduled-task>、<command-name>、
# <command-message>、<local-command-stdout>、<local-command-caveat>、<bash-input>、<artifact-view-context> 等都是 < 開頭；
# 再加上中斷提示、指令說明、貼圖佔位、對話壓縮後的接續摘要、跨對話閒置通知。
CLAUDE_SKIP_PREFIX = ("<", "[Request interrupted", "Caveat:", "[Image", "This session is being continued",
                      "[Cross-session")
CODEX_SKIP_PREFIX = ("<", "#")   # <environment_context>、<user_instructions>、# AGENTS.md 指示
# origin.kind 是這些的是系統或別的 agent 送進來的（排程觸發、背景工作完成通知、別的對話傳來的訊息），不是使用者打的
CLAUDE_SKIP_ORIGIN = ("task-notification", "peer")
# turnOrigin 是這些的是程式送的（Claude App 開分岔對話的 Background／<side-session> 提示、SDK 自動化 prompt、
# 別的對話傳來、排程、背景通知）；使用者自己打的是 human，沒有這個欄位的（舊版紀錄）照舊算
CLAUDE_SKIP_TURN_ORIGIN = ("sdk", "host_synthetic", "peer", "scheduled", "task_notification")


def escaped(text, prefix):
    s = json.dumps(text, ensure_ascii=False)[1:-1]   # 跟對話紀錄裡的寫法一樣（只跳脫 "、\、控制字元）
    m = UNIT_RE.match(s)
    return prefix + m.group(0) if m else None


# 系統塞在使用者這句話「前面」的區塊（後面接的才是使用者打的字）：先拿掉再判斷。
# 例：<artifact-view-context …>…</artifact-view-context>有辦法每 30 秒更新嗎？
LEAD_BLOCK_RE = re.compile(r"\s*<(system-reminder|artifact-view-context)\b[^>]*>.*?</\1>\s*", re.S)


def strip_lead_blocks(t):
    while True:
        m = LEAD_BLOCK_RE.match(t)
        if not m:
            return t
        t = t[m.end():]


def keep_text(t, skip_prefix):
    return bool(t.strip()) and not t.lstrip().startswith(skip_prefix)


def claude_texts(o):
    if o.get("type") != "user" or o.get("isMeta") is True or o.get("isSidechain") is True \
            or o.get("isCompactSummary") is True:
        return []
    origin = o.get("origin")
    if isinstance(origin, dict) and origin.get("kind") in CLAUDE_SKIP_ORIGIN:
        return []
    if o.get("turnOrigin") in CLAUDE_SKIP_TURN_ORIGIN:
        return []
    msg = o.get("message")
    content = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(content, str):
        parts = [content]
    elif isinstance(content, list):   # 只取 type=text；tool_result、image 不是使用者講的話
        parts = [i.get("text") for i in content if isinstance(i, dict) and i.get("type") == "text"
                 and isinstance(i.get("text"), str)]
    else:
        return []
    parts = [strip_lead_blocks(t) for t in parts]
    parts = [t for t in parts if keep_text(t, CLAUDE_SKIP_PREFIX)]
    return ["\n".join(parts)] if parts else []


def codex_texts(o):
    if o.get("type") != "response_item":
        return []
    p = o.get("payload")
    if not isinstance(p, dict) or p.get("role") != "user":
        return []
    content = p.get("content")
    if not isinstance(content, list):
        return []
    return [i["text"] for i in content if isinstance(i, dict) and isinstance(i.get("text"), str)
            and keep_text(i["text"], CODEX_SKIP_PREFIX)]


def split_dates(s):
    ds = [d for d in re.split(r"[,|\s]+", s) if d]
    for d in ds:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            raise argparse.ArgumentTypeError("--dates 要寫 2026-10-04,2026-10-05 這樣（逗號分開）")
    return ds


def user_text(path, kind, dates):
    dates = tuple(dates)
    pick, prefix = (claude_texts, '"content":"') if kind == "claude" else (codex_texts, '"text":"')
    for line in read_lines(path):
        if not line.strip():
            continue
        try:
            o = json.loads(line)
        except ValueError:   # 壞行、寫到一半的行：跳過，不中斷
            continue
        if not isinstance(o, dict):
            continue
        ts = o.get("timestamp")
        if not isinstance(ts, str) or not ts.startswith(dates):
            continue
        for t in pick(o):
            s = escaped(t, prefix)
            if s:
                yield s


def cmd_user_text(a):
    n = 0
    try:
        for s in user_text(expand(a.file), a.kind, a.dates):
            if a.corrections and not CORRECTION_RE.search(s):
                continue
            if a.head is not None and n >= a.head:
                break
            out(s)
            n += 1
    except OSError as e:
        sys.stderr.write("讀不到 %s：%s\n" % (a.file, e))
        return 2
    return 0 if n else 1


# ---------- find-line / lines ----------
def cmd_find_line(a):
    found = 0
    for i, line in enumerate(read_lines(expand(a.file)), 1):
        if a.text in line:
            out("%d:%s" % (i, line))
            found += 1
    return 0 if found else 1


def cmd_lines(a):
    start = max(1, a.start)
    for i, line in enumerate(read_lines(expand(a.file)), 1):
        if i < start:
            continue
        if i > a.end:
            break
        out(line[:a.width] if a.width else line)
    return 0


# ---------- grep ----------
def cmd_grep(a):
    files = []
    for p in a.paths:
        ep = expand(p)
        if any(c in ep for c in "*?["):
            files.extend(sorted(glob.glob(ep)))
        else:
            files.append(ep)
    multi = len(files) > 1
    found = 0
    for f in files:
        try:
            for line in read_lines(f):
                if a.text in line:
                    found += 1
                    if a.l:
                        out(show(f))
                        break
                    out((show(f) + ":" + line) if multi else line)
        except OSError:
            sys.stderr.write("grep: %s: 讀不到\n" % f)
    return 0 if found else 1


# ---------- git ----------
def git(loc, args):
    r = subprocess.run(["git", "-C", expand(loc)] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.returncode, r.stdout.decode("utf-8", "replace").splitlines()


RULE_LINE_RE = re.compile(r"^(commit |\+- |\+# )")


def cmd_rule_history(a):
    code, lines = git(a.location, ["log", "--since=%d days ago" % a.days, "--date=short",
                                   "--format=commit %ad %s", "-p", "--", "AGENTS.md",
                                   "000_Agent/memory/feedback_*.md"])
    found = 0
    for line in lines:
        if RULE_LINE_RE.search(line):
            out(line)
            found += 1
    return 0 if found else 1


def cmd_first_added(a):
    code, lines = git(a.location, ["log", "--diff-filter=A", "--date=short", "--format=%ad", "--", a.path])
    if lines:
        out(lines[-1])
        return 0
    return 1


# ---------- 每小時日誌第 2、3、5、11 步（.last-log）、第 4 步（別的助理資料夾）、每週回顧第 6 步（字數）----------
def fs_path(p):
    """norm_path 的結果拿去讀檔：Windows 的 Python 看不懂 /c/Users/…，換回 c:/Users/…；Mac 原樣。"""
    if os.name == "nt":
        m = re.match(r"^/([A-Za-z])(/.*)?$", p)
        if m:
            return m.group(1) + ":" + (m.group(2) or "/")
    return p


def cmd_touch_midnight(a):
    path = expand(a.file)
    lt = time.localtime()
    t = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    try:
        open(path, "a").close()
        os.utime(path, (t, t))
    except OSError as e:
        sys.stderr.write("touch: %s：%s\n" % (a.file, e))
        return 1
    return 0


def cmd_mtime_date(a):
    try:
        out(time.strftime("%Y-%m-%d", time.localtime(os.stat(expand(a.file)).st_mtime)))
    except OSError:
        sys.stderr.write("date: %s: 沒有這個檔\n" % a.file)
        return 1
    return 0


def cmd_copy(a):
    try:
        shutil.copy2(expand(a.src), expand(a.dst))
    except OSError as e:
        sys.stderr.write("cp: %s：%s\n" % (a.src, e))
        return 1
    return 0


def cmd_other_agent(a):
    loc = norm_path(a.location)
    c = norm_path(a.cwd)
    if not (c + "/").startswith(loc + "/"):
        while c and c != "/" and c != ".":
            real = fs_path(c)
            if os.path.isdir(os.path.join(real, "000_Agent")) and os.path.isfile(os.path.join(real, ".buddyos.env")):
                out("other-agent")
                return 0
            c = posixpath.dirname(c) or "."   # c 一律是 / 寫法，Windows 也用 posixpath
    out("not-other-agent")
    return 1


def cmd_count_chars(a):
    try:
        with open(expand(a.file), "rb") as f:
            data = f.read()
    except OSError as e:
        sys.stderr.write("wc: %s：%s\n" % (a.file, e))
        return 1
    out(str(len(data.decode("utf-8", "replace"))))
    return 0


# ---- touched：這段對話碰過哪些資料夾、repo（只印路徑，不印內容） ----
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
GH_SUBS = ("pr", "issue", "repo", "run", "release", "workflow", "api")
REPO_ARG_RE = re.compile(r"^[\w.-]+/[\w.-]+$")
PATCH_FILE_RE = re.compile(r"^\*\*\* (?:Update|Add|Delete) File: (.+)$", re.M)
SEP_CHARS = set(";&|()")
SHELLS = ("bash", "sh", "zsh", "/bin/bash", "/bin/sh", "/bin/zsh", "/usr/bin/bash", "/usr/bin/zsh")


def _unquote(x):
    x = x.strip()
    if len(x) >= 2 and x[0] == x[-1] and x[0] in "\"'":
        x = x[1:-1]
    return x


def _join(base, p):
    p = _unquote(p)
    if not p or "$" in p or "`" in p:   # 變數、指令替換：看不出實際路徑，不猜
        return None
    if p.startswith("~"):
        return norm_path(os.path.expanduser(p))
    np_ = norm_path(p)
    if np_.startswith("/") or not base:
        return np_ if np_.startswith("/") else None
    return norm_path(posixpath.normpath(posixpath.join(norm_path(base), np_)))


def _heredoc_word(cmd, i):
    """<< 後面那個結尾字（從 i 開始，已跳過空白）：照 shell 去掉引號和反斜線，任何字元都可以（數字、中文…）。
    回傳 (結尾字, 下一個位置)；一個字都沒讀到回 (None, i)。
    「讀到了、去掉引號後是空字串」（<<'' 、<<""）是合法的結尾字：回 ("", 下一個位置)，內容到第一個空行為止。
    反斜線接換行是接行，照 shell 先拿掉，不算讀到字。"""
    word, n, start, got = [], len(cmd), i, False
    while i < n:
        c = cmd[i]
        if c == "\\" and i + 1 < n and cmd[i + 1] == "\n":
            i += 2
            if not got:   # << \ 換行 之後的空白照樣跳過
                while i < n and cmd[i] in " \t":
                    i += 1
            continue
        if c in "'\"":
            j = cmd.find(c, i + 1)
            if j < 0:
                return None, start
            word.append(cmd[i + 1:j])
            got = True
            i = j + 1
        elif c == "\\" and i + 1 < n:
            word.append(cmd[i + 1])
            got = True
            i += 2
        elif c.isspace() or c in ";&|()<>":
            break
        else:
            word.append(c)
            got = True
            i += 1
    if not got:
        return None, start
    return "".join(word), i


def _script_lines(cmd):
    """指令字串拆成一個個語法單位（照 shell 的規則一路帶著狀態掃）：
    引號裡的換行不斷開（跨行引號整個是一個單位）、註解到行尾、\\ 換行接起來、heredoc 的內容整段跳過（那是資料）；
    結尾字可以是任何字（<<'123'、<<-"E O F"、<<\\EOF）。引號沒關好 → 從那裡到最後當一個單位，交給 _segments 拆不了就整個略過。"""
    res, cur, n, i = [], [], len(cmd), 0
    quote = None          # 目前在哪種引號裡
    pending = []          # 這行看到、還沒跳過內容的 heredoc：[(結尾字, 去掉開頭 tab)]
    arith = 0             # $(( )) 裡面的 << 是位移，不是 heredoc
    while i < n:
        c = cmd[i]
        if quote == "'":
            cur.append(c)
            if c == "'":
                quote = None
            i += 1
            continue
        if quote == '"':
            cur.append(c)
            if c == "\\" and i + 1 < n:
                cur.append(cmd[i + 1])
                i += 2
                continue
            if c == '"':
                quote = None
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            if cmd[i + 1] == "\n":
                cur.append(" ")
            else:
                cur.append(cmd[i:i + 2])
            i += 2
            continue
        if c in "'\"":
            quote = c
            cur.append(c)
            i += 1
            continue
        if c == "#" and (not cur or cur[-1][-1:].isspace() or cur[-1][-1:] in ";&|("):
            while i < n and cmd[i] != "\n":
                i += 1
            continue
        if cmd.startswith("$((", i):
            arith += 1
            cur.append("$((")
            i += 3
            continue
        if arith and cmd.startswith("))", i):
            arith -= 1
            cur.append("))")
            i += 2
            continue
        if not arith and cmd.startswith("<<", i) and not cmd.startswith("<<<", i):
            j = i + 2
            strip = j < n and cmd[j] == "-"
            if strip:
                j += 1
            while j < n and cmd[j] in " \t":
                j += 1
            tag, k = _heredoc_word(cmd, j)
            if tag is not None:
                pending.append((tag, strip))
                cur.append(" ")
                i = k
                continue
        if c == "\n":
            res.append("".join(cur))
            cur = []
            i += 1
            for tag, strip in pending:   # 下一行起是 heredoc 內容，到結尾字那行為止（沒有結尾字就到最後）
                while i < n:
                    j = cmd.find("\n", i)
                    line = cmd[i:] if j < 0 else cmd[i:j]
                    i = n if j < 0 else j + 1
                    if (line.lstrip("\t") if strip else line) == tag:
                        break
            pending = []
            continue
        cur.append(c)
        i += 1
    if cur:
        res.append("".join(cur))
    return res


def _segments(line):
    """一行拆成一個個簡單指令（照 shell 的引號、註解規則）；拆不了（引號沒關好這類）回 None，整行略過。"""
    try:
        lex = shlex.shlex(line, posix=True, punctuation_chars=";&|()<>")
        lex.whitespace_split = True
        toks = list(lex)
    except ValueError:
        return None
    segs, cur, skip_next = [], [], False
    for t in toks:
        if skip_next:
            skip_next = False
            continue
        if t and set(t) <= SEP_CHARS:
            if cur:
                segs.append(cur)
            cur = []
        elif t and set(t) <= set("<>&"):
            skip_next = True   # 轉向後面那個是檔名，不是參數
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
    return segs


def _from_segment(seg, cwd, paths, repos):
    while seg and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0]):   # 開頭的 VAR=值
        seg = seg[1:]
    if seg and seg[0] in ("env", "command", "exec", "time", "nohup"):
        seg = seg[1:]
    if not seg:
        return
    w, args = seg[0], seg[1:]
    if w == "cd":
        a = [x for x in args if not x.startswith("-")]
        if a:
            q = _join(cwd, a[0])
            if q:
                paths.add(q)
    elif w == "git":
        k = 0
        while k < len(args) and args[k].startswith("-"):
            if args[k] == "-C" and k + 1 < len(args):
                q = _join(cwd, args[k + 1])
                if q:
                    paths.add(q)
                k += 2
            elif args[k] in ("-c", "--git-dir", "--work-tree", "--namespace"):
                k += 2
            else:
                k += 1
    elif w == "gh" and args and args[0] in GH_SUBS:
        repo = None
        for k, x in enumerate(args):
            if x in ("--repo", "-R") and k + 1 < len(args):
                repo = args[k + 1]
            elif x.startswith("--repo="):
                repo = x.split("=", 1)[1]
            elif x.startswith("-R") and len(x) > 2:
                repo = x[2:]
        if repo and REPO_ARG_RE.match(repo):
            repos.add(repo)
        elif not repo and args[:2] == ["pr", "create"] and cwd:
            paths.add(norm_path(cwd))


def _from_command(cmd, cwd, paths, repos):
    """只看真正下的指令和參數：heredoc 內容、引號裡的字、註解不算；拆不了的那行略過。"""
    if not isinstance(cmd, str):
        return
    for line in _script_lines(cmd):
        for seg in _segments(line) or []:
            _from_segment(seg, cwd, paths, repos)


def _from_codex_command(cmd, cwd, paths, repos):
    """Codex 的 command：字串照 shell 拆；清單 [bash, -lc, 腳本] 拆腳本；[apply_patch, 補丁] 只讀補丁的檔名行；其他清單當一個指令。"""
    if isinstance(cmd, str):
        if re.match(r"^\s*apply_patch\b", cmd):
            _from_patch(cmd, cwd, paths)
            return
        _from_command(cmd, cwd, paths, repos)
        return
    if not isinstance(cmd, list) or not all(isinstance(c, str) for c in cmd) or not cmd:
        return
    if cmd[0] in SHELLS and len(cmd) >= 3 and cmd[1] in ("-c", "-lc", "-l", "-ic"):
        _from_codex_command(cmd[-1], cwd, paths, repos)
    elif cmd[0] == "apply_patch":
        _from_patch("\n".join(cmd[1:]), cwd, paths)
    else:
        _from_segment(list(cmd), cwd, paths, repos)


def _from_patch(text, cwd, paths):
    for m in PATCH_FILE_RE.finditer(text):
        q = _join(cwd, m.group(1))
        if q:
            paths.add(q)


def touched(path, since=None):
    paths, repos = set(), set()
    for line in read_lines(path):
        if not line.strip():
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        ts = o.get("timestamp")
        if since and (not isinstance(ts, str) or ts <= since):
            continue
        # Claude：assistant 的 tool_use
        if o.get("type") == "assistant" and o.get("isSidechain") is not True:
            cwd = o.get("cwd") if isinstance(o.get("cwd"), str) else None
            msg = o.get("message")
            content = msg.get("content") if isinstance(msg, dict) else None
            for it in content if isinstance(content, list) else []:
                if not isinstance(it, dict) or it.get("type") != "tool_use":
                    continue
                inp = it.get("input") if isinstance(it.get("input"), dict) else {}
                name = it.get("name")
                if name in EDIT_TOOLS:
                    f = inp.get("file_path") or inp.get("notebook_path")
                    q = _join(cwd, f) if isinstance(f, str) else None
                    if q:
                        paths.add(q)
                elif name == "Bash":
                    _from_command(inp.get("command"), cwd, paths, repos)
        # Codex：response_item 的 function_call／custom_tool_call
        elif o.get("type") == "response_item":
            pl = o.get("payload")
            if not isinstance(pl, dict):
                continue
            kind, name = pl.get("type"), pl.get("name")
            if kind == "custom_tool_call" and name == "apply_patch":
                _from_patch(pl.get("input") if isinstance(pl.get("input"), str) else "", None, paths)
            elif kind == "function_call":
                try:
                    args = json.loads(pl.get("arguments") or "{}")
                except (ValueError, TypeError):
                    args = {}
                if not isinstance(args, dict):
                    continue
                wd = args.get("workdir") if isinstance(args.get("workdir"), str) else None
                if wd:
                    q = _join(None, wd)
                    if q:
                        paths.add(q)
                if name == "apply_patch":
                    if isinstance(args.get("input"), str):
                        _from_patch(args["input"], wd, paths)
                    continue
                cmd = args.get("command") if "command" in args else args.get("cmd")   # shell 用 command、exec_command 用 cmd
                _from_codex_command(cmd, wd, paths, repos)
    return sorted(paths), sorted(repos)


def cmd_touched(a):
    try:
        paths, repos = touched(expand(a.file), a.since)
    except OSError as e:
        sys.stderr.write("讀不到 %s：%s\n" % (a.file, e))
        return 2
    for q in paths:
        out("path\t" + q)
    for r in repos:
        out("repo\t" + r)
    return 0 if (paths or repos) else 1


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    p = argparse.ArgumentParser(description="每小時日誌、每週回顧讀對話紀錄和列檔用（Mac、Windows 同一套）")
    sub = p.add_subparsers(dest="cmd")
    sub.required = True

    s = sub.add_parser("find")
    s.add_argument("dir")
    s.add_argument("--name")
    s.add_argument("--not-name", action="append")
    s.add_argument("--type", choices=["f", "d"])
    s.add_argument("--mindepth", type=int, default=0)
    s.add_argument("--maxdepth", type=int)
    s.add_argument("--mtime", type=parse_days)
    s.add_argument("--newer")
    s.set_defaults(func=cmd_find)

    s = sub.add_parser("cwd-files")
    s.add_argument("location")
    s.set_defaults(func=cmd_cwd_files)

    s = sub.add_parser("is-scheduled")
    s.add_argument("file")
    s.set_defaults(func=cmd_is_scheduled)

    s = sub.add_parser("field")
    s.add_argument("file")
    s.add_argument("names", nargs="+")
    s.add_argument("--first-line", action="store_true")
    s.set_defaults(func=cmd_field)

    s = sub.add_parser("user-text")
    s.add_argument("file")
    s.add_argument("--kind", choices=["claude", "codex"], required=True)
    s.add_argument("--dates", type=split_dates, required=True)
    s.add_argument("--corrections", action="store_true")
    s.add_argument("--head", type=int)
    s.set_defaults(func=cmd_user_text)

    s = sub.add_parser("find-line")
    s.add_argument("file")
    s.add_argument("--text", required=True)
    s.set_defaults(func=cmd_find_line)

    s = sub.add_parser("lines")
    s.add_argument("file")
    s.add_argument("--from", dest="start", type=int, required=True)
    s.add_argument("--to", dest="end", type=int, required=True)
    s.add_argument("--width", type=int, default=400)
    s.set_defaults(func=cmd_lines)

    s = sub.add_parser("grep")
    s.add_argument("text")
    s.add_argument("paths", nargs="+")
    s.add_argument("-l", action="store_true")
    s.set_defaults(func=cmd_grep)

    s = sub.add_parser("rule-history")
    s.add_argument("location")
    s.add_argument("--days", type=int, default=14)
    s.set_defaults(func=cmd_rule_history)

    s = sub.add_parser("first-added")
    s.add_argument("location")
    s.add_argument("path")
    s.set_defaults(func=cmd_first_added)

    s = sub.add_parser("touch-midnight")
    s.add_argument("file")
    s.set_defaults(func=cmd_touch_midnight)

    s = sub.add_parser("mtime-date")
    s.add_argument("file")
    s.set_defaults(func=cmd_mtime_date)

    s = sub.add_parser("copy")
    s.add_argument("src")
    s.add_argument("dst")
    s.set_defaults(func=cmd_copy)

    s = sub.add_parser("other-agent")
    s.add_argument("cwd")
    s.add_argument("location")
    s.set_defaults(func=cmd_other_agent)

    s = sub.add_parser("count-chars")
    s.add_argument("file")
    s.set_defaults(func=cmd_count_chars)

    s = sub.add_parser("touched")
    s.add_argument("file")
    s.add_argument("--since")
    s.set_defaults(func=cmd_touched)

    a = p.parse_args(argv)
    try:
        return a.func(a)
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
