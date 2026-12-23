#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""chatlog.py（每小時日誌、每週回顧讀對話紀錄和列檔的小程式）的測試。

為什麼有這支程式：buddyos-daily-log、buddyos-weekly 原本寫 grep／find／sed 串接的指令，Windows 的 Codex（PowerShell）跑不了。
這裡在暫存資料夾假造對話紀錄、日誌、200_Reference、git 紀錄，拿「原本的指令」和「chatlog.py 子指令」各跑一次，輸出要一模一樣；
另外驗 Windows 寫法的 cwd（C:\\\\Users\\\\…、/c/Users/…）比得到，和兩份 SKILL.md 不再寫 grep／find／sed 指令。
原本的指令要用 Mac／Linux 的 grep、find 跑，Windows 上跳過那幾條。
只在暫存資料夾跑（HOME 也換成暫存的），不碰真的 ~/.claude、~/.codex。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/daily_log/test_chatlog.py -v
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
SKILLS = os.path.join(PLUGIN, "skills")
CHATLOG = os.path.join(SKILLS, "buddyos-daily-log", "scripts", "chatlog.py")
DAILY_LOG = os.path.join(SKILLS, "buddyos-daily-log", "SKILL.md")
WEEKLY = os.path.join(SKILLS, "buddyos-weekly", "SKILL.md")
HAS_SHELL = os.name != "nt" and shutil.which("grep") and shutil.which("find")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_jsonl(path, objs):
    write(path, "".join(json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n" for o in objs))


def age(path, days):
    t = time.time() - days * 86400
    os.utime(path, (t, t))


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp(prefix="buddyos-chatlog."))
        cls.home = os.path.join(cls.tmp, "home")
        cls.loc = os.path.join(cls.tmp, "agent")
        cls.env = dict(os.environ, HOME=cls.home, USERPROFILE=cls.home, LC_ALL="C")
        loc, home = cls.loc, cls.home
        # 助理資料夾
        mem = os.path.join(loc, "000_Agent", "memory")
        for name, days in (("feedback_a.md", 1), ("feedback_b.md", 10), ("feedback_c.md", 20), ("MEMORY.md", 1)):
            write(os.path.join(mem, name), "# %s\n" % name)
            age(os.path.join(mem, name), days)
        daily = os.path.join(mem, "daily")
        write(os.path.join(daily, "2026-11-01.md"), "# 日誌\n- 看了 報價規則\n")
        write(os.path.join(daily, "2026-11-02.md"), "# 日誌\n- 沒提到\n")
        write(os.path.join(daily, "2026-11-03.md"), "# 日誌\n- 報價規則 又用了\n")
        write(os.path.join(daily, ".last-log"), "2026-11-03T00:00:00Z\n")
        age(os.path.join(daily, ".last-log"), 2)
        ref = os.path.join(loc, "200_Reference")
        for name, days in (("README.md", 1), ("人名對照.md", 1), ("報價規則.md", 3), ("舊文章.md", 30)):
            write(os.path.join(ref, name), "x\n")
            age(os.path.join(ref, name), days)
        os.makedirs(os.path.join(ref, "模板"), exist_ok=True)
        write(os.path.join(loc, "400_Project", "官網", "README.md"),
              "# 官網\n## 東西在哪\n- 報告：docs/a.html；線上版 https://claude.ai/artifact/abc\n")
        # Claude 對話紀錄
        proj = os.path.join(home, ".claude", "projects")
        mine = os.path.join(proj, "-tmp-agent")
        long_text = "a" * 250
        cls.conv = os.path.join(mine, "11111111-aaaa.jsonl")
        write_jsonl(cls.conv, [
            {"type": "user", "cwd": loc, "timestamp": "2026-11-02T02:00:00Z", "message": {"role": "user", "content": "幫我整理報價"}},
            {"type": "assistant", "cwd": loc, "timestamp": "2026-11-02T02:00:05Z", "message": {"content": "好"}},
            {"type": "user", "cwd": loc, "timestamp": "2026-11-02T02:01:00Z", "message": {"role": "user", "content": "不對，我說過要用新格式"}},
            {"type": "user", "cwd": loc, "timestamp": "2026-11-02T02:02:00Z", "message": {"role": "user", "content": long_text}},
            {"type": "user", "cwd": loc, "timestamp": "2026-11-02T02:03:00Z", "message": {"role": "user", "content": "<command-name>/x</command-name>"}},
            {"type": "user", "cwd": loc, "timestamp": "2026-11-02T02:04:00Z", "isMeta": True, "message": {"role": "user", "content": "meta 不要"}},
            {"type": "user", "cwd": loc, "timestamp": "2026-11-02T02:05:00Z", "toolUseResult": {}, "message": {"role": "user", "content": [{"tool_use_id": "t1", "type": "tool_result", "content": "工具輸出"}]}},
            {"type": "user", "cwd": loc, "timestamp": "2026-10-01T02:00:00Z", "message": {"role": "user", "content": "太舊了 為什麼"}},
            {"type": "user", "cwd": loc, "timestamp": "2026-11-03T02:00:00Z", "message": {"role": "user", "content": "引號 \"在這\" 還是沒做"}},
        ])
        cls.sched = os.path.join(mine, "22222222-bbbb.jsonl")
        write_jsonl(cls.sched, [
            {"type": "user", "cwd": loc, "timestamp": "2026-11-02T03:00:00Z", "message": {"role": "user", "content": "<scheduled-task name=\"daily-log\">跑</scheduled-task>"}},
        ])
        cls.other = os.path.join(proj, "-tmp-other", "33333333-cccc.jsonl")
        write_jsonl(cls.other, [
            {"type": "summary", "summary": "x"},
            {"type": "user", "cwd": "/tmp/other", "timestamp": "2026-11-02T03:00:00Z", "message": {"role": "user", "content": "別的專案"}},
        ])
        cls.win = os.path.join(proj, "C--Users-xiaoming-Agent-my-agent", "44444444-dddd.jsonl")
        write_jsonl(cls.win, [
            {"type": "user", "cwd": "C:\\Users\\xiaoming\\Agent\\my-agent", "timestamp": "2026-11-02T03:00:00Z", "message": {"role": "user", "content": "Windows"}},
        ])
        write_jsonl(os.path.join(mine, "subagents", "55555555.jsonl"), [{"type": "user", "cwd": loc}])
        age(cls.other, 9)
        # Codex 對話紀錄
        cs = os.path.join(home, ".codex", "sessions", "2026", "11", "02")
        cls.codex = os.path.join(cs, "rollout-1.jsonl")
        write_jsonl(cls.codex, [
            {"type": "session_meta", "payload": {"cwd": loc, "thread_source": "user", "instructions": "長" * 500}},
            {"type": "response_item", "timestamp": "2026-11-02T04:00:00Z", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Codex 這樣不對"}]}},
            {"type": "response_item", "timestamp": "2026-11-02T04:00:01Z", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "# AGENTS.md 指示"}]}},
            {"type": "response_item", "timestamp": "2026-11-02T04:00:02Z", "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "助理回覆"}]}},
        ])
        cls.codex2 = os.path.join(cs, "rollout-2.jsonl")
        write_jsonl(cls.codex2, [{"type": "session_meta", "payload": {"cwd": "C:\\Users\\x\\Agent", "thread_source": "automation"}}])
        age(cls.codex2, 8)
        # git 紀錄
        cls.git_ok = bool(shutil.which("git"))
        if cls.git_ok:
            g = ["git", "-C", loc, "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
            subprocess.run(["git", "init", "-q", loc], check=True)
            write(os.path.join(loc, "AGENTS.md"), "# 規則\n## 我的 NEVER／ALWAYS 清單\n- NEVER：不用驚嘆號\n")
            subprocess.run(g + ["add", "-A"], check=True)
            subprocess.run(g + ["commit", "-q", "-m", "初始安裝"], check=True)
            with open(os.path.join(loc, "AGENTS.md"), "a", encoding="utf-8") as f:
                f.write("- ALWAYS：報價前先讀報價規則\n")
            write(os.path.join(mem, "feedback_new.md"), "# 新規則\n- 內容\n")
            write(os.path.join(ref, "後來的.md"), "y\n")
            subprocess.run(g + ["add", "-A"], check=True)
            subprocess.run(g + ["commit", "-q", "-m", "加規則"], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def new(self, *args):
        r = subprocess.run([sys.executable, CHATLOG] + list(args), cwd=self.loc, env=self.env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return r.returncode, r.stdout.decode("utf-8")

    def old(self, cmd):
        r = subprocess.run(["bash", "-c", cmd], cwd=self.loc, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return r.returncode, r.stdout.decode("utf-8", "replace")

    def same(self, cmd, *args, sort=False, rc=False):
        oc, o = self.old(cmd)
        nc, n = self.new(*args)
        if sort:
            o, n = sorted(o.splitlines()), sorted(n.splitlines())
        self.assertEqual(o, n, cmd)
        if rc:
            self.assertEqual(oc, nc, cmd)
        return n


@unittest.skipUnless(HAS_SHELL, "要 Mac／Linux 的 grep、find 才能跟原本的指令比")
class SameAsOld(Fixture):
    D = "2026-11-01,2026-11-02,2026-11-03"
    DP = '"timestamp":"(2026-11-01|2026-11-02|2026-11-03)'

    def test_find(self):
        for old, new in (
            ("find 000_Agent/memory -maxdepth 1 -name 'feedback_*.md' -mtime -7",
             ["find", "000_Agent/memory", "--maxdepth", "1", "--name", "feedback_*.md", "--mtime", "-7"]),
            ("find 000_Agent/memory -maxdepth 1 -name 'feedback_*.md' -mtime -14",
             ["find", "000_Agent/memory", "--maxdepth", "1", "--name", "feedback_*.md", "--mtime", "-14"]),
            ("find 000_Agent/memory -maxdepth 1 -name 'feedback_*.md'",
             ["find", "000_Agent/memory", "--maxdepth", "1", "--name", "feedback_*.md"]),
            ("find 200_Reference -maxdepth 1 -type f ! -name README.md ! -name '人名對照.md'",
             ["find", "200_Reference", "--maxdepth", "1", "--type", "f", "--not-name", "README.md", "--not-name", "人名對照.md"]),
            ("find 200_Reference -maxdepth 1 -name '舊文章.md' -mtime +14",
             ["find", "200_Reference", "--maxdepth", "1", "--name", "舊文章.md", "--mtime", "+14"]),
            ("find 200_Reference -maxdepth 1 -name '報價規則.md' -mtime +14",
             ["find", "200_Reference", "--maxdepth", "1", "--name", "報價規則.md", "--mtime", "+14"]),
            ("find 200_Reference -maxdepth 1 -name '報價規則.md' -mtime -14",
             ["find", "200_Reference", "--maxdepth", "1", "--name", "報價規則.md", "--mtime", "-14"]),
            ("find ~/.claude/projects/-tmp-agent -maxdepth 1 -name '*.jsonl' -mtime -7",
             ["find", "~/.claude/projects/-tmp-agent", "--maxdepth", "1", "--name", "*.jsonl", "--mtime", "-7"]),
            ("find ~/.claude/projects -mindepth 2 -maxdepth 2 -name '*.jsonl' -newer 000_Agent/memory/daily/.last-log",
             ["find", "~/.claude/projects", "--mindepth", "2", "--maxdepth", "2", "--name", "*.jsonl", "--newer", "000_Agent/memory/daily/.last-log"]),
            ("find ~/.codex/sessions -name '*.jsonl' -mtime -7",
             ["find", "~/.codex/sessions", "--name", "*.jsonl", "--mtime", "-7"]),
            ("find ~/.codex/sessions -name '*.jsonl' -newer 000_Agent/memory/daily/.last-log",
             ["find", "~/.codex/sessions", "--name", "*.jsonl", "--newer", "000_Agent/memory/daily/.last-log"]),
        ):
            out = self.same(old, *new, sort=True)
        self.assertIn("feedback_a.md", self.new("find", "000_Agent/memory", "--maxdepth", "1", "--name", "feedback_*.md", "--mtime", "-7")[1])

    def test_cwd_files_and_scheduled_and_field(self):
        self.same("grep -l -m1 -F '\"cwd\":\"%s\"' ~/.claude/projects/*/*.jsonl" % self.loc,
                  "cwd-files", self.loc, sort=True, rc=True)
        for f in (self.conv, self.sched, self.other, self.win):
            oc, _ = self.old("grep -m1 '\"type\":\"user\"' '%s' | grep -q '<scheduled-task'" % f)
            nc, n = self.new("is-scheduled", f)
            self.assertEqual(oc, nc, f)
            self.assertEqual(n.strip(), "scheduled" if nc == 0 else "not-scheduled")
            self.same("grep -m1 -o '\"cwd\":\"[^\"]*\"' '%s'" % f, "field", f, "cwd")
        self.assertEqual(self.new("is-scheduled", self.sched)[0], 0)
        for f in (self.codex, self.codex2):
            self.same("head -1 '%s' | grep -m1 -o '\"cwd\":\"[^\"]*\"'; head -1 '%s' | grep -m1 -o '\"thread_source\":\"[^\"]*\"'" % (f, f),
                      "field", f, "cwd", "thread_source", "--first-line")

    def test_user_text(self):
        claude = ("grep '\"type\":\"user\"' '%s' | grep -v '\"tool_use_id\"' | grep -v '\"isSidechain\":true' | grep -v '\"isMeta\":true' "
                  "| grep -E '%s' | grep -oE '\"content\":\"([^\"\\\\]|\\\\.){1,200}' | grep -vE '\"content\":\"(<|\\[Request interrupted|Caveat:)'"
                  % (self.conv, self.DP))
        out = self.same(claude, "user-text", self.conv, "--kind", "claude", "--dates", self.D)
        self.assertIn("幫我整理報價", out)
        self.assertNotIn("太舊了", out)
        self.assertNotIn("meta 不要", out)
        self.assertIn('"content":"' + "a" * 200 + "\n", out)  # 最多 200 字
        words = "不對|不是這|錯了|搞錯|說過|剛剛說|已經講|講過|重來|重做|改回|為什麼|為啥|怎麼沒|怎麼又|不該|應該要|不要再|別再|還是沒|還是不|沒做|漏了|又沒|又錯"
        out = self.same(claude + " | grep -E '%s' | head -n 20" % words,
                        "user-text", self.conv, "--kind", "claude", "--dates", self.D, "--corrections", "--head", "20")
        self.assertEqual(len(out.splitlines()), 2)
        self.same(claude + " | head -n 2", "user-text", self.conv, "--kind", "claude", "--dates", self.D, "--head", "2")
        codex = ("grep '\"type\":\"response_item\"' '%s' | grep '\"role\":\"user\"' | grep -E '%s' "
                 "| grep -oE '\"text\":\"([^\"\\\\]|\\\\.){1,200}' | grep -vE '\"text\":\"(<|#)'" % (self.codex, self.DP))
        out = self.same(codex, "user-text", self.codex, "--kind", "codex", "--dates", self.D)
        self.assertIn("Codex 這樣不對", out)
        self.assertNotIn("AGENTS.md", out)

    def test_find_line_lines_grep(self):
        self.same("grep -n -F '我說過要用' '%s'" % self.conv, "find-line", self.conv, "--text", "我說過要用", rc=True)
        self.same("sed -n '1,3p' '%s' | cut -c1-400" % self.conv, "lines", self.conv, "--from", "1", "--to", "3")
        self.same("sed -n '1,2p' '%s' | cut -c1-400" % self.conv, "lines", self.conv, "--from", "-4", "--to", "2")
        self.same("grep -l -F '報價規則' 000_Agent/memory/daily/*.md", "grep", "報價規則", "000_Agent/memory/daily/*.md", "-l", rc=True)
        self.same("grep -l -F '沒有這個字' 000_Agent/memory/daily/*.md", "grep", "沒有這個字", "000_Agent/memory/daily/*.md", "-l", rc=True)
        card = "400_Project/官網/README.md"
        self.same("grep -F 'https://claude.ai/artifact/abc' '%s'" % card, "grep", "https://claude.ai/artifact/abc", card, rc=True)
        self.same("grep -F 'docs/b.html' '%s'" % card, "grep", "docs/b.html", card, rc=True)

    def test_git(self):
        if not self.git_ok:
            self.skipTest("沒有 git")
        out = self.same("git -C '%s' log --since='14 days ago' --date=short --format='commit %%ad %%s' -p -- AGENTS.md "
                        "'000_Agent/memory/feedback_*.md' | grep -E '^(commit |\\+- |\\+# )'" % self.loc,
                        "rule-history", self.loc)
        self.assertIn("+- ALWAYS：報價前先讀報價規則", out)
        for f in ("200_Reference/報價規則.md", "200_Reference/後來的.md", "200_Reference/不存在.md"):
            self.same("git -C '%s' log --diff-filter=A --date=short --format=%%ad -- '%s' | tail -n 1" % (self.loc, f),
                      "first-added", self.loc, f)


class WindowsPaths(Fixture):
    def test_cwd_files_windows_forms(self):
        for loc in ("C:\\Users\\xiaoming\\Agent\\my-agent", "c:\\users\\xiaoming\\agent\\my-agent",
                    "/c/Users/xiaoming/Agent/my-agent", "C:/Users/xiaoming/Agent/my-agent/"):
            code, out = self.new("cwd-files", loc)
            self.assertEqual(code, 0, loc)
            self.assertEqual(out.strip().replace("\\", "/"), self.win.replace("\\", "/"), loc)
        code, out = self.new("cwd-files", "/c/Users/someone-else")
        self.assertEqual((code, out), (1, ""))

    def test_tilde_and_glob_expanded_by_program(self):
        # PowerShell 不展開 ~ 和 *：程式自己展開
        code, out = self.new("find", "~/.codex/sessions", "--name", "*.jsonl")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 2)
        code, out = self.new("grep", "報價規則", "000_Agent/memory/daily/*.md", "-l")
        self.assertEqual(out.splitlines(), ["000_Agent/memory/daily/2026-11-01.md", "000_Agent/memory/daily/2026-11-03.md"])

    def test_no_double_quotes_needed_in_args(self):
        # Windows PowerShell 5.1 傳參數會吃掉雙引號：每個子指令的參數都不用帶雙引號
        for s in (read(DAILY_LOG), read(WEEKLY)):
            for line in s.splitlines():
                for cmd in re.findall(r"<對話工具> ([^`（]*)", line):
                    self.assertNotIn('"cwd"', cmd, line)
                    self.assertNotIn('"type"', cmd, line)


class UserTextJson(Fixture):
    """2026-11-15：user-text 改成 json 解析。Claude Code 的使用者訊息 content 常是陣列，原本的字串比對抓不到。
    這些情況原本的 grep 指令本來就抓不到（或抓錯），所以不跟原本的指令比，直接驗輸出。"""
    D = "2026-11-02"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.arr = os.path.join(cls.home, ".claude", "projects", "-tmp-agent", "66666666-eeee.jsonl")
        ts = "2026-11-02T05:00:00Z"
        rows = [
            # 陣列：只有 text
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": [{"type": "text", "text": "陣列裡的話 不對"}]}},
            # 陣列：圖片＋文字（圖片不算）
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "data": "AAAA"}}, {"type": "text", "text": "看這張圖"}]}},
            # 陣列：tool_result 混 text（只取 text）
            {"type": "user", "timestamp": ts, "toolUseResult": {}, "message": {"role": "user", "content": [
                {"tool_use_id": "t9", "type": "tool_result", "content": "工具輸出不要"}, {"type": "text", "text": "混在工具結果旁的話"}]}},
            # 陣列：只有 tool_result、只有 image
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": [
                {"tool_use_id": "t2", "type": "tool_result", "content": [{"type": "text", "text": "巢狀工具輸出不要"}]}]}},
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": [{"type": "image", "source": {}}]}},
            # 系統注入
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": [{"type": "text", "text": "<system-reminder>\n提醒不要</system-reminder>"}]}},
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": "<task-notification>\n<task-id>x</task-id></task-notification>"}},
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": "<local-command-stdout>輸出不要</local-command-stdout>"}},
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": "<command-name>/clear</command-name>"}},
            {"type": "user", "timestamp": ts, "origin": {"kind": "task-notification"}, "message": {"role": "user", "content": "排程觸發不要"}},
            {"type": "user", "timestamp": ts, "origin": {"kind": "peer"}, "message": {"role": "user", "content": "別的 agent 傳來不要"}},
            {"type": "user", "timestamp": ts, "turnOrigin": "sdk", "message": {"role": "user", "content": "Background (from the session) 程式送的不要"}},
            {"type": "user", "timestamp": ts, "turnOrigin": "human", "promptSource": "typed", "message": {"role": "user", "content": "我打的 這樣不該"}},
            {"type": "user", "timestamp": ts, "isMeta": True, "message": {"role": "user", "content": [{"type": "text", "text": "skill 展開不要"}]}},
            {"type": "user", "timestamp": ts, "isSidechain": True, "message": {"role": "user", "content": "子代理不要"}},
            {"type": "user", "timestamp": ts, "isCompactSummary": True, "message": {"role": "user", "content": "壓縮摘要不要"}},
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": [{"type": "text", "text": "[Image: source: /tmp/a.png]"}]}},
            # 系統區塊在前、使用者的話在後：留後面那段
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": [
                {"type": "text", "text": "<system-reminder>\n連結狀態</system-reminder>"}, {"type": "text", "text": "後面那段才是我說的"}]}},
            {"type": "user", "timestamp": ts, "message": {"role": "user", "content": "<artifact-view-context artifact=\"a\">畫面</artifact-view-context>\n為什麼沒更新"}},
            # 引號、換行照對話紀錄的跳脫寫法印（find-line 才找得到）
            {"type": "user", "timestamp": ts, "origin": {"kind": "human"}, "message": {"role": "user", "content": [{"type": "text", "text": "引號 \"這裡\"\n第二行"}]}},
            # 日期不在範圍
            {"type": "user", "timestamp": "2026-10-01T00:00:00Z", "message": {"role": "user", "content": [{"type": "text", "text": "太舊了"}]}},
        ]
        # 壞行、非 JSON、JSON 但不是物件、空行、最後一行寫到一半：跳過不中斷
        write(cls.arr, "{壞掉的行\n" + "".join(json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n" for o in rows)
              + "not json\n[1,2]\n\n" + '{"type":"user","timestamp":"2026-11-02T06:00:00Z","message":{"content":"寫到一半')
        cls.codex3 = os.path.join(cls.home, ".codex", "sessions", "2026", "11", "02", "rollout-3.jsonl")
        write(cls.codex3, "".join(json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n" for o in [
            {"type": "session_meta", "timestamp": ts, "payload": {"cwd": cls.loc, "thread_source": "user"}},
            {"type": "response_item", "timestamp": ts, "payload": {"type": "message", "role": "user", "content": [
                {"type": "input_text", "text": "<environment_context>\n  <cwd>/x</cwd>\n</environment_context>"}]}},
            {"type": "response_item", "timestamp": ts, "payload": {"type": "message", "role": "user", "content": [
                {"type": "input_text", "text": "# AGENTS.md instructions for /x"}]}},
            {"type": "response_item", "timestamp": ts, "payload": {"type": "message", "role": "user", "content": [
                {"type": "input_image", "image_url": "data:image/png;base64,AAAA"}, {"type": "input_text", "text": "Codex 圖片旁邊的話"}]}},
            {"type": "event_msg", "timestamp": ts, "payload": {"type": "user_message", "message": "事件重複不要"}},
        ]) + "壞行\n")

    def lines(self, *args):
        code, out = self.new("user-text", *args)
        return code, out.splitlines()

    def test_claude_array_and_exclusions(self):
        code, got = self.lines(self.arr, "--kind", "claude", "--dates", self.D)
        self.assertEqual(code, 0)
        self.assertEqual(got, [
            '"content":"陣列裡的話 不對',
            '"content":"看這張圖',
            '"content":"混在工具結果旁的話',
            '"content":"我打的 這樣不該',
            '"content":"後面那段才是我說的',
            '"content":"為什麼沒更新',
            '"content":"引號 \\"這裡\\"\\n第二行',
        ])

    def test_corrections_and_head_on_array(self):
        code, got = self.lines(self.arr, "--kind", "claude", "--dates", self.D, "--corrections")
        self.assertEqual(got, ['"content":"陣列裡的話 不對', '"content":"我打的 這樣不該', '"content":"為什麼沒更新'])
        code, got = self.lines(self.arr, "--kind", "claude", "--dates", self.D, "--head", "1")
        self.assertEqual(got, ['"content":"陣列裡的話 不對'])
        code, got = self.lines(self.arr, "--kind", "claude", "--dates", "2026-12-01")
        self.assertEqual((code, got), (1, []))

    def test_find_line_finds_extracted_text(self):
        # 每週回顧拿抽出來的前 15 個字去 find-line 找行號：跳脫寫法要跟檔裡一樣
        code, got = self.lines(self.arr, "--kind", "claude", "--dates", self.D)
        quoted = got[-1][len('"content":"'):][:15]
        code, out = self.new("find-line", self.arr, "--text", quoted)
        self.assertEqual(code, 0, quoted)

    def test_codex(self):
        code, got = self.lines(self.codex3, "--kind", "codex", "--dates", self.D)
        self.assertEqual((code, got), (0, ['"text":"Codex 圖片旁邊的話']))


