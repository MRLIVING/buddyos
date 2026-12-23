#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""升級助理（buddyos-upgrade）講給使用者的輸出規則。

起因：使用者打「升級助理」跳出一整排 ☑／☐，已符合的也列、編號亂跳；同步副本落後時叫使用者「完全關掉 Claude 再開」，
重開後還是一樣（重開不保證重新同步）。改成：只講要處理的、一次一件、從 1 連號，正常的只一句帶過；
同步副本落後不算一件、不叫重開；這場本身用的是舊版才算一件。
這支只鎖說明文字（跑法是模型照 SKILL.md 做，沒有程式可跑）：
  1. SKILL.md 不再要求列 ☑／☐ 清單、不再一次列出全部再問「要開始嗎」。
  2. 只講 ☐、編號從 1 連號、一次只講第 1 件、「還有 N 件」、「其他 M 項都正常」且 M 不算不適用的。
  3. 範例輸出裡沒有 ☑／☐、內部欄位名、檢查表項目號。
  4. checklist 第 1 項：同步副本落後不叫重開；這場用的是舊版才算要處理。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/upgrade_output/test_upgrade_output.py -v
"""
import json
import os
import re
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
UPG = os.path.join(PLUGIN, "skills", "buddyos-upgrade")


def read(name):
    with open(os.path.join(UPG, name), encoding="utf-8") as f:
        return f.read()


def section(text, start, end):
    a = text.index(start)
    b = text.index(end, a + len(start))
    return text[a:b]


class SkillOutputRules(unittest.TestCase):
    def setUp(self):
        self.s = read("SKILL.md")
        self.talk = section(self.s, "### 2. 講結果", "### 3. 做")

    def test_old_full_list_is_gone(self):
        for old in ("列 ☑／☐ 清單", "### 清單長這樣", "上面打 ☐ 的，我幫你處理，要開始嗎？", "### 2. 列清單"):
            self.assertNotIn(old, self.s, old)

    def test_only_pending_one_at_a_time(self):
        for want in ("只把 ☐ 的講出來", "編號從 1 連號", "第一次只講第 1 件", "還有 <N> 件", "其他 <M> 項都正常"):
            self.assertIn(want, self.talk, want)

    def test_m_excludes_not_applicable(self):
        m = re.search(r"「其他 <M> 項都正常。」M＝(.+)", self.talk)
        self.assertIsNotNone(m)
        rule = m.group(1)
        self.assertIn("不適用的", rule)
        self.assertIn("不算進去", rule)
        self.assertIn("第 0 項是前提，不算", rule)

    def test_auto_items_merged_but_listed(self):
        self.assertIn("併成**一件**", self.talk)
        self.assertIn("一行一樣", self.talk)

    def test_examples_have_no_internal_words(self):
        blocks = re.findall(r"```\n(.*?)```", section(self.s, "### 講出來長這樣", "### 3. 做"), re.S)
        self.assertEqual(len(blocks), 2)
        for b in blocks:
            for bad in ("☑", "☐", "SELF", "SYNCED", "older", "第 3 項", "18."):
                self.assertNotIn(bad, b, (bad, b))
        self.assertIn("沒有要你做的事", blocks[0])
        self.assertIn("通常會自己跟上", blocks[0])
        self.assertIn("1. ", blocks[1])
        self.assertNotIn("2. ", blocks[1])
        self.assertIn("還有 1 件", blocks[1])

    def test_skip_with_next(self):
        self.assertIn("「下一件」", self.talk)
        self.assertIn("不重排", self.talk)


class ChecklistSyncedCopy(unittest.TestCase):
    def setUp(self):
        self.c = section(read("checklist.md"), "## 1. 各個地方裝的 plugin 版本", "## 2. 新舊 plugin 同時開著")

    def test_synced_lag_is_not_pending_and_no_restart(self):
        para = section(self.c, "**同步副本落後**", "**這場用的就是舊版**")
        self.assertIn("不算要處理", para)
        self.assertIn("**不叫使用者重開**", para)
        self.assertIn("通常會自己跟上", para)

    def test_this_session_old_is_pending(self):
        para = section(self.c, "**這場用的就是舊版**", "- **不對時怎麼辦**")
        self.assertIn("要處理", para)
        for sig in ("`FOLDER_VERSION` 是 `newer`", "`SYNCED_OLD` 的版本號"):
            self.assertIn(sig, para)

    def test_restart_advice_no_longer_covers_synced(self):
        m = re.search(r"- \*\*不對時怎麼辦\*\*：\n  - (.+)", self.c)
        self.assertIsNotNone(m)
        self.assertTrue(m.group(1).startswith("`CC`、`CODEX` 開著的那個比這一版舊"), m.group(1))


class DoOneAtATime(unittest.TestCase):
    """PR #92 第 1 輪：做的時候只做那一件、中途插問不推進、「全部做」的授權範圍、FOLLOWUP_NOTE 只排一次。"""

    def setUp(self):
        self.s = read("SKILL.md")
        self.talk = section(self.s, "### 2. 講結果", "### 3. 做")
        self.do = section(self.s, "### 3. 做", "### 4. 再查一次")

    def test_do_only_that_one(self):
        self.assertIn("使用者對第 N 件說好，只做那一件", self.do)

    def test_interrupt_does_not_advance(self):
        self.assertIn("不算這件做完、也不算跳過", self.talk)
        self.assertIn("不推進", self.talk)
        self.assertIn("把那一題再問一次", self.talk)

    def test_do_all_scope_is_fixed(self):
        line = next(l for l in self.talk.splitlines() if l.startswith("- 使用者說「全部做」「都做」"))
        for want in ("不用每件都先問要不要開始", "動到使用者個人檔案的", "第 9、10、13、14 項的 ②、15、16、17、20、21 項", "第 14 項的 ①", "不在這串、不用問", "**排程**（第 4、5 項）", "他說好才改", "搬檔、丟垃圾桶照樣另外問"):
            self.assertIn(want, line, want)

    def test_followup_note_handled_once(self):
        line = next(l for l in self.do.splitlines() if "升級印出來的東西" in l)
        for want in ("「升級印出 `FOLLOWUP_NOTE=`」", "**不在這裡做**", "**唯一承接**", "不再問"):
            self.assertIn(want, line, want)
        # 第 2 點的排件串裡有 9、10、13 項，FOLLOWUP_NOTE 交給它
        self.assertIn("第 9 項（舊待辦", self.do)
        self.assertIn("第 13 項（參考資料清單", self.do)

    def test_folder_version_and_completeness_are_one_item(self):
        # 資料夾版本（第 3 項）和完整度（第 12 項 999_wiki 這類）同時有問題 → 併成一件「我幫你升級助理資料夾」
        self.assertIn("第 3 項升級、第 12 項補 999_wiki 這類）併成**一件**「我幫你升級助理資料夾」", self.talk)

    def test_two_plugins_enabled_is_an_item(self):
        c = section(read("checklist.md"), "## 2. 新舊 plugin 同時開著", "## 3. 助理資料夾的版本、完整度")
        self.assertIn("開著的超過一個 → ☐", c)
        self.assertIn("第 2 項（關掉舊 plugin）", self.do)


