#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""每小時日誌的「有沒有新對話」程式 has-new.sh、和預設時段 10～19 的測試。

受測的是範本裡的 files/000_Agent/scripts/daily-log/has-new.sh（使用者助理資料夾裡跑的那支），做三件事：
  1. 在暫存資料夾假造 ~/.claude/projects、~/.codex/sessions 的對話紀錄，直接跑 has-new.sh，看
     NONE／RUN 判斷、清單內容、.last-log 有沒有更新、NONE 時有沒有補推備份；
     判斷要跟 buddyos-daily-log 第 4 步一致：跳過排程自己跑的（<scheduled-task）、子代理、
     別的助理資料夾（它或往上任何一層同時有 000_Agent/ 和 .buddyos.env）的對話。
  2. 文字檢查：指路檔第 0 步、skill「開始前」第 0 點、settings.json 範本放行／禁止改寫、
     install.sh 固定檔與必要檔清單、預設時段 30 10-19 * * *、升級檢查表「使用者說好才改」。
  3. 在暫存資料夾跑 install.sh install／upgrade：新助理有 has-new.sh 和放行規則；
     舊助理（沒有這支、settings.json 是舊的）升級後補上。
只在暫存資料夾跑（HOME 也換成暫存的），不碰真的 ~/.claude、~/.codex、~/.buddyos。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/daily_log/test_has_new.py -v
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
REPO = os.path.dirname(os.path.dirname(PLUGIN))  # toolkit 根目錄
SKILLS = os.path.join(PLUGIN, "skills")
CREATE = os.path.join(SKILLS, "buddyos-create")
FILES = os.path.join(CREATE, "files")
HAS_NEW = os.path.join(FILES, "000_Agent", "scripts", "daily-log", "has-new.sh")
POINTER = os.path.join(FILES, "000_Agent", "workflows", "daily-log.md")
DAILY_LOG = os.path.join(SKILLS, "buddyos-daily-log", "SKILL.md")
SCHEDULES = os.path.join(SKILLS, "buddyos-schedules", "SKILL.md")
CHECKLIST = os.path.join(SKILLS, "buddyos-upgrade", "checklist.md")
SETTINGS = os.path.join(CREATE, "scripts", "settings.json")
INSTALL = os.path.join(CREATE, "scripts", "install.sh")
REL = "000_Agent/scripts/daily-log/has-new.sh"


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write_jsonl(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for obj in lines:
            f.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")


def make_home(path):
    os.makedirs(os.path.join(path, "000_Agent"), exist_ok=True)
    with open(os.path.join(path, ".buddyos.env"), "w", encoding="utf-8") as f:
        f.write("TEMPLATE_VERSION=0.9.5\n")


def claude_conv(cwd, text="幫我整理報價"):
    return [{"type": "user", "cwd": cwd, "timestamp": "2026-11-01T02:00:00Z",
             "message": {"role": "user", "content": text}}]


class RuleText(unittest.TestCase):
    def test_script_header_and_no_trial_names(self):
        s = read(HAS_NEW)
        self.assertTrue(s.startswith("#!/bin/bash"))
        for p in (HAS_NEW, POINTER, DAILY_LOG):
            t = read(p)
            self.assertNotIn("buddyos-2", t, p)
            self.assertNotIn("2.0", t, p)

    def test_pointer_step0(self):
        s = read(POINTER)
        self.assertIn('0. **先跑程式看有沒有新對話**', s)
        self.assertIn('bash 000_Agent/scripts/daily-log/has-new.sh "<位置>"', s)
        self.assertLess(s.index("0. **"), s.index("1. Claude"))
        self.assertIn("buddyos:buddyos-daily-log", s)
        self.assertNotIn("buddyos-dev", s)  # 正式版不寫測試版名字（測試包打包時才換）

    def test_skill_step0_before_company_rules(self):
        s = read(DAILY_LOG)
        self.assertIn('bash 000_Agent/scripts/daily-log/has-new.sh "<位置>"', s)
        i0 = s.index("0. **第一件事：跑「有沒有新對話」程式")
        i1 = s.index("1. 這場對話還沒讀過基本規矩")
        self.assertLess(i0, i1)
        self.assertIn("`NONE`", s)
        self.assertIn("`RUN`", s)
        self.assertIn("has-new.sh` 是同一套", s)

    def test_settings_allow_and_deny(self):
        j = json.loads(read(SETTINGS))
        allow, deny = j["permissions"]["allow"], j["permissions"]["deny"]
        self.assertIn("Bash(bash %s)" % REL, allow)
        self.assertIn("Bash(bash %s *)" % REL, allow)
        self.assertIn("Edit(%s)" % REL, deny)
        self.assertIn("Write(%s)" % REL, deny)

    def test_install_lists(self):
        s = read(INSTALL)
        fixed = s.split('FIXED_LIST="', 1)[1].split('"', 1)[0]
        req = s.split('REQUIRED_LIST="', 1)[1].split('"', 1)[0]
        self.assertIn(REL, fixed.split())
        self.assertIn(REL, req.split())

    def test_default_slot_10_19(self):
        # 排程 skill 拆成 SKILL.md＋references/（Codex 路徑、升級對齊、由來 history.md），一起看
        d = os.path.join(os.path.dirname(SCHEDULES), "references")
        s = read(SCHEDULES) + "".join(read(os.path.join(d, n)) for n in sorted(os.listdir(d)))
        self.assertIn("`cronExpression`：`30 10-19 * * *`（每天 10:30～19:30", s)
        self.assertIn("2026-11-01 維護者改成 10～19，為了省使用者的用量額度", s)
        self.assertNotIn("2026-10-30 維護者定", s)
        self.assertIn("BYHOUR=10,11,12,13,14,15,16,17,18,19;BYMINUTE=30", s)
        self.assertNotIn("BYHOUR=8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23", s)
        # 早安照舊 08:30，不跟日誌綁
        self.assertIn("`cronExpression`：`30 8 * * *`（每天 08:30", s)
        # 已建好的排程不自動改
        self.assertIn("**使用者說好才改**", s)
        self.assertIn("`30 8-23 * * *`、`30 8-19 * * 1-5`、`30 * * * *`", s)

    def test_upgrade_checklist_suggests_only(self):
        s = read(CHECKLIST)
        self.assertIn("每小時日誌時段改成 10～19 的建議", s)
        self.assertIn("**使用者說好才改**", s)
        self.assertIn("`30 8-23 * * *`", s)

    def test_no_stale_8_23_default(self):
        bad = []
        for root, _, names in os.walk(SKILLS):
            for n in names:
                if not n.endswith(".md"):
                    continue
                p = os.path.join(root, n)
                for i, line in enumerate(read(p).splitlines(), 1):
                    if re.search(r"新版改成每天早上 8 點半|每天早上 8 點半到晚上 11 點半每小時|08:30～23:30，半夜|改成 `30 8-23", line):
                        bad.append("%s:%d" % (os.path.relpath(p, REPO), i))
        self.assertEqual(bad, [])


class HasNew(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="buddyos-has-new."))
        self.home = os.path.join(self.tmp, "home")
        self.loc = os.path.join(self.tmp, "Agent", "my-agent")
        self.other = os.path.join(self.tmp, "Agent", "my-agent9")
        self.proj = os.path.join(self.tmp, "work", "site")
        for d in (self.home, self.proj):
            os.makedirs(d)
        make_home(self.loc)
        make_home(self.other)
        self.log = os.path.join(self.loc, "000_Agent", "memory", "daily")
        os.makedirs(self.log)
        self.projects = os.path.join(self.home, ".claude", "projects")
        os.makedirs(self.projects)
        self.env = dict(os.environ, HOME=self.home)
        # 上次整理到：今天、一分鐘前
        self.set_last_log(time.time() - 60)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def set_last_log(self, ts):
        p = os.path.join(self.log, ".last-log")
        with open(p, "w") as f:
            f.write("2026-11-01T00:00:00Z\n")
        os.utime(p, (ts, ts))

    def conv(self, folder, name, lines):
        p = os.path.join(self.projects, folder, name)
        write_jsonl(p, lines)
        return p

    def run_sh(self, *args):
        r = subprocess.run(["bash", HAS_NEW] + list(args), env=self.env, cwd=self.loc,
                           capture_output=True, text=True, timeout=60)
        return r

    def run_ok(self):
        r = self.run_sh(self.loc)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = r.stdout.splitlines()
        return lines[0], lines[1:]

    def test_no_conversation_is_none_and_updates_last_log(self):
        before = os.path.getmtime(os.path.join(self.log, ".last-log"))
        head, rest = self.run_ok()
        self.assertTrue(head.startswith("NONE"), head)
        self.assertEqual(rest, [])
        new = read(os.path.join(self.log, ".last-log.new"))
        self.assertEqual(read(os.path.join(self.log, ".last-log")), new)
        self.assertGreater(os.path.getmtime(os.path.join(self.log, ".last-log")), before)

    def test_own_conversation_is_run(self):
        f = self.conv("-own", "aaaa1111.jsonl", claude_conv(self.loc))
        head, rest = self.run_ok()
        self.assertTrue(head.startswith("RUN 新對話檔 1 個"), head)
        self.assertIn("今天第一次跑：否", head)
        self.assertEqual(rest, ["%s\t%s" % (f, self.loc)])
        # RUN 時 .last-log 不動（由 skill 第 11 步更新）
        self.assertNotEqual(read(os.path.join(self.log, ".last-log")),
                            read(os.path.join(self.log, ".last-log.new")))

    def test_utf8_locale_first_run_flag(self):
        # Mac 內建 bash 3.2 在 UTF-8 locale（使用者平常的環境）會把緊接在變數名後的中文位元組當成變數名的一部分，
        # 「$FIRST（」就變成空字串、還吃掉半個中文字（試做版的寫法；skill 讀不到「是／否」），所以要寫 ${FIRST}
        self.env = dict(self.env, LC_ALL="en_US.UTF-8", LANG="en_US.UTF-8")
        self.set_last_log(time.time() - 2 * 86400)
        r = self.run_sh(self.loc)
        out = r.stdout.encode("utf-8", "surrogateescape") if isinstance(r.stdout, str) else r.stdout
        self.assertIn("今天第一次跑：是（上次那天：".encode("utf-8"), out)

    def test_own_subfolder_and_other_project_listed(self):
        sub = os.path.join(self.loc, "400_Project")
        os.makedirs(sub)
        self.conv("-own-sub", "b.jsonl", claude_conv(sub))
        self.conv("-proj", "c.jsonl", claude_conv(self.proj))
        head, rest = self.run_ok()
        self.assertTrue(head.startswith("RUN 新對話檔 2 個"), head)
        cwds = sorted(l.split("\t")[1] for l in rest)
        self.assertEqual(cwds, sorted([sub, self.proj]))

    def test_scheduled_task_skipped(self):
        self.conv("-own", "s.jsonl", claude_conv(self.loc, "<scheduled-task name=\"daily-log-my-agent\">做日誌"))
        head, _ = self.run_ok()
        self.assertTrue(head.startswith("NONE"), head)

    def test_other_agent_folder_skipped(self):
        self.conv("-other", "o.jsonl", claude_conv(self.other))
        deep = os.path.join(self.other, "400_Project", "x")
        os.makedirs(deep)
        self.conv("-other-deep", "o2.jsonl", claude_conv(deep))
        head, _ = self.run_ok()
        self.assertTrue(head.startswith("NONE"), head)

    def test_sibling_prefix_is_other_agent_not_own(self):
        # my-agent9 名字開頭跟 my-agent 一樣，但不是自己底下
        self.conv("-other", "o.jsonl", claude_conv(self.other))
        self.conv("-own", "a.jsonl", claude_conv(self.loc))
        head, rest = self.run_ok()
        self.assertTrue(head.startswith("RUN 新對話檔 1 個"), head)
        self.assertEqual([l.split("\t")[1] for l in rest], [self.loc])

    # R5：Windows 的對話紀錄 cwd 是反斜線寫法（JSON 裡是 C:\\Users\\...），pwd／LOC 是 /c/Users/...。
    # 沒 Windows 實機：用這台的暫存路徑換成反斜線模擬；盤符的部分用 --norm-path 直接驗。
    def test_windows_backslash_cwd_own_listed(self):
        # 修之前：dirname 對沒有 / 的路徑回「.」＝排程所在的助理資料夾 → 自己的對話被當成別的助理、印 NONE
        win = self.loc.replace("/", "\\")
        f = self.conv("-own", "w1.jsonl", claude_conv(win))
        head, rest = self.run_ok()
        self.assertTrue(head.startswith("RUN 新對話檔 1 個"), head)
        self.assertEqual(rest, ["%s\t%s" % (f, win.replace("\\", "\\\\"))])

    def test_windows_backslash_cwd_other_agent_skipped(self):
        deep = os.path.join(self.other, "400_Project", "x")
        os.makedirs(deep)
        self.conv("-other", "w2.jsonl", claude_conv(self.other.replace("/", "\\")))
        self.conv("-other-deep", "w3.jsonl", claude_conv(deep.replace("/", "\\") + "\\"))
        head, _ = self.run_ok()
        self.assertTrue(head.startswith("NONE"), head)

    def test_windows_unknown_drive_path_terminates(self):
        # 不存在的 Windows 路徑（例：D:\\work\\site）照一般專案列出，不卡住
        self.conv("-proj", "w4.jsonl", claude_conv("D:\\work\\site"))
        head, rest = self.run_ok()
        self.assertTrue(head.startswith("RUN 新對話檔 1 個"), head)

    def test_norm_path_drive_letter_and_slashes(self):
        cases = {
            "C:\\Users\\amy\\Agent": "/c/Users/amy/Agent",
            "c:\\Users\\amy\\Agent\\": "/c/Users/amy/Agent",
            "C:\\\\Users\\\\amy": "/c/Users/amy",       # JSON 跳脫後的兩個反斜線
            "C:/Users/amy/": "/c/Users/amy",
            "/c/Users/amy": "/c/Users/amy",
            "/Users/xiaoming/Agent/my agent": "/Users/xiaoming/Agent/my agent",
        }
        for src, want in cases.items():
            r = subprocess.run(["bash", HAS_NEW, "--norm-path", src], capture_output=True, text=True, timeout=10)
            self.assertEqual(r.stdout.strip(), want, src)

    def test_half_home_is_not_agent(self):
        half = os.path.join(self.tmp, "half")
        os.makedirs(os.path.join(half, "000_Agent"))  # 只有 000_Agent、沒有身分牌 → 一般資料夾
        self.conv("-half", "h.jsonl", claude_conv(half))
        head, rest = self.run_ok()
        self.assertTrue(head.startswith("RUN 新對話檔 1 個"), head)
        self.assertEqual(rest[0].split("\t")[1], half)

    def test_subagent_and_old_files_skipped(self):
        write_jsonl(os.path.join(self.projects, "-own", "aaaa", "subagents", "agent-1.jsonl"),
                    claude_conv(self.loc))
        old = self.conv("-own", "old.jsonl", claude_conv(self.loc))
        t = time.time() - 3600
        os.utime(old, (t, t))
        head, _ = self.run_ok()
        self.assertTrue(head.startswith("NONE"), head)

    def test_first_run_today_is_run_even_without_conversation(self):
        self.set_last_log(time.time() - 2 * 86400)
        head, rest = self.run_ok()
        self.assertTrue(head.startswith("RUN 新對話檔 0 個"), head)
        self.assertIn("今天第一次跑：是", head)
        self.assertEqual(rest, [])

    def test_no_last_log_starts_today(self):
        os.rename(os.path.join(self.log, ".last-log"), os.path.join(self.tmp, "gone"))
        head, _ = self.run_ok()
        # 沒有 .last-log → 從今天 00:00 算，不算「今天第一次跑」、沒對話就 NONE
        self.assertTrue(head.startswith("NONE"), head)
        self.assertTrue(os.path.isfile(os.path.join(self.log, ".last-log")))

    def test_codex_sessions(self):
        base = os.path.join(self.home, ".codex", "sessions", "2026", "11", "01")

        def meta(name, cwd, src):
            write_jsonl(os.path.join(base, name), [{"type": "session_meta", "payload": {
                "cwd": cwd, "thread_source": src}}])
        meta("auto.jsonl", self.loc, "automation")
        meta("sub.jsonl", self.loc, "subagent")
        meta("other.jsonl", self.other, "user")
        meta("mine.jsonl", self.loc, "user")
        head, rest = self.run_ok()
        self.assertTrue(head.startswith("RUN 新對話檔 1 個"), head)
        self.assertTrue(rest[0].endswith("mine.jsonl\t" + self.loc), rest)

    def test_none_runs_backup_when_git(self):
        os.makedirs(os.path.join(self.loc, ".git"))
        scripts = os.path.join(self.loc, "000_Agent", "scripts")
        os.makedirs(scripts, exist_ok=True)
        marker = os.path.join(self.tmp, "backup-ran")
        with open(os.path.join(scripts, "backup.sh"), "w") as f:
            f.write('#!/bin/bash\n[ $# -eq 0 ] && pwd > "%s"\n' % marker)
        head, _ = self.run_ok()
        self.assertTrue(head.startswith("NONE"), head)
        self.assertEqual(read(marker).strip(), self.loc)

    def test_run_does_not_backup(self):
        os.makedirs(os.path.join(self.loc, ".git"))
        scripts = os.path.join(self.loc, "000_Agent", "scripts")
        os.makedirs(scripts, exist_ok=True)
        marker = os.path.join(self.tmp, "backup-ran")
        with open(os.path.join(scripts, "backup.sh"), "w") as f:
            f.write('#!/bin/bash\ntouch "%s"\n' % marker)
        self.conv("-own", "a.jsonl", claude_conv(self.loc))
        head, _ = self.run_ok()
        self.assertTrue(head.startswith("RUN"), head)
        self.assertFalse(os.path.exists(marker))

    def test_default_location_is_pwd(self):
        r = subprocess.run(["bash", HAS_NEW], env=self.env, cwd=self.loc,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(r.stdout.startswith("NONE"), r.stdout)

    def test_not_agent_folder_is_error(self):
        r = self.run_sh(self.proj)
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith("ERROR"), r.stdout)


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class InstallUpgrade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="buddyos-has-new-inst.")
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

    def test_install_then_old_agent_upgrade(self):
        self.run_install("install")
        script = os.path.join(self.agent, REL)
        settings = os.path.join(self.agent, ".claude", "settings.json")
        self.assertTrue(os.path.isfile(script), "新助理沒有 has-new.sh")
        self.assertIn("Bash(bash %s *)" % REL, read(settings))
        # 舊助理：沒有這支程式，settings.json 也是舊的（沒有放行規則）
        os.rename(script, os.path.join(self.tmp, "old-has-new.sh"))
        j = json.loads(read(settings))
        j["permissions"]["allow"] = [a for a in j["permissions"]["allow"] if "has-new" not in a]
        j["permissions"]["deny"] = [a for a in j["permissions"]["deny"] if "has-new" not in a]
        with open(settings, "w", encoding="utf-8") as f:
            json.dump(j, f, ensure_ascii=False, indent=2)
        self.assertNotIn("RESULT: OK", subprocess.run(
            ["bash", INSTALL, "check", self.agent], env=self.env, cwd=self.tmp,
            capture_output=True, text=True, timeout=300).stdout)
        out = self.run_install("upgrade")
        self.assertTrue(os.path.isfile(script), "升級沒補上 has-new.sh：\n" + out[-1500:])
        j = json.loads(read(settings))
        self.assertIn("Bash(bash %s *)" % REL, j["permissions"]["allow"])
        self.assertIn("Write(%s)" % REL, j["permissions"]["deny"])
        self.assertIn("RESULT: OK", self.run_install("check"))
        # 裝好的那支在真的助理資料夾跑得起來（沒有對話 → NONE）
        r = subprocess.run(["bash", REL, self.agent], env=self.env, cwd=self.agent,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(r.stdout.startswith("NONE"), r.stdout)


if __name__ == "__main__":
    unittest.main()
