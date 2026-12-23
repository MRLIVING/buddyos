#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""兩個助理資料夾並存時：每小時日誌不讀對方的對話、找家找對（hook 也先看所在資料夾）。

受測的是 plugin 裡給 AI 照做的兩份規則（buddyos-daily-log/SKILL.md、buddyos/rules/find-home.md）
和 hook 用的 hooks/lib/find-home.sh、記憶提醒 hook hooks/memory-reminder.sh。規則本身是文字，這裡做三件事：
  1. 確認規則檔寫著那幾條（順序、判斷指令）；
  2. 在暫存資料夾用規則裡寫的同一組指令（grep -o cwd、ls -d 000_Agent .buddyos.env、往上一層一層找、
     find-home.sh 的函式）實際跑一次，看結果對不對；
  3. 直接跑 find-home.sh、memory-reminder.sh（hook 實際跑的那支，餵跟 Claude Code 一樣的 stdin JSON），
     看在助理資料夾 A（地址卡指到 B）、A 的子資料夾、一般專案資料夾、假的助理資料夾各找到哪個家。
輸入框上方提示（hooks/mods/register.tsx）的找家另外在 plugins/buddyos/tests/mods/mods.test.ts 測（claude plugin test）。
只在暫存資料夾跑，不碰真的 ~/.claude、~/.codex、~/.buddyos。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/multi_home/test_multi_home.py -v
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
REPO = os.path.dirname(os.path.dirname(PLUGIN))  # toolkit 根目錄
DAILY_LOG = os.path.join(PLUGIN, "skills", "buddyos-daily-log", "SKILL.md")
FIND_HOME_MD = os.path.join(PLUGIN, "skills", "buddyos", "rules", "find-home.md")
FIND_HOME_SH = os.path.join(PLUGIN, "hooks", "lib", "find-home.sh")
MEMORY_REMINDER_SH = os.path.join(PLUGIN, "hooks", "memory-reminder.sh")
REGISTER_TSX = os.path.join(PLUGIN, "hooks", "mods", "register.tsx")
AGENT_HOOKS = os.path.join(PLUGIN, "skills", "buddyos-create", "files", "000_Agent", "scripts", "hooks")

# 照 daily-log 第 4 步「其他專案」＋「跳過別的助理資料夾」寫的指令分類一個對話檔。
# 印 own（助理自己的）、other-agent（別的助理資料夾，跳過）、other（其他資料夾）。
CLASSIFY_SH = r'''
loc="$1"; f="$2"; kind="$3"
if [ "$kind" = codex ]; then
  cwd="$(head -1 "$f" | grep -m1 -o '"cwd":"[^"]*"' | sed 's/^"cwd":"//; s/"$//')"
else
  cwd="$(grep -m1 -o '"cwd":"[^"]*"' "$f" | sed 's/^"cwd":"//; s/"$//')"
fi
# 照 SKILL.md：比之前把 <cwd> 和「<位置>」換成同一種寫法（Windows 的 C:\\Users\\... 和 Git Bash 的 /c/Users/...）：
# 反斜線（一個或兩個）換成 /、開頭盤符 C: 或 c: 換成 /c（小寫）、去掉結尾的 /
norm() {
  local p dl
  p="$(printf '%s' "$1" | sed -E 's#\\+#/#g')"
  case "$p" in [A-Za-z]:*) dl="$(printf '%s' "${p%%:*}" | tr 'A-Z' 'a-z')"; p="/$dl${p#?:}" ;; esac
  while [ "${#p}" -gt 1 ] && [ "${p%/}" != "$p" ]; do p="${p%/}"; done
  printf '%s' "$p"
}
cwd="$(norm "$cwd")"; loc="$(norm "$loc")"
case "$cwd/" in "$loc"/*) echo own; exit 0 ;; esac
d="$cwd"
# 照 hooks/lib/find-home.sh 的 buddyos_home_above：碰到 /、磁碟根目錄、.、空字串都停（2026-12-20：以前只在 / 停，
# Windows 的路徑沒有 / 時 dirname 一直回 .，迴圈停不下來，CI 的 pytest 卡到逾時）
while :; do
  [ -n "$d" ] && [ "$d" != "." ] || break
  if ls -d "$d/000_Agent" "$d/.buddyos.env" >/dev/null 2>&1; then echo other-agent; exit 0; fi
  [ "$d" = "/" ] && break
  case "$d" in [A-Za-z]:/|/[A-Za-z]) break ;; esac
  d="$(dirname "$d")"
done
echo other
'''