class ChecklistItem1PerSource(unittest.TestCase):
    """PR #92 第 1 輪：第 1 項逐個來源判，只有同步副本落後可略過；「資料夾不用動」只在資料夾 newer 且沒別的問題時講。"""

    def setUp(self):
        self.c = section(read("checklist.md"), "## 1. 各個地方裝的 plugin 版本", "## 2. 新舊 plugin 同時開著")

    def test_only_synced_lag_is_skippable(self):
        para = section(self.c, "**同步副本落後**", "**第 1 項逐個來源判**")
        self.assertIn("**只有這個來源可以略過**", para)
        self.assertNotIn("這項照 ☑ 算", para)

    def test_per_source_rule(self):
        para = section(self.c, "**第 1 項逐個來源判**", "**這場用的就是舊版**")
        for want in ("只要有一個來源要處理", "查不到（`unknown`、`SYNCED=none`）", "**第 1 項就不算正常**", "不算進 M",
                     "這一版 0.9.49、`SYNCED` 0.9.48、`CODEX` 0.9.47"):
            self.assertIn(want, para, want)

    def test_folder_newer_runs_nothing_here(self):
        """第 3 輪：資料夾比這場新 → 這場不跑 check／diff／upgrade、不分 OK／FAIL；第 3 項不列；自動那件不排"""
        para = section(self.c, "**這場用的就是舊版**", "- **不對時怎麼辦**")
        newer = section(para, "- `FOLDER_VERSION` 是 `newer`（助理資料夾已經被新版升過）", "- 資料夾是 `older`／`same`")
        for want in ("「你的助理資料夾不用動，開新對話後我會用新版重查一次」", "這場**不跑** `install.sh check`、`diff`、`upgrade`，不分 OK／FAIL",
                     "等於降版", "第 3 項**不列**（不算 ☐、不算進 M）", "這場都不排", "「下一件」「全部做」也不會跑到"):
            self.assertIn(want, newer, want)
        self.assertNotIn("RESULT: FAIL", para)
        item3 = section(read("checklist.md"), "## 3. 助理資料夾的版本、完整度", "## 4. ")
        self.assertIn("`install.sh check`、`diff` 不跑、不看，這項**不列**", item3)
        self.assertIn("資料夾比這場新時不在這場做", item3)
        skill = read("SKILL.md")
        run = section(skill, "### 1. 先查", "### 2. 講結果")
        self.assertIn("**是 `newer`（助理資料夾比這場的 plugin 新）→ 第二次不跑**", run)
        first = run.split("```")[1]
        self.assertNotIn(" check ", first)
        self.assertNotIn(" diff ", first)
        # 第 4 輪：checklist 開頭的指令區也分兩段，第一段不含 check／diff，第二段前寫明條件
        head = section(read("checklist.md"), "**檢查用的程式（都只讀）**", "## 0. ")
        blocks = head.split("```")
        self.assertGreaterEqual(len(blocks), 5, "要有兩段指令")
        self.assertIn("inspect.sh", blocks[1])
        for cmd in (" names ", " followup "):
            self.assertIn(cmd, blocks[1], cmd)
        for cmd in (" check ", " diff "):
            self.assertNotIn(cmd, blocks[1], cmd)
            self.assertIn(cmd, blocks[3], cmd)
        self.assertIn("**只有 `FOLDER_VERSION` 不是 `newer` 才跑**", blocks[2])
        self.assertIn("順序和條件照 SKILL.md「先查」", blocks[0])
        talk = section(skill, "### 2. 講結果", "### 3. 做")
        self.assertIn("**資料夾比這場新（`FOLDER_VERSION` 是 `newer`）時這一件不排**", talk)
        rule5 = next(l for l in talk.splitlines() if l.startswith("5. **資料夾比這場新**"))
        for want in ("這場**不跑** `install.sh check`、`diff`、`upgrade`，不分 OK／FAIL", "第 3 項**不列**", "「我幫你升級助理資料夾」那件不排", "「下一件」「全部做」也一樣"):
            self.assertIn(want, rule5, want)
        do = section(skill, "### 3. 做", "## ")
        self.assertIn("**跑之前先看第 1 步的 `FOLDER_VERSION`：是 `newer` → 不跑**", do)
        allline = next(l for l in skill.splitlines() if l.startswith("- 使用者說「全部做」「都做」"))
        self.assertIn("不因為「全部做」去跑升級", allline)

    def test_only_enabled_sources_are_judged(self):
        """第 2 輪：先看開關，只判開著的；關掉的舊副本不算要處理"""
        para = section(self.c, "**先看開關**", "**第 1 項逐個來源判**")
        for want in ("只判**開著的**", "`on` 或 `unset`", "關掉的（`off`）不管版本多舊都不判", "`CC` 0.9.47 而且 `off`"):
            self.assertIn(want, para, want)
        self.assertIn("（`older`；關掉的不算）", self.c)


