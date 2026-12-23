#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""buddyos-feedback 的 send.sh 測試（只用標準庫 unittest，用 subprocess 跑 bash send.sh）。

絕對不打網路：送出（send）只測「送出前就擋下」的路徑（參數不夠、回報人空白、圖片不存在），
而且一律跑複製到暫存資料夾、沒有 endpoint.env 的那份 send.sh——就算檢查沒擋下，也只會停在 NO_CONFIG。
steps、env 跑 plugin 裡的原檔（只讀，不送東西）；env 在暫存資料夾裡跑，不會讀到真的身分牌。
受測的程式：plugins/buddyos/skills/buddyos-feedback/scripts/send.sh
跑法（toolkit 根目錄）：python3 plugins/buddyos/tests/feedback/test_send.py -v
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]  # plugins/buddyos
SKILLS = PLUGIN / "skills"
SEND = SKILLS / "buddyos-feedback" / "scripts" / "send.sh"
BASH = shutil.which("bash") or "/bin/bash"


def run(script, *args, cwd=None, env=None):
    p = subprocess.run(
        [BASH, str(script), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return p.returncode, p.stdout, p.stderr


def last_line(out):
    lines = [l for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="feedback-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)


# ---------- steps ----------


class Steps(Base):
    def test_real_list_has_create_steps_skills_and_daily(self):
        code, out, err = run(SEND, "steps", cwd=self.tmp)
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        # 建助理的步驟（index.md 的代號）
        self.assertTrue(any(l.startswith("tools｜") for l in lines), out)
        # skill 清單
        self.assertIn("buddyos-feedback｜－｜skill buddyos-feedback", lines)
        self.assertIn("buddyos-meeting｜－｜skill buddyos-meeting", lines)
        self.assertIn("buddyos｜－｜skill buddyos", lines)
        # 最後一行是日常使用
        self.assertEqual(lines[-1], "日常使用｜－｜日常使用（不屬於哪個 skill）")
        self.assertNotIn("未知", lines)

    def test_every_line_has_three_fields(self):
        _, out, _ = run(SEND, "steps", cwd=self.tmp)
        for l in out.splitlines():
            self.assertEqual(len(l.split("｜")), 3, l)

    def test_create_steps_come_before_skills(self):
        _, out, _ = run(SEND, "steps", cwd=self.tmp)
        lines = out.splitlines()
        i_tools = next(i for i, l in enumerate(lines) if l.startswith("tools｜"))
        i_skill = next(i for i, l in enumerate(lines) if "｜skill " in l)
        self.assertLess(i_tools, i_skill)

    def test_skill_lines_sorted_and_match_folders(self):
        _, out, _ = run(SEND, "steps", cwd=self.tmp)
        names = [l.split("｜")[0] for l in out.splitlines() if "｜skill " in l]
        expected = sorted(
            (d.name for d in SKILLS.iterdir() if (d / "SKILL.md").is_file()),
            key=lambda s: s.encode("utf-8"),
        )
        self.assertEqual(names, expected)

    def test_same_output_in_c_and_utf8_locale(self):
        # bash 3.2 在 UTF-8 語系下，"$var｜" 會把全形字吃壞；兩種語系輸出要一樣，而且是合法 UTF-8
        outs = []
        for loc in ("C", "en_US.UTF-8"):
            env = dict(os.environ, LC_ALL=loc)
            p = subprocess.run([BASH, str(SEND), "steps"], cwd=self.tmp, env=env,
                               capture_output=True, timeout=30)
            outs.append(p.stdout)
            p.stdout.decode("utf-8")
            p.stderr.decode("utf-8")
        self.assertEqual(outs[0], outs[1])

    def _fake_plugin(self, with_index, skill_names):
        skills = self.tmp / "plugin" / "skills"
        fb = skills / "buddyos-feedback" / "scripts"
        fb.mkdir(parents=True)
        script = fb / "send.sh"
        shutil.copy(SEND, script)
        for n in skill_names:
            (skills / n).mkdir(parents=True, exist_ok=True)
            (skills / n / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
        if with_index:
            ref = skills / "buddyos-create" / "references"
            ref.mkdir(parents=True, exist_ok=True)
            (ref / "index.md").write_text(
                "<!-- okf:auto-index -->\n- [05 接外部工具：副標](05-tools.md)\n<!-- /okf:auto-index -->\n",
                encoding="utf-8",
            )
        return script

    def test_no_index_still_prints_skills_and_daily(self):
        script = self._fake_plugin(False, ["buddyos-feedback", "buddyos-meeting"])
        code, out, err = run(script, "steps", cwd=self.tmp)
        self.assertEqual(code, 0)
        self.assertEqual(
            out.splitlines(),
            [
                "buddyos-feedback｜－｜skill buddyos-feedback",
                "buddyos-meeting｜－｜skill buddyos-meeting",
                "日常使用｜－｜日常使用（不屬於哪個 skill）",
            ],
        )
        self.assertIn("讀不到步驟清單", err)

    def test_index_only(self):
        script = self._fake_plugin(True, [])
        # 只有 index.md、沒有任何 SKILL.md（buddyos-feedback 資料夾也沒放 SKILL.md）
        _, out, _ = run(script, "steps", cwd=self.tmp)
        self.assertEqual(
            out.splitlines(),
            ["tools｜05｜接外部工具", "日常使用｜－｜日常使用（不屬於哪個 skill）"],
        )

    def test_nothing_prints_unknown_only(self):
        script = self._fake_plugin(False, [])
        code, out, err = run(script, "steps", cwd=self.tmp)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["未知"])
        self.assertIn("讀不到步驟清單", err)


# ---------- env ----------


class Env(Base):
    def test_env_prints_reporter_and_env(self):
        code, out, err = run(SEND, "env", "Claude", cwd=self.tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("回報人:", out)
        self.assertIn("環境:", out)
        self.assertIn("工具: Claude", out)


# ---------- send：只測送出前就擋下的路徑，不打網路 ----------


class SendInputErrors(Base):
    def setUp(self):
        super().setUp()
        # 複製一份到暫存資料夾，旁邊沒有 endpoint.env：就算檢查漏了也只會停在 NO_CONFIG，不會連網
        d = self.tmp / "skill" / "scripts"
        d.mkdir(parents=True)
        self.script = d / "send.sh"
        shutil.copy(SEND, self.script)
        self.assertFalse((d / "endpoint.env").exists())

    def assert_input_error(self, *args):
        code, out, err = run(self.script, "send", *args, cwd=self.tmp)
        self.assertEqual(code, 2, f"stdout:{out}\nstderr:{err}")
        self.assertEqual(last_line(out), "RESULT: INPUT_ERROR")
        return out

    def test_missing_args(self):
        out = self.assert_input_error("a@b.com", "tools", "求助")
        self.assertIn("參數不夠", out)

    def test_empty_reporter(self):
        out = self.assert_input_error("", "日常使用", "求助", "卡住沒辦法繼續", "描述", "Claude")
        self.assertIn("回報人是空的", out)

    def test_image_not_found(self):
        out = self.assert_input_error(
            "a@b.com", "buddyos-meeting", "壞掉了或跳錯誤", "小事順便說", "描述", "Codex",
            str(self.tmp / "不存在.png"),
        )
        self.assertIn("找不到圖片", out)


# ---------- pack.json 的回報設定：不打網路 ----------
# 做一份假 plugin：<tmp>/plugin/{pack/pack.json, skills/buddyos-feedback/scripts/send.sh, skills/buddyos-incoming/scripts/report.sh}
# pack.json 指到 endpoint.env，但假 plugin 裡沒有那個檔 → 停在 NO_CONFIG（結束碼 4），證明有照 pack 找檔、不會連網。

REPORT = SKILLS / "buddyos-incoming" / "scripts" / "report.sh"
FC_LIB = SKILLS / "buddyos-feedback" / "scripts" / "feedback-config.sh"
REAL_PACK = PLUGIN / "pack" / "pack.json"


class PackHelpers(Base):
    def make_plugin(self, pack_text):
        root = self.tmp / "plugin"
        fb = root / "skills" / "buddyos-feedback" / "scripts"
        inc = root / "skills" / "buddyos-incoming" / "scripts"
        fb.mkdir(parents=True)
        inc.mkdir(parents=True)
        shutil.copy(SEND, fb / "send.sh")
        shutil.copy(REPORT, inc / "report.sh")
        shutil.copy(FC_LIB, fb / "feedback-config.sh")
        if pack_text is not None:
            (root / "pack").mkdir()
            (root / "pack" / "pack.json").write_text(pack_text, encoding="utf-8")
        home = self.tmp / "home"
        home.mkdir(exist_ok=True)
        self.env = dict(os.environ, HOME=str(home))
        self.home = home
        return fb / "send.sh", inc / "report.sh"

    def send(self, script):
        return run(script, "send", "a@b.com", "日常使用", "建議", "小事順便說", "描述", "Claude", cwd=self.tmp, env=self.env)

    def report(self, script):
        return run(script, "send", "Chat", "私訊", "交辦", "不是交辦", "只是通知", "Claude", cwd=self.tmp, env=self.env)


class PackConfig(PackHelpers):
    def test_real_pack(self):
        # repo 的 pack.json：指到 endpoint.env 時自動回報開著；沒設定時自動回報關著
        import json
        p = json.loads(REAL_PACK.read_text(encoding="utf-8"))
        send, report = self.make_plugin(REAL_PACK.read_text(encoding="utf-8"))
        if p.get("pack") == "company":
            self.assertEqual(p["feedback_endpoint"], "skills/buddyos-feedback/scripts/endpoint.env")
            self.assertIs(p["misjudge_auto_report"], True)
            # 假 plugin 裡沒有 endpoint.env → 照 pack 找、找不到就停（不連網）
            code, out, _ = self.send(send)
            self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)
            code, out, _ = self.report(report)
            self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)
        else:
            self.assertFalse(p["feedback_endpoint"])
            self.assertIs(p["misjudge_auto_report"], False)
            code, out, _ = self.send(send)
            self.assertEqual(code, 3, out)
            self.assertTrue(last_line(out).startswith("RESULT: SAVED "), out)
            code, out, _ = self.report(report)
            self.assertEqual((code, last_line(out)), (0, "RESULT: NO_CONFIG"), out)

    def test_no_pack_falls_back_to_endpoint_env(self):
        send, report = self.make_plugin(None)
        code, out, _ = self.send(send)
        self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)

    def test_empty_endpoint_saves_locally(self):
        send, report = self.make_plugin('{\n  "feedback_endpoint": "",\n  "misjudge_auto_report": true\n}\n')
        code, out, _ = self.send(send)
        self.assertEqual(code, 3, out)
        self.assertTrue(last_line(out).startswith("RESULT: SAVED "), out)
        saved = Path(last_line(out)[len("RESULT: SAVED "):])
        self.assertTrue(str(saved).startswith(str(self.home)), saved)
        body = saved.read_text(encoding="utf-8")
        self.assertIn("沒有設定回報的地方", body)
        self.assertIn("- 回報人：a@b.com", body)
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (0, "RESULT: NO_CONFIG"), out)

    def test_null_endpoint_and_auto_report_off(self):
        send, report = self.make_plugin('{\n  "feedback_endpoint": null,\n  "misjudge_auto_report": false\n}\n')
        code, out, _ = self.send(send)
        self.assertEqual(code, 3, out)
        self.assertTrue(last_line(out).startswith("RESULT: SAVED "), out)
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (0, "RESULT: NO_CONFIG"), out)
        self.assertIn("沒開判錯自動回報", out)

    def test_auto_report_off_even_with_endpoint(self):
        _, report = self.make_plugin('{\n  "feedback_endpoint": "skills/buddyos-feedback/scripts/endpoint.env",\n  "misjudge_auto_report": false\n}\n')
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (0, "RESULT: NO_CONFIG"), out)

    def test_endpoint_outside_plugin_refused(self):
        send, report = self.make_plugin('{\n  "feedback_endpoint": "../../etc/x.env",\n  "misjudge_auto_report": true\n}\n')
        code, out, _ = self.send(send)
        self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)

    def test_dry_run_still_prints(self):
        _, report = self.make_plugin('{\n  "feedback_endpoint": "",\n  "misjudge_auto_report": false\n}\n')
        code, out, _ = run(report, "send", "Chat", "私訊", "交辦", "不是交辦", "只是通知", "Claude", "--dry-run", cwd=self.tmp, env=self.env)
        self.assertEqual((code, last_line(out)), (0, "RESULT: DRY_RUN"), out)


