#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""一次性提醒的文字檢查。

主人說「週四三點提醒我打給廠商」→ 記一筆待辦＋建一個只跑一次的提醒排程，兩邊互相註明；建不了就在待辦註明「提醒排程沒建」。
buddyos-remember、buddyos-todo 都指到 buddyos-schedules 的「一次性提醒」那段，這裡檢查三處說法一致：
  1. buddyos-schedules 有「一次性提醒」段：用 fireAt、不用 cron；taskId remind-<MMDD>-<HHMM>-<代號>；
     prompt 會先看待辦做完沒（含 archive/）、只讀；建完列一次確認；互相註明；MEMORY.md「排程：」不加；
     退路寫「提醒排程沒建」、Codex 一律走退路；跑完自己停用、不刪。
  2. remember、todo 指到那段、寫「提醒排程沒建」。
  3. 範本權限檔放行 create_scheduled_task（建提醒不跳允許視窗的說法有根據）。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/schedules/test_one_time_reminder.py -v
"""
import json
import os
import re
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
SKILLS = os.path.join(PLUGIN, "skills")
SCHEDULES = os.path.join(SKILLS, "buddyos-schedules", "SKILL.md")
REMINDER = os.path.join(SKILLS, "buddyos-schedules", "references", "one-time-reminder.md")  # 一次性提醒拆到這裡
REMEMBER = os.path.join(SKILLS, "buddyos-remember", "SKILL.md")
TODO = os.path.join(SKILLS, "buddyos-todo", "SKILL.md")
AGENT = os.path.join(PLUGIN, "agents", "buddyos.md")
SETTINGS = os.path.join(SKILLS, "buddyos-create", "scripts", "settings.json")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def section(s, head):
    i = s.index(head)
    j = s.find("\n## ", i + len(head))
    return s[i:] if j < 0 else s[i:j]


class OneTimeReminder(unittest.TestCase):
    def setUp(self):
        self.s = read(SCHEDULES)
        self.sec = section(read(REMINDER), "## 一次性提醒")
        # SKILL.md 原位置留指路
        self.assertIn("references/one-time-reminder.md", section(self.s, "## 一次性提醒"))

    def test_description_and_when(self):
        head = self.s.split("---")[1]
        self.assertIn("只跑一次的提醒", head)
        self.assertIn("一次性提醒」那段", self.s[: self.s.index("## 步驟")])

    def test_fire_at_not_cron(self):
        self.assertIn("`fireAt`", self.sec)
        self.assertIn("不用 `cronExpression`", self.sec)
        self.assertIn("+08:00", self.sec)
        self.assertIn("date +%F", self.sec)

    def test_task_id_and_title(self):
        self.assertIn("remind-<MMDD>-<HHMM>-<代號>", self.sec)
        self.assertIn("提醒：<待辦標題>（<助理名字>）", self.sec)

    def test_reads_pointer_first(self):
        self.assertIn("000_Agent/workflows/schedules.md", self.sec)

    def test_prompt_checks_done_and_read_only(self):
        block = re.search(r"```\n(.*?)```", self.sec, re.S).group(1)
        for k in ("<位置>/AGENTS.md", "<位置>/<待辦檔>", "archive/", "已經做完", "只讀", "不發 Chat", "不寄信"):
            self.assertIn(k, block)
        # prompt 會原樣寫進排程，不能有給人看的標記
        self.assertNotIn("⏸️", block)
        self.assertNotIn("待驗", block)

    def test_confirm_and_cross_reference(self):
        self.assertIn("list_scheduled_tasks", self.sec)
        self.assertIn("- 提醒排程：<taskId>", self.sec)
        self.assertIn("一次性提醒不加進去", self.sec)

    def test_fallback_and_codex(self):
        self.assertIn("- 提醒排程沒建（", self.sec)
        self.assertIn("不換方法繞過", self.sec)
        self.assertIn("Codex", self.sec)
        self.assertIn("一律照這一步走退路", self.sec)

    def test_after_run(self):
        self.assertIn("自己停用", self.sec)
        self.assertIn("enabled: false", self.sec)
        self.assertNotIn("delete_scheduled_task`）。", self.sec.replace("不用 `delete_scheduled_task`", ""))

    def test_remember_and_todo_point_here(self):
        for p in (REMEMBER, TODO, AGENT):
            t = read(p)
            self.assertIn("「一次性提醒」那段", t, p)
            self.assertIn("提醒排程沒建", t, p)
            self.assertIn("只跑一次的提醒排程", t, p)

    def test_settings_allow_create(self):
        d = json.loads(read(SETTINGS))
        allow = d["permissions"]["allow"]
        self.assertIn("mcp__scheduled-tasks__create_scheduled_task", allow)
        self.assertNotIn("mcp__scheduled-tasks__update_scheduled_task", allow)
        self.assertIn("不會跳允許視窗", self.sec)


if __name__ == "__main__":
    unittest.main()