class FileHelpers(Fixture):
    """2026-11-15 第二批：每小時日誌第 2、3、5、11 步的 touch -t、date -r、cp -p，第 4 步的 ls -d（別的助理資料夾），
    每週回顧第 6 步的 wc -m，改成 chatlog.py 子指令後跟原本一樣。"""

    def path(self, name):
        d = os.path.join(self.tmp, "helpers")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, name)

    @unittest.skipUnless(HAS_SHELL, "要 Mac／Linux 的 touch 才能跟原本的指令比")
    def test_touch_midnight_same_as_touch_t(self):
        for existing in (False, True):
            a, b = self.path("old-%s" % existing), self.path("new-%s" % existing)
            if existing:
                write(a, "2026-11-01T00:00:00Z\n")
                write(b, "2026-11-01T00:00:00Z\n")
            self.old('touch -t "$(date +%%Y%%m%%d)0000" \'%s\'' % a)
            code, _ = self.new("touch-midnight", b)
            self.assertEqual(code, 0)
            self.assertEqual(read(a), read(b))
            self.assertEqual(int(os.path.getmtime(a)), int(os.path.getmtime(b)))

    @unittest.skipUnless(HAS_SHELL, "要 Mac／Linux 的 date 才能跟原本的指令比")
    def test_mtime_date_same_as_date_r(self):
        for days in (0, 2, 30):
            f = self.path("m%d" % days)
            write(f, "x\n")
            age(f, days)
            self.same("date -r '%s' +%%F" % f, "mtime-date", f, rc=True)
        code, got = self.new("mtime-date", self.path("沒有這個檔"))
        self.assertEqual((code, got), (1, ""))

    @unittest.skipUnless(HAS_SHELL, "要 Mac／Linux 的 cp 才能跟原本的指令比")
    def test_copy_same_as_cp_p(self):
        src = self.path("src")
        write(src, "2026-11-15T01:30:00Z\n")
        age(src, 1)
        a, b = self.path("cp-old"), self.path("cp-new")
        write(a, "舊的\n")
        write(b, "舊的\n")
        self.old("cp -p '%s' '%s'" % (src, a))
        code, _ = self.new("copy", src, b)
        self.assertEqual(code, 0)
        self.assertEqual(read(a), read(b))
        self.assertAlmostEqual(os.path.getmtime(a), os.path.getmtime(b), places=3)
        self.assertAlmostEqual(os.path.getmtime(src), os.path.getmtime(b), places=3)

    @unittest.skipUnless(HAS_SHELL, "要 Mac／Linux 的 wc 才能跟原本的指令比")
    def test_count_chars_same_as_wc_m(self):
        f = self.path("MEMORY.md")
        with open(f, "w", encoding="utf-8", newline="") as fh:
            fh.write("# 記憶索引\r\n- 報價規則.md — 報價前先讀\n" + "字" * 5000 + "\nabc")
        r = subprocess.run(["bash", "-c", "wc -m < '%s'" % f], env=dict(self.env, LC_ALL="en_US.UTF-8"),
                           stdout=subprocess.PIPE)
        code, got = self.new("count-chars", f)
        self.assertEqual(code, 0)
        self.assertEqual(int(r.stdout.decode().strip()), int(got.strip()))

    def test_other_agent(self):
        root = os.path.join(self.tmp, "agents")
        mine, other, half = (os.path.join(root, n) for n in ("my-agent", "my-agent9", "half"))
        for h in (mine, other):
            os.makedirs(os.path.join(h, "000_Agent"), exist_ok=True)
            write(os.path.join(h, ".buddyos.env"), "TEMPLATE_VERSION=0.9.25\n")
        os.makedirs(os.path.join(half, "000_Agent"), exist_ok=True)   # 沒有身分牌 → 一般資料夾
        deep = os.path.join(other, "400_Project", "x")
        os.makedirs(deep, exist_ok=True)
        cases = [
            (mine, False), (os.path.join(mine, "400_Project"), False), (mine + "/", False),
            (other, True), (deep, True), (deep.replace("/", "\\") + "\\", True),
            (other.replace("/", "\\\\"), True),   # 對話紀錄裡 JSON 跳脫的兩個反斜線
            (half, False), (os.path.join(self.tmp, "work"), False), ("D:\\work\\site", False), ("rel/x", False),
        ]
        for cwd, want in cases:
            code, got = self.new("other-agent", cwd, mine)
            self.assertEqual((code, got.strip()), (0, "other-agent") if want else (1, "not-other-agent"), cwd)
        # 位置用反斜線寫法也一樣
        code, got = self.new("other-agent", mine + "/400_Project", mine.replace("/", "\\"))
        self.assertEqual(got.strip(), "not-other-agent")


