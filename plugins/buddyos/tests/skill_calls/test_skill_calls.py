#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""誰叫誰、矛盾檢查的測試。

2026-11-01 事故：buddyos-meeting 第 8 步寫「人名照 buddyos-names 對」，但 buddyos-names 的 description
「不適用」寫了「建會議或找受邀人 email（buddyos-meeting）」，助理建會議時沒叫它、直接拿 Chat 群組成員對人。
檢查：
  1. 現在的 plugin 沒有矛盾，plugins/buddyos/docs/skill-calls.md 是最新的（不是就重產：python3 plugins/buddyos/scripts/skill_calls.py --write）。
  2. 舊反例抓得到：把 buddyos-names 換回 0.9.6 那份（fixtures/），一定要抓到 meeting → names 的矛盾。
  3. 看過不算矛盾的那幾組，B 的不適用多一句提到 A 就要再抓出來。
  4. 「X skill 第 N 步叫你來」不算叫。
  5. 這次改的幾處：meeting 第 8 步獨立「把名字對到人」、回報「查過」寫三層、找 email 順序不變；
     names 的不適用只排除找 email、借會議室、建行事曆；buddyos 開場讀的檔寫從家算起的完整路徑；
     remember 寫人名對照照 names 第 4 節；打包程式會跑這個檢查。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/skill_calls/test_skill_calls.py -v
