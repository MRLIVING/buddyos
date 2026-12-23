#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""card.py：寫專案名片（400_Project/<專案>/README.md）的唯一入口（buddyos-project-card）。

為什麼有這支：
  原本每小時日誌、記東西、記憶整理、個人規則各自寫名片，沒有共同規則，一位使用者的「東西在哪」漏記約 40 筆、錯 6 處。
  固定步驟（找規則檔、查重複、路徑在不在、擋明顯個資、建「待歸位」小段、搬行）交給這支程式，判斷交給 Claude。
  Mac、Windows（PowerShell、Git Bash）同一行指令都能跑；沒有 Python 時照同資料夾的 FORMAT.md 手寫。

基本約定（規則檔不能放寬）：
  - 新東西一律先放「### 新加的，待歸位」小段（沒有就建）；
  - 一行至少「名稱＋路徑或網址」；不寫個資；
  - 只追加不刪；加之前查重複、路徑先確認存在；
  - 歸位只搬「待歸位」裡的行、內容一字不改，其他段不重排。

用法（python3；Windows 把 python3 換成 py 或 python）：
  card.py rules <名片> [--root <家>]
      印這次照哪份寫法規則：「rules<Tab><路徑><Tab><來源>」（來源：pointer＝名片開頭「寫法見：」、same-dir＝名片同一層的
      名片寫法.md、profile＝<家>/000_Agent/profile/名片寫法.md），都沒有印「rules<Tab>none」；
      三層：專案（名片前 20 行「寫法見：」→ 名片同一層 名片寫法.md）→ 主人個人預設（<家>/000_Agent/profile/名片寫法.md）
      → 都沒有就基本約定。專案的蓋過個人的。
      某一份讀不到印「unreadable<Tab><路徑>」、在但沒有「## 分組」印「broken<Tab><路徑>」，再往下一層找
      （這兩個字是給 Claude 看的，跟主人講要換成白話）。
      --groups：另外印規則檔「## 分組」底下的每個「### 標題」（「group<Tab><標題>」；系統段名、怪字元的標題不算組）；
      規則檔其他的字一律不印、不照做。
  card.py add <名片> --name <名稱> (--path <路徑> | --url <網址>) [--online <網址>] [--text <整行>] [--root <家>]
      在「### 新加的，待歸位」最後加一行（預設「- <名稱>：<路徑>；線上版 <網址>」，只有網址就「- <名稱>：<網址>」；
      --text 給整行時，裡面要有那個名稱，路徑或網址（和 --online）要單獨成一個完整欄位）。印一個字：added／dup（已經有）／missing（路徑不在）／pii（像個資）。
  card.py pending <名片>
      列「待歸位」裡的每一行：「<行號><Tab><內容>」；最後一行「count<Tab><數量>」。
  card.py place <名片> --line <那一行的內容或不重複的片段> --to <組標題> [--create] [--root <家>]
      把待歸位的那一行原封不動搬到那組的最後。印「placed<Tab><組標題>」（不印那一行）；那一行像個資印 pii、
      判斷不了印「unplaced<Tab><原因>」，都不動檔。
      能搬去的組：待歸位所在那個「## 」段底下的「### <組標題>」，或寫法規則「## 分組」裡有的「## <組標題>」；
      系統段名（目標、狀態、東西在哪、下一步、分工、誰負責什麼、待歸位）不能當組。
      --create：名片裡還沒有這組、而且它是寫法規則「## 分組」裡的組 → 在「待歸位」前面開「### <組標題>」再搬。
  card.py status <名片> --text <新的狀態>
      把「## 狀態」那段換成 --text（多行可以，但不能有「# 」「## 」標題行或 ``` 行）；沒有這段就加在「## 目標」那段後面
      （沒有目標就放在第一個標題後面）。像個資印 pii、不動檔。
  card.py note <名片> --section <段名> --text <一行>
      名片其他段（分工、人這類）只追加一行：加在「## <段名>」那段最後；沒有這段就在「## 東西在哪」前面開（沒有東西在哪就在檔尾）。
      東西在哪、狀態、目標、待歸位不能用這個寫。印 noted／dup（那段已經有一樣的行）／pii。
結束碼：0 做了或查到（dup 也是 0）；1 沒找到（rules none、pending 是空的）；2 參數錯、讀不到名片、名片不在
  <家>/400_Project 裡或是連結；3 pii；4 missing；5 unplaced；6 名片的結構拿不準（兩個待歸位、兩個狀態段…）、
  核對沒過、或寫的時候名片被別人改了（bad<Tab><原因>），都不動檔。
安全：名片要是 <家>/400_Project 底下的一般檔（不是連結、實際位置也在裡面）；同一張名片一次只一個程式在改（鎖，放主人
  自己的快取資料夾，核過是自己的、別人不能寫、不是連結；對不遵守鎖又同時搬動資料夾的程序不保證）；
  寫入先寫到同資料夾的唯一暫存檔（排他建立），換上去前再核一次名片沒被換掉、內容沒被改；換行照原檔每一行原樣保留。