# ---------- Codex 總審：pack.json 要真的解析 JSON（單行、多行、缺欄位、型別錯、壞 JSON），有 Python、沒 Python 兩條路都測 ----------
# 假 plugin 裡放一份 endpoint.env（假網址）和假 curl（只記下有沒有被叫、回 ok）：設定說要送 → 假 curl 被叫、RESULT: OK；
# 設定說停用或壞掉 → 假 curl 一次都沒被叫。PATH 只放假 curl 的資料夾和系統的，絕對不連網。

class FakeSend(PackHelpers):
    NO_PY = "0"

    def make_plugin(self, pack_text, endpoint=True):
        send, report = super(FakeSend, self).make_plugin(pack_text)
        if endpoint:
            (send.parent / "endpoint.env").write_text(
                'BUDDYOS_FEEDBACK_URL="https://example.invalid/feedback"\nBUDDYOS_FEEDBACK_TOKEN="test-token-not-real"\n',
                encoding="utf-8")
        bindir = self.tmp / "bin"
        bindir.mkdir(exist_ok=True)
        self.curl_log = self.tmp / "curl.log"
        curl = bindir / "curl"
        curl.write_text('#!/bin/bash\necho called >> "%s"\nprintf \'{"ok":true,"row":7}\'\n' % self.curl_log,
                        encoding="utf-8")
        curl.chmod(0o755)
        self.env["PATH"] = str(bindir) + ":" + os.environ.get("PATH", "/usr/bin:/bin")
        self.env["BUDDYOS_FEEDBACK_NO_PYTHON"] = self.NO_PY
        return send, report

    def curl_called(self):
        return self.curl_log.exists()

    def assert_sent(self, code_out):
        code, out, _ = code_out
        self.assertEqual((code, last_line(out)), (0, "RESULT: OK row=7"), out)
        self.assertTrue(self.curl_called())

    def assert_broken(self, code_out, what):
        code, out, _ = code_out
        self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)
        self.assertIn(what, out)
        self.assertFalse(self.curl_called(), out)


