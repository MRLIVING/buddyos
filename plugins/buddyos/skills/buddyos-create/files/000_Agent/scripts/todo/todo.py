#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""待辦一件一個檔的管理程式（只用 Python 3 標準函式庫；Mac、Windows 都能跑）。

規則（位置、檔名、檔頭、內文、做完、總表）寫在同資料夾的 FORMAT.md，程式和 AI 都照那份。

位置：
  - 不屬於專案：100_Todo/ 第一層；做完 → 100_Todo/archive/
  - 屬於專案：400_Project/<專案>/todo/ 這層；做完 → 400_Project/<專案>/todo/archive/
檔名：YYYY-MM-DD-HHMM-<標題>.md（日期時間開頭是辨認 todo 檔的依據）
檔頭：title、status、assign、flow、due、project、created、done、source

找助理資料夾（「家」＝底下同時有 000_Agent/ 和 .buddyos.env 的資料夾），照順序：
  --root 參數 → 環境變數 BUDDYOS_AGENT_HOME → 從目前資料夾往上找 → 從這支程式所在位置往上找
  → 地址卡 ~/.buddyos/home → 都沒有就報錯。

子指令：new、done、update、list、find、index、check、migrate（用 -h 看參數）。
總表 100_Todo/todo總表.md 由程式產生，不要手改。
"""

import argparse
import datetime as dt
import difflib
import json
import os
import re
import sys
from pathlib import Path

STATUSES = ["進行中", "等回覆", "要討論", "想做"]
KEYS = ["title", "status", "assign", "flow", "due", "project", "created", "done", "source"]
DATE_KEYS = ["due", "created", "done"]
NAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{4}-.+\.md$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# 檔名不能用的字元：Windows 不允許的 \ / : * ? " < > |、控制字元，加上 Markdown／Obsidian 會出事的 # ^ [ ]
BAD_CHARS = re.compile(r'[\\/:*?"<>|#^\[\]\x00-\x1f\x7f]')
WIN_RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])$", re.IGNORECASE)
INDEX_NAME = "todo總表.md"
TITLE_MAX = 20
NON_PROJECT = "非專案"
HOME_ENV = "BUDDYOS_AGENT_HOME"
HOME_MARK_DIR = "000_Agent"
HOME_MARK_FILE = ".buddyos.env"
# Mac／Linux 搬檔用 hard link（遇到同名會失敗、不會蓋掉）；Windows 用 os.rename（遇到同名本來就失敗）
USE_LINK = os.name != "nt"
OLD_SOURCE_PREFIX = "舊格式："
# 100_Todo/ 第一層不是待辦主題檔、migrate 不轉的
NOT_TOPIC_FILES = {"README.md", INDEX_NAME, "待整理.md", "Ask_God.md"}
# 舊專案待辦檔的分類 → status
OLD_CATEGORY = [("進行中", "進行中"), ("等", "等回覆"), ("要討論", "要討論"), ("討論", "要討論"), ("想做", "想做")]
STATUS_ALIASES = {"等別人回覆": "等回覆", "等回應": "等回覆"}


class TodoError(Exception):
    pass


def force_utf8():
    """Windows 的終端機預設不是 UTF-8，印中文會炸；一律改成 UTF-8。"""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def show(path):
    """給人看的路徑一律用 / 分隔。"""
    return str(path).replace("\\", "/")


# ---------- 找家 ----------

def is_home(p):
    try:
        p = Path(p)
        return (p / HOME_MARK_DIR).is_dir() and (p / HOME_MARK_FILE).is_file()
    except OSError:
        return False


def home_above(start):
    try:
        d = Path(start).expanduser().resolve()
    except OSError:
        return None
    for c in [d] + list(d.parents):
        if is_home(c):
            return c
    return None


def find_home(arg_root=None, env=None, cwd=None, script=None, user_home=None):
    """回傳 (家的路徑, 怎麼找到的, 警告或空字串)。找不到丟 TodoError。"""
    env = os.environ if env is None else env
    for value, how in ((arg_root, "--root"), (env.get(HOME_ENV, ""), f"環境變數 {HOME_ENV}")):
        if not value:
            continue
        p = Path(value).expanduser()
        if not p.is_dir():
            raise TodoError(f"{how} 給的不是資料夾：{show(p)}")
        p = p.resolve()
        warn = "" if is_home(p) else (
            f"注意：{show(p)} 底下沒有 {HOME_MARK_DIR}/ 和 {HOME_MARK_FILE}，不像助理資料夾；照 {how} 指定的用。")
        return p, how, warn
    h = home_above(cwd if cwd is not None else Path.cwd())
    if h:
        return h, "從目前資料夾往上找", ""
    if script:
        h = home_above(Path(script).resolve().parent)
        if h:
            return h, "從程式所在位置往上找", ""
    uh = Path(user_home) if user_home is not None else Path.home()
    card = uh / ".buddyos" / "home"
    if card.is_file():
        try:
            line = card.read_text(encoding="utf-8-sig").splitlines()[0].strip()
        except (OSError, IndexError, UnicodeDecodeError):
            line = ""
        if line and is_home(Path(line).expanduser()):
            return Path(line).expanduser().resolve(), "地址卡 ~/.buddyos/home", ""
    raise TodoError(
        f"找不到助理資料夾（底下要同時有 {HOME_MARK_DIR}/ 和 {HOME_MARK_FILE}）。"
        f"請在助理資料夾裡跑，或加 --root <助理資料夾路徑>，或設環境變數 {HOME_ENV}=<助理資料夾路徑>；"
        f"還沒有助理就先建一個（/buddyos-create）。")


# ---------- 檔頭讀寫 ----------

def yaml_value(v):
    if v is None or v == "":
        return ""
    s = str(v)
    # 有 YAML 特殊字元或前後空白就加雙引號（JSON 字串也是合法 YAML）
    if (re.search(r'[:#\[\]{}&*!|>\'"%@`,]', s) or s != s.strip()
            or s.lower() in ("true", "false", "null", "yes", "no", "~")):
        return json.dumps(s, ensure_ascii=False)
    return s


def dump(meta, body, skip=()):
    """skip：缺著就不寫的鍵（check 遇到疑似拼錯時，不補一個空的正確鍵）。"""
    lines = ["---"]
    for k in KEYS:
        if k in skip and k not in meta:
            continue
        v = yaml_value(meta.get(k, ""))
        lines.append(f"{k}: {v}" if v else f"{k}:")
    for k, v in meta.items():  # 保留不認識的鍵
        if k not in KEYS:
            v = yaml_value(v)
            lines.append(f"{k}: {v}" if v else f"{k}:")
    lines.append("---")
    return "\n".join(lines) + "\n" + body


def read_text(path):
    # utf-8-sig 去掉 Windows 記事本加的 BOM；換行統一成 \n
    return Path(path).read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


def write_text(path, text, exclusive=False):
    # newline="\n"：Windows 上也寫 \n，不轉 \r\n
    with open(path, "x" if exclusive else "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def parse_full(path):
    """回傳 (meta, body, info)。info：has_fm（有沒有檔頭）、closed（檔頭有沒有收尾）、dups（重複的鍵）。"""
    text = read_text(path)
    meta, body = {}, text
    info = {"has_fm": False, "closed": False, "dups": []}
    if text.startswith("---\n"):
        info["has_fm"] = True
        end = text.find("\n---", 3)
        if end != -1:
            info["closed"] = True
            head = text[4:end] if end > 3 else ""
            rest = text[end + 4:]
            body = rest[1:] if rest.startswith("\n") else rest
            for line in head.splitlines():
                if not line.strip() or ":" not in line:
                    continue
                k, v = line.split(":", 1)
                k, v = k.strip(), v.strip()
                if v.startswith('"') and v.endswith('"') and len(v) >= 2:
                    try:
                        v = json.loads(v)
                    except ValueError:
                        v = v[1:-1]
                elif v.startswith("'") and v.endswith("'") and len(v) >= 2:
                    v = v[1:-1].replace("''", "'")
                if k in meta:
                    info["dups"].append(k)
                meta[k] = v
    return meta, body, info


def parse(path):
    meta, body, _ = parse_full(path)
    return meta, body


# ---------- 找檔 ----------

def todo_dirs(root):
    """回傳 [(資料夾, 專案名或空字串)]，只含未完成區（第一層）。"""
    dirs = [(root / "100_Todo", "")]
    proj = root / "400_Project"
    if proj.is_dir():
        for p in sorted(proj.iterdir()):
            if p.is_dir() and (p / "todo").is_dir():
                dirs.append((p / "todo", p.name))
    return dirs


def todo_files(d):
    if not d.is_dir():
        return []
    return [f for f in sorted(d.iterdir()) if f.is_file() and NAME_RE.match(f.name)]


def make_item(f, proj, done):
    meta, _ = parse(f)
    return {
        "path": f,
        "dir_project": proj,
        "meta": meta,
        "title": meta.get("title") or f.name[16:-3],
        "project": meta.get("project") or proj,
        "done": done,
    }


def scan_open(root):
    return [make_item(f, proj, False) for d, proj in todo_dirs(root) for f in todo_files(d)]


def scan_all(root):
    """未完成和 archive/ 都掃。"""
    items = []
    for d, proj in todo_dirs(root):
        items += [make_item(f, proj, False) for f in todo_files(d)]
        items += [make_item(f, proj, True) for f in todo_files(d / "archive")]
    return items


def resolve(root, query):
    p = Path(query)
    cand = [p] if p.is_absolute() else [Path.cwd() / p, root / p]
    for c in cand:
        if c.is_file():
            if not NAME_RE.match(c.name):
                raise TodoError(f"不是 todo 檔（檔名不是日期時間開頭）：{show(c)}")
            if c.parent.name == "archive":
                raise TodoError(f"這件已經在 archive（做完了）：{show(c)}")
            return c.resolve()
    items = scan_open(root)
    q = query.strip()
    hits = [it for it in items if q in it["title"] or q in it["path"].name]
    if len(hits) == 1:
        return hits[0]["path"]
    if not hits:
        raise TodoError(f"「{q}」對不到任何未完成的待辦，沒動任何檔。")
    lines = [f"「{q}」對到 {len(hits)} 件，沒動任何檔；請給更明確的片段或完整路徑："]
    for it in hits:
        lines.append(f"  - {it['title']}  ({rel(root, it['path'])})")
    raise TodoError("\n".join(lines))


def rel(root, path):
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return show(path)


# ---------- 驗證 ----------

def check_status(s):
    if s not in STATUSES:
        raise TodoError(f"status 只能是 {'／'.join(STATUSES)}，收到「{s}」。")


def check_date(s, name):
    if s and not DATE_RE.match(s):
        raise TodoError(f"{name} 要寫 YYYY-MM-DD，收到「{s}」。")
    if s:
        try:
            dt.date.fromisoformat(s)
        except ValueError:
            raise TodoError(f"{name} 不是有效日期：「{s}」。")


def normalize_date(s):
    """能確定是哪天的寫法（2026/10/3、2026.10.03、2026-10-3、2026年10月3日）→ YYYY-MM-DD；認不出回 None。"""
    m = re.fullmatch(r"\s*(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?\s*", s or "")
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return None


def safe_title(title):
    """標題 → 檔名用的部分：拿掉不能用的字元、壓空白、去掉結尾的空白和句點（Windows 不允許）。"""
    t = BAD_CHARS.sub("", title)
    t = re.sub(r"\s+", " ", t).strip().strip(".").strip()
    if not t:
        raise TodoError("標題去掉檔名不能用的字元後是空的。")
    if WIN_RESERVED.match(t):
        t += "_"  # 檔名前面有日期，本來就不會撞 Windows 保留名；保險起見再加底線
    return t


def filename_title(title):
    t = safe_title(title)
    if len(t) > TITLE_MAX:
        return t[:TITLE_MAX].rstrip().rstrip(".").rstrip(), True
    return t, False


def name_problems(name):
    """檔名本身的問題（給 check 用）。"""
    probs = []
    if not NAME_RE.match(name):
        return ["檔名不是 YYYY-MM-DD-HHMM-<標題>.md"]
    try:
        dt.datetime.strptime(name[:15], "%Y-%m-%d-%H%M")
    except ValueError:
        probs.append(f"檔名開頭「{name[:15]}」不是有效的日期時間")
    part = name[16:-3]
    if BAD_CHARS.search(part):
        probs.append("檔名有不能用的字元（\\ / : * ? \" < > | # ^ [ ] 或控制字元）")
    if part != part.rstrip(" .") or part != part.strip():
        probs.append("檔名的標題部分開頭或結尾有空白／句點（Windows 不允許）")
    if WIN_RESERVED.match(name.split(".")[0]):
        probs.append("檔名是 Windows 保留名")
    return probs


# ---------- 搬檔（等同 mv -n） ----------

def safe_move(src, dest):
    """搬檔，目的地已有就不搬（不覆蓋）。Mac／Linux 用 hard link + 刪來源（link 遇到同名會失敗，不會蓋掉）；
    Windows 的 os.rename 遇到同名本來就會失敗。搬完確認來源不在、目的地在。"""
    src, dest = Path(src), Path(dest)
    if dest.exists():
        raise TodoError(f"目的地已有同名檔，沒搬：{show(dest)}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    moved = False
    if USE_LINK:
        try:
            os.link(src, dest)
            os.unlink(src)
            moved = True
        except FileExistsError:
            raise TodoError(f"目的地已有同名檔，沒搬：{show(dest)}")
        except OSError:
            moved = False  # 檔案系統不支援 hard link → 改用 rename
    if not moved:
        if dest.exists():
            raise TodoError(f"目的地已有同名檔，沒搬：{show(dest)}")
        try:
            os.rename(src, dest)
        except FileExistsError:
            raise TodoError(f"目的地已有同名檔，沒搬：{show(dest)}")
    if src.exists() or not dest.exists():
        raise TodoError(f"搬完檢查對不上：來源還在 {src.exists()}、目的地在 {dest.exists()}")


# ---------- 建檔（new 和 migrate 共用） ----------

def pick_stamp(target_dir, day):
    """補建舊待辦：用指定日期，時間從 0900 起；同一處（含 archive/）已有同一分鐘開頭就往後加一分鐘。"""
    taken = set()
    for d in (target_dir, target_dir / "archive"):
        if d.is_dir():
            taken.update(f.name[:15] for f in d.iterdir() if NAME_RE.match(f.name))
    for minute in range(9 * 60, 24 * 60):
        cand = dt.datetime.combine(day, dt.time(minute // 60, minute % 60))
        if f"{cand:%Y-%m-%d-%H%M}" not in taken:
            return cand
    raise TodoError(f"{day.isoformat()} 這一天 09:00 之後的時間都用完了，沒建。")


def project_dir(root, project):
    if not project:
        return root / "100_Todo"
    pdir = root / "400_Project" / project
    if not pdir.is_dir():
        raise TodoError(f"找不到專案資料夾：{rel(root, pdir)}（專案名要跟 400_Project 底下的資料夾一樣）")
    return pdir / "todo"


def create_todo(root, now, title, status="想做", project="", assign="", flow="", due="",
                source="", body_text="", created=""):
    title = (title or "").strip()
    if not title:
        raise TodoError("--title 不能空。")
    check_status(status)
    check_date(due or "", "--due")
    project = (project or "").strip()
    target_dir = project_dir(root, project)
    fname_title, cut = filename_title(title)
    warn = f"（注意：標題超過 {TITLE_MAX} 字，檔名只取前 {TITLE_MAX} 字；檔頭 title 保留全文）" if cut else ""
    if created:
        check_date(created, "--created")
        now = pick_stamp(target_dir, dt.date.fromisoformat(created))
    target = target_dir / f"{now:%Y-%m-%d-%H%M}-{fname_title}.md"
    if target.exists():
        raise TodoError(f"同名檔已存在，沒蓋：{rel(root, target)}")
    meta = {
        "title": title, "status": status, "assign": assign or "", "flow": flow or "",
        "due": due or "", "project": project, "created": f"{now:%Y-%m-%d}", "done": "",
        "source": source or "",
    }
    body = f"\n# {title}\n"
    if body_text:
        body += "\n" + body_text.rstrip("\n") + "\n"
    target_dir.mkdir(parents=True, exist_ok=True)
    try:
        write_text(target, dump(meta, body), exclusive=True)  # 'x' 模式：已存在就失敗，不會蓋掉
    except FileExistsError:
        raise TodoError(f"同名檔已存在，沒蓋：{rel(root, target)}")
    return target, warn


# ---------- 子指令 ----------

def cmd_new(root, a, now):
    target, warn = create_todo(root, now, a.title, a.status or "想做", a.project, a.assign, a.flow,
                               a.due, a.source, a.body, a.created)
    print(f"已建：{rel(root, target)}{warn}")
    cmd_index(root, quiet=False)


def cmd_done(root, a, now):
    src = resolve(root, a.target)
    dest = src.parent / "archive" / src.name
    if dest.exists():
        raise TodoError(f"archive 已有同名檔，沒搬也沒改：{rel(root, dest)}")
    meta, body = parse(src)
    meta["done"] = f"{now:%Y-%m-%d}"
    write_text(src, dump(meta, body))
    try:
        safe_move(src, dest)
    except TodoError as e:
        raise TodoError(f"{e}（原檔已寫入 done 日期，還在原處）")
    print(f"已完成：{rel(root, src)} → {rel(root, dest)}（done: {meta['done']}）")
    cmd_index(root, quiet=False)


def cmd_update(root, a, now):
    src = resolve(root, a.target)
    meta, body = parse(src)
    changes = []
    new_path = src
    if a.title is not None:
        new_title = a.title.strip()
        if not new_title:
            raise TodoError("--title 不能空。")
        old_title = meta.get("title") or src.name[16:-3]
        fname_title, _ = filename_title(new_title)
        new_path = src.parent / f"{src.name[:16]}{fname_title}.md"
        if new_path != src and new_path.exists():
            raise TodoError(f"改名後的檔名已存在，沒動任何檔：{rel(root, new_path)}")
        if old_title != new_title:
            meta["title"] = new_title
            changes.append(f"title: {old_title} → {new_title}")
            # 內文第一個「# 舊標題」一起改
            body = re.sub(rf"(?m)^# {re.escape(old_title)}[ \t]*$", f"# {new_title}", body, count=1)
        if new_path != src:
            changes.append(f"檔名: {src.name} → {new_path.name}")
    for key in ("status", "assign", "flow", "due", "source"):
        val = getattr(a, key)
        if val is None:
            continue
        val = val.strip()
        if key == "status":
            check_status(val)
        if key == "due":
            check_date(val, "--due")
        old = meta.get(key, "")
        if old != val:
            meta[key] = val
            changes.append(f"{key}: {old or '（空）'} → {val or '（空）'}")
    if not changes:
        print(f"沒有變更：{rel(root, src)}")
        return
    write_text(src, dump(meta, body))
    if new_path != src:
        if new_path.name.lower() == src.name.lower():
            # 只差大小寫：Windows／Mac 不分大小寫，直接 rename
            os.rename(src, new_path)
        else:
            safe_move(src, new_path)
    print(f"已更新：{rel(root, new_path)}")
    for c in changes:
        print(f"  - {c}")
    cmd_index(root, quiet=False)


def link_path(p):
    return p.replace("%", "%25").replace(" ", "%20").replace("(", "%28").replace(")", "%29")


def item_line(it, base):
    m = it["meta"]
    extra = []
    if m.get("assign"):
        extra.append(f"等：{m['assign']}")
    if m.get("flow"):
        extra.append(f"流程：{m['flow']}")
    if m.get("due"):
        extra.append(f"期限：{m['due']}")
    r = os.path.relpath(it["path"], base).replace("\\", "/")
    # 總表只給人看、不能在上面打勾（打勾改到的是總表、不是待辦本身），所以用一般條列、不放勾選框
    s = f"- {it['title']}"
    if extra:
        s += "（" + "｜".join(extra) + "）"
    s += f"（[{r}]({link_path(r)})）"
    return s


def sort_key(it):
    st = it["meta"].get("status", "")
    return (STATUSES.index(st) if st in STATUSES else len(STATUSES), it["path"].name)


def build_index(root):
    base = root / "100_Todo"
    items = scan_open(root)
    groups = {}
    for it in items:
        groups.setdefault(it["project"] or "", []).append(it)
    order = ([""] if "" in groups else []) + sorted(k for k in groups if k)
    out = [
        "# 待辦總表",
        "",
        "> 程式產生、不要手改，改待辦跟助理說。",
        f"> 由 `000_Agent/scripts/todo/todo.py index` 產生；每件待辦是一個檔，放在 `100_Todo/` 第一層和 `400_Project/<專案>/todo/`。",
        "",
    ]
    if not items:
        out.append("目前沒有未完成的待辦。")
    for g in order:
        out.append(f"## {g or NON_PROJECT}")
        out.append("")
        cur = None
        for it in sorted(groups[g], key=sort_key):
            st = it["meta"].get("status", "") or "（沒有狀態）"
            if st != cur:
                if cur is not None:
                    out.append("")
                out.append(f"### {st}")
                out.append("")
                cur = st
            out.append(item_line(it, base))
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n", len(items)


def cmd_index(root, quiet=False):
    base = root / "100_Todo"
    text, n = build_index(root)
    base.mkdir(parents=True, exist_ok=True)
    write_text(base / INDEX_NAME, text)
    if not quiet:
        print(f"總表已更新：{rel(root, base / INDEX_NAME)}（{n} 件未完成）")


def item_json(root, it):
    return dict(it["meta"], title=it["title"], project=it["project"], path=rel(root, it["path"]),
                done_state="已做完" if it["done"] else "未完成")


def cmd_list(root, a, now):
    items = scan_open(root)
    today = now.date().isoformat()
    res = []
    for it in items:
        m = it["meta"]
        if a.status and m.get("status") != a.status:
            continue
        if a.assign and a.assign not in (m.get("assign") or ""):
            continue
        if a.flow and a.flow not in (m.get("flow") or ""):
            continue
        if a.project is not None:
            want = "" if a.project in ("", NON_PROJECT) else a.project
            if (it["project"] or "") != want:
                continue
        if a.overdue and not (m.get("due") and m["due"] < today):
            continue
        res.append(it)
    res.sort(key=lambda it: (it["project"] or "", sort_key(it)))
    if a.json:
        out = []
        for it in res:
            d = item_json(root, it)
            d.pop("done_state")
            out.append(d)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    if not res:
        print("沒有符合的未完成待辦。")
        return
    for it in res:
        m = it["meta"]
        extra = [f"專案：{it['project'] or NON_PROJECT}"]
        if m.get("assign"):
            extra.append(f"等：{m['assign']}")
        if m.get("flow"):
            extra.append(f"流程：{m['flow']}")
        if m.get("due"):
            od = "（過期）" if m["due"] < today else ""
            extra.append(f"期限：{m['due']}{od}")
        print(f"[{m.get('status', '')}] {it['title']}（{'｜'.join(extra)}）  {rel(root, it['path'])}")
    print(f"共 {len(res)} 件")


def cmd_find(root, a, now):
    q = a.source.strip()
    if not q:
        raise TodoError("--source 不能空。")
    res = [it for it in scan_all(root) if q in (it["meta"].get("source") or "")]
    res.sort(key=lambda it: (it["done"], it["path"].name))
    if a.json:
        print(json.dumps([item_json(root, it) for it in res], ensure_ascii=False, indent=2))
        return
    if not res:
        print(f"來源含「{q}」的待辦：沒有（未完成和 archive/ 都查過）。")
        return
    for it in res:
        state = "已做完" if it["done"] else "未完成"
        extra = f"｜done：{it['meta'].get('done')}" if it["done"] and it["meta"].get("done") else ""
        print(f"[{state}{extra}] {it['title']}  {rel(root, it['path'])}")
    print(f"共 {len(res)} 件")


# ---------- check ----------

def check_file(root, f, proj, in_archive, fix):
    """回傳 (問題清單, 修了什麼清單)。問題是字串。"""
    probs, fixed = [], []
    probs += name_problems(f.name)
    meta, body, info = parse_full(f)
    if not info["has_fm"]:
        probs.append("沒有檔頭（--- 包住的 YAML）；要手動補")
        return probs, fixed
    if not info["closed"]:
        probs.append("檔頭沒有收尾的 ---；要手動補")
        return probs, fixed
    changed = False
    for k in sorted(set(info["dups"])):
        probs.append(f"欄位 {k} 重複出現（以最後一個為準）；要手動刪多的")
    unknown = [k for k in meta if k not in KEYS]
    typo_of = {}
    for k in unknown:
        close = difflib.get_close_matches(k.lower(), KEYS, n=1, cutoff=0.75)
        if close:
            typo_of[close[0]] = k
            probs.append(f"欄位「{k}」疑似拼錯，應該是「{close[0]}」；要手動改")
        else:
            probs.append(f"不認識的欄位「{k}」（程式會保留，不影響使用）")
    # 補缺的欄位（疑似拼錯的那個不補，免得蓋掉線索）
    fname_date = f.name[:10]
    for k in KEYS:
        if k in meta:
            continue
        if k in typo_of:
            continue
        if k == "created" and normalize_date(fname_date):
            val = normalize_date(fname_date)
        elif k == "project" and proj:
            val = proj
        else:
            val = ""
        if fix:
            meta[k] = val
            changed = True
            fixed.append(f"補欄位 {k}: {val or '（空）'}")
        elif k == "status":
            probs.append("缺欄位 status；要手動填（--fix 只會補空欄位）")
        else:
            probs.append(f"缺欄位 {k}（--fix 會補成 {val or '空的'}）")
    # created 空的：從檔名日期補
    if "created" in meta and not meta["created"] and normalize_date(fname_date):
        if fix:
            meta["created"] = normalize_date(fname_date)
            changed = True
            fixed.append(f"created 從檔名補成 {meta['created']}")
        else:
            probs.append(f"created 是空的（--fix 會從檔名補成 {normalize_date(fname_date)}）")
    # status
    st = (meta.get("status") or "").strip()
    if "status" in meta:
        if st in STATUS_ALIASES:
            if fix:
                meta["status"] = STATUS_ALIASES[st]
                changed = True
                fixed.append(f"status: {st} → {STATUS_ALIASES[st]}")
            else:
                probs.append(f"status「{st}」是舊寫法（--fix 會改成 {STATUS_ALIASES[st]}）")
        elif st != (meta.get("status") or "") and st in STATUSES:
            if fix:
                meta["status"] = st
                changed = True
                fixed.append("status 去掉前後空白")
            else:
                probs.append("status 前後有空白（--fix 會去掉）")
        elif st not in STATUSES:
            probs.append(f"status「{st or '（空）'}」不合法，只能是 {'／'.join(STATUSES)}；要手動改")
    # 日期
    for k in DATE_KEYS:
        v = meta.get(k) or ""
        if not v:
            continue
        if DATE_RE.match(v):
            try:
                dt.date.fromisoformat(v)
                continue
            except ValueError:
                pass
        nv = normalize_date(v)
        if nv:
            if fix:
                meta[k] = nv
                changed = True
                fixed.append(f"{k}: {v} → {nv}")
            else:
                probs.append(f"{k}「{v}」格式不對（--fix 會改成 {nv}）")
        else:
            probs.append(f"{k}「{v}」不是有效日期（要 YYYY-MM-DD）；要手動改")
    # 位置
    p = (meta.get("project") or "").strip()
    if proj:
        if not p and "project" in meta:
            if fix:
                meta["project"] = proj
                changed = True
                fixed.append(f"project 補成 {proj}（依所在資料夾）")
            else:
                probs.append(f"project 是空的，但放在專案 {proj} 底下（--fix 會補成 {proj}）")
        elif p and p != proj:
            probs.append(f"放錯位置：檔頭 project 是「{p}」，檔案卻在 400_Project/{proj}/todo/；要手動搬或改")
    elif p:
        where = f"400_Project/{p}/todo/" if (root / "400_Project" / p).is_dir() else f"（找不到 400_Project/{p}/）"
        probs.append(f"放錯位置：檔頭 project 是「{p}」，檔案卻在 100_Todo/；應該在 {where}，要手動搬或改")
    done = meta.get("done") or ""
    if in_archive and not done:
        probs.append("在 archive/ 但 done 是空的（不知道哪天做完，要手動補）")
    if not in_archive and done:
        probs.append(f"寫了 done（{done}）但還在未完成區；做完要用 done 指令搬 archive/")
    if re.search(r"(?m)^[-*] \[ \] ", body):
        probs.append("內文有頂層的「- [ ]」（會被當成舊格式的待辦）；細節改用「- 」開頭")
    if changed and fix:
        write_text(f, dump(meta, body, skip=set(typo_of)))
    return probs, fixed


def cmd_check(root, a, now):
    results = []  # (path, probs, fixed)
    n_open = n_done = 0
    skipped_old = []
    for d, proj in todo_dirs(root):
        for sub, in_archive in ((d, False), (d / "archive", True)):
            if not sub.is_dir():
                continue
            for f in sorted(sub.iterdir()):
                if not f.is_file() or f.suffix.lower() != ".md":
                    continue
                if NAME_RE.match(f.name):
                    probs, fixed = check_file(root, f, proj, in_archive, a.fix)
                    if in_archive:
                        n_done += 1
                    else:
                        n_open += 1
                    if probs or fixed:
                        results.append((f, probs, fixed))
                    continue
                if f.name in ("README.md", INDEX_NAME):
                    continue
                meta, _, info = parse_full(f)
                looks_todo = info["has_fm"] and ("status" in meta or "title" in meta)
                if looks_todo:
                    results.append((f, ["檔名不是 YYYY-MM-DD-HHMM-<標題>.md（看起來是待辦檔）；要手動改名"], []))
                elif not in_archive and (proj or "總表" not in f.name):
                    if proj:
                        results.append((f, ["todo/ 裡有不是待辦格式的檔；舊格式用 migrate 轉，其他的搬走"], []))
                    elif f.name not in NOT_TOPIC_FILES:
                        skipped_old.append(f)
    # 放錯位置：專案資料夾第一層、100_Todo 其他子資料夾裡的待辦檔
    misplaced = []
    proj_root = root / "400_Project"
    if proj_root.is_dir():
        for p in sorted(proj_root.iterdir()):
            if p.is_dir():
                misplaced += [f for f in todo_files(p) if "status" in parse(f)[0]]
    todo_root = root / "100_Todo"
    if todo_root.is_dir():
        for sub in sorted(todo_root.iterdir()):
            if sub.is_dir() and sub.name not in ("archive", "drafts"):
                misplaced += [f for f in todo_files(sub) if "status" in parse(f)[0]]
    for f in misplaced:
        results.append((f, ["放錯位置：待辦要放 100_Todo/ 第一層或 400_Project/<專案>/todo/；要手動搬"], []))

    n_probs = sum(len(p) for _, p, _ in results)
    n_fixed = sum(len(x) for _, _, x in results)
    print(f"檢查了 {n_open + n_done} 個待辦檔（未完成 {n_open}、做完 {n_done}）。")
    if a.fix:
        print(f"修了 {n_fixed} 處；還有 {n_probs} 個問題要手動處理。")
    else:
        fixable = sum(1 for _, ps, _ in results for x in ps if "--fix 會" in x)
        print(f"問題 {n_probs} 個（其中 {fixable} 個 --fix 能自動修，其他要手動處理）。")
    for f, probs, fixed in results:
        print(f"- {rel(root, f)}")
        for x in fixed:
            print(f"    已修：{x}")
        for x in probs:
            print(f"    {x}")
    if skipped_old:
        print(f"100_Todo/ 第一層有 {len(skipped_old)} 個不是新格式的檔（舊格式主題檔等），check 不看；舊待辦用 migrate 轉：")
        for f in skipped_old:
            print(f"    {rel(root, f)}")
    text, n = build_index(root)
    idx = root / "100_Todo" / INDEX_NAME
    if a.fix:
        cmd_index(root, quiet=False)
    else:
        same = idx.is_file() and read_text(idx) == text
        print(f"總表：{'跟現況一致' if same else '跟現況不一致（--fix 或 index 會重產）'}（未完成 {n} 件）。")


# ---------- migrate（舊格式 → 一件一個檔） ----------

TOP_TASK_RE = re.compile(r"^[-*] \[(.)\] (.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
REC_DATE_RE = re.compile(r"\s*[（(]\s*記錄日期\s*[：:]\s*([^）)]*?)\s*[）)]")
MSG_ID_RE = re.compile(r"^\s*[-*] 編號[：:]\s*(\S.*)$")
TASKS_CREATED_RE = re.compile(r"\s*➕\s*(\d{4}-\d{2}-\d{2})")
TASKS_DUE_RE = re.compile(r"\s*📅\s*(\d{4}-\d{2}-\d{2})")


def old_files(root):
    """回傳 [(檔案, 專案名或空字串)]：100_Todo/ 第一層的舊主題檔、400_Project/<名稱>/<名稱>_待辦.md。"""
    out = []
    td = root / "100_Todo"
    if td.is_dir():
        for f in sorted(td.iterdir()):
            if (f.is_file() and f.suffix.lower() == ".md" and not NAME_RE.match(f.name)
                    and f.name not in NOT_TOPIC_FILES and "總表" not in f.name):
                out.append((f, ""))
    pd = root / "400_Project"
    if pd.is_dir():
        for p in sorted(pd.iterdir()):
            f = p / f"{p.name}_待辦.md"
            if p.is_dir() and f.is_file():
                out.append((f, p.name))
    return out


def category_status(heading):
    for key, st in OLD_CATEGORY:
        if key in heading:
            return st, True
    return "想做", False


def detail_line(line):
    """縮排詳細行：子待辦的勾選框改成文字，免得被當成舊格式的待辦。"""
    m = re.match(r"^(\s*)[-*] \[(.)\] (.*)$", line)
    if m:
        mark = "（已做）" if m.group(2).lower() == "x" else ""
        return f"{m.group(1)}- 子待辦{mark}：{m.group(3)}"
    return line


def parse_old(path, proj):
    """讀一個舊格式檔，回傳 [{title, status, created, due, body, line, open, note}]。"""
    lines = read_text(path).split("\n")
    items = []
    status, note = "想做", ""
    i = 0
    while i < len(lines):
        line = lines[i]
        h = HEADING_RE.match(line)
        if h and len(h.group(1)) >= 2 and proj:
            status, ok = category_status(h.group(2))
            note = "" if ok else f"分類「{h.group(2)}」對不到，放想做"
            i += 1
            continue
        m = TOP_TASK_RE.match(line)
        if not m:
            i += 1
            continue
        mark, text = m.group(1), m.group(2)
        start = i
        i += 1
        detail = []
        while i < len(lines):
            nxt = lines[i]
            if nxt.strip() == "":
                j = i
                while j < len(lines) and lines[j].strip() == "":
                    j += 1
                if j < len(lines) and lines[j][:1] in (" ", "\t"):
                    detail += [""] * (j - i)
                    i = j
                    continue
                break
            if nxt[:1] in (" ", "\t"):
                detail.append(nxt)
                i += 1
                continue
            break
        if mark != " ":
            continue  # 已打勾、不做了的不轉
        created = due = ""
        md = REC_DATE_RE.search(text)
        if md:
            created = normalize_date(md.group(1)) or ""
            text = REC_DATE_RE.sub("", text, count=1)
        mc = TASKS_CREATED_RE.search(text)
        if mc:
            created = created or mc.group(1)
            text = TASKS_CREATED_RE.sub("", text, count=1)
        mu = TASKS_DUE_RE.search(text)
        if mu:
            due = mu.group(1)
            text = TASKS_DUE_RE.sub("", text, count=1)
        title = text.strip()
        if not title:
            continue
        ind = [len(x) - len(x.lstrip(" \t")) for x in detail if x.strip()]
        cut = min(ind) if ind else 0
        body = "\n".join(detail_line(x[cut:]) if x.strip() else "" for x in detail).strip("\n")
        # 整理訊息（buddyos-incoming）記的待辦，詳細裡有「- 編號：<管道:編號>」→ 編號搬進 source，
        # 之後 `find --source <編號>` 才找得到（內文那行照留）
        msg_id = ""
        for x in detail:
            mi = MSG_ID_RE.match(x)
            if mi:
                msg_id = mi.group(1).strip()
                break
        items.append({"title": title, "status": status, "created": created, "due": due,
                      "body": body, "line": start + 1, "note": note, "msg_id": msg_id})
    return items


def old_archive_dest(root, f, proj):
    if proj:
        return root / "400_Project" / proj / "todo" / "archive" / f.name
    return root / "100_Todo" / "archive" / f.name


def cmd_migrate(root, a, now):
    existing = {}
    for it in scan_all(root):
        src = it["meta"].get("source") or ""
        if src:
            existing.setdefault((src, it["title"]), it)
    files = old_files(root)
    plan = []  # (檔, 專案, item, source, 已轉過的 item 或 None)
    for f, proj in files:
        seen = {}
        for item in parse_old(f, proj):
            n = seen.get(item["title"], 0) + 1
            seen[item["title"]] = n
            src = f"{OLD_SOURCE_PREFIX}{rel(root, f)}" + (f"（第 {n} 件同名）" if n > 1 else "")
            if item.get("msg_id"):
                src = item["msg_id"]
            plan.append((f, proj, item, src, existing.get((src, item["title"]))))
    todo = [p for p in plan if p[4] is None]
    done_before = [p for p in plan if p[4] is not None]
    mode = "轉換" if a.apply else "預覽（只列出，沒建任何檔；加 --apply 才建）"
    print(f"migrate {mode}")
    print(f"舊格式檔 {len(files)} 個；未打勾的待辦 {len(plan)} 件：要轉 {len(todo)} 件、之前已轉過 {len(done_before)} 件。")
    created_paths = []
    errors = []
    failed = set()  # plan 裡建失敗的那幾件（索引）
    for idx, (f, proj, item, src, prev) in enumerate(plan):
        if prev is not None:
            continue
        created = item["created"]
        if not created:
            created = dt.date.fromtimestamp(f.stat().st_mtime).isoformat()
            when = f"{created}（檔案修改日）"
        else:
            when = created
        where = f"400_Project/{proj}/todo/" if proj else "100_Todo/"
        extra = f"｜{item['note']}" if item["note"] else ""
        head = f"{rel(root, f)} 第 {item['line']} 行 → {where}｜{item['status']}｜created {when}{extra}"
        if not a.apply:
            print(f"- 會建：{item['title']}（{head}）")
            continue
        try:
            path, _ = create_todo(root, now, item["title"], item["status"], proj, due=item["due"],
                                  source=src, body_text=item["body"], created=created)
            created_paths.append(path)
            print(f"- 已建：{rel(root, path)}（來自 {rel(root, f)} 第 {item['line']} 行）")
        except TodoError as e:
            failed.add(idx)
            errors.append(f"{item['title']}（{rel(root, f)} 第 {item['line']} 行）：{e}")
    for f, proj, item, src, it in done_before:
        print(f"- 已轉過，略過：{item['title']} → {rel(root, it['path'])}")
    for e in errors:
        print(f"- 沒建：{e}")
    for n in ("待整理.md",):  # 只有待整理是收件匣；Ask_God.md 是 Ask_God 的總表，不提
        if (root / "100_Todo" / n).is_file():
            print(f"（100_Todo/{n} 是收件匣、不是待辦主題檔，不轉；裡面要變成待辦的照 remember 歸檔）")

    # 舊檔：裡面每件未打勾的都已有新格式（或本來就沒有未打勾的）→ 可以搬 archive
    ready, not_ready = [], []
    for f, proj in files:
        ok = True
        for idx, p in enumerate(plan):
            if p[0] != f:
                continue
            converted = p[4] is not None or (a.apply and idx not in failed)
            ok = ok and converted
        (ready if ok else not_ready).append((f, proj))
    if ready:
        if a.archive_old:
            print("舊檔搬 archive/（不覆蓋）：")
        else:
            print("建議搬進 archive/ 的舊檔（加 --archive-old 才搬）：")
        mem = root / "000_Agent" / "memory" / "MEMORY.md"
        mem_text = read_text(mem) if mem.is_file() else ""
        for f, proj in ready:
            dest = old_archive_dest(root, f, proj)
            line = f"  {rel(root, f)} → {rel(root, dest)}"
            if a.archive_old:
                try:
                    safe_move(f, dest)
                    line += "（已搬）"
                except TodoError as e:
                    line += f"（沒搬：{e}）"
            elif dest.exists():
                line += "（目的地已有同名檔，搬不了）"
            if mem_text and f.name in mem_text:
                line += "；MEMORY.md 有指到這個檔，要把那行改成 archive 的位置"
            print(line)
    if not_ready:
        print("還沒轉完、不能搬 archive 的舊檔（先 --apply）：" + "、".join(rel(root, f) for f, _ in not_ready))
    if a.apply and created_paths:
        cmd_index(root, quiet=False)


# ---------- 入口 ----------

def main(argv=None):
    force_utf8()
    ap = argparse.ArgumentParser(description="待辦一件一個檔：new／done／update／list／find／index／check／migrate")
    ap.add_argument("--root", default=None,
                    help=f"助理資料夾路徑（沒給就照順序找：環境變數 {HOME_ENV} → 目前資料夾往上找 → 程式所在位置往上找 → ~/.buddyos/home）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("new", help="建一件待辦")
    p.add_argument("--title", required=True)
    p.add_argument("--status", default="想做", help="進行中／等回覆／要討論／想做（預設 想做）")
    p.add_argument("--project", default="", help="400_Project 底下的專案資料夾名；不屬於專案就不給")
    p.add_argument("--assign", default="")
    p.add_argument("--flow", default="")
    p.add_argument("--due", default="", help="YYYY-MM-DD")
    p.add_argument("--source", default="")
    p.add_argument("--body", default="", help="內文細節")
    p.add_argument("--created", default="",
                   help="YYYY-MM-DD；補建舊待辦用，檔名日期和 created 用這天，時間從 0900 起依序排")

    p = sub.add_parser("done", help="做完：寫 done 日期、搬到 archive/")
    p.add_argument("target", help="檔案路徑或標題片段")

    sub.add_parser("index", help="重產 100_Todo/todo總表.md")

    p = sub.add_parser("list", help="唯讀列出未完成的待辦")
    p.add_argument("--status")
    p.add_argument("--assign", help="包含這幾個字就算")
    p.add_argument("--project", help=f"專案名；「{NON_PROJECT}」＝不屬於專案的")
    p.add_argument("--flow", help="包含這幾個字就算")
    p.add_argument("--overdue", action="store_true", help="只列期限已過的")
    p.add_argument("--json", action="store_true", help="輸出 JSON")

    p = sub.add_parser("update", help="改檔頭欄位（給空字串＝清空）；--title 連檔名一起改")
    p.add_argument("target", help="檔案路徑或標題片段")
    p.add_argument("--title", help="新標題：檔頭 title 和檔名都改（保留檔名開頭的日期時間）")
    p.add_argument("--status")
    p.add_argument("--assign")
    p.add_argument("--flow")
    p.add_argument("--due")
    p.add_argument("--source")

    p = sub.add_parser("find", help="用來源查（未完成和 archive/ 都查），唯讀")
    p.add_argument("--source", required=True, help="source 欄位包含這幾個字就算（例：訊息編號）")
    p.add_argument("--json", action="store_true", help="輸出 JSON")

    p = sub.add_parser("check", help="檢查格式（預設只報告；--fix 只修能確定的，再重產總表）")
    p.add_argument("--fix", action="store_true")

    p = sub.add_parser("migrate", help="舊格式待辦一次轉成一件一個檔（預設只預覽）")
    p.add_argument("--apply", action="store_true", help="真的建檔")
    p.add_argument("--archive-old", action="store_true", help="轉完的舊檔搬進對應的 archive/（不覆蓋）")

    a = ap.parse_args(argv)
    try:
        root, how, warn = find_home(a.root, script=__file__)
        if warn:
            print(warn, file=sys.stderr)
        now = dt.datetime.now()
        if a.cmd == "new":
            cmd_new(root, a, now)
        elif a.cmd == "done":
            cmd_done(root, a, now)
        elif a.cmd == "index":
            cmd_index(root)
        elif a.cmd == "list":
            cmd_list(root, a, now)
        elif a.cmd == "update":
            cmd_update(root, a, now)
        elif a.cmd == "find":
            cmd_find(root, a, now)
        elif a.cmd == "check":
            cmd_check(root, a, now)
        elif a.cmd == "migrate":
            cmd_migrate(root, a, now)
    except TodoError as e:
        print(f"錯誤：{e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