只改參數給的那張名片；不刪檔（自己的暫存檔除外）、不上網、不讀規則檔以外的檔。
"""
import argparse
import hashlib
import os
import re
import stat
import sys
import tempfile
import time
import unicodedata

PENDING = "新加的，待歸位"
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")   # 照 CommonMark：開頭最多 3 個空格（Tab 算 4 格、全形或不換行空白都不算縮排）
FENCE_TAIL_OK = re.compile(r"[ \t]*")
FENCE_LIKE_RE = re.compile(r"^\s*(`{3,}|~{3,})")   # 擋寫入用：任何縮排、看起來像 ``` 的行都不收（比 FENCE_RE 寬）
POINTER_RE = re.compile(r"^\s*(?:>\s*)?寫法見[：:]\s*`?([^`]+?)`?\s*$")
RULES_NAME = "名片寫法.md"
POINTER_SCAN_LINES = 20
# 系統段名：不能當組、note 不能寫（狀態、東西在哪由程式管）
RESERVED = {"目標", "狀態", "東西在哪", "下一步", "分工", "誰負責什麼", PENDING, "分組", "欄位"}
NOTE_FORBIDDEN = {"目標", "狀態", "東西在哪", PENDING}
URL_RE = re.compile(r"^https?://\S+$", re.I)
URL_FIND_RE = re.compile(r"https?://[^\s；，,）)>」`]+", re.I)
try:
    LOCK_WAIT = max(0.0, float(os.environ.get("BUDDYOS_CARD_LOCK_WAIT", "30")))   # 測試用環境變數縮短
except ValueError:
    LOCK_WAIT = 30.0

# 明顯的個資樣式（其他靠 Claude 判斷）
PII_RES = [
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),                       # email
    re.compile(r"(?<!\d)09\d{2}[-\s]?\d{3}[-\s]?\d{3}(?!\d)"),      # 台灣手機
    re.compile(r"(?<![\w])[A-Z][12]\d{8}(?!\d)"),                   # 身分證字號
    re.compile(r"(?<!\d)(?:\d{4}[-\s]?){3}\d{4}(?!\d)"),            # 信用卡號
    re.compile(r"(?<!\d)0\d{1,2}[-\s]?\d{3,4}[-\s]?\d{4}(?!\d)"),   # 市話
]


class Stop(Exception):
    """印一行、回結束碼、不動檔。"""

    def __init__(self, code, line=None, msg=None):
        Exception.__init__(self, line or msg or "")
        self.code, self.line, self.msg = code, line, msg


def out(s):
    sys.stdout.write(s + "\n")


def err(s):
    sys.stderr.write(s + "\n")


# ---------- 名片：一行一行，每行記自己的換行（混合換行、沒有結尾換行都照原樣） ----------
class Doc(object):
    def __init__(self, raw):
        self.bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw[3:].decode("utf-8") if self.bom else raw.decode("utf-8")
        parts = re.split(r"(\r\n|\n)", text)
        self.lines, self.eols = [], []
        for i in range(0, len(parts), 2):
            eol = parts[i + 1] if i + 1 < len(parts) else ""
            if i + 1 >= len(parts) and parts[i] == "":
                break   # 檔尾換行後面那個空字串
            self.lines.append(parts[i])
            self.eols.append(eol)
        crlf = sum(1 for e in self.eols if e == "\r\n")
        lf = sum(1 for e in self.eols if e == "\n")
        self.nl = "\r\n" if crlf > lf else "\n"

    def copy(self):
        d = Doc.__new__(Doc)
        d.bom, d.nl, d.lines, d.eols = self.bom, self.nl, list(self.lines), list(self.eols)
        return d

    def bytes(self):
        data = "".join(l + e for l, e in zip(self.lines, self.eols)).encode("utf-8")
        return (b"\xef\xbb\xbf" + data) if self.bom else data

    def insert(self, at, new):
        """在 at 插入幾行（用這份名片主要的換行）；插在檔尾而原本最後一行沒有換行 → 那行補換行、新的最後一行照樣不帶。"""
        if not new:
            return
        eols = [self.nl] * len(new)
        if at == len(self.lines) and self.lines and self.eols[-1] == "":
            self.eols[-1] = self.nl
            eols[-1] = ""
        self.lines[at:at] = list(new)
        self.eols[at:at] = eols

    def delete(self, j):
        """刪一行；刪的是沒有換行的最後一行 → 新的最後一行也不帶換行（檔尾樣子不變）。"""
        last_no_eol = j == len(self.lines) - 1 and self.eols[j] == ""
        del self.lines[j]
        del self.eols[j]
        if last_no_eol and self.lines:
            self.eols[-1] = ""


# ---------- 段落 ----------
def headings(lines):
    """[(行號, 層級, 標題)]；``` 或 ~~~（三個以上）圍起來的程式碼區塊裡的不算。"""
    res, fence = [], None   # fence＝開頭那排的 (字元, 長度)
    for i, l in enumerate(lines):
        m = FENCE_RE.match(l)
        if fence is None:
            if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):   # 反引號那種，後面說明不能再有反引號
                fence = (m.group(1)[0], len(m.group(1)))
                continue
        else:
            # 照 CommonMark：同一種字元、至少一樣長、後面只能有空格或 Tab 才算關（U+00A0 這類 Unicode 空白不算）
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1] and FENCE_TAIL_OK.fullmatch(m.group(2)):
                fence = None
            continue
        m = HEADING_RE.match(l)
        if m:
            res.append((i, len(m.group(1)), m.group(2).strip()))
    return res


def section_end(lines, start, level):
    """標題在 start、層級 level 的那段到哪一行之前結束（下一個同層或更高層的標題；沒有就檔尾）。"""
    for i, lv, _ in headings(lines):
        if i > start and lv <= level:
            return i
    return len(lines)


def body_end(lines, start):
    """標題在 start 的那段「自己的內容」到哪一行之前（下一個任何層級的標題）。"""
    for i, _, _ in headings(lines):
        if i > start:
            return i
    return len(lines)


def parent_h2(lines, i):
    """行 i 屬於哪個「## 」段（標題行號），沒有回 None。"""
    best = None
    for hi, lv, _ in headings(lines):
        if hi >= i:
            break
        if lv <= 2:
            best = hi if lv == 2 else None
    return best


def trim_back(lines, start, end):
    """end 往回跳過空行，回傳插入點（最後一行內容的下一行，至少是 start+1）。"""
    j = end
    while j > start + 1 and not lines[j - 1].strip():
        j -= 1
    return j


def append_to(doc, head, text):
    """把 text 加在標題 head 那段自己的內容最後（只在那段裡面視需要補空行）。"""
    lines = doc.lines
    end = body_end(lines, head)
    at = trim_back(lines, head, end)
    ins = [text]
    if at == head + 1:
        ins = ["", text]
    if at < len(lines) and lines[at].strip():
        ins.append("")
    doc.insert(at, ins)


def find_pending(lines):
    """待歸位標題的行號；沒有回 None。兩個以上、或不是 ### 層 → 拿不準，停。"""
    hits = [(i, lv) for i, lv, t in headings(lines) if t == PENDING]
    if not hits:
        return None
    if len(hits) > 1:
        raise Stop(6, "bad\t名片裡有 %d 個「新加的，待歸位」，拿不準要用哪個" % len(hits))
    i, lv = hits[0]
    if lv != 3:
        raise Stop(6, "bad\t「新加的，待歸位」要是 ### 小段，這張是 %s" % ("#" * lv))
    return i


def ensure_pending(doc):
    """回傳待歸位標題的行號；沒有就建：有「## 東西在哪」放在那段最後，沒有就在檔尾開「## 東西在哪」。"""
    lines = doc.lines
    i = find_pending(lines)
    if i is not None:
        return i
    wheres = [hi for hi, lv, t in headings(lines) if lv == 2 and t == "東西在哪"]
    if len(wheres) > 1:
        raise Stop(6, "bad\t名片裡有 %d 個「## 東西在哪」，拿不準要放哪" % len(wheres))
    if wheres:
        end = section_end(lines, wheres[0], 2)
        block = ["### " + PENDING]
        if end > 0 and lines[end - 1].strip():
            block = [""] + block
        if end < len(lines):
            block.append("")
        doc.insert(end, block)
        return end + block.index("### " + PENDING)
    block = ["## 東西在哪", "", "### " + PENDING]
    if lines and lines[-1].strip():
        block = [""] + block
    at = len(lines)
    doc.insert(at, block)
    return at + len(block) - 1


def pending_items(lines):
    i = find_pending(lines)
    if i is None:
        return None, []
    end = body_end(lines, i)
    return i, [(j, lines[j]) for j in range(i + 1, end) if lines[j].strip()]


# ---------- 核對：除了允許變的段，其他段原始位元組不變 ----------
def blocks(doc):
    """[(鑰匙, 位元組)]；一段＝標題那行到下一個任何層級標題前（含換行），開頭沒標題的部分鑰匙是「(開頭)」。"""
    hs = headings(doc.lines)
    cuts = [0] + [i for i, _, _ in hs if i > 0] + [len(doc.lines)]
    seen, res = {}, []
    for a, b in zip(cuts, cuts[1:]):
        if a == b:
            continue
        m = HEADING_RE.match(doc.lines[a]) if any(i == a for i, _, _ in hs) else None
        name = ("#" * len(m.group(1)) + " " + m.group(2).strip()) if m else "(開頭)"
        n = seen.get(name, 0)
        seen[name] = n + 1
        data = "".join(l + e for l, e in zip(doc.lines[a:b], doc.eols[a:b])).encode("utf-8")
        res.append(((name, n), data))
    return res


def tail_ok(data, got, nl):
    """got 是不是 data 只多了「跟內容無關」的段尾：原本有換行 → 最多多一個空行（新段落前的分隔）；
    原本最後一行沒換行（檔尾）→ 補那個換行，最多再多一個空行。其他（多個空行、空白字元、別的換行）都不算。"""
    if got == data:
        return True
    if not got.startswith(data):
        return False
    extra = got[len(data):]
    if data and not data.endswith(b"\n"):
        return extra in (nl, nl + nl)
    return extra == nl


def verify(before, after, allowed):
    """allowed 以外的段：位元組要一字不差、前後順序不變；只容許段尾一個分隔換行（見 tail_ok）。"""
    nl = before.nl.encode("ascii")
    bl, al = blocks(before), blocks(after)
    b, a = dict(bl), dict(al)
    for k, data in bl:
        if k in allowed:
            continue
        if k not in a:
            raise Stop(6, "bad\t核對沒過：「%s」這段不見了，沒有動檔" % k[0])
        if not tail_ok(data, a[k], nl):
            raise Stop(6, "bad\t核對沒過：「%s」這段被動到了，沒有動檔" % k[0])
    for k, _ in al:
        if k not in b and k not in allowed:
            raise Stop(6, "bad\t核對沒過：多出「%s」這段，沒有動檔" % k[0])
    if [k for k, _ in bl if k not in allowed] != [k for k, _ in al if k in b and k not in allowed]:
        raise Stop(6, "bad\t核對沒過：段落的前後順序變了，沒有動檔")


def key_of(doc, i):
    """行 i 那個標題在 blocks() 裡的鑰匙。"""
    m = HEADING_RE.match(doc.lines[i])
    name = "#" * len(m.group(1)) + " " + m.group(2).strip()
    n = sum(1 for j, lv, t in headings(doc.lines) if j < i and "#" * lv + " " + t == name)
    return (name, n)


# ---------- 名片位置、鎖、讀寫 ----------
def find_root(card, root):
    if root:
        return root
    d = os.path.dirname(os.path.abspath(card))
    while True:
        if os.path.isdir(os.path.join(d, "000_Agent")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def check_card(card, root):
    """名片要是 <家>/400_Project 底下的一般檔：本身不是連結、實際位置（含上層資料夾的連結）也在裡面。回傳實際路徑。"""
    if not root:
        raise Stop(2, msg="找不到助理資料夾（往上找不到 000_Agent），用 --root 指定")
    try:
        st = os.lstat(card)
    except OSError:
        raise Stop(2, msg="讀不到名片：%s" % card)
    if stat.S_ISLNK(st.st_mode):
        raise Stop(2, msg="名片是連結，不寫：%s" % card)
    if not stat.S_ISREG(st.st_mode):
        raise Stop(2, msg="名片不是一般檔：%s" % card)
    real = os.path.realpath(card)
    if not inside(real, root):
        raise Stop(2, msg="名片不在助理資料夾的 400_Project 裡，不寫：%s" % card)
    return real


def inside(real, root):
    base = os.path.normcase(os.path.realpath(os.path.join(root, "400_Project")))
    r = os.path.normcase(real)
    try:
        return r != base and os.path.commonpath([r, base]) == base
    except ValueError:   # Windows 不同磁碟
        return False


def lock_base():
    """鎖放主人自己的快取資料夾（別的使用者建不了、換不掉）：Mac ~/Library/Caches、Windows %LOCALAPPDATA%、
    其他 $XDG_CACHE_HOME 或 ~/.cache；底下 buddyos/card-locks。"""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Caches")
    else:
        base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "buddyos", "card-locks")


def _is_link(st):
    """連結，或 Windows 的重新導向點（junction 這類）。"""
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)


def _mine(st):
    return os.name == "nt" or st.st_uid == os.getuid()


def lock_dir():
    """建好、核過的鎖資料夾：不是連結、是資料夾、是自己的、別人不能寫（Mac／Linux 權限 700）。不對就停。"""
    d = lock_base()
    for p in (os.path.dirname(d), d):
        try:
            os.mkdir(p, 0o700)
        except FileExistsError:
            pass
        except FileNotFoundError:
            os.makedirs(p, 0o700, exist_ok=True)   # 好幾支同時第一次寫：別支先建好了不算錯，下面照樣核擁有者和權限
    st = os.lstat(d)
    if _is_link(st) or not stat.S_ISDIR(st.st_mode) or not _mine(st):
        raise Stop(6, "bad\t鎖的資料夾不對（是連結、不是資料夾或不是你的），沒有動檔：%s" % d)
    if os.name != "nt" and stat.S_IMODE(st.st_mode) & 0o077:
        os.chmod(d, 0o700)
        st = os.lstat(d)
        if stat.S_IMODE(st.st_mode) & 0o077:
            raise Stop(6, "bad\t鎖的資料夾別人也能改，沒有動檔：%s" % d)
    return d


class Lock(object):
    """同一張名片一次只一個 card.py 在改：鎖檔放在主人自己的快取資料夾（不在名片旁邊多出檔案、不放共用暫存區）。"""

    def __init__(self, real):
        self.real, self.fd = real, None

    def __enter__(self):
        d = lock_dir()
        name = hashlib.sha256(os.path.normcase(self.real).encode("utf-8")).hexdigest()[:32] + ".lock"
        path = os.path.join(d, name)
        try:
            st = os.lstat(path)
            if _is_link(st) or not stat.S_ISREG(st.st_mode):
                raise Stop(6, "bad\t鎖檔不對（是連結或不是一般檔），沒有動檔：%s" % path)
        except FileNotFoundError:
            pass
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        self.fd = os.open(path, flags, 0o600)
        st = os.fstat(self.fd)
        if not stat.S_ISREG(st.st_mode) or not _mine(st) or (os.name != "nt" and st.st_nlink != 1):
            os.close(self.fd)
            self.fd = None
            raise Stop(6, "bad\t鎖檔不對（不是你的一般檔），沒有動檔：%s" % path)
        deadline = time.time() + LOCK_WAIT
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(self.fd, 0, 0)
                    msvcrt.locking(self.fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.time() > deadline:
                    os.close(self.fd)
                    self.fd = None
                    raise Stop(6, "bad\t名片正在被別的程式改，等了 %g 秒還沒好，沒有動檔" % LOCK_WAIT)
                time.sleep(0.05)

    def __exit__(self, *exc):
        if self.fd is not None:
            try:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(self.fd, 0, 0)
                    msvcrt.locking(self.fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.fd, fcntl.LOCK_UN)
            finally:
                os.close(self.fd)
        return False


def read_card(real):
    """不跟隨連結地讀；回傳 (Doc, 版本)。版本＝(裝置, inode, 內容雜湊, 權限)。"""
    fd = os.open(real, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise Stop(2, msg="名片不是一般檔：%s" % real)
        chunks = []
        while True:
            b = os.read(fd, 1 << 16)
            if not b:
                break
            chunks.append(b)
    finally:
        os.close(fd)
    raw = b"".join(chunks)
    return Doc(raw), (st.st_dev, st.st_ino, hashlib.sha256(raw).hexdigest(), stat.S_IMODE(st.st_mode))


def save(real, doc, ver):
    """寫到同資料夾的唯一暫存檔（排他建立），換上去前再核名片沒被換掉、內容沒被改。"""
    data = doc.bytes()
    if os.path.realpath(real) != real:
        raise Stop(6, "bad\t寫的時候名片的位置被換了（上層變成連結），沒有動檔")
    fd, tmp = tempfile.mkstemp(prefix=".card-", suffix=".tmp", dir=os.path.dirname(real))
    try:
        try:
            os.write(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            os.chmod(tmp, ver[3])
        except OSError:
            pass
        _, now = read_card_checked(real)
        if now[:3] != ver[:3]:
            raise Stop(6, "bad\t寫的時候名片被別人改了，沒有動檔，重跑一次")
        os.replace(tmp, real)
        tmp = None
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


def read_card_checked(real):
    st = os.lstat(real)
    if stat.S_ISLNK(st.st_mode):
        raise Stop(6, "bad\t寫的時候名片被換成連結，沒有動檔")
    return read_card(real)


# ---------- 欄位檢查 ----------
def bad_chars(s, allow_newline=False):
    for ch in s:
        if allow_newline and ch == "\n":
            continue
        if unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp"):
            return True
    return False


def has_pii(*texts):
    return any(r.search(t or "") for t in texts for r in PII_RES)


# ---------- 路徑、查重複 ----------
def norm(p):
    """比對用的寫法：引號拿掉、反斜線換 /、盤符小寫、結尾 / 拿掉、網址不分大小寫的部分小寫。"""
    p = p.strip().strip("`\"'")
    p = re.sub(r"\\\\", "/", p).replace("\\", "/")
    m = re.match(r"^([A-Za-z]):(/.*)?$", p)
    if m:
        p = "/" + m.group(1).lower() + (m.group(2) or "")
    m = re.match(r"^(https?://)([^/]+)(.*)$", p, re.I)
    if m:
        p = m.group(1).lower() + m.group(2).lower() + m.group(3)
    while len(p) > 1 and p.endswith("/"):
        p = p[:-1]
    return p


