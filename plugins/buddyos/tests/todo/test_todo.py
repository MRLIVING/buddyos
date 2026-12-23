#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""todo.py 的測試（只用標準庫 unittest）。

全部在暫存資料夾建假的助理資料夾（家），不碰真實待辦。
受測的程式是 plugin 範本裡那份（plugins/buddyos/skills/buddyos-create/files/000_Agent/scripts/todo/todo.py）。
跑法（toolkit 根目錄）：python3 plugins/buddyos/tests/todo/test_todo.py -v
"""

import contextlib
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]  # plugins/buddyos
TEMPLATE = PLUGIN / "skills" / "buddyos-create" / "files"
HERE = TEMPLATE / "000_Agent" / "scripts" / "todo"
sys.path.insert(0, str(HERE))
import todo  # noqa: E402

NOW = dt.datetime(2026, 10, 30, 14, 30)


class FixedDatetime(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW


def make_home(base, name="home"):
    h = Path(base) / name
    (h / "000_Agent").mkdir(parents=True)
    (h / ".buddyos.env").write_text("TEMPLATE_VERSION=test\n", encoding="utf-8")
    (h / "100_Todo").mkdir()
    (h / "400_Project").mkdir()
    return h


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="todo-test-")
        self.home = make_home(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.object(todo.dt, "datetime", FixedDatetime)
        p.start()
        self.addCleanup(p.stop)

    def run_cmd(self, *args, root=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = todo.main(["--root", str(root or self.home), *args])
        return code, out.getvalue(), err.getvalue()

    def ok(self, *args, **kw):
        code, out, err = self.run_cmd(*args, **kw)
        self.assertEqual(code, 0, f"指令失敗：{args}\nstdout:{out}\nstderr:{err}")
        return out

    def fail_(self, *args, **kw):
        code, out, err = self.run_cmd(*args, **kw)
        self.assertNotEqual(code, 0, f"應該失敗卻成功：{args}\n{out}")
        return err

    def open_files(self, sub="100_Todo"):
        d = self.home / sub
        return sorted(f.name for f in d.iterdir() if f.is_file() and todo.NAME_RE.match(f.name))

    def add_project(self, name):
        (self.home / "400_Project" / name).mkdir(parents=True)


# ---------- new / done / update / list / index ----------

class TestBasic(Base):
    def test_new_non_project(self):
        out = self.ok("new", "--title", "回廠商報價", "--due", "2026-11-01", "--assign", "阿明")
        self.assertIn("已建：100_Todo/2026-10-30-1430-回廠商報價.md", out)
        meta, body = todo.parse(self.home / "100_Todo/2026-10-30-1430-回廠商報價.md")
        self.assertEqual(meta["status"], "想做")
        self.assertEqual(meta["due"], "2026-11-01")
        self.assertEqual(meta["created"], "2026-10-30")
        self.assertIn("# 回廠商報價", body)
        self.assertTrue((self.home / "100_Todo" / todo.INDEX_NAME).is_file())

    def test_new_project_and_missing_project(self):
        self.add_project("雙11")
        self.ok("new", "--title", "對設計稿", "--project", "雙11", "--status", "進行中")
        self.assertEqual(len(self.open_files("400_Project/雙11/todo")), 1)
        err = self.fail_("new", "--title", "x", "--project", "不存在")
        self.assertIn("找不到專案資料夾", err)

    def test_new_bad_status_and_date(self):
        self.assertIn("status 只能是", self.fail_("new", "--title", "a", "--status", "做了"))
        self.assertIn("YYYY-MM-DD", self.fail_("new", "--title", "a", "--due", "2026/11/1"))

    def test_new_created_slots(self):
        self.ok("new", "--title", "舊的一", "--created", "2026-10-01")
        self.ok("new", "--title", "舊的二", "--created", "2026-10-01")
        names = self.open_files()
        self.assertEqual(names, ["2026-10-01-0900-舊的一.md", "2026-10-01-0901-舊的二.md"])

    def test_same_name_not_overwritten(self):
        self.ok("new", "--title", "同名")
        f = self.home / "100_Todo/2026-10-30-1430-同名.md"
        before = f.read_text(encoding="utf-8")
        err = self.fail_("new", "--title", "同名", "--body", "不一樣")
        self.assertIn("同名檔已存在", err)
        self.assertEqual(f.read_text(encoding="utf-8"), before)

    def test_done_moves_to_archive(self):
        self.ok("new", "--title", "要做完")
        out = self.ok("done", "要做完")
        self.assertIn("已完成", out)
        dest = self.home / "100_Todo/archive/2026-10-30-1430-要做完.md"
        self.assertTrue(dest.is_file())
        self.assertEqual(self.open_files(), [])
        self.assertEqual(todo.parse(dest)[0]["done"], "2026-10-30")

    def test_done_archive_collision_not_overwritten(self):
        self.ok("new", "--title", "撞名")
        arch = self.home / "100_Todo/archive"
        arch.mkdir()
        (arch / "2026-10-30-1430-撞名.md").write_text("舊的", encoding="utf-8")
        err = self.fail_("done", "撞名")
        self.assertIn("archive 已有同名檔", err)
        self.assertEqual((arch / "2026-10-30-1430-撞名.md").read_text(encoding="utf-8"), "舊的")
        self.assertEqual(len(self.open_files()), 1)

    def test_done_ambiguous(self):
        self.ok("new", "--title", "回報價A")
        self.ok("new", "--title", "回報價B", "--created", "2026-10-29")
        err = self.fail_("done", "回報價")
        self.assertIn("對到 2 件", err)

    def test_update_fields(self):
        self.ok("new", "--title", "改欄位")
        out = self.ok("update", "改欄位", "--status", "等回覆", "--assign", "小美", "--due", "2026-11-02")
        self.assertIn("status: 想做 → 等回覆", out)
        meta, _ = todo.parse(self.home / "100_Todo/2026-10-30-1430-改欄位.md")
        self.assertEqual((meta["status"], meta["assign"], meta["due"]), ("等回覆", "小美", "2026-11-02"))
        self.assertIn("沒有變更", self.ok("update", "改欄位", "--status", "等回覆"))

    def test_update_title_renames(self):
        self.ok("new", "--title", "舊標題")
        out = self.ok("update", "舊標題", "--title", "新標題")
        self.assertIn("檔名: 2026-10-30-1430-舊標題.md → 2026-10-30-1430-新標題.md", out)
        f = self.home / "100_Todo/2026-10-30-1430-新標題.md"
        self.assertTrue(f.is_file())
        self.assertFalse((self.home / "100_Todo/2026-10-30-1430-舊標題.md").exists())
        meta, body = todo.parse(f)
        self.assertEqual(meta["title"], "新標題")
        self.assertIn("# 新標題", body)
        self.assertIn("新標題", (self.home / "100_Todo" / todo.INDEX_NAME).read_text(encoding="utf-8"))

    def test_update_title_collision(self):
        self.ok("new", "--title", "甲")
        (self.home / "100_Todo/2026-10-30-1430-乙.md").write_text("別的檔", encoding="utf-8")
        err = self.fail_("update", "2026-10-30-1430-甲.md", "--title", "乙")
        self.assertIn("改名後的檔名已存在", err)
        self.assertEqual(todo.parse(self.home / "100_Todo/2026-10-30-1430-甲.md")[0]["title"], "甲")
        self.assertEqual((self.home / "100_Todo/2026-10-30-1430-乙.md").read_text(encoding="utf-8"), "別的檔")

    def test_update_title_long_truncates_filename(self):
        self.ok("new", "--title", "短")
        long = "一二三四五六七八九十一二三四五六七八九十多出來"
        self.ok("update", "短", "--title", long)
        f = self.home / "100_Todo" / f"2026-10-30-1430-{long[:20]}.md"
        self.assertTrue(f.is_file())
        self.assertEqual(todo.parse(f)[0]["title"], long)

    def test_list_and_json(self):
        self.add_project("P")
        self.ok("new", "--title", "甲", "--status", "進行中")
        self.ok("new", "--title", "乙", "--project", "P", "--due", "2026-10-01")
        out = self.ok("list")
        self.assertIn("共 2 件", out)
        data = json.loads(self.ok("list", "--json"))
        self.assertEqual(len(data), 2)
        self.assertEqual(len(json.loads(self.ok("list", "--json", "--project", "非專案"))), 1)
        od = self.ok("list", "--overdue")
        self.assertIn("乙", od)
        self.assertIn("共 1 件", od)

    def test_index(self):
        self.ok("new", "--title", "甲", "--status", "進行中")
        out = self.ok("index")
        self.assertIn("1 件未完成", out)
        text = (self.home / "100_Todo" / todo.INDEX_NAME).read_text(encoding="utf-8")
        self.assertIn("## 非專案", text)
        self.assertIn("### 進行中", text)


# ---------- find ----------

class TestFind(Base):
    def test_find_open_and_done(self):
        self.ok("new", "--title", "甲", "--source", "chat:abc123")
        self.ok("new", "--title", "乙", "--source", "chat:abc123 補充", "--created", "2026-10-01")
        self.ok("done", "乙")
        out = self.ok("find", "--source", "abc123")
        self.assertIn("[未完成] 甲", out)
        self.assertIn("[已做完｜done：2026-10-30] 乙", out)
        data = json.loads(self.ok("find", "--source", "abc123", "--json"))
        states = sorted(d["done_state"] for d in data)
        self.assertEqual(states, ["已做完", "未完成"])
        self.assertTrue(all("path" in d for d in data))
        self.assertIn("沒有", self.ok("find", "--source", "zzz"))


# ---------- 找家 ----------

class TestFindHome(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="todo-home-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = make_home(self.tmp, "home")
        self.other = self.tmp / "elsewhere"
        self.other.mkdir()
        self.fake_user = self.tmp / "user"
        self.fake_user.mkdir()

    def fh(self, **kw):
        kw.setdefault("env", {})
        kw.setdefault("cwd", self.other)
        kw.setdefault("script", self.other / "todo.py")
        kw.setdefault("user_home", self.fake_user)
        return todo.find_home(**kw)

    def test_root_arg_wins(self):
        other_home = make_home(self.tmp, "home2")
        root, how, warn = self.fh(arg_root=str(other_home), env={todo.HOME_ENV: str(self.home)}, cwd=self.home)
        self.assertEqual(root, other_home.resolve())
        self.assertEqual(how, "--root")
        self.assertEqual(warn, "")

    def test_root_arg_not_dir(self):
        with self.assertRaises(todo.TodoError):
            self.fh(arg_root=str(self.tmp / "nope"))

    def test_root_arg_not_home_warns(self):
        root, how, warn = self.fh(arg_root=str(self.other))
        self.assertEqual(root, self.other.resolve())
        self.assertIn("不像助理資料夾", warn)

    def test_env(self):
        root, how, _ = self.fh(env={todo.HOME_ENV: str(self.home)})
        self.assertEqual(root, self.home.resolve())
        self.assertIn(todo.HOME_ENV, how)

    def test_walk_up_from_cwd(self):
        deep = self.home / "400_Project" / "A" / "todo"
        deep.mkdir(parents=True)
        root, how, _ = self.fh(cwd=deep)
        self.assertEqual(root, self.home.resolve())
        self.assertIn("目前資料夾", how)

    def test_needs_both_marks(self):
        half = self.tmp / "half"
        (half / "000_Agent").mkdir(parents=True)  # 沒有 .buddyos.env
        with self.assertRaises(todo.TodoError):
            self.fh(cwd=half)

    def test_script_location(self):
        root, how, _ = self.fh(script=self.home / "000_Agent" / "scripts" / "todo" / "todo.py")
        self.assertEqual(root, self.home.resolve())
        self.assertIn("程式所在位置", how)

    def test_cwd_beats_script_location(self):
        other_home = make_home(self.tmp, "home2")
        root, _, _ = self.fh(cwd=other_home, script=self.home / "000_Agent" / "x.py")
        self.assertEqual(root, other_home.resolve())

    def test_address_card(self):
        (self.fake_user / ".buddyos").mkdir()
        (self.fake_user / ".buddyos" / "home").write_text(str(self.home) + "\n", encoding="utf-8")
        root, how, _ = self.fh()
        self.assertEqual(root, self.home.resolve())
        self.assertIn("地址卡", how)

    def test_address_card_wrong_path(self):
        (self.fake_user / ".buddyos").mkdir()
        (self.fake_user / ".buddyos" / "home").write_text(str(self.tmp / "gone"), encoding="utf-8")
        with self.assertRaises(todo.TodoError) as cm:
            self.fh()
        self.assertIn("--root", str(cm.exception))
        self.assertIn(todo.HOME_ENV, str(cm.exception))

    def test_cli_subprocess(self):
        """真的用指令跑：程式放在家外面，從家裡跑 → 找得到；從別處跑 → 報錯、回非 0。"""
        script_dir = self.tmp / "plugin"
        script_dir.mkdir()
        shutil.copy(HERE / "todo.py", script_dir / "todo.py")
        env = dict(os.environ, HOME=str(self.fake_user), USERPROFILE=str(self.fake_user))
        env.pop(todo.HOME_ENV, None)
        r = subprocess.run([sys.executable, str(script_dir / "todo.py"), "list"], cwd=self.home,
                           env=env, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        self.assertIn("沒有符合的未完成待辦", r.stdout.decode("utf-8"))
        r = subprocess.run([sys.executable, str(script_dir / "todo.py"), "list"], cwd=self.other,
                           env=env, capture_output=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("找不到助理資料夾", r.stderr.decode("utf-8"))
        env[todo.HOME_ENV] = str(self.home)
        r = subprocess.run([sys.executable, str(script_dir / "todo.py"), "list"], cwd=self.other,
                           env=env, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))

    def test_cli_utf8_output_with_ascii_locale(self):
        """模擬終端機不是 UTF-8（像 Windows cp950／ascii），印中文不炸。"""
        env = dict(os.environ, PYTHONIOENCODING="ascii", PYTHONUTF8="0",
                   HOME=str(self.fake_user), USERPROFILE=str(self.fake_user))
        env.pop(todo.HOME_ENV, None)
        r = subprocess.run([sys.executable, str(HERE / "todo.py"), "--root", str(self.home), "new",
                            "--title", "中文標題"], env=env, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("已建", r.stdout.decode("utf-8"))


# ---------- Windows 相關 ----------

class TestWindows(Base):
    def test_bad_chars_removed(self):
        self.ok("new", "--title", '問 A/B: 要不要*改?"<>|#^[x] ')
        names = self.open_files()
        self.assertEqual(len(names), 1)
        part = names[0][16:-3]
        for ch in '\\/:*?"<>|#^[]':
            self.assertNotIn(ch, part)
        self.assertEqual(todo.parse(self.home / "100_Todo" / names[0])[0]["title"], '問 A/B: 要不要*改?"<>|#^[x]')

    def test_trailing_dots_spaces(self):
        self.assertEqual(todo.safe_title("報價...  "), "報價")
        self.assertEqual(todo.safe_title("  報價 . "), "報價")
        # 截到 20 字後結尾剛好是空白或句點也要去掉
        t, cut = todo.filename_title("一二三四五六七八九十一二三四五六七八九. 後面")
        self.assertTrue(cut)
        self.assertFalse(t.endswith(".") or t.endswith(" "))

    def test_reserved_names(self):
        self.assertEqual(todo.safe_title("CON"), "CON_")
        self.assertEqual(todo.safe_title("nul"), "nul_")
        self.assertEqual(todo.safe_title("COM1"), "COM1_")
        self.assertEqual(todo.safe_title("CONSOLE"), "CONSOLE")
        self.assertTrue(todo.name_problems("CON.md"))

    def test_control_chars_and_empty(self):
        self.assertEqual(todo.safe_title("a\tb\x01c"), "abc")
        with self.assertRaises(todo.TodoError):
            todo.safe_title('///***')

    def test_crlf_and_bom_parsed(self):
        f = self.home / "100_Todo/2026-10-01-0900-手寫.md"
        f.write_bytes("﻿---\r\ntitle: 手寫\r\nstatus: 進行中\r\n---\r\n\r\n# 手寫\r\n".encode("utf-8"))
        data = json.loads(self.ok("list", "--json"))
        self.assertEqual(data[0]["status"], "進行中")

    def test_written_with_lf(self):
        self.ok("new", "--title", "換行")
        raw = (self.home / "100_Todo/2026-10-30-1430-換行.md").read_bytes()
        self.assertNotIn(b"\r\n", raw)

    def test_safe_move_no_overwrite(self):
        a = self.home / "a.md"
        b = self.home / "sub" / "b.md"
        a.write_text("A", encoding="utf-8")
        b.parent.mkdir()
        b.write_text("B", encoding="utf-8")
        with self.assertRaises(todo.TodoError):
            todo.safe_move(a, b)
        self.assertEqual(b.read_text(encoding="utf-8"), "B")
        self.assertTrue(a.exists())
        c = self.home / "sub" / "c.md"
        todo.safe_move(a, c)
        self.assertFalse(a.exists())
        self.assertEqual(c.read_text(encoding="utf-8"), "A")

    def test_safe_move_rename_fallback(self):
        """模擬 Windows／不支援 hard link 的檔案系統：走 os.rename 也不覆蓋。"""
        a = self.home / "a.md"
        a.write_text("A", encoding="utf-8")
        with mock.patch.object(todo.os, "link", side_effect=OSError("no link")):
            todo.safe_move(a, self.home / "x.md")
        self.assertTrue((self.home / "x.md").is_file())
        with mock.patch.object(todo, "USE_LINK", False):
            (self.home / "y.md").write_text("Y", encoding="utf-8")
            with self.assertRaises(todo.TodoError):
                todo.safe_move(self.home / "x.md", self.home / "y.md")
        self.assertEqual((self.home / "y.md").read_text(encoding="utf-8"), "Y")


# ---------- check ----------

def write_todo(path, head, body="\n# x\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\n" + head.strip("\n") + "\n---\n" + body, encoding="utf-8")


class TestCheck(Base):
    def test_clean(self):
        self.ok("new", "--title", "乾淨")
        out = self.ok("check")
        self.assertIn("問題 0 個", out)
        self.assertIn("總表：跟現況一致", out)

    def test_report_only_does_not_write(self):
        f = self.home / "100_Todo/2026-10-01-0900-手寫.md"
        write_todo(f, "title: 手寫\nstatus: 想做\ndue: 2026/11/3")
        before = f.read_text(encoding="utf-8")
        out = self.ok("check")
        self.assertIn("--fix 會改成 2026-11-03", out)
        self.assertIn("缺欄位 assign", out)
        self.assertEqual(f.read_text(encoding="utf-8"), before)
        self.assertFalse((self.home / "100_Todo" / todo.INDEX_NAME).exists())

    def test_fix(self):
        self.add_project("P")
        f = self.home / "400_Project/P/todo/2026-10-01-0900-手寫.md"
        write_todo(f, "title: 手寫\nstatus: 等別人回覆\ndue: 2026.11.3\ncreated:\nproject:")
        out = self.ok("check", "--fix")
        meta, _ = todo.parse(f)
        self.assertEqual(meta["status"], "等回覆")
        self.assertEqual(meta["due"], "2026-11-03")
        self.assertEqual(meta["created"], "2026-10-01")
        self.assertEqual(meta["project"], "P")
        for k in todo.KEYS:
            self.assertIn(k, meta)
        self.assertIn("總表已更新", out)
        self.assertIn("問題 0 個", self.ok("check"))

    def test_problems_listed_not_fixed(self):
        f = self.home / "100_Todo/2026-10-01-0900-錯很多.md"
        write_todo(f, "title: 錯很多\nstauts: 進行中\ndue: 明天\nproject: 不存在\ndone: 2026-10-02\n標籤: x",
                   body="\n# 錯很多\n- [ ] 這行會被早安當待辦\n")
        bad_name = self.home / "100_Todo/回報價.md"
        write_todo(bad_name, "title: 回報價\nstatus: 想做")
        wrong_place = self.home / "400_Project/Q/2026-10-01-0900-放錯.md"
        write_todo(wrong_place, "title: 放錯\nstatus: 想做")
        no_head = self.home / "100_Todo/2026-10-02-0900-沒檔頭.md"
        no_head.write_text("# 沒檔頭\n", encoding="utf-8")
        out = self.ok("check", "--fix")
        self.assertIn("「stauts」疑似拼錯，應該是「status」", out)
        self.assertIn("due「明天」不是有效日期", out)
        self.assertIn("放錯位置：檔頭 project 是「不存在」", out)
        self.assertIn("寫了 done", out)
        self.assertIn("不認識的欄位「標籤」", out)
        self.assertIn("頂層的「- [ ]」", out)
        self.assertIn("100_Todo/回報價.md", out)
        self.assertIn("400_Project/Q/2026-10-01-0900-放錯.md", out)
        self.assertIn("沒有檔頭", out)
        meta, _ = todo.parse(f)
        self.assertEqual(meta["due"], "明天")          # 認不出的不改
        self.assertEqual(meta["stauts"], "進行中")     # 拼錯的不自己改
        self.assertNotIn("status", meta)               # 也不補一個空 status 蓋掉線索
        self.assertEqual(no_head.read_text(encoding="utf-8"), "# 沒檔頭\n")

    def test_archive_missing_done_and_bad_filename_date(self):
        f = self.home / "100_Todo/archive/2026-13-01-0900-月份錯.md"
        write_todo(f, "title: 月份錯\nstatus: 想做\nassign:\nflow:\ndue:\nproject:\ncreated: 2026-10-01\ndone:\nsource:")
        out = self.ok("check")
        self.assertIn("不是有效的日期時間", out)
        self.assertIn("done 是空的", out)

    def test_old_topic_files_skipped(self):
        (self.home / "100_Todo/廠商報價.md").write_text("# 廠商報價\n- [ ] 回報價\n", encoding="utf-8")
        out = self.ok("check")
        self.assertIn("1 個不是新格式的檔", out)
        self.assertIn("問題 0 個", out)


# ---------- migrate ----------

TOPIC = """# 廠商報價
- [ ] 回廠商報價（記錄日期：2026-10-05）
  - 等阿明給數字
  - [ ] 子待辦一