# 照 find-home.md 的順序：① 這場所在資料夾往上找 ② 地址卡。用 find-home.sh 的函式當零件。
FIND_HOME_RULE_SH = r'''
. "$1"
buddyos_home_above "$2" && exit 0
buddyos_home_card && exit 0
exit 1
'''


def make_home(path):
    os.makedirs(os.path.join(path, "000_Agent"), exist_ok=True)
    with open(os.path.join(path, ".buddyos.env"), "w", encoding="utf-8") as f:
        f.write("BUDDYOS_AGENT_VERSION=0.9.4\n")


def write_jsonl(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for obj in lines:
            f.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")


def dash_name(p):
    return "".join(c if c.isascii() and c.isalnum() else "-" for c in p)


class RuleText(unittest.TestCase):
    def test_daily_log_skips_other_agent_folders(self):
        s = open(DAILY_LOG, encoding="utf-8").read()
        self.assertIn("跳過別的助理資料夾的對話", s)
        # 原本的 ls -d 一層一層看改成 chatlog.py other-agent（Windows PowerShell 也能跑；行為見 test_chatlog.py）
        self.assertIn('<對話工具> other-agent "<cwd>" "<位置>"', s)
        self.assertNotIn('ls -d "<那層>', s)
        self.assertIn("不寫進「其他資料夾」、不比對專案表、不更新名片", s)
        self.assertIn("Codex 的 <cwd> 照同一條判斷", s)
        # 跳過那條要在 Codex 那點之前（Codex 那點說照「其他專案」同一套）
        self.assertLess(s.index("跳過別的助理資料夾的對話"), s.index("Codex（跟 Claude 一樣跨專案"))

    def test_find_home_checks_cwd_before_card(self):
        s = open(FIND_HOME_MD, encoding="utf-8").read()
        step1 = s.index("1. **這場在不在某個助理資料夾裡**")
        step2 = s.index("2. **地址卡**")
        step3 = s.index("3. **問主人**")
        self.assertLess(step1, step2)
        self.assertLess(step2, step3)
        self.assertIn("不看地址卡", s[step1:step2])
        # find-home.sh 跟這份同順序：不再叫 AI「開在助理資料夾裡時不要用它」
        self.assertNotIn("開在助理資料夾裡時不要用它", s)
        self.assertNotIn("它先看地址卡", s)
        self.assertIn("順序跟這份一樣", s[step1:step2])
        self.assertIn("不在任何助理資料夾裡", s[step2:step3])
        self.assertIn('cat "$HOME/.buddyos/home"', s[step2:step3])

    def test_find_home_sh_order_text(self):
        s = open(FIND_HOME_SH, encoding="utf-8").read()
        body = s[s.index("buddyos_find_home() {"):]
        body = body[:body.index("\n}")]
        # ① 往上找 ② 設定 ③ 地址卡
        self.assertLess(body.index("buddyos_home_above"), body.index("buddyos_home_config"))
        self.assertLess(body.index("buddyos_home_config"), body.index("buddyos_home_card"))

    def test_mods_find_home_order_text(self):
        s = open(REGISTER_TSX, encoding="utf-8").read()
        body = s[s.index("async function findHome("):]
        body = body[:body.index("\n}\n")]
        self.assertLess(body.index("parentDir(dir)"), body.index("configured"))
        self.assertLess(body.index("configured"), body.index("'.buddyos', 'home'"))

    def test_safety_gate_does_not_use_find_home(self):
        # 安全關卡（擋刪檔、擋改設定）認助理資料夾靠 CLAUDE_PROJECT_DIR／腳本位置／cwd，不靠 find-home.sh，
        # 所以 find-home.sh 改順序不會讓它變鬆。哪天關卡改用 find-home.sh，這條會失敗，要重新檢查。
        for name in ("safety-gate.sh", "agent-hook.sh"):
            s = open(os.path.join(AGENT_HOOKS, name), encoding="utf-8").read()
            self.assertNotIn("find-home", s, name)
            self.assertNotIn("buddyos_find_home", s, name)
            self.assertNotIn(".buddyos/home", s, name)

    def test_no_2_0_names(self):
        for p in (DAILY_LOG, FIND_HOME_MD):
            s = open(p, encoding="utf-8").read()
            self.assertNotIn("buddyos-2", s, p)
            self.assertNotIn("2.0", s, p)


class TwoAgents(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="buddyos-multi-home."))
        self.home = os.path.join(self.tmp, "home")
        self.a = os.path.join(self.tmp, "Agent", "agent-a")
        self.b = os.path.join(self.tmp, "Agent", "agent-b")
        self.proj = os.path.join(self.tmp, "work", "shop-site")
        for d in (self.home, self.proj, os.path.join(self.a, "400_Project", "x"), os.path.join(self.b, "400_Project", "y")):
            os.makedirs(d, exist_ok=True)
        make_home(self.a)
        make_home(self.b)
        # 地址卡指到 B（後裝的那個）
        os.makedirs(os.path.join(self.home, ".buddyos"))
        with open(os.path.join(self.home, ".buddyos", "home"), "w", encoding="utf-8") as f:
            f.write(self.b + "\n")
        self.env = dict(os.environ, HOME=self.home)
        self.env.pop("CLAUDE_PLUGIN_OPTION_ASSISTANT_DIR", None)
        self.env.pop("CLAUDE_PLUGIN_OPTION_assistant_dir", None)

        # Claude 對話紀錄：每個資料夾一個 .jsonl，第一行帶 cwd
        projects = os.path.join(self.home, ".claude", "projects")
        self.claude = {}
        for name, cwd in (
            ("a-root", self.a),
            ("a-sub", os.path.join(self.a, "400_Project", "x")),
            ("b-root", self.b),
            ("b-sub", os.path.join(self.b, "400_Project", "y")),
            ("proj", self.proj),
        ):
            p = os.path.join(projects, dash_name(cwd), name + ".jsonl")
            write_jsonl(p, [
                {"type": "user", "cwd": cwd, "timestamp": "2026-11-01T01:00:00Z", "message": {"content": "hi"}},
            ])
            self.claude[name] = p
        # Codex 對話紀錄：第一行 session_meta
        sessions = os.path.join(self.home, ".codex", "sessions", "2026", "11", "01")
        self.codex = {}
        for name, cwd in (("cx-a", self.a), ("cx-b", self.b), ("cx-proj", self.proj)):
            p = os.path.join(sessions, name + ".jsonl")
            write_jsonl(p, [{"type": "session_meta", "payload": {"cwd": cwd, "thread_source": "user"}}])
            self.codex[name] = p

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def classify(self, loc, f, kind="claude"):
        r = subprocess.run(["bash", "-c", CLASSIFY_SH, "x", loc, f, kind], env=self.env,
                           capture_output=True, text=True, check=True, timeout=60)
        return r.stdout.strip()

    def find_home(self, cwd):
        r = subprocess.run(["bash", "-c", FIND_HOME_RULE_SH, "x", FIND_HOME_SH, cwd], env=self.env,
                           capture_output=True, text=True, timeout=60)
        return r.stdout.strip() if r.returncode == 0 else None

    # ---- 日誌：A 不讀 B、B 不讀 A ----
    def test_log_of_a_skips_b(self):
        got = {k: self.classify(self.a, p) for k, p in self.claude.items()}
        self.assertEqual(got, {"a-root": "own", "a-sub": "own", "b-root": "other-agent",
                               "b-sub": "other-agent", "proj": "other"})

    def test_log_of_b_skips_a(self):
        got = {k: self.classify(self.b, p) for k, p in self.claude.items()}
        self.assertEqual(got, {"a-root": "other-agent", "a-sub": "other-agent", "b-root": "own",
                               "b-sub": "own", "proj": "other"})

    def test_codex_same_rule(self):
        got = {k: self.classify(self.a, p, "codex") for k, p in self.codex.items()}
        self.assertEqual(got, {"cx-a": "own", "cx-b": "other-agent", "cx-proj": "other"})

    def test_sibling_prefix_is_not_own(self):
        # agent-a 跟 agent-ab：前綴一樣但不是「在 <位置> 底下」
        ab = self.a + "b"
        make_home(ab)
        p = os.path.join(self.home, ".claude", "projects", dash_name(ab), "ab.jsonl")
        write_jsonl(p, [{"type": "user", "cwd": ab}])
        self.assertEqual(self.classify(self.a, p), "other-agent")

    # ---- 找家：先看這場所在的資料夾，不在助理資料夾才看地址卡 ----
    def test_find_home_in_a_ignores_card(self):
        self.assertEqual(self.find_home(self.a), self.a)
        self.assertEqual(self.find_home(os.path.join(self.a, "400_Project", "x")), self.a)

    def test_find_home_in_b(self):
        self.assertEqual(self.find_home(os.path.join(self.b, "400_Project", "y")), self.b)

    def test_find_home_outside_uses_card(self):
        self.assertEqual(self.find_home(self.proj), self.b)

    def test_find_home_no_card_outside(self):
        os.rename(os.path.join(self.home, ".buddyos", "home"), os.path.join(self.home, ".buddyos", "home.off"))
        self.assertIsNone(self.find_home(self.proj))
        self.assertEqual(self.find_home(self.a), self.a)

    # ---- find-home.sh 直接跑（①往上找 ②設定 ③地址卡）----
    def run_sh(self, start=None, env=None, cwd=None):
        args = ["bash", FIND_HOME_SH] + ([start] if start is not None else [])
        r = subprocess.run(args, env=env or self.env, cwd=cwd, capture_output=True, text=True, timeout=60)
        return (r.stdout.strip() if r.returncode == 0 else None), r.returncode

    def test_find_home_sh_in_a_ignores_card(self):
        # find-home.md 第 1 步「開在哪個助理資料夾就用哪個、不看地址卡」，find-home.sh 同一套
        self.assertEqual(self.run_sh(self.a), (self.a, 0))
        self.assertEqual(self.run_sh(os.path.join(self.a, "400_Project", "x")), (self.a, 0))
        self.assertEqual(self.run_sh(os.path.join(self.b, "400_Project", "y")), (self.b, 0))

    def test_find_home_sh_no_arg_uses_pwd(self):
        self.assertEqual(self.run_sh(cwd=os.path.join(self.a, "400_Project", "x")), (self.a, 0))
        self.assertEqual(self.run_sh(cwd=self.proj), (self.b, 0))

    def test_find_home_sh_outside_uses_card(self):
        self.assertEqual(self.run_sh(self.proj), (self.b, 0))

    def test_find_home_sh_outside_no_card(self):
        os.rename(os.path.join(self.home, ".buddyos", "home"), os.path.join(self.home, ".buddyos", "home.off"))
        self.assertEqual(self.run_sh(self.proj), (None, 1))
        self.assertEqual(self.run_sh(self.a), (self.a, 0))

    def test_find_home_sh_config_only_outside(self):
        # plugin 設定 assistant_dir 指到 A：在 B 裡還是用 B；不在助理資料夾時設定比地址卡（B）優先
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_ASSISTANT_DIR=self.a)
        self.assertEqual(self.run_sh(self.b, env=env), (self.b, 0))
        self.assertEqual(self.run_sh(self.proj, env=env), (self.a, 0))

    def test_find_home_sh_half_home_is_not_home(self):
        # 只有 000_Agent/ 或只有 .buddyos.env 都不算家：往上找跳過它，照地址卡
        only_dir = os.path.join(self.proj, "only-dir")
        os.makedirs(os.path.join(only_dir, "000_Agent"))
        only_env = os.path.join(self.proj, "only-env")
        os.makedirs(only_env)
        open(os.path.join(only_env, ".buddyos.env"), "w").close()
        self.assertEqual(self.run_sh(only_dir), (self.b, 0))
        self.assertEqual(self.run_sh(only_env), (self.b, 0))
        # 地址卡指到半個家 → 不算，找不到
        with open(os.path.join(self.home, ".buddyos", "home"), "w", encoding="utf-8") as f:
            f.write(only_dir + "\n")
        self.assertEqual(self.run_sh(self.proj), (None, 1))
        # 設定指到半個家 → 不算，往下看地址卡（也是半個家）→ 找不到
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_ASSISTANT_DIR=only_env)
        self.assertEqual(self.run_sh(self.proj, env=env), (None, 1))

    # ---- 記憶提醒 hook（memory-reminder.sh）實際跑 ----
    def reminder(self, cwd, extra=None):
        payload = {"session_id": "s1", "hook_event_name": "UserPromptSubmit", "cwd": cwd, "prompt": "幫我看一下"}
        payload.update(extra or {})
        env = dict(self.env)
        env.pop("CLAUDE_PROJECT_DIR", None)
        r = subprocess.run(["bash", MEMORY_REMINDER_SH], input=json.dumps(payload, ensure_ascii=False),
                           env=env, cwd=self.tmp, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_reminder_in_a_silent_even_if_card_is_b(self):
        # 在助理資料夾裡（含子資料夾）不提醒：那裡自己的 agent-hook.sh 會提醒，家就是所在的那個
        self.assertEqual(self.reminder(self.a), "")
        self.assertEqual(self.reminder(os.path.join(self.a, "400_Project", "x")), "")
        self.assertEqual(self.reminder(self.b), "")

    def test_reminder_outside_points_to_card(self):
        out = self.reminder(self.proj)
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("寫進助理資料夾 " + self.b, ctx)
        self.assertNotIn(self.a, ctx)

    def test_reminder_outside_config_before_card(self):
        payload = {"session_id": "s1", "cwd": self.proj, "prompt": "hi"}
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_ASSISTANT_DIR=self.a)
        r = subprocess.run(["bash", MEMORY_REMINDER_SH], input=json.dumps(payload), env=env,
                           capture_output=True, text=True, timeout=60)
        ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("寫進助理資料夾 " + self.a, ctx)

    def test_reminder_outside_no_card_silent(self):
        os.rename(os.path.join(self.home, ".buddyos", "home"), os.path.join(self.home, ".buddyos", "home.off"))
        self.assertEqual(self.reminder(self.proj), "")

    def test_reminder_half_home_is_outside(self):
        # 只有 000_Agent/ 沒有身分牌：不算助理資料夾，照一般專案提醒寫進地址卡的 B
        fake = os.path.join(self.proj, "fake")
        os.makedirs(os.path.join(fake, "000_Agent"))
        ctx = json.loads(self.reminder(fake))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("寫進助理資料夾 " + self.b, ctx)

    def test_reminder_skips_subagent(self):
        self.assertEqual(self.reminder(self.proj, {"agent_id": "abc"}), "")


if __name__ == "__main__":
    unittest.main()
