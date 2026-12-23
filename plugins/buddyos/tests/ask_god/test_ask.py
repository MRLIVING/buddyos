#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""ask.py（Ask_God）的測試（只用標準庫 unittest）。

全部在暫存資料夾建假的助理資料夾（家），不碰真實資料。
受測的程式是 plugin 範本裡那份（plugins/buddyos/skills/buddyos-create/files/000_Agent/scripts/ask_god/ask.py）；
另外拿範本裡的 todo.py 跑 check，確認題目檔、總表不會讓待辦程式誤報。
跑法（toolkit 根目錄）：python3 plugins/buddyos/tests/ask_god/test_ask.py -v
"""

import contextlib
import datetime as dt
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]  # plugins/buddyos
SCRIPTS = PLUGIN / "skills" / "buddyos-create" / "files" / "000_Agent" / "scripts"
sys.path.insert(0, str(SCRIPTS / "ask_god"))
sys.path.insert(0, str(SCRIPTS / "todo"))
import ask  # noqa: E402
import todo  # noqa: E402

NOW = dt.datetime(2026, 10, 31, 9, 30)


class FixedDatetime(dt.datetime):
    now_value = NOW

    @classmethod
    def now(cls, tz=None):
        return cls.now_value


def make_home(base):
    h = Path(base) / "home"
    (h / "000_Agent").mkdir(parents=True)
    (h / ".buddyos.env").write_text("TEMPLATE_VERSION=test\n", encoding="utf-8")
    (h / "100_Todo").mkdir()
    (h / "400_Project").mkdir()
    return h


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ask-test-")
        self.home = make_home(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        FixedDatetime.now_value = NOW
        p = mock.patch.object(ask.dt, "datetime", FixedDatetime)
        p.start()
        self.addCleanup(p.stop)

    def set_now(self, d):
        FixedDatetime.now_value = d

    def run_cmd(self, *args, mod=None):
        mod = mod or ask
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = mod.main(["--root", str(self.home), *args])
        return code, out.getvalue(), err.getvalue()

    def ok(self, *args, **kw):
        code, out, err = self.run_cmd(*args, **kw)
        self.assertEqual(code, 0, f"指令失敗：{args}\nstdout:{out}\nstderr:{err}")
        return out

    def fail_(self, *args, **kw):
        code, out, err = self.run_cmd(*args, **kw)
        self.assertNotEqual(code, 0, f"應該失敗卻成功：{args}\n{out}")
        return code, out, err

    def qdir(self, sub=""):
        d = self.home / "100_Todo" / "ask_god"
        return d / sub if sub else d

    def files(self, sub=""):
        d = self.qdir(sub)
        if not d.is_dir():
            return []
        return sorted(f.name for f in d.iterdir() if f.is_file() and ask.NAME_RE.match(f.name))

    def index(self):
        return (self.home / "100_Todo" / ask.INDEX_NAME).read_text(encoding="utf-8")

    def new(self, title, frm="小助理", *extra):
        return self.ok("new", "--title", title, "--from", frm, *extra)


# ---------- new ----------

class TestNew(Base):
    def test_new_writes_file_and_index(self):
        out = self.new("參考資料清單要不要建", "buddyos-memory-tidy", "--about", "000_Agent/memory/MEMORY.md",
                       "--question", "索引有 12 行參考檔", "--option", "建清單", "--option", "先照舊",
                       "--recommend", "A，開場讀的變短")
        name = "2026-10-31-0930-參考資料清單要不要建.md"
        self.assertIn(f"已建：100_Todo/ask_god/{name}", out)
        meta, body = ask.parse(self.qdir() / name)
        self.assertEqual(meta["title"], "參考資料清單要不要建")
        self.assertEqual(meta["from"], "buddyos-memory-tidy")
        self.assertEqual(meta["asked"], "2026-10-31")
        self.assertEqual(meta["about"], "000_Agent/memory/MEMORY.md")
        self.assertEqual(meta["answered"], "")
        self.assertNotIn("status", meta)
        for part in ("## 問題", "- A：建清單", "- B：先照舊", "## 我推"):
            self.assertIn(part, body)
        idx = self.index()
        self.assertIn("唯讀，程式產生", idx)
        self.assertIn("共 1 題沒答", idx)
        self.assertNotRegex(idx, r"- \[[ xX]\]")

    def test_dedup_same_about_similar_title_any_source(self):
        """不同來源、同 about、同題 → 不新增，原題 seen 加「今天 新來源」。"""
        self.new("參考資料清單要不要建", "buddyos-memory-tidy", "--about", "000_Agent/memory/MEMORY.md")
        self.set_now(dt.datetime(2026, 11, 7, 17, 0))
        out = self.new("參考資料清單要不要建？", "buddyos-wiki-lint", "--about", "./000_Agent/memory/MEMORY.md")
        self.assertIn("沒新增", out)
        self.assertEqual(len(self.files()), 1)
        meta, _ = ask.parse(self.qdir() / self.files()[0])
        self.assertEqual(ask.seen_list(meta["seen"]), ["2026-11-07 buddyos-wiki-lint"])
        # 同一天同來源再遇到一次，不重複加
        self.new("參考資料 清單要不要建", "buddyos-wiki-lint", "--about", "000_Agent/memory/MEMORY.md")
        meta, _ = ask.parse(self.qdir() / self.files()[0])
        self.assertEqual(len(ask.seen_list(meta["seen"])), 1)

    def test_different_about_is_new_question(self):
        self.new("要不要改報價規則", "小助理", "--about", "200_Reference/報價.md")
        self.set_now(dt.datetime(2026, 10, 31, 9, 31))
        out = self.new("要不要改報價規則", "小助理", "--about", "200_Reference/別的.md")
        self.assertIn("已建", out)
        self.assertEqual(len(self.files()), 2)

    def test_dedup_no_about_falls_back_to_same_from(self):
        self.new("回信要不要用驚嘆號", "小助理")
        self.set_now(dt.datetime(2026, 10, 31, 9, 31))
        self.assertIn("沒新增", self.new("回信要不要用驚嘆號", "小助理"))
        self.assertIn("已建", self.new("回信要不要用驚嘆號", "buddyos-memory-tidy"))
        self.assertEqual(len(self.files()), 2)

    def test_dissimilar_title_same_about_is_new(self):
        self.new("索引太長要不要瘦身", "buddyos-memory-tidy", "--about", "000_Agent/memory/MEMORY.md")
        self.set_now(dt.datetime(2026, 10, 31, 9, 31))
        self.assertIn("已建", self.new("參考資料清單對不上", "buddyos-memory-tidy", "--about", "000_Agent/memory/MEMORY.md"))

    def test_force_new(self):
        self.new("回信要不要用驚嘆號", "小助理")
        self.set_now(dt.datetime(2026, 10, 31, 9, 31))
        self.assertIn("已建", self.new("回信要不要用驚嘆號", "小助理", "--force-new"))

    def test_no_limit_on_open_questions(self):
        # Ask_God 不限題數，超過 10 題沒答、沒填 --by 照樣新增
        for i in range(10):
            self.set_now(dt.datetime(2026, 10, 31, 9, i))
            self.new(f"第{i}題完全不同的問題{i}", "小助理", "--about", f"x/{i}.md")
        self.set_now(dt.datetime(2026, 10, 31, 10, 0))
        code, out, err = self.run_cmd("new", "--title", "不急的題", "--from", "小助理")
        self.assertEqual(code, 0)
        self.assertIn("已建", out)
        self.assertNotIn("先不加", out)
        self.assertEqual(len(self.files()), 11)
        self.assertFalse(hasattr(ask, "MAX_OPEN"))
        self.assertFalse(hasattr(ask, "EXIT_FULL"))

    def test_bad_by(self):
        _, _, err = self.fail_("new", "--title", "a", "--from", "小助理", "--by", "11/2")
        self.assertIn("YYYY-MM-DD", err)

    def test_missing_from(self):
        _, _, err = self.fail_("new", "--title", "a", "--from", " ")
        self.assertIn("--from", err)


# ---------- 個資擋 ----------

class TestPii(Base):
    def test_pii_rejected(self):
        cases = [
            ("--question", "打 0912-345-678 問"),
            ("--question", "市話 (02)2345-6789"),
            ("--recommend", "身分證 A123456789"),
            ("--question", "卡號 4111 1111 1111 1111"),
            ("--question", "寄 someone@example.com"),
            ("--question", "全形 ０９１２３４５６７８"),
            ("--question", "寄到台北市大安區忠孝東路三段1號"),
        ]
        for flag, text in cases:
            _, _, err = self.fail_("new", "--title", "個資題", "--from", "小助理", flag, text)
            self.assertIn("個資", err, text)
        self.assertEqual(self.files(), [])

    def test_pii_in_answer_rejected(self):
        self.new("要不要回電")
        _, _, err = self.fail_("answer", "要不要回電", "--text", "要，打 0912345678")
        self.assertIn("個資", err)
        self.assertEqual(len(self.files()), 1)

    def test_dates_not_pii(self):
        self.new("日期不算個資", "小助理", "--question", "2026-10-31 到 2026-11-07，檔 2026-10-31-0930-x.md")
        self.assertEqual(len(self.files()), 1)


# ---------- answer / written ----------

class TestAnswer(Base):
    def test_answer_moves_and_reminds(self):
        self.new("參考資料清單要不要建", "buddyos-memory-tidy", "--about", "000_Agent/memory/MEMORY.md")
        out = self.ok("answer", "參考資料", "--text", "A，建", "--todo", "100_Todo/2026-10-31-1000-建清單.md")
        self.assertEqual(self.files(), [])
        self.assertEqual(len(self.files("archive")), 1)
        self.assertIn("答案要寫回 000_Agent/memory/MEMORY.md 或決定紀錄", out)
        meta, body = ask.parse(self.qdir("archive") / self.files("archive")[0])
        self.assertEqual(meta["answered"], "2026-10-31")
        self.assertEqual(meta["written_back"], "no")
        self.assertEqual(meta["todo"], "100_Todo/2026-10-31-1000-建清單.md")
        self.assertIn("## 答案\n\nA，建", body)
        self.assertIn("目前沒有要你回答的問題", self.index())

    def test_answer_without_about_has_no_written_back(self):
        self.new("不用寫回的題")
        out = self.ok("answer", "不用寫回", "--text", "不用了")
        self.assertIn("相關的檔", out)
        meta, _ = ask.parse(self.qdir("archive") / self.files("archive")[0])
        self.assertNotIn("written_back", meta)

    def test_answer_twice_reports_previous(self):
        self.new("答兩次", "小助理", "--about", "a.md")
        self.ok("answer", "答兩次", "--text", "第一次的答案")
        before = (self.qdir("archive") / self.files("archive")[0]).read_text(encoding="utf-8")
        out = self.ok("answer", "答兩次", "--text", "第二次")
        self.assertIn("這題 2026-10-31 已經答過：第一次的答案", out)
        self.assertEqual((self.qdir("archive") / self.files("archive")[0]).read_text(encoding="utf-8"), before)

    def test_answer_unknown(self):
        _, _, err = self.fail_("answer", "沒有這題", "--text", "x")
        self.assertIn("對不到", err)

    def test_answer_ambiguous(self):
        self.new("報價要不要含稅", "小助理", "--about", "a.md")
        self.set_now(dt.datetime(2026, 10, 31, 9, 31))
        self.new("報價的運費誰付", "小助理", "--about", "b.md")
        _, _, err = self.fail_("answer", "報價", "--text", "x")
        self.assertIn("對到 2 題", err)

    def test_written_and_unwritten(self):
        self.new("要寫回的題", "小助理", "--about", "200_Reference/x.md")
        self.ok("answer", "要寫回", "--text", "好")
        self.assertEqual(self.ok("count", "--unwritten").strip(), "1")
        lst = json.loads(self.ok("list", "--unwritten", "--json"))
        self.assertEqual(lst[0]["answer"], "好")
        self.ok("written", "要寫回")
        self.assertEqual(self.ok("count", "--unwritten").strip(), "0")
        self.assertIn("已經標過", self.ok("written", "要寫回"))

    def test_written_on_open_question(self):
        self.new("還沒答的")
        _, _, err = self.fail_("written", "還沒答")
        self.assertIn("還沒答", err)


# ---------- list / count / index ----------

class TestListCount(Base):
    def test_count_and_older_than_and_soon(self):
        self.set_now(dt.datetime(2026, 10, 1, 9, 0))
        self.new("很久以前的題", "小助理", "--about", "a.md")
        self.set_now(dt.datetime(2026, 10, 30, 9, 0))
        self.new("快到期的題", "小助理", "--about", "b.md", "--by", "2026-11-02")
        self.set_now(dt.datetime(2026, 10, 30, 9, 1))
        self.new("還早的題", "小助理", "--about", "c.md", "--by", "2026-12-31")
        self.set_now(NOW)
        self.assertEqual(self.ok("count").strip(), "3")
        self.assertEqual(self.ok("count", "--soon").strip(), "1")
        old = json.loads(self.ok("list", "--json", "--older-than", "14"))
        self.assertEqual([x["title"] for x in old], ["很久以前的題"])
        self.assertEqual(old[0]["age_days"], 30)
        allq = json.loads(self.ok("list", "--json"))
        # 有 by 的先（越早到期越前面），再照建立時間
        self.assertEqual([x["title"] for x in allq], ["快到期的題", "還早的題", "很久以前的題"])
        self.assertTrue(allq[0]["soon"])
        self.ok("index")
        idx = self.index()
        self.assertIn("其中 1 題 3 天內要答", idx)
        self.assertIn("（快到期）", idx)

    def test_list_answered_since_and_from(self):
        self.new("wiki 候選要不要收", "buddyos-wiki-lint", "--about", "999_wiki/reports/2026-10-27.md")
        self.ok("answer", "wiki 候選", "--text", "要")
        got = json.loads(self.ok("list", "--answered", "--since", "2026-10-30", "--from", "wiki-lint", "--json"))
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["answer"], "要")
        self.assertEqual(json.loads(self.ok("list", "--answered", "--since", "2026-11-01", "--json")), [])

    def test_empty(self):
        self.assertEqual(self.ok("count").strip(), "0")
        self.assertIn("沒有符合", self.ok("list"))
        self.ok("index")
        self.assertIn("目前沒有要你回答的問題。", self.index())


# ---------- check ----------

class TestCheck(Base):
    def write(self, sub, name, text):
        d = self.qdir(sub)
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text, encoding="utf-8")
        return d / name

    def test_clean(self):
        self.new("乾淨的題", "小助理", "--about", "a.md")
        out = self.ok("check")
        self.assertIn("問題 0 個", out)
        self.assertIn("跟現況一致", out)

    def test_handwritten_deviations_fixed(self):
        f = self.write("", "2026-10-30-1500-手寫的題.md",
                       "---\nfrom: 小助理\ntitle: 手寫的題\nasked: 2026/10/30\nseen: 2026/11/2, 2026-11-05 buddyos-wiki-lint\n---\n\n# 手寫的題\n")
        out = self.ok("check")
        self.assertIn("--fix 會", out)
        out = self.ok("check", "--fix")
        self.assertIn("已修", out)
        meta, body = ask.parse(f)
        self.assertEqual(meta["asked"], "2026-10-30")
        self.assertEqual(ask.seen_list(meta["seen"]), ["2026-11-02", "2026-11-05 buddyos-wiki-lint"])
        self.assertEqual(list(meta)[:7], ask.REQUIRED_KEYS)
        self.assertIn("# 手寫的題", body)
        self.assertIn("問題 0 個", self.ok("check"))

    def test_handwritten_answer_fixed(self):
        f = self.write("archive", "2026-10-30-1500-手答.md",
                       "---\ntitle: 手答\nfrom: 小助理\nasked: 2026-10-30\nby:\nabout: a.md\nseen:\nanswered: 2026-10-31\n---\n\n# 手答\n\n## 答案\n\n好\n")
        self.ok("check", "--fix")
        self.assertEqual(ask.parse(f)[0]["written_back"], "no")

    def test_problems_reported(self):
        self.write("", "2026-10-30-1500-有status.md", "---\ntitle: x\nfrom: 小助理\nstatus: 想做\n---\n")
        self.write("", "亂取的檔名.md", "---\ntitle: y\n---\n")
        self.write("archive", "2026-10-30-1500-沒答案.md", "---\ntitle: z\nfrom: 小助理\nasked: 2026-10-30\n---\n")
        self.write("", "2026-10-30-1501-有個資.md", "---\ntitle: w\nfrom: 小助理\nasked: 2026-10-30\n---\n打 0912345678\n")
        out = self.ok("check")
        for kw in ("有 status 鍵", "檔名不是", "answered 是空的", "沒有「## 答案」段", "個資"):
            self.assertIn(kw, out)


# ---------- 待辦程式不誤報 ----------

class TestTodoCheckNotConfused(Base):
    def test_todo_check_ignores_questions(self):
        self.new("參考資料清單要不要建", "buddyos-memory-tidy", "--about", "000_Agent/memory/MEMORY.md")
        self.set_now(dt.datetime(2026, 10, 31, 9, 31))
        self.new("另一題", "小助理", "--about", "b.md")
        self.ok("answer", "另一題", "--text", "好")
        code, out, err = self.run_cmd("check", mod=todo)
        self.assertEqual(code, 0, err)
        self.assertNotIn("ask_god", out, "題目檔不該被待辦程式當成放錯位置的待辦")
        self.assertIn("問題 0 個", out)
        code, out, err = self.run_cmd("list", "--json", mod=todo)
        self.assertEqual(json.loads(out), [])

    def test_index_not_seen_as_old_topic_file(self):
        """todo.py 把 Ask_God.md 列在 NOT_TOPIC_FILES：check 不把 100_Todo/Ask_God.md 列成「不是新格式的檔」。"""
        self.new("任一題")
        self.assertTrue((self.home / "100_Todo" / "Ask_God.md").is_file())
        code, out, _ = self.run_cmd("check", mod=todo)
        self.assertEqual(code, 0)
        self.assertIn("問題 0 個", out)
        self.assertNotIn("Ask_God.md", out)


class TestFindHome(Base):
    def test_template_location_finds_home(self):
        """從範本裝出來的位置（<家>/000_Agent/scripts/ask_god/ask.py）不給 --root 也找得到家。"""
        dest = self.home / "000_Agent" / "scripts" / "ask_god"
        dest.mkdir(parents=True)
        shutil.copy2(SCRIPTS / "ask_god" / "ask.py", dest / "ask.py")
        root, how, _ = ask.find_home(None, env={}, cwd=Path(self.tmp), script=str(dest / "ask.py"),
                                     user_home=Path(self.tmp))
        self.assertEqual(root, self.home.resolve())
        self.assertEqual(how, "從程式所在位置往上找")


if __name__ == "__main__":
    unittest.main()
