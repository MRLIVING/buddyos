#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""每週回顧在週一 10:45、記憶整理和 wiki 整理不再預設建排程的測試。

每週回顧排在週一第一次每小時日誌（10:30）之後，週日晚上的日誌已補好。
）：使用者建排程時不再建 memory-tidy-<代號>、wiki-lint-<代號>，
兩個 skill 留著，說「整理記憶」「整理 wiki」才跑。
檢查（只讀文字，不建任何排程）：
  1. buddyos-schedules 的預設時間：每週回顧 45 10 * * 1（Codex RRULE 對應），排在週一第一次日誌 10:30 之後；
     建的只有四個（每小時日誌、每週回顧、早安、整理訊息），不再建記憶整理、wiki 整理（Claude、Codex 都是）。
  2. 已建好的排程不自動改：升級檢查表第 5 項只對還是內建舊預設（0 9 * * 1）的列建議，使用者說好才改；
     不再列「補建記憶整理、wiki 整理」，使用者以前建的也不動。
  3. plugin 裡的說明不再寫舊時間（每週一 9 點回顧、每週一 10:00 wiki），升級段落提到舊預設的除外；
     也不再寫記憶整理週五 17:00、wiki 整理週一 11:45 是現在的預設（寫明 0.9.0～0.9.7、以前的除外）。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/schedules/test_weekly_time.py -v
