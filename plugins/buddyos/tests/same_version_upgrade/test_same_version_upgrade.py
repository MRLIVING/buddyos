#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""同版號重新打包也要升級。

起因：同一個 0.9.32-dev 重打好幾次，上傳新包後開場自動升級（hooks/auto-upgrade.sh）只比版號、一樣就不升，
/buddyos-upgrade 也說「已經是最新」，助理資料夾的 hook 還是舊的。
做法：版號完全一樣時跑 install.sh diff（只讀）比固定檔內容，有不同就照常升級。

這裡把 plugin 複製到暫存資料夾（可以改範本、改版號而不碰 repo），HOME 也指到暫存資料夾，
用複製出來的 install.sh 建一個助理，再實際跑 auto-upgrade.sh（餵跟 Claude Code 一樣的環境變數）看：
  1. 同版號、固定檔都一樣 → 不升、不印；diff 印 NEEDS_UPGRADE=0。
  2. 同版號、固定檔不同（hook 程式、. 開頭的設定、中文安裝名的檔）→ diff 列出來、NEEDS_UPGRADE=1；auto-upgrade 升級、訊息講「版號相同」，
     升完再開場一次不會再升（會收斂）。
  3. 代換的檔不誤判：AGENTS.md 只比基本規則段（使用者段外的規則不算不同）；使用者的檔、.gitignore、身分牌不比。
  4. 比對失敗不擋開場：diff 出錯、舊的 install.sh 沒有 diff → auto-upgrade exit 0、不印、不升。
  5. 數字一樣但「-」尾巴不同不比；版本較舊照舊升級（測試版的「-」尾巴不再被 install.sh 當成讀不到版本）。
  6. 開場 hook 印的 JSON 是合法 UTF-8（Python 叫子程式時的語系下，bash 3.2 會把 $變數 後面緊接的中文第一個位元組吃掉）。
用法（toolkit 根目錄）：python3 plugins/buddyos/tests/same_version_upgrade/test_same_version_upgrade.py -v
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
UPGRADE_SKILL = os.path.join(PLUGIN, "skills", "buddyos-upgrade")
VER = "0.9.33-dev"
HOOK_REL = os.path.join("000_Agent", "scripts", "hooks", "agent-hook.sh")


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


def append(path, text):
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)


def env_value(agent, key):
    m = re.search(r"^%s=(.*)$" % key, read(agent, ".buddyos.env"), re.M)
    return m.group(1) if m else None


def set_env_value(agent, key, value):
    p = os.path.join(agent, ".buddyos.env")
    s = re.sub(r"^%s=.*$" % key, "%s=%s" % (key, value), read(p), flags=re.M)
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