def is_abs(p):
    return os.path.isabs(p) or bool(re.match(r"^[A-Za-z]:[\\/]", p))


def loc_keys(p, card, root):
    """一個位置的比對鑰匙：網址照 norm；路徑換成實際位置（相對的照「<家> → 名片那層」找存在的那個，都不在就兩個都算）。"""
    p = p.strip().strip("`\"'")
    if not p:
        return set()
    if re.match(r"^https?://", p, re.I):
        return {"u:" + norm(p)}
    raw = os.path.expanduser(p)
    keys = {"r:" + norm(p)}
    if is_abs(raw):
        cands = [raw]
    else:
        bases = ([root] if root else []) + [os.path.dirname(card)]
        full = [os.path.join(b, raw) for b in bases]
        hit = [c for c in full if os.path.exists(c)]
        cands = hit[:1] or full
    for c in cands:
        if re.match(r"^[A-Za-z]:[\\/]", c) and os.name != "nt":
            keys.add("a:" + norm(c))
        else:
            keys.add("a:" + norm(os.path.normcase(os.path.realpath(c))))
    return keys


FIELD_SPLIT_RE = re.compile(r"[；;]")
CHUNK_SPLIT_RE = re.compile(r"[\s：；，,<>\[\]`「」]+")   # 不在括號切：docs/a(b).md 是一個路徑，不拆出 docs/a
OPEN_B, CLOSE_B = "（(", "）)"