class PackParsing(FakeSend):
    def test_company_pack_sends_like_before(self):
        # pack.json 有寫 feedback_endpoint：照它找到 endpoint.env、送出
        send, report = self.make_plugin(REAL_PACK.read_text(encoding="utf-8"))
        import json
        if json.loads(REAL_PACK.read_text(encoding="utf-8")).get("pack") != "company":
            self.skipTest("這個版本的 pack.json 沒設定回報的地方（test_real_pack 測過）")
        self.assert_sent(self.report(report))
        self.curl_log.unlink()
        self.assert_sent(self.send(send))

    def test_single_line_disabled(self):
        # 以前的漏洞：單行 JSON 對不上行首比對，兩欄都被當成沒寫 → 照舊送出
        send, report = self.make_plugin('{"misjudge_auto_report":false,"feedback_endpoint":""}')
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (0, "RESULT: NO_CONFIG"), out)
        self.assertIn("沒開判錯自動回報", out)
        code, out, _ = self.send(send)
        self.assertEqual(code, 3, out)
        self.assertTrue(last_line(out).startswith("RESULT: SAVED "), out)
        self.assertFalse(self.curl_called())

    def test_single_line_empty_endpoint_auto_on(self):
        send, report = self.make_plugin('{"misjudge_auto_report":true,"feedback_endpoint":""}')
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (0, "RESULT: NO_CONFIG"), out)
        self.assertIn("沒有設定回報的地方", out)
        code, out, _ = self.send(send)
        self.assertEqual(code, 3, out)
        self.assertFalse(self.curl_called())

    def test_single_line_set(self):
        send, report = self.make_plugin(
            '{"pack":"company","feedback_endpoint":"skills/buddyos-feedback/scripts/endpoint.env","misjudge_auto_report":true}')
        self.assert_sent(self.report(report))
        self.curl_log.unlink()
        self.assert_sent(self.send(send))

    def test_multi_line_disabled(self):
        send, report = self.make_plugin('{\n  "feedback_endpoint": null,\n  "misjudge_auto_report": false\n}\n')
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (0, "RESULT: NO_CONFIG"), out)
        code, out, _ = self.send(send)
        self.assertEqual(code, 3, out)
        self.assertFalse(self.curl_called())

    def test_multi_line_set_value_on_next_line(self):
        # 值換到下一行也認得（以前的逐行比對對不到值 → 當成空的）
        send, report = self.make_plugin(
            '{\n  "feedback_endpoint":\n    "skills/buddyos-feedback/scripts/endpoint.env",\n  "misjudge_auto_report":\n    true\n}\n')
        self.assert_sent(self.report(report))
        self.curl_log.unlink()
        self.assert_sent(self.send(send))

    def test_missing_fields_behave_like_before(self):
        # 兩欄都沒寫：跟以前一樣讀同資料夾的 endpoint.env、送出
        send, report = self.make_plugin('{"pack": "company", "pack_version": 1}')
        self.assert_sent(self.report(report))
        self.curl_log.unlink()
        self.assert_sent(self.send(send))

    def test_missing_fields_without_endpoint_env(self):
        send, report = self.make_plugin('{"pack": "company"}', endpoint=False)
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)
        self.assertIn("找不到回報設定", out)
        code, out, _ = self.send(send)
        self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)
        self.assertIn("找不到回報的設定檔", out)

    def test_endpoint_wrong_type(self):
        # 型別寫錯不能當成刻意停用（以前會默默停掉）：明確報錯、不送
        for bad in ("3", "true", "[\"skills/x.env\"]", "{\"path\": \"x\"}"):
            send, report = self.make_plugin('{"feedback_endpoint": %s, "misjudge_auto_report": true}' % bad)
            self.assert_broken(self.report(report), "feedback_endpoint 要是字串")
            self.assert_broken(self.send(send), "feedback_endpoint 要是字串")
            shutil.rmtree(self.tmp / "plugin")

    def test_auto_report_wrong_type(self):
        for bad in ('"false"', "0", "null"):
            _, report = self.make_plugin(
                '{"feedback_endpoint": "skills/buddyos-feedback/scripts/endpoint.env", "misjudge_auto_report": %s}' % bad)
            self.assert_broken(self.report(report), "misjudge_auto_report 要是 true 或 false")
            shutil.rmtree(self.tmp / "plugin")

    def test_broken_json(self):
        for bad in ('{"feedback_endpoint": "skills/buddyos-feedback/scripts/endpoint.env", "misjudge_auto_report": true',
                    'feedback_endpoint = ""',
                    '',
                    '["feedback_endpoint", ""]'):
            send, report = self.make_plugin(bad)
            self.assert_broken(self.report(report), "pack/pack.json 壞掉了")
            self.assert_broken(self.send(send), "pack/pack.json 壞掉了")
            shutil.rmtree(self.tmp / "plugin")

    def test_duplicate_endpoint_key(self):
        send, report = self.make_plugin(
            '{"feedback_endpoint": "", "feedback_endpoint": "skills/buddyos-feedback/scripts/endpoint.env"}')
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)
        code, out, _ = self.send(send)
        self.assertEqual((code, last_line(out)), (4, "RESULT: NO_CONFIG"), out)
        self.assertFalse(self.curl_called())

    # Codex 第三輪：以前沒有 Python 的文字比對把這兩種讀錯；有 Python 時要照 JSON 規則讀對
    def test_braces_but_invalid_json(self):
        # 頭尾是大括號、中間不合法：一定是壞掉，不能當成「有效、只是缺欄位」而照 endpoint.env 送出
        for bad in ('{broken}',
                    '{"pack": "company",}',
                    '{"feedback_endpoint" "skills/buddyos-feedback/scripts/endpoint.env"}',
                    "{'feedback_endpoint': ''}"):
            send, report = self.make_plugin(bad)
            self.assert_broken(self.report(report), "pack/pack.json 壞掉了")
            self.assert_broken(self.send(send), "pack/pack.json 壞掉了")
            shutil.rmtree(self.tmp / "plugin")

    def test_escaped_key_disabled(self):
        # 鍵名用 _ 跳脫底線，是合法 JSON：兩欄都有寫、都是停用 → 不送（以前文字比對讀成缺欄位、照 endpoint.env 送出）
        send, report = self.make_plugin(
            '{"misjudge\\u005fauto\\u005freport": false, "feedback\\u005fendpoint": ""}')
        code, out, _ = self.report(report)
        self.assertEqual((code, last_line(out)), (0, "RESULT: NO_CONFIG"), out)
        self.assertIn("沒開判錯自動回報", out)
        code, out, _ = self.send(send)
        self.assertEqual(code, 3, out)
        self.assertTrue(last_line(out).startswith("RESULT: SAVED "), out)
        self.assertFalse(self.curl_called())

    def test_escaped_key_set(self):
        send, report = self.make_plugin(
            '{"feedback\\u005fendpoint": "skills/buddyos-feedback/scripts/endpoint.env", "misjudge_auto_report": true}')
        self.assert_sent(self.report(report))
        self.curl_log.unlink()
        self.assert_sent(self.send(send))

    def test_escaped_key_duplicate(self):
        # 一個寫原樣、一個跳脫：解碼後是同一個鍵 → 重複，算壞掉
        send, report = self.make_plugin(
            '{"feedback_endpoint": "", "feedback\\u005fendpoint": "skills/buddyos-feedback/scripts/endpoint.env"}')
        self.assert_broken(self.report(report), "同一個鍵寫了兩次")
        self.assert_broken(self.send(send), "同一個鍵寫了兩次")