class FollowupAndRemaining(unittest.TestCase):
    """第 2 輪：FOLLOWUP_NOTE 不去建排程、只承接實判的項；「還有 N 件」每講一件重算"""

    def setUp(self):
        self.s = read("SKILL.md")

    def test_followup_does_not_create_schedules(self):
        line = next(l for l in self.s.splitlines() if "升級印出來的東西" in l)
        self.assertNotIn("兩個排程建起來", line)
        self.assertIn("只承接 `checklist.md` 實際判成 ☐ 的那幾項", line)
        self.assertIn("不因為 `FOLLOWUP_NOTE` 去建", line)
        c5 = section(read("checklist.md"), "## 5. 排程", "## 6. ")
        self.assertIn("沒有 → 不列、不補建", c5)

    def test_remaining_count_is_recomputed(self):
        line = next(l for l in self.s.splitlines() if "還有 <N> 件" in l)
        for want in ("排在這件**後面**、還沒講過的件數", "每講一件就重算", "跳過的、做完的都不算進去", "一共 3 件，講第 1 件時 N＝2", "講第 2 件時 N＝1"):
            self.assertIn(want, line, want)


# ───────── 「其他 M 項都正常」的算法（照 SKILL.md 第 2 步、checklist 第 1 項寫死的規則，鎖住 PR 說明 (a)(b)(c) 的數字） ─────────

