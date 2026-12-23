#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""shell 腳本在中文語系也照跑：變數名後面不能緊接中文字（累積 P2，起因 build-dev-package.sh 第 72 行）。

起因：macOS 內建的 bash 3.2 在 zh_TW.UTF-8 這類語系下，會把 `$VERSION（` 的全形括號第一個 byte 當成變數名的一部分，
`set -u` 時直接中斷（unbound variable），沒有 `set -u` 時整段變成空字串。寫成 `${VERSION}（` 就沒事。
檢查：
  1. plugin、擴充裡 git 追蹤的 .sh（不在 git repo 裡就整棵樹找），程式行（不含註解）沒有 `$變數` 緊接非 ASCII 字。
  2. 本機有 zh_TW.UTF-8 時，實際用 /bin/bash 證明舊寫法會壞、新寫法不會（沒有這個語系就跳過）。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/shell_locale/test_shell_locale.py -v
"""
import os
import re
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
BAD = re.compile(r'(?<![\\$])\$[A-Za-z_][A-Za-z0-9_]*(?=[^\x00-\x7f])')
TRAIL_COMMENT = re.compile(r'\s#\s')


def code_part(line):
    """去掉行尾註解（空白＋#＋空白，前面引號成對才算註解）。整行註解回空字串。"""
    if line.lstrip().startswith("#"):
        return ""
    m = TRAIL_COMMENT.search(line)
    if m:
        head = line[:m.start()]
        if head.count('"') % 2 == 0 and head.count("'") % 2 == 0:
            return head
    return line


def tracked_sh():
    """git 追蹤的 .sh；不在 git repo 裡（例：這個版本打包輸出）就整棵樹找，跳過 node_modules、.git。"""
    r = subprocess.run(["git", "ls-files", "*.sh"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        return [p for p in r.stdout.split() if p]
    found = []
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in ("node_modules", ".git")]
        found += [os.path.relpath(os.path.join(d, f), ROOT) for f in files if f.endswith(".sh")]
    return sorted(found)


def scan(text):
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        if BAD.search(code_part(line)):
            hits.append(i)
    return hits


class NoVarBeforeCjk(unittest.TestCase):
    def test_scanner_catches_bad_pattern(self):
        self.assertEqual(scan('say "版本 $VERSION（測試）"\n'), [1])
        self.assertEqual(scan('say "版本 ${VERSION}（測試）"\n'), [])
        self.assertEqual(scan('# 註解裡 $VERSION（不算）\n'), [])
        self.assertEqual(scan('x=1  # 行尾註解 $IN（不算）\n'), [])
        self.assertEqual(scan("echo \\$HOME（字面）\n"), [])

    def test_all_tracked_shell_scripts(self):
        files = tracked_sh()
        self.assertTrue(files, "找不到 .sh（要在 git repo 裡跑）")
        bad = {}
        for rel in files:
            with open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as f:
                hits = scan(f.read())
            if hits:
                bad[rel] = hits
        self.assertEqual(bad, {}, "變數名後面緊接中文字，請改成 ${變數}：%r" % bad)


@unittest.skipUnless(os.path.exists("/bin/bash"), "沒有 /bin/bash")
class RealBash(unittest.TestCase):
    def run_bash(self, script, loc):
        env = dict(os.environ, LANG=loc, LC_ALL=loc)
        return subprocess.run(["/bin/bash", "-c", script], env=env, capture_output=True, text=True, errors="replace")

    def test_zh_locale(self):
        locs = subprocess.run(["locale", "-a"], capture_output=True, text=True).stdout.split()
        loc = next((x for x in locs if x.lower().replace("-", "") in ("zh_tw.utf8",)), None)
        if not loc:
            self.skipTest("本機沒有 zh_TW.UTF-8 語系")
        good = self.run_bash('set -u; V=1; echo "[${V}（x]"', loc)
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertIn("[1（x]", good.stdout)
        old = self.run_bash('set -u; V=1; echo "[$V（x]"', loc)
        # bash 3.2（macOS 內建）會壞；新版 bash 不一定壞，所以只在壞的時候確認是這個原因
        if old.returncode != 0:
            self.assertIn("unbound variable", old.stderr)


if __name__ == "__main__":
    unittest.main()
