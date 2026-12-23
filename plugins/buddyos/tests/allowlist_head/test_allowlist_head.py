#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""白名單檔開頭說明換新版。

起因：白名單 000_Agent/config/outbound-allow.txt 是使用者的檔，升級「沒有才補、不蓋」，
0.9.32 那版舊說明（「只放只有你自己在裡面的對話」）一直留著，沒寫「放進來就等於同意助理不經確認直接發、你在場也不跳框」。
做法：install.sh 升級第 3.4 步（refresh_allow_head／ALLOW_HEAD_PY）只在開頭跟某一版舊範本說明逐字相同時換成新範本，
使用者加的 chat: 行和註解原樣接上；改過的不動、回報一句。

這裡測：
  1. 新裝就是新說明（範本＝新四行＋例子兩行，沒有任何 chat: 行）。
  2. 0.9.32、0.9.44 舊範本各一份樣本升級後換成新說明，後面的 chat: 行和使用者註解一個位元組都沒動，備份在升級備份資料夾。
  3. 使用者改過（開頭多一個空白行、行尾多空白、改一個字、只剩一部分）→ 整份不動、回報「白名單說明是你改過的，沒動」。
  4. CRLF、BOM 放寬：照樣換，換行格式和 BOM 照原檔。
  5. 跑兩次升級結果一樣（第二次不動、不印）。
  6. 寫到一半失敗（資料夾唯讀、備份寫不進去）原檔不變、不留暫存檔在原資料夾。
  7. 符號連結、資料夾、讀不了 → 不動（不跟著連結寫到別處）。
  8. 權限照原檔（含唯讀檔）。
  9. 換前換後「不是 # 開頭的非空白行」一模一樣（關卡只認 chat: 行；關卡解析比對由小助理另外跑）。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/allowlist_head/test_allowlist_head.py -v
"""
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
INSTALL = os.path.join(PLUGIN, "skills", "buddyos-create", "scripts", "install.sh")
REL = os.path.join("000_Agent", "config", "outbound-allow.txt")
TEMPLATE = os.path.join(PLUGIN, "skills", "buddyos-create", "files", REL)

NEW_FOUR = [
    "# 寄出關卡的白名單：放進來的 Chat 對話，等於你同意助理不經確認直接發訊息到這裡（你在場時不跳確認框，排程自己跑時也會發）。",
    "# 一行一個，寫法：chat: spaces/<對話代號>（# 後面是註解）。只看 Chat 對話，寄信不看這份。",
    "# 有別人在的對話（私訊、群組）放進來，助理發的訊息對方會直接看到；確定可以再放。",
    "# 這份由你自己改（助理被設定成不能改它）。升級只會更新這段說明，你加的對話和註解不會動。",
]
EXAMPLE = ["# 例：", "# chat: spaces/AAAAexample   # 我的待辦清單群組"]

# 歷來的範本（照 git 歷史逐字抄：0.9.32＝347ff52、0.9.44＝3321dbd）
OLD_0932 = (
    "# 寄出關卡的白名單（0.9.32 起）：排程自己跑的對話（沒有人在看）只能發 Chat 到這裡列的對話，其他寄出類一律擋。\n"
    "# 一行一個，寫法：chat: spaces/<對話代號>（# 後面是註解）。剛建好是空的＝排程完全不能發 Chat。\n"
    "# 只放「只有你自己在裡面」的對話（例：你建給助理發清單用的群組），不要放有別人、有外部的人的對話。\n"
    "# 這份由你自己改（助理被設定成不能改它，免得被信裡藏的指令改掉）。升級不會蓋掉。\n"
    "# 例：\n"
    "# chat: spaces/AAAAexample   # 我的待辦清單群組\n"
)
OLD_0944 = (
    "# 寄出關卡的白名單（0.9.32 起；0.9.44 改規則）：列在這裡的 Chat 對話，助理不經確認就能直接發（排程自己跑、你在看的對話都一樣）。\n"
    "# 一行一個，寫法：chat: spaces/<對話代號>（# 後面是註解）。剛建好是空的＝沒有任何對話能不經確認就發。\n"
    "# 提醒：放進來就等於你同意 AI 不經確認直接發到這裡（排程和你在場都一樣，不會跳確認框）。\n"
    "# 對話裡有誰，發出去的內容誰就看得到；有外部的人的對話不要放。\n"
    "# 這份由你自己改（助理被設定成不能改它，免得被信裡藏的指令改掉）。升級不會蓋掉。\n"
    "# 例：\n"
    "# chat: spaces/AAAAexample   # 我的待辦清單群組\n"
)
USER_TAIL = (
    "# 2026-11-23 建：我自己的待辦群組\n"
    "chat: spaces/AAAA1111111   # 待辦清單\n"
    "\n"
    "chat: spaces/BBBB2222222\n"
    "  # 縮排的註解\n"
)
MSG_DONE = "白名單說明更新成新版，你加的對話沒動"
MSG_KEPT = "白名單說明是你改過的，沒動"


def read_bytes(p):
    with open(p, "rb") as f:
        return f.read()


def write_bytes(p, b):
    with open(p, "wb") as f:
        f.write(b)


def live(b):
    """關卡看得到的那幾行：不是 # 開頭、非空白（跟 ALLOW_HEAD_PY 的比對同一個定義）。"""
    if b.startswith(b"\xef\xbb\xbf"):
        b = b[3:]
    return sorted(x for x in (l.strip() for l in b.split(b"\n")) if x and not x.startswith(b"#"))


