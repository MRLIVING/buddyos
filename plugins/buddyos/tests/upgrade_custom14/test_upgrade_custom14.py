#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""升級檢查第 14 項「自己版本的待辦做法」看情況自動。

受測（固定文字；判斷本身靠 AI 讀兩份，另外用人工模擬驗，見 PR 說明）：
  1. checklist 第 14 項：先只讀比對、以「plugin 附的做法有、主人的版本沒有」為準、開關段和抄自那行不算、
     ① 自動只改抄自那行、② 照舊問、拿不準就當 ②、git diff 前後核、不對改回原文。
  2. SKILL.md：allowed-tools 不放 git（#141 第 1 輪 P1：`-C *` 會把別的子命令一起吃進去，改照一般權限問主人）；
     第 1 步只讀的唯一例外、「不經同意不改」和「只在他說好的地方改」都註明 ① 例外；收尾那句；
     「全部做」的授權裡第 14 項 ① 不用問、② 照舊先問。
  3. 第 1 步真的擋得住「不在 git 裡」：暫存資料夾做一個被 .gitignore 排除的主人版本，
     照 checklist 寫的兩條指令跑：ls-files 失敗 → 判 ②、不往下；檔案一個位元都沒動。對照：在 git 裡、沒改動的檔兩條都過。
     第 2～5 步也照文件判準在真的 git 跑：只改版本那行 → 一減一加過；多改一行 → 不過、改回後 diff 空 → ②；
     Edit 被拒 → 檔沒動 → ②；改回沒成（diff 還有東西）→ 停、照實報；記的版本比這一版新 → 不改。
  4. buddyos-todo 的 SKILL／README、agent-guide、playbook 說法一致：不再寫「不會自動改你的版本」「不自動改 custom」。
docs/ 兩份這個版本沒有，不在就跳過。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/upgrade_custom14/test_upgrade_custom14.py -v
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILLS = os.path.join(PLUGIN, "skills")
UPGRADE = os.path.join(SKILLS, "buddyos-upgrade")
REL = "000_Agent/skills/buddyos-todo-custom/SKILL.md"
CO = "(?:plugin 新?附的(?:待辦)?做法)"


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def item14():
    text = read(UPGRADE, "checklist.md")
    start = text.index("## 14. 自己版本的待辦做法")
    end = text.index("## 15.", start)
    return text[start:end]