def _strip_outer(t):
    """拿掉沒配對的外側括號（「（見 docs/a.md）」被空白切開後的「docs/a.md）」）。"""
    while t and t[0] in OPEN_B and sum(t.count(c) for c in OPEN_B) > sum(t.count(c) for c in CLOSE_B):
        t = t[1:]
    while t and t[-1] in CLOSE_B and sum(t.count(c) for c in CLOSE_B) > sum(t.count(c) for c in OPEN_B):
        t = t[:-1]
    return t


def _chunk_locations(chunk, loose):
    """空白切開的一段：整段（外側沒配對的括號拿掉、整段包在一對括號裡就拿裡面）、拿掉結尾全形附註後的前段一定算；
    loose（查重用）另外補全形括號裡的字（週報（docs/a.md）每週 → docs/a.md）。
    括號切在詞中間拆出的片段（docs/a(b).md 的 docs/a、b）兩種都不算。"""
    t = _strip_outer(chunk.strip())
    res = set()
    m = re.fullmatch(r"（([^（）()]*)）|\(([^()]*)\)", t)
    if m:
        t = (m.group(1) if m.group(1) is not None else m.group(2)).strip()
    if t:
        res.add(t)
    m = re.fullmatch(r"([^（）()]*)((?:（[^（）()]*）)+)", t)
    if m:   # 結尾的全形附註（…/q（12/17））拿掉：附註一路到這段結尾，前面那段是完整的
        res.add(m.group(1).strip())
        if loose:
            res.update(x.strip() for x in re.findall(r"（([^（）()]*)）", m.group(2)))
    if loose:
        res.update(x.strip() for x in re.findall(r"（([^（）()]*)）", t))   # 夾在中間、整對全形括號裡的：週報（docs/a.md）每週
    return {x for x in res if x}


