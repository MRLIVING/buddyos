#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""has-new.py：每小時日誌的「有沒有新對話」程式，跟同資料夾的 has-new.sh 做一模一樣的事（只用 Python 3 標準函式庫）。

為什麼有這支：has-new.sh 是 bash，Windows 的 Codex 用 PowerShell 跑指令，
  沒有 bash（或 bash 是 WSL 那支，看不到 Windows 的檔）就跑不起來。Mac、Git Bash 照舊跑 has-new.sh；
  PowerShell 改跑這支：py 000_Agent/scripts/daily-log/has-new.py "<位置>"（沒有 py 換 python／python3）。
兩支的判斷、輸出、寫的檔都一樣（測試 tests/daily_log/test_has_new_py.py 拿同一批假對話紀錄兩支各跑一次比對）；
  改其中一支要兩支一起改，也要跟 buddyos-daily-log 第 4 步一起改。
固定檔：install 裝、upgrade 換新（install.sh 的 FIXED_LIST）；.claude/settings.json 範本放行跑它、禁止改寫它。

用法（在助理資料夾裡跑，或第一個參數給助理資料夾的完整路徑）：
  python3 000_Agent/scripts/daily-log/has-new.py [<助理資料夾>]
輸出第一行固定是下面兩種之一（排程照第一行決定要不要往下做）：
  NONE …   沒有新對話、也不是今天第一次跑 → 這支已經補推備份、把 .last-log 更新好了，排程直接結束。
  RUN …    有新對話，或今天第一次跑 → 第二行起一行一個新對話檔（<檔案>\t<cwd>），叫 buddyos-daily-log 從第 6 步接著做
           （.last-log.new 已寫好；.last-log 還沒動，由 skill 第 11 步更新）。
結束碼一律 0（找不到助理資料夾才 1），不讓排程把它當錯誤重試。
只讀對話紀錄、只寫 <日誌>/.last-log、.last-log.new；不刪檔、不上網（NONE 時跑的 backup.sh 推主人自己的備份除外；
  backup.sh 是 bash，找不到 Git Bash 就跳過補推，下一次在 Mac／Git Bash 或 skill 第 4.5 步會補）。
