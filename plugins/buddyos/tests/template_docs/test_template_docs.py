#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""範本說明檔跟實際範本結構一致。

起因：files/000_Agent/README.md 還寫著有 rules/、skills/README.md 寫「範本內建 3 個」、排程寫「三個」，
實際上基本規矩在 plugin 的 buddyos/rules/、skills/ 範本只有 README、workflows/ 是 8 份指路檔＋personal/、排程四個。
檢查：
  1. 範本實際結構：000_Agent/ 沒有 rules/；skills/ 只有 README.md；workflows/ 是 8 份指路檔＋README.md＋personal/。
  2. 說明檔寫的跟上面一樣，不再有舊說法（rules/ 當成家裡的資料夾、內建 3 個、三個排程）。
  3. 開場 hook 的【排程還沒建】講四個排程。
  4. 在暫存資料夾跑 install.sh install → 把兩份說明檔換回舊內容 → upgrade：說明檔換成範本新版（**/README.md 是固定檔）。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/template_docs/test_template_docs.py -v
"""
import os
import shutil
import subprocess
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
CREATE = os.path.join(PLUGIN, "skills", "buddyos-create")
FILES = os.path.join(CREATE, "files")
INSTALL = os.path.join(CREATE, "scripts", "install.sh")
RULES = os.path.join(PLUGIN, "skills", "buddyos", "rules")
POINTERS = ["daily-log.md", "journal.md", "memory-tidy.md", "morning.md", "schedules.md",
            "weekly-review.md", "wiki-lint.md", "wrapup.md"]


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


class Structure(unittest.TestCase):
    def test_no_rules_dir_in_template(self):
        self.assertFalse(os.path.exists(os.path.join(FILES, "000_Agent", "rules")))
        for f in ("company.md", "safety.md", "memory.md", "self-improve.md", "record-format.md",
                  "paths.md", "triggers.md", "personal.md"):
            self.assertTrue(os.path.isfile(os.path.join(RULES, f)), f)

    def test_company_points_to_split_files(self):
        # company.md 只放每次讀的核心；拆出去的三份要列在規矩資料夾清單、也要在「遇到什麼，先讀什麼」有一列
        c = read(RULES, "company.md")
        start = c.index("**規矩資料夾**")
        intro = c[start:c.index("\n", start)]
        table = c[c.index("## 遇到什麼，先讀什麼"):c.index("### 檔不在或是空的")]
        for f in ("paths.md", "triggers.md", "personal.md"):
            self.assertIn("`%s`" % f, intro, f)
            self.assertIn("`%s`" % f, table, f)
        for gone in ("\n## 東西放哪\n", "\n## 個人加段\n", "\n### 說明裡寫的位置\n", "\n### 怎麼記\n", "| 收工 | `/wrapup` |"):
            self.assertNotIn(gone, c)
        # 拆出去的檔開頭都標官方固定檔
        for f in ("paths.md", "triggers.md", "personal.md"):
            self.assertIn("官方固定檔：跟著 buddyos plugin 發，升級 plugin 就換新，不要改", read(RULES, f), f)

    def test_skills_only_readme(self):
        self.assertEqual(os.listdir(os.path.join(FILES, "000_Agent", "skills")), ["README.md"])

    def test_workflows_eight_pointers(self):
        d = os.path.join(FILES, "000_Agent", "workflows")
        md = sorted(f for f in os.listdir(d) if f.endswith(".md") and f != "README.md")
        self.assertEqual(md, sorted(POINTERS))
        self.assertTrue(os.path.isfile(os.path.join(d, "personal", "README.md")))
        for f in POINTERS:
            self.assertIn("指路檔", read(d, f).split("\n")[0], f)


class DocsText(unittest.TestCase):
    def test_agent_readme(self):
        s = read(FILES, "000_Agent", "README.md")
        self.assertNotIn("| `rules/` |", s)
        self.assertIn("這裡沒有 `rules/`", s)
        self.assertIn("buddyos", s)
        self.assertIn("8 份一行的指路檔", s)
        for f in POINTERS:
            self.assertIn("`%s`" % f, s)
        self.assertIn("四個排程", s)
        self.assertNotIn("三個排程", s)
        self.assertNotIn("內建 `buddyos-setup`", s)
        self.assertIn("剛建好只有 `README.md`", s)

    def test_skills_readme(self):
        s = read(FILES, "000_Agent", "skills", "README.md")
        self.assertNotIn("範本內建", s)
        self.assertIn("一開始只有這份 `README.md`", s)

    def test_workflows_readme(self):
        s = read(FILES, "000_Agent", "workflows", "README.md")
        self.assertIn("8 份", s)
        self.assertIn("四個排程", s)
        self.assertIn("只跑一次的提醒", s)

    def test_no_home_rules_paths_left(self):
        bad = []
        for dp, _, fn in os.walk(FILES):
            for f in fn:
                if not f.endswith(".md"):
                    continue
                p = os.path.join(dp, f)
                s = read(p)
                rel = os.path.relpath(p, FILES)
                if rel == os.path.join("000_Agent", "README.md"):
                    continue  # 這份專門說明「這裡沒有 rules/、寫到 000_Agent/rules/<檔> 就是 plugin 裡那份」
                for k in ("000_Agent/rules/", "`rules/", "範本內建", "三個排程"):
                    if k in s:
                        bad.append("%s: %s" % (rel, k))
        self.assertEqual(bad, [])

    def test_hook_says_four_schedules(self):
        s = read(FILES, "000_Agent", "scripts", "hooks", "agent-hook.sh")
        self.assertEqual(s.count("每天早安整理、平日每小時整理訊息）還沒建"), 2)
        self.assertNotIn("建好三個排程", s)


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class UpgradeReplacesDocs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="buddyos-template-docs-")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.agent = os.path.join(self.tmp, "agent")
        self.env = dict(os.environ, HOME=self.home)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_install(self, mode):
        r = subprocess.run(["bash", INSTALL, mode, self.agent], env=self.env, cwd=self.tmp,
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        return r.stdout

    def test_upgrade_brings_new_readmes(self):
        self.run_install("install")
        targets = [("000_Agent", "README.md"), ("000_Agent", "skills", "README.md"),
                   ("000_Agent", "workflows", "README.md")]
        for t in targets:
            with open(os.path.join(self.agent, *t), "w", encoding="utf-8") as f:
                f.write("# 舊版說明\n\n| `rules/` | 基本規矩 |\n## 範本內建 3 個\n")
        self.run_install("upgrade")
        for t in targets:
            self.assertEqual(read(self.agent, *t), read(FILES, *t), os.path.join(*t))


if __name__ == "__main__":
    unittest.main()