def numbered_items():
    """checklist.md 有編號的項目（第 0 項是前提，不算）"""
    nums = [int(m) for m in re.findall(r"^## (\d+)\. ", read("checklist.md"), re.M)]
    return [n for n in nums if n != 0]


def item1_status(sources, off=()):
    """第 1 項逐個來源判（照 checklist 第 1 項）：sources＝{來源: same／newer／older／unknown／none}。
    關掉的（off）不判；same → 沒事；SYNCED 的 older（同步副本落後）可略過；
    newer（別處比這場新＝這場用的就是舊版）、CC／CODEX 的 older、unknown、none → 要處理。"""
    for name, state in sources.items():
        if name in off:
            continue
        if state == "same":
            continue
        if name == "SYNCED" and state == "older":
            continue
        return "☐"
    return "☑"


def m_count(status):
    """M＝實際查了、結果正常（☑）的項數；不適用（－）、要處理（☐）都不算。每一項都要明寫，漏了就報錯（不預設正常）。"""
    items = numbered_items()
    missing = [n for n in items if n not in status]
    extra = [n for n in status if n not in items]
    if missing or extra:
        raise AssertionError(f"情境沒寫齊：缺 {missing}、多 {extra}")
    bad = {n: v for n, v in status.items() if v not in ("☑", "☐", "－")}
    if bad:
        raise AssertionError(f"狀態只能是 ☑／☐／－：{bad}")
    return sum(1 for n in items if status[n] == "☑")


def pack_kind():
    """看 pack/pack.json 的 pack 欄位判斷，不看檢查表有幾項"""
    with open(os.path.join(PLUGIN, "pack", "pack.json"), encoding="utf-8") as f:
        return json.load(f)["pack"]


def scenario(row):
    """一個情境＝第 1～21 項的完整狀態表（21 個字，第 n 個字是第 n 項：☑／☐／－），不預設。
    這個版本沒有第 21 項：拿掉最後一個字（期望的 M 跟著看那個字是不是 ☑ 調整，見 expect_m）。"""
    row = row.replace(" ", "")
    if len(row) != 21 or set(row) - set("☑☐－"):
        raise AssertionError(f"狀態表要剛好 21 項、只能 ☑☐－：{row!r}")
    st = {n + 1: c for n, c in enumerate(row)}
    if pack_kind() == "external":
        st.pop(21)
    return st


def expect_m(row, company_m):
    """PR 說明的 M 算的是 21 項；沒有第 21 項時，那項是 ☑ 就少 1"""
    row = row.replace(" ", "")
    return company_m - (1 if pack_kind() == "external" and row[20] == "☑" else 0)


# ───────── 排件、做件的模擬（照 SKILL.md 第 2 步排件、第 3 步做件寫死的規則） ─────────

