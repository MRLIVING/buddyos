#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""建立我的辦公室（buddyos-office）的安裝小幫手：只用 Python 內建模組，Mac、Windows 都能跑。

用法（<家>＝助理資料夾；Windows 把 python3 換成 py -3 或 python）：
  python3 office_setup.py detect   --agent-dir "<家>" [--code X]  讀代號（資料夾名算的對不上排程名時，從排程名推）、助理名、主人名、Python、Claude 資料夾候選、排程清單和對話紀錄位置（只讀）
  python3 office_setup.py install  --agent-dir "<家>"           把人資點名程式抄進 <家>/000_Agent/office/、寫設定檔（含搜到的 Claude 資料夾位置）、csv 不進存檔點
  python3 office_setup.py locate   --agent-dir "<家>"           重新搜 Claude 桌面 App 的資料夾（排程清單、擴充），寫進設定檔（已有效的值保留）
  python3 office_setup.py schedule --agent-dir "<家>" [--dry-run]  裝定時執行：Mac launchd 每 30 秒；Windows 工作排程器每 1 分鐘＋登入時
  python3 office_setup.py ext     [--agent-dir "<家>"]          查「BuddyOS 個人助理」桌面擴充的版本有沒有含唯讀標記（≥ MIN_EXT）
  python3 office_setup.py check    --agent-dir "<家>"           讀回對帳：csv 多久前更新、員工幾位、會議室有哪些對話、定時執行狀態