跟 has-new.sh 只差兩處（都不影響判斷）：清單照路徑排序（find 的順序不固定）；印的路徑一律用 /（Windows 也一樣，跟 Git Bash 的 find 長得一樣）。
"""
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time

SKIP_SOURCES = ("subagent", "guardian_review", "automation")


def norm_path(p):
    """跟 has-new.sh 的 norm_path 同一套：反斜線（一個或兩個）→ /；開頭盤符 C: 或 c: → /c；去掉結尾的 /。"""
    if "\\" in p:
        p = p.replace("\\\\", "/").replace("\\", "/")
    m = re.match(r"^([A-Za-z]):(/.*)?$", p)
    if m:
        p = "/" + m.group(1).lower() + (m.group(2) or "")
    while len(p) > 1 and p.endswith("/"):
        p = p[:-1]
    return p


def fs_path(p):
    """norm_path 的結果拿去讀檔：Windows 的 Python 看不懂 /c/Users/…，換回 c:/Users/…；Mac 原樣。"""
    if os.name == "nt":
        m = re.match(r"^/([A-Za-z])(/.*)?$", p)
        if m:
            return m.group(1) + ":" + (m.group(2) or "/")
    return p


def show(p):
    return p.replace("\\", "/")


def local_date(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def mtime_date(path):
    try:
        return local_date(os.stat(path).st_mtime)
    except OSError:
        return ""


def read_lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            for line in f:
                yield line
    except OSError:
        return


def is_other_agent(cwd, loc):
    """cwd 是不是「別的助理資料夾」（不在 loc 底下，而且它或往上任何一層同時有 000_Agent/ 和 .buddyos.env）。"""
    c = norm_path(cwd)
    if (c + "/").startswith(loc + "/"):
        return False
    while c and c != "/" and c != ".":   # 「.」是相對路徑走到底，不是助理資料夾
        real = fs_path(c)
        if os.path.isdir(os.path.join(real, "000_Agent")) and os.path.isfile(os.path.join(real, ".buddyos.env")):
            return True
        c = posixpath.dirname(c) or "."
    return False


CWD_RE = re.compile(r'"cwd":"([^"]*)"')
SRC_RE = re.compile(r'"thread_source":"([^"]*)"')


def newer_than(path, ref_ns):
    try:
        return os.stat(path).st_mtime_ns > ref_ns
    except OSError:
        return False


def scan(home, loc, ref_ns):
    rows = []
    # Claude：每個專案資料夾第一層的 .jsonl（不看 subagents）
    projects = os.path.join(home, ".claude", "projects")
    if os.path.isdir(projects):
        found = []
        for d in os.listdir(projects):
            dp = os.path.join(projects, d)
            if not os.path.isdir(dp) or os.path.islink(dp):
                continue
            try:
                names = os.listdir(dp)
            except OSError:
                continue
            for n in names:
                if n.endswith(".jsonl") and newer_than(os.path.join(dp, n), ref_ns):
                    found.append(home.rstrip("/\\") + "/.claude/projects/" + d + "/" + n)
        for f in sorted(found):
            # ＝ grep -m1 '"type":"user"' | grep -q '<scheduled-task'，和 grep -m1 -o '"cwd":"[^"]*"'；一行一行讀，兩樣都找到就停
            first_user, cwd = None, None
            for line in read_lines(f):
                if first_user is None and '"type":"user"' in line:
                    first_user = line
                if cwd is None:
                    m = CWD_RE.search(line)
                    if m:
                        cwd = m.group(1)
                if first_user is not None and cwd is not None:
                    break
            if first_user is not None and "<scheduled-task" in first_user:
                continue
            cwd = cwd or ""
            if cwd and is_other_agent(cwd, loc):
                continue
            rows.append("%s\t%s" % (show(f), cwd or "（不知道）"))

    # Codex：有 ~/.codex/sessions 才看
    sessions = os.path.join(home, ".codex", "sessions")
    if os.path.isdir(sessions):
        found = []
        for root, dirs, names in os.walk(sessions):
            for n in names:
                if n.endswith(".jsonl") and newer_than(os.path.join(root, n), ref_ns):
                    rel = os.path.relpath(os.path.join(root, n), sessions).replace("\\", "/")
                    found.append(home.rstrip("/\\") + "/.codex/sessions/" + rel)
        for f in sorted(found):
            try:
                with open(f, "rb") as fh:   # 第一行是 session_meta，很長：只看前 20000 位元組（＝ head -1 | head -c 20000）
                    meta = fh.readline(20000).decode("utf-8", "replace")
            except OSError:
                meta = ""
            m = SRC_RE.search(meta)
            if m and m.group(1) in SKIP_SOURCES:
                continue
            m = CWD_RE.search(meta)
            cwd = m.group(1) if m else ""
            if cwd and is_other_agent(cwd, loc):
                continue
            rows.append("%s\t%s" % (show(f), cwd or "（不知道）"))
    return rows


def find_bash():
    """補推備份要用 bash 跑 backup.sh。Windows 只用 Git Bash（System32 那支是 WSL，看不到 Windows 的檔）。"""
    if os.name != "nt":
        return shutil.which("bash")
    for p in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe"):
        if os.path.isfile(p):
            return p
    b = shutil.which("bash")
    if b and not re.search(r"\\(System32|WindowsApps)\\", b, re.I):
        return b
    return None


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    # 測試用：只印正規化結果，不做別的
    if argv[:1] == ["--norm-path"]:
        print(norm_path(argv[1] if len(argv) > 1 else ""))
        return 0

    raw = argv[0] if argv else os.getcwd()
    loc = norm_path(raw)
    real = fs_path(loc)
    if not os.path.isdir(os.path.join(real, "000_Agent")):
        print("ERROR 找不到助理資料夾（%s 底下沒有 000_Agent/）" % loc)
        return 1
    log = os.path.join(real, "000_Agent", "memory", "daily")
    try:
        os.makedirs(log, exist_ok=True)
    except OSError:
        pass
    last, new = os.path.join(log, ".last-log"), os.path.join(log, ".last-log.new")

    with open(new, "w", encoding="utf-8", newline="") as f:
        f.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + "\n")
    if not os.path.isfile(last):   # ＝ touch -t "$(date +%Y%m%d)0000"：從今天 00:00（本地時間）開始算
        open(last, "a").close()
        lt = time.localtime()
        midnight = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
        os.utime(last, (midnight, midnight))
    first = "是" if mtime_date(last) != local_date(time.time()) else "否"

    home = os.path.expanduser("~")
    rows = scan(home, loc, os.stat(last).st_mtime_ns)
    n = len(rows)

    if n == 0 and first == "否":
        # 第 4.5 步：補推之前沒推上去的存檔點（沒接備份會安靜結束）；第 5 步：更新 .last-log
        if os.path.isdir(os.path.join(real, ".git")) and os.path.isfile(os.path.join(real, "000_Agent", "scripts", "backup.sh")):
            bash = find_bash()
            if bash:
                try:
                    subprocess.run([bash, "000_Agent/scripts/backup.sh"], cwd=real,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except OSError:
                    pass
        shutil.copy2(new, last)   # ＝ cp -p
        print("NONE 沒有新對話、也不是今天第一次跑；已補推備份、更新 .last-log，排程到這裡結束。")
    else:
        print("RUN 新對話檔 %d 個；今天第一次跑：%s（上次那天：%s）" % (n, first, mtime_date(last)))
        for r in rows:
            print(r)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