AUTO_ITEMS = (3, 12)          # checklist「不對時怎麼辦」寫「自動」的
# SKILL.md 第 3 步第 2 點寫死的排件順序（第 18 項 Python 最先、自動那件第二，不在這串）
ORDER = (9, 10, 13, 14, 15, 16, 17, 20, 21, 11, 4, 5, 2, 1, 6, 7, 8, 19)
# SKILL.md「全部做」：動到個人檔案的和排程照樣每件先問、說好才改
ASK_EACH = (9, 10, 13, 14, 15, 16, 17, 20, 21, 4, 5)


def arrange(status, folder_newer):
    """回排好的件：每件是 (名稱, 項目號們)。第 18 項先；自動那幾項併一件（資料夾較新時不排）；其他照 ORDER"""
    tasks = []
    if status.get(18) == "☐":
        tasks.append(("python", (18,)))
    auto = tuple(n for n in AUTO_ITEMS if status.get(n) == "☐")
    if auto and not folder_newer:
        tasks.append(("upgrade-folder", auto))
    for n in ORDER:
        if status.get(n) == "☐":
            tasks.append((f"item{n}", (n,)))
    return tasks


# 使用者說了就跳過這件的話（SKILL.md 第 2 步：「下一件」「先不要」「這個先不要」，以及第 20 項的「跳過」）
SKIP_ANSWERS = ("跳過", "下一件", "先不要", "這個先不要")


def run(tasks, answers, folder_newer):
    """照使用者每一輪的回答做，回 (做了哪些件, 每次問的時候講的「還有 N 件」, 停在哪一件或 None)。
    好＝做這件；跳過／下一件／先不要＝不做換下一件；其他（插問、一般問題、聽不懂的回答）＝照常回答、不推進、同一件再問；
    沒有回答＝停在這件等（不當成「好」）；全部做＝之後不用每件先問要不要開始，
    但動到個人檔案的、排程（ASK_EACH）照樣每件問、說好才做；升級那件跑之前再看一次 FOLDER_VERSION。"""
    answers = list(answers)
    done, said, i, all_mode = [], [], 0, False
    while i < len(tasks):
        name, items = tasks[i]
        must_ask = (not all_mode) or any(n in ASK_EACH for n in items)
        if must_ask:
            said.append(len(tasks) - i - 1)
            if not answers:
                return done, said, name
            ans = answers.pop(0)
            if ans == "全部做":
                all_mode = True
                if any(n in ASK_EACH for n in items):
                    continue          # 這件是個人檔／排程 → 照樣再問一次要不要改
            elif ans in SKIP_ANSWERS:
                i += 1
                continue
            elif ans != "好":
                continue              # 不是回答這件（插問、一般問題、聽不懂）→ 不推進，同一件再問
        if not (name == "upgrade-folder" and folder_newer):
            done.append(name)
        i += 1
    return done, said, None


