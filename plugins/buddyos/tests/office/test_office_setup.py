#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""buddyos-office（建立我的辦公室）的測試：都在暫存資料夾跑，不碰真的助理資料夾、不建真的定時執行。

- Windows 分支在 Mac 上模擬：路徑（%APPDATA%、Microsoft Store 版的 Packages、%LOCALAPPDATA%）、工作排程器 XML、
  schtasks 指令、中文和空白路徑的引號、UTF-16 的 XML、Windows 的鎖（假的 msvcrt）。不實際執行 schtasks。
- 人資點名程式整支跑一次：假的排程清單＋假的對話紀錄 → csv（UTF-8、沒有 BOM、欄位對）。
- 程式和範本裡沒有個人的路徑、名字、試算表 ID。

用法（toolkit 根目錄）：python3 plugins/buddyos/tests/office/test_office_setup.py -v
"""
import codecs
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import types
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/buddyos
SKILL = os.path.join(PLUGIN, "skills", "buddyos-office")
SCRIPTS = os.path.join(SKILL, "scripts")
sys.path.insert(0, SCRIPTS)
import roll_call  # noqa: E402
import office_setup  # noqa: E402
import make_page  # noqa: E402

NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}

_FAKE = {}


def setUpModule():
    """找 Claude 資料夾的程式會看家目錄、%APPDATA%、%LOCALAPPDATA%：測試一律換成空的暫存資料夾，不讀這台電腦真的 Claude。"""
    _FAKE["dir"] = tempfile.TemporaryDirectory()
    h = _FAKE["dir"].name
    _FAKE["home"] = mock.patch.object(roll_call, "HOME", h)
    _FAKE["env"] = mock.patch.dict(os.environ, {"APPDATA": os.path.join(h, "AppData", "Roaming"),
                                               "LOCALAPPDATA": os.path.join(h, "AppData", "Local")})
    _FAKE["home"].start()
    _FAKE["env"].start()


def tearDownModule():
    _FAKE["env"].stop()
    _FAKE["home"].stop()
    _FAKE["dir"].cleanup()


def write(p, text, enc="utf-8"):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding=enc) as f:
        f.write(text)


def make_agent(root, name="My Agent_2", assistant="小助", owner="小明"):
    d = os.path.join(root, name)
    write(os.path.join(d, "000_Agent", "profile", "soul.md"), f"# 助理是誰\n\n- 講話方式：短\n- 名字：{assistant}\n")
    write(os.path.join(d, "000_Agent", "profile", "user.md"), f"# 我是誰\n\n- 稱呼：{owner}\n- 工作：業務\n")
    return d


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = fn(*a, **k)
    return rc, buf.getvalue()


class Identity(unittest.TestCase):
    def test_code_rules(self):
        self.assertEqual(office_setup.agent_code("/Users/x/Agent/My Agent_2"), "my-agent-2")
        self.assertEqual(office_setup.agent_code("C:\\Users\\x\\Documents\\my-agent"), "my-agent")

    def test_code_chinese_folder_matches_cksum(self):
        p = "/Users/x/文件/我的助理"
        got = office_setup.agent_code(p)
        try:
            out = subprocess.run(["cksum"], input=p.encode("utf-8"), capture_output=True, check=True).stdout.decode()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("這台沒有 cksum")
        self.assertEqual(got, out.split()[0][:6])

    def test_identity_from_profile(self):
        with tempfile.TemporaryDirectory() as t:
            d = make_agent(t)
            self.assertEqual(office_setup.read_identity(d), {"code": "my-agent-2", "assistant_name": "小助", "owner_name": "小明"})

    def test_identity_fallback(self):
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, "a")
            write(os.path.join(d, "000_Agent", "profile", "soul.md"), "- 名字：（跳過）\n")
            i = office_setup.read_identity(d)
            self.assertEqual((i["assistant_name"], i["owner_name"]), ("助理", "主人"))


class WindowsPaths(unittest.TestCase):
    def test_app_dirs_appdata_and_store(self):
        with tempfile.TemporaryDirectory() as t:
            appdata = os.path.join(t, "Roaming")
            local = os.path.join(t, "Local")
            os.makedirs(os.path.join(local, "Packages", "Claude_pzs8sxrjxfjjc"))
            os.makedirs(os.path.join(local, "Packages", "Microsoft.Something"))
            env = {"APPDATA": appdata, "LOCALAPPDATA": local}
            dirs = roll_call.claude_app_dirs(is_win=True, env=env)
            self.assertEqual(dirs[0], os.path.join(appdata, "Claude"))
            self.assertEqual(dirs[1], os.path.join(local, "Packages", "Claude_pzs8sxrjxfjjc", "LocalCache", "Roaming", "Claude"))
            self.assertEqual(len(dirs), 2)
            roots = roll_call.sessions_roots({}, is_win=True, env=env)
            self.assertTrue(all(r.endswith("claude-code-sessions") for r in roots))

    def test_state_dir_windows(self):
        self.assertEqual(roll_call.default_state_dir("abc", is_win=True, env={"LOCALAPPDATA": "C:\\L"}),
                         os.path.join("C:\\L", "buddyos-office", "abc"))

    def test_projects_dir(self):
        self.assertEqual(roll_call.projects_dir({}, env={}), os.path.join(roll_call.HOME, ".claude", "projects"))
        self.assertEqual(roll_call.projects_dir({}, env={"CLAUDE_CONFIG_DIR": "/c"}), os.path.join("/c", "projects"))
        self.assertEqual(roll_call.projects_dir({"claude_projects_dir": "/p"}, env={"CLAUDE_CONFIG_DIR": "/c"}), "/p")

    def test_schedule_fallback_says_where_it_looked(self):
        with tempfile.TemporaryDirectory() as t:
            cfg = {"claude_projects_dir": os.path.join(t, ".claude", "projects")}
            tasks, src, note = roll_call.load_schedules(cfg, [os.path.join(t, "沒有這個", "claude-code-sessions")])
            self.assertEqual((tasks, src), ({}, "none"))
            self.assertIn("沒有這個", note)
            os.makedirs(os.path.join(t, ".claude", "scheduled-tasks", "morning-abc"))
            tasks, src, note = roll_call.load_schedules(cfg, [os.path.join(t, "沒有這個")])
            self.assertEqual(src, "folders")
            self.assertIn("morning-abc", tasks)
            self.assertIn("退回", note)


class WindowsTask(unittest.TestCase):
    PY = "C:\\Program Files\\Python313\\pythonw.exe"
    SCRIPT = "C:\\Users\\王 小明\\Documents\\我的 助理\\000_Agent\\office\\roll_call.py"

    def test_xml_utf16_and_content(self):
        xml = office_setup.win_task_xml("DOM\\王小明", self.PY, self.SCRIPT, os.path.dirname(self.SCRIPT), start="2026-11-05T00:00:00")
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "office-task.xml")
            with open(p, "w", encoding="utf-16") as f:
                f.write(xml)
            with open(p, "rb") as f:
                raw = f.read()
            self.assertTrue(raw.startswith(codecs.BOM_UTF16_LE) or raw.startswith(codecs.BOM_UTF16_BE))
            root = ET.fromstring(raw.decode("utf-16").replace('encoding="UTF-16"', ""))
        self.assertEqual(root.find("t:Actions/t:Exec/t:Command", NS).text, self.PY)
        self.assertEqual(root.find("t:Actions/t:Exec/t:Arguments", NS).text, f'-I "{self.SCRIPT}" --log')
        self.assertEqual(root.find("t:Triggers/t:LogonTrigger/t:UserId", NS).text, "DOM\\王小明")
        for trig in ("LogonTrigger", "TimeTrigger"):
            self.assertEqual(root.find(f"t:Triggers/t:{trig}/t:Repetition/t:Interval", NS).text, "PT1M")
        s = root.find("t:Settings", NS)
        self.assertEqual(s.find("t:DisallowStartIfOnBatteries", NS).text, "false")
        self.assertEqual(s.find("t:StopIfGoingOnBatteries", NS).text, "false")
        self.assertEqual(s.find("t:MultipleInstancesPolicy", NS).text, "IgnoreNew")
        self.assertEqual(root.find("t:Principals/t:Principal/t:LogonType", NS).text, "InteractiveToken")

    def test_xml_escapes_ampersand(self):
        xml = office_setup.win_task_xml("u", self.PY, "C:\\A&B\\roll_call.py", "C:\\A&B")
        root = ET.fromstring(xml.replace('encoding="UTF-16"', ""))
        self.assertEqual(root.find("t:Actions/t:Exec/t:WorkingDirectory", NS).text, "C:\\A&B")

    def test_commands_and_fallback_quoting(self):
        create, run, query, fb = office_setup.win_commands("\\buddyos\\office-abc", "C:\\L\\buddyos-office\\abc\\office-task.xml", self.PY, self.SCRIPT)
        self.assertEqual(create, ["schtasks", "/Create", "/TN", "\\buddyos\\office-abc", "/XML", "C:\\L\\buddyos-office\\abc\\office-task.xml", "/F"])
        self.assertEqual(run[:2], ["schtasks", "/Run"])
        self.assertIn("/Query", query)
        self.assertIn('/SC MINUTE /MO 1', fb)
        self.assertIn('\\"C:\\Program Files\\Python313\\pythonw.exe\\"', fb)     # /TR 裡的引號要跳脫
        self.assertIn(self.SCRIPT.replace("\\", "\\"), fb)

    def test_win_user(self):
        self.assertEqual(office_setup.win_user({"USERDOMAIN": "D", "USERNAME": "u"}), "D\\u")
        self.assertEqual(office_setup.win_user({"USERNAME": "u"}), "u")

    def test_pythonw_choice(self):
        with tempfile.TemporaryDirectory() as t:
            exe = os.path.join(t, "python.exe")
            write(exe, "")
            p, w = office_setup.python_for_schedule(True, exe)
            self.assertEqual(p, exe)
            self.assertIn("pythonw", w)
            write(os.path.join(t, "pythonw.exe"), "")
            p, w = office_setup.python_for_schedule(True, exe)
            self.assertEqual((p, w), (os.path.join(t, "pythonw.exe"), ""))
        self.assertTrue(office_setup.python_warnings("C:\\Users\\u\\AppData\\Local\\Microsoft\\WindowsApps\\python.exe", True))

    def test_schedule_dry_run_windows_runs_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            d = make_agent(t, "我的 助理")
            state = os.path.join(t, "state")
            rc, out = quiet(office_setup.main, ["install", "--agent-dir", d, "--platform", "windows"])
            self.assertEqual(rc, 0, out)
            cfgp = os.path.join(d, "000_Agent", "office", "office_config.json")
            with open(cfgp, encoding="utf-8") as f:
                cfg = json.load(f)
            cfg["state_dir"] = state
            with open(cfgp, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False)
            calls = []
            orig = subprocess.run
            subprocess.run = lambda *a, **k: calls.append(a) or orig(["true"])
            try:
                rc, out = quiet(office_setup.main, ["schedule", "--agent-dir", d, "--platform", "windows", "--dry-run",
                                                    "--python", "C:\\Py\\python.exe", "--user", "D\\u"])
            finally:
                subprocess.run = orig
            self.assertEqual(rc, 0, out)
            self.assertEqual(calls, [])                      # dry-run 不執行任何指令
            self.assertFalse(os.path.exists(state))          # 也不寫檔
            self.assertIn("schtasks /Create /TN \\buddyos\\office-", out)
            self.assertIn("每 1 分鐘＋登入時", out)


class Install(unittest.TestCase):
    def test_install_windows_config_and_gitignore(self):
        with tempfile.TemporaryDirectory() as t:
            d = make_agent(t)
            write(os.path.join(d, ".gitignore"), ".DS_Store")
            for _ in range(2):
                rc, out = quiet(office_setup.main, ["install", "--agent-dir", d, "--platform", "windows"])
                self.assertEqual(rc, 0, out)
            off = os.path.join(d, "000_Agent", "office")
            self.assertTrue(os.path.isfile(os.path.join(off, "roll_call.py")))
            with open(os.path.join(off, "office_config.json"), encoding="utf-8") as f:
                cfg = json.load(f)
            self.assertEqual((cfg["code"], cfg["assistant_name"], cfg["owner_name"], cfg["interval_sec"], cfg["csv_path"]),
                             ("my-agent-2", "小助", "小明", 60, "000_Agent/office/office.csv"))
            with open(os.path.join(d, ".gitignore"), encoding="utf-8") as f:
                gi = f.read()
            self.assertEqual(gi.count(office_setup.GITIGNORE_LINE), 1)
            self.assertTrue(gi.startswith(".DS_Store\n"))

    def test_install_keeps_company_hours(self):
        with tempfile.TemporaryDirectory() as t:
            d = make_agent(t)
            quiet(office_setup.main, ["install", "--agent-dir", d, "--platform", "mac"])
            p = os.path.join(d, "000_Agent", "office", "office_config.json")
            with open(p, encoding="utf-8") as f:
                cfg = json.load(f)
            cfg["company_in"] = "09:00"
            with open(p, "w", encoding="utf-8") as f:
                json.dump(cfg, f)
            quiet(office_setup.main, ["install", "--agent-dir", d, "--platform", "mac"])
            with open(p, encoding="utf-8") as f:
                cfg = json.load(f)
            self.assertEqual((cfg["company_in"], cfg["interval_sec"]), ("09:00", 30))

    def test_not_agent_dir(self):
        with tempfile.TemporaryDirectory() as t:
            rc, out = quiet(office_setup.main, ["install", "--agent-dir", t])
            self.assertEqual(rc, 1)
            self.assertIn("不是助理資料夾", out)

    def test_mac_plist(self):
        x = office_setup.mac_plist("local.buddyos.office.abc", "/opt/homebrew/bin/python3", "/Users/u/我的 助理/000_Agent/office/roll_call.py", "/s")
        self.assertIn("<integer>30</integer>", x)
        self.assertIn("<string>/Users/u/我的 助理/000_Agent/office/roll_call.py</string>", x)
        self.assertIn("<string>--log</string>", x)


class Lock(unittest.TestCase):
    def test_windows_lock_uses_msvcrt(self):
        fake = types.SimpleNamespace(LK_NBLCK=2, calls=[])

        def locking(fd, mode, n):
            fake.calls.append((mode, n))
            if len(fake.calls) > 1:
                raise OSError("locked")
        fake.locking = locking
        sys.modules["msvcrt"] = fake
        try:
            with tempfile.TemporaryDirectory() as t:
                with open(os.path.join(t, "l"), "a+") as f:
                    self.assertTrue(roll_call.try_lock(f, is_win=True))
                    self.assertFalse(roll_call.try_lock(f, is_win=True))
        finally:
            del sys.modules["msvcrt"]
        self.assertEqual(fake.calls[0], (2, 1))

    @unittest.skipIf(os.name == "nt", "fcntl 只在 Mac／Linux")
    def test_posix_lock_blocks_second(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "l")
            with open(p, "a+") as a, open(p, "a+") as b:
                self.assertTrue(roll_call.try_lock(a, is_win=False))
                self.assertFalse(roll_call.try_lock(b, is_win=False))


class RollCallEndToEnd(unittest.TestCase):
    def test_csv_from_fake_home(self):
        with tempfile.TemporaryDirectory() as t:
            d = make_agent(t, "我的 助理")
            code = office_setup.agent_code(d)
            sess = os.path.join(t, "Claude", "claude-code-sessions")
            write(os.path.join(sess, "acct", "org", "scheduled-tasks.json"), json.dumps({"scheduledTasks": [
                {"id": f"morning-{code}", "cronExpression": "30 8 * * 1-5", "enabled": True, "displayName": "早安（小助）"},
                {"id": f"daily-log-{code}", "cronExpression": "40 10-22 * * *", "enabled": False},
                {"id": f"remind-1105-{code}", "fireAt": "2026-11-05T10:00:00Z", "enabled": True},
                {"id": "morning-別人", "cronExpression": "0 9 * * *", "enabled": True},
            ]}, ensure_ascii=False))
            proj = os.path.join(t, "projects", "-x")
            now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
            write(os.path.join(proj, "s1.jsonl"), "\n".join(json.dumps(o, ensure_ascii=False) for o in [
                {"type": "user", "cwd": d, "timestamp": now, "message": {"role": "user", "content": "建立我的辦公室"}},
                {"type": "custom-title", "customTitle": "建立我的辦公室, \"測試\"", "timestamp": now},
                {"type": "assistant", "timestamp": now, "message": {"stop_reason": "end_turn"}},
            ]) + "\n")
            write(os.path.join(proj, "s2.jsonl"), "\n".join(json.dumps(o, ensure_ascii=False) for o in [
                {"type": "user", "cwd": d, "timestamp": now, "message": {"content": f'<scheduled-task name="morning-{code}">'}},
                {"type": "assistant", "timestamp": now, "message": {"stop_reason": "end_turn"}},
            ]) + "\n")
            quiet(office_setup.main, ["install", "--agent-dir", d, "--platform", "mac"])
            cfgp = os.path.join(d, "000_Agent", "office", "office_config.json")
            with open(cfgp, encoding="utf-8") as f:
                cfg = json.load(f)
            cfg.update(state_dir=os.path.join(t, "state"), claude_sessions_dir=sess, claude_projects_dir=os.path.join(t, "projects"))
            with open(cfgp, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False)
            r = subprocess.run([sys.executable, "-I", os.path.join(d, "000_Agent", "office", "roll_call.py"), "-v"],
                               capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
            csvp = os.path.join(d, "000_Agent", "office", "office.csv")
            with open(csvp, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(codecs.BOM_UTF8))
            self.assertNotIn(b"\r\n", raw)
            rows = office_setup.read_csv_rows(csvp)
            self.assertEqual(list(rows[0].keys()), roll_call.CSV_HEADER)
            s = office_setup.summarize(rows)
            self.assertFalse(s["stale"])
            self.assertEqual(s["meta"]["assistant"], "小助")
            self.assertEqual(s["meta"]["schedule_source"], "desktop")
            names = {r["id"]: r for r in s["staff"]}
            self.assertEqual(set(names), {"morning", "daily-log"})          # 一次性提醒、別人的排程不算員工
            self.assertEqual(names["daily-log"]["enabled"], "0")
            self.assertTrue(names["daily-log"]["shift"].startswith("停用中"))
            self.assertEqual(names["morning"]["result"], "做完")
            self.assertEqual(len(s["sessions"]), 1)
            self.assertEqual(s["sessions"][0]["name"], "小助（助理）")
            self.assertEqual(s["sessions"][0]["title"], '建立我的辦公室, "測試"')   # 逗號、引號照 csv 規則包好

    def test_summarize_stale(self):
        rows = [{"kind": "meta", "id": "generated_at", "value": "2026-11-05T10:00:00+08:00"},
                {"kind": "meta", "id": "interval_sec", "value": "60"}]
        ts = 1793844000  # 2026-11-05T10:00:00+08:00
        self.assertFalse(office_setup.summarize(rows, now=ts + 200)["stale"])
        self.assertTrue(office_setup.summarize(rows, now=ts + 300)["stale"])


class Extension(unittest.TestCase):
    def test_judge(self):
        j = office_setup.judge_extension
        self.assertFalse(j([])[0])
        self.assertFalse(j([{"version": "0.7.0", "read_only_hint": False, "enabled": True}])[0])
        self.assertTrue(j([{"version": "0.7.0", "read_only_hint": True, "enabled": True}])[0])
        self.assertTrue(j([{"version": "0.7.1", "read_only_hint": False, "enabled": None}])[0])
        self.assertTrue(j([{"version": "0.10.0", "read_only_hint": False, "enabled": True}])[0])
        self.assertFalse(j([{"version": "0.7.1", "read_only_hint": True, "enabled": False}])[0])

    def test_find_on_windows_layout(self):
        with tempfile.TemporaryDirectory() as t:
            base = os.path.join(t, "Roaming", "Claude")
            ex = os.path.join(base, "Claude Extensions", "local.mcpb.buddyos.buddyos-mcp")
            write(os.path.join(ex, "manifest.json"), json.dumps({"name": "buddyos-mcp", "version": "0.7.1", "display_name": "個人助理"}))
            write(os.path.join(ex, "server", "index.mjs"), "annotations:{readOnlyHint:true}")
            write(os.path.join(base, "Claude Extensions Settings", "local.mcpb.buddyos.buddyos-mcp.json"), json.dumps({"isEnabled": True}))
            roots = roll_call.extension_roots({}, is_win=True, env={"APPDATA": os.path.join(t, "Roaming"), "LOCALAPPDATA": os.path.join(t, "Local")})
            found = office_setup.find_extensions(roots)
            self.assertEqual(len(found), 1)
            self.assertEqual((found[0]["version"], found[0]["enabled"], found[0]["read_only_hint"]), ("0.7.1", True, True))

    def test_both_folder_names_by_manifest_name(self):
        """組織派發 ant.dir.ant.<hash>.buddyos-mcp、本機裝 local.mcpb.buddyos.buddyos-mcp 都認得；
        資料夾名有 buddyos-mcp 但 manifest name 不是的不算，資料夾名不像但 manifest name 對的要算。"""
        with tempfile.TemporaryDirectory() as t:
            root = os.path.join(t, "Claude Extensions")
            for n, name, v in (("ant.dir.ant.0x2b8c2fb.buddyos-mcp", "buddyos-mcp", "0.7.1"),
                               ("local.mcpb.buddyos.buddyos-mcp", "buddyos-mcp", "0.7.0"),
                               ("ant.dir.ant.0xabc.other", "buddyos-mcp", "0.7.2"),
                               ("fake.buddyos-mcp-helper", "something-else", "9.9.9")):
                write(os.path.join(root, n, "manifest.json"), json.dumps({"name": name, "version": v}))
            got = sorted(os.path.basename(x["dir"]) for x in office_setup.find_extensions([root]))
            self.assertEqual(got, ["ant.dir.ant.0x2b8c2fb.buddyos-mcp", "ant.dir.ant.0xabc.other", "local.mcpb.buddyos.buddyos-mcp"])

    def test_ext_accepts_agent_dir_and_reads_config(self):
        with tempfile.TemporaryDirectory() as t:
            d = make_agent(t)
            ext_root = os.path.join(t, "Somewhere", "Claude Extensions")
            write(os.path.join(ext_root, "ant.dir.ant.0x2b8c2fb.buddyos-mcp", "manifest.json"),
                  json.dumps({"name": "buddyos-mcp", "version": "0.7.1"}))
            write(os.path.join(d, "000_Agent", "office", "office_config.json"), json.dumps({"claude_extensions_dir": ext_root}))
            rc, out = quiet(office_setup.main, ["ext", "--agent-dir", d, "--platform", "windows"])
            self.assertEqual(rc, 0, out)
            self.assertIn("0.7.1", out)
            self.assertTrue(out.strip().endswith("結果：OK"))
            # 不給 --agent-dir 也照樣能跑（這台假的家裡沒有擴充 → 要處理，不是參數錯誤）
            rc, out = quiet(office_setup.main, ["ext", "--platform", "windows", "--max-depth", "1"])
            self.assertEqual(rc, 1)
            self.assertIn("找不到", out)


def claude_data(local, acct_org=("acct", "org"), tasks=None, ext_version="0.7.1"):
    """照 2026-11-05 Windows 11 實機回報的樣子：%LOCALAPPDATA%\\Claude-Data\\claude_pzs8sxrjxfjjc\\…"""
    app = os.path.join(local, "Claude-Data", "claude_pzs8sxrjxfjjc")
    p = os.path.join(app, "claude-code-sessions", *acct_org, "scheduled-tasks.json")
    write(p, json.dumps({"scheduledTasks": tasks or [{"id": "morning-abc", "cronExpression": "30 8 * * *", "enabled": True}]}))
    if ext_version:
        write(os.path.join(app, "Claude Extensions", "ant.dir.ant.0x2b8c2fb.buddyos-mcp", "manifest.json"),
              json.dumps({"name": "buddyos-mcp", "version": ext_version}))
    return app, p


class Locate(unittest.TestCase):
    def env(self, t):
        return {"APPDATA": os.path.join(t, "Roaming"), "LOCALAPPDATA": os.path.join(t, "Local")}

    def test_claude_data_layout(self):
        with tempfile.TemporaryDirectory() as t:
            env = self.env(t)
            app, p = claude_data(env["LOCALAPPDATA"])
            self.assertIn(app, roll_call.claude_app_dirs(is_win=True, env=env))
            loc = roll_call.locate_claude(search=False, is_win=True, env=env)
            self.assertEqual(loc["sessions_dir"], os.path.join(app, "claude-code-sessions"))
            self.assertEqual(loc["extensions_dir"], os.path.join(app, "Claude Extensions"))
            self.assertFalse(loc["searched"])
            # 設定檔沒寫時，點名程式的候選清單也找得到（不用搜）
            tasks, src, _ = roll_call.load_schedules({"claude_projects_dir": os.path.join(t, "p")},
                                                     roll_call.sessions_roots({}, is_win=True, env=env))
            self.assertEqual((src, sorted(tasks)), ("desktop", ["morning-abc"]))
            self.assertEqual(len(office_setup.find_extensions(roll_call.extension_roots({}, is_win=True, env=env))), 1)

    def test_multiple_picks_newest_with_sessions_and_lists_all(self):
        with tempfile.TemporaryDirectory() as t:
            env = self.env(t)
            app_new, p_new = claude_data(env["LOCALAPPDATA"])
            old_app = os.path.join(env["APPDATA"], "Claude")
            p_old = os.path.join(old_app, "claude-code-sessions", "a", "o", "scheduled-tasks.json")
            write(p_old, json.dumps({"scheduledTasks": []}))
            os.makedirs(os.path.join(env["LOCALAPPDATA"], "Packages", "Claude_x", "LocalCache", "Roaming", "Claude", "logs"))
            now = time.time()
            os.utime(p_old, (now - 86400, now - 86400))
            os.utime(p_new, (now, now))
            loc = roll_call.locate_claude(search=False, is_win=True, env=env)
            self.assertEqual(loc["sessions_dir"], os.path.join(app_new, "claude-code-sessions"))
            self.assertEqual(len(loc["candidates"]), 3)            # 全部候選都列出來（含沒有排程清單的商店版）
            # 舊的那份比較新時，改選它
            os.utime(p_old, (now + 60, now + 60))
            loc = roll_call.locate_claude(search=False, is_win=True, env=env)
            self.assertEqual(loc["sessions_dir"], os.path.join(old_app, "claude-code-sessions"))
            s = office_setup.locate_summary(loc)
            self.assertEqual(len(s["candidates"]), 3)

    def test_search_finds_unusual_place_when_candidates_empty(self):
        with tempfile.TemporaryDirectory() as t:
            env = self.env(t)
            app = os.path.join(env["LOCALAPPDATA"], "Vendor", "ClaudeNew")
            write(os.path.join(app, "claude-code-sessions", "a", "o", "scheduled-tasks.json"), json.dumps({"scheduledTasks": []}))
            self.assertEqual(roll_call.locate_claude(search=False, is_win=True, env=env)["sessions_dir"], "")
            loc = roll_call.locate_claude(search=True, is_win=True, env=env)
            self.assertTrue(loc["searched"])
            self.assertEqual(loc["sessions_dir"], os.path.join(app, "claude-code-sessions"))

    def test_search_limits(self):
        with tempfile.TemporaryDirectory() as t:
            deep = os.path.join(t, "a", "b", "c", "d", "e", "Claude")
            os.makedirs(os.path.join(deep, "claude-code-sessions"))
            # 深度上限：第 6 層的找不到、放寬才找到
            found, cut = roll_call.search_app_dirs([t], max_depth=4)
            self.assertEqual((found, cut), ([], False))
            found, cut = roll_call.search_app_dirs([t], max_depth=6)
            self.assertEqual(found, [deep])
            # 時間上限：假時鐘一下就超過 → 停下來、標 truncated
            ticks = iter(range(0, 1000, 10))
            found, cut = roll_call.search_app_dirs([t], max_depth=6, time_limit=15, clock=lambda: next(ticks))
            self.assertTrue(cut)
            self.assertEqual(found, [])
            # 資料夾數上限
            found, cut = roll_call.search_app_dirs([t], max_depth=6, max_dirs=3)
            self.assertTrue(cut)
            # 大資料夾（Temp、node_modules…）不進去
            os.makedirs(os.path.join(t, "Temp", "Claude", "claude-code-sessions"))
            found, _ = roll_call.search_app_dirs([t], max_depth=6)
            self.assertNotIn(os.path.join(t, "Temp", "Claude"), found)

    def test_search_is_fast_on_wide_tree(self):
        with tempfile.TemporaryDirectory() as t:
            for i in range(300):
                os.makedirs(os.path.join(t, f"d{i}", "x", "y"))
            t0 = time.monotonic()
            found, cut = roll_call.search_app_dirs([t], max_depth=4, time_limit=5)
            self.assertLess(time.monotonic() - t0, 5.5)
            self.assertEqual(found, [])

    def test_mac_candidates_and_search_bases(self):
        with tempfile.TemporaryDirectory() as h:
            sup = os.path.join(h, "Library", "Application Support")
            os.makedirs(os.path.join(sup, "Claude"))
            os.makedirs(os.path.join(sup, "Claude-3p", "claude-code-sessions"))
            os.makedirs(os.path.join(sup, "Other"))
            with mock.patch.object(roll_call, "HOME", h):
                dirs = roll_call.claude_app_dirs(is_win=False, platform="darwin")
                bases = roll_call.search_bases(is_win=False, platform="darwin")
            self.assertEqual(dirs, [os.path.join(sup, "Claude"), os.path.join(sup, "Claude-3p")])
            self.assertEqual(sorted(bases), [os.path.join(sup, "Claude"), os.path.join(sup, "Claude-3p")])


class LocateConfig(unittest.TestCase):
    """建立／重跑時把位置寫進設定檔；設定檔已有有效值就保留（使用者或維護者手動改過的不蓋掉）。"""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        t = self.t.name
        self.local = os.environ["LOCALAPPDATA"]
        self.app, _ = claude_data(self.local)
        self.d = make_agent(t)
        self.cfgp = os.path.join(self.d, "000_Agent", "office", "office_config.json")

    def tearDown(self):
        import shutil
        shutil.rmtree(os.path.join(self.local, "Claude-Data"), ignore_errors=True)
        self.t.cleanup()

    def cfg(self):
        with open(self.cfgp, encoding="utf-8") as f:
            return json.load(f)

    def test_install_writes_found_dirs(self):
        rc, out = quiet(office_setup.main, ["install", "--agent-dir", self.d, "--platform", "windows"])
        self.assertEqual(rc, 0, out)
        c = self.cfg()
        self.assertEqual(c["claude_sessions_dir"], os.path.join(self.app, "claude-code-sessions"))
        self.assertEqual(c["claude_extensions_dir"], os.path.join(self.app, "Claude Extensions"))
        rc, out = quiet(office_setup.main, ["ext", "--agent-dir", self.d, "--platform", "windows"])
        self.assertEqual(rc, 0, out)

    def test_rerun_keeps_valid_manual_value(self):
        manual = os.path.join(self.t.name, "手動指定", "claude-code-sessions")
        os.makedirs(manual)
        write(self.cfgp, json.dumps({"claude_sessions_dir": manual, "company_in": "09:00"}, ensure_ascii=False))
        for cmd in ("install", "locate"):
            rc, out = quiet(office_setup.main, [cmd, "--agent-dir", self.d, "--platform", "windows"])
            self.assertEqual(rc, 0, out)
            c = self.cfg()
            self.assertEqual(c["claude_sessions_dir"], manual, cmd)
            self.assertEqual(c["company_in"], "09:00")
            self.assertEqual(c["claude_extensions_dir"], os.path.join(self.app, "Claude Extensions"))

    def test_rerun_replaces_invalid_value(self):
        write(self.cfgp, json.dumps({"claude_sessions_dir": os.path.join(self.t.name, "不存在")}, ensure_ascii=False))
        rc, out = quiet(office_setup.main, ["install", "--agent-dir", self.d, "--platform", "windows"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.cfg()["claude_sessions_dir"], os.path.join(self.app, "claude-code-sessions"))
        self.assertIn("不存在", out)

    def test_locate_needs_config_first(self):
        rc, out = quiet(office_setup.main, ["locate", "--agent-dir", self.d, "--platform", "windows"])
        self.assertEqual(rc, 1)
        self.assertIn("先跑 install", out)

    def test_detect_reports_candidates(self):
        rc, out = quiet(office_setup.main, ["detect", "--agent-dir", self.d, "--platform", "windows"])
        self.assertEqual(rc, 0, out)
        info = json.loads(out[: out.rindex("}") + 1])
        self.assertEqual(info["schedule_source"], "desktop")
        self.assertEqual(info["claude_dirs"]["sessions_dir"], os.path.join(self.app, "claude-code-sessions"))
        self.assertFalse(os.path.exists(self.cfgp))      # detect 只讀，不寫設定檔

    def test_detect_infers_code_from_schedule_names(self):
        """R3：資料夾名算出 my-agent-2 以外的代號、實際排程是 xx-my-agent-2 → detect 照排程名推。"""
        import shutil
        shutil.rmtree(os.path.join(self.local, "Claude-Data"), ignore_errors=True)
        d = make_agent(self.t.name, name="my-agent")
        claude_data(self.local, tasks=[{"id": i, "cronExpression": "0 * * * *", "enabled": True}
                                       for i in ("morning-my-agent-2", "daily-log-my-agent-2", "incoming-my-agent-2", "other-task")])
        rc, out = quiet(office_setup.main, ["detect", "--agent-dir", d, "--platform", "windows"])
        self.assertEqual(rc, 0, out)
        info = json.loads(out[: out.rindex("}") + 1])
        self.assertEqual(info["code"], "my-agent-2")
        self.assertEqual(info["code_source"], "排程名")
        self.assertEqual(info["code_from_folder"], "my-agent")
        self.assertEqual(len(info["my_schedules"]), 3)
        self.assertIn("--code my-agent-2", out)
        self.assertIn("也可能是別的助理", out)
        self.assertNotIn("沒有名字結尾是", out)

    def test_detect_two_agents_does_not_guess(self):
        """R3 審查：一台兩個助理的排程都在 → 不推代號，提示用 --code 指定。"""
        import shutil
        shutil.rmtree(os.path.join(self.local, "Claude-Data"), ignore_errors=True)
        d = make_agent(self.t.name, name="my-agent")
        claude_data(self.local, tasks=[{"id": i, "cronExpression": "0 * * * *", "enabled": True}
                                       for i in ("morning-my-agent-2", "daily-log-my-agent-2", "morning-boss-agent")])
        rc, out = quiet(office_setup.main, ["detect", "--agent-dir", d, "--platform", "windows"])
        self.assertEqual(rc, 0, out)
        info = json.loads(out[: out.rindex("}") + 1])
        self.assertEqual(info["code"], "my-agent")
        self.assertEqual(info["code_source"], "資料夾名")
        self.assertIn("好幾個代號（boss-agent、my-agent-2）", out)

    def test_detect_accepts_code(self):
        rc, out = quiet(office_setup.main, ["detect", "--agent-dir", self.d, "--platform", "windows", "--code", "abc"])
        self.assertEqual(rc, 0, out)
        info = json.loads(out[: out.rindex("}") + 1])
        self.assertEqual(info["code"], "abc")
        self.assertEqual(info["code_source"], "--code")
        self.assertEqual(info["my_schedules"], ["morning-abc"])

    def test_infer_code(self):
        f = office_setup.infer_code
        self.assertEqual(f(["morning-x", "daily-log-x", "weekly-tidy-x", "other"]), "x")
        self.assertIsNone(f(["morning-x", "daily-log-x", "morning-y"]))   # 兩個代號＝可能好幾個助理，不猜
        self.assertIsNone(f(["morning-x", "morning-y"]))
        self.assertIsNone(f(["foo-bar"]))
        self.assertEqual(f(["daily-log-a-b"]), "a-b")              # daily-log 不會被當成 daily + log-a-b

    def test_roll_call_uses_config_dir(self):
        cfg = {"claude_sessions_dir": os.path.join(self.app, "claude-code-sessions")}
        self.assertEqual(roll_call.sessions_roots(cfg), [cfg["claude_sessions_dir"]])
        bad = {"claude_sessions_dir": os.path.join(self.t.name, "沒有")}
        roots = roll_call.sessions_roots(bad, is_win=True)
        self.assertEqual(roots[0], bad["claude_sessions_dir"])          # 寫錯的還是列出來（說明裡看得到找過）
        self.assertIn(os.path.join(self.app, "claude-code-sessions"), roots)   # 但會退回候選清單

    def test_min_version_matches_manifest(self):
        root = os.path.dirname(os.path.dirname(PLUGIN))
        with open(os.path.join(root, "mcp", "buddyos-mcp", "manifest.json"), encoding="utf-8") as f:
            v = json.load(f)["version"]
        self.assertGreaterEqual(office_setup.ver_tuple(v), office_setup.ver_tuple(office_setup.MIN_EXT))


class Page(unittest.TestCase):
    def test_render(self):
        cfg = {"assistant_name": "小助", "csv_path": "000_Agent\\office\\office.csv"}
        html, title, csv_path, url, qr = make_page.render(cfg, url="https://claude.ai/artifact/abc#x")
        self.assertEqual(title, "小助辦公室")
        self.assertEqual(csv_path, "000_Agent/office/office.csv")
        self.assertIn('var CSV_PATH="000_Agent/office/office.csv"', html)
        self.assertIn("https://claude.ai/artifact/abc#checkin", html)
        self.assertNotRegex(html, r"\{\{(PAGE_TITLE|CSV_PATH|PAGE_URL)\}\}")
        self.assertIn('HOST="host:BuddyOS_____",READ_TOOL="read_note"', html)


class Pets(unittest.TestCase):
    """範本的寵物：PETS 區塊、開頭可改的 5 隻寵物名單、勾選工具列、掛點、記在 office* 開頭的 localStorage。"""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(SKILL, "assets", "office_template.html"), encoding="utf-8") as f:
            cls.html = f.read()

    def test_block_and_hooks(self):
        h = self.html
        a, b = h.find("/* ===== PETS 寵物 開始 ====="), h.find("/* ===== PETS 寵物 結束 ===== */")
        self.assertTrue(0 <= a < b, "缺 PETS 區塊")
        body = h[a:b]
        for fn in ("function updatePets(", "function drawPets(", "function petHit(", "function showPet(",
                   "function petMopStep(", "function buildPetTools(", "function petRandom(", "initPets();"):
            self.assertIn(fn, body, fn)
        for hook in ("if(!petMopStep(a,st,dt))updateActor(a,st,dt,rep);", "updatePets(dt);", "drawPets(acc);",
                     "selectPet(ph.id);return;", 'showPet(selected.slice(4));return;',
                     'selected.indexOf("pet:")!==0', 'id="petTools"', ".pettools{"):
            self.assertIn(hook, h[:a] + h[b:], hook)

    def test_pets_constant_at_top(self):
        h = self.html
        top = h.find("var PETS=[")
        self.assertGreater(top, h.find("<script>"))
        self.assertLess(top, h.find("/* ===== PETS 寵物 開始 ====="), "寵物名單要在範本開頭，方便使用者改")
        self.assertEqual(h.count("var PETS=["), 1)
        lst = h[top:h.index("];", top)]
        ids = re.findall(r'\{id:"(\w+)",kind:"(dog|cat)",name:"([^"]+)"', lst)
        self.assertEqual([(i, k) for i, k, _ in ids],
                         [("hero", "dog"), ("didi", "dog"), ("orange", "cat"), ("kuro", "cat"), ("calico", "cat")])
        self.assertEqual([n for _, _, n in ids], ["Hero", "迪迪", "橘子", "黑豆", "花花"])
        self.assertEqual(len(re.findall(r'fur:"#[0-9A-Fa-f]{6}"', lst)), 5)
        self.assertIn("預設寵物，可改", h[:top])

    def test_toolbar_and_storage(self):
        h = self.html
        for k in ('c.type="checkbox"', 'rb.textContent="隨機"', 'aria-label="寵物"'):
            self.assertIn(k, h, k)
        self.assertIn('PET_KEY="officePets"', h)
        keys = set(re.findall(r'localStorage\.(?:get|set)Item\("([^"]+)"', h)) | set(re.findall(r'PET_KEY="([^"]+)"', h))
        self.assertTrue(keys and all(k.startswith("office") for k in keys), keys)


class NoPersonalData(unittest.TestCase):
    """程式和範本不能有某個人的路徑、名字、試算表 ID。"""
    BAD = [r"/Users/[a-z]", r"[A-Z]:\\\\Users\\\\[a-z]",
           r"1[A-Za-z0-9_-]{43}", "docs.google.com/spreadsheets", "SWifYFfFKaoLWKPTWe2dBM", "WhcHk474Sjn7efY5y4bfrW"]

    def test_scripts_and_assets_clean(self):
        hits = []
        for sub in ("scripts", "assets"):
            for dp, _, fns in os.walk(os.path.join(SKILL, sub)):
                if "__pycache__" in dp:
                    continue
                for fn in fns:
                    p = os.path.join(dp, fn)
                    with open(p, encoding="utf-8", errors="replace") as f:
                        text = f.read()
                    for pat in self.BAD:
                        for m in re.finditer(pat, text):
                            hits.append(f"{os.path.relpath(p, SKILL)}: {pat} → {m.group(0)}")
        self.assertEqual(hits, [])


class SkillDoc(unittest.TestCase):
    def test_skill_md_mentions_key_points(self):
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as f:
            s = f.read()
        for k in ("建立我的辦公室", "打開辦公室", "辦公室壞了", "資料夾位置已在一台 Windows 11 實機確認（11/5 使用者回報），其他步驟待驗", "host:BuddyOS_____", "read_note",
                  "schtasks", "launchd", office_setup.MIN_EXT, "winget", "py -3", "%USERPROFILE%\\.claude\\projects",
                  "%APPDATA%\\Claude\\claude-code-sessions", "checkins/{self}",
                  "%LOCALAPPDATA%\\Claude-Data\\claude_", "claude_sessions_dir", "claude_extensions_dir", "locate",
                  "搜尋並記下 Claude 資料夾位置", "ant.dir.ant.", "local.mcpb.buddyos.buddyos-mcp"):
            self.assertIn(k, s, k)


class PackSettings(unittest.TestCase):
    """組織設定：排程名、Windows 資料夾、擴充名、工具代號、時區、班表都照 plugin 的 pack/pack.json。
    值照 pack 寫（改了已裝的辦公室會變兩份、頁面讀不到擴充）。"""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(PLUGIN, "pack", "pack.json"), encoding="utf-8") as f:
            cls.pack = json.load(f)

    def test_external_values(self):
        p = self.pack
        if p.get("pack") != "external":
            self.skipTest("pack 不是 external")
        self.assertEqual(office_setup.MAC_LABEL, "local.buddyos.office.{code}")
        self.assertEqual(office_setup.WIN_TASK, "\\buddyos\\office-{code}")
        self.assertEqual(office_setup.pack_timezone(), "")

    def test_labels_follow_pack(self):
        p = self.pack
        self.assertEqual(office_setup.MAC_LABEL, p["office_job_label"] + ".{code}")
        self.assertEqual(office_setup.WIN_TASK, p["office_win_folder"] + "office-{code}")
        fake = {"office_job_label": "x.y.office", "office_win_folder": "\\Z\\", "mcp_display_name": "某助理"}
        self.assertEqual(office_setup.mac_label_tmpl(fake), "x.y.office.{code}")
        self.assertEqual(office_setup.win_task_tmpl(fake), "\\Z\\office-{code}")
        with self.assertRaises(SystemExit):
            office_setup.mac_label_tmpl({})       # 沒寫就停，不猜名字

    def test_plist_xml_and_ext_message_use_pack(self):
        brand = self.pack["brand_name"]
        x = office_setup.mac_plist("a.b.c", "/usr/bin/python3", "/s/roll_call.py", "/st")
        self.assertIn(f"<!-- {brand}的辦公室：", x)
        w = office_setup.win_task_xml("u", "C:\\p\\pythonw.exe", "C:\\s\\roll_call.py", "C:\\s")
        self.assertIn(f"<Description>{brand}的辦公室：", w)
        ok, msg = office_setup.judge_extension([])
        self.assertFalse(ok)
        self.assertIn("「" + self.pack["mcp_display_name"] + "」桌面擴充", msg)

    def test_config_timezone_and_hours(self):
        cfg = office_setup.office_config("/tmp/a", {"code": "a", "assistant_name": "小安", "owner_name": "主人"}, False)
        self.assertEqual(cfg["timezone"], self.pack["timezone"])
        self.assertEqual((cfg["company_in"], cfg["company_out"]), (self.pack["work_hours"]["start"], self.pack["work_hours"]["end"]))
        kept = office_setup.office_config("/tmp/a", {"code": "a", "assistant_name": "小安", "owner_name": "主人"}, False,
                                          {"timezone": "Europe/London", "company_in": "09:00"})
        self.assertEqual((kept["timezone"], kept["company_in"]), ("Europe/London", "09:00"))

    def test_page_uses_pack(self):
        cfg = {"assistant_name": "小安", "csv_path": "000_Agent/office/office.csv"}
        html = make_page.render(cfg)[0]
        self.assertIn('HOST="%s",READ_TOOL="read_note"' % self.pack["mcp_tool_host"], html)
        self.assertIn("找不到本機的「%s」擴充" % self.pack["mcp_display_name"], html)
        self.assertNotIn("{{TZ_", html)
        self.assertNotIn("{{MCP_", html)
        tw = make_page.render(dict(cfg, timezone="Asia/Taipei"))[0]
        self.assertIn("TP=8*3600e3", tw)
        self.assertIn('slice(0,19)+"+08:00";}', tw)
        self.assertIn(">台北時間<", tw)
        local = make_page.render(dict(cfg, timezone=""))[0]
        self.assertIn("TP=-new Date().getTimezoneOffset()*60e3", local)
        self.assertIn(">本機時間<", local)
        self.assertNotIn("+08:00", local)
        self.assertNotIn("台北時間", local)

    def test_roll_call_timezone(self):
        ts = 1793844000  # 2026-11-05T10:00:00+08:00
        try:
            roll_call.set_timezone("Asia/Taipei")
            self.assertEqual(roll_call.tp_iso(ts), "2026-11-05T10:00:00+08:00")
            roll_call.set_timezone("")
            got = roll_call.tp_iso(ts)
            from datetime import datetime
            self.assertEqual(got, datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds"))
            roll_call.set_timezone("Not/AZone")
            self.assertEqual(roll_call.tp_iso(ts), got)          # 不認得的時區 → 電腦的時區
            try:
                from zoneinfo import ZoneInfo
                ZoneInfo("America/New_York")
                roll_call.set_timezone("America/New_York")
                self.assertEqual(roll_call.tp_iso(ts), "2026-11-04T21:00:00-05:00")
            except Exception:
                pass
        finally:
            roll_call.set_timezone("Asia/Taipei")


if __name__ == "__main__":
    unittest.main()