def line_locations(line, loose=True):
    """名片一行裡可能是位置的字串：網址、反引號裡的、「：」後面整個欄位（含空白）、各個「；」分段、空白切開的片段。
    loose=True（查重）多收一些候選；loose=False（--text 驗完整位置）只收完整欄位和整段，括號拆出的片段都不算。"""
    s = line.strip()
    if s.startswith("- "):
        s = s[2:]
    cands = set(URL_FIND_RE.findall(s))
    cands.update(re.findall(r"`([^`]+)`", s))
    m = re.search(r"[：:]\s*(.+)$", s)
    fields = [m.group(1)] if m else [s]
    segs = set()
    for f in fields:
        for seg in FIELD_SPLIT_RE.split(f):
            seg = re.sub(r"^\s*線上版\s*", "", seg).strip()
            if seg:
                segs.add(seg)   # 完整欄位（路徑裡的括號 docs/a(b).md 不截）
            # 後面的附註（「」「 (舊版)」）另外拆掉再當一個候選
            short = seg
            while True:
                t = re.sub(r"(?:\s*（[^（）]*）|\s+\([^()]*\))\s*$", "", short)
                if t == short:
                    break
                short = t
            if loose:   # 附註後面還有字（docs/a.md （舊版） 補充）：只在「空白＋括號」切，詞中間的括號不切
                short = re.split(r"\s+[（(]", short)[0]
            short = short.strip()
            if short and short != seg:
                segs.add(short)
    cands |= segs
    # 空白切開的片段只補「整段欄位裡沒有空白」的情況（一句話裡夾路徑）；含空白的路徑不拆成片段，免得前半段被當成重複
    spaced = [g for g in segs if " " in g]
    for chunk in CHUNK_SPLIT_RE.split(s):
        for t in _chunk_locations(chunk, loose):
            if not any(t in g.split(" ") for g in spaced):
                cands.add(t)
    return cands