class NormalCount(unittest.TestCase):
    def test_pack_kind_and_items(self):
        kind = pack_kind()
        self.assertIn(kind, ("company", "external"))
        # 項數要跟 pack 對得上（誤刪一項會紅）
        self.assertEqual(numbered_items(), list(range(1, 22 if kind == "company" else 21)))

    def test_m_count_refuses_incomplete_scenario(self):
        with self.assertRaises(AssertionError):
            m_count({1: "☑"})
        with self.assertRaises(AssertionError):
            scenario("☑" * 20)

    def test_item1_sources(self):
        # SELF 0.9.49／SYNCED 0.9.48／CODEX 同步副本略過，但 Codex 要處理 → 第 1 項不算正常
        self.assertEqual(item1_status({"SYNCED": "older", "CODEX": "older"}), "☐")
        self.assertEqual(item1_status({"SYNCED": "older"}), "☑")
        self.assertEqual(item1_status({"SYNCED": "none"}), "☐")
        self.assertEqual(item1_status({"CC": "unknown", "SYNCED": "same"}), "☐")
        # 反例：別處比這場新（newer）＝這場用的就是舊版 → 要處理，不是正常
        self.assertEqual(item1_status({"SYNCED": "newer"}), "☐")
        self.assertEqual(item1_status({"CC": "newer", "SYNCED": "same"}), "☐")
        # 關掉的舊副本不判：CC 0.9.47 而且 off → 第 1 項正常
        self.assertEqual(item1_status({"CC": "older", "SYNCED": "same"}, off=("CC",)), "☑")
        self.assertEqual(item1_status({"CODEX": "older", "SYNCED": "older"}, off=("CODEX",)), "☑")

    #                1234567890 1234567890 1
    A = "☑☑☑☑☑☑－☑☑☑ ☑☑☑－☑☑☑☑☑☑ ☑"   # (a) 只有同步副本落後
    B = "☑☑☐☑☑☑－☑☑☑ ☑☐☑－☑☑☑☑☐☑ ☑"   # (b) 第 3、12、19 項
    C = "☐☑－☑☑☑－☑☑☑ ☑☑☑－☑☑☑☑☑☑ ☑"   # (c) 這場是舊版、資料夾較新：第 3 項不列
    D = "☐☑－☑☑☑－☑☑☑ ☑☐☑－☑☑☑☑☑☑ ☑"   # 資料夾較新＋第 12 項也是 ☐（自動那件也不排）
    E = "☑☑☑☑☑☑☑☑☑☑ ☑☑☑－☑☑☑☑☑☑ ☑"   # 關掉的舊副本、其他都正常
    F = "☐☑☐☑☑☑☑☑☐☑ ☑☑☑－☑☑☑☐☑☐ ☑"   # 剩餘件數多輪用：第 1、3、9、18、20 項

    def test_a_only_synced_lag(self):
        self.assertEqual(item1_status({"SYNCED": "older"}), self.A[0])
        self.assertEqual(m_count(scenario(self.A)), expect_m(self.A, 19))

    def test_b_two_items(self):
        self.assertEqual(m_count(scenario(self.B)), expect_m(self.B, 16))

    def test_c_this_session_old(self):
        self.assertEqual(item1_status({"SYNCED": "newer"}), self.C[0])
        self.assertEqual(m_count(scenario(self.C)), expect_m(self.C, 17))

    def test_closed_old_copy(self):
        self.assertEqual(item1_status({"CC": "older", "SYNCED": "same"}, off=("CC",)), self.E[0])
        self.assertEqual(m_count(scenario(self.E)), expect_m(self.E, 20))

    def test_folder_newer_next_and_all_never_upgrade(self):
        """資料夾較新：排件沒有升級那件；使用者說「下一件」（好）或「全部做」都不會在這場升級"""
        st = scenario(self.D)
        tasks = arrange(st, folder_newer=True)
        self.assertEqual([t[0] for t in tasks], ["item1"])  # 第 12 項自動那件也留給新對話
        for answers in (["好"], ["全部做"], ["跳過"]):
            done, _, _ = run(tasks, list(answers), folder_newer=True)
            self.assertNotIn("upgrade-folder", done)
        # 就算排錯排進來，做之前再看一次 FOLDER_VERSION 也會停
        forced = [("item1", (1,)), ("upgrade-folder", (12,))]
        for answers in (["好", "好"], ["全部做"]):
            self.assertNotIn("upgrade-folder", run(forced, list(answers), folder_newer=True)[0])
        # 對照：資料夾不是較新 → 自動那件照排、說好會做
        st2 = scenario(self.B)
        tasks2 = arrange(st2, folder_newer=False)
        self.assertIn("upgrade-folder", [t[0] for t in tasks2])
        self.assertIn("upgrade-folder", run(tasks2, ["好", "好"], folder_newer=False)[0])

    def test_remaining_count_multi_round(self):
        """件：python → 升級 → 第 9 項 → 第 20 項 → 第 1 項（照 SKILL 排件順序）；每次問講的「還有 N 件」＝後面還沒講的"""
        st = scenario(self.F)
        tasks = arrange(st, folder_newer=False)
        self.assertEqual([t[0] for t in tasks], ["python", "upgrade-folder", "item9", "item20", "item1"])
        done, said, stop = run(tasks, ["好", "跳過", "好", "跳過", "好"], folder_newer=False)
        self.assertEqual((said, done, stop), ([4, 3, 2, 1, 0], ["python", "item9", "item1"], None))

    def test_run_no_answer_stops(self):
        """沒回答 → 停在那件等，不當成「好」"""
        tasks = arrange(scenario(self.F), folder_newer=False)
        done, said, stop = run(tasks, ["好"], folder_newer=False)
        self.assertEqual((done, said, stop), (["python"], [4, 3], "upgrade-folder"))
        self.assertEqual(run(tasks, [], folder_newer=False), ([], [4], "python"))

    def test_run_side_question_does_not_advance(self):
        """插問 → 不算做完、不算跳過，同一件再問一次（還有幾件不變）"""
        tasks = arrange(scenario(self.F), folder_newer=False)
        done, said, stop = run(tasks, ["插問", "插問", "好"], folder_newer=False)
        self.assertEqual((done, said, stop), (["python"], [4, 4, 4, 3], "upgrade-folder"))

    def test_run_other_answers_do_not_advance(self):
        """#92 累積 P2：不只「插問」——一般問題、聽不懂的回答也不推進，同一件再問；說了跳過類的話才換下一件"""
        tasks = arrange(scenario(self.F), folder_newer=False)
        for ans in ("第 3 項是什麼意思？", "嗯", "等等我想一下"):
            with self.subTest(ans=ans):
                done, said, stop = run(tasks, [ans, "好"], folder_newer=False)
                self.assertEqual((done, said, stop), (["python"], [4, 4, 3], "upgrade-folder"))
                # 只回了那句就沒下文 → 停在同一件等，不算跳過
                self.assertEqual(run(tasks, [ans], folder_newer=False), ([], [4, 4], "python"))
        for ans in SKIP_ANSWERS:
            with self.subTest(skip=ans):
                done, said, stop = run(tasks, [ans], folder_newer=False)
                self.assertEqual((done, said, stop), ([], [4, 3], "upgrade-folder"))

    def test_skip_answers_follow_skill(self):
        """模擬器認的跳過話，SKILL.md 都有寫（改了說法要一起改）"""
        skill = read("SKILL.md")
        for ans in SKIP_ANSWERS:
            self.assertIn(f"「{ans}」", skill.replace("說跳過", "說「跳過」"))

    def test_run_do_all_still_asks_personal_items(self):
        """全部做：升級那件、第 1 項接著做；個人檔（第 9、20 項）照樣每件問，說好才做、沒回答就停"""
        tasks = arrange(scenario(self.F), folder_newer=False)
        done, said, stop = run(tasks, ["跳過", "全部做"], folder_newer=False)
        self.assertEqual((done, stop), (["upgrade-folder"], "item9"))
        done, _, stop = run(tasks, ["跳過", "全部做", "好", "跳過"], folder_newer=False)
        self.assertEqual((done, stop), (["upgrade-folder", "item9", "item1"], None))
        # 全部做時剛好輪到個人檔 → 不算同意這件，照樣再問
        personal_first = [("item9", (9,)), ("item20", (20,)), ("item1", (1,))]
        done, _, stop = run(personal_first, ["全部做"], folder_newer=False)
        self.assertEqual((done, stop), ([], "item9"))
        done, _, stop = run(personal_first, ["全部做", "好", "好"], folder_newer=False)
        self.assertEqual((done, stop), (["item9", "item20", "item1"], None))
        # 排程（第 4、5 項）也照樣問
        sched = [("item2", (2,)), ("item5", (5,))]
        self.assertEqual(run(sched, ["全部做"], folder_newer=False)[0::2], (["item2"], "item5"))

    def test_mixed_sources_not_counted_normal(self):
        row = "☐☑☑☑☑☑☑☑☑☑ ☑☑☑－☑☑☑☑☑☑ ☑"
        self.assertEqual(item1_status({"SYNCED": "older", "CODEX": "older"}), row[0])
        self.assertEqual(m_count(scenario(row)), expect_m(row, 19))


if __name__ == "__main__":
    unittest.main()