class PackParsingNoPython(FakeSend):
    """沒有 Python 時（BUDDYOS_FEEDBACK_NO_PYTHON=1）：不解析 JSON，比對整份 pack.json 的 sha256。
    跟 feedback-config.sh 記下的 pack.json 雜湊一模一樣 → 照它的值送出；
    其他（這個版本、改過一個字、壞掉、算不出雜湊）→ 設定無法驗證，結束碼 4、RESULT: NO_CONFIG、不送、不存本機單。
    pack.json 不在時跟以前一樣讀 endpoint.env。"""

    NO_PY = "1"

    def assert_unverified(self, code_out):
        self.assert_broken(code_out, "沒辦法確認回報設定")
        self.assertIn("沒有可用的 Python", code_out[1])
        self.assertNotIn("RESULT: SAVED", code_out[1])

    def real_is_company(self):
        import json
        return json.loads(REAL_PACK.read_text(encoding="utf-8")).get("pack") == "company"

    def test_company_pack_unchanged_sends(self):
        if not self.real_is_company():
            self.skipTest("repo 的 pack.json 沒有回報設定（test_external_pack_unverified 測）")
        send, report = self.make_plugin(REAL_PACK.read_text(encoding="utf-8"))
        self.assert_sent(self.report(report))
        self.curl_log.unlink()
        self.assert_sent(self.send(send))

    def test_company_pack_crlf_sends(self):
        # Windows 換行（git 轉成 CRLF）不影響雜湊
        if not self.real_is_company():
            self.skipTest("這個版本")
        send, report = self.make_plugin(None)
        (send.parent.parent.parent.parent / "pack").mkdir()
        (send.parent.parent.parent.parent / "pack" / "pack.json").write_bytes(
            REAL_PACK.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assert_sent(self.report(report))
        self.curl_log.unlink()
        self.assert_sent(self.send(send))

    def test_cr_inside_string_unverified(self):
        # Codex 確認審查：以前雜湊前刪掉所有 CR，字串中間插一個 CR（JSON 已不合法）雜湊還是對得上、照樣送出。
        # 現在只把行尾 CRLF 換成 LF，其他位置的 CR 保留 → 雜湊對不上 → 停送。整份 CRLF 也一起試（中間那個 CR 仍在）。
        raw = REAL_PACK.read_bytes()
        key = b'"feedback_endpoint": "skills/'
        self.assertIn(key, raw) if self.real_is_company() else None
        for variant in (raw.replace(key, key[:-1] + b"\r/", 1) if key in raw else raw.replace(b'"', b'"\r', 1),
                        raw.replace(b'": ', b'":\r ', 1),                    # 行中間的 CR（不是行尾 CRLF）
                        raw.replace(b"\n", b"\r\n").replace(b'"pack"', b'"pa\rck"', 1)):
            self.assertNotEqual(variant, raw)
            send, report = self.make_plugin(None)
            root = send.parent.parent.parent.parent
            (root / "pack").mkdir()
            (root / "pack" / "pack.json").write_bytes(variant)
            self.assert_unverified(self.report(report))
            self.assert_unverified(self.send(send))
            self.assertEqual(list(self.home.rglob("*.md")), [])
            shutil.rmtree(self.tmp / "plugin")

    def test_company_pack_one_char_changed_unverified(self):
        text = REAL_PACK.read_text(encoding="utf-8")
        for changed in (text.replace('"misjudge_auto_report": true', '"misjudge_auto_report": false', 1),
                        text.replace('"pack_version": 1', '"pack_version": 2', 1),
                        text.replace(":", ": ", 1),
                        text + " "):
            if changed == text:
                continue                                                  # 這個版本的 pack 沒有那個寫法
            send, report = self.make_plugin(changed)
            self.assert_unverified(self.report(report))
            self.assert_unverified(self.send(send))
            self.assertEqual(list(self.home.rglob("*.md")), [])
            shutil.rmtree(self.tmp / "plugin")

    def test_external_pack_unverified(self):
        ext = PLUGIN / "pack" / "external.json"
        if ext.exists():
            text = ext.read_text(encoding="utf-8")
        elif not self.real_is_company():
            text = REAL_PACK.read_text(encoding="utf-8")                  # 這個版本裡 pack.json 就是這個版本設定
        else:
            self.skipTest("找不到這個版本 pack")
        send, report = self.make_plugin(text)
        self.assert_unverified(self.report(report))
        self.assert_unverified(self.send(send))
        self.assertEqual(list(self.home.rglob("*.md")), [])

    def test_other_packs_unverified(self):
        packs = ['{"pack":"company","feedback_endpoint":"skills/buddyos-feedback/scripts/endpoint.env","misjudge_auto_report":true}',
                 '{"pack": "company", "pack_version": 1}',
                 '{"misjudge_auto_report":false,"feedback_endpoint":""}',
                 '{\n  "feedback_endpoint": null,\n  "misjudge_auto_report": false\n}\n',
                 '{"feedback\\u005fendpoint": "", "misjudge\\u005fauto\\u005freport": false}',
                 '{broken}',
                 '{"feedback_endpoint": 3}',
                 '']
        for text in packs:
            send, report = self.make_plugin(text)
            self.assert_unverified(self.report(report))
            self.assert_unverified(self.send(send))
            self.assertEqual(list(self.home.rglob("*.md")), [], text)       # send.sh 也沒存本機單
            shutil.rmtree(self.tmp / "plugin")

    def test_no_hash_tool_unverified(self):
        # 算不出雜湊（三種工具都失敗）→ 已知的 pack.json 也停送
        send, report = self.make_plugin(REAL_PACK.read_text(encoding="utf-8"))
        for tool in ("shasum", "sha256sum", "openssl"):
            t = self.tmp / "bin" / tool
            t.write_text("#!/bin/bash\nexit 1\n", encoding="utf-8")
            t.chmod(0o755)
        self.assert_unverified(self.report(report))
        self.assert_unverified(self.send(send))

    def test_no_pack_still_reads_endpoint_env(self):
        # pack.json 不在（不用解析）：跟以前一樣讀 endpoint.env 送出
        send, report = self.make_plugin(None)
        self.assert_sent(self.report(report))
        self.curl_log.unlink()
        self.assert_sent(self.send(send))


if __name__ == "__main__":
    unittest.main()
