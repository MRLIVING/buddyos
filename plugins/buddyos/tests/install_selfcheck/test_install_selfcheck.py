#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""install.sh check（安裝自我檢查）的收尾審查項目。

受測：
  1.（#78）建草稿外部收件人那段：成功訊息只寫實際餵過的入口（Claude 終端機），不再寫「Code 分頁」。
  2.（#66）隨機網域：Windows 的 Python 換行帶 \\r 也不會混進網域；格式不對（大寫、長度、雜字）一律不印、結束碼 1；
     og_audit_is 不收帶 \\r 的網域。
  3.（#66）假對話紀錄暫存檔（chk_tmp_traps）：正常結束、被 INT／TERM 中斷都清掉；建不了回 199；被測程式的結束碼照傳（不被吃掉）。
只在暫存資料夾跑（HOME、TMPDIR 都換成暫存的）。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/install_selfcheck/test_install_selfcheck.py -v
"""
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.dirname(os.path.dirname(PLUGIN))
INSTALL = os.path.join(PLUGIN, "skills", "buddyos-create", "scripts", "install.sh")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def fn(name):
    """從 install.sh 抽出一個函式的原始碼（從「name() {」或「name() (」到第一個行首的 } 或 )）。"""
    src = read(INSTALL)
    m = re.search(r"^%s\(\) ([{(])\n.*?^\%s\n" % (re.escape(name), "}"), src, re.S | re.M)
    if not m or m.group(1) == "(":
        m = re.search(r"^%s\(\) \(\n.*?^\)\n" % re.escape(name), src, re.S | re.M)
    assert m, name
    return m.group(0)


def bash(script, env=None, timeout=60):
    return subprocess.run(["bash", "-c", script], capture_output=True, timeout=timeout,
                          env=dict(os.environ, **(env or {})))


HEX12 = re.compile(rb"^k[0-9a-f]{12}\.example\.com$")


class RandomDomain(unittest.TestCase):
    def run_mark(self, fake_python):
        script = fake_python + "\n" + fn("og_mark") + '\nog_mark; printf "\\nRC=%s" "$?"\n'
        r = bash(script)
        out, _, rc = r.stdout.rpartition(b"\nRC=")
        return out, rc.decode()

    def test_uses_write_without_newline(self):
        body = fn("og_mark")
        self.assertIn("sys.stdout.write(secrets.token_hex(6))", body)
        self.assertNotIn("print(", body)

    def test_windows_crlf_python(self):
        # 模擬 Windows：Python 印的 \n 都變成 \r\n（print 會留 \r；sys.stdout.write 沒換行就沒有）
        fake = 'buddyos_python_call() { python3 "$@" | perl -pe \'s/\\n/\\r\\n/\'; }'
        out, rc = self.run_mark(fake)
        self.assertEqual(rc, "0")
        self.assertRegex(out, HEX12)
        self.assertNotIn(b"\r", out)

    def test_bad_output_rejected(self):
        for bad in (r"abcdefabcdef\r\n", r"abcdefabcdef\r", r"ABCDEFABCDEF", r"abcdefabcde", r"abcdefabcdef0",
                    r"abcdefabc def", r"", r"abcdefabcdeg"):
            fake = "buddyos_python_call() { printf '%s' '" + bad + "' | perl -pe 's/\\\\r/\\r/g; s/\\\\n/\\n/g'; }"
            out, rc = self.run_mark(fake)
            self.assertEqual((out, rc), (b"", "1"), bad)

    def test_python_failure(self):
        out, rc = self.run_mark("buddyos_python_call() { return 3; }")
        self.assertEqual((out, rc), (b"", "1"))

    def test_audit_is_rejects_cr_domain(self):
        script = ("og_audit_find() { printf '1\\tclaude\\tt\\tdeny\\tr\\n'; }\nT=/nonexistent\n" + fn("og_audit_is") +
                  "\nog_audit_is \"$1\" claude t deny r; echo \"RC=$?\"\n")
        for dom, want in (("kabcdefabcdef.example.com", "RC=0"), ("kabcdefabcdef\r.example.com", "RC=1"),
                          ("kabcdefabcde\r.example.com", "RC=1"), ("kABCDEFABCDEF.example.com", "RC=1"),
                          ("kabcdefabcdef0.example.com", "RC=1")):
            r = subprocess.run(["bash", "-c", script, "x", dom], capture_output=True, text=True, timeout=30)
            self.assertIn(want, r.stdout, repr(dom))


# 跟 install.sh do_check 同一種寫法：$(...) 子 shell 裡叫 chk_tmp_traps、mktemp、寫一行、叫餵法；建不了 exit 199。
PATTERN = ('''if out="$(CHK_TMP=""; chk_tmp_traps
  tf="$(mktemp "$D/chk.XXXXXXXX" 2>/dev/null)" && CHK_TMP="$tf" && [ -f "$tf" ] && [ ! -L "$tf" ] \\
    && printf '%s\\n' hello >> "$tf" 2>/dev/null || exit 199
  feed "$tf")"; then rc=0; else rc=$?; fi
printf '%s\\nRC=%s\\n' "$out" "$rc"
''')


class TmpClean(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="buddyos-tmpclean-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def leftovers(self):
        return [n for n in os.listdir(self.tmp) if n.startswith("chk.")]

    def run_pattern(self, feed, pre="", d=None):
        script = pre + fn("chk_tmp_traps") + "\n" + feed + "\n" + PATTERN
        return bash(script, env={"D": d or self.tmp}).stdout.decode()

    def test_normal_cleans_and_passes_rc(self):
        o = self.run_pattern('feed() { cat "$1"; echo "path=$1"; return 2; }')
        self.assertIn("hello", o)
        self.assertIn("RC=2", o)
        self.assertIn("path=" + self.tmp + "/chk.", o)
        self.assertEqual(self.leftovers(), [])

    def test_set_e_does_not_eat_rc(self):
        o = self.run_pattern('feed() { return 2; }', pre="set -e\n")
        self.assertIn("RC=2", o)
        self.assertEqual(self.leftovers(), [])

    def test_cannot_create(self):
        o = self.run_pattern('feed() { echo called; }', d=os.path.join(self.tmp, "no-such-dir"))
        self.assertIn("RC=199", o)
        self.assertNotIn("called", o)

    def interrupted(self, sig):
        mark = os.path.join(self.tmp, "started")
        script = fn("chk_tmp_traps") + '\nfeed() { echo "$1" > "$M"; sleep 30; }\n' + PATTERN
        p = subprocess.Popen(["bash", "-c", script], env=dict(os.environ, D=self.tmp, M=mark),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        try:
            for _ in range(200):
                if os.path.exists(mark) and os.path.getsize(mark) > 0:
                    break
                time.sleep(0.05)
            self.assertEqual(len(self.leftovers()), 1, "暫存檔應該已經建好")
            os.killpg(p.pid, sig)
            p.communicate(timeout=20)
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
        self.assertEqual(self.leftovers(), [], "中斷後暫存檔沒清掉")

    @unittest.skipIf(os.name == "nt", "Windows 沒有 killpg")
    def test_interrupt_int_cleans(self):
        self.interrupted(signal.SIGINT)

    @unittest.skipIf(os.name == "nt", "Windows 沒有 killpg")
    def test_interrupt_term_cleans(self):
        self.interrupted(signal.SIGTERM)

    def test_check_uses_traps_everywhere(self):
        src = read(INSTALL)
        self.assertEqual(src.count('$(CHK_TMP=""; chk_tmp_traps'), 3)
        for name in ("buddyos-og-check", "buddyos-ctx-check", "buddyos-ctx-check-codex"):
            self.assertIn('CHK_TMP="$%s"' % ("og_tp" if "og" in name else "tfx"), src)
        self.assertEqual(src.count("|| exit 199"), 3)
        self.assertNotIn('rm -f "$og_tp"', src)
        self.assertNotIn('rm -f "$tfx"', src)
        self.assertNotIn("剛好多一筆、", src)


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class CheckEndToEnd(unittest.TestCase):
    def test_check_message_and_no_tmp_left(self):
        tmp = tempfile.mkdtemp(prefix="buddyos-selfcheck-")
        try:
            home = os.path.join(tmp, "home")
            tdir = os.path.join(tmp, "tmpdir")
            os.makedirs(home)
            os.makedirs(tdir)
            agent = os.path.join(tmp, "agent")
            env = dict(os.environ, HOME=home, TMPDIR=tdir)
            r = subprocess.run(["bash", INSTALL, "install", agent], env=env, cwd=tmp, capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
            r = subprocess.run(["bash", INSTALL, "check", agent], env=env, cwd=tmp, capture_output=True, text=True, timeout=300)
            self.assertIn("RESULT: OK", r.stdout, r.stdout[-3000:])
            # 有固定網域：拿掉外部收件人再放行（Claude 終端機）；不限網域：在終端機也照樣放行建草稿
            self.assertTrue("拿掉外部收件人再放行（Claude 終端機）" in r.stdout or "寄出關卡在終端機也照樣放行建草稿" in r.stdout, r.stdout[-3000:])
            self.assertNotIn("Code 分頁", r.stdout, "沒實際餵 claude-desktop，成功訊息不能寫 Code 分頁")
            self.assertEqual([n for n in os.listdir(tdir) if n.startswith("buddyos-")], [], "自我檢查的暫存檔沒清掉")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
