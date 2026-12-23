#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""流程的個人加段：早安、整理訊息、收工、每週回顧多做的段落放 000_Agent/workflows/personal/<流程>.md。

受測的是 plugin 裡給 AI 照做的文字（四個 skill、company.md、lesson／remember、升級 checklist）和範本：
  1. 規則檔寫著那幾條：四個 skill 的「開始前」有讀加段那一步、檔名對；收工另有第 5.5 步、回覆格式留了位置
     （收工這邊多檢查幾處）；升級 checklist 第 17 項只列建議、說好才搬。
  2. 範本有 personal/README.md；在暫存資料夾跑 install.sh install／upgrade：新助理有這份說明，
     舊助理升級會補上，使用者自己的加段檔升級不碰。
只在暫存資料夾跑（HOME 也換成暫存的），不碰真的 ~/.claude、~/.codex、~/.buddyos。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/personal_addon/test_personal_addon.py -v
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
REPO = os.path.dirname(os.path.dirname(PLUGIN))  # toolkit 根目錄
SKILLS = os.path.join(PLUGIN, "skills")
CREATE = os.path.join(SKILLS, "buddyos-create")
INSTALL = os.path.join(CREATE, "scripts", "install.sh")
FILES = os.path.join(CREATE, "files")

# skill → 加段檔名、開始前那一步的編號、開始前那段結束的標題
FLOWS = {
    "buddyos-morning": ("morning.md", "4.", "## 做法"),
    "buddyos-incoming": ("incoming.md", "5.", "## 一定要守"),
    "buddyos-wrapup": ("wrapup.md", "6.", "## 做法"),
    "buddyos-weekly": ("weekly-review.md", "4.", "## 做法"),
}


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def section(text, start, end):
    i = text.index(start)
    j = text.index(end, i + len(start))
    return text[i:j]


class SkillsReadAddon(unittest.TestCase):
    def test_each_flow_reads_its_own_file_before_steps(self):
        for skill, (fname, num, end) in FLOWS.items():
            with self.subTest(skill=skill):
                s = read(SKILLS, skill, "SKILL.md")
                before = section(s, "## 開始前", end)
                path = "`<家>/000_Agent/workflows/personal/%s`" % fname
                self.assertIn(path, before, "開始前沒有讀 " + fname)
                # 是開始前的一個編號步驟，不是零散的一點
                self.assertRegex(before, r"\n%s \*\*個人加段\*\*" % re.escape(num))
                self.assertIn("用 Glob 看", before)
                self.assertIn("舊寫法", before)          # AGENTS.md 清單的舊寫法還認得
                self.assertIn("buddyos/rules/personal.md", before)   # 從 company.md 拆出來
                # 別的流程的加段檔名不能出現（抄錯檔名）
                for other, (oname, _, _) in FLOWS.items():
                    if other != skill:
                        self.assertNotIn("personal/" + oname, s)

    def test_morning_reply_has_slot(self):
        s = read(SKILLS, "buddyos-morning", "SKILL.md")
        fmt = section(s, "6. 回覆格式", "## 規則")
        self.assertIn("個人加段的結果", fmt)
        self.assertLess(fmt.index("個人加段的結果"), fmt.index("今天先做（建議）："))

    def test_incoming_report_has_slot(self):
        s = read(SKILLS, "buddyos-incoming", "SKILL.md")
        rep = s[s.index("## 回報"):]
        self.assertIn("個人加段的結果", rep)
        self.assertIn("有個人加段（開始前第 5 步）", rep)   # 排程跑的那一兩行也要帶

    def test_weekly_report_has_slot_and_slimming(self):
        s = read(SKILLS, "buddyos-weekly", "SKILL.md")
        step8 = section(s, "\n8. 整理成六段", "\n9. ")
        self.assertIn("**個人加段**（開始前第 4 步讀到才有）", step8)
        self.assertIn("個人加段寫了要寫的檔照加段", step8)
        step6 = section(s, "\n6. **規則瘦身**", "\n7. ")
        self.assertIn("**該搬去個人加段**", step6)


class WrapupDoesAddon(unittest.TestCase):
    """收工的加段兩版都漏做過：讀加段只是開始前一點不夠，要有自己的一步、回覆格式要有位置。"""

    @classmethod
    def setUpClass(cls):
        cls.s = read(SKILLS, "buddyos-wrapup", "SKILL.md")

    def test_start_step_points_to_5_5(self):
        before = section(self.s, "## 開始前", "## 做法")
        self.assertIn("到下面第 5.5 步做", before)

    def test_step_5_5_between_5_and_6(self):
        s = self.s
        i5 = s.index("\n5. 看有沒有重複做的事")
        i55 = s.index("\n5.5 **個人加段**")
        i6 = s.index("\n6. 回覆格式")
        self.assertLess(i5, i55)
        self.assertLess(i55, i6)
        step = s[i55:i6]
        self.assertIn("做完逐條對一次", step)      # 有幾條、做了幾條，少了補做
        self.assertIn("照實說哪條沒做、為什麼", step)

    def test_both_modes_do_it(self):
        self.assertIn("兩種模式第 1～5.5 步都照做", self.s)
        self.assertIn("第 5.5 步個人加段的結果兩種模式都要出現在回覆裡", self.s)

    def test_reply_templates_have_slot(self):
        fmt = section(self.s, "\n6. 回覆格式", "\n7. 問要不要寫日記")
        # 精簡一個、詳細兩個（18:00 前後）
        self.assertEqual(fmt.count("<個人加段的結果"), 3)
        self.assertIn("精簡模式也不省", fmt)
        self.assertIn("（含沒有個人加段）→ 只回一句道別", fmt)

    def test_question_order(self):
        self.assertIn("第 2 步沒做完的事 → 第 5.5 步個人加段要問的 → 第 5 步 skill", self.s)
        self.assertIn("第 2、5、5.5 步這次有問", self.s)


