#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""人資點名（buddyos-office）：讀這台電腦上的 Claude 排程設定與 Claude Code 對話紀錄，寫一份 csv 給辦公室頁讀。

- 只用 Python 內建模組，不用 AI、不連網路、不用任何登入。Mac、Windows 都能跑（Windows：Claude 資料夾位置
  2026-11-05 在一台 Windows 11 實機確認過，其他部分待驗）。
- Claude 桌面 App 的資料夾（排程清單、擴充）照設定檔 claude_sessions_dir／claude_extensions_dir 讀；
  沒寫才看候選清單（claude_app_dirs）。建立辦公室時 office_setup.py 會搜出位置寫進設定檔。
- 唯讀：只讀 ~/.claude/projects/（Windows：%USERPROFILE%\\.claude\\projects；對話紀錄只看時間、資料夾、排程標記、對話標題）、
  Claude Desktop 的排程清單（有哪些排程、有沒有啟用、cron）、助理資料夾（數 wiki／參考資料檔案數）、
  有收 Chat 資料庫的話只數筆數。只寫設定檔指定的 csv 和自己的狀態資料夾。
- 不輸出任何對話內容。csv 一律 UTF-8（不帶 BOM）、換行 \\n。
- 設定檔：同資料夾的 office_config.json（或 --config <路徑>）。欄位、csv 欄位見 plugin 的 skills/buddyos-office/README.md。
- 參數：-v 印每個排程的結果；--log 把輸出接到狀態資料夾的 roll_call.log（定時執行用，Windows 的 pythonw 沒有視窗可印）。
"""
import csv
import io
import json
import os
import re
import sys
import time
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
TP = timezone(timedelta(hours=8))   # 台北（設定檔沒寫 timezone、或寫 Asia/Taipei 時用，跟以前一樣；台北沒有夏令時間）
TZ = TP                             # 這次用的時區：load_config 照設定檔的 timezone 換（None＝電腦的時區）
IS_WIN = os.name == "nt"

LOOKBACK_DAYS = 15          # 找正職最近一次執行，往回看幾天（週排程要能找到）
TEMP_WINDOW = 60 * 60       # 臨時工：過去 60 分鐘有活動
STALL = 10 * 60             # 停在工具呼叫、超過 10 分鐘沒動靜 → 可能沒做完
TITLE_LEN = 40              # 對話標題最多幾個字
MAX_SESSIONS = 60           # csv 最多寫幾場對話（read_note 單檔上限 256KB）
LIB_TTL = 10 * 60           # 知識庫 10 分鐘重數一次
SCHED_RE = re.compile(r'^\s*<scheduled-task name="([^"]+)"')
TALK_RE = re.compile(r"日記|journal", re.I)   # 對話標題有這些字＝主人陪寫日記（只看標題，不看內容）
CSV_HEADER = ["kind", "id", "name", "role", "enabled", "days", "times", "shift", "at",
              "result", "result_mail", "result_chat", "result_calendar", "title", "count", "value"]

DAYN = ["日", "一", "二", "三", "四", "五", "六"]

# 排程短名（taskId 去掉 -<代號>）→ 頁面角色。角色決定座位、動作、會報規則。
ROLE_OF = {
    "morning": "morning",
    "incoming": "incoming",
    "daily-log": "daily-log",
    "todo-evening": "tomorrow",
    "weekly-review": "weekly",
    "wiki-lint": "wiki",
    "memory-tidy": "memory",
}
# 角色的名牌、名稱、負責（{a}＝助理名，{o}＝主人名）
ROLE_TEXT = {
    "morning": ("早安", "早安", "早上整理今天的行程、未讀信、待辦"),
    "incoming": ("訊息", "訊息", "整理 Gmail、Google Chat 新訊息，講定的會議建行事曆草稿"),
    "daily-log": ("日誌", "日誌", "寫每小時工作日誌"),
    "tomorrow": ("明天", "明天清單", "列明天的待辦候選，發到 Chat"),
    "weekly": ("回顧", "每週回顧", "整理最近 7 天做了什麼、被糾正的事"),
    "wiki": ("wiki", "wiki 整理", "整理知識庫：過時的句子、斷掉的連結、缺出處（做事時上 2F 知識庫書桌）"),
    "memory": ("記憶", "記憶整理", "把日誌裡重要的事收進長期記錄（做事時上 2F 知識庫書桌）"),
    "diary": ("日記", "{a}日記", "寫{a}自己的工作日記（到談心室寫）"),
}


# ---------- 設定 ----------

def load_config():
    path = os.path.join(HERE, "office_config.json")
    if "--config" in sys.argv:
        i = sys.argv.index("--config")
        if i + 1 < len(sys.argv):
            path = sys.argv[i + 1]
    with open(path, encoding="utf-8") as f:
        c = json.load(f)
    for k in ("agent_dir", "code", "assistant_name", "owner_name", "csv_path"):
        if not c.get(k):
            raise SystemExit(f"設定檔 {path} 少了 {k}")
    c["agent_dir"] = os.path.abspath(os.path.expanduser(c["agent_dir"])).rstrip("/\\")
    c.setdefault("company_in", "10:00")
    c.setdefault("company_out", "19:00")
    c.setdefault("interval_sec", 30 if not IS_WIN else 60)
    set_timezone(c.get("timezone", "Asia/Taipei"))
    c["state_dir"] = os.path.expanduser(c.get("state_dir") or default_state_dir(c["code"]))
    return c


def default_state_dir(code, is_win=None, env=None):
    """狀態資料夾（log、鎖、快取）：Mac ~/.local/state/buddyos-office/<代號>；Windows %LOCALAPPDATA%\\buddyos-office\\<代號>。"""
    is_win = IS_WIN if is_win is None else is_win
    env = os.environ if env is None else env
    if is_win:
        base = env.get("LOCALAPPDATA") or os.path.join(HOME, "AppData", "Local")
        return os.path.join(base, "buddyos-office", code)
    return os.path.join(HOME, ".local", "state", "buddyos-office", code)


def projects_dir(cfg, env=None):
    """Claude Code 對話紀錄資料夾：設定檔 claude_projects_dir ＞ 環境變數 CLAUDE_CONFIG_DIR/projects ＞ ~/.claude/projects
    （Windows 的 ~ 是 %USERPROFILE%）。"""
    env = os.environ if env is None else env
    if cfg.get("claude_projects_dir"):
        return os.path.expanduser(cfg["claude_projects_dir"])
    if env.get("CLAUDE_CONFIG_DIR"):
        return os.path.join(os.path.expanduser(env["CLAUDE_CONFIG_DIR"]), "projects")
    return os.path.join(HOME, ".claude", "projects")


def hm_to_min(s, default):
    try:
        h, m = s.split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return default


# ---------- 時間工具 ----------

def parse_ts(s):
    try:
        return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except Exception:
        return None


def set_timezone(name):
    """設定檔的 timezone（office_setup.py 從 plugin 的 pack/pack.json 寫進來）：
    Asia/Taipei → 固定 +08:00（跟以前一樣）；空字串 → 電腦的時區；其他 IANA 名 → zoneinfo（這台沒有時區資料就用電腦的時區）。"""
    global TZ
    name = name.strip() if isinstance(name, str) else ""
    if name == "Asia/Taipei":
        TZ = TP
        return
    TZ = None
    if name:
        try:
            from zoneinfo import ZoneInfo   # Python 3.9 起；Windows 沒裝 tzdata 時會找不到
            TZ = ZoneInfo(name)
        except Exception:
            TZ = None


def tp_iso(ts):
    if TZ is TP:
        return datetime.fromtimestamp(ts, TP).strftime("%Y-%m-%dT%H:%M:%S+08:00")
    dt = datetime.fromtimestamp(ts, TZ) if TZ is not None else datetime.fromtimestamp(ts).astimezone()
    return dt.isoformat(timespec="seconds")


# ---------- 排程清單（Claude Desktop） ----------

SESSIONS_NAME = "claude-code-sessions"
EXT_DIR_NAME = "Claude Extensions"
EXT_NAME = "buddyos-mcp"          # 擴充 manifest.json 的 name（資料夾名會變：組織派發 ant.dir.ant.<hash>.buddyos-mcp、本機自己裝 local.mcpb.buddyos.buddyos-mcp）
SEARCH_DEPTH = 4                    # 往下搜幾層（%LOCALAPPDATA%\Claude-Data\claude_xxx 是第 2 層）
SEARCH_SECONDS = 15                 # 搜尋最多幾秒
SEARCH_MAX_DIRS = 50000             # 搜尋最多看幾個資料夾
SEARCH_SKIP = {"temp", "tmp", "node_modules", "microsoft", "google", "mozilla", "packages", "pip", "npm-cache",
               "crashdumps", "caches", ".git", "__pycache__"}   # 大又不會有 Claude 資料的（Packages 另外照名字找）


def _local(env):
    return env.get("LOCALAPPDATA") or os.path.join(HOME, "AppData", "Local")


def _roaming(env):
    return env.get("APPDATA") or os.path.join(HOME, "AppData", "Roaming")


def _listdir(p):
    try:
        return sorted(os.listdir(p))
    except OSError:
        return []


def claude_app_dirs(is_win=None, env=None, platform=None):
    """Claude 桌面 App 的資料夾「候選清單」（可能不只一個，照順序；不一定都存在）。roll_call 每輪只看這份，不往下搜。
    Mac：~/Library/Application Support/Claude，再加同一層其他 Claude 開頭的資料夾。
    Windows：%APPDATA%\\Claude（一般安裝）、
      %LOCALAPPDATA%\\Packages\\Claude*\\LocalCache\\Roaming\\Claude（Microsoft Store 版）、
      %LOCALAPPDATA%\\Claude-Data\\claude_*（2026-11-05 一台 Windows 11 實機在這裡）。"""
    is_win = IS_WIN if is_win is None else is_win
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    if is_win:
        out = [os.path.join(_roaming(env), "Claude")]
        pk = os.path.join(_local(env), "Packages")
        for n in _listdir(pk):
            if n.lower().startswith("claude") or "anthropic" in n.lower():
                out.append(os.path.join(pk, n, "LocalCache", "Roaming", "Claude"))
        cd = os.path.join(_local(env), "Claude-Data")
        for n in _listdir(cd):
            if n.lower().startswith("claude") and os.path.isdir(os.path.join(cd, n)):
                out.append(os.path.join(cd, n))
        if os.path.isdir(os.path.join(cd, SESSIONS_NAME)) or os.path.isdir(os.path.join(cd, EXT_DIR_NAME)):
            out.append(cd)
        return out
    if platform == "darwin":
        sup = os.path.join(HOME, "Library", "Application Support")
        out = [os.path.join(sup, "Claude")]
        for n in _listdir(sup):
            if n.lower().startswith("claude") and n != "Claude" and os.path.isdir(os.path.join(sup, n)):
                out.append(os.path.join(sup, n))
        return out
    return [os.path.join(HOME, ".config", "Claude")]


def search_bases(is_win=None, env=None, platform=None):
    """候選清單都沒有排程清單時，往下搜的起點。Windows：%LOCALAPPDATA%、%APPDATA%；Mac：Application Support 底下 Claude 開頭的資料夾。"""
    is_win = IS_WIN if is_win is None else is_win
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    if is_win:
        return [_local(env), _roaming(env)]
    if platform == "darwin":
        sup = os.path.join(HOME, "Library", "Application Support")
        return [os.path.join(sup, n) for n in _listdir(sup) if n.lower().startswith("claude")]
    return [os.path.join(HOME, ".config")]


def _is_app_dir(names):
    low = {n.lower() for n in names}
    return SESSIONS_NAME in low or EXT_DIR_NAME.lower() in low


def search_app_dirs(bases, max_depth=SEARCH_DEPTH, time_limit=SEARCH_SECONDS, max_dirs=SEARCH_MAX_DIRS, clock=time.monotonic):
    """在 bases 底下一層一層找「裡面有 claude-code-sessions 或 Claude Extensions」的資料夾。
    有深度、時間、資料夾數三個上限，到了就停。回傳 (找到的資料夾, 有沒有因為上限停下來)。不跟著捷徑（symlink）走。"""
    start = clock()
    found, seen, n = [], set(), 0
    level = [b for b in bases if os.path.isdir(b)]
    for depth in range(max_depth + 1):
        nxt = []
        for d in level:
            if clock() - start > time_limit or n >= max_dirs:
                return found, True
            key = os.path.normcase(os.path.abspath(d))
            if key in seen:
                continue
            seen.add(key)
            n += 1
            names = _listdir(d)
            if _is_app_dir(names):
                found.append(d)
                continue
            if depth == max_depth:
                continue
            for name in names:
                if name.lower() in SEARCH_SKIP:
                    continue
                p = os.path.join(d, name)
                if not os.path.islink(p) and os.path.isdir(p):
                    nxt.append(p)
        level = nxt
        if not level:
            break
    return found, False


def schedule_files(sessions_dir):
    """claude-code-sessions/<帳號>/<組織>/scheduled-tasks.json 全部列出來。"""
    out = []
    for a in _listdir(sessions_dir):
        pa = os.path.join(sessions_dir, a)
        if not os.path.isdir(pa):
            continue
        for o in _listdir(pa):
            p = os.path.join(pa, o, "scheduled-tasks.json")
            if os.path.isfile(p):
                out.append(p)
    return out


def _manifest(path):
    try:
        with open(path, encoding="utf-8") as f:
            m = json.load(f)
        return m if isinstance(m, dict) else {}
    except Exception:
        return {}


def buddyos_extensions(ext_root):
    """Claude Extensions 資料夾裡哪幾個是「BuddyOS 個人助理」擴充：看 manifest.json 的 name，不看資料夾名。"""
    out = []
    for n in _listdir(ext_root):
        ex = os.path.join(ext_root, n)
        if os.path.isdir(ex) and _manifest(os.path.join(ex, "manifest.json")).get("name") == EXT_NAME:
            out.append(ex)
    return out


def _mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0


def describe_app_dir(d):
    """一個候選資料夾的樣子：有沒有 claude-code-sessions、幾份排程清單、最近修改時間、有沒有助理擴充。"""
    sd = os.path.join(d, SESSIONS_NAME)
    has_s = os.path.isdir(sd)
    files = schedule_files(sd) if has_s else []
    er = os.path.join(d, EXT_DIR_NAME)
    exts = buddyos_extensions(er) if os.path.isdir(er) else []
    newest = max([_mtime(p) for p in files] or [_mtime(sd) if has_s else 0])
    return {"dir": d, "sessions_dir": sd if has_s else "", "schedule_files": files, "newest": newest,
            "extensions_dir": er if os.path.isdir(er) else "", "buddyos_extensions": exts}


def _rank(info):
    return (bool(info["schedule_files"]), bool(info["sessions_dir"]), info["newest"])


def locate_claude(search=True, is_win=None, env=None, platform=None, **limits):
    """找 Claude 桌面 App 的資料夾（排程清單、擴充）。先看候選清單；候選都沒有排程清單、search=True 時才往下搜（有上限）。
    找到多份時，選有 claude-code-sessions、有排程清單、最近修改的那份；擴充另外選有助理擴充、最近修改的那份。
    回傳 {"candidates": [...全部候選...], "sessions_dir", "extensions_dir", "searched", "truncated"}。"""
    infos, keys = [], set()

    def add(d):
        k = os.path.normcase(os.path.abspath(d))
        if k not in keys and os.path.isdir(d):
            keys.add(k)
            infos.append(describe_app_dir(d))

    for d in claude_app_dirs(is_win=is_win, env=env, platform=platform):
        add(d)
    searched = truncated = False
    if search and not any(i["schedule_files"] for i in infos):
        searched = True
        found, truncated = search_app_dirs(search_bases(is_win=is_win, env=env, platform=platform), **limits)
        for d in found:
            add(d)
    best = max(infos, key=_rank) if infos else None
    with_ext = [i for i in infos if i["buddyos_extensions"]]
    ext_best = max(with_ext, key=lambda i: (i is best, max(_mtime(x) for x in i["buddyos_extensions"]))) if with_ext else None
    return {"candidates": infos,
            "sessions_dir": best["sessions_dir"] if best else "",
            "extensions_dir": ext_best["extensions_dir"] if ext_best else "",
            "searched": searched, "truncated": truncated}


def valid_dir(p):
    return bool(p) and os.path.isdir(os.path.expanduser(p))


def sessions_roots(cfg, **kw):
    """排程清單的資料夾：設定檔 claude_sessions_dir 有寫、資料夾在 → 只讀它；沒寫或不在 → 候選清單（不往下搜，每輪都要快）。"""
    if valid_dir(cfg.get("claude_sessions_dir")):
        return [os.path.expanduser(cfg["claude_sessions_dir"])]
    out = [os.path.expanduser(cfg["claude_sessions_dir"])] if cfg.get("claude_sessions_dir") else []
    return out + [os.path.join(d, SESSIONS_NAME) for d in claude_app_dirs(**kw)]


def extension_roots(cfg, **kw):
    """擴充的資料夾（Claude Extensions）：設定檔 claude_extensions_dir 有寫、資料夾在 → 只讀它；不然用候選清單。"""
    if valid_dir(cfg.get("claude_extensions_dir")):
        return [os.path.expanduser(cfg["claude_extensions_dir"])]
    return [os.path.join(d, EXT_DIR_NAME) for d in claude_app_dirs(**kw)]


SCHEDULE_NOTE = {
    "desktop": "讀到 Claude Desktop 的排程清單（有沒有啟用、時間都有）",
    "folders": "找不到 Claude Desktop 的排程清單（{roots}），退回只看 ~/.claude/scheduled-tasks/ 有哪些排程：全部當啟用、沒有班表時間（跑 office_setup.py locate 搜位置）",
    "none": "找不到 Claude Desktop 的排程清單（{roots}），也沒有 ~/.claude/scheduled-tasks/：辦公室只會有人資（跑 office_setup.py locate 搜位置）",
}


def load_schedules(cfg, roots=None):
    """回傳 ({taskId: task}, 來源, 說明)。讀 claude-code-sessions/<帳號>/<組織>/scheduled-tasks.json，
    同一個 taskId 出現在好幾份時，用最近改過的那份。讀不到就改看：看 ~/.claude/scheduled-tasks/ 有哪些資料夾
    （沒有啟用與時間資訊），說明裡寫找過哪些地方。"""
    found = []
    roots = sessions_roots(cfg) if roots is None else roots
    for root in roots:
        if not os.path.isdir(root):
            continue
        for p in schedule_files(root):
            try:
                found.append((os.path.getmtime(p), p))
            except OSError:
                pass
    tasks = {}
    for mt, p in sorted(found):
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        for t in d.get("scheduledTasks") or []:
            if isinstance(t, dict) and t.get("id"):
                tasks[t["id"]] = t
    where = "、".join(roots) or "沒有可找的位置"
    if found:
        return tasks, "desktop", SCHEDULE_NOTE["desktop"]
    sk = os.path.join(os.path.dirname(projects_dir(cfg)), "scheduled-tasks")
    if os.path.isdir(sk):
        for n in os.listdir(sk):
            if os.path.isdir(os.path.join(sk, n)):
                tasks[n] = {"id": n, "enabled": True, "cronExpression": "", "displayName": ""}
        return tasks, "folders", SCHEDULE_NOTE["folders"].format(roots=where)
    return tasks, "none", SCHEDULE_NOTE["none"].format(roots=where)


def _cron_field(spec, lo, hi):
    out = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/", 1)
            step = max(1, int(s))
        if part in ("*", ""):
            a, b = lo, hi
        elif "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
        else:
            a = b = int(part)
        out.update(range(a, b + 1, step))
    return sorted(x for x in out if lo <= x <= hi)


def parse_cron(expr):
    """回傳 (days, times)：days＝星期幾 0–6（0＝週日），times＝一天中第幾分鐘。只看分、時、星期三欄。"""
    try:
        f = expr.split()
        if len(f) != 5:
            return None
        mins = _cron_field(f[0], 0, 59)
        hours = _cron_field(f[1], 0, 23)
        dows = sorted({d % 7 for d in _cron_field(f[4], 0, 7)})
        times = sorted(h * 60 + m for h in hours for m in mins)
        return dows, times
    except Exception:
        return None


def hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def shift_text(days, times):
    if not times:
        return "時間不明"
    if len(days) == 7:
        dt = "每天"
    elif days == [1, 2, 3, 4, 5]:
        dt = "週一到週五"
    elif len(days) == 1:
        dt = "每週" + DAYN[days[0]]
    else:
        dt = "每週" + "、".join(DAYN[d] for d in days)
    if len(times) == 1:
        return f"{dt} {hm(times[0])}"
    mins = {t % 60 for t in times}
    hours = [t // 60 for t in times]
    if len(mins) == 1 and hours == list(range(hours[0], hours[-1] + 1)):
        mm = mins.pop()
        return f"{dt} {hm(times[0])}～{hm(times[-1])}，每小時 :{mm:02d}"
    if len(times) <= 4:
        return dt + " " + "、".join(hm(t) for t in times)
    return f"{dt} {hm(times[0])}～{hm(times[-1])}，一天 {len(times)} 次"


def strip_owner_suffix(name, assistant):
    n = (name or "").strip()
    for a, b in (("（", "）"), ("(", ")")):
        suf = a + assistant + b
        if n.endswith(suf):
            n = n[: -len(suf)].strip()
    return n


def build_staff(cfg, tasks):
    """排程 → 員工列。只收 taskId 結尾是 -<代號> 的重複排程（有 cron）；一次性提醒（只有 fireAt）不算員工。
    停用的顯示「休假」。"""
    suffix = "-" + cfg["code"]
    a = cfg["assistant_name"]
    staff = []
    used = set()
    for tid in sorted(tasks):
        t = tasks[tid]
        if not tid.endswith(suffix):
            continue
        cron = t.get("cronExpression") or ""
        if not cron and t.get("fireAt"):
            continue  # 一次性提醒
        short = tid[: -len(suffix)]
        role = ROLE_OF.get(short)
        if role is None and re.search(r"journal|diary", short, re.I):
            role = "diary"
        if role in used:
            role = None
        if role:
            used.add(role)
        pid = role or short
        parsed = parse_cron(cron) if cron else None
        days, times = parsed if parsed else ([], [])
        enabled = bool(t.get("enabled", True))
        disp = strip_owner_suffix(t.get("displayName") or "", a) or short
        if role in ROLE_TEXT:
            tag, name, duty = (x.format(a=a, o=cfg["owner_name"]) for x in ROLE_TEXT[role])
        else:
            tag, name, duty = disp[:6], disp, "排程「" + disp + "」"
        shift = shift_text(days, times)
        if not enabled:
            shift = "停用中（原本 " + shift + "）"
        staff.append({"id": pid, "task": tid, "role": role or "other", "tag": tag, "name": name, "duty": duty,
                      "enabled": enabled, "days": days, "times": times, "shift": shift})
    return staff


# ---------- 對話紀錄 ----------

_HEAD = {}


def head_info(path, max_lines=400):
    hit = _HEAD.get(path)
    if hit:
        return tuple(hit)
    cwd, first_ts, sched, seen_user = _head_info(path, max_lines)
    if seen_user:
        _HEAD[path] = [cwd, first_ts, sched]
    return cwd, first_ts, sched


def _head_info(path, max_lines=400):
    cwd = first_ts = None
    sched = None
    seen_user = False
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                if i >= max_lines:
                    break
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                if cwd is None and o.get("cwd"):
                    cwd = o["cwd"]
                if first_ts is None and o.get("timestamp"):
                    first_ts = parse_ts(o["timestamp"])
                if o.get("type") == "user" and not seen_user:
                    seen_user = True
                    msg = o.get("message") or {}
                    c = msg.get("content") if isinstance(msg, dict) else None
                    text = c if isinstance(c, str) else ""
                    if isinstance(c, list):
                        for part in c:
                            if isinstance(part, dict) and part.get("type") == "text":
                                text = part.get("text") or ""
                                break
                    m = SCHED_RE.match(text or "")
                    origin = o.get("origin") or {}
                    if m:
                        sched = m.group(1)
                    elif isinstance(origin, dict) and origin.get("subkind") == "scheduled-trigger":
                        sched = "?"
                if cwd and seen_user:
                    break
    except OSError:
        pass
    return cwd, first_ts, sched, seen_user


def tail_info(path, nbytes=262144):
    last_ts = None
    stop = None
    api_err = False
    title = None
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            if size > nbytes:
                f.seek(size - nbytes)
                f.readline()
            data = f.read().decode("utf-8", errors="replace")
    except OSError:
        return None, None, False, None
    for line in data.splitlines():
        try:
            o = json.loads(line)
        except Exception:
            continue
        ts = parse_ts(o["timestamp"]) if o.get("timestamp") else None
        if ts and (last_ts is None or ts > last_ts):
            last_ts = ts
        if o.get("type") == "custom-title" and isinstance(o.get("customTitle"), str):
            title = o["customTitle"]
        if o.get("type") == "assistant":
            msg = o.get("message") or {}
            stop = msg.get("stop_reason") if isinstance(msg, dict) else None
            api_err = bool(o.get("isApiErrorMessage"))
    return last_ts, stop, api_err, title


def session_title(path, tail_title):
    if tail_title:
        return tail_title
    try:
        with open(os.path.join(path[:-6], "custom-title.json"), encoding="utf-8") as f:
            t = json.load(f).get("customTitle")
            return t if isinstance(t, str) and t.strip() else None
    except Exception:
        return None


def load_repos(agent_dir):
    """有 000_Agent/knowledge/REPOS.md 就讀專案名對照，沒有就回空的（用資料夾名）。"""
    rows = []
    section = ""
    try:
        with open(os.path.join(agent_dir, "000_Agent", "knowledge", "REPOS.md"), encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s.startswith("#"):
                    section = s.lstrip("#").strip()
                    continue
                if not s.startswith("|"):
                    continue
                parts = [p.strip() for p in s.strip("|").split("|")]
                is_project = section == "專案"
                col = 2 if is_project else 1
                if len(parts) > col and (parts[col].startswith("/") or re.match(r"^[A-Za-z]:[\\/]", parts[col])) and parts[0]:
                    rows.append((parts[col].rstrip("/\\"), parts[0], 0 if is_project else 1))
    except OSError:
        pass
    rows.sort(key=lambda r: (-len(r[0]), r[2]))
    return [(p, n) for p, n, _ in rows]


def _under(c, base):
    if IS_WIN:
        c, base = c.lower().replace("/", "\\"), base.lower().replace("/", "\\")
        return c == base or c.startswith(base + "\\")
    return c == base or c.startswith(base + "/")


def project_name(cwd, repos, cfg):
    if not cwd:
        return "未知資料夾"
    c = cwd.rstrip("/\\")
    if _under(c, cfg["agent_dir"]):
        return cfg["assistant_name"] + "（助理）"
    for path, name in repos:
        if _under(c, path):
            return name
    return os.path.basename(c) or c


# ---------- 知識庫、傳真機 ----------

def _count_files(root, want_md, skip_dirs):
    n = 0
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if not d.startswith(".") and d not in skip_dirs]
        for fn in fns:
            low = fn.lower()
            if fn.startswith(".") or low.startswith("readme") or low.startswith("index"):
                continue
            if want_md and not low.endswith(".md"):
                continue
            n += 1
    return n


def library_counts(cfg, now):
    cache = os.path.join(cfg["state_dir"], "library_cache.json")
    try:
        with open(cache, encoding="utf-8") as f:
            c = json.load(f)
        if now - c.get("at", 0) < LIB_TTL:
            return c["wiki"], c["refs"], c["at"]
    except Exception:
        pass
    wd = os.path.join(cfg["agent_dir"], "999_wiki")
    rd = os.path.join(cfg["agent_dir"], "200_Reference")
    wiki = _count_files(wd, True, {"_templates"}) if os.path.isdir(wd) else 0
    refs = _count_files(rd, False, {"raw"}) if os.path.isdir(rd) else 0
    _write_json(cache, {"at": now, "wiki": wiki, "refs": refs})
    return wiki, refs, now


def chat_inbox_count(cfg, now):
    """有收 Chat 資料庫（500_Messages/messages.db）才數過去 60 分鐘的筆數；沒有或讀不到回 None（頁面就不畫傳真機）。"""
    db = os.path.join(cfg["agent_dir"], "500_Messages", "messages.db")
    if not os.path.isfile(db):
        return None
    try:
        import sqlite3
        from urllib.parse import quote
        since = datetime.fromtimestamp(now - 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        con = sqlite3.connect("file:" + quote(db.replace("\\", "/")) + "?mode=ro", uri=True, timeout=2)
        try:
            n = con.execute("SELECT COUNT(*) FROM messages WHERE source='chat' AND sent_at_utc >= ?", (since,)).fetchone()[0]
        finally:
            con.close()
        return int(n)
    except Exception:
        return None


# ---------- 狀態檔 ----------

def _write_json(path, obj):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def _load_head_cache(cfg):
    try:
        with open(os.path.join(cfg["state_dir"], "head_cache.json"), encoding="utf-8") as f:
            _HEAD.update(json.load(f))
    except Exception:
        pass


def _save_head_cache(cfg):
    live = {p: v for p, v in _HEAD.items() if os.path.exists(p)}
    _write_json(os.path.join(cfg["state_dir"], "head_cache.json"), live)


def write_csv_atomic(out, text, tries=5):
    """先寫 .tmp 再換名，頁面不會讀到寫一半的檔。UTF-8、不帶 BOM、換行 \\n（Windows 也一樣）。
    Windows 上檔案剛好被別的程式開著時換名會失敗，等 0.2 秒再試，最多 tries 次。"""
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    for i in range(tries):
        try:
            os.replace(tmp, out)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.2)


# ---------- 主程式 ----------

def main(cfg):
    now = time.time()
    since_sched = now - LOOKBACK_DAYS * 86400
    since_temp = now - TEMP_WINDOW
    repos = load_repos(cfg["agent_dir"])
    tasks, sched_src, sched_note = load_schedules(cfg)
    PROJECTS = projects_dir(cfg)
    staff = build_staff(cfg, tasks)
    by_task = {s["task"]: s for s in staff}
    cand = {}       # taskId → (路徑, 修改時間, 開始時間)
    sessions = []   # (專案名, 標題, 人數, 修改時間)
    scanned = 0

    for proj in (os.listdir(PROJECTS) if os.path.isdir(PROJECTS) else []):
        pdir = os.path.join(PROJECTS, proj)
        if not os.path.isdir(pdir):
            continue
        for fn in os.listdir(pdir):
            if not fn.endswith(".jsonl"):
                continue
            path = os.path.join(pdir, fn)
            try:
                mt = os.path.getmtime(path)
            except OSError:
                continue
            sess_dir = os.path.join(pdir, fn[:-6], "subagents")
            sub_active = []
            if os.path.isdir(sess_dir):
                for sf in os.listdir(sess_dir):
                    if sf.endswith(".jsonl"):
                        sp = os.path.join(sess_dir, sf)
                        try:
                            if os.path.getmtime(sp) >= since_temp:
                                sub_active.append(sp)
                        except OSError:
                            pass
            if mt < since_sched and not sub_active:
                continue
            scanned += 1
            cwd, first_ts, sched = head_info(path)
            if sched:
                if sched in by_task and (sched not in cand or mt > cand[sched][1]):
                    cand[sched] = (path, mt, first_ts)
                continue  # 排程執行不算臨時工
            count = 0
            main_active = False
            ttl = None
            if mt >= since_temp:
                last_ts, _, _, tt = tail_info(path, 65536)
                if last_ts and last_ts >= since_temp:
                    count += 1
                    main_active = True
                    ttl = session_title(path, tt)
            for sp in sub_active:
                lt, _, _, _ = tail_info(sp, 65536)
                if lt and lt >= since_temp:
                    count += 1
            if count:
                name = project_name(cwd, repos, cfg)
                if not main_active:
                    ttl = session_title(path, tail_info(path, 65536)[3])
                sessions.append((name, (ttl or "未命名對話").strip()[:TITLE_LEN], count, mt))
    _save_head_cache(cfg)

    rows = []
    gen = tp_iso(now)
    meta = {
        "assistant": cfg["assistant_name"], "owner": cfg["owner_name"], "code": cfg["code"],
        "generated_at": gen, "company_in": hm_to_min(cfg["company_in"], 600),
        "company_out": hm_to_min(cfg["company_out"], 1140), "interval_sec": int(cfg["interval_sec"]),
        "schedule_source": sched_src, "schedule_note": sched_note,
        "platform": "windows" if IS_WIN else sys.platform, "version": "2",
    }
    for k, v in meta.items():
        rows.append({"kind": "meta", "id": k, "value": str(v)})

    lines = []
    for s in staff:
        r = {"kind": "staff", "id": s["id"], "name": s["name"], "role": s["role"], "enabled": "1" if s["enabled"] else "0",
             "days": " ".join(map(str, s["days"])), "times": " ".join(map(str, s["times"])), "shift": s["shift"],
             "title": s["duty"], "value": s["tag"]}
        c = cand.get(s["task"])
        info = tail_info(c[0]) if c else (None, None, False, None)
        last_ts, stop, api_err, _ = info
        if last_ts:
            stalled = (stop == "tool_use" and now - last_ts > STALL) or api_err
            result = "可能沒做完" if stalled else "做完"
            r["at"] = tp_iso(last_ts)
            if s["role"] == "incoming":
                r["result_mail"] = r["result_chat"] = r["result_calendar"] = result
            else:
                r["result"] = result
            lines.append(f"{s['name']}（{s['task']}）：{tp_iso(last_ts)} 最後活動，{result}")
        else:
            lines.append(f"{s['name']}（{s['task']}）：找不到最近 {LOOKBACK_DAYS} 天的執行" + ("" if s["enabled"] else "（停用中）"))
        rows.append(r)

    # 一場對話一間會議室；陪寫日記的對話不進會議室，只寫人數
    talk_n = sum(c for n, t, c, _ in sessions if TALK_RE.search(t or ""))
    meet = [x for x in sessions if not TALK_RE.search(x[1] or "")]
    meet.sort(key=lambda x: (-x[2], -x[3]))
    total = sum(x[2] for x in meet) + talk_n
    rows.append({"kind": "temps", "id": "temps", "at": gen, "count": str(sum(x[2] for x in meet))})
    for n, t, c, _ in meet[:MAX_SESSIONS]:
        rows.append({"kind": "session", "name": n, "title": t, "count": str(c), "at": gen})
    if talk_n:
        rows.append({"kind": "talk", "id": "talk", "at": gen, "count": str(talk_n)})
    inbox = chat_inbox_count(cfg, now)
    if inbox is not None:
        rows.append({"kind": "inbox", "id": "inbox", "name": "Chat", "at": gen, "count": str(inbox)})
    wiki, refs, lib_at = library_counts(cfg, now)
    rows.append({"kind": "library", "id": "library", "name": "知識庫", "at": tp_iso(lib_at), "count": str(wiki), "value": str(refs)})
    rows.append({"kind": "staff", "id": "hr", "name": "人資", "role": "hr", "enabled": "1", "at": gen,
                 "result": f"點名 {total} 人", "shift": f"全天，每 {int(cfg['interval_sec'])} 秒（電腦排程）",
                 "title": "點名：看各排程最近一次有沒有跑完、這小時有幾個臨時工，寫成 csv 給這頁讀", "value": "人資"})

    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_HEADER, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in CSV_HEADER})
    out = os.path.join(cfg["agent_dir"], *cfg["csv_path"].replace("\\", "/").split("/"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    write_csv_atomic(out, buf.getvalue())

    if "-v" in sys.argv:
        print(f"  排程來源：{sched_src}（{sched_note}），代號 {cfg['code']} 的重複排程 {len(staff)} 個")
        print(f"  對話紀錄：{PROJECTS}" + ("" if os.path.isdir(PROJECTS) else "（不存在）"))
        for l in lines:
            print("  " + l)
        for n, t, c, _ in meet:
            print(f"  臨時工 {n}｜{t}｜{c} 人")
        print(f"  談心室：{talk_n} 人；傳真機：{inbox if inbox is not None else '沒有收 Chat 資料庫（不畫傳真機）'}；知識庫：wiki {wiki}、參考 {refs}")
    print(f"人資點名 {gen[11:16]}：員工 {len(staff)} 位（啟用 {sum(1 for s in staff if s['enabled'])}）；"
          f"臨時工 {total} 人（{len(meet)} 場對話）；掃了 {scanned} 份對話；輸出 {out}")


LOG_MAX = 1024 * 1024    # roll_call.log 超過 1MB 就改名成 roll_call.log.old 重開（只留一份舊的）


def setup_output(cfg):
    """終端機印中文不出錯（Windows 的 cp950 主控台）；帶 --log 時把輸出接到狀態資料夾的 roll_call.log。"""
    if "--log" in sys.argv:
        log = os.path.join(cfg["state_dir"], "roll_call.log")
        try:
            if os.path.getsize(log) > LOG_MAX:
                os.replace(log, log + ".old")
        except OSError:
            pass
        f = open(log, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f
        return
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def try_lock(lf, is_win=None):
    """不讓兩輪同時跑。Mac 用 fcntl.flock；Windows 用 msvcrt.locking 鎖檔案第 1 個位元組（程式結束自動放開）。
    拿到鎖回 True，別人拿著回 False。"""
    is_win = IS_WIN if is_win is None else is_win
    try:
        if is_win:
            import msvcrt
            lf.seek(0)
            msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def run_locked():
    cfg = load_config()
    os.makedirs(cfg["state_dir"], exist_ok=True)
    setup_output(cfg)
    lf = open(os.path.join(cfg["state_dir"], "roll_call.lock"), "a+")
    if not try_lock(lf):
        print("上一輪還在跑，這輪跳過")
        return
    _load_head_cache(cfg)
    try:
        main(cfg)
    except Exception as e:
        print(f"人資點名失敗：{type(e).__name__}: {e}")
        raise


if __name__ == "__main__":
    run_locked()
