#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""has-new.py（has-new.sh 的 Python 版，給 Windows 用 PowerShell、沒有 bash 時跑）的測試。

做法：把 test_has_new.py 的每一個情境（自己的對話、排程、子代理、別的助理資料夾、Windows 寫法的 cwd、Codex、
  今天第一次跑、沒有 .last-log、NONE 補推備份、RUN 不推、不是助理資料夾…）拿來，同一份假資料
  has-new.sh、has-new.py 各跑一次（中間把日誌資料夾還原），比：結束碼、第一行、清單（排序後）、
  .last-log／.last-log.new 寫成什麼樣子；再照原本的斷言驗 has-new.py 的結果。
另外驗：--norm-path 兩支一樣、不給位置時用目前資料夾、範本的放行／禁止改寫、install.sh 固定檔與必要檔清單、
  指路檔和 skill 第 0 步寫了 Windows 的 has-new.py 寫法。
只在暫存資料夾跑（HOME 也換成暫存的），不碰真的 ~/.claude、~/.codex。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/daily_log/test_has_new_py.py -v
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_has_new as base  # noqa: E402

HAS_NEW_PY = os.path.join(os.path.dirname(base.HAS_NEW), "has-new.py")
REL_PY = "000_Agent/scripts/daily-log/has-new.py"
HAS_BASH = os.name != "nt" and shutil.which("bash")
STAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\n$")


def snapshot(d):
    snap = {}
    if os.path.isdir(d):
        for n in os.listdir(d):
            p = os.path.join(d, n)
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    snap[n] = (f.read(), os.stat(p).st_mtime_ns)
    return snap


def restore(d, snap):
    for n in os.listdir(d):
        if n not in snap and os.path.isfile(os.path.join(d, n)):
            os.remove(os.path.join(d, n))   # 只動測試自己的暫存資料夾
    for n, (data, mt) in snap.items():
        p = os.path.join(d, n)
        with open(p, "wb") as f:
            f.write(data)
        os.utime(p, ns=(mt, mt))


def shape(d, before):
    """日誌資料夾跑完後的樣子（時間戳只看格式；.last-log 看有沒有被換成 .last-log.new）。"""
    s = snapshot(d)
    out = {"files": sorted(s)}
    new = s.get(".last-log.new", (b"", 0))[0].decode()
    out["new_ok"] = bool(STAMP_RE.match(new))
    last = s.get(".last-log", (b"", 0))
    out["last"] = ("copied-new" if last[0] == s.get(".last-log.new", (None,))[0]
                   else "unchanged" if ".last-log" in before and last == before[".last-log"]
                   else "created-empty" if last[0] == b"" else "other")
    return out


def split(stdout):
    lines = stdout.splitlines()
    return (lines[0] if lines else ""), sorted(lines[1:])


@unittest.skipUnless(HAS_BASH, "要 bash 才能跟 has-new.sh 比")
class HasNewPySameAsSh(base.HasNew):
    """test_has_new.HasNew 的每個情境都跑一次：sh、py 輸出要一樣，再用原本的斷言驗 py。"""

    def run_sh(self, *args):
        before = snapshot(self.log)
        rs = subprocess.run(["bash", base.HAS_NEW] + list(args), env=self.env, cwd=self.loc,
                            capture_output=True, text=True, timeout=60)
        sh_shape = shape(self.log, before)
        restore(self.log, before)
        rp = subprocess.run([sys.executable, HAS_NEW_PY] + list(args), env=self.env, cwd=self.loc,
                            capture_output=True, text=True, timeout=60)
        py_shape = shape(self.log, before)
        self.assertEqual(rs.returncode, rp.returncode, rs.stdout + rp.stdout + rp.stderr)
        self.assertEqual(split(rs.stdout), split(rp.stdout))
        self.assertEqual(sh_shape, py_shape)
        self.assertEqual(rp.stderr, "")
        return rp

    def test_default_location_is_pwd(self):
        r = subprocess.run([sys.executable, HAS_NEW_PY], env=self.env, cwd=self.loc,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(r.stdout.startswith("NONE"), r.stdout)

    def test_norm_path_drive_letter_and_slashes(self):
        cases = ["C:\\Users\\amy\\Agent", "c:\\Users\\amy\\Agent\\", "C:\\\\Users\\\\amy", "C:/Users/amy/",
                 "/c/Users/amy", "/Users/xiaoming/Agent/my agent", "D:", "/", "rel/x/"]
        for src in cases:
            a = subprocess.run(["bash", base.HAS_NEW, "--norm-path", src], capture_output=True, text=True, timeout=10)
            b = subprocess.run([sys.executable, HAS_NEW_PY, "--norm-path", src], capture_output=True, text=True, timeout=10)
            self.assertEqual(a.stdout, b.stdout, src)


class HasNewPyText(unittest.TestCase):
    def test_script_header(self):
        s = base.read(HAS_NEW_PY)
        self.assertTrue(s.startswith("#!/usr/bin/env python3"))
        self.assertIn("has-new.sh", s)
        # 只用標準函式庫
        mods = set(re.findall(r"^import (\w+)", s, re.M)) | set(re.findall(r"^from (\w+)", s, re.M))
        self.assertLessEqual(mods, {"os", "posixpath", "re", "shutil", "subprocess", "sys", "time"})
        self.assertIn("has-new.py", base.read(base.HAS_NEW))   # 兩支互相指路

    def test_pointer_and_skill_mention_windows_form(self):
        for p in (base.POINTER, base.DAILY_LOG):
            s = base.read(p)
            self.assertIn('py 000_Agent/scripts/daily-log/has-new.py "<位置>"', s, p)
            self.assertIn('bash 000_Agent/scripts/daily-log/has-new.sh "<位置>"', s, p)

    def test_settings_allow_and_deny(self):
        j = json.loads(base.read(base.SETTINGS))
        allow, deny = j["permissions"]["allow"], j["permissions"]["deny"]
        for exe in ("python3", "python", "py"):
            self.assertIn("Bash(%s %s *)" % (exe, REL_PY), allow)
        self.assertIn("Edit(%s)" % REL_PY, deny)
        self.assertIn("Write(%s)" % REL_PY, deny)

    def test_install_lists(self):
        s = base.read(base.INSTALL)
        fixed = s.split('FIXED_LIST="', 1)[1].split('"', 1)[0]
        req = s.split('REQUIRED_LIST="', 1)[1].split('"', 1)[0]
        self.assertIn(REL_PY, fixed.split())
        self.assertIn(REL_PY, req.split())

    def test_error_when_not_agent_folder(self):
        tmp = os.path.realpath(__import__("tempfile").mkdtemp(prefix="buddyos-has-new-py."))
        try:
            r = subprocess.run([sys.executable, HAS_NEW_PY, tmp], capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 1)
            self.assertTrue(r.stdout.startswith("ERROR"), r.stdout)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