- [x] 已經做完的（記錄日期：2026-10-01）
  - 不該轉
- [ ] 沒有日期的待辦
- [-] 不做了的
"""

PROJECT = """# 雙11 待辦

## 進行中
- [ ] 對設計稿（記錄日期：2026-10-10）
  - 下一步：週五跟設計對

## 等別人回覆
- [ ] 等廠商回覆檔期（記錄日期：2026-10-11）

## 要討論
- [ ] 定折扣（記錄日期：2026-10-12）

## 想做
- [ ] 做 EDM
- [x] 做完的
"""


class TestMigrate(Base):
    def setUp(self):
        super().setUp()
        (self.home / "100_Todo/廠商報價.md").write_text(TOPIC, encoding="utf-8")
        (self.home / "100_Todo/README.md").write_text("# 說明\n- [ ] 範例不能轉\n", encoding="utf-8")
        (self.home / "100_Todo/00_待辦總表.md").write_text("- [ ] 總表不能轉\n", encoding="utf-8")
        (self.home / "100_Todo/待整理.md").write_text("- [ ] 收件匣不能轉\n", encoding="utf-8")
        (self.home / "100_Todo/drafts").mkdir()
        (self.home / "100_Todo/drafts/草稿.md").write_text("- [ ] 草稿不能轉\n", encoding="utf-8")
        (self.home / "100_Todo/archive").mkdir()
        (self.home / "100_Todo/archive/舊的.md").write_text("- [ ] 封存不能轉\n", encoding="utf-8")
        self.add_project("雙11")
        (self.home / "400_Project/雙11/雙11_待辦.md").write_text(PROJECT, encoding="utf-8")
        (self.home / "400_Project/雙11/README.md").write_text("- [ ] 名片不能轉\n", encoding="utf-8")
        old = dt.datetime(2026, 9, 20, 12, 0).timestamp()
        os.utime(self.home / "100_Todo/廠商報價.md", (old, old))

    def all_todos(self):
        return json.loads(self.ok("list", "--json"))

    def test_preview_writes_nothing(self):
        snapshot = sorted(str(p) for p in self.home.rglob("*"))
        out = self.ok("migrate")
        self.assertIn("預覽", out)
        self.assertIn("要轉 6 件", out)
        self.assertIn("會建：回廠商報價", out)
        self.assertIn("會建：沒有日期的待辦", out)
        self.assertIn("created 2026-09-20（檔案修改日）", out)
        self.assertIn("會建：等廠商回覆檔期（400_Project/雙11/雙11_待辦.md 第 8 行 → 400_Project/雙11/todo/｜等回覆", out)
        for s in ("已經做完的", "不做了的", "範例不能轉", "總表不能轉", "收件匣不能轉", "草稿不能轉", "封存不能轉", "名片不能轉"):
            self.assertNotIn(s, out)
        self.assertIn("待整理.md 是收件匣", out)
        self.assertEqual(sorted(str(p) for p in self.home.rglob("*")), snapshot)

    def test_apply_and_idempotent(self):
        out = self.ok("migrate", "--apply")
        self.assertIn("已建", out)
        todos = self.all_todos()
        self.assertEqual(len(todos), 6)
        by = {t["title"]: t for t in todos}
        self.assertEqual(by["回廠商報價"]["created"], "2026-10-05")
        self.assertEqual(by["回廠商報價"]["source"], "舊格式：100_Todo/廠商報價.md")
        self.assertEqual(by["沒有日期的待辦"]["created"], "2026-09-20")
        self.assertEqual(by["對設計稿"]["status"], "進行中")
        self.assertEqual(by["等廠商回覆檔期"]["status"], "等回覆")
        self.assertEqual(by["定折扣"]["status"], "要討論")
        self.assertEqual(by["做 EDM"]["status"], "想做")
        self.assertEqual(by["做 EDM"]["project"], "雙11")
        self.assertTrue(by["做 EDM"]["path"].startswith("400_Project/雙11/todo/"))
        body = (self.home / by["回廠商報價"]["path"]).read_text(encoding="utf-8")
        self.assertIn("- 等阿明給數字", body)
        self.assertIn("- 子待辦：子待辦一", body)
        self.assertNotIn("- [ ]", body)
        # 舊檔沒動
        self.assertTrue((self.home / "100_Todo/廠商報價.md").is_file())
        self.assertIn("建議搬進 archive/", out)
        # 重跑不重建
        out2 = self.ok("migrate", "--apply")
        self.assertIn("要轉 0 件、之前已轉過 6 件", out2)
        self.assertEqual(len(self.all_todos()), 6)
        # 做完搬 archive 後重跑也不重建
        self.ok("done", by["做 EDM"]["path"])
        out3 = self.ok("migrate")
        self.assertIn("要轉 0 件", out3)
        # check 新建的都合格
        self.assertIn("問題 0 個", self.ok("check"))

    def test_archive_old(self):
        out = self.ok("migrate", "--archive-old")  # 還沒轉 → 不搬
        self.assertTrue((self.home / "100_Todo/廠商報價.md").is_file())
        self.assertIn("還沒轉完", out)
        self.ok("migrate", "--apply")
        # 對應 archive 已有同名 → 不覆蓋
        (self.home / "100_Todo/archive/廠商報價.md").write_text("先佔位", encoding="utf-8")
        out = self.ok("migrate", "--archive-old")
        self.assertIn("沒搬", out)
        self.assertEqual((self.home / "100_Todo/archive/廠商報價.md").read_text(encoding="utf-8"), "先佔位")
        self.assertTrue((self.home / "100_Todo/廠商報價.md").is_file())
        dest = self.home / "400_Project/雙11/todo/archive/雙11_待辦.md"
        self.assertTrue(dest.is_file())
        self.assertFalse((self.home / "400_Project/雙11/雙11_待辦.md").exists())
        self.assertEqual(dest.read_text(encoding="utf-8"), PROJECT)
        # 搬走後新格式還是 6 件，再跑 migrate 不會出事
        self.assertEqual(len(self.all_todos()), 6)
        self.assertIn("要轉 0 件", self.ok("migrate"))

    def test_same_title_twice_in_one_file(self):
        (self.home / "100_Todo/重複.md").write_text("# 重複\n- [ ] 一樣\n- [ ] 一樣\n", encoding="utf-8")
        self.ok("migrate", "--apply")
        titles = [t["title"] for t in self.all_todos()]
        self.assertEqual(titles.count("一樣"), 2)
        self.ok("migrate", "--apply")
        self.assertEqual([t["title"] for t in self.all_todos()].count("一樣"), 2)

    def test_memory_hint(self):
        mem = self.home / "000_Agent/memory"
        mem.mkdir(parents=True)
        (mem / "MEMORY.md").write_text("- [100_Todo/廠商報價.md](../../100_Todo/廠商報價.md)\n", encoding="utf-8")
        out = self.ok("migrate")
        self.assertNotIn("MEMORY.md 有指到", out)  # 還沒轉的不建議搬
        self.ok("migrate", "--apply")
        self.assertIn("MEMORY.md 有指到這個檔", self.ok("migrate"))

    def test_ask_god_index_not_old_topic_file(self):
        """100_Todo/Ask_God.md（Ask_God 的總表，ask.py 產生）不是舊待辦主題檔：check 不列、migrate 不轉、--archive-old 不搬。"""
        idx = self.home / "100_Todo/Ask_God.md"
        idx.write_text("# Ask_God\n\n- 報價含稅還是未稅（誰問：小助理）\n", encoding="utf-8")
        out = self.ok("check")
        self.assertNotIn("Ask_God.md", out)
        self.assertNotIn("Ask_God.md", self.ok("migrate"))
        self.ok("migrate", "--apply")
        out = self.ok("migrate", "--archive-old")
        self.assertNotIn("100_Todo/Ask_God.md →", out)
        self.assertTrue(idx.is_file())
        self.assertFalse((self.home / "100_Todo/archive/Ask_God.md").exists())

    def test_incoming_msg_id_to_source(self):
        """整理訊息記的舊格式待辦（100_Todo/訊息交辦.md）：詳細裡的「編號：」搬進 source，find 找得到、重跑不重建。"""
        (self.home / "100_Todo/訊息交辦.md").write_text(
            "# 訊息交辦\n"
            "- [ ] ［待確認］回覆週四聚餐（記錄日期：2026-10-29）\n"
            "  - 來源：Chat 私訊，阿明 10/29 10:00\n"
            "  - 內容：問週四能不能來\n"
            "  - 編號：chat:spaces/AAA/messages/BBB.CCC\n"
            "- [ ] 沒有編號的交辦（記錄日期：2026-10-29）\n"
            "- [x] ［待確認］已處理的（記錄日期：2026-10-28）\n"
            "  - 編號：email:XYZ\n",
            encoding="utf-8")
        self.ok("migrate", "--apply")
        todos = {t["title"]: t for t in self.all_todos()}
        self.assertIn("［待確認］回覆週四聚餐", todos)
        self.assertIn("沒有編號的交辦", todos)
        self.assertNotIn("［待確認］已處理的", todos)  # 打勾的不轉
        n_before = len(todos)
        self.assertEqual(todos["［待確認］回覆週四聚餐"]["source"], "chat:spaces/AAA/messages/BBB.CCC")
        self.assertTrue(todos["沒有編號的交辦"]["source"].startswith("舊格式："))
        out = self.ok("find", "--source", "BBB.CCC", "--json")
        found = json.loads(out)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["title"], "［待確認］回覆週四聚餐")
        body = next(p for p in (self.home / "100_Todo").glob("*回覆週四聚餐.md")).read_text(encoding="utf-8")
        self.assertIn("- 編號：chat:spaces/AAA/messages/BBB.CCC", body)
        self.assertIn("要轉 0 件", self.ok("migrate"))
        self.ok("migrate", "--apply")
        self.assertEqual(len(self.all_todos()), n_before)


class TemplateInstall(unittest.TestCase):
    """從範本裝出來的位置（<家>/000_Agent/scripts/todo/todo.py）不給 --root 也找得到家；FORMAT.md 跟著在旁邊；總表不放勾選框。"""

    def test_installed_layout(self):
        tmp = tempfile.mkdtemp(prefix="todo-install-")
        self.addCleanup(shutil.rmtree, tmp, True)
        home = make_home(tmp)
        dest = home / "000_Agent" / "scripts" / "todo"
        shutil.copytree(HERE, dest, ignore=shutil.ignore_patterns("__pycache__"))
        self.assertTrue((dest / "FORMAT.md").is_file())
        other = Path(tmp) / "elsewhere"
        other.mkdir()
        fake_user = Path(tmp) / "user"
        fake_user.mkdir()
        env = {k: v for k, v in os.environ.items() if k != "BUDDYOS_AGENT_HOME"}
        env["HOME"] = str(fake_user)
        env["USERPROFILE"] = str(fake_user)
        env["PYTHONIOENCODING"] = "utf-8"
        r = subprocess.run([sys.executable, "-I", str(dest / "todo.py"), "new", "--title", "裝好就能用"],
                           cwd=other, env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        made = list((home / "100_Todo").glob("*-裝好就能用.md"))
        self.assertEqual(len(made), 1)
        index = (home / "100_Todo" / "todo總表.md").read_text(encoding="utf-8")
        self.assertIn("- 裝好就能用（[", index)
        self.assertNotIn("- [ ]", index)


if __name__ == "__main__":
    unittest.main()