def is_dup(doc, card, root, wanted):
    want = set()
    for w in wanted:
        if w:
            want |= loc_keys(w, card, root)
    heads = {i for i, _, _ in headings(doc.lines)}
    for i, l in enumerate(doc.lines):
        if i in heads or not l.strip():
            continue
        for c in line_locations(l):
            if loc_keys(c, card, root) & want:
                return True
    return False


def exists(p, card, root):
    p = os.path.expanduser(p.strip().strip("`\"'"))
    if is_abs(p):
        return os.path.exists(p)
    cands = ([os.path.join(root, p)] if root else []) + [os.path.join(os.path.dirname(card), p)]
    return any(os.path.exists(c) for c in cands)


# ---------- 規則檔 ----------
def resolve_pointer(target, card, root):
    target = os.path.expanduser(target.strip())
    if is_abs(target):
        return target
    for base in ([root] if root else []) + [os.path.dirname(os.path.abspath(card))]:
        c = os.path.join(base, target)
        if os.path.isfile(c):
            return c
    return os.path.join(os.path.dirname(os.path.abspath(card)), target)


def load_text(path):
    with open(path, "rb") as f:
        return Doc(f.read())


def usable(p):
    try:
        if not (os.path.isfile(p) and os.access(p, os.R_OK)):
            return False
        return bool(rule_groups(p))
    except (OSError, UnicodeDecodeError):
        return False


def find_rules(card, root, doc=None):
    """三層：專案（寫法見 → 同一層）→ 主人個人預設（profile）→ 基本約定。"""
    notes = []
    lines = (doc or load_text(card)).lines
    cands = []
    for l in lines[:POINTER_SCAN_LINES]:
        m = POINTER_RE.match(l)
        if m:
            cands.append((resolve_pointer(m.group(1), card, root), "pointer"))
            break
    cands.append((os.path.join(os.path.dirname(os.path.abspath(card)), RULES_NAME), "same-dir"))
    if root:
        cands.append((os.path.join(root, "000_Agent", "profile", RULES_NAME), "profile"))
    for p, src in cands:
        if src != "pointer" and not os.path.exists(p):
            continue
        if usable(p):
            return notes, (p, src)
        if not os.path.isfile(p) or not os.access(p, os.R_OK):
            notes.append(("unreadable", p))
        else:
            notes.append(("broken", p))
    return notes, None


def ok_group(t):
    return bool(t) and t not in RESERVED and not bad_chars(t) and not re.search(r"[#`]", t) and not has_pii(t)


def rule_groups(path):
    """規則檔「## 分組」底下的「### 標題」；系統段名、怪字元的不算；其他字一律不看。"""
    try:
        lines = load_text(path).lines
    except (OSError, UnicodeDecodeError):
        return []
    hs = headings(lines)
    start = next((i for i, lv, t in hs if lv == 2 and t == "分組"), None)
    if start is None:
        return []
    end = section_end(lines, start, 2)
    return [t for i, lv, t in hs if start < i < end and lv == 3 and ok_group(t)]


# ---------- 指令 ----------
def cmd_rules(a, real, root):
    notes, used = find_rules(real, root)
    for kind, p in notes:
        out("%s\t%s" % (kind, p))
    if not used:
        out("rules\tnone")
        return 1
    out("rules\t%s\t%s" % used)
    if a.groups:
        for g in rule_groups(used[0]):
            out("group\t" + g)
    return 0


def check_field(name, v):
    if v is None:
        return
    if bad_chars(v):
        raise Stop(2, msg="%s 不能有換行或控制字元" % name)
    if not v.strip():
        raise Stop(2, msg="%s 是空的" % name)


