#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""Ask_God：要主人回答／拍板的問題，一題一個檔的管理程式（只用 Python 3 標準函式庫；Mac、Windows 都能跑）。

規則（位置、檔名、檔頭、內文、答完、總表）寫在同資料夾的 FORMAT.md，程式和 AI 都照那份。
跟待辦程式（../todo/todo.py）分開兩支：待辦是「要做的事」，Ask_God 是「要主人回答的問題」；主人要去問別人的才是待辦。

位置：
  - 還沒答：100_Todo/ask_god/ 第一層
  - 答完：100_Todo/ask_god/archive/
  - 總表：100_Todo/Ask_God.md（程式產生、唯讀）
檔名：YYYY-MM-DD-HHMM-<短標題>.md（程式取時間）
檔頭：title、from、asked、by、about、seen、answered、written_back、todo（不用 status 鍵：待辦程式會把有 status 的檔當成放錯位置的待辦）

找助理資料夾（「家」＝底下同時有 000_Agent/ 和 .buddyos.env 的資料夾），照順序：
  --root 參數 → 環境變數 BUDDYOS_AGENT_HOME → 從目前資料夾往上找 → 從這支程式所在位置往上找
  → 地址卡 ~/.buddyos/home → 都沒有就報錯。

子指令：new、answer、written、list、count、index、check（用 -h 看參數）。
"""

import argparse
import datetime as dt
import difflib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

KEYS = ["title", "from", "asked", "by", "about", "seen", "answered", "written_back", "todo"]
# written_back 只在答完、about 有值時才有；todo 只在答完、接著建了待辦時才有
REQUIRED_KEYS = ["title", "from", "asked", "by", "about", "seen", "answered"]
DATE_KEYS = ["asked", "by", "answered"]
NAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{4}-.+\.md$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
BAD_CHARS = re.compile(r'[\\/:*?"<>|#^\[\]\x00-\x1f\x7f]')
WIN_RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])$", re.IGNORECASE)
ASK_DIR = ("100_Todo", "ask_god")
INDEX_NAME = "Ask_God.md"
TITLE_MAX = 20
# 「快到期」：by（最晚哪天要答）在今天起幾天內（含今天、含已過）。預設 3 天，可改
SOON_DAYS = 3
# new 去重（不分來源）：about 指同一個檔、而且標題相近就算同一題；about 都空的才退回「同一個 from＋標題相近」。
# 標題相近＝去掉空白和標點後一方包含另一方，或相似度到這個值以上。預設 0.75，可改
SIMILAR = 0.75
HOME_ENV = "BUDDYOS_AGENT_HOME"
HOME_MARK_DIR = "000_Agent"
HOME_MARK_FILE = ".buddyos.env"
USE_LINK = os.name != "nt"
ANSWER_HEAD = "## 答案"
WB_ALIASES = {"no": "no", "n": "no", "false": "no", "否": "no", "還沒": "no", "沒有": "no",
              "yes": "yes", "y": "yes", "true": "yes", "是": "yes", "已寫回": "yes"}


class AskError(Exception):
    pass


def force_utf8():
    """Windows 的終端機預設不是 UTF-8，印中文會炸；一律改成 UTF-8。"""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def show(path):
    return str(path).replace("\\", "/")


# ---------- 找家（跟 todo.py 同一套順序） ----------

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
    """回傳 (家的路徑, 怎麼找到的, 警告或空字串)。找不到丟 AskError。"""
    env = os.environ if env is None else env
    for value, how in ((arg_root, "--root"), (env.get(HOME_ENV, ""), f"環境變數 {HOME_ENV}")):
        if not value:
            continue
        p = Path(value).expanduser()
        if not p.is_dir():
            raise AskError(f"{how} 給的不是資料夾：{show(p)}")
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
    raise AskError(
        f"找不到助理資料夾（底下要同時有 {HOME_MARK_DIR}/ 和 {HOME_MARK_FILE}）。"
        f"請在助理資料夾裡跑，或加 --root <助理資料夾路徑>，或設環境變數 {HOME_ENV}=<助理資料夾路徑>；"
        f"還沒有助理就先建一個（/buddyos-create）。")


def ask_dir(root):
    return Path(root).joinpath(*ASK_DIR)


def rel(root, path):
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return show(path)


# ---------- 個資擋（照助理擴充 mcp/server/lib.js 的 PII_RULES，同一套寫法） ----------

def _luhn_ok(digits):
    total, dbl = 0, False
    for ch in reversed(digits):
        d = ord(ch) - 48
        if dbl:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        dbl = not dbl
    return total % 10 == 0


def _digits(v):
    return re.sub(r"[^0-9]", "", v)


_EMAIL_LOCAL_CH = re.compile(r"[A-Za-z0-9._%+-]")
_EMAIL_DOMAIN = re.compile(r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _find_emails(s):
    """先找 @，再看 @ 前一個字是不是 email 用字、@ 後面從那一點開始比 domain（跟擴充同一套，長字串不會變慢）。"""
    out = []
    i = s.find("@")
    while i != -1:
        if i > 0 and _EMAIL_LOCAL_CH.match(s[i - 1]):
            m = _EMAIL_DOMAIN.match(s, i + 1)
            if m:
                j = i
                while j > 0 and i - j < 64 and _EMAIL_LOCAL_CH.match(s[j - 1]):
                    j -= 1
                out.append(f"{s[j:i]}@{m.group(0)}".lower())
        i = s.find("@", i + 1)
    return out


_MOBILE = [re.compile(r"(?<![0-9])09(?:[-\s]?[0-9]){8}(?![0-9])"),
           re.compile(r"\+886[-\s]?9(?:[-\s]?[0-9]){8}(?![0-9])")]
_LANDLINE = [re.compile(r"(?<![0-9])0[2-8][0-9]{0,2}[-\s][0-9]{3,4}[-\s]?[0-9]{3,4}(?![0-9])"),
             re.compile(r"\(0[2-8][0-9]{0,2}\)\s?[0-9]{3,4}[-\s]?[0-9]{3,4}(?![0-9])"),
             re.compile(r"\+886[-\s]?[2-8][0-9]{0,2}[-\s]?[0-9]{3,4}[-\s]?[0-9]{3,4}(?![0-9])")]
_ID = re.compile(r"(?<![A-Za-z0-9])[A-Za-z][0-9]{9}(?![0-9])")
_CARD = re.compile(r"(?<![0-9])[0-9](?:[-\s]?[0-9]){12,18}(?![0-9])")
_ADDRESS = re.compile(
    r"(?:[一-鿿]{1,3}[縣市])?[一-鿿]{1,3}[區鄉鎮市][一-鿿0-9]{1,8}?(?:路|街|大道)"
    r"(?:[0-9一二三四五六七八九十]{1,3}段)?(?:[0-9]{1,5}巷)?(?:[0-9]{1,5}弄)?[0-9]{1,5}(?:之[0-9]{1,3})?號")

PII_RULES = [
    ("手機號碼", lambda s: [m.group(0) for r in _MOBILE for m in r.finditer(s)]),
    ("市話號碼", lambda s: [m.group(0) for r in _LANDLINE for m in r.finditer(s)]),
    ("身分證字號", lambda s: [m.group(0) for m in _ID.finditer(s)]),
    ("信用卡號", lambda s: [d for d in (_digits(m.group(0)) for m in _CARD.finditer(s))
                         if 13 <= len(d) <= 19 and _luhn_ok(d)]),
    ("Email", _find_emails),
    ("地址", lambda s: [m.group(0) for m in _ADDRESS.finditer(s)]),
]


def find_pii(text):
    """回找到的個資類型名稱（不回原文）。先 NFKC（全形數字、全形＠ 這類變形字還原）再比。"""
    s = unicodedata.normalize("NFKC", text or "")
    return [label for label, find in PII_RULES if find(s)]


def check_pii(*texts):
    labels = find_pii("\n".join(t for t in texts if t))
    if labels:
        raise AskError(
            f"沒有寫：內容裡看起來有個資（{'、'.join(labels)}）。助理的規矩：電話、地址、身分證字號、信用卡號、email "
            f"不寫進助理資料夾，請改成代稱再寫一次，例：「陳先生（電話見訂單系統）」。"
            f"（這是程式照格式猜的，可能誤判；如果其實不是個資，照實跟主人說被擋的原因，由主人決定怎麼寫，不要自己換寫法繞過。）")


# ---------- 檔頭讀寫 ----------

def yaml_value(v):
    if v is None or v == "":
        return ""
    s = str(v)
    if (re.search(r'[:#\[\]{}&*!|>\'"%@`,]', s) or s != s.strip()
            or s.lower() in ("true", "false", "null", "yes", "no", "~")):
        return json.dumps(s, ensure_ascii=False)
    return s


def seen_list(v):
    """seen 存成 [2026-11-07, 2026-11-14]；讀回來是日期清單。"""
    if isinstance(v, list):
        return v
    s = (v or "").strip()
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1]
    return [x.strip().strip('"').strip("'") for x in s.split(",") if x.strip()]


def dump(meta, body):
    lines = ["---"]
    for k in KEYS:
        if k not in meta:
            continue
        if k == "seen":
            days = seen_list(meta.get("seen"))
            lines.append(f"seen: [{', '.join(days)}]" if days else "seen:")
            continue
        if k == "written_back":
            v = meta.get(k) or ""
            lines.append(f"written_back: {v}" if v else "written_back:")  # no／yes 原樣寫（不加引號）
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
    return Path(path).read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


def write_text(path, text, exclusive=False):
    with open(path, "x" if exclusive else "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def parse_full(path):
    """回傳 (meta, body, info)。info：has_fm、closed、dups。跟 todo.py 的 parse_full 同一套。"""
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


# ---------- 檔名、日期 ----------

def check_date(s, name):
    if s and not DATE_RE.match(s):
        raise AskError(f"{name} 要寫 YYYY-MM-DD，收到「{s}」。")
    if s:
        try:
            dt.date.fromisoformat(s)
        except ValueError:
            raise AskError(f"{name} 不是有效日期：「{s}」。")


def normalize_date(s):
    m = re.fullmatch(r"\s*(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?\s*", s or "")
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return None


def safe_title(title):
    t = BAD_CHARS.sub("", title)
    t = re.sub(r"\s+", " ", t).strip().strip(".").strip()
    if not t:
        raise AskError("標題去掉檔名不能用的字元後是空的。")
    if WIN_RESERVED.match(t):
        t += "_"
    return t


def filename_title(title):
    t = safe_title(title)
    if len(t) > TITLE_MAX:
        return t[:TITLE_MAX].rstrip().rstrip(".").rstrip(), True
    return t, False


def name_problems(name):
    probs = []
    if not NAME_RE.match(name):
        return ["檔名不是 YYYY-MM-DD-HHMM-<短標題>.md"]
    try:
        dt.datetime.strptime(name[:15], "%Y-%m-%d-%H%M")
    except ValueError:
        probs.append(f"檔名開頭「{name[:15]}」不是有效的日期時間")
    part = name[16:-3]
    if BAD_CHARS.search(part):
        probs.append("檔名有不能用的字元（\\ / : * ? \" < > | # ^ [ ] 或控制字元）")
    if part != part.rstrip(" .") or part != part.strip():
        probs.append("檔名的標題部分開頭或結尾有空白／句點（Windows 不允許）")
    return probs


SEEN_BAD = re.compile(r"[\[\],\n\r]")


def seen_norm(x):
    """seen 的一項：「YYYY-MM-DD」或「YYYY-MM-DD 來源」；日期寫法不對的改成 YYYY-MM-DD，認不出回 None。"""
    parts = (x or "").strip().split(None, 1)
    if not parts:
        return None
    d = normalize_date(parts[0])
    if not d:
        return None
    return d + (" " + parts[1].strip() if len(parts) > 1 else "")


def norm_about(s):
    s = (s or "").strip().replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s.rstrip("/")


def squash(s):
    """去掉空白和標點（中英文都算），比標題用。"""
    return "".join(ch for ch in unicodedata.normalize("NFKC", s or "")
                   if not ch.isspace() and not unicodedata.category(ch).startswith(("P", "S")))


def similar(a, b):
    a, b = squash(a), squash(b)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= SIMILAR


# ---------- 搬檔（等同 mv -n） ----------

def safe_move(src, dest):
    src, dest = Path(src), Path(dest)
    if dest.exists():
        raise AskError(f"目的地已有同名檔，沒搬：{show(dest)}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    moved = False
    if USE_LINK:
        try:
            os.link(src, dest)
            os.unlink(src)
            moved = True
        except FileExistsError:
            raise AskError(f"目的地已有同名檔，沒搬：{show(dest)}")
        except OSError:
            moved = False
    if not moved:
        if dest.exists():
            raise AskError(f"目的地已有同名檔，沒搬：{show(dest)}")
        try:
            os.rename(src, dest)
        except FileExistsError:
            raise AskError(f"目的地已有同名檔，沒搬：{show(dest)}")
    if src.exists() or not dest.exists():
        raise AskError(f"搬完檢查對不上：來源還在 {src.exists()}、目的地在 {dest.exists()}")


# ---------- 掃題目 ----------

def q_files(d):
    if not d.is_dir():
        return []
    return [f for f in sorted(d.iterdir()) if f.is_file() and NAME_RE.match(f.name)]


def make_item(root, f, answered):
    meta, body = parse(f)
    return {"path": f, "meta": meta, "body": body, "title": meta.get("title") or f.name[16:-3],
            "answered": answered}


def scan_open(root):
    return [make_item(root, f, False) for f in q_files(ask_dir(root))]


def scan_done(root):
    return [make_item(root, f, True) for f in q_files(ask_dir(root) / "archive")]


def age_days(it, today):
    a = it["meta"].get("asked") or it["path"].name[:10]
    try:
        return (today - dt.date.fromisoformat(a)).days
    except ValueError:
        return 0


def days_left(it, today):
    """離 by 還有幾天（負的＝過了）；沒有 by 回 None。"""
    b = (it["meta"].get("by") or "").strip()
    if not b:
        return None
    try:
        return (dt.date.fromisoformat(b) - today).days
    except ValueError:
        return None


def is_soon(it, today):
    d = days_left(it, today)
    return d is not None and d <= SOON_DAYS


def sort_key(it, today):
    """有 by 的先（越早到期越前面），再照建立時間（檔名）由舊到新。"""
    d = days_left(it, today)
    return (0 if d is not None else 1, d if d is not None else 0, it["path"].name)


def resolve(root, query, where):
    """where：'open'（還沒答）或 'done'（archive）。回傳檔案路徑；對到 0 或多件丟 AskError。"""
    d = ask_dir(root) if where == "open" else ask_dir(root) / "archive"
    p = Path(query)
    cand = [p] if p.is_absolute() else [Path.cwd() / p, Path(root) / p]
    for c in cand:
        if c.is_file():
            if not NAME_RE.match(c.name):
                raise AskError(f"不是 Ask_God 題目檔（檔名不是日期時間開頭）：{show(c)}")
            c = c.resolve()
            if c.parent == d.resolve():
                return c
            return None
    items = scan_open(root) if where == "open" else scan_done(root)
    q = query.strip()
    hits = [it for it in items if q and (q in it["title"] or q in it["path"].name)]
    if len(hits) == 1:
        return hits[0]["path"]
    if not hits:
        return None
    lines = [f"「{q}」對到 {len(hits)} 題，沒動任何檔；請給更明確的片段或完整路徑："]
    for it in hits:
        lines.append(f"  - {it['title']}  ({rel(root, it['path'])})")
    raise AskError("\n".join(lines))


def answer_text(body):
    m = re.search(rf"(?m)^{re.escape(ANSWER_HEAD)}[ \t]*$", body)
    if not m:
        return ""
    seg = body[m.end():]
    nxt = re.search(r"(?m)^## ", seg)
    if nxt:
        seg = seg[:nxt.start()]
    return seg.strip()


def summary(s, n=60):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n] + "…"


# ---------- 總表 ----------

def link_path(p):
    return p.replace("%", "%25").replace(" ", "%20").replace("(", "%28").replace(")", "%29")


def item_line(it, today):
    m = it["meta"]
    extra = []
    if m.get("from"):
        extra.append(f"誰問：{m['from']}")
    if m.get("asked"):
        extra.append(f"問了：{m['asked']}")
    extra.append(f"掛 {age_days(it, today)} 天")
    d = days_left(it, today)
    if d is not None:
        mark = "（已過）" if d < 0 else ("（快到期）" if d <= SOON_DAYS else "")
        extra.append(f"最晚：{m['by']}{mark}")
    n_seen = len(seen_list(m.get("seen")))
    if n_seen:
        extra.append(f"又遇到 {n_seen} 次")
    r = f"ask_god/{it['path'].name}"
    # 總表只給人看：一般條列、不放勾選框（在這裡打勾改到的是總表、不是題目本身）
    return f"- {it['title']}（{'｜'.join(extra)}）（[{r}]({link_path(r)})）"


def build_index(root, today):
    items = sorted(scan_open(root), key=lambda it: sort_key(it, today))
    out = [
        "# Ask_God",
        "",
        "> 唯讀，程式產生、不要手改；要回答跟助理說（「Ask_God」「回答問題」），或用助理擴充的 answer_question。",
        "> 由 `000_Agent/scripts/ask_god/ask.py index` 產生；一題一個檔，放在 `100_Todo/ask_god/`，答完搬 `100_Todo/ask_god/archive/`。",
        "",
    ]
    if not items:
        out.append("目前沒有要你回答的問題。")
    else:
        n_soon = sum(1 for it in items if is_soon(it, today))
        head = f"共 {len(items)} 題沒答"
        if n_soon:
            head += f"，其中 {n_soon} 題 {SOON_DAYS} 天內要答（或已過）"
        out += [head + "。", ""]
        out += [item_line(it, today) for it in items]
    return "\n".join(out).rstrip("\n") + "\n", len(items)


def cmd_index(root, now, quiet=False):
    base = Path(root) / "100_Todo"
    text, n = build_index(root, now.date())
    base.mkdir(parents=True, exist_ok=True)
    write_text(base / INDEX_NAME, text)
    if not quiet:
        print(f"總表已更新：{rel(root, base / INDEX_NAME)}（{n} 題沒答）")


# ---------- 子指令 ----------

def build_body(title, question, options, recommend, extra):
    body = f"\n# {title}\n"
    if question:
        body += f"\n## 問題\n\n{question.rstrip()}\n"
    if options:
        body += "\n## 選項\n\n"
        for i, o in enumerate(options):
            label = chr(ord("A") + i) if i < 26 else str(i + 1)
            body += f"- {label}：{o.strip()}\n"
    if recommend:
        body += f"\n## 我推\n\n{recommend.rstrip()}\n"
    if extra:
        body += f"\n{extra.rstrip()}\n"
    return body


def cmd_new(root, a, now):
    title = (a.title or "").strip()
    if not title:
        raise AskError("--title 不能空。")
    frm = (a.from_ or "").strip()
    if not frm:
        raise AskError("--from 不能空（誰問的：助理的名字、skill 名或排程名）。")
    about = norm_about(a.about)
    check_date(a.by or "", "--by")
    options = [o for o in (a.option or []) if o.strip()]
    check_pii(title, frm, about, a.question, a.recommend, a.body, *options)
    today = now.date().isoformat()
    # 去重（不分來源）：about 同一個檔＋標題相近 → 不新增，原題 seen 加「今天 新來源」
    #   about 兩邊都空的 → 同一個 from＋標題相近才算
    if not a.force_new:
        for it in scan_open(root):
            m = it["meta"]
            old_about = norm_about(m.get("about"))
            if about or old_about:
                if old_about != about:
                    continue
                why = "about 同一個檔、標題相近"
            else:
                if (m.get("from") or "").strip() != frm:
                    continue
                why = "同一個 from、標題相近（都沒寫 about）"
            if similar(it["title"], title):
                days = seen_list(m.get("seen"))
                entry = f"{today} {SEEN_BAD.sub('', frm)}".strip()
                added = ""
                if entry not in days:
                    days.append(entry)
                    m["seen"] = days
                    write_text(it["path"], dump(m, it["body"]))
                    added = f"，在 seen 加了「{entry}」"
                print(f"已有相近的未答題（{why}），沒新增{added}：{rel(root, it['path'])}")
                print(f"  原題：{it['title']}（問了 {m.get('asked', '')}，又遇到 {len(days)} 次）")
                print("  確定是不同的題就加 --force-new 再跑一次。")
                cmd_index(root, now, quiet=True)
                return
    d = ask_dir(root)
    fname_title, cut = filename_title(title)
    target = d / f"{now:%Y-%m-%d-%H%M}-{fname_title}.md"
    if target.exists() or (d / "archive" / target.name).exists():
        raise AskError(f"同名檔已存在，沒蓋：{rel(root, target)}（等一分鐘或換標題）")
    meta = {"title": title, "from": frm, "asked": today, "by": a.by or "", "about": about,
            "seen": [], "answered": ""}
    d.mkdir(parents=True, exist_ok=True)
    try:
        write_text(target, dump(meta, build_body(title, a.question, options, a.recommend, a.body)), exclusive=True)
    except FileExistsError:
        raise AskError(f"同名檔已存在，沒蓋：{rel(root, target)}")
    warn = f"（注意：標題超過 {TITLE_MAX} 字，檔名只取前 {TITLE_MAX} 字；檔頭 title 保留全文）" if cut else ""
    print(f"已建：{rel(root, target)}{warn}")
    cmd_index(root, now, quiet=False)


def already_answered(root, path):
    meta, body = parse(path)
    ans = answer_text(body)
    when = meta.get("answered") or "（沒寫日期）"
    print(f"這題 {when} 已經答過：{summary(ans) or '（沒有答案文字）'}（{rel(root, path)}；沒重寫）")


def cmd_answer(root, a, now):
    text = (a.text or "").strip()
    if not text:
        raise AskError("--text 不能空（主人的答案；不要了就寫「不用了」）。")
    src = resolve(root, a.target, "open")
    if src is None:
        done = resolve(root, a.target, "done")
        if done is not None:
            already_answered(root, done)
            return
        raise AskError(f"「{a.target}」對不到任何 Ask_God 題目（沒答的和 archive/ 都找過），沒動任何檔。")
    todo = norm_about(a.todo)
    check_pii(text, todo)
    dest = src.parent / "archive" / src.name
    if dest.exists():
        raise AskError(f"archive 已有同名檔，沒寫也沒搬：{rel(root, dest)}")
    meta, body = parse(src)
    today = now.date().isoformat()
    meta["answered"] = today
    about = norm_about(meta.get("about"))
    if about:
        meta["written_back"] = "no"
    if todo:
        meta["todo"] = todo
    body = body.rstrip("\n") + f"\n\n{ANSWER_HEAD}\n\n{text}\n"
    write_text(src, dump(meta, body))
    try:
        safe_move(src, dest)
    except AskError as e:
        raise AskError(f"{e}（原檔已寫入答案，還在原處）")
    print(f"已答：{meta.get('title') or src.name[16:-3]} → {rel(root, dest)}（answered: {today}）")
    where = about if about else "相關的檔"
    print(f"提醒：答案要寫回 {where} 或決定紀錄；寫回後跑 written \"{dest.name}\" 標成已寫回。")
    if todo:
        print(f"接著要做的待辦：{todo}")
    cmd_index(root, now, quiet=False)


def cmd_written(root, a, now):
    p = resolve(root, a.target, "done")
    if p is None:
        if resolve(root, a.target, "open") is not None:
            raise AskError(f"「{a.target}」還沒答，先用 answer 寫答案。")
        raise AskError(f"「{a.target}」在 archive/ 找不到答過的題目，沒動任何檔。")
    meta, body = parse(p)
    if (meta.get("written_back") or "") == "yes":
        print(f"已經標過寫回：{rel(root, p)}")
        return
    meta["written_back"] = "yes"
    write_text(p, dump(meta, body))
    print(f"已標寫回：{rel(root, p)}（written_back: yes）")


def item_json(root, it, today):
    m = it["meta"]
    d = dict(m)
    d["title"] = it["title"]
    d["seen"] = seen_list(m.get("seen"))
    d["path"] = rel(root, it["path"])
    d["age_days"] = age_days(it, today)
    d["days_left"] = days_left(it, today)
    d["soon"] = is_soon(it, today)
    if it["answered"]:
        d["answer"] = answer_text(it["body"])
    return d


def cmd_list(root, a, now):
    today = now.date()
    if a.unwritten:
        items = [it for it in scan_done(root) if (it["meta"].get("written_back") or "") == "no"]
    elif a.answered:
        items = scan_done(root)
        if a.since:
            check_date(a.since, "--since")
            items = [it for it in items if (it["meta"].get("answered") or "") >= a.since]
    else:
        items = scan_open(root)
    if a.from_:
        items = [it for it in items if a.from_ in (it["meta"].get("from") or "")]
    if a.older_than is not None:
        items = [it for it in items if age_days(it, today) > a.older_than]
    items.sort(key=lambda it: sort_key(it, today))
    if a.json:
        print(json.dumps([item_json(root, it, today) for it in items], ensure_ascii=False, indent=2))
        return
    kind = "答了還沒寫回的" if a.unwritten else ("答過的" if a.answered else "沒答的")
    if not items:
        print(f"沒有符合的{kind}題目。")
        return
    for it in items:
        m = it["meta"]
        extra = [f"誰問：{m.get('from', '')}", f"問了：{m.get('asked', '')}"]
        if it["answered"]:
            extra.append(f"答了：{m.get('answered', '')}")
            if m.get("written_back"):
                extra.append(f"寫回：{m['written_back']}")
        else:
            extra.append(f"掛 {age_days(it, today)} 天")
            dl = days_left(it, today)
            if dl is not None:
                extra.append(f"最晚：{m.get('by')}" + ("（已過）" if dl < 0 else ("（快到期）" if dl <= SOON_DAYS else "")))
            if seen_list(m.get("seen")):
                extra.append(f"又遇到 {len(seen_list(m.get('seen')))} 次")
        print(f"- {it['title']}（{'｜'.join(extra)}）  {rel(root, it['path'])}")
    print(f"共 {len(items)} 題")


def cmd_count(root, a, now):
    items = scan_open(root)
    if a.soon:
        today = now.date()
        print(sum(1 for it in items if is_soon(it, today)))
    elif a.unwritten:
        print(sum(1 for it in scan_done(root) if (it["meta"].get("written_back") or "") == "no"))
    else:
        print(len(items))


# ---------- check ----------

def check_file(root, f, in_archive, fix):
    probs, fixed = [], []
    probs += name_problems(f.name)
    meta, body, info = parse_full(f)
    if not info["has_fm"]:
        return probs + ["沒有檔頭（--- 包住的 YAML）；要手動補"], fixed
    if not info["closed"]:
        return probs + ["檔頭沒有收尾的 ---；要手動補"], fixed
    changed = False
    for k in sorted(set(info["dups"])):
        probs.append(f"欄位 {k} 重複出現（以最後一個為準）；要手動刪多的")
    if "status" in meta:
        probs.append("有 status 鍵：待辦程式（todo.py check）會把這個檔當成放錯位置的待辦；要手動拿掉這行")
    typo_of = set()
    for k in meta:
        if k in KEYS or k == "status":
            continue
        close = difflib.get_close_matches(k.lower(), KEYS, n=1, cutoff=0.75)
        if close:
            typo_of.add(close[0])
            probs.append(f"欄位「{k}」疑似拼錯，應該是「{close[0]}」；要手動改")
        else:
            probs.append(f"不認識的欄位「{k}」（程式會保留，不影響使用）")
    fname_date = normalize_date(f.name[:10])
    for k in REQUIRED_KEYS:
        if k in meta or k in typo_of:
            continue
        val = fname_date if (k == "asked" and fname_date) else ""
        if fix:
            meta[k] = val
            changed = True
            fixed.append(f"補欄位 {k}: {val or '（空）'}")
        elif k in ("title", "from"):
            probs.append(f"缺欄位 {k}；要手動填（--fix 只會補空欄位）")
        else:
            probs.append(f"缺欄位 {k}（--fix 會補成 {val or '空的'}）")
    if "asked" in meta and not meta["asked"] and fname_date:
        if fix:
            meta["asked"] = fname_date
            changed = True
            fixed.append(f"asked 從檔名補成 {fname_date}")
        else:
            probs.append(f"asked 是空的（--fix 會從檔名補成 {fname_date}）")
    for k in ("title", "from"):
        if k in meta and not (meta.get(k) or "").strip():
            probs.append(f"{k} 是空的；要手動填")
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
    raw_seen = seen_list(meta.get("seen"))
    bad_seen = [x for x in raw_seen if not seen_norm(x)]
    if bad_seen:
        probs.append(f"seen 裡有開頭不是日期的值（{'、'.join(bad_seen)}）；要手動改")
    elif raw_seen and [seen_norm(x) for x in raw_seen] != raw_seen:
        if fix:
            meta["seen"] = [seen_norm(x) for x in raw_seen]
            changed = True
            fixed.append("seen 的日期改成 YYYY-MM-DD")
        else:
            probs.append("seen 的日期寫法不對（--fix 會改成 YYYY-MM-DD）")
    ans = meta.get("answered") or ""
    if in_archive:
        if not ans:
            probs.append("在 archive/ 但 answered 是空的（不知道哪天答的，要手動補）")
        if not answer_text(body):
            probs.append(f"在 archive/ 但內文沒有「{ANSWER_HEAD}」段")
        wb = meta.get("written_back")
        wbn = WB_ALIASES.get((wb or "").strip().lower()) if wb is not None else None
        if wb is not None and wb not in ("", "no", "yes"):
            if wbn:
                if fix:
                    meta["written_back"] = wbn
                    changed = True
                    fixed.append(f"written_back: {wb} → {wbn}")
                else:
                    probs.append(f"written_back「{wb}」寫法不對（--fix 會改成 {wbn}）")
            else:
                probs.append(f"written_back「{wb}」只能是 no 或 yes；要手動改")
        if wb is None and norm_about(meta.get("about")):
            if fix:
                meta["written_back"] = "no"
                changed = True
                fixed.append("補 written_back: no（about 有值、答完要寫回）")
            else:
                probs.append("答過、about 有值但沒有 written_back（--fix 會補成 no）")
    elif ans:
        probs.append(f"寫了 answered（{ans}）但還在未答區；要用 answer 指令搬 archive/")
    pii = find_pii(dump({k: v for k, v in meta.items() if k != "seen"}, body))
    if pii:
        probs.append(f"內容看起來有個資（{'、'.join(pii)}，程式照格式猜的）；要手動改成代稱")
    if re.search(r"(?m)^[-*] \[ \] ", body):
        probs.append("內文有「- [ ]」（會被當成舊格式的待辦）；改用「- 」開頭")
    if fix and not info["dups"] and not typo_of:
        # 手寫的小偏差（鍵的順序、seen 沒寫中括號、多餘的引號或空白）：整理成程式寫的樣子，內文不動
        if changed or dump(meta, body) != read_text(f):
            if not changed:
                fixed.append("檔頭整理成程式的寫法（鍵的順序、seen 的中括號、引號；內文沒動）")
            changed = True
    if changed and fix:
        write_text(f, dump(meta, body))
    return probs, fixed


def cmd_check(root, a, now):
    d = ask_dir(root)
    results = []
    n_open = n_done = 0
    for sub, in_archive in ((d, False), (d / "archive", True)):
        if not sub.is_dir():
            continue
        for f in sorted(sub.iterdir()):
            if not f.is_file() or f.suffix.lower() != ".md" or f.name == "README.md":
                continue
            if not NAME_RE.match(f.name):
                results.append((f, ["檔名不是 YYYY-MM-DD-HHMM-<短標題>.md；要手動改名或搬走"], []))
                continue
            probs, fixed = check_file(root, f, in_archive, a.fix)
            if in_archive:
                n_done += 1
            else:
                n_open += 1
            if probs or fixed:
                results.append((f, probs, fixed))
        if not in_archive:
            for sd in sorted(sub.iterdir()):
                if sd.is_dir() and sd.name != "archive":
                    results.append((sd, ["ask_god/ 底下只放題目檔和 archive/；這個資料夾要手動搬走"], []))
    n_probs = sum(len(p) for _, p, _ in results)
    n_fixed = sum(len(x) for _, _, x in results)
    print(f"檢查了 {n_open + n_done} 個題目檔（沒答 {n_open}、答過 {n_done}）。")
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
    text, n = build_index(root, now.date())
    idx = Path(root) / "100_Todo" / INDEX_NAME
    if a.fix:
        cmd_index(root, now, quiet=False)
    else:
        same = idx.is_file() and read_text(idx) == text
        print(f"總表：{'跟現況一致' if same else '跟現況不一致（--fix 或 index 會重產）'}（沒答 {n} 題）。")


# ---------- 入口 ----------

def main(argv=None):
    force_utf8()
    ap = argparse.ArgumentParser(description="Ask_God（要主人回答的問題）一題一個檔：new／answer／written／list／count／index／check")
    ap.add_argument("--root", default=None,
                    help=f"助理資料夾路徑（沒給就照順序找：環境變數 {HOME_ENV} → 目前資料夾往上找 → 程式所在位置往上找 → ~/.buddyos/home）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("new", help="建一題（about 指同一個檔、標題相近的未答題已經有 → 不新增，原題 seen 加「今天 來源」）")
    p.add_argument("--title", required=True, help="短標題，20 字內，看標題就知道問什麼")
    p.add_argument("--from", dest="from_", required=True, help="誰問的：助理的名字、skill 名（例 buddyos-memory-tidy）或排程名")
    p.add_argument("--about", default="", help="背景在哪個檔（助理資料夾裡的相對路徑）；主人答了要寫回這裡")
    p.add_argument("--by", default="", help="最晚哪天要答（YYYY-MM-DD，選填）")
    p.add_argument("--question", default="", help="問題：哪件事、為什麼不能自己定")
    p.add_argument("--option", action="append", help="選項，可給多次，依序標 A、B、C…")
    p.add_argument("--recommend", default="", help="我推哪個、為什麼")
    p.add_argument("--body", default="", help="其他補充（接在最後）")
    p.add_argument("--force-new", action="store_true", help="確定跟相近的那題不是同一題，照樣新增")

    p = sub.add_parser("answer", help="寫答案、搬 archive/、重產總表（已經答過的不重寫，只印之前的答案）")
    p.add_argument("target", help="題目檔路徑或標題片段")
    p.add_argument("--text", required=True, help="主人的答案（不要了就寫「不用了」）")
    p.add_argument("--todo", default="", help="答案要接著做事、建了待辦時：那件待辦的檔案路徑（記在檔頭 todo）")

    p = sub.add_parser("written", help="答案已經寫回 about 指的檔或決定紀錄 → written_back 改成 yes")
    p.add_argument("target", help="archive/ 裡的題目檔路徑或標題片段")

    p = sub.add_parser("list", help="唯讀列出題目（預設：沒答的）")
    p.add_argument("--json", action="store_true", help="輸出 JSON")
    p.add_argument("--older-than", type=int, default=None, help="只列掛超過 N 天的")
    p.add_argument("--from", dest="from_", default="", help="from 包含這幾個字就算")
    p.add_argument("--answered", action="store_true", help="改列答過的（archive/）")
    p.add_argument("--since", default="", help="和 --answered 一起用：answered 在這天（含）之後的")
    p.add_argument("--unwritten", action="store_true", help="改列答了、答案還沒寫回的（written_back: no）")

    p = sub.add_parser("count", help="只印沒答的題數（一個數字）")
    p.add_argument("--soon", action="store_true", help=f"改印 by 在 {SOON_DAYS} 天內（含已過）的題數")
    p.add_argument("--unwritten", action="store_true", help="改印答了還沒寫回的題數")

    sub.add_parser("index", help="重產 100_Todo/Ask_God.md")

    p = sub.add_parser("check", help="檢查格式（預設只報告；--fix 只修能確定的，再重產總表）")
    p.add_argument("--fix", action="store_true")

    a = ap.parse_args(argv)
    try:
        root, how, warn = find_home(a.root, script=__file__)
        if warn:
            print(warn, file=sys.stderr)
        now = dt.datetime.now()
        {"new": cmd_new, "answer": cmd_answer, "written": cmd_written, "list": cmd_list,
         "count": cmd_count, "check": cmd_check}.get(a.cmd, lambda r, x, n: cmd_index(r, n))(root, a, now)
    except AskError as e:
        print(f"錯誤：{e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