@unittest.skipUnless(shutil.which("git"), "沒有 git")
class SameVersionUpgrade(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="buddyos-same-ver-"))
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.plugin = os.path.join(self.tmp, "plugin")
        # pack/：組織設定值（install.sh 從 pack/pack.json 寫寄出設定，沒有它寄出設定寫不成、檢查 FAIL）
        for d in (".claude-plugin", ".codex-plugin", "hooks", "skills", "pack"):
            shutil.copytree(os.path.join(PLUGIN, d), os.path.join(self.plugin, d))
        self.set_plugin_version(VER)
        self.install = os.path.join(self.plugin, "skills", "buddyos-create", "scripts", "install.sh")
        self.files = os.path.join(self.plugin, "skills", "buddyos-create", "files")
        self.scripts = os.path.join(self.plugin, "skills", "buddyos-create", "scripts")
        self.agent = os.path.join(self.tmp, "agent")
        self.env = dict(os.environ, HOME=self.home, TMPDIR=self.tmp)
        self.env.pop("CLAUDE_PLUGIN_ROOT", None)
        self.env.pop("CLAUDE_PROJECT_DIR", None)
        r = self.run_install("install")
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        self.assertEqual(env_value(self.agent, "TEMPLATE_VERSION"), VER)

    def tearDown(self):
        for root, dirs, files in os.walk(self.tmp):
            for n in dirs + files:
                try:
                    os.chmod(os.path.join(root, n), 0o755)
                except OSError:
                    pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- 工具 ----
    def set_plugin_version(self, v):
        for rel in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
            p = os.path.join(self.plugin, rel)
            d = json.loads(read(p))
            d["version"] = v
            with open(p, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=2)

    def run_install(self, mode, install=None):
        return subprocess.run(["/bin/bash", install or self.install, mode, self.agent], env=self.env, cwd=self.tmp,
                              capture_output=True, text=True, timeout=300)

    def diff(self):
        r = self.run_install("diff")
        lines = r.stdout.splitlines()
        return r, [l[len("DIFF_FILE="):] for l in lines if l.startswith("DIFF_FILE=")]

    def hook(self, plugin=None):
        env = dict(self.env, CLAUDE_PROJECT_DIR=self.agent, CLAUDE_PLUGIN_ROOT=plugin or self.plugin)
        r = subprocess.run(["/bin/bash", os.path.join(PLUGIN, "hooks", "auto-upgrade.sh")], env=env, cwd=self.agent,
                           input=json.dumps({"cwd": self.agent, "hook_event_name": "SessionStart"}),
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    # ---- 1. 同版號、都一樣 ----
    def test_same_version_identical_does_nothing(self):
        r, files = self.diff()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(files, [])
        self.assertIn("NEEDS_UPGRADE=0", r.stdout.splitlines())
        self.assertIn("RESULT: OK", r.stdout.splitlines())
        self.assertEqual(self.hook(), "")
        self.assertEqual(env_value(self.agent, "UPGRADED_AT"), "")

    def test_diff_is_fast(self):
        t = time.time()
        r, _ = self.diff()
        self.assertEqual(r.returncode, 0)
        self.assertLess(time.time() - t, 10, "開場 hook 有時限，比對要快")

    # ---- 2. 同版號、固定檔不同 → 升級 ----
    def test_same_version_changed_hook_upgrades(self):
        append(os.path.join(self.files, HOOK_REL), "# 同版號重新打包\n")
        r, files = self.diff()
        self.assertEqual(files, ["000_Agent/scripts/hooks/agent-hook.sh"])
        self.assertIn("NEEDS_UPGRADE=1", r.stdout.splitlines())
        out = self.hook()
        msg = json.loads(out)
        self.assertIn("版號相同", msg["systemMessage"])
        self.assertIn("助理已自動升級 %s" % VER, msg["systemMessage"])
        self.assertIn("版號相同", msg["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(read(self.agent, HOOK_REL), read(self.files, HOOK_REL))
        self.assertTrue(env_value(self.agent, "UPGRADED_AT"))
        self.assertEqual(env_value(self.agent, "TEMPLATE_VERSION"), VER)
        # 升完會收斂：下一次開場不再升
        self.assertEqual(self.hook(), "")

    def test_dot_settings_and_chinese_names_compared_by_install_name(self):
        append(os.path.join(self.scripts, "settings.json"), "\n")
        append(os.path.join(self.files, "100_Todo", "00_todo-index.md"), "\n")
        os.remove(os.path.join(self.agent, ".codex", "config.toml"))
        r, files = self.diff()
        self.assertIn(".claude/settings.json", files)
        self.assertIn("100_Todo/00_待辦總表.md", files)
        self.assertIn(".codex/config.toml", files)  # 資料夾裡沒有也算不同（upgrade 會補）
        self.assertIn("NEEDS_UPGRADE=1", r.stdout.splitlines())

    # ---- 3. 代換的檔不誤判 ----
    def test_agents_md_only_company_block(self):
        append(os.path.join(self.agent, "AGENTS.md"), "\n- NEVER：使用者自己的規則（測試）\n")
        r, files = self.diff()
        self.assertEqual(files, [], r.stdout)
        self.assertEqual(self.hook(), "")
        # 範本的基本規則段改了 → 算不同，升級後使用者自己的規則還在
        p = os.path.join(self.files, "AGENTS.md")
        s = read(p)
        end = "<!-- buddyos 基本規則:END -->"
        self.assertEqual(s.count(end), 1)
        with open(p, "w", encoding="utf-8") as f:
            f.write(s.replace(end, "- 基本規則段新的一行（測試）\n" + end))
        r, files = self.diff()
        self.assertEqual(files, ["AGENTS.md（基本規則段）"])
        self.assertIn("版號相同", json.loads(self.hook())["systemMessage"])
        a = read(self.agent, "AGENTS.md")
        self.assertIn("基本規則段新的一行（測試）", a)
        self.assertIn("使用者自己的規則（測試）", a)
        self.assertEqual(self.hook(), "")

    def test_user_files_not_compared(self):
        append(os.path.join(self.agent, "000_Agent", "profile", "user.md"), "\n使用者寫的\n")
        append(os.path.join(self.agent, "000_Agent", "knowledge", "REPOS.md"), "\n- my-repo\n")
        append(os.path.join(self.agent, ".gitignore"), "\nmy-own/\n")
        append(os.path.join(self.agent, ".buddyos.env"), "\n")
        # 範本裡「沒有才補」的檔改了也不算（升級不會換它，比了會每次開場都升）
        append(os.path.join(self.files, "000_Agent", "knowledge", "REPOS.md"), "\n")
        r, files = self.diff()
        self.assertEqual(files, [], r.stdout)
        self.assertIn("NEEDS_UPGRADE=0", r.stdout.splitlines())

    # ---- 4. 比對失敗不擋開場 ----
    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root 讀得到 000 的檔")
    def test_diff_error_does_not_upgrade(self):
        append(os.path.join(self.files, HOOK_REL), "# 同版號重新打包\n")
        backup = os.path.join(self.agent, "000_Agent", "scripts", "backup.sh")
        os.chmod(backup, 0)
        r, _ = self.diff()
        self.assertEqual(r.returncode, 1)
        self.assertIn("DIFF_ERROR=000_Agent/scripts/backup.sh", r.stdout)
        self.assertIn("RESULT: FAIL", r.stdout)
        self.assertNotIn("NEEDS_UPGRADE=1", r.stdout)
        self.assertEqual(self.hook(), "")
        self.assertNotEqual(read(self.agent, HOOK_REL), read(self.files, HOOK_REL))

    def test_old_or_broken_install_sh_does_not_upgrade(self):
        marker = os.path.join(self.tmp, "upgrade-called")
        stubs = {
            # 舊的 install.sh：沒有 diff，印用法、結束碼 2
            "old": 'case "$1" in diff) echo "用法："; exit 2 ;; upgrade) touch "%s" ;; esac\n' % marker,
            # 印了 NEEDS_UPGRADE=1 但沒有 RESULT: OK
            "half": 'case "$1" in diff) echo NEEDS_UPGRADE=1; exit 0 ;; upgrade) touch "%s" ;; esac\n' % marker,
            # 比對失敗
            "fail": 'case "$1" in diff) echo NEEDS_UPGRADE=1; echo "RESULT: OK"; exit 1 ;; upgrade) touch "%s" ;; esac\n' % marker,
        }
        for name, body in stubs.items():
            fake = os.path.join(self.tmp, "fake-" + name)
            os.makedirs(os.path.join(fake, ".claude-plugin"))
            shutil.copy(os.path.join(self.plugin, ".claude-plugin", "plugin.json"), os.path.join(fake, ".claude-plugin"))
            sdir = os.path.join(fake, "skills", "buddyos-create", "scripts")
            os.makedirs(sdir)
            with open(os.path.join(sdir, "install.sh"), "w", encoding="utf-8") as f:
                f.write("#!/bin/bash\n" + body)
            self.assertEqual(self.hook(plugin=fake), "", name)
            self.assertFalse(os.path.exists(marker), name)

    # ---- 5. 尾巴不同不比；較舊照舊升 ----
    def test_same_number_different_tail_not_compared(self):
        set_env_value(self.agent, "TEMPLATE_VERSION", "0.9.33")
        append(os.path.join(self.files, HOOK_REL), "# 不同\n")
        self.assertEqual(self.hook(), "")
        self.assertNotEqual(read(self.agent, HOOK_REL), read(self.files, HOOK_REL))

    def test_older_version_still_upgrades(self):
        set_env_value(self.agent, "TEMPLATE_VERSION", "0.9.32-dev")
        msg = json.loads(self.hook())
        self.assertIn("0.9.32-dev → %s" % VER, msg["systemMessage"])
        self.assertNotIn("版號相同", msg["systemMessage"])
        # 測試版的「-」尾巴不再被當成讀不到版本（以前會多印 0.7.0 改名提醒、AGENTS.md 基本規則段被當成改過而不換）
        self.assertNotIn("skill 改了名字", msg["systemMessage"])
        self.assertEqual(env_value(self.agent, "TEMPLATE_VERSION"), VER)


class UpgradeSkillText(unittest.TestCase):
    def test_skill_and_checklist_use_diff(self):
        skill = read(UPGRADE_SKILL, "SKILL.md")
        checklist = read(UPGRADE_SKILL, "checklist.md")
        self.assertIn('install.sh" diff "<家>"', skill)
        self.assertIn('install.sh" diff "<家>"', checklist)
        self.assertIn("NEEDS_UPGRADE=1", checklist)
        self.assertNotIn("同版號重新打包的測試版要手動升", checklist)

    def test_hook_comment(self):
        s = read(PLUGIN, "hooks", "auto-upgrade.sh")
        self.assertIn('bash "$INSTALL" diff "$DIR"', s)
        self.assertIn("NEEDS_UPGRADE=1", s)


if __name__ == "__main__":
    unittest.main()