def cmd_add(a, real, root):
    if not a.path and not a.url:
        raise Stop(2, msg="要給 --path 或 --url")
    for n, v in (("--name", a.name), ("--path", a.path), ("--url", a.url), ("--online", a.online), ("--text", a.text)):
        check_field(n, v)
    for n, v in (("--url", a.url), ("--online", a.online)):
        if v is not None and not URL_RE.match(v.strip()):
            raise Stop(2, msg="%s 要是 http(s):// 開頭、中間沒有空白的網址" % n)
    if has_pii(a.name, a.path, a.url, a.online, a.text):
        out("pii")
        return 3
    main = (a.path or a.url).strip()
    if a.text:
        line = a.text.strip()
        if a.name.strip() not in line:
            raise Stop(2, msg="--text 裡要有 --name 那個名稱")
        locs = {norm(c) for c in line_locations(line, loose=False)}   # 完整位置：括號拆出的片段不算
        for n, v in (("--path／--url", main), ("--online", a.online)):
            if v and norm(v.strip()) not in locs:
                raise Stop(2, msg="--text 裡要有完整的 %s（單獨一個欄位，不能只是某一段字）" % n)
        if not line.startswith("- "):
            line = "- " + line
    elif a.path:
        line = "- %s：%s" % (a.name.strip(), a.path.strip())
        if a.online:
            line += "；線上版 %s" % a.online.strip()
    else:
        line = "- %s：%s" % (a.name.strip(), a.url.strip())
    if HEADING_RE.match(line[2:]) or FENCE_LIKE_RE.match(line[2:]):
        raise Stop(2, msg="這一行不能是標題或 ```")
    with Lock(real):
        doc, ver = read_card(real)
        if is_dup(doc, real, root, (a.path, a.url, a.online)):
            out("dup")
            return 0
        if a.path and not exists(a.path, real, root):
            out("missing")
            return 4
        before = doc.copy()
        had = find_pending(doc.lines)
        p = ensure_pending(doc)
        append_to(doc, p, line)
        allowed = {key_of(doc, p)}
        if had is None and not [1 for _, lv, t in headings(before.lines) if lv == 2 and t == "東西在哪"]:
            allowed.add(key_of(doc, next(hi for hi, lv, t in headings(doc.lines) if lv == 2 and t == "東西在哪")))
        verify(before, doc, allowed)
        save(real, doc, ver)
    out("added")
    return 0


def cmd_pending(a, real, root):
    doc, _ = read_card(real)
    _, items = pending_items(doc.lines)
    for j, l in items:
        out("%d\t%s" % (j + 1, l))
    out("count\t%d" % len(items))
    return 0 if items else 1


def unplaced(why):
    return Stop(5, "unplaced\t" + why)


def cmd_place(a, real, root):
    want = a.to.strip().lstrip("#").strip()
    if bad_chars(a.to) or bad_chars(a.line):
        raise Stop(2, msg="--to、--line 不能有換行或控制字元")
    if has_pii(want):   # 組名有個資：之後任何訊息都不回印組名、不寫檔
        out("pii")
        return 3
    if want == PENDING:
        raise unplaced("不能搬回待歸位")
    if want in RESERVED:
        raise unplaced("「%s」是名片的系統段，不能當組" % want)
    with Lock(real):
        doc, ver = read_card(real)
        lines = doc.lines
        p, items = pending_items(lines)
        if p is None:
            raise unplaced("沒有「待歸位」這段")
        frag = a.line.strip()
        hits = [(j, l) for j, l in items if l.strip() == frag] or [(j, l) for j, l in items if frag in l]
        if len(hits) != 1:
            raise unplaced("待歸位裡對到 %d 行（要剛好 1 行）" % len(hits))
        j, text = hits[0]
        if has_pii(text):   # 舊的待歸位行可能是個資檢查之前寫的：不搬、不動檔、不印內容
            out("pii")
            return 3
        _, used = find_rules(real, root, doc)
        groups = rule_groups(used[0]) if used else []
        par = parent_h2(lines, p)
        par_end = section_end(lines, par, 2) if par is not None else None
        same = [(i, lv) for i, lv, t in headings(lines) if t == want]
        ok = [(i, lv) for i, lv in same
              if (lv == 3 and par is not None and par < i < par_end) or (lv == 2 and want in groups)]
        if len(same) > len(ok):
            raise unplaced("名片裡「%s」這個標題不在可以放的地方（要在待歸位同一段的 ###，或寫法規則分組裡的 ##）" % want)
        before = doc.copy()
        created = False
        if not ok and a.create:
            if want not in groups:
                raise unplaced("「%s」不是寫法規則「## 分組」裡的組，不自己開" % want)
            doc.insert(p, ["### " + want, ""])
            created = True
            p, items = pending_items(doc.lines)
            j = next(k for k, l in items if l == text)
            ok = [(p - 2, 3)]
        if len(ok) != 1:
            raise unplaced("名片裡「%s」這個標題有 %d 個（要剛好 1 個）" % (want, len(ok)))
        ti, _ = ok[0]
        doc.delete(j)
        if ti > j:
            ti -= 1
        append_to(doc, ti, text)
        want_lines = [l for l in before.lines if l.strip()] + (["### " + want] if created else [])
        if sorted(want_lines) != sorted(l for l in doc.lines if l.strip()):
            raise unplaced("核對沒過，沒有動檔")
        allowed = {key_of(before, find_pending(before.lines)), key_of(doc, ti)}
        verify(before, doc, allowed)
        save(real, doc, ver)
    out("placed\t%s" % want)
    return 0


def check_block_text(t):
    if bad_chars(t, allow_newline=True):
        raise Stop(2, msg="--text 不能有控制字元（換行可以）")
    for l in t.split("\n"):
        m = HEADING_RE.match(l)
        if (m and len(m.group(1)) <= 2) or FENCE_LIKE_RE.match(l):
            raise Stop(2, msg="--text 裡不能有「# 」「## 」標題行或 ``` 行：%s" % l.strip())