每一個指令最後一行印「結果：OK」或「結果：要處理：<原因>」，exit code 0／1。
Windows：Claude 資料夾位置 2026-11-05 在一台 Windows 11 實機確認（%LOCALAPPDATA%\\Claude-Data\\claude_*），其他步驟待驗；
路徑和指令的產生有測試（tests/office/test_office_setup.py 模擬 Windows）。
"""
import argparse
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import roll_call  # noqa: E402  同資料夾的人資點名程式（共用找 Claude 資料夾的寫法）

HOME = os.path.expanduser("~")
MIN_EXT = "0.7.1"                     # 擴充從這版起，read_note 等唯讀工具標 readOnlyHint，頁面才能每 30 秒自己讀
EXT_KEY = roll_call.EXT_NAME          # 擴充 manifest.json 的 name（認擴充看這個，不看資料夾名）
OFFICE_REL = "000_Agent/office"       # 助理資料夾裡放人資點名程式、設定檔、csv、頁面的地方
CSV_REL = OFFICE_REL + "/office.csv"
GITIGNORE_LINE = "000_Agent/office/office.csv*"

# 組織設定：背景排程名、Windows 排程資料夾、擴充顯示名、時區、班表都從 plugin 的 pack/pack.json 讀。
# 排程名、資料夾名裝好後不要改：名字一改，已經裝好的辦公室會變成兩份。
PLUGIN_DIR = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
PACK_JSON = os.path.join(PLUGIN_DIR, "pack", "pack.json")


def load_pack(path=PACK_JSON):
    """pack.json → dict；讀不到、格式不對回 {}（用到必填的欄位時才報錯）。"""
    try:
        with open(path, encoding="utf-8") as f:
            p = json.load(f)
    except (OSError, ValueError):
        return {}
    return p if isinstance(p, dict) else {}


PACK = load_pack()


def pack_str(key, pack=None):
    """必填的字串設定；沒有就停下來（plugin 沒裝好），不自己猜一個名字（猜錯會裝出第二份辦公室）。"""
    v = (PACK if pack is None else pack).get(key)
    if not isinstance(v, str) or not v:
        raise SystemExit(f"plugin 的 pack/pack.json 讀不到或沒寫 {key}，可能是 plugin 沒裝好")
    return v


def pack_timezone(pack=None):
    """時區：pack.json 的 timezone；空字串＝電腦的時區。沒寫這一欄 → Asia/Taipei（跟以前一樣）。"""
    v = (PACK if pack is None else pack).get("timezone", "Asia/Taipei")
    return v if isinstance(v, str) else ""


def pack_work_hours(pack=None):
    """班表預設（上班、下班 HH:MM）：pack.json 的 work_hours.start／end；沒寫 → 10:00、19:00。"""
    wh = (PACK if pack is None else pack).get("work_hours")
    wh = wh if isinstance(wh, dict) else {}
    ok = lambda s: isinstance(s, str) and re.fullmatch(r"\d{1,2}:\d{2}", s)  # noqa: E731
    return (wh["start"] if ok(wh.get("start")) else "10:00", wh["end"] if ok(wh.get("end")) else "19:00")


def mac_label_tmpl(pack=None):
    return pack_str("office_job_label", pack) + ".{code}"


def win_task_tmpl(pack=None):
    return pack_str("office_win_folder", pack) + "office-{code}"


def ext_display_name(pack=None):
    return pack_str("mcp_display_name", pack)


MAC_LABEL = mac_label_tmpl() if PACK else None   # <office_job_label>.{code}
WIN_TASK = win_task_tmpl() if PACK else None      # <office_win_folder>office-{code}


def say(*a):
    print(*a, flush=True)


def done(ok, why=""):
    say("結果：OK" if ok else "結果：要處理：" + why)
    return 0 if ok else 1


def is_windows(args):
    return (getattr(args, "platform", None) or ("windows" if os.name == "nt" else "mac")) == "windows"


# ---------- 從助理資料夾讀身分（不問使用者） ----------

def _posix_cksum(data):
    """跟 Mac／Linux／Git Bash 的 `printf '%s' "<位置>" | cksum` 第一個數字一樣（POSIX CRC）。"""
    crc = 0
    for b in data:
        crc ^= b << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) if crc & 0x80000000 else (crc << 1)
            crc &= 0xFFFFFFFF
    n = len(data)
    while n:
        crc ^= (n & 0xFF) << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) if crc & 0x80000000 else (crc << 1)
            crc &= 0xFFFFFFFF
        n >>= 8
    return (~crc) & 0xFFFFFFFF


def agent_code(agent_dir):
    """照 buddyos-schedules 第 3 步算代號：資料夾最後一段 → 小寫、英數以外換 -、併連續 -、去頭尾 -；空的用 cksum 前 6 碼。"""
    base = re.split(r"[\\/]", agent_dir.rstrip("/\\"))[-1]
    c = re.sub(r"[^a-z0-9]", "-", base.lower())
    c = re.sub(r"-+", "-", c).strip("-")
    return c or str(_posix_cksum(agent_dir.encode("utf-8")))[:6]


# 排程名是「<短名>-<代號>」；短名照 roll_call 認得的角色，加上每週整理的新名字。
SCHEDULE_SHORTS = tuple(sorted(set(roll_call.ROLE_OF) | {"weekly-tidy"}, key=len, reverse=True))


def schedule_codes(task_ids):
    """排程名「<已知短名>-<代號>」裡出現過的代號，照字母排。"""
    codes = set()
    for t in task_ids:
        for short in SCHEDULE_SHORTS:
            if t.startswith(short + "-") and len(t) > len(short) + 1:
                codes.add(t[len(short) + 1:])
                break
    return sorted(codes)


def infer_code(task_ids):
    """從排程名推代號：認得的排程全部是同一個代號才回它；一個都對不上、或有兩個以上代號（一台電腦好幾個助理，
    分不出哪個是這個資料夾的）回 None，不猜——猜錯會把別的助理的排程當成自己的員工。
    起因：使用者的資料夾叫 my-agent，排程卻是 morning-my-agent-2（建排程時用的資料夾名不同），照資料夾名算會對不上。"""
    codes = schedule_codes(task_ids)
    return codes[0] if len(codes) == 1 else None


def _profile_value(path, key):
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^[ \t]*[-*][ \t]*" + key + r"[ \t]*[：:][ \t]*(.*)$", line)
                if m:
                    v = m.group(1).strip()
                    return "" if v in ("", "（跳過）", "(跳過)") else v
    except OSError:
        pass
    return ""


def read_identity(agent_dir):
    prof = os.path.join(agent_dir, "000_Agent", "profile")
    return {
        "code": agent_code(agent_dir),
        "assistant_name": _profile_value(os.path.join(prof, "soul.md"), "名字") or "助理",
        "owner_name": _profile_value(os.path.join(prof, "user.md"), "稱呼") or "主人",
    }


def check_agent_dir(agent_dir):
    d = os.path.abspath(os.path.expanduser(agent_dir))
    if not os.path.isdir(os.path.join(d, "000_Agent")):
        return None
    return d


# ---------- Python ----------

def python_for_schedule(is_win, exe=None):
    """定時執行要用的 Python 絕對路徑。Windows 用同資料夾的 pythonw.exe（每分鐘跑時不跳黑視窗）；沒有就用 python.exe。"""
    exe = exe or sys.executable
    if is_win:
        d = os.path.dirname(exe)
        for n in ("pythonw.exe", "pythonw3.exe"):
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p, ""
        return exe, "找不到 pythonw.exe，改用 python.exe：每分鐘可能閃一下黑視窗"
    w = shutil.which("python3")
    if w and os.path.realpath(w) == os.path.realpath(exe):
        return w, ""          # 例：/opt/homebrew/bin/python3（升級 Python 後路徑不變）
    return exe, ""


def python_warnings(exe, is_win):
    out = []
    if is_win and "windowsapps" in exe.lower():
        out.append("這個 Python 是 Microsoft Store 版（路徑含 WindowsApps）：背景執行可能讀不到檔或寫到別的地方，建議照 buddyos-preflight 用 winget 裝 python.org 版")
    if sys.version_info < (3, 8):
        out.append("Python 版本太舊（要 3.8 以上）")
    return out


# ---------- 找 Claude 桌面 App 的資料夾（locate） ----------

LOCATE_KEYS = ("claude_sessions_dir", "claude_extensions_dir")


def _limits(args):
    out = {}
    if getattr(args, "max_depth", None) is not None:
        out["max_depth"] = args.max_depth
    if getattr(args, "time_limit", None) is not None:
        out["time_limit"] = args.time_limit
    return out


def locate_summary(loc):
    """給人看的搜尋結果：全部候選、選了哪個、有沒有往下搜、有沒有碰到上限。"""
    def fmt(t):
        return datetime.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M") if t else ""
    return {
        "sessions_dir": loc["sessions_dir"], "extensions_dir": loc["extensions_dir"],
        "searched": loc["searched"], "truncated": loc["truncated"],
        "candidates": [{"dir": i["dir"], "sessions_dir": i["sessions_dir"], "schedule_files": len(i["schedule_files"]),
                        "newest": fmt(i["newest"]), "buddyos_extensions": [os.path.basename(x) for x in i["buddyos_extensions"]]}
                       for i in loc["candidates"]],
    }


def locate_miss_text(loc):
    why = "搜到上限就停了（深度、時間或資料夾數）" if loc["truncated"] else "候選位置和往下搜都沒有"
    return ("找不到 Claude 桌面 App 的排程清單（scheduled-tasks.json）：" + why +
            "。請使用者在 Claude 桌面 App 打開排程頁確認排程還在；位置真的不同就照 SKILL.md 排查表 C 手動寫 claude_sessions_dir")


def apply_locate(cfg, old, loc):
    """把搜到的位置寫進設定 cfg。設定檔原本就有值、而且資料夾在 → 保留（使用者或維護者手動改過的不蓋掉）。
    回傳一行一行的說明。"""
    notes = []
    for key, found in (("claude_sessions_dir", loc["sessions_dir"]), ("claude_extensions_dir", loc["extensions_dir"])):
        prev = old.get(key)
        if roll_call.valid_dir(prev):
            cfg[key] = prev
            same = found and os.path.normcase(os.path.abspath(os.path.expanduser(prev))) == os.path.normcase(os.path.abspath(found))
            notes.append(f"{key}：保留 {prev}" + ("" if same or not found else f"（設定檔原本的值有效；搜到的 {found} 沒用）"))
        elif found:
            cfg[key] = found
            notes.append(f"{key}：寫入 {found}" + (f"（原本的 {prev} 不存在，換掉）" if prev else ""))
        elif prev:
            cfg[key] = prev
            notes.append(f"{key}：原本的 {prev} 不存在、也沒搜到別的，先留著")
        else:
            cfg.pop(key, None)
            notes.append(f"{key}：沒搜到，不寫（點名程式照候選清單找）")
    return notes


def read_config_file(cp):
    try:
        with open(cp, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def write_config_file(cp, cfg):
    with open(cp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")


def cmd_locate(args):
    d = check_agent_dir(args.agent_dir)
    if not d:
        return done(False, f"{args.agent_dir} 底下沒有 000_Agent，不是助理資料夾")
    loc = roll_call.locate_claude(search=True, is_win=is_windows(args), **_limits(args))
    say(json.dumps(locate_summary(loc), ensure_ascii=False, indent=2))
    cp = os.path.join(d, *OFFICE_REL.split("/"), "office_config.json")
    if not os.path.isfile(cp):
        return done(False, "還沒有設定檔，先跑 install（install 會順便搜、寫進設定檔）")
    old = read_config_file(cp)
    cfg = dict(old)
    for n in apply_locate(cfg, old, loc):
        say(n)
    write_config_file(cp, cfg)
    say("設定檔：" + cp)
    if not cfg.get("claude_sessions_dir"):
        return done(False, locate_miss_text(loc))
    return done(True)


# ---------- detect ----------

def cmd_detect(args):
    d = check_agent_dir(args.agent_dir)
    if not d:
        return done(False, f"{args.agent_dir} 底下沒有 000_Agent，不是助理資料夾")
    win = is_windows(args)
    ident = read_identity(d)
    cfg = {"agent_dir": d, **ident}
    try:
        old = load_office_config(d)
    except Exception:
        old = {}
    for k in LOCATE_KEYS + ("claude_projects_dir",):
        if old.get(k):
            cfg[k] = old[k]
    loc = roll_call.locate_claude(search=True, is_win=win, **_limits(args))
    if not roll_call.valid_dir(cfg.get("claude_sessions_dir")) and loc["sessions_dir"]:
        cfg["claude_sessions_dir"] = loc["sessions_dir"]        # 只讀：先照搜到的看，install 才寫進設定檔
    roots = roll_call.sessions_roots(cfg, is_win=win)
    found = [p for r in roots for p in roll_call.schedule_files(r)]
    tasks, src, note = roll_call.load_schedules(cfg, roots)
    folder_code = ident["code"]
    code_source = "資料夾名"
    if getattr(args, "code", None):
        ident["code"], code_source = args.code, "--code"
    mine = sorted(t for t in tasks if t.endswith("-" + ident["code"]))
    guessed = None
    if tasks and not mine and code_source != "--code":
        guessed = infer_code(tasks)
        if guessed:
            ident["code"], code_source = guessed, "排程名"
            mine = sorted(t for t in tasks if t.endswith("-" + guessed))
    cfg["code"] = ident["code"]
    exe, w = python_for_schedule(win)
    info = {
        "agent_dir": d, **ident,
        "code_source": code_source, "code_from_folder": folder_code,
        "platform": "windows" if win else "mac",
        "python": sys.executable, "python_version": sys.version.split()[0],
        "python_for_schedule": exe,
        "projects_dir": roll_call.projects_dir(cfg),
        "projects_dir_exists": os.path.isdir(roll_call.projects_dir(cfg)),
        "claude_dirs": locate_summary(loc),
        "schedule_roots": roots, "schedule_files": found, "schedule_source": src, "schedule_note": note,
        "my_schedules": mine,
        "state_dir": roll_call.default_state_dir(ident["code"], is_win=win),
        "csv_path": CSV_REL,
    }
    say(json.dumps(info, ensure_ascii=False, indent=2))
    warns = python_warnings(exe, win) + ([w] if w else [])
    if not loc["sessions_dir"] and not roll_call.valid_dir(old.get("claude_sessions_dir")):
        warns.append(locate_miss_text(loc))
    if ident["assistant_name"] == "助理":
        warns.append("soul.md 沒寫「- 名字：」，頁面先叫「助理辦公室」；使用者想改就在 soul.md 補名字，再說「辦公室壞了」重產頁面")
    if guessed:
        warns.append(f"代號照排程名推成 {guessed}（資料夾名算出來是 {folder_code}，排程名對不上）：這台的排程只有這個代號，"
                     f"但也可能是別的助理的排程（例：這個助理還沒建排程、只有另一個助理建過）；跟使用者確認是這個助理的，install 時加 --code {guessed}")
    many = schedule_codes(tasks) if tasks and not mine else []
    if len(many) > 1:
        warns.append(f"排程裡有好幾個代號（{'、'.join(many)}），可能是一台電腦有好幾個助理，不猜是哪個：跟使用者確認後用 --code 指定")
    if tasks and not mine:
        warns.append(f"排程清單裡沒有名字結尾是 -{ident['code']} 的排程（看到的：{'、'.join(sorted(tasks)[:8])}）：代號可能不一樣，install 時用 --code 指定")
    if not info["projects_dir_exists"]:
        warns.append("找不到對話紀錄資料夾 " + info["projects_dir"] + "：會議室會一直是空的（還沒用過 Claude Code 的 Code 分頁？）")
    for x in warns:
        say("注意：" + x)
    return done(True)


# ---------- install ----------

def ensure_gitignore(agent_dir, line=GITIGNORE_LINE):
    p = os.path.join(agent_dir, ".gitignore")
    try:
        with open(p, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    if line in text.splitlines():
        return False
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        if text and not text.endswith("\n"):
            f.write("\n")
        f.write("# 辦公室的點名 csv 每 30 秒～1 分鐘就變，不進存檔點（buddyos-office）\n" + line + "\n")
    return True


def office_config(agent_dir, ident, is_win, old=None):
    old = old or {}
    cfg = {
        "agent_dir": agent_dir,
        "code": ident["code"],
        "assistant_name": ident["assistant_name"],
        "owner_name": ident["owner_name"],
        "csv_path": CSV_REL,
        "company_in": old.get("company_in", pack_work_hours()[0]),     # 固定班表，使用者可以自己改（改完不用重裝）
        "company_out": old.get("company_out", pack_work_hours()[1]),
        "interval_sec": 60 if is_win else 30,
        "timezone": old.get("timezone", pack_timezone()),     # 點名時間的時區（預設照 pack.json；空字串＝電腦的時區），roll_call.py 讀
    }
    for k in ("page_url", "state_dir", "claude_projects_dir") + LOCATE_KEYS:   # 頁面網址、使用者自己加的進階設定照留（Claude 資料夾另由 apply_locate 判斷）
        if old.get(k):
            cfg[k] = old[k]
    return cfg


def cmd_install(args):
    d = check_agent_dir(args.agent_dir)
    if not d:
        return done(False, f"{args.agent_dir} 底下沒有 000_Agent，不是助理資料夾")
    win = is_windows(args)
    ident = read_identity(d)
    if args.code:
        ident["code"] = args.code
    off = os.path.join(d, *OFFICE_REL.split("/"))
    os.makedirs(off, exist_ok=True)
    shutil.copyfile(os.path.join(HERE, "roll_call.py"), os.path.join(off, "roll_call.py"))
    cp = os.path.join(off, "office_config.json")
    old = read_config_file(cp) if os.path.isfile(cp) else {}
    cfg = office_config(d, ident, win, old)
    loc = roll_call.locate_claude(search=True, is_win=win, **_limits(args))
    notes = apply_locate(cfg, old, loc)
    write_config_file(cp, cfg)
    gi = ensure_gitignore(d)
    say(f"人資點名程式：{os.path.join(off, 'roll_call.py')}")
    say(f"設定檔：{cp}（代號 {cfg['code']}、助理 {cfg['assistant_name']}、主人 {cfg['owner_name']}、每 {cfg['interval_sec']} 秒）")
    say("Claude 資料夾：" + json.dumps(locate_summary(loc), ensure_ascii=False))
    for n in notes:
        say("  " + n)
    say(f"csv：{CSV_REL}" + ("；.gitignore 補了一行，csv 不進存檔點" if gi else ""))
    if not cfg.get("claude_sessions_dir"):
        say("注意：" + locate_miss_text(loc))
    return done(True)


# ---------- schedule ----------

def mac_plist(label, py, script, state_dir, interval=30):
    from xml.sax.saxutils import escape as e
    brand = pack_str("brand_name")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <!-- {e(brand)}的辦公室：人資點名每 {interval} 秒寫一次 csv（buddyos-office 建的） -->
  <key>Label</key><string>{e(label)}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{e(py)}</string>
    <string>-I</string>
    <string>{e(script)}</string>
    <string>--log</string>
  </array>
  <key>StartInterval</key><integer>{int(interval)}</integer>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PYTHONDONTWRITEBYTECODE</key><string>1</string>
    <key>PYTHONUTF8</key><string>1</string>
  </dict>
  <key>StandardErrorPath</key><string>{e(os.path.join(state_dir, "launchd.err"))}</string>
</dict>
</plist>
"""


