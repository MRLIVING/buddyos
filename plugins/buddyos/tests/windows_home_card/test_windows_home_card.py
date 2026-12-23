#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""Windows 地址卡寫法（issue #166）：install.sh 在 Git Bash 寫地址卡 ~/.buddyos/home 要寫 C:/Users/… 這種
（磁碟機代號＋正斜線），不是 /c/Users/…，Node 擴充、Python 程式才讀得懂；舊卡 /c/… 下次 install／upgrade／
relink／home 時改寫掉；Mac／Linux 完全不變。

這台不是 Windows，所以用 PATH 裡的假 uname（印 MINGW64_NT-10.0）讓 install.sh 以為在 Git Bash，
假 cygpath -m 把實體路徑 /x/y 印成 C:/x/y（模擬真的 cygpath 把 /c/Users/… 換成 C:/Users/…）。
在這個模擬裡，real_dir 回的實體路徑就是「舊寫法」（真的 Windows 上是 /c/Users/…）。
cygpath 不在時自己換 /c/ → C:/ 的那段，直接抽出 install.sh 的 card_path 函式來跑。
Windows 實機沒在這裡跑過。
只在暫存資料夾跑，不碰真的 ~/.buddyos。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/windows_home_card/test_windows_home_card.py -v
"""
import os
import re
import subprocess
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
INSTALL = os.path.join(PLUGIN, "skills", "buddyos-create", "scripts", "install.sh")


def make_home(path):
    os.makedirs(os.path.join(path, "000_Agent"), exist_ok=True)
    with open(os.path.join(path, ".buddyos.env"), "w", encoding="utf-8") as f:
        f.write("BUDDYOS_AGENT_VERSION=0.9.63\n")


def card_path_func():
    with open(INSTALL, encoding="utf-8") as f:
        s = f.read()
    m = re.search(r"^card_path\(\) \{\n.*?^\}\n", s, re.S | re.M)
    assert m, "install.sh 裡找不到 card_path 函式"
    return m.group(0)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmpobj = tempfile.TemporaryDirectory(prefix="buddyos-wincard-")
        self.tmp = os.path.realpath(self.tmpobj.name)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.agent = os.path.join(self.tmp, "agent")
        make_home(self.agent)
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.env = dict(os.environ, HOME=self.home, CODEX_HOME=os.path.join(self.home, ".codex"),
                        GIT_CONFIG_NOSYSTEM="1")
        self.card = os.path.join(self.home, ".buddyos", "home")

    def tearDown(self):
        self.tmpobj.cleanup()

    def fake(self, name, body):
        p = os.path.join(self.bin, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write("#!/bin/bash\n" + body)
        os.chmod(p, 0o755)

    def as_windows(self, cygpath=True):
        self.fake("uname", 'printf "MINGW64_NT-10.0-19045\\n"\n')
        if cygpath:
            self.fake("cygpath", '[ "$1" = -m ] || exit 1\nprintf "C:%s\\n" "$2"\n')
        self.env["PATH"] = self.bin + ":" + os.environ["PATH"]

    def run_install(self, *args):
        return subprocess.run(["bash", INSTALL, *args], env=self.env, capture_output=True, text=True, timeout=120)

    def write_card(self, value):
        os.makedirs(os.path.dirname(self.card), exist_ok=True)
        with open(self.card, "w", encoding="utf-8") as f:
            f.write(value + "\n")

    def read_card(self):
        with open(self.card, encoding="utf-8") as f:
            return f.read()


class WindowsCard(Base):
    def setUp(self):
        super().setUp()
        self.as_windows()
        self.want = "C:" + self.agent  # 模擬的 C:/Users/… 寫法

    def test_new_card_written_as_drive_letter(self):
        r = self.run_install("home", self.agent)
        self.assertIn("RESULT: OK", r.stdout, r.stdout + r.stderr)
        self.assertEqual(self.read_card(), self.want + "\n")

    def test_old_msys_card_rewritten(self):
        # 舊卡：real_dir 原樣（真的 Windows 上是 /c/Users/…）
        self.write_card(self.agent)
        r = self.run_install("home", self.agent)
        self.assertIn("RESULT: OK", r.stdout, r.stdout + r.stderr)
        self.assertIn("改成 Windows 程式也讀得懂的寫法", r.stdout)
        self.assertEqual(self.read_card(), self.want + "\n")
        # 再跑一次：已經是新寫法 → 不動
        r = self.run_install("home", self.agent)
        self.assertIn("RESULT: OK", r.stdout, r.stdout + r.stderr)
        self.assertIn("地址卡（~/.buddyos/home）指到這個助理", r.stdout)
        self.assertEqual(self.read_card(), self.want + "\n")

    def test_old_card_with_crlf_rewritten(self):
        os.makedirs(os.path.dirname(self.card), exist_ok=True)
        with open(self.card, "w", encoding="utf-8", newline="") as f:
            f.write(self.agent + "\r\n")
        r = self.run_install("home", self.agent)
        self.assertIn("RESULT: OK", r.stdout, r.stdout + r.stderr)
        self.assertEqual(self.read_card(), self.want + "\n")

    def test_old_card_not_forced_still_rewritten(self):
        # 不是 force（install／upgrade 走的路）：舊卡指到這個助理也要改寫成新寫法
        self.write_card(self.agent)
        script = ('IS_WIN=1; HOME="$1"; ENV_NAME=.buddyos.env; HOME_CARD_REL=.buddyos/home\n'
                  'say(){ printf "%s\\n" "$*"; }; ok(){ printf "✓ %s\\n" "$*"; }; bad(){ printf "✗ %s\\n" "$*"; }\n'
                  'real_dir(){ (cd "$1" 2>/dev/null && pwd -P); }\n'
                  'home_card_value(){ head -n 1 "$1" 2>/dev/null | tr -d "\\r"; }\n'
                  'is_agent_dir(){ [ -n "$1" ] && [ -d "$1/000_Agent" ] && [ -f "$1/$ENV_NAME" ]; }\n'
                  + card_path_func() + self.func("write_home_card") + 'write_home_card "$2"\n')
        r = subprocess.run(["bash", "-c", script, "x", self.home, self.agent], env=self.env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read_card(), self.want + "\n")

    def test_other_agent_not_overwritten(self):
        # 指到另一個還在的助理（舊寫法）：不是 force 不蓋，跟以前一樣
        other = os.path.join(self.tmp, "other")
        make_home(other)
        self.write_card(other)
        script = ('IS_WIN=1; HOME="$1"; ENV_NAME=.buddyos.env; HOME_CARD_REL=.buddyos/home\n'
                  'say(){ printf "%s\\n" "$*"; }; ok(){ printf "✓ %s\\n" "$*"; }\n'
                  'real_dir(){ (cd "$1" 2>/dev/null && pwd -P); }\n'
                  'home_card_value(){ head -n 1 "$1" 2>/dev/null | tr -d "\\r"; }\n'
                  'is_agent_dir(){ [ -n "$1" ] && [ -d "$1/000_Agent" ] && [ -f "$1/$ENV_NAME" ]; }\n'
                  + card_path_func() + self.func("write_home_card") + 'write_home_card "$2"\n')
        r = subprocess.run(["bash", "-c", script, "x", self.home, self.agent], env=self.env,
                           capture_output=True, text=True, timeout=60)
        self.assertIn("指到另一個助理", r.stdout, r.stdout + r.stderr)
        self.assertEqual(self.read_card(), other + "\n")

    def test_check_accepts_both_forms(self):
        script_tpl = ('IS_WIN=1; HOME="$1"; ENV_NAME=.buddyos.env; HOME_CARD_REL=.buddyos/home\n'
                      'say(){ printf "%s\\n" "$*"; }; ok(){ printf "✓ %s\\n" "$*"; }; bad(){ printf "✗ %s\\n" "$*"; }\n'
                      'real_dir(){ (cd "$1" 2>/dev/null && pwd -P); }\n'
                      'home_card_value(){ head -n 1 "$1" 2>/dev/null | tr -d "\\r"; }\n'
                      'is_agent_dir(){ [ -n "$1" ] && [ -d "$1/000_Agent" ] && [ -f "$1/$ENV_NAME" ]; }\n'
                      + card_path_func() + self.func("check_home_card") + 'check_home_card "$2"\n')
        for value, extra in ((self.want, None), (self.agent, "升級時會改成")):
            self.write_card(value)
            r = subprocess.run(["bash", "-c", script_tpl, "x", self.home, self.agent], env=self.env,
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("指到這裡", r.stdout)
            if extra:
                self.assertIn(extra, r.stdout)

    def func(self, name):
        with open(INSTALL, encoding="utf-8") as f:
            s = f.read()
        m = re.search(r"^%s\(\) \{\n.*?^\}\n" % re.escape(name), s, re.S | re.M)
        assert m, name
        return m.group(0)


class CardPathFallback(unittest.TestCase):
    """沒有 cygpath 時自己換：/c/… → C:/…、/cygdrive/d/… → D:/…；不是磁碟機開頭的原樣。"""

    def run_cp(self, path, is_win="1"):
        env = dict(os.environ, PATH="/usr/bin:/bin")  # 這台本來就沒有 cygpath
        script = 'IS_WIN="$1"\n' + card_path_func() + 'card_path "$2"\n'
        r = subprocess.run(["bash", "-c", script, "x", is_win, path], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_fallback(self):
        self.assertEqual(self.run_cp("/c/Users/王小明/my-agent"), "C:/Users/王小明/my-agent")
        self.assertEqual(self.run_cp("/d/Agent"), "D:/Agent")
        self.assertEqual(self.run_cp("/c"), "C:/")
        self.assertEqual(self.run_cp("/cygdrive/e/x y/agent"), "E:/x y/agent")
        self.assertEqual(self.run_cp("/home/me/agent"), "/home/me/agent")

    def test_not_windows_unchanged(self):
        self.assertEqual(self.run_cp("/c/Users/x", is_win=""), "/c/Users/x")


class MacUnchanged(Base):
    """Mac：不放假 uname，寫的還是實體路徑；指到同一個助理的連結路徑也不改寫（跟以前一樣）。"""

    def test_new_card_is_real_path(self):
        r = self.run_install("home", self.agent)
        self.assertIn("RESULT: OK", r.stdout, r.stdout + r.stderr)
        self.assertEqual(self.read_card(), self.agent + "\n")
        self.assertNotIn("C:", self.read_card())

    def test_symlink_card_left_alone(self):
        link = os.path.join(self.tmp, "agent-link")
        os.symlink(self.agent, link)
        self.write_card(link)
        r = self.run_install("home", self.agent)
        self.assertIn("RESULT: OK", r.stdout, r.stdout + r.stderr)
        self.assertIn("地址卡（~/.buddyos/home）指到這個助理", r.stdout)
        self.assertEqual(self.read_card(), link + "\n")


if __name__ == "__main__":
    unittest.main()