def cmd_status(a, real, root):
    text = a.text.replace("\r\n", "\n")
    check_block_text(text)
    if has_pii(text):
        out("pii")
        return 3
    new = text.split("\n")
    with Lock(real):
        doc, ver = read_card(real)
        before = doc.copy()
        lines = doc.lines
        hs = headings(lines)
        sts = [i for i, lv, t in hs if lv == 2 and t == "狀態"]
        if len(sts) > 1:
            raise Stop(6, "bad\t名片裡有 %d 個「## 狀態」，拿不準要換哪個" % len(sts))
        if sts:
            st = sts[0]
            end = section_end(lines, st, 2)
            if body_end(lines, st) != end:
                raise Stop(6, "bad\t「## 狀態」底下有 ### 小段，整段換掉會蓋到它們，沒有動檔")
            at_end = end == len(lines)
            tail = [] if at_end else [""]
            lead = [""] if st + 1 < end and not lines[st + 1].strip() else []
            no_final_eol = at_end and doc.eols[-1] == ""
            del doc.lines[st + 1:end]
            del doc.eols[st + 1:end]
            doc.insert(st + 1, lead + new + tail)
            if no_final_eol:
                doc.eols[-1] = ""
            allowed = {key_of(before, st)}
        else:
            goals = [i for i, lv, t in hs if lv == 2 and t == "目標"]
            if len(goals) > 1:
                raise Stop(6, "bad\t名片裡有 %d 個「## 目標」，拿不準狀態要放哪" % len(goals))
            # 目標那段後面；沒有目標就在第一個標題自己的內容後面（不插進它的內容中間）
            at = section_end(lines, goals[0], 2) if goals else (body_end(lines, hs[0][0]) if hs else 0)
            block = ["## 狀態"] + new + ([""] if at < len(lines) else [])
            if at > 0 and lines[at - 1].strip():
                block = [""] + block
            doc.insert(at, block)
            allowed = {key_of(doc, at + block.index("## 狀態"))}
        verify(before, doc, allowed)
        save(real, doc, ver)
    out("status")
    return 0


def cmd_note(a, real, root):
    sec = a.section.strip().lstrip("#").strip()
    check_field("--section", sec)
    check_field("--text", a.text)
    if sec in NOTE_FORBIDDEN or (not ok_group(sec) and sec not in ("分工", "誰負責什麼", "下一步")):
        raise Stop(2, msg="「%s」不能用 note 寫（東西在哪用 add、狀態用 status）" % sec)
    line = a.text.strip()
    if not line.startswith("- "):
        line = "- " + line
    if HEADING_RE.match(line[2:]) or FENCE_LIKE_RE.match(line[2:]):
        raise Stop(2, msg="這一行不能是標題或 ```")
    if has_pii(sec, line):
        out("pii")
        return 3
    with Lock(real):
        doc, ver = read_card(real)
        before = doc.copy()
        lines = doc.lines
        hs = headings(lines)
        secs = [i for i, lv, t in hs if lv == 2 and t == sec]
        if len(secs) > 1:
            raise Stop(6, "bad\t名片裡有 %d 個「## %s」，拿不準要加在哪" % (len(secs), sec))
        if secs:
            s = secs[0]
            if any(l.strip() == line.strip() for l in lines[s + 1:section_end(lines, s, 2)]):
                out("dup")
                return 0
            append_to(doc, s, line)
            allowed = {key_of(doc, s)}
        else:
            wh = [i for i, lv, t in hs if lv == 2 and t == "東西在哪"]
            at = wh[0] if len(wh) == 1 else len(lines)
            block = ["## " + sec, "", line] + ([""] if at < len(lines) else [])
            if at > 0 and lines[at - 1].strip():
                block = [""] + block
            doc.insert(at, block)
            allowed = {key_of(doc, at + block.index("## " + sec))}
        verify(before, doc, allowed)
        save(real, doc, ver)
    out("noted")
    return 0


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    p = argparse.ArgumentParser(description="寫專案名片（Mac、Windows 同一套）")
    sub = p.add_subparsers(dest="cmd")
    sub.required = True

    s = sub.add_parser("rules")
    s.add_argument("card")
    s.add_argument("--root")
    s.add_argument("--groups", action="store_true")
    s.set_defaults(func=cmd_rules)

    s = sub.add_parser("add")
    s.add_argument("card")
    s.add_argument("--name", required=True)
    s.add_argument("--path")
    s.add_argument("--url")
    s.add_argument("--online")
    s.add_argument("--text")
    s.add_argument("--root")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("pending")
    s.add_argument("card")
    s.add_argument("--root")
    s.set_defaults(func=cmd_pending)

    s = sub.add_parser("place")
    s.add_argument("card")
    s.add_argument("--line", required=True)
    s.add_argument("--to", required=True)
    s.add_argument("--create", action="store_true")
    s.add_argument("--root")
    s.set_defaults(func=cmd_place)

    s = sub.add_parser("status")
    s.add_argument("card")
    s.add_argument("--text", required=True)
    s.add_argument("--root")
    s.set_defaults(func=cmd_status)

    s = sub.add_parser("note")
    s.add_argument("card")
    s.add_argument("--section", required=True)
    s.add_argument("--text", required=True)
    s.add_argument("--root")
    s.set_defaults(func=cmd_note)

    a = p.parse_args(argv)
    try:
        root = find_root(a.card, a.root)
        real = check_card(a.card, root)
        return a.func(a, real, root)
    except Stop as e:
        if e.line:
            out(e.line)
        if e.msg:
            err(e.msg)
        return e.code
    except (OSError, UnicodeDecodeError) as e:
        err("讀寫名片失敗：%s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