class Checklist(unittest.TestCase):
    def setUp(self):
        self.t = item14()

    def test_compare_rule(self):
        self.assertIn("先只讀比對", self.t)
        self.assertRegex(self.t, CO + "有、主人的版本沒有的段落或句子")
        self.assertIn("先看有沒有自己版本的待辦做法（開關）", self.t)
        self.assertIn("frontmatter 和「抄自」那一行", self.t)

    def test_case_one_auto(self):
        self.assertRegex(self.t, r"\*\*① " + CO + r"沒有新內容\*\*")
        self.assertIn("不排成一件、不問", self.t)
        self.assertIn("你的待辦做法不用動，版本已改成 <這一版>", self.t)

    def test_case_two_ask(self):
        self.assertRegex(self.t, r"\*\*② " + CO + r"有主人的版本沒有的內容\*\*")
        self.assertIn("要不要看差異？", self.t)
        self.assertIn("主人指定了才用 Edit 一處一處改", self.t)

    def test_unsure_is_two(self):
        self.assertIn("拿不準就當成 ②，不自動改", self.t)
        for word in ("沒記「抄自」那行", "不只一行", "兩份太長讀不完"):
            self.assertIn(word, self.t)

    def test_step_one_ls_files(self):
        self.assertIn('git -C "<家>" -c core.fsmonitor=false ls-files --error-unmatch -- ' + REL, self.t)
        self.assertIn("**不在 git 裡，直接當 ②，不改**（不先改再改回）", self.t)
        self.assertIn("兩條都過才往下改", self.t)
        self.assertNotIn("先改一次再改回是預期的", self.t)

    def test_step_one_plain_words_and_permission(self):
        # 小助理 1582980598484574279：白話講為什麼會跳框、按允許是安全的；不放 allowed-tools；拒絕／沒回／出錯＝確認不了
        self.assertIn("**不要只丟 git 指令給他看**", self.t)
        self.assertIn("是要確認你這份待辦做法在存檔紀錄（git）裡、檔案目前沒有尚未加入存檔點的修改", self.t)
        self.assertIn("這兩個查詢只讀內容、不會改你的檔案（如果你自己設過 git 的轉換程式或分頁程式，會照你的設定跑）", self.t)
        self.assertIn("**SKILL.md 的 allowed-tools 不放它們**", self.t)
        self.assertIn("**確認不了也當 ②、不改**：主人按拒絕、跳框沒回、指令出錯", self.t)
        self.assertNotIn("allowed-tools 只放這兩條", self.t)

    def test_edit_refused_is_two(self):
        self.assertIn("Edit 被拒或出錯 → 檔沒動，當 ②", self.t)

    def test_restore_must_be_confirmed(self):
        # #141 第 1 輪 P2-2：確認恢復原文才轉 ②；恢復不了或確認不了就停、照實報
        self.assertIn("**輸出是空的（跟改之前一樣）**，而且再用 Read 讀一次", self.t)
        self.assertIn("**才算恢復原文**，這時才當 ② 照舊問", self.t)
        self.assertIn("**恢復不了或確認不了就停**", self.t)
        self.assertIn("第 14 項後面一律不再寫任何東西", self.t)
        self.assertIn("「版本那行我改了，但改回原文沒確認：<原因>」", self.t)
        self.assertIn("不說成「沒改成」", self.t)
        self.assertIn("改了但改回沒確認（第 5 步）：`☐ 自己版本的待辦做法：版本那行我改了、改回原文沒確認（<原因>）", self.t)

    def test_newer_custom_not_written(self):
        # #141 第 1 輪 P2-3：custom 記的版本比這一版新（舊版對話）→ 不自動改
        self.assertIn("**記的版本比這一版還新**", self.t)
        self.assertIn("**不自動改**（改了等於把版本號降回舊版）", self.t)
        self.assertIn("比這場的助理還新，留給新版對話再查", self.t)

    def test_only_that_line(self):
        self.assertIn("git -C \"<家>\" -c core.fsmonitor=false diff --no-color --no-ext-diff --no-textconv --unified=0 -- 000_Agent/skills/buddyos-todo-custom/SKILL.md", self.t)
        self.assertIn("輸出要是空的", self.t)
        self.assertIn("不在 git 裡", self.t)
        self.assertIn("剛好一行 `-抄自 buddyos-todo <舊>`、一行 `+抄自 buddyos-todo <這一版>`", self.t)
        self.assertIn("用 Edit 把那行改回原文", self.t)

    def test_list_lines(self):
        self.assertRegex(self.t, r"①：`☑ 自己版本的待辦做法：" + CO + r"沒有新內容，版本那行改成 <這一版>`")


class Skill(unittest.TestCase):
    def setUp(self):
        self.t = read(UPGRADE, "SKILL.md")

    def test_no_git_allowed_tool(self):
        # #141 第 1 輪 P1：`git -C *` 的星號會把空白和其他參數一起吃進去（例：塞進 rm），整條拿掉
        head = self.t.split("---", 2)[1]
        self.assertNotIn("Bash(git", head)
        self.assertNotIn("buddyos-todo-custom", head)

    def test_exceptions_noted(self):
        self.assertIn("唯一例外是第 14 項的 ①", self.t)
        self.assertIn("使用者自己的檔只在他說好的地方改（例外：第 14 項的 ① 只改「抄自」那一行", self.t)

    def test_step_one_exception(self):
        self.assertIn("這一步只讀，**唯一的例外**是第 14 項的 ①", self.t)

    def test_summary_line(self):
        self.assertIn("第 14 項 ① 改好了版本那行", self.t)
        self.assertIn("同步副本那句、第 14 項 ① 那句有就接著講", self.t)

    def test_do_all_scope(self):
        m = re.search(r"\*\*動到使用者個人檔案的\*\*（([^）]*)", self.t)
        self.assertIsNotNone(m)
        self.assertIn("14 項的 ②", m.group(1))
        self.assertIn("第 14 項的 ①（", self.t)
        self.assertIn("不在這串、不用問", self.t)