"""
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))  # plugins/buddyos（scripts/、docs/ 都在這底下）
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
import skill_calls  # noqa: E402

SKILLS = os.path.join(PLUGIN, "skills")
OLD_NAMES = os.path.join(HERE, "fixtures", "buddyos-names-0.9.6-SKILL.md")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(p, s):
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def copy_skills():
    tmp = tempfile.mkdtemp(prefix="skill-calls-")
    dst = os.path.join(tmp, "skills")
    shutil.copytree(SKILLS, dst)
    return tmp, dst


def description(path):
    m = re.search(r"^description:\s*(.*)$", read(path), re.M)
    return m.group(1)


class Current(unittest.TestCase):
    def test_no_conflicts(self):
        calls, excludes = skill_calls.scan(SKILLS)
        bad = skill_calls.conflicts(calls, excludes)
        self.assertEqual(bad, [], "有矛盾：%s" % [(a, b) for a, b, *_ in bad])

    def test_meeting_calls_names(self):
        calls, _ = skill_calls.scan(SKILLS)
        self.assertIn(("buddyos-meeting", "buddyos-names"), calls)

    def test_doc_up_to_date(self):
        calls, excludes = skill_calls.scan(SKILLS)
        want = skill_calls.render(calls, excludes, SKILLS)
        doc = os.path.join(PLUGIN, "docs", "skill-calls.md")
        if not os.path.isfile(doc):
            self.assertTrue(want.strip())      # 這個版本不帶 docs/（pack/company-files.txt），能重產就好
            self.skipTest("這個版本不帶 docs/skill-calls.md，要的話跑 skill_calls.py --write 重產")
        have = read(doc)
        self.assertEqual(have, want, "plugins/buddyos/docs/skill-calls.md 不是最新的，跑 python3 plugins/buddyos/scripts/skill_calls.py --write")

    def test_cli_exit_code(self):
        self.assertEqual(skill_calls.main(["--quiet"]), 0)

    def test_called_by_is_not_a_call(self):
        # meeting 寫「buddyos-incoming skill 第 4 步……叫你來的時候」是講誰叫它，不是它叫 incoming
        calls, _ = skill_calls.scan(SKILLS)
        self.assertNotIn(("buddyos-meeting", "buddyos-incoming"), calls)
        self.assertIn(("buddyos-incoming", "buddyos-meeting"), calls)


class OldCounterexample(unittest.TestCase):
    def setUp(self):
        self.tmp, self.skills = copy_skills()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_old_names_is_caught(self):
        shutil.copyfile(OLD_NAMES, os.path.join(self.skills, "buddyos-names", "SKILL.md"))
        calls, excludes = skill_calls.scan(self.skills)
        bad = skill_calls.conflicts(calls, excludes)
        pairs = [(a, b) for a, b, *_ in bad]
        self.assertIn(("buddyos-meeting", "buddyos-names"), pairs)
        clauses = [c for a, b, _, ex, _ in bad if (a, b) == ("buddyos-meeting", "buddyos-names") for _, c in ex]
        self.assertIn("建會議或找受邀人 email（buddyos-meeting）", clauses)
        self.assertEqual(skill_calls.main(["--quiet", "--skills", self.skills]), 1)

    def test_extra_exclusion_refails(self):
        # 看過不算的那組，B 多一句把 A 整個排除 → 要再抓出來
        p = os.path.join(self.skills, "buddyos-names", "SKILL.md")
        s = read(p).replace("不適用：找 email、借會議室、建行事曆（歸 buddyos-meeting）、",
                            "不適用：找 email、借會議室、建行事曆（歸 buddyos-meeting）、建會議（buddyos-meeting）、", 1)
        write(p, s)
        calls, excludes = skill_calls.scan(self.skills)
        pairs = [(a, b) for a, b, *_ in skill_calls.conflicts(calls, excludes)]
        self.assertIn(("buddyos-meeting", "buddyos-names"), pairs)

    def test_new_unreviewed_conflict_is_caught(self):
        # 任意一組新的：todo 的不適用寫了叫它的 remember
        p = os.path.join(self.skills, "buddyos-todo", "SKILL.md")
        s = read(p)
        s = re.sub(r"^(description:.*)$", lambda m: m.group(1) + " 不適用：記東西（buddyos-remember）。", s, count=1, flags=re.M)
        write(p, s)
        calls, excludes = skill_calls.scan(self.skills)
        pairs = [(a, b) for a, b, *_ in skill_calls.conflicts(calls, excludes)]
        self.assertIn(("buddyos-remember", "buddyos-todo"), pairs)


def pack():
    import json
    return json.loads(read(os.path.join(PLUGIN, "pack", "pack.json")))


class ThisFix(unittest.TestCase):
    def test_meeting_step8_names(self):
        # 人員表那一層照 pack.json 的 people_directory：有寫就先查人員表，沒寫就只讀個人對照。兩種都要叫 buddyos-names、讀個人對照、對不上標待確認。
        s = read(os.path.join(SKILLS, "buddyos-meeting", "SKILL.md"))
        i8 = s.index("### 8. 把名字對到人")
        i9 = s.index("### 9. 受邀人")
        i10 = s.index("### 11. 回報")
        self.assertLess(i8, i9)
        self.assertLess(i9, i10)
        step8 = s[i8:i9]
        for k in ("buddyos-names", "200_Reference/人名對照.md", "待確認", "個人對照"):
            self.assertIn(k, step8)
        report = s[i10:]
        line = [l for l in report.split("\n") if l.startswith("查過：")][0]
        self.assertIn("個人對照", line)
        pd = pack().get("people_directory")
        if pd:
            for k in ("people_file", "typo_file"):
                self.assertIn(pd[k], step8)
            self.assertLess(step8.index(pd["people_file"]), step8.index("個人對照：`200_Reference/人名對照.md`"))
        else:
            self.assertNotIn("組織人員表", step8)
            self.assertNotIn("共用誤植對照", step8)
            self.assertNotIn("組織人員表", line)
            self.assertIn("沒有設定組織的人員表", step8)

    def test_meeting_email_order_unchanged(self):
        s = read(os.path.join(SKILLS, "buddyos-meeting", "SKILL.md"))
        step9 = s[s.index("### 9. 受邀人"):s.index("### 10. 寄出後收掉相關待辦")]
        order = ["同類會議的 `attendees`", "主人給的資料", "Chat 群組的成員名單", "組織通訊錄連接器"]
        pos = [step9.index(k) for k in order]
        self.assertEqual(pos, sorted(pos))

    def test_names_exclusion_narrowed(self):
        p = os.path.join(SKILLS, "buddyos-names", "SKILL.md")
        d = description(p)
        tail = d[d.index("不適用："):]
        self.assertIn("找 email、借會議室、建行事曆（歸 buddyos-meeting）", tail)
        self.assertNotIn("建會議或找受邀人", d)
        self.assertIn("建會議時主人用綽號、英文名、只叫名字", d)
        body = read(p).split("\n---", 1)[1]
        self.assertIn("不適用：找 email、借會議室、建行事曆（歸 buddyos-meeting）", body)
        self.assertIn("建會議時也用", body)

    def test_home_relative_paths(self):
        s = read(os.path.join(SKILLS, "buddyos", "SKILL.md"))
        for k in ("`<家>/000_Agent/profile/user.md`", "`<家>/000_Agent/profile/soul.md`",
                  "`<家>/000_Agent/memory/MEMORY.md`", "`<家>/AGENTS.md`"):
            self.assertIn(k, s)
        a = read(os.path.join(PLUGIN, "agents", "buddyos.md"))
        self.assertIn("`<家>/000_Agent/profile/user.md`", a)
        # plugin 裡不再有「<家> 裡的 xxx.md」「家裡的 user.md」這種沒寫子路徑的讀法
        bad = []
        for dp, _, fn in os.walk(PLUGIN):
            if "node_modules" in dp:
                continue
            for f in fn:
                if not f.endswith(".md"):
                    continue
                t = read(os.path.join(dp, f))
                for pat in (r"`<家>`\s*裡的\s*(user|soul|MEMORY)\.md", r"家裡的\s*(user|soul|MEMORY)\.md"):
                    if re.search(pat, t):
                        bad.append(os.path.relpath(os.path.join(dp, f), PLUGIN))
        self.assertEqual(bad, [])
        # 不寫任何人的絕對路徑
        self.assertNotRegex(s, r"/Users/")

    def test_remember_points_to_names_section4(self):
        s = read(os.path.join(SKILLS, "buddyos-remember", "SKILL.md"))
        # 有 people_directory：先查組織人員表；沒有：先讀個人對照
        first = "先查組織人員表、已有的不抄" if pack().get("people_directory") else "先讀個人對照、已有的不重記"
        phrase = "照 `buddyos-names` 第 4 節的寫法（%s、專案分工寫專案名片）" % first
        self.assertIn(phrase, s)
        # 派助理 agent 記的情況也交代
        self.assertIn("交代時多寫一句「照 buddyos-names 第 4 節的寫法記（%s、專案分工寫專案名片）」" % first, s)
        self.assertIn("你是被派來記的助理 agent 也一樣照做", s)
        if not pack().get("people_directory"):
            self.assertNotIn("組織人員表", s)

    def test_meeting_closes_todo_after_sending(self):
        s = read(os.path.join(SKILLS, "buddyos-meeting", "SKILL.md"))
        i9, i10, i11 = (s.index("### 9. 受邀人"), s.index("### 10. 寄出後收掉相關待辦"), s.index("### 11. 回報"))
        self.assertLess(i9, i10)
        self.assertLess(i10, i11)
        step10 = s[i10:i11]
        for k in ("todo.py find --source", "todo.py list --json", "已建會議並寄出邀請：<標題>",
                  "todo.py done", "**不動**", "buddyos-todo` 第 2 節"):
            self.assertIn(k, step10)
        report = s[i11:]
        self.assertIn("待辦：<收掉 <檔名>／沒有相關待辦／有 N 件拿不準", report)
        # 草稿模式不做
        self.assertIn("| 第 10 步「寄出後收掉相關待辦」 | 做 | 不做（沒寄出） |", s)

    def test_incoming_checks_before_claiming_status(self):
        s = read(os.path.join(SKILLS, "buddyos-incoming", "SKILL.md"))
        step3 = s[s.index("### 3. 逐則判斷"):s.index("### 4. 交辦")]
        for k in ("查證主人做了沒", "search_events", "list_events", "［草稿］」的不算", "in:sent",
                  "行事曆沒查（沒接）", "沒查的不寫成狀態", "基本規矩 8", "note` 寫證據"):
            self.assertIn(k, step3)
        step4 = s[s.index("### 4. 交辦"):s.index("### 5. 寫紀錄")]
        for k in ("把補充寫進既有的［待確認］待辦前", "證據明確", "todo.py done", "證據不明確",
                  "看起來可能已做（證據：…），等主人確認", "**不 done**", "accepted"):
            self.assertIn(k, step4)
        self.assertNotIn("還沒看到邀請發出」這類狀態", step3)

    def test_build_runs_check(self):
        p = os.path.join(PLUGIN, "scripts", "build-dev-package.sh")
        if not os.path.isfile(p):
            self.skipTest("這個版本不帶組織測試包的打包程式（pack/company-files.txt）")
        s = read(p)
        self.assertIn("skill_calls.py", s)


if __name__ == "__main__":
    unittest.main()