"""
import os
import re
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
REPO = os.path.dirname(os.path.dirname(PLUGIN))  # toolkit 根目錄
SKILLS = os.path.join(PLUGIN, "skills")
SCHEDULES = os.path.join(SKILLS, "buddyos-schedules", "SKILL.md")
# 「自己加或改排程」「升級時…」「從舊助理搬過來」「Codex 路徑」「退路」拆在 references/，SKILL.md 原位置只留指路
SCHED_REFS = os.path.join(SKILLS, "buddyos-schedules", "references")
CHECKLIST = os.path.join(SKILLS, "buddyos-upgrade", "checklist.md")
UPGRADE = os.path.join(SKILLS, "buddyos-upgrade", "SKILL.md")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def ref(name):
    return read(os.path.join(SCHED_REFS, name))


def section(text, title):
    """取 `## title` 到下一個 `## ` 之間。"""
    start = text.index("## " + title)
    nxt = text.find("\n## ", start + 3)
    return text[start:nxt if nxt != -1 else len(text)]


def step_cron(text, task):
    """「步驟」裡 taskId 是 <task>-<代號> 那一步的 cronExpression。"""
    steps = section(text, "步驟")
    i = steps.index("`taskId`：`%s-<代號>`" % task)
    m = re.search(r"`cronExpression`：`([^`]+)`", steps[i:])
    return m.group(1)


def minutes(cron):
    """'45 10 * * 1' → (星期, 分鐘數)；只處理單一時間的週排程。"""
    mi, hr, _, _, dow = cron.split()
    return int(dow), int(hr) * 60 + int(mi)


class DefaultTimes(unittest.TestCase):
    def setUp(self):
        self.s = read(SCHEDULES)

    def test_weekly_review_1045(self):
        self.assertEqual(step_cron(self.s, "weekly-review"), "45 10 * * 1")
        self.assertIn("排在週一第一次日誌（10:30）之後，週日晚上的日誌已補好", self.s)
        # 日期、誰定的搬到 history.md
        self.assertIn("2026-11-01 維護者改：排在週一第一次日誌（10:30）之後，週日晚上的日誌已補好", ref("history.md"))

    def test_dependency_order(self):
        wd, weekly = minutes(step_cron(self.s, "weekly-review"))
        self.assertEqual(wd, 1)
        # 每小時日誌當天第一次 10:30（30 10-19 * * *）
        self.assertEqual(step_cron(self.s, "daily-log"), "30 10-19 * * *")
        self.assertGreater(weekly, 10 * 60 + 30, "每週回顧要在週一第一次日誌之後")
        # 早安照舊 08:30、整理訊息照舊平日 :50
        self.assertEqual(step_cron(self.s, "morning"), "30 8 * * *")
        self.assertEqual(step_cron(self.s, "incoming"), "50 8-18 * * 1-5")

    def test_no_tidy_lint_schedules(self):
        steps = section(self.s, "步驟")
        for task in ("memory-tidy", "wiki-lint"):
            self.assertNotIn("`taskId`：`%s-<代號>`" % task, self.s)
            self.assertNotIn("%s-<代號>" % task, steps)
        self.assertNotIn("7.6.", steps)
        self.assertNotIn("7.7.", steps)
        self.assertNotIn("六個", self.s)
        self.assertIn("四個 Routine", self.s.split("---")[1])  # description
        self.assertIn("下面四個排程", steps)
        self.assertIn("incoming-<代號>）`；沒有這行就在「上次回顧：」那行下面加一行", steps)
        self.assertNotIn("## 升級時補建記憶整理、wiki 整理", self.s)
        # 想定時跑的照「加一個新的」，觸發詞照樣能跑
        own = section(ref("custom-schedules.md"), "自己加或改排程")
        self.assertIn("記憶整理、wiki 整理預設不建排程", own)
        # 搬舊助理時，以前建的這兩個有的話一起關
        old = section(ref("from-old-agent.md"), "從舊助理搬過來")
        self.assertIn("有的話也一起看以前建的 `memory-tidy-`、`wiki-lint-`", old)

    def test_codex_rrule(self):
        codex = section(ref("codex-and-fallback.md"), "Codex 路徑")
        self.assertIn("RRULE `FREQ=WEEKLY;BYDAY=MO;BYHOUR=10;BYMINUTE=45`（每週一 10:45，對應 Claude 的 `45 10 * * 1`）", codex)
        self.assertNotIn("BYHOUR=9;BYMINUTE=0", codex)
        self.assertNotIn("BYHOUR=10;BYMINUTE=0", codex)
        self.assertNotIn("BYHOUR=11;BYMINUTE=45", codex)
        self.assertNotIn("BYDAY=FR", codex)
        self.assertNotIn("memory-tidy", codex)
        self.assertNotIn("wiki-lint", codex)
        self.assertIn("3. 建四個", codex)
        self.assertIn("確認四個都在", codex)
        self.assertIn("每週一早上 10 點 45 分整理上週做了什麼", codex)
        self.assertNotIn("11 點 45 分", codex)
        self.assertNotIn("下午 5 點", codex)

    def test_announcements(self):
        steps = section(self.s, "步驟")
        self.assertIn("「我幫你排好四個自動工作：", steps)
        self.assertIn("每週一早上 10 點 45 分整理上週做了什麼（每週回顧", steps)
        self.assertIn("「整理記憶」「整理 wiki」就好", steps)
        self.assertNotIn("11 點 45 分", steps)
        self.assertNotIn("下午 5 點", steps)
        self.assertNotIn("每週一早上 9 點", self.s)

    def test_upgrade_section_asks_first(self):
        self.assertNotIn("## 升級時改每週回顧、wiki 整理的時間", self.s)
        up = section(ref("upgrade-align.md"), "升級時改每週回顧的時間")
        self.assertIn("**不自動改，使用者說好才改**", up)
        self.assertIn("`0 9 * * 1` → 改成 `45 10 * * 1`", up)
        self.assertNotIn("45 11 * * 1", up)
        self.assertNotIn("wiki-lint", up)
        self.assertIn("不動", up)
        self.assertIn("**不刪**", up)
        self.assertIn("`prompt`、`description` 不動", up)


class UpgradeChecklist(unittest.TestCase):
    def setUp(self):
        c = read(CHECKLIST)
        self.item5 = c[c.index("## 5. 排程"):c.index("## 6.")]

    def test_item5_suggestion_only_old_default(self):
        item5 = self.item5
        self.assertIn("每週回顧時間改成 10:45 的建議", item5)
        self.assertIn("還是以前的內建預設 `0 9 * * 1`", item5)
        self.assertIn("**使用者說好才改**", item5)
        self.assertIn("是別的值（使用者自己改過）→ 不算，不列", item5)
        self.assertIn("升級時改每週回顧的時間", item5)
        self.assertIn("每週回顧還是舊的時間（每週一早上 9 點）", item5)
        self.assertNotIn("11:45", item5)
        self.assertNotIn("`0 10 * * 1`", item5)

    def test_item5_no_backfill(self):
        item5 = self.item5
        self.assertNotIn("☐（補建", item5)
        self.assertNotIn("補建兩個", item5)
        self.assertNotIn("我幫你補建", item5)
        self.assertNotIn("少了新排程", item5)
        self.assertNotIn("少了每週記憶整理", item5)
        self.assertNotIn("6 個", item5)
        self.assertIn("沒有 → 不列、不補建", item5)
        self.assertIn("使用者以前建好的 → 不列、不動、不刪", item5)

    def test_upgrade_skill_mentions(self):
        u = read(UPGRADE)
        self.assertIn("每週回顧改到週一 10:45 的建議，說好才改", u)
        self.assertNotIn("補建", u)
        self.assertNotIn("11:45", u)


class NoStaleTimes(unittest.TestCase):
    # 只有寫「以前的預設」的升級段落可以提到舊時間
    ALLOWED = {
        os.path.relpath(SCHEDULES, REPO),
        os.path.relpath(CHECKLIST, REPO),
        # 排程 skill 拆出去的升級段落、由來
        os.path.relpath(os.path.join(SCHED_REFS, "upgrade-align.md"), REPO),
        os.path.relpath(os.path.join(SCHED_REFS, "codex-and-fallback.md"), REPO),
        os.path.relpath(os.path.join(SCHED_REFS, "history.md"), REPO),
    }
    BAD = re.compile(r"週一 ?10:00|週一早上 ?9 點|週一 ?09:00|週一早上 10 點(?!半| 45)|`0 9 \* \* 1`|`0 10 \* \* 1`|BYHOUR=9;BYMINUTE=0")

    def test_plugin_text(self):
        bad = []
        for root, _, names in os.walk(PLUGIN):
            if "node_modules" in root:
                continue
            for n in names:
                if not n.endswith((".md", ".sh", ".json")):
                    continue
                p = os.path.join(root, n)
                rel = os.path.relpath(p, REPO)
                for i, line in enumerate(read(p).splitlines(), 1):
                    if not self.BAD.search(line):
                        continue
                    if rel in self.ALLOWED and ("以前" in line or "舊" in line):
                        continue
                    bad.append("%s:%d" % (rel, i))
        self.assertEqual(bad, [])

    # 記憶整理週五 17:00、wiki 整理週一 11:45 只能出現在寫明舊版（0.9.0～0.9.7、以前）的句子
    OLD_TIDY = re.compile(r"0 17 \* \* 5|45 11 \* \* 1|週五 ?17:00|週一 ?11:45|週五下午 5 點|11 點 45 分")

    def test_no_tidy_lint_default_times(self):
        bad = []
        for root, _, names in os.walk(PLUGIN):
            if "node_modules" in root or "evals" in root:
                continue
            for n in names:
                if not n.endswith((".md", ".sh", ".json")):
                    continue
                p = os.path.join(root, n)
                rel = os.path.relpath(p, REPO)
                for i, line in enumerate(read(p).splitlines(), 1):
                    if self.OLD_TIDY.search(line) and "0.9.0～0.9.7" not in line and "以前" not in line:
                        bad.append("%s:%d" % (rel, i))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