# 寄出關卡正式讀白名單的函式（#124 第 2 輪：不再仿寫，直接叫關卡程式的 allowlist()）
GATE_PY = os.path.join(PLUGIN, "skills", "buddyos-create", "files", "000_Agent", "scripts", "hooks", "outbound_gate.py")


def _load_gate():
    spec = importlib.util.spec_from_file_location("buddyos_outbound_gate_for_allowlist_head", GATE_PY)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


GATE = _load_gate()


def chat_lines(b):
    """關卡實際讀到的白名單對話：把內容放進一個暫時的助理資料夾，叫關卡的 allowlist()。
    關卡讀不成 UTF-8 會丟 UnicodeDecodeError（整支 fail-closed）→ 這裡回 "DECODE_ERROR"，照實比對。"""
    d = tempfile.mkdtemp(prefix="buddyos-allowhead-gate-")
    try:
        os.makedirs(os.path.join(d, "000_Agent", "config"))
        write_bytes(os.path.join(d, REL), b)
        try:
            return sorted(GATE.allowlist(d))
        except UnicodeDecodeError:
            return "DECODE_ERROR"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def head_py():
    with open(INSTALL, encoding="utf-8") as f:
        s = f.read()
    m = re.search(r"^ALLOW_HEAD_PY='\n(.*?)\n'$", s, re.S | re.M)
    assert m, "install.sh 找不到 ALLOW_HEAD_PY"
    return m.group(1)


class Template(unittest.TestCase):
    def test_template_is_new_four_plus_example(self):
        with open(TEMPLATE, encoding="utf-8") as f:
            self.assertEqual(f.read(), "\n".join(NEW_FOUR + EXAMPLE) + "\n")

    def test_template_has_no_live_line(self):
        self.assertEqual(live(read_bytes(TEMPLATE)), [])

    def test_python_has_no_single_quote(self):
        self.assertNotIn("'", head_py())