class SkillText(unittest.TestCase):
    def test_no_grep_find_sed_pipelines(self):
        for p in (DAILY_LOG, WEEKLY):
            s = read(p)
            for bad in ("grep -", "| grep", "sed -n", "| head", "| tail", "| cut", "xargs", "head -1 <檔>",
                        'touch -t "', 'date -r "', 'cp -p "', 'ls -d "', "wc -m 0", "grep、tail"):
                self.assertNotIn(bad, s, "%s 還有 %s" % (os.path.basename(os.path.dirname(p)), bad))
            # find 只能是 <對話工具> find（不是系統的 find）
            self.assertIsNone(re.search(r"(?<!<對話工具> )(?<![\w-])find (~|<|000_|200_|\.)", s), p)
            self.assertIn("<對話工具>", s)

    def test_tool_path(self):
        self.assertTrue(os.path.isfile(CHATLOG))
        self.assertIn('python3 "${CLAUDE_SKILL_DIR}/scripts/chatlog.py"', read(DAILY_LOG))
        self.assertIn('python3 "${CLAUDE_SKILL_DIR}/../buddyos-daily-log/scripts/chatlog.py"', read(WEEKLY))
        for p in (DAILY_LOG, WEEKLY):
            self.assertIn("py", read(p))
            self.assertIn("Windows", read(p))

    def test_help_runs(self):
        r = subprocess.run([sys.executable, CHATLOG, "--help"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