class RulesAndUpgrade(unittest.TestCase):
    def test_company_section(self):
        # 個人加段從 company.md 拆到 rules/personal.md，company.md 只留指路
        sec = read(SKILLS, "buddyos", "rules", "personal.md")
        for fname in ("morning.md", "incoming.md", "wrapup.md", "weekly-review.md"):
            self.assertIn("`%s`" % fname, sec)
        self.assertIn("不寫進 `AGENTS.md` 個人清單", sec)
        self.assertIn("buddyos-upgrade", sec)
        company = read(SKILLS, "buddyos", "rules", "company.md")
        self.assertIn("`personal.md`", company)
        self.assertNotIn("\n## 個人加段\n", company)

    def test_lesson_and_remember_know_the_place(self):
        self.assertIn("`000_Agent/workflows/personal/<流程>.md` — 只在早安", read(SKILLS, "buddyos-lesson", "SKILL.md"))
        self.assertIn("| 要早安、整理訊息、收工、每週回顧多做一段 |", read(SKILLS, "buddyos-remember", "SKILL.md"))

    def test_upgrade_item_17_asks_first(self):
        c = read(SKILLS, "buddyos-upgrade", "checklist.md")
        item = section(c, "## 17. 流程的個人加段搬出 AGENTS.md", "\n---\n")
        self.assertIn("預設不搬", item)
        self.assertIn("使用者說好 → 搬", item)
        self.assertIn("原文一字不改", item)
        self.assertIn("只是建議", item)
        sk = read(SKILLS, "buddyos-upgrade", "SKILL.md")
        self.assertIn("改使用者自己的檔（第 4、16、17、20 項）", sk)
        self.assertIn("第 17 項（流程的個人加段", sk)
        # 升級助理不列 ☑／☐ 清單、一次講一件：改驗這項有 ☐ 那句（講給使用者的話）
        self.assertIn("- **清單上怎麼寫**：`☐ ", item)

    def test_no_2_0_skill_names(self):
        # 測試本身（tests/）會寫「不該出現 buddyos-2」當檢查字串，不算（測試搬進 plugin 資料夾）
        skip = os.path.join(PLUGIN, "tests")
        for dp, _, fn in os.walk(PLUGIN):
            if dp == skip or dp.startswith(skip + os.sep):
                continue
            for f in fn:
                if f.endswith((".md", ".sh", ".py", ".json")):
                    with open(os.path.join(dp, f), encoding="utf-8", errors="replace") as fh:
                        self.assertNotIn("buddyos-2", fh.read(), os.path.join(dp, f))


class Template(unittest.TestCase):
    def test_readme_in_template(self):
        s = read(FILES, "000_Agent", "workflows", "personal", "README.md")
        for fname in ("morning.md", "incoming.md", "wrapup.md", "weekly-review.md"):
            self.assertIn("`%s`" % fname, s)
        self.assertIn("升級時會換新", s)
        self.assertIn("personal/README.md", read(FILES, "000_Agent", "workflows", "README.md"))
        self.assertIn("000_Agent/workflows/personal/<流程>.md", read(FILES, "AGENTS.md"))


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class InstallUpgrade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="buddyos-personal-")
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

    def test_install_then_upgrade(self):
        self.run_install("install")
        pdir = os.path.join(self.agent, "000_Agent", "workflows", "personal")
        readme = os.path.join(pdir, "README.md")
        self.assertTrue(os.path.isfile(readme), "新助理沒有 personal/README.md")
        # 舊助理：還沒有這份說明；使用者已經有自己的加段檔
        os.rename(readme, os.path.join(self.tmp, "old-readme.md"))
        mine = os.path.join(pdir, "morning.md")
        content = "# 早安：個人加段\n\n- 早安第一段放今天清單。\n"
        with open(mine, "w", encoding="utf-8") as f:
            f.write(content)
        out = self.run_install("upgrade")
        self.assertTrue(os.path.isfile(readme), "升級沒補上 personal/README.md：\n" + out[-1500:])
        self.assertEqual(read(mine), content, "升級動到使用者自己的加段檔")
        self.assertIn("RESULT: OK", self.run_install("check"))


if __name__ == "__main__":
    unittest.main()
