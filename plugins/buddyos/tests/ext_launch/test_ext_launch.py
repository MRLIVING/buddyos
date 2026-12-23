# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""終端機借用 Claude App 助理擴充的啟動檔（scripts/ext-launch.mjs）和 plugin 的 .mcp.json。

都在暫存資料夾跑：假的 Claude App 資料夾用 BUDDYOS_EXT_LAUNCH_APP_DIR（啟動檔留給測試用的換位置），不碰這台真的 App。
跑法（repo 根目錄）：python3 plugins/buddyos/tests/ext_launch/test_ext_launch.py -v
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
LAUNCH = PLUGIN / "scripts" / "ext-launch.mjs"
NODE = shutil.which("node")


def node_eval(code, env=None, timeout=30):
    """用 node 跑一段 ESM（先 import 啟動檔成 L），回 stdout 的 JSON。"""
    src = f"const L = await import({json.dumps(LAUNCH.as_uri())});\n{code}\n"
    r = subprocess.run([NODE, "--input-type=module", "-e", src], capture_output=True, text=True, timeout=timeout,
                       env={**os.environ, **(env or {})})
    if r.returncode != 0:
        raise AssertionError(f"node 失敗：{r.stderr[-800:]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def write_ext(app, ext_id, version="0.9.30", name="buddyos-mcp", entry="server/index.mjs", body="", env=None):
    d = app / "Claude Extensions" / ext_id
    (d / "server").mkdir(parents=True, exist_ok=True)
    m = {"manifest_version": "0.3", "name": name, "version": version,
         "server": {"type": "node", "entry_point": entry,
                    "mcp_config": {"command": "node", "args": ["${__dirname}/" + entry],
                                   "env": env if env is not None else {"ASSISTANT_DIR": "${user_config.assistant_dir}", "BUDDYOS_TIMEZONE": "Asia/Taipei"}}}}
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    if entry and not entry.startswith("/") and ".." not in entry:
        (d / entry).write_text(body or "export {};\n", encoding="utf-8")
    return d


def record(app, *ids):
    (app / "extensions-installations.json").write_text(json.dumps({"extensions": {i: {"id": i, "source": "registry"} for i in ids}}), encoding="utf-8")


def settings(app, ext_id, enabled):
    d = app / "Claude Extensions Settings"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{ext_id}.json").write_text(json.dumps({"isEnabled": enabled, "userConfig": {}}), encoding="utf-8")


@unittest.skipUnless(NODE, "這台沒有 node")
class ExtLaunchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="buddyos-ext-launch-"))
        self.app = self.tmp / "Claude"
        self.app.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def plan(self, entry="cli", node="v22.0.0", platform="darwin", extra=None):
        env = {"CLAUDE_CODE_ENTRYPOINT": entry, "BUDDYOS_EXT_LAUNCH_APP_DIR": str(self.app), **(extra or {})}
        if entry is None:
            env.pop("CLAUDE_CODE_ENTRYPOINT")
        return node_eval(f"console.log(JSON.stringify(L.plan({{ env: {json.dumps(env)}, platform: {json.dumps(platform)}, home: {json.dumps(str(self.tmp))}, nodeVersion: {json.dumps(node)} }})));")

    # ---------- 在哪裡才開 ----------
    def test_where_only_cli_and_sdk_cli(self):
        got = node_eval("console.log(JSON.stringify(['cli','sdk-cli','claude-desktop','','CLI','local-agent','claude-vscode',undefined].map(L.whereMode)));")
        self.assertEqual(got, ["open", "open", "none", "none", "none", "none", "none", "none"])

    def test_not_cli_means_no_tools_even_with_extension(self):
        write_ext(self.app, "a.buddyos-mcp", "0.9.40")
        for entry in ["claude-desktop", None, "local-agent"]:
            self.assertEqual(self.plan(entry=entry), {"mode": "none"}, entry)

    # ---------- 版本 ----------
    def test_versions(self):
        got = node_eval("""console.log(JSON.stringify({
          big: L.cmpVersion(L.parseVersion('0.9.100'), L.parseVersion('0.9.99')),
          tail: L.parseVersion('0.9.30-beta.1'), bad: ['', '1.2', 'x', null, '0.9'].map(L.parseVersion),
          ok: ['0.9.29','0.9.30','0.10.0','1.0.0','0.9.29-x','abc',''].map(L.newEnough),
          min: L.MIN_EXCLUSIVE }));""")
        self.assertEqual(got["big"], 1)
        self.assertEqual(got["tail"], [0, 9, 30])
        self.assertEqual(got["bad"], [None] * 5)
        self.assertEqual(got["ok"], [False, True, True, True, False, False, False])
        self.assertEqual(got["min"], "0.9.29")

    def test_node_too_old(self):
        write_ext(self.app, "a.buddyos-mcp", "0.9.40")
        for v in ["v16.20.0", "v17.9.1", "", "garbage"]:
            p = self.plan(node=v)
            self.assertEqual((p["mode"], p["reason"]), ("help", "node_old"), v)
            self.assertIn("18 以上", p["text"])

    def test_platforms(self):
        self.assertEqual(self.plan(platform="linux", extra={"BUDDYOS_EXT_LAUNCH_APP_DIR": ""})["reason"], "unsupported")
        got = node_eval("console.log(JSON.stringify([L.appDirFor('win32', {APPDATA: 'C:\\\\Users\\\\u\\\\AppData\\\\Roaming'}, 'H'), L.appDirFor('win32', {}, 'H'), L.appDirFor('darwin', {}, '/Users/u'), L.appDirFor('darwin', {BUDDYOS_EXT_LAUNCH_APP_DIR: 'relative'}, '/Users/u')]));")
        self.assertTrue(got[0].endswith("Claude"))
        self.assertEqual(got[1], os.path.join("H", "AppData", "Roaming", "Claude"))  # 沒有 APPDATA：照 inspect.sh 退回家目錄
        self.assertEqual(got[2], "/Users/u/Library/Application Support/Claude")
        self.assertEqual(got[3], "/Users/u/Library/Application Support/Claude")

    def test_windows_dirs(self):
        """#142 第 1 輪 P2-4：Windows 照 inspect.sh 的位置找：Roaming、Store 版 Packages、Claude-Data\\claude_*、Claude-Data 本身"""
        local = self.tmp / "Local"
        for d in ["Packages/Claude_pzs8sxrjxfjjc", "Packages/AnthropicPBC.Claude_x", "Packages/Microsoft.Other", "Claude-Data/claude_abc", "Claude-Data/other"]:
            (local / d).mkdir(parents=True)
        got = node_eval("console.log(JSON.stringify(L.appDirsFor('win32', " + json.dumps({"APPDATA": str(self.tmp / "Roaming"), "LOCALAPPDATA": str(local)}) + ", 'H')));")
        self.assertEqual(got, [
            str(self.tmp / "Roaming" / "Claude"),
            str(local / "Packages" / "AnthropicPBC.Claude_x" / "LocalCache" / "Roaming" / "Claude"),
            str(local / "Packages" / "Claude_pzs8sxrjxfjjc" / "LocalCache" / "Roaming" / "Claude"),
            str(local / "Claude-Data" / "claude_abc"),
            str(local / "Claude-Data"),
        ])

    def test_find_across_dirs(self):
        """幾個 App 資料夾：啟用的取最大版；只有停用的 → disabled；都沒有 → missing"""
        a, b, c = self.tmp / "A", self.tmp / "B", self.tmp / "C"
        for d in (a, b, c):
            d.mkdir()
        write_ext(a, "ant.dir.a", version="0.9.30")
        write_ext(b, "ant.dir.b", version="0.9.100")
        write_ext(c, "ant.dir.c", version="0.9.200")
        settings(c, "ant.dir.c", False)
        f = lambda dirs: node_eval("console.log(JSON.stringify(L.findAcross(" + json.dumps([str(x) for x in dirs]) + ")));")
        got = f([a, b, c])
        self.assertEqual((got["kind"], got["ext"]["version"]), ("ok", "0.9.100"))
        self.assertEqual(f([c])["kind"], "disabled")
        self.assertEqual(f([self.tmp / "none"])["kind"], "missing")
        self.assertEqual(f([self.tmp / "none", c])["kind"], "disabled")

    # ---------- 找擴充 ----------
    def test_missing(self):
        p = self.plan()
        self.assertEqual(p["reason"], "missing")
        write_ext(self.app, "other.ext", "9.9.9", name="something-else")
        self.assertEqual(self.plan()["reason"], "missing")

    def test_scan_picks_highest_version(self):
        write_ext(self.app, "a.buddyos-mcp", "0.9.99")
        write_ext(self.app, "b.buddyos-mcp", "0.9.100")
        write_ext(self.app, "c.buddyos-mcp", "bad")
        p = self.plan()
        self.assertEqual(p["mode"], "run")
        self.assertEqual((p["ext"]["id"], p["via"]), ("b.buddyos-mcp", "scan"))

    def test_install_record_wins_over_scan(self):
        write_ext(self.app, "rec.buddyos-mcp", "0.9.31")
        write_ext(self.app, "fake.buddyos-mcp", "0.9.999")
        record(self.app, "rec.buddyos-mcp", "../evil")
        p = self.plan()
        self.assertEqual((p["ext"]["id"], p["via"]), ("rec.buddyos-mcp", "record"))

    def test_record_without_match_falls_back_to_scan(self):
        write_ext(self.app, "x.buddyos-mcp", "0.9.31")
        record(self.app, "gone.id")
        p = self.plan()
        self.assertEqual((p["ext"]["id"], p["via"]), ("x.buddyos-mcp", "scan"))

    def test_disabled_in_app(self):
        write_ext(self.app, "a.buddyos-mcp", "0.9.40")
        settings(self.app, "a.buddyos-mcp", False)
        p = self.plan()
        self.assertEqual(p["reason"], "disabled")
        self.assertIn("打開", p["text"])
        write_ext(self.app, "b.buddyos-mcp", "0.9.31")
        settings(self.app, "b.buddyos-mcp", True)
        self.assertEqual(self.plan()["ext"]["id"], "b.buddyos-mcp")

    def test_settings_unreadable_counts_as_enabled(self):
        write_ext(self.app, "a.buddyos-mcp", "0.9.40")
        d = self.app / "Claude Extensions Settings"
        d.mkdir()
        (d / "a.buddyos-mcp.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(self.plan()["mode"], "run")

    def test_too_old(self):
        write_ext(self.app, "a.buddyos-mcp", "0.9.29")
        p = self.plan()
        self.assertEqual(p["reason"], "too_old")
        self.assertIn("0.9.29", p["text"])
        (self.app / "Claude Extensions" / "a.buddyos-mcp" / "manifest.json").write_text(json.dumps({"name": "buddyos-mcp"}), encoding="utf-8")
        self.assertEqual(self.plan()["reason"], "too_old")

    def test_links_and_bad_entry(self):
        real = write_ext(self.tmp / "elsewhere", "r.buddyos-mcp", "0.9.50")
        (self.app / "Claude Extensions").mkdir(parents=True)
        os.symlink(real, self.app / "Claude Extensions" / "link.buddyos-mcp")
        self.assertEqual(self.plan()["reason"], "missing", "擴充資料夾是連結 → 不算")
        for entry in ["../outside.mjs", "/abs/index.mjs", "server/nope.mjs", ""]:
            d = write_ext(self.app, "e.buddyos-mcp", "0.9.50", entry=entry)
            if entry == "server/nope.mjs":
                (d / entry).unlink()
            self.assertEqual(self.plan()["reason"], "bad_files", entry)
            shutil.rmtree(d)
        d = write_ext(self.app, "s.buddyos-mcp", "0.9.50")
        (d / "server" / "index.mjs").unlink()
        os.symlink(self.tmp / "x.mjs", d / "server" / "index.mjs")
        (self.tmp / "x.mjs").write_text("export {};", encoding="utf-8")
        self.assertEqual(self.plan()["reason"], "bad_files", "入口檔是連結 → 不開")

    # ---------- 環境變數 ----------
    def test_env_for_run(self):
        write_ext(self.app, "a.buddyos-mcp", "0.9.40", env={"ASSISTANT_DIR": "${user_config.assistant_dir}", "BUDDYOS_TIMEZONE": "Asia/Taipei", "X_DIR": "${__dirname}/data", "KEEP": "manifest"})
        p = self.plan(extra={"KEEP": "mine", "BUDDYOS_CHAT_DISABLED": "0"})
        env = p["env"]
        self.assertEqual(env["BUDDYOS_CHAT_DISABLED"], "1", "一定帶不跑常駐工作的旗標")
        self.assertEqual(env["BUDDYOS_TIMEZONE"], "Asia/Taipei")
        self.assertNotIn("ASSISTANT_DIR", env, "${user_config.*} 不補（走 plugin 的 userConfig）")
        self.assertNotIn("KEEP", env, "已經設的不蓋")
        self.assertTrue(env["X_DIR"].endswith("a.buddyos-mcp/data"))

    # ---------- 真的開起來（stdio） ----------
    def run_proc(self, msgs, entry="cli", extra=None):
        env = {**os.environ, "BUDDYOS_EXT_LAUNCH_APP_DIR": str(self.app), **(extra or {})}
        if entry is None:
            env.pop("CLAUDE_CODE_ENTRYPOINT", None)
        else:
            env["CLAUDE_CODE_ENTRYPOINT"] = entry
        inp = "".join(json.dumps(m) + "\n" for m in msgs)
        r = subprocess.run([NODE, str(LAUNCH)], input=inp, capture_output=True, text=True, timeout=30, env=env)
        return [json.loads(x) for x in r.stdout.splitlines() if x.strip()], r

    HANDSHAKE = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "extension_help", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "ping"},
    ]

    def test_stdio_help_mode(self):
        out, _ = self.run_proc(self.HANDSHAKE)
        self.assertEqual([o["id"] for o in out], [1, 2, 3, 4], "通知不回、其他照順序回")
        self.assertEqual(out[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([t["name"] for t in out[1]["result"]["tools"]], ["extension_help"])
        text = out[2]["result"]["content"][0]["text"]
        self.assertIn("還沒裝助理擴充", text)
        self.assertNotRegex(text, r"BUDDYOS_|entry_point|manifest|extension_help")
        self.assertEqual(out[3]["result"], {})

    def test_stdio_in_app_no_tools(self):
        write_ext(self.app, "a.buddyos-mcp", "0.9.40")
        for entry in ["claude-desktop", None]:
            out, _ = self.run_proc(self.HANDSHAKE, entry=entry)
            self.assertEqual(out[1]["result"]["tools"], [], entry)
            self.assertIn("error", out[2])

    def test_stdio_run_imports_extension_with_flag(self):
        out_file = self.tmp / "seen.json"
        body = (
            "import fs from 'node:fs';\n"
            "fs.writeFileSync(process.env.TEST_OUT, JSON.stringify({ chat: process.env.BUDDYOS_CHAT_DISABLED, tz: process.env.BUDDYOS_TIMEZONE, dir: process.env.ASSISTANT_DIR, url: import.meta.url }));\n"
        )
        d = write_ext(self.app, "a.buddyos-mcp", "0.9.40", body=body)
        _, r = self.run_proc([], extra={"TEST_OUT": str(out_file), "ASSISTANT_DIR": ""})
        seen = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(seen["chat"], "1")
        self.assertEqual(seen["tz"], "Asia/Taipei")
        self.assertEqual(seen["dir"], "", "沒填就是空字串（擴充自己讀地址卡）")
        self.assertTrue(seen["url"].endswith("/a.buddyos-mcp/server/index.mjs"), "跑的是 App 裝好那份，不是複製的")

    def test_stdio_import_failure_falls_back_to_help(self):
        write_ext(self.app, "a.buddyos-mcp", "0.9.40", body="throw new Error('boom');\n")
        out, r = self.run_proc(self.HANDSHAKE[:4])
        self.assertEqual([t["name"] for t in out[1]["result"]["tools"]], ["extension_help"])
        self.assertIn("出錯", out[2]["result"]["content"][0]["text"])

    # ---------- 檔案本身 ----------
    def test_mcp_json_and_plugin_config(self):
        cfg = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
        srv = cfg["mcpServers"]["buddyos-mcp"]
        self.assertEqual(srv["command"], "node")
        self.assertEqual(srv["args"], ["${CLAUDE_PLUGIN_ROOT}/scripts/ext-launch.mjs"])
        self.assertEqual(srv["env"], {"ASSISTANT_DIR": "${user_config.assistant_dir}", "BUDDYOS_CHAT_DISABLED": "1"})
        plugin = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertIn("assistant_dir", plugin["userConfig"])

    def test_launcher_parses_on_old_node(self):
        src = LAUNCH.read_text(encoding="utf-8")
        code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("//") and not l.lstrip().startswith("*"))
        for bad in ["?.", "??", "#private", "static {"]:
            self.assertNotIn(bad, code, f"啟動檔不用新語法（舊 node 才讀得懂、回白話）：{bad}")


if __name__ == "__main__":
    unittest.main()