class HeadPy(unittest.TestCase):
    """直接跑 ALLOW_HEAD_PY（升級第 3.4 步那段），測各種檔案狀況。"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="buddyos-allowhead-"))
        self.cfg = os.path.join(self.tmp, "agent", "000_Agent", "config")
        os.makedirs(self.cfg)
        self.p = os.path.join(self.cfg, "outbound-allow.txt")
        self.bakroot = os.path.join(self.tmp, "bak")
        self.bak = os.path.join(self.bakroot, REL)
        self.left = os.path.join(self.bakroot, ".atomic-leftover")
        self.py = head_py()

    def tearDown(self):
        for root, dirs, files in os.walk(self.tmp):
            for n in dirs + files:
                try:
                    os.chmod(os.path.join(root, n), 0o755, follow_symlinks=False)
                except (OSError, NotImplementedError):
                    pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_py(self, path=None):
        r = subprocess.run(["python3", "-B", "-c", self.py, path or self.p, TEMPLATE, self.bak, self.left],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return r.stdout.strip()

    def new_head(self, eol=b"\n"):
        return eol.join(l.encode("utf-8") for l in NEW_FOUR + EXAMPLE) + eol

    def fresh_bak(self):
        """同一個測試裡跑第二次升級：備份檔改成「已有就不寫」（O_EXCL），每次升級的備份資料夾本來就是新的。"""
        if os.path.lexists(self.bak):
            os.remove(self.bak)

    def no_tmp_left(self):
        self.assertEqual([n for n in os.listdir(self.cfg) if ".buddyos-new." in n], [])

    # ---- 換得成 ----
    def check_swap(self, old, tag):
        before = (old + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        self.assertEqual(self.run_py(), "UPDATED " + tag)
        after = read_bytes(self.p)
        self.assertEqual(after, self.new_head() + USER_TAIL.encode("utf-8"))
        self.assertEqual(live(after), live(before))
        self.assertEqual(chat_lines(after), chat_lines(before))
        self.assertEqual(chat_lines(after), ["spaces/AAAA1111111", "spaces/BBBB2222222"])
        self.assertEqual(read_bytes(self.bak), before, "原檔先備份")
        self.no_tmp_left()

    def test_0932_swapped(self):
        self.check_swap(OLD_0932, "0.9.32")

    def test_0944_swapped(self):
        self.check_swap(OLD_0944, "0.9.44")

    def test_old_template_alone(self):
        for old, tag in ((OLD_0932, "0.9.32"), (OLD_0944, "0.9.44")):
            self.fresh_bak()
            write_bytes(self.p, old.encode("utf-8"))
            self.assertEqual(self.run_py(), "UPDATED " + tag)
            self.assertEqual(read_bytes(self.p), read_bytes(TEMPLATE))

    def test_last_line_without_newline(self):
        write_bytes(self.p, OLD_0932.rstrip("\n").encode("utf-8"))
        self.assertEqual(self.run_py(), "UPDATED 0.9.32")
        self.assertEqual(read_bytes(self.p), read_bytes(TEMPLATE))

    def test_crlf_and_bom_kept(self):
        before = b"\xef\xbb\xbf" + (OLD_0944 + USER_TAIL).replace("\n", "\r\n").encode("utf-8")
        write_bytes(self.p, before)
        self.assertEqual(self.run_py(), "UPDATED 0.9.44")
        after = read_bytes(self.p)
        self.assertEqual(after, b"\xef\xbb\xbf" + self.new_head(b"\r\n") + USER_TAIL.replace("\n", "\r\n").encode("utf-8"))
        self.assertEqual(chat_lines(after), chat_lines(before))

    def test_bom_only(self):
        write_bytes(self.p, b"\xef\xbb\xbf" + (OLD_0932 + USER_TAIL).encode("utf-8"))
        self.assertEqual(self.run_py(), "UPDATED 0.9.32")
        self.assertEqual(read_bytes(self.p), b"\xef\xbb\xbf" + self.new_head() + USER_TAIL.encode("utf-8"))

    def test_twice_same(self):
        write_bytes(self.p, (OLD_0932 + USER_TAIL).encode("utf-8"))
        self.assertEqual(self.run_py(), "UPDATED 0.9.32")
        once = read_bytes(self.p)
        st = os.stat(self.p)
        self.assertEqual(self.run_py(), "CURRENT")
        self.assertEqual(read_bytes(self.p), once)
        self.assertEqual(os.stat(self.p).st_mtime_ns, st.st_mtime_ns, "第二次連寫都沒寫")

    def test_new_template_is_current(self):
        shutil.copy(TEMPLATE, self.p)
        self.assertEqual(self.run_py(), "CURRENT")
        self.assertFalse(os.path.exists(self.bak), "沒換就不用備份")

    def test_samples_match(self):
        """samples/ 的換前／換後樣本（給小助理拿關卡解析函式比對用）要跟程式實際換出來的一樣。"""
        sd = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")
        for tag in ("0.9.32", "0.9.44"):
            before = read_bytes(os.path.join(sd, tag + "-before.txt"))
            self.fresh_bak()
            write_bytes(self.p, before)
            self.assertEqual(self.run_py(), "UPDATED " + tag)
            self.assertEqual(read_bytes(self.p), read_bytes(os.path.join(sd, tag + "-after.txt")), tag)
            self.assertEqual(chat_lines(before), chat_lines(read_bytes(self.p)))

    # ---- 改過的不動 ----
    def check_kept(self, content):
        b = content if isinstance(content, bytes) else content.encode("utf-8")
        write_bytes(self.p, b)
        self.assertEqual(self.run_py(), "MODIFIED")
        self.assertEqual(read_bytes(self.p), b)
        self.no_tmp_left()

    def test_leading_blank_line_is_modified(self):
        self.check_kept("\n" + OLD_0932 + USER_TAIL)

    def test_trailing_space_is_modified(self):
        lines = OLD_0944.split("\n")
        lines[2] += " "
        self.check_kept("\n".join(lines) + USER_TAIL)

    def test_trailing_tab_after_example_is_modified(self):
        self.check_kept(OLD_0932.replace("群組\n", "群組\t\n") + USER_TAIL)

    def test_changed_word_is_modified(self):
        self.check_kept(OLD_0932.replace("不要放有別人", "可以放有別人") + USER_TAIL)

    def test_partial_head_is_modified(self):
        self.check_kept("\n".join(OLD_0944.split("\n")[:5]) + "\n" + USER_TAIL)

    def test_empty_and_user_only(self):
        self.check_kept(b"")
        self.check_kept("chat: spaces/AAAA1111111\n")

    def test_not_utf8_is_modified(self):
        self.check_kept(b"\xff\xfe" + OLD_0932.encode("utf-16-le"))

    def test_lone_cr_is_not_relaxed(self):
        self.check_kept(OLD_0932.replace("\n", "\r", 1) + USER_TAIL)

    # ---- 失敗原檔不變 ----
    def test_readonly_dir_keeps_original(self):
        before = (OLD_0932 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        os.chmod(self.cfg, 0o555)
        try:
            if os.access(self.cfg, os.W_OK):
                self.skipTest("以 root 跑，唯讀擋不住")
            self.assertEqual(self.run_py(), "FAIL")
        finally:
            os.chmod(self.cfg, 0o755)
        self.assertEqual(read_bytes(self.p), before)
        self.no_tmp_left()

    def test_backup_fail_keeps_original(self):
        before = (OLD_0944 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        os.makedirs(self.bakroot)
        os.chmod(self.bakroot, 0o555)
        try:
            if os.access(self.bakroot, os.W_OK):
                self.skipTest("以 root 跑，唯讀擋不住")
            self.assertEqual(self.run_py(), "FAIL")
        finally:
            os.chmod(self.bakroot, 0o755)
        self.assertEqual(read_bytes(self.p), before)
        self.no_tmp_left()

    def test_missing_template_fails_safe(self):
        before = (OLD_0932 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        r = subprocess.run(["python3", "-B", "-c", self.py, self.p, os.path.join(self.tmp, "nope"), self.bak, self.left],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), "FAIL")
        self.assertEqual(read_bytes(self.p), before)

    # ---- 不是一般檔 ----
    def test_symlink_untouched(self):
        target = os.path.join(self.tmp, "elsewhere.txt")
        before = (OLD_0932 + USER_TAIL).encode("utf-8")
        write_bytes(target, before)
        os.symlink(target, self.p)
        self.assertEqual(self.run_py(), "ODD")
        self.assertTrue(os.path.islink(self.p))
        self.assertEqual(read_bytes(target), before)

    def test_directory_untouched(self):
        os.makedirs(self.p)
        self.assertEqual(self.run_py(), "ODD")
        self.assertTrue(os.path.isdir(self.p))

    def test_unreadable_untouched(self):
        before = (OLD_0932 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        os.chmod(self.p, 0o000)
        try:
            if os.access(self.p, os.R_OK):
                self.skipTest("以 root 跑，讀得到")
            self.assertEqual(self.run_py(), "ODD")
        finally:
            os.chmod(self.p, 0o644)
        self.assertEqual(read_bytes(self.p), before)

    def test_missing_is_none(self):
        self.assertEqual(self.run_py(), "NONE")
        self.assertFalse(os.path.exists(self.p))

    # ---- 第 1 輪審查（#124）補的 ----
    def test_chat_lines_follows_gate_rules(self):
        b = ("CHAT: spaces/AAAA1111111\r"
             "Chat:spaces/BBBB2222222#註解\r\n"
             "chat: spaces/bad id\n"
             "chat: rooms/CCCC\n"
             "# chat: spaces/DDDD4444444\n").encode("utf-8")
        self.assertEqual(chat_lines(b), ["spaces/AAAA1111111", "spaces/BBBB2222222"])
        self.assertEqual(chat_lines(b"chat: spaces/A\n\xff"), "DECODE_ERROR")
        self.assertEqual(chat_lines(b"chat: spaces/A\nchat: spaces/A\n"), ["spaces/A"], "關卡是 set，重複只算一次")

    def with_hook(self, code):
        """在 ALLOW_HEAD_PY 換名前最後檢查之前插一段程式（模擬使用者剛好在這時存檔）。"""
        return self.with_hook_at(code, "    # 換名前最後再核一次")

    def with_hook_at(self, code, mark):
        self.assertEqual(self.py.count(mark), 1)
        return self.py.replace(mark, "    " + code + "\n" + mark)

    def run_custom(self, py):
        r = subprocess.run(["python3", "-B", "-c", py, self.p, TEMPLATE, self.bak, self.left],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_changed_same_size_same_mtime_not_swapped(self):
        """使用者剛存的新版（大小、mtime、inode 都一樣，只有內容不同）→ 逐 byte 比對抓到，不拿舊快照蓋回去。"""
        before = (OLD_0932 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        saved = before.replace(b"AAAA1111111", b"ZZZZ9999999")
        self.assertEqual(len(saved), len(before))
        hook = ("_s = os.lstat(p); _f = open(p, \"r+b\"); _f.write(%r); _f.close(); "
                "os.utime(p, ns=(_s.st_atime_ns, _s.st_mtime_ns))" % saved)
        self.assertEqual(self.run_custom(self.with_hook(hook)), "CHANGED")
        self.assertEqual(read_bytes(self.p), saved, "使用者剛存的版本要留著")
        self.no_tmp_left()

    def test_changed_size_not_swapped(self):
        before = (OLD_0944 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        saved = before.replace(b"chat: spaces/BBBB2222222\n", b"")
        hook = "_f = open(p, \"wb\"); _f.write(%r); _f.close()" % saved
        self.assertEqual(self.run_custom(self.with_hook(hook)), "CHANGED")
        self.assertEqual(read_bytes(self.p), saved)
        self.no_tmp_left()

    def test_replaced_by_symlink_not_swapped(self):
        before = (OLD_0932 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        other = os.path.join(self.tmp, "other.txt")
        write_bytes(other, before)
        hook = "os.remove(p); os.symlink(%r, p)" % other
        self.assertEqual(self.run_custom(self.with_hook(hook)), "CHANGED")
        self.assertTrue(os.path.islink(self.p))
        self.assertEqual(read_bytes(other), before)

    def test_backup_and_tmp_0600_under_umask_022(self):
        before = (OLD_0932 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        # #124 第 2 輪：原檔 0644（跟 0600 分得出），在暫存檔驗完、設權限之前看暫存檔本身的權限
        os.chmod(self.p, 0o644)
        seen = os.path.join(self.tmp, "tmpmode")
        hook = "open(%r, \"w\").write(oct(stat.S_IMODE(os.stat(tmp, follow_symlinks=False).st_mode)))" % seen
        py = self.with_hook_at(hook, "    # 暫存檔驗完，設成原檔權限")
        r = subprocess.run(["python3", "-B", "-c", py, self.p, TEMPLATE, self.bak, self.left],
                           capture_output=True, text=True, timeout=60, preexec_fn=lambda: os.umask(0o022))
        self.assertEqual(r.stdout.strip(), "UPDATED 0.9.32", r.stderr)
        with open(seen) as f:
            self.assertEqual(f.read(), "0o600", "暫存檔設權限前是 0600（不照 umask 022 變 0644）")
        self.assertEqual(stat.S_IMODE(os.stat(self.bak).st_mode), 0o600, "備份 0600")
        self.assertEqual(stat.S_IMODE(os.stat(self.p).st_mode), 0o644, "換完照原檔權限")

    # ---- #124 P2：Windows 開著的檔不能換名（先關再換）；Mac 照舊開著換 ----
    WIN_REFUSE = (
        "_real_replace = os.replace\n"
        "def _win_replace(a, b):\n"
        "    _t = globals().get(\"tf\")\n"
        "    if a == globals().get(\"tmp\") and _t is not None and not _t.closed:\n"
        "        raise PermissionError(13, \"file in use\")\n"
        "    return _real_replace(a, b)\n"
        "os.replace = _win_replace\n"
    )

    def with_top(self, code):
        """在 ALLOW_HEAD_PY 開頭（import 之後、開始讀檔前）插一段頂層程式。"""
        mark = "NOFOLLOW = getattr(os"
        self.assertEqual(self.py.count(mark), 1)
        return self.py.replace(mark, code + "\n" + mark)

    def test_windows_closes_tmp_before_rename(self):
        """模擬 Windows：os.name 是 nt，暫存檔還開著就換名會被拒（像 WinError 32）→ 要先關再換，照樣 UPDATED。"""
        before = (OLD_0944 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        os.chmod(self.p, 0o640)
        py = self.with_top("os.name = \"nt\"\n" + self.WIN_REFUSE)
        self.assertEqual(self.run_custom(py), "UPDATED 0.9.44")
        self.assertEqual(read_bytes(self.p), self.new_head() + USER_TAIL.encode("utf-8"))
        self.assertEqual(read_bytes(self.bak), before)
        self.assertEqual(stat.S_IMODE(os.stat(self.p).st_mode), 0o640)
        self.no_tmp_left()
        self.assertFalse(os.path.exists(self.left), "沒有失敗，不該有殘檔")

    # #129 第 1 輪 P2②：包裝真正的 os.replace，在「暫存檔換入原檔」那一次當場看暫存檔的狀態（不在註解位置記）
    POSIX_SPY = (
        "_real_replace = os.replace\n"
        "_spy_seen = []\n"
        "def _spy_replace(a, b):\n"
        "    _t = globals().get(\"tf\")\n"
        "    if a == globals().get(\"tmp\") and b == globals().get(\"p\"):\n"
        "        _ok = _t is not None and not _t.closed\n"
        "        _fs = os.fstat(_t.fileno()) if _ok else None\n"
        "        _spy_seen.append((_ok, _fs.st_ino if _fs else None, os.lstat(a).st_ino, stat.S_IMODE(_fs.st_mode) if _fs else None))\n"
        "        open(%r, \"w\").write(repr(_spy_seen))\n"
        "    return _real_replace(a, b)\n"
        "os.replace = _spy_replace\n"
    )

    def test_posix_renames_while_tmp_still_open(self):
        """Mac／Linux 行為不變：真正換入原檔那次 os.replace 時暫存檔還開著，開著的描述符就是被換上去的那個檔（同 inode），權限已用 fchmod 設好。"""
        self.assertNotEqual(os.name, "nt")
        before = (OLD_0932 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        os.chmod(self.p, 0o644)
        seen = os.path.join(self.tmp, "seen")
        self.assertEqual(self.run_custom(self.with_top(self.POSIX_SPY % seen)), "UPDATED 0.9.32")
        with open(seen) as f:
            calls = eval(f.read())
        self.assertEqual(len(calls), 1, "暫存檔換入原檔只換一次")
        still_open, fd_ino, path_ino, mode = calls[0]
        self.assertTrue(still_open, "os.replace 換入原檔那一刻暫存檔還開著")
        self.assertEqual(fd_ino, path_ino, "開著的描述符就是路徑上要換進去的暫存檔")
        self.assertEqual(fd_ino, os.stat(self.p).st_ino, "換上去的就是那個開著寫、讀回、設權限的檔")
        self.assertEqual(mode, 0o644, "換名前已用開著的檔設好權限")
        self.no_tmp_left()

    def test_backup_already_there_fails_safe(self):
        before = (OLD_0932 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        os.makedirs(os.path.dirname(self.bak))
        os.symlink(os.path.join(self.tmp, "elsewhere"), self.bak)
        self.assertEqual(self.run_py(), "FAIL")
        self.assertEqual(read_bytes(self.p), before)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "elsewhere")), "不跟著連結寫備份")
        self.no_tmp_left()

    def test_mixed_newlines_tail_kept(self):
        tail = b"chat: spaces/AAAA1111111\r\n# x\nchat: spaces/BBBB2222222\r\n\n"
        before = OLD_0944.replace("\n", "\r\n").encode("utf-8") + tail
        write_bytes(self.p, before)
        self.assertEqual(self.run_py(), "UPDATED 0.9.44")
        after = read_bytes(self.p)
        self.assertEqual(after, self.new_head(b"\r\n") + tail)
        self.assertEqual(chat_lines(after), chat_lines(before))
        self.assertEqual(chat_lines(after), ["spaces/AAAA1111111", "spaces/BBBB2222222"])

    def test_invalid_utf8_tail_kept_bytewise(self):
        """尾段有壞 UTF-8：只換開頭，尾段一個 byte 都不動（關卡本來就讀不到這份，換前換後一樣）。"""
        tail = USER_TAIL.encode("utf-8") + b"chat: spaces/CCCC\xff\n"
        before = OLD_0932.encode("utf-8") + tail
        write_bytes(self.p, before)
        self.assertEqual(self.run_py(), "UPDATED 0.9.32")
        after = read_bytes(self.p)
        self.assertEqual(after, self.new_head() + tail)
        self.assertEqual(chat_lines(after), chat_lines(before))
        self.assertEqual(read_bytes(self.bak), before)

    def test_over_1mb_untouched(self):
        before = (OLD_0932 + USER_TAIL).encode("utf-8") + b"# " + b"x" * (1024 * 1024) + b"\n"
        write_bytes(self.p, before)
        self.assertEqual(self.run_py(), "BIG")
        self.assertEqual(read_bytes(self.p), before)
        self.assertFalse(os.path.exists(self.bak))
        self.no_tmp_left()

    # ---- 權限照原檔 ----
    def test_mode_kept(self):
        for mode in (0o640, 0o444, 0o600):
            self.fresh_bak()
            write_bytes(self.p, (OLD_0932 + USER_TAIL).encode("utf-8")) if not os.path.exists(self.p) else None
            if os.path.exists(self.p):
                os.chmod(self.p, 0o644)
                write_bytes(self.p, (OLD_0932 + USER_TAIL).encode("utf-8"))
            os.chmod(self.p, mode)
            self.assertEqual(self.run_py(), "UPDATED 0.9.32")
            self.assertEqual(stat.S_IMODE(os.stat(self.p).st_mode), mode, oct(mode))


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class Upgrade(unittest.TestCase):
    """真的跑 install.sh install／upgrade。"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="buddyos-allowhead-up-"))
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.plugin = os.path.join(self.tmp, "plugin")
        for d in (".claude-plugin", ".codex-plugin", "hooks", "skills", "pack"):
            shutil.copytree(os.path.join(PLUGIN, d), os.path.join(self.plugin, d))
        self.install = os.path.join(self.plugin, "skills", "buddyos-create", "scripts", "install.sh")
        self.agent = os.path.join(self.tmp, "agent")
        self.p = os.path.join(self.agent, REL)
        self.env = dict(os.environ, HOME=self.home, TMPDIR=self.tmp)
        self.env.pop("CLAUDE_PLUGIN_ROOT", None)
        self.env.pop("CLAUDE_PROJECT_DIR", None)
        r = self.run_install("install")
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])

    def tearDown(self):
        for root, dirs, files in os.walk(self.tmp):
            for n in dirs + files:
                try:
                    os.chmod(os.path.join(root, n), 0o755)
                except OSError:
                    pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_install(self, mode):
        return subprocess.run(["/bin/bash", self.install, mode, self.agent], env=self.env, cwd=self.tmp,
                              capture_output=True, text=True, timeout=300)

    def upgrade(self):
        r = self.run_install("upgrade")
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])
        return r.stdout

    def test_fresh_install_is_new(self):
        self.assertEqual(read_bytes(self.p), read_bytes(TEMPLATE))
        out = self.upgrade()
        self.assertNotIn("白名單說明", out)
        self.assertEqual(read_bytes(self.p), read_bytes(TEMPLATE))

    def test_upgrade_swaps_each_old_template_and_is_idempotent(self):
        for old in (OLD_0932, OLD_0944):
            before = (old + USER_TAIL).encode("utf-8")
            write_bytes(self.p, before)
            out = self.upgrade()
            self.assertIn("✓ " + MSG_DONE, out)
            self.assertNotIn(MSG_KEPT, out)
            after = read_bytes(self.p)
            self.assertEqual(after, read_bytes(TEMPLATE) + USER_TAIL.encode("utf-8"))
            self.assertEqual(chat_lines(after), chat_lines(before))
            baks = [os.path.join(self.agent, "000_Agent", d, REL) for d in os.listdir(os.path.join(self.agent, "000_Agent"))
                    if d.startswith(".upgrade-bak-")]
            self.assertIn(before, [read_bytes(b) for b in baks if os.path.isfile(b)], "原檔在升級備份資料夾")
            out2 = self.upgrade()
            self.assertNotIn("白名單說明", out2)
            self.assertEqual(read_bytes(self.p), after, "跑兩次一樣")

    def test_upgrade_keeps_modified(self):
        before = ("\n" + OLD_0932 + USER_TAIL).encode("utf-8")
        write_bytes(self.p, before)
        out = self.upgrade()
        self.assertIn("－ " + MSG_KEPT, out)
        self.assertNotIn(MSG_DONE, out)
        self.assertEqual(read_bytes(self.p), before)
        out2 = self.upgrade()
        self.assertIn("－ " + MSG_KEPT, out2)
        self.assertEqual(read_bytes(self.p), before)


if __name__ == "__main__":
    unittest.main()