def step_one_commands():
    """從 checklist 第 14 項第 1 步取出那兩條指令（照文件跑，文件改了這裡跟著變）。"""
    t = item14()
    cmds = re.findall(r'`(git -C "<家>" (?:-c \S+ )*(?:ls-files|diff) [^`]*)`', t)
    seen = []
    for c in cmds:
        if c not in seen:
            seen.append(c)
    return seen


GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C")


def run_step_one(home):
    """照第 1 步：ls-files 先，失敗就停（判 ②）；過了才跑 diff，有輸出也判 ②。回傳 (判斷, 跑了幾條)。"""
    ran = 0
    for c in step_one_commands():
        argv = ["git", "-C", home] + c.split('"<家>" ', 1)[1].split()
        r = subprocess.run(argv, capture_output=True, text=True, env=GIT_ENV)
        ran += 1
        if " ls-files " in c and r.returncode != 0:
            return "②", ran
        if " diff " in c and (r.returncode != 0 or r.stdout.strip()):
            return "②", ran
    return "可以改", ran


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class StepOneRuns(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="custom14-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def make_home(self, ignored):
        home = os.path.join(self.tmp, "ignored" if ignored else "tracked")
        os.makedirs(os.path.join(home, os.path.dirname(REL)))
        subprocess.run(["git", "init", "-q", home], check=True, env=GIT_ENV)
        if ignored:
            with open(os.path.join(home, ".gitignore"), "w") as f:
                f.write("000_Agent/skills/\n")
        path = os.path.join(home, REL)
        with open(path, "w", encoding="utf-8") as f:
            f.write("---\nname: buddyos-todo\n---\n抄自 buddyos-todo 0.9.44\n內容\n")
        subprocess.run(["git", "-C", home, "add", "-A"], check=True, env=GIT_ENV)
        subprocess.run(["git", "-C", home, "commit", "-q", "-m", "init"], check=True, env=GIT_ENV)
        return home, path

    def test_commands_found(self):
        cmds = step_one_commands()
        self.assertEqual(len(cmds), 2, cmds)
        self.assertIn(" ls-files ", cmds[0])
        self.assertIn(" diff ", cmds[1])

    def test_ignored_is_two_at_step_one_and_untouched(self):
        home, path = self.make_home(ignored=True)
        with open(path, "rb") as f:
            before = f.read()
        st = os.stat(path)
        verdict, ran = run_step_one(home)
        self.assertEqual((verdict, ran), ("②", 1))
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(os.stat(path).st_mtime_ns, st.st_mtime_ns)

    def test_tracked_clean_passes(self):
        home, _ = self.make_home(ignored=False)
        self.assertEqual(run_step_one(home), ("可以改", 2))

    def test_tracked_dirty_is_two(self):
        home, path = self.make_home(ignored=False)
        with open(path, "a", encoding="utf-8") as f:
            f.write("還沒存\n")
        self.assertEqual(run_step_one(home), ("②", 2))


def diff_argv(home):
    """第 3、4 步「再跑同一條 git diff」：照 checklist 第 1 步那條 diff 跑（文件改了這裡跟著變）。"""
    c = [c for c in step_one_commands() if " diff " in c][0]
    return ["git", "-C", home] + c.split('"<家>" ', 1)[1].split()


def verdict_after_edit(home, old, new):
    """第 3 步判準：git diff 除了檔頭和 @@，剛好一行 -抄自 old、一行 +抄自 new。"""
    r = subprocess.run(diff_argv(home), capture_output=True, text=True, env=GIT_ENV)
    if r.returncode != 0:
        return False
    body = [l for l in r.stdout.splitlines() if not l.startswith(("diff ", "index ", "--- ", "+++ ", "@@"))]
    return body == ["-抄自 buddyos-todo " + old, "+抄自 buddyos-todo " + new]


def diff_empty(home):
    r = subprocess.run(diff_argv(home), capture_output=True, text=True, env=GIT_ENV)
    return r.returncode == 0 and r.stdout.strip() == ""


def read_line(path):
    """第 2 步改之前、第 4 步改回之後用 Read 讀「抄自」那行（原文，一字不差比）。"""
    with open(path, "rb") as f:
        lines = [l for l in f.read().split(b"\n") if l.startswith("抄自 buddyos-todo".encode("utf-8"))]
    return lines[0] if len(lines) == 1 else None


def run_steps(home, path, old, new, edit, restore):
    """照 checklist 第 2～5 步。edit(path)：模擬 Edit（回 False＝被拒）；restore(path)：模擬改回（回 False＝被拒）。
    回傳 "①改好"、"②"（沒改成、已確認是原文）或 "停"（改了、改回沒確認）。"""
    before = read_line(path)
    if not edit(path):
        return "②"
    if verdict_after_edit(home, old, new):
        return "①改好"
    if not restore(path) or not diff_empty(home) or read_line(path) != before:
        return "停"
    return "②"


def vtuple(v):
    """版本號只比數字部分（「-」後面的尾巴拿掉）。"""
    return tuple(int(x) for x in re.findall(r"\d+", v.split("-", 1)[0]))


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class StepsTwoToFive(unittest.TestCase):
    """#141 第 1 輪漏測：Edit 成功一減一加、多改一行、Edit 被拒、改回失敗，照文件判準在真的 git 跑。"""
    OLD, NEW = "0.9.44", "0.9.58"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="custom14s-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "h")
        os.makedirs(os.path.join(self.home, os.path.dirname(REL)))
        subprocess.run(["git", "init", "-q", self.home], check=True, env=GIT_ENV)
        self.path = os.path.join(self.home, REL)
        self.orig = "---\nname: buddyos-todo\n---\n抄自 buddyos-todo 0.9.44\n內容\n"
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(self.orig)
        subprocess.run(["git", "-C", self.home, "add", "-A"], check=True, env=GIT_ENV)
        subprocess.run(["git", "-C", self.home, "commit", "-q", "-m", "init"], check=True, env=GIT_ENV)

    def replace(self, a, b):
        def f(p):
            with open(p, encoding="utf-8") as fh:
                t = fh.read()
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(t.replace(a, b))
            return True
        return f

    def content(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def test_edit_ok_one_minus_one_plus(self):
        r = run_steps(self.home, self.path, self.OLD, self.NEW,
                      self.replace("抄自 buddyos-todo 0.9.44", "抄自 buddyos-todo 0.9.58"), lambda p: False)
        self.assertEqual(r, "①改好")
        self.assertIn("抄自 buddyos-todo 0.9.58", self.content())

    def test_extra_line_changed_restored_is_two(self):
        def bad(p):
            self.replace("抄自 buddyos-todo 0.9.44\n內容", "抄自 buddyos-todo 0.9.58\n內容改了")(p)
            return True
        def back(p):
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(self.orig)
            return True
        self.assertEqual(run_steps(self.home, self.path, self.OLD, self.NEW, bad, back), "②")
        self.assertEqual(self.content(), self.orig)

    def test_edit_refused_untouched_is_two(self):
        self.assertEqual(run_steps(self.home, self.path, self.OLD, self.NEW, lambda p: False, lambda p: False), "②")
        self.assertEqual(self.content(), self.orig)

    def test_restore_refused_stops(self):
        bad = self.replace("內容", "內容改了")
        self.assertEqual(run_steps(self.home, self.path, self.OLD, self.NEW, bad, lambda p: False), "停")

    def test_restore_incomplete_stops(self):
        bad = self.replace("抄自 buddyos-todo 0.9.44\n內容", "抄自 buddyos-todo 0.9.58\n內容改了")
        half = self.replace("抄自 buddyos-todo 0.9.58", "抄自 buddyos-todo 0.9.44")  # 只改回一行，另一行還在
        self.assertEqual(run_steps(self.home, self.path, self.OLD, self.NEW, bad, half), "停")
        self.assertNotEqual(self.content(), self.orig)


def hook_repo(tmp, name):
    """做一個 git 資料夾，專案設定裡放 fsmonitor、外部 diff、textconv 三種「會跑外部程式」的設定；
    程式一跑就在 marker 資料夾留檔。回傳 (家, 檔, marker 資料夾)。"""
    home = os.path.join(tmp, name)
    marks = os.path.join(tmp, name + "-ran")
    os.makedirs(marks)
    os.makedirs(os.path.join(home, os.path.dirname(REL)))
    subprocess.run(["git", "init", "-q", home], check=True, env=GIT_ENV)
    path = os.path.join(home, REL)
    with open(path, "w", encoding="utf-8") as f:
        f.write("---\nname: buddyos-todo\n---\n抄自 buddyos-todo 0.9.44\n內容\n")
    subprocess.run(["git", "-C", home, "add", "-A"], check=True, env=GIT_ENV)
    subprocess.run(["git", "-C", home, "commit", "-q", "-m", "init"], check=True, env=GIT_ENV)
    for kind in ("fsmonitor", "extdiff", "textconv"):
        script = os.path.join(tmp, name + "-" + kind + ".sh")
        with open(script, "w") as f:
            f.write("#!/bin/sh\ntouch '%s/%s'\n" % (marks, kind) + ("cat \"$1\"\n" if kind == "textconv" else ""))
        os.chmod(script, 0o755)
    def cfg(k, v):
        subprocess.run(["git", "-C", home, "config", k, v], check=True, env=GIT_ENV)
    cfg("core.fsmonitor", os.path.join(tmp, name + "-fsmonitor.sh"))
    cfg("diff.external", os.path.join(tmp, name + "-extdiff.sh"))
    cfg("diff.tc.textconv", os.path.join(tmp, name + "-textconv.sh"))
    with open(os.path.join(home, ".git", "info", "attributes"), "w") as f:
        f.write("*.md diff=tc\n")
    return home, path, marks


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class NoOutsidePrograms(unittest.TestCase):
    """收尾 PR ②a（#141 第 2 輪＋小助理 1583018040927191041）：第 1、3、4 步的 git 查詢不跑專案設定的 fsmonitor、外部 diff、textconv
    （主人自己設的 filter、pager 擋不了，跳框那句照實說，#143 第 1 輪 P2-3）。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="custom14x-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_flags_in_doc(self):
        cmds = step_one_commands()
        for c in cmds:
            self.assertIn("-c core.fsmonitor=false", c)
        d = [c for c in cmds if " diff " in c][0]
        for flag in ("--no-ext-diff", "--no-textconv", "--no-color", "--unified=0"):
            self.assertIn(flag, d)

    def test_clean_file_runs_nothing(self):
        home, _, marks = hook_repo(self.tmp, "clean")
        self.assertEqual(run_step_one(home), ("可以改", 2))
        self.assertEqual(os.listdir(marks), [])

    def test_changed_file_runs_nothing(self):
        # 改過的檔外部 diff、textconv 才會被叫：第 3 步核對那次也不能跑
        home, path, marks = hook_repo(self.tmp, "dirty")
        with open(path, encoding="utf-8") as f:
            t = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(t.replace("0.9.44", "0.9.58"))
        self.assertTrue(verdict_after_edit(home, "0.9.44", "0.9.58"))
        self.assertEqual(os.listdir(marks), [])


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class RestoreReadCheck(unittest.TestCase):
    """收尾 PR ②b：改回後 diff 空還不夠，再用 Read 核「抄自」那行跟改之前一字不差。
    例：專案設定換行轉換時，改回成 CRLF，git diff 是空的、檔案其實不一樣。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="custom14r-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "h")
        os.makedirs(os.path.join(self.home, os.path.dirname(REL)))
        subprocess.run(["git", "init", "-q", self.home], check=True, env=GIT_ENV)
        with open(os.path.join(self.home, ".gitattributes"), "w") as f:
            f.write("*.md text eol=lf\n")
        self.path = os.path.join(self.home, REL)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("---\nname: buddyos-todo\n---\n抄自 buddyos-todo 0.9.44\n內容\n")
        subprocess.run(["git", "-C", self.home, "add", "-A"], check=True, env=GIT_ENV)
        subprocess.run(["git", "-C", self.home, "commit", "-q", "-m", "init"], check=True, env=GIT_ENV)

    def test_doc_says_read_check(self):
        t = item14()
        self.assertIn("改之前先用 Read 記下「抄自」那行的原文", t)
        self.assertIn("再用 Read 讀一次，那行跟改之前記的原文一字不差", t)

    def test_crlf_restore_stops(self):
        def bad(p):
            with open(p, "wb") as f:
                f.write("---\nname: buddyos-todo\n---\n抄自 buddyos-todo 0.9.58\n內容改了\n".encode("utf-8"))
            return True
        def crlf_back(p):
            with open(p, "wb") as f:
                f.write("---\r\nname: buddyos-todo\r\n---\r\n抄自 buddyos-todo 0.9.44\r\n內容\r\n".encode("utf-8"))
            return True
        self.assertEqual(run_steps(self.home, self.path, "0.9.44", "0.9.58", bad, crlf_back), "停")


def version_case(recorded, this, folder_newer=False):
    """第 14 項怎麼查的版本分流（照 checklist）：回 "☑"（一樣）、"不改"（記的較新或資料夾較新）、"比對"、"②"（缺段、非數字）。"""
    if folder_newer:
        return "不改"
    if recorded is None:
        return "②"
    def parts(v):
        core = v.split("-", 1)[0]
        return tuple(int(x) for x in core.split(".")) if re.fullmatch(r"\d+\.\d+\.\d+", core) else None
    a, b = parts(recorded), parts(this)
    if a is None or b is None:
        return "②"
    if a == b:
        return "☑"
    return "不改" if a > b else "比對"


class VersionShape(unittest.TestCase):
    """收尾 PR ②d：缺第三段（0.9）、非數字段（0.9.x）一律當 ②，不比大小、不自動改。"""

    def test_doc(self):
        t = item14()
        self.assertIn("缺第三段（例：`0.9`）", t)
        self.assertIn("有非數字的段（例：`0.9.x`）", t)
        self.assertIn("一律當 ②、不比大小、不自動改", t)

    def test_cases(self):
        self.assertEqual(version_case("0.9", "0.9.58"), "②")
        self.assertEqual(version_case("0.9.x", "0.9.58"), "②")
        self.assertEqual(version_case("0.9.44", "0.9.58"), "比對")
        self.assertEqual(version_case("0.9.58-dev", "0.9.58"), "☑")


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class NoWriteAfterwards(unittest.TestCase):
    """收尾 PR ②f（#141 第 2 輪漏測）：新版擋寫入；改回失敗（停）後，清單後面「全部做」做完也不再寫。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="custom14w-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "h")
        os.makedirs(os.path.join(self.home, os.path.dirname(REL)))
        subprocess.run(["git", "init", "-q", self.home], check=True, env=GIT_ENV)
        self.path = os.path.join(self.home, REL)

    def write(self, ver):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("---\nname: buddyos-todo\n---\n抄自 buddyos-todo %s\n內容\n" % ver)
        subprocess.run(["git", "-C", self.home, "add", "-A"], check=True, env=GIT_ENV)
        subprocess.run(["git", "-C", self.home, "commit", "-q", "-m", "init"], check=True, env=GIT_ENV)
        with open(self.path, "rb") as f:
            return f.read(), os.stat(self.path).st_mtime_ns

    def session(self, recorded, this, folder_newer, edit, restore, then_do_all):
        """模擬一場升級：先跑第 14 項，再照「全部做」跑清單其他件；回傳第 14 項碰檔的次數。"""
        writes = []
        def counted(fn):
            def g(p):
                writes.append(p)
                return fn(p)
            return g
        case = version_case(recorded, this, folder_newer)
        stopped = False
        if case == "比對":
            verdict, _ = run_step_one(self.home)
            if verdict == "可以改":
                r = run_steps(self.home, self.path, recorded, this, counted(edit), counted(restore))
                stopped = (r == "停")
        if then_do_all and not stopped and case == "比對":
            pass  # ② 照舊先問，「全部做」不代答：這裡不寫
        return len(writes), stopped

    def test_newer_recorded_not_written(self):
        before, mt = self.write("0.9.60")
        n, _ = self.session("0.9.60", "0.9.58", False, lambda p: True, lambda p: True, True)
        self.assertEqual(n, 0)
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(os.stat(self.path).st_mtime_ns, mt)

    def test_folder_newer_not_written(self):
        before, mt = self.write("0.9.44")
        n, _ = self.session("0.9.44", "0.9.58", True, lambda p: True, lambda p: True, True)
        self.assertEqual(n, 0)
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_stop_then_do_all_never_writes_again(self):
        self.write("0.9.44")
        def bad(p):
            with open(p, encoding="utf-8") as f:
                t = f.read()
            with open(p, "w", encoding="utf-8") as f:
                f.write(t.replace("內容", "內容改了"))
            return True
        n, stopped = self.session("0.9.44", "0.9.58", False, bad, lambda p: False, True)
        self.assertTrue(stopped)
        self.assertEqual(n, 2)  # 改一次、試改回一次，之後不再碰
        t = item14()
        self.assertIn("使用者說「下一件」「全部做」也不再寫", t)


class Wording(unittest.TestCase):
    """收尾 PR ②c、②e：跳框前那句的措辭；buddyos-todo SKILL 第 16 行改成跟 checklist 一樣的判斷。"""

    def test_prompt_wording(self):
        t = item14()
        self.assertIn("檔案目前沒有尚未加入存檔點的修改", t)
        self.assertNotIn("沒有還沒存的改動", t)
        self.assertIn("這兩個查詢只讀內容、不會改你的檔案（如果你自己設過 git 的轉換程式或分頁程式，會照你的設定跑）", t)
        self.assertNotIn("不跑其他程式」就靠", t)
        self.assertNotIn("也不跑其他程式", t)
        self.assertNotIn("按允許是安全的", t)

    def test_todo_skill_wording(self):
        t = read(SKILLS, "buddyos-todo", "SKILL.md")
        self.assertNotIn("plugin 附的做法這段期間沒有新內容", t)
        self.assertRegex(t, CO + "有的，你那份都有（只差空白、你多寫的不算）")


class VersionGuard(unittest.TestCase):
    """#141 第 1 輪 P2-3：custom 記的版本比這一版新 → 不自動改（只比數字、尾巴拿掉）。"""

    def test_compare(self):
        self.assertGreater(vtuple("0.9.60"), vtuple("0.9.59"))
        self.assertGreater(vtuple("0.9.100"), vtuple("0.9.99"))
        self.assertEqual(vtuple("0.9.58-dev"), vtuple("0.9.58"))
        self.assertLess(vtuple("0.9.44"), vtuple("0.9.58"))


class Docs(unittest.TestCase):
    def test_no_old_wording(self):
        files = {
            "buddyos-todo/SKILL.md": read(SKILLS, "buddyos-todo", "SKILL.md"),
            "buddyos-todo/README.md": read(SKILLS, "buddyos-todo", "README.md"),
        }
        # docs/ 兩份說明頁這個版本整個拿掉（pack/company-files.txt [external-exclude]）：在才驗
        for name in ("agent-guide.html", "playbook.html"):
            path = os.path.join(PLUGIN, "docs", name)
            if os.path.exists(path):
                files[name] = read(path)
        for name, text in files.items():
            with self.subTest(name):
                self.assertNotIn("不會自動改你的版本", text)
                self.assertNotIn("不自動改 custom", text)
                self.assertNotIn("提醒主人要不要看差異；", text.replace("才提醒主人要不要看差異；", ""))
                self.assertRegex(text, CO + "這段期間沒有新內容|" + CO + "沒有新內容|" + CO + "沒有你缺的內容|" + CO + "有的，你那份都有")
                self.assertNotIn("差異只有你自己改的", text)


if __name__ == "__main__":
    unittest.main()