def win_task_xml(user, pyw, script, workdir, start=None):
    """工作排程器的工作定義（schtasks /Create /XML 用）。兩個觸發：登入時、從今天 00:00 起；都每 1 分鐘重複、不設結束。
    用 XML 而不是 /SC MINUTE：路徑有中文、空白時引號不會亂；可以關掉「用電池時不跑」（筆電預設會擋）；上一輪沒跑完就不疊。"""
    from xml.sax.saxutils import escape as e
    start = start or datetime.date.today().strftime("%Y-%m-%dT00:00:00")
    rep = "<Repetition><Interval>PT1M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>"
    brand = pack_str("brand_name")
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>{e(brand)}的辦公室：人資點名每 1 分鐘寫一次 csv（buddyos-office 建的）</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>{e(user)}</UserId>
      {rep}
    </LogonTrigger>
    <TimeTrigger>
      <Enabled>true</Enabled>
      <StartBoundary>{start}</StartBoundary>
      {rep}
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{e(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT5M</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{e(pyw)}</Command>
      <Arguments>{e(win_arguments(script))}</Arguments>
      <WorkingDirectory>{e(workdir)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def win_arguments(script):
    """pythonw 的參數：路徑一律加雙引號（中文、空白都沒問題；Windows 路徑本來就不能有雙引號）。"""
    return f'-I "{script}" --log'


def win_user(env=None):
    env = os.environ if env is None else env
    u = env.get("USERNAME") or ""
    dom = env.get("USERDOMAIN") or ""
    return f"{dom}\\{u}" if dom and u else u


def win_commands(task, xml_path, pyw, script):
    """回傳 (建立, 立刻跑一次, 查狀態, 退路)。前三個給 subprocess 用（list，Python 自己處理引號）；退路是給人貼的一行字。"""
    create = ["schtasks", "/Create", "/TN", task, "/XML", xml_path, "/F"]
    run = ["schtasks", "/Run", "/TN", task]
    query = ["schtasks", "/Query", "/TN", task, "/V", "/FO", "LIST"]
    tr = f'"{pyw}" {win_arguments(script)}'
    fallback = subprocess.list2cmdline(["schtasks", "/Create", "/TN", task, "/SC", "MINUTE", "/MO", "1", "/TR", tr, "/F"])
    return create, run, query, fallback


def _run(cmd, dry, win=False):
    shown = subprocess.list2cmdline(cmd) if win else " ".join(_q(x) for x in cmd)
    say("執行：" + shown)
    if dry:
        return 0, ""
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    out = _decode(r.stdout) + _decode(r.stderr)
    if out.strip():
        say(out.strip())
    return r.returncode, out


def _decode(b):
    for enc in ("utf-8", "cp950", "mbcs"):
        try:
            return b.decode(enc)
        except Exception:
            continue
    return b.decode("utf-8", "replace")


def _q(s):
    return s if re.match(r"^[\w./:=@%+-]+$", s) else "'" + s.replace("'", "'\\''") + "'"


def load_office_config(agent_dir):
    p = os.path.join(agent_dir, *OFFICE_REL.split("/"), "office_config.json")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def cmd_schedule(args):
    d = check_agent_dir(args.agent_dir)
    if not d:
        return done(False, f"{args.agent_dir} 底下沒有 000_Agent，不是助理資料夾")
    try:
        cfg = load_office_config(d)
    except Exception:
        return done(False, "還沒有設定檔，先跑 install")
    win = is_windows(args)
    code = cfg["code"]
    script = os.path.join(d, *OFFICE_REL.split("/"), "roll_call.py")
    state = os.path.expanduser(cfg.get("state_dir") or roll_call.default_state_dir(code, is_win=win))
    if not args.dry_run:
        os.makedirs(state, exist_ok=True)
    py, w = python_for_schedule(win, args.python)
    for x in python_warnings(py, win) + ([w] if w else []):
        say("注意：" + x)
    if win:
        task = win_task_tmpl().format(code=code)
        xml_path = os.path.join(state, "office-task.xml")
        xml = win_task_xml(args.user or win_user(), py, script, os.path.dirname(script))
        if not args.dry_run:
            with open(xml_path, "w", encoding="utf-16") as f:     # schtasks 要 UTF-16（帶 BOM）
                f.write(xml)
        create, run, query, fallback = win_commands(task, xml_path, py, script)
        say(f"工作排程器：{task}，每 1 分鐘＋登入時，程式 {py}")
        rc, out = _run(create, args.dry_run, True)
        if rc != 0:
            say("退路（照上面的錯誤排查後，可改用這行建一個簡單版，但筆電用電池時會停）：" + fallback)
            return done(False, "schtasks 建立失敗：" + out.strip()[:200])
        _run(run, args.dry_run, True)
        _run(query, args.dry_run, True)
        return done(True)
    label = mac_label_tmpl().format(code=code)
    plist = os.path.join(HOME, "Library", "LaunchAgents", label + ".plist")
    say(f"launchd：{label}，每 30 秒，程式 {py}")
    if not args.dry_run:
        os.makedirs(os.path.dirname(plist), exist_ok=True)
        with open(plist, "w", encoding="utf-8") as f:
            f.write(mac_plist(label, py, script, state))
    say("plist：" + plist)
    dom = f"gui/{os.getuid()}" if hasattr(os, "getuid") else "gui/0"
    _run(["launchctl", "bootout", f"{dom}/{label}"], args.dry_run)   # 已經裝過就先卸下再裝（沒裝過會印錯，不要緊）
    rc, out = _run(["launchctl", "bootstrap", dom, plist], args.dry_run)
    if rc != 0:
        return done(False, "launchctl bootstrap 失敗：" + out.strip()[:200])
    return done(True)


# ---------- ext ----------

def ver_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def find_extensions(ext_roots):
    """ext_roots：一個個「Claude Extensions」資料夾。用 manifest.json 的 name 認擴充，不看資料夾名
    （組織派發的叫 ant.dir.ant.<hash>.buddyos-mcp，本機自己裝的叫 local.mcpb.buddyos.buddyos-mcp）。"""
    out, seen = [], set()
    for root in ext_roots:
        settings = os.path.join(os.path.dirname(root.rstrip("/\\")), "Claude Extensions Settings")
        for ex in roll_call.buddyos_extensions(root):
            k = os.path.normcase(os.path.abspath(ex))
            if k in seen:
                continue
            seen.add(k)
            man = roll_call._manifest(os.path.join(ex, "manifest.json"))
            enabled = None
            try:
                with open(os.path.join(settings, os.path.basename(ex) + ".json"), encoding="utf-8") as f:
                    enabled = json.load(f).get("isEnabled")
            except Exception:
                pass
            hint = False
            for src in glob.glob(os.path.join(ex, "server", "index.*js")):
                try:
                    with open(src, encoding="utf-8", errors="replace") as f:
                        hint = hint or "readOnlyHint" in f.read()
                except OSError:
                    pass
            out.append({"dir": ex, "version": man.get("version", ""), "name": man.get("display_name", ""),
                        "enabled": enabled, "read_only_hint": hint})
    return out


def judge_extension(exts, min_ver=MIN_EXT):
    """回 (ok, 說明)。版本 ≥ min_ver 或程式裡找得到 readOnlyHint 都算有唯讀標記。"""
    if not exts:
        return False, "這台找不到「" + ext_display_name() + "」桌面擴充：請在 Claude 桌面 App 的設定 > Extensions 看有沒有裝、版本多少（要 " + min_ver + " 以上），沒有就請到放 plugin 的 repo 下載新版 .mcpb 自己裝"
    best = max(exts, key=lambda x: ver_tuple(x["version"]))
    if ver_tuple(best["version"]) < ver_tuple(min_ver) and not best["read_only_hint"]:
        return False, f"擴充是 {best['version'] or '版本不明'}，要升到 {min_ver} 以上（沒升級頁面只會在剛點頁面時讀一次）：Claude 桌面 App 設定 > Extensions 更新，或到放 plugin 的 repo 下載新版 .mcpb 自己裝"
    if best["enabled"] is False:
        return False, f"擴充 {best['version']} 是關著的：Claude 桌面 App 設定 > Extensions 打開它"
    return True, f"擴充 {best['version']}（唯讀標記：{'有' if best['read_only_hint'] or ver_tuple(best['version']) >= ver_tuple(min_ver) else '沒有'}）"


def cmd_ext(args):
    """擴充在哪：有 --agent-dir 且設定檔寫了 claude_extensions_dir（資料夾在）→ 只看那裡；
    不然看候選清單；候選清單沒有 → 往下搜（有上限）。"""
    win = is_windows(args)
    cfg = {}
    if getattr(args, "agent_dir", None):
        d = check_agent_dir(args.agent_dir)
        if not d:
            return done(False, f"{args.agent_dir} 底下沒有 000_Agent，不是助理資料夾")
        cfg = read_config_file(os.path.join(d, *OFFICE_REL.split("/"), "office_config.json"))
    exts = find_extensions(roll_call.extension_roots(cfg, is_win=win))
    if not exts and not roll_call.valid_dir(cfg.get("claude_extensions_dir")):
        loc = roll_call.locate_claude(search=True, is_win=win, **_limits(args))
        if loc["extensions_dir"]:
            say("候選位置沒有，搜到：" + loc["extensions_dir"])
            exts = find_extensions([loc["extensions_dir"]])
    for x in exts:
        say(json.dumps(x, ensure_ascii=False))
    ok, why = judge_extension(exts)
    say(why)
    return done(ok, why)


# ---------- check ----------

def read_csv_rows(path):
    import csv
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def summarize(rows, now=None):
    now = now or time.time()
    meta = {r["id"]: r["value"] for r in rows if r.get("kind") == "meta"}
    staff = [r for r in rows if r.get("kind") == "staff" and r.get("role") != "hr"]
    sessions = [r for r in rows if r.get("kind") == "session"]
    try:
        gen = datetime.datetime.fromisoformat(meta.get("generated_at", "")).timestamp()
    except ValueError:
        gen = None
    interval = int(meta.get("interval_sec") or 30)
    age = None if gen is None else now - gen
    stale = age is None or age > 3 * interval + 60
    return {"meta": meta, "staff": staff, "sessions": sessions, "age": age, "stale": stale, "interval": interval}


def scheduler_status(cfg, win):
    if win:
        cmd = ["schtasks", "/Query", "/TN", win_task_tmpl().format(code=cfg["code"]), "/V", "/FO", "LIST"]
    else:
        uid = os.getuid() if hasattr(os, "getuid") else 0
        cmd = ["launchctl", "print", f"gui/{uid}/" + mac_label_tmpl().format(code=cfg["code"])]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=30)
        out = _decode(r.stdout) + _decode(r.stderr)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    if not win:
        keep = [l.strip() for l in out.splitlines() if re.search(r"^\s*(state|runs|last exit code|program)\s*=", l)]
        out = "\n".join(keep) or out.strip()[:300]
    return r.returncode == 0, out.strip()


def cmd_check(args):
    d = check_agent_dir(args.agent_dir)
    if not d:
        return done(False, f"{args.agent_dir} 底下沒有 000_Agent，不是助理資料夾")
    try:
        cfg = load_office_config(d)
    except Exception:
        return done(False, "還沒有設定檔，先跑 install")
    win = is_windows(args)
    p = os.path.join(d, *cfg["csv_path"].split("/"))
    problems = []
    if not os.path.isfile(p):
        problems.append("csv 還沒產生：" + p)
    else:
        s = summarize(read_csv_rows(p))
        m = s["meta"]
        age = "—" if s["age"] is None else f"{int(s['age'])} 秒前"
        say(f"csv：{p}，點名時間 {m.get('generated_at', '—')}（{age}）")
        say(f"排程來源：{m.get('schedule_source')}（{m.get('schedule_note', '')}）")
        on = [r for r in s["staff"] if r.get("enabled") == "1"]
        off = [r for r in s["staff"] if r.get("enabled") != "1"]
        say(f"員工 {len(s['staff'])} 位（上班 {len(on)}、休假 {len(off)}）：" + "、".join(r["name"] for r in s["staff"]) + "；另有人資")
        say(f"會議室 {len(s['sessions'])} 間：" + "、".join(f"{r['name']}（{r['count']} 人）" for r in s["sessions"][:10]))
        if s["stale"]:
            problems.append(f"csv {age} 才更新（超過 3 輪）：定時執行可能沒在跑")
        if not s["staff"]:
            problems.append("沒有任何員工：" + (m.get("schedule_note") or "排程清單讀不到"))
        if not s["sessions"]:
            problems.append("會議室沒有對話：這場對話應該要在裡面，看對話紀錄資料夾對不對")
    ok, st = scheduler_status(cfg, win)
    say("定時執行：" + (st or "（沒有輸出）"))
    if not ok:
        problems.append("定時執行沒裝好或查不到")
    log = os.path.join(os.path.expanduser(cfg.get("state_dir") or roll_call.default_state_dir(cfg["code"], is_win=win)), "roll_call.log")
    if os.path.isfile(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            tail = f.read().splitlines()[-3:]
        say("log 最後幾行（" + log + "）：\n  " + "\n  ".join(tail))
    return done(not problems, "；".join(problems))


def main(argv=None):
    ap = argparse.ArgumentParser(description="建立我的辦公室（buddyos-office）安裝小幫手")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("detect", "install", "locate", "schedule", "check", "ext"):
        p = sub.add_parser(name)
        p.add_argument("--agent-dir", required=(name != "ext"), help="助理資料夾（ext 可不給；給了就照設定檔的擴充位置讀）")
        p.add_argument("--platform", choices=["mac", "windows"], help="測試用：當成哪個系統")
        if name in ("detect", "install", "locate", "ext"):
            p.add_argument("--max-depth", type=int, help=f"往下搜幾層（預設 {roll_call.SEARCH_DEPTH}）")
            p.add_argument("--time-limit", type=float, help=f"搜尋最多幾秒（預設 {roll_call.SEARCH_SECONDS}）")
        if name in ("detect", "install"):
            p.add_argument("--code", help="代號跟資料夾名算出來的不一樣時才給（例：排程名結尾不同）；detect 不給時會試著從排程名推")
        if name == "schedule":
            p.add_argument("--dry-run", action="store_true", help="只印要做的事，不寫檔、不執行")
            p.add_argument("--python", help="指定 Python 路徑（預設用正在跑這支程式的 Python）")
            p.add_argument("--user", help="Windows 工作排程器的使用者（預設 %%USERDOMAIN%%\\%%USERNAME%%）")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    return {"detect": cmd_detect, "install": cmd_install, "locate": cmd_locate, "schedule": cmd_schedule,
            "ext": cmd_ext, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
