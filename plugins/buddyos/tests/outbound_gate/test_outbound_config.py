# -*- coding: utf-8 -*-
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""寄出關卡讀「寄出設定」（000_Agent/config/outbound-domains.json）的測試。

要守的三件事：
  1. 設定檔不在、空檔、只有空白、格式壞、重複鍵、version 不對、org_domains 不合格、權限讀不到、是資料夾 → 寄出類一律擋
     （連排程白名單 Chat、沒有受邀人的行程這兩個例外也擋），訊息說「讀不到寄出設定」，照樣寫稽核紀錄；不是寄出類照常放行。
  2. 明寫 any-domain-ask（不限網域）→ 有人在場每次跳框（ask），排程一律擋，Codex 在場的寄信和回信直接放行、其他擋；解析不乾淨、公開連結照舊擋。
  3. 設了網域 → 照設定的網域判斷（擋下訊息裡的網域跟著設定走，不寫死）。
另外測 install.sh 用的 check-config／make-config 兩個模式，和 plugin 的 pack/pack.json、pack/external.json 本身合格。
在 toolkit 根目錄跑：python3 plugins/buddyos/tests/outbound_gate/test_outbound_config.py -v
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_outbound_gate import (GateBase, GMAIL, CHAT, DRIVE, CAL, ALLOWED_SPACE, COMPANY_CONF,  # noqa: E402
                                write_conf, PLUGIN)

CX_GMAIL = "mcp__codex_apps__gmail__"
PACK = os.path.join(PLUGIN, "pack")
CONF_MSG = "讀不到寄出設定"
# 這份 plugin 自己的 pack.json 會寫出的家裡設定（有固定網域時＝COMPANY_CONF；不限網域時是 any-domain-ask）。
# 用真的 plugin 跑 install.sh 的測試照這個比；要測「組織網域」行為的，另外在複製出來的 plugin 寫一份組織網域的 pack。
with open(os.path.join(PACK, "pack.json"), encoding="utf-8") as _f:
    _ORG = json.load(_f)["org_domains"]
PACK_CONF = json.dumps({"version": 1, "org_domains": _ORG}, ensure_ascii=False) + "\n"
PACK_CHECK_MSG = ("寄出設定讀得到（組織網域：%s）" % "、".join(_ORG)) if isinstance(_ORG, list) else "寄出設定讀得到（不限網域"
COMPANY_DOMAINS = json.loads(COMPANY_CONF)["org_domains"]


def conf_path(agent):
    return os.path.join(agent, "000_Agent", "config", "outbound-domains.json")


class ConfigBase(GateBase):
    def set_conf(self, text):
        write_conf(self.agent, text)

    def drop_conf(self):
        p = conf_path(self.agent)
        if os.path.exists(p):
            os.rename(p, p + ".moved")     # 測試的暫存資料夾裡換名就好，不刪檔

    def cases(self):
        """一組會「平常放行或跳框」的寄出動作：設定讀不到時全部都要擋。"""
        return [
            ("sched_mail", self.call(GMAIL + "send_message", {"to": ["a@example.com.tw"], "body": "x"})),
            ("live_mail", self.call(GMAIL + "send_message", {"to": ["a@example.com.tw"], "body": "x"}, sched=False)),
            ("sched_allow_chat", self.call(CHAT + "send_message", {"conversationId": ALLOWED_SPACE, "messageText": "x"})),
            ("sched_private_event", self.call(CAL + "create_event", {
                "summary": "［草稿］x", "startTime": "2026-11-24T10:00:00", "endTime": "2026-11-24T11:00:00"})),
            ("live_private_event", self.call(CAL + "create_event", {
                "summary": "x", "startTime": "2026-11-24T10:00:00", "endTime": "2026-11-24T11:00:00"}, sched=False)),
        ]

    def assert_all_denied(self):
        for name, payload in self.cases():
            d = self.decision(self.run_gate(payload))
            self.assertIsNotNone(d, name)
            self.assertEqual(d[0], "deny", name)
            self.assertIn(CONF_MSG, d[1], name)
            self.assertEqual(self.logs()[-1]["reason"], "config_unreadable", name)
            self.assertEqual(self.logs()[-1]["decision"], "deny", name)
        # 不是寄出類：不讀設定、照常放行
        self.assertIsNone(self.decision(self.run_gate(self.call(GMAIL + "list_messages", {}, sched=False))))


class Unreadable(ConfigBase):
    def test_missing(self):
        self.drop_conf()
        self.assert_all_denied()

    def test_empty(self):
        self.set_conf("")
        self.assert_all_denied()

    def test_whitespace(self):
        self.set_conf("  \n\t\n")
        self.assert_all_denied()

    def test_broken_json(self):
        for t in ('{"version": 1, "org_domains": ["example.com.tw"]', "version=1\norg_domains=example.com.tw\n",
                  '["example.com.tw"]', "null"):
            self.set_conf(t)
            self.assert_all_denied()

    def test_duplicate_key(self):
        self.set_conf('{"version": 1, "org_domains": "any-domain-ask", "org_domains": ["example.com.tw"]}')
        self.assert_all_denied()

    def test_bad_version(self):
        for t in ('{"org_domains": ["example.com.tw"]}', '{"version": 2, "org_domains": ["example.com.tw"]}',
                  '{"version": true, "org_domains": ["example.com.tw"]}', '{"version": "1", "org_domains": ["example.com.tw"]}'):
            self.set_conf(t)
            self.assert_all_denied()

    def test_bad_org_domains(self):
        # 空的、空字串、萬用字元、其他字串、格式不對的網域、null、沒有這個鍵：都不能當成「不限網域」
        for v in ([], "", "*", "any", "ANY-DOMAIN-ASK", ["example com tw"], ["@example.com.tw"], [""], [None],
                  ["-x.com"], ["x..com"], None, {"any": True}, 1):
            self.set_conf(json.dumps({"version": 1, "org_domains": v}))
            self.assert_all_denied()
        self.set_conf('{"version": 1}')
        self.assert_all_denied()

    def test_too_big(self):
        self.set_conf('{"version": 1, "org_domains": ["example.com.tw"], "pad": "%s"}' % ("x" * 70000))
        self.assert_all_denied()

    def test_deep_nesting(self):
        # 巢狀太深（json 解析會 RecursionError）：寄出類擋、不是寄出類照常放行（不會變成整支程式出錯）
        self.set_conf("[" * 30000 + "]" * 30000)
        self.assert_all_denied()

    def test_not_utf8(self):
        with open(conf_path(self.agent), "wb") as f:
            f.write(b'{"version": 1, "org_domains": ["example.com.tw"], "n": "\xff\xfe"}')
        self.assert_all_denied()

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root 讀得到 000 權限的檔")
    def test_permission_denied(self):
        p = conf_path(self.agent)
        os.chmod(p, 0)
        try:
            self.assert_all_denied()
        finally:
            os.chmod(p, 0o644)

    def test_is_directory(self):
        self.drop_conf()
        os.makedirs(conf_path(self.agent))
        self.assert_all_denied()

    def test_codex_missing(self):
        self.drop_conf()
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.agent)
        p = {"tool_name": CX_GMAIL + "create_draft", "tool_input": {"to": "a@example.com.tw", "subject": "s"},
             "cwd": self.agent}
        r = subprocess.run(["/bin/bash", self.gate, "codex"], input=json.dumps(p).encode(), env=env,
                           capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 2)
        self.assertIn(CONF_MSG, r.stderr.decode("utf-8"))
        self.assertEqual(self.logs()[-1]["reason"], "config_unreadable")
        self.assertEqual(self.logs()[-1]["client"], "codex")


class AnyDomain(ConfigBase):
    def setUp(self):
        super(AnyDomain, self).setUp()
        self.set_conf('{"version": 1, "org_domains": "any-domain-ask"}\n')

    def test_live_external_ask(self):
        d = self.decision(self.run_gate(self.call(GMAIL + "send_message", {
            "to": ["vendor@gmail.com"], "cc": ["boss@example.com.tw"], "subject": "s", "body": "內容"}, sched=False)))
        self.assertEqual(d[0], "ask")
        self.assertIn("vendor@gmail.com", d[1])
        self.assertIn("any-domain-ask", d[1])
        self.assertEqual(self.logs()[-1]["reason"], "attended_ask")

    def test_live_every_send_asks(self):
        for tool, ti in ((GMAIL + "send_message", {"to": ["a@example.org"], "body": "x"}),
                         (GMAIL + "reply", {"messageId": "m", "to": ["a@example.org"], "body": "x"}),
                         (GMAIL + "forward", {"messageId": "m", "to": ["a@example.org"]}),
                         (DRIVE + "share_file", {"fileId": "f", "role": "reader", "emailAddress": "a@example.org"}),
                         (CAL + "create_event", {"summary": "x", "startTime": "2026-11-24T10:00:00",
                                                 "endTime": "2026-11-24T11:00:00", "attendees": [{"email": "a@example.org"}]}),
                         (CAL + "create_event", {"summary": "x", "startTime": "2026-11-24T10:00:00",
                                                 "endTime": "2026-11-24T11:00:00", "calendarId": "someone@example.org"}),
                         (CHAT + "send_message", {"conversationId": "spaces/ANY1", "messageText": "x"})):
            d = self.decision(self.run_gate(self.call(tool, ti, sched=False)))
            self.assertEqual(d[0], "ask", tool)

    def test_draft_passes_without_ask(self):
        # 建／改草稿不會寄出 → 不限網域也直接放行（排程、在場都一樣）
        for sched in (True, False):
            out = self.run_gate(self.call(GMAIL + "create_draft", {"to": ["a@example.org"], "body": "x"}, sched=sched))
            self.assertIsNone(self.decision(out))
            self.assertEqual(self.logs()[-1]["reason"], "draft_external")

    def test_sched_org_mail_needs_org_domains(self):
        # 排程寄給組織網域放行只在有設組織網域時；不限網域沒有組織網域可比 → 照擋
        d = self.decision(self.run_gate(self.call(GMAIL + "send_message", {"to": ["a@example.com.tw"], "body": "x"})))
        self.assertEqual((d[0], self.logs()[-1]["reason"]), ("deny", "sched_deny"))

    def test_domain_share_listed(self):
        d = self.decision(self.run_gate(self.call(DRIVE + "create_permission", {
            "fileId": "f", "body": {"type": "domain", "domain": "example.org", "role": "reader"}}, sched=False)))
        self.assertEqual(d[0], "ask")
        self.assertIn("*@example.org", d[1])

    def test_sched_deny(self):
        for ti in ({"to": ["a@example.org"], "body": "x"}, {"to": ["a@example.com.tw"], "body": "x"}):
            d = self.decision(self.run_gate(self.call(GMAIL + "send_message", ti)))
            self.assertEqual(d[0], "deny")
            self.assertIn("排程", d[1])
        d = self.decision(self.run_gate(self.call(GMAIL + "send_message", {"to": ["a@example.org"]}, tp=False)))
        self.assertEqual(d[0], "deny")

    def test_still_deny_unsafe(self):
        # 不限網域只拿掉「網域外就擋」這條；解析不乾淨、公開連結、看不到收件人照舊擋
        d = self.decision(self.run_gate(self.call(GMAIL + "send_message", {
            "to": ["a@example.org garbage"], "body": "x"}, sched=False)))
        self.assertEqual((d[0], "example.com" in d[1]), ("deny", True))
        d = self.decision(self.run_gate(self.call(DRIVE + "create_permission", {
            "fileId": "f", "body": {"type": "anyone", "role": "reader"}}, sched=False)))
        self.assertEqual(d[0], "deny")
        d = self.decision(self.run_gate(self.call(GMAIL + "reply", {"messageId": "m", "body": "x"}, sched=False)))
        self.assertEqual(d[0], "deny")

    def test_private_event_unchanged(self):
        out = self.run_gate(self.call(CAL + "create_event", {
            "summary": "x", "startTime": "2026-11-24T10:00:00", "endTime": "2026-11-24T11:00:00"}, sched=False))
        self.assertIsNone(self.decision(out))

    # ---- Codex：在場的寄信、回信直接放行，其他照擋 ----
    def cx(self, tool, ti, source="user"):
        """餵 Codex 版關卡 → (結束碼, stdout, stderr)。source＝對話紀錄的 thread_source；None＝沒帶對話紀錄（判斷不出）。"""
        p = {"tool_name": tool, "tool_input": ti, "cwd": self.agent}
        if source:
            tp = os.path.join(self.tmp, "rollout-%s.jsonl" % source)
            with open(tp, "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "session_meta", "payload": {"id": "x", "thread_source": source}}) + "\n")
            p["transcript_path"] = tp
        r = subprocess.run(["/bin/bash", self.gate, "codex"], input=json.dumps(p).encode(),
                           env=dict(os.environ, CLAUDE_PROJECT_DIR=self.agent), capture_output=True, timeout=60)
        return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")

    def cx_denied(self, tool, ti, reason, source="user"):
        rc, out, err = self.cx(tool, ti, source)
        self.assertEqual((rc, out), (2, ""), (tool, ti, err))
        self.assertIn("【寄出關卡】", err)
        row = self.logs()[-1]
        self.assertEqual((row["client"], row["decision"], row["reason"]), ("codex", "deny", reason), (tool, ti))

    def test_codex_live_mail_passes(self):
        for tool, ti in ((CX_GMAIL + "send_email", {"to": "a@example.org", "subject": "s"}),
                         (CX_GMAIL + "send_email", {"to": "a@example.org, b@example.net", "cc": "c@example.com.tw", "subject": "s"}),
                         (CX_GMAIL + "send_email", {"to": "a@example.org", "reply_message_id": "m", "subject": "Re: s"}),
                         (GMAIL + "reply", {"messageId": "m", "to": ["a@example.org"], "body": "x"}),
                         (GMAIL + "reply_all", {"messageId": "m", "to": ["a@example.org"], "cc": ["b@example.net"], "body": "x"})):
            self.assertEqual(self.cx(tool, ti), (0, "", ""), (tool, ti))
            row = self.logs()[-1]
            self.assertEqual((row["client"], row["decision"], row["reason"]), ("codex", "allow", "codex_any_domain_mail"))

    def test_codex_still_denied(self):
        mail = {"to": "a@example.org", "subject": "s"}
        self.cx_denied(CX_GMAIL + "send_email", mail, "sched_deny", source="automation")
        self.cx_denied(CX_GMAIL + "send_email", mail, "sched_unknown_deny", source=None)
        self.cx_denied(CX_GMAIL + "forward_emails", {"message_ids": ["m"], "to": "a@example.org"}, "codex_no_ask")
        self.cx_denied(CX_GMAIL + "send_draft", {"draft_id": "d"}, "hidden_recipient")
        self.cx_denied(CX_GMAIL + "send_email", {"subject": "s", "reply_message_id": "m"}, "hidden_recipient")
        self.cx_denied(CX_GMAIL + "send_email", {"subject": "s", "reply_message_id": "m", "reply_to": "a@example.org"}, "codex_no_ask")
        self.cx_denied(GMAIL + "reply", {"messageId": "m", "body": "x"}, "hidden_recipient")
        self.cx_denied(CX_GMAIL + "send_email", {"to": "a@example.org garbage", "subject": "s"}, "bad_address")
        self.cx_denied(CX_GMAIL + "send_email", dict(mail, mystery="x"), "codex_no_ask")
        self.cx_denied("mcp__codex_apps__google_drive__share_file",
                       {"url": "https://drive.google.com/x", "user_email": "a@example.org", "permission": "reader"}, "codex_no_ask")
        self.cx_denied(DRIVE + "create_permission", {"fileId": "f", "body": {"type": "anyone", "role": "reader"}}, "public_link")

    def test_codex_org_domains_unchanged(self):
        self.set_conf(COMPANY_CONF)
        self.cx_denied(CX_GMAIL + "send_email", {"to": "a@example.org", "subject": "s"}, "external_recipient")


class OrgDomains(ConfigBase):
    def test_company_conf_same_as_before(self):
        self.set_conf(COMPANY_CONF)
        out = self.run_gate(self.call(GMAIL + "send_message", {"to": ["a@example.com.tw"], "body": "x"}, sched=False))
        self.assertEqual((self.decision(out), self.logs()[-1]["reason"]), (None, "attended_org_mail"))   # 在場放行
        d = self.decision(self.run_gate(self.call(GMAIL + "send_message", {"to": ["x@evil.example"], "body": "x"},
                                                  sched=False)))
        self.assertEqual(d[0], "deny")
        self.assertIn("example.com.tw", d[1])
        self.assertNotIn("any-domain-ask", d[1])

    def test_other_domain_from_conf(self):
        self.set_conf('{"version": 1, "org_domains": ["Example.ORG", "corp.test.com"]}')
        d = self.decision(self.run_gate(self.call(GMAIL + "send_message", {
            "to": ["a@example.org", "b@sub.example.org", "c@corp.test.com"], "body": "x"}, sched=False)))
        self.assertIsNone(d, "設定裡的網域（含子網域）：0.9.55 起在場放行")
        d = self.decision(self.run_gate(self.call(GMAIL + "send_message", {"to": ["a@example.com.tw"], "body": "x"},
                                                  sched=False)))
        self.assertEqual(d[0], "deny")
        self.assertIn("example.org、corp.test.com", d[1])      # 擋下訊息的網域跟著設定走
        self.assertNotIn("（example.com.tw）", d[1])
        d = self.decision(self.run_gate(self.call(GMAIL + "send_message", {"to": ["a@example.org junk"], "body": "x"},
                                                  sched=False)))
        self.assertEqual(d[0], "deny")
        self.assertIn("amin@example.org", d[1])                # 範例地址也用設定的網域
        # 排程寄給設定的網域（全是組織網域）放行；設定以外的照擋
        self.assertIsNone(self.decision(self.run_gate(self.call(GMAIL + "send_message", {
            "to": ["a@example.org", "b@sub.example.org"], "body": "x"}))))
        self.assertEqual(self.logs()[-1]["reason"], "sched_org_mail")
        self.assertIn("排程", self.decision(self.run_gate(self.call(GMAIL + "send_message", {
            "to": ["a@example.com.tw"], "body": "x"})))[1])


class Cli(ConfigBase):
    def py(self, *args, cwd=None, env_extra=None):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.agent, PYTHONDONTWRITEBYTECODE="1")
        if env_extra:
            env.update(env_extra)
        py = os.path.join(os.path.dirname(self.gate), "outbound_gate.py")
        return subprocess.run([sys.executable, py] + list(args), env=env, capture_output=True, timeout=60,
                              stdin=subprocess.DEVNULL, cwd=cwd)

    def test_check_config(self):
        r = self.py("check-config")
        self.assertEqual((r.returncode, r.stdout.decode()), (0, "CONFIG_OK=org:example.com.tw\n"))
        self.set_conf('{"version": 1, "org_domains": "any-domain-ask"}')
        r = self.py("check-config")
        self.assertEqual((r.returncode, r.stdout.decode()), (0, "CONFIG_OK=any-domain-ask\n"))
        self.drop_conf()
        r = self.py("check-config")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.decode().startswith("CONFIG_BAD="))

    def test_make_config_from_pack(self):
        r = self.py("make-config", os.path.join(PACK, "pack.json"))
        self.assertEqual((r.returncode, r.stdout.decode()), (0, PACK_CONF))
        if os.path.isfile(os.path.join(PACK, "external.json")):      # 這個版本打包輸出裡沒有 external.json（它就是 pack.json）
            r = self.py("make-config", os.path.join(PACK, "external.json"))
            self.assertEqual((r.returncode, r.stdout.decode()), (0, '{"version": 1, "org_domains": "any-domain-ask"}\n'))
        bad = os.path.join(self.tmp, "bad-pack.json")
        for t in ('{"org_domains": []}', '{"org_domains": ""}', "{", '{"brand_name": "x"}'):
            with open(bad, "w", encoding="utf-8") as f:
                f.write(t)
            r = self.py("make-config", bad)
            self.assertEqual((r.returncode, r.stdout), (1, b""), t)
            self.assertIn("CONFIG_BAD=", r.stderr.decode())
        r = self.py("make-config", os.path.join(self.tmp, "nope.json"))
        self.assertEqual(r.returncode, 1)

    def test_made_config_is_accepted(self):
        for name in ("pack.json", "external.json"):
            if not os.path.isfile(os.path.join(PACK, name)):
                continue
            r = self.py("make-config", os.path.join(PACK, name))
            self.set_conf(r.stdout.decode())
            self.assertEqual(self.py("check-config").returncode, 0, name)


class InstallUpgrade(unittest.TestCase):
    """install.sh：安裝寫寄出設定；舊助理（沒有這份）diff 會說要升級、升級補寫；升級先寫設定再換固定檔（含新版關卡）。"""
    INSTALL = os.path.join(PLUGIN, "skills", "buddyos-create", "scripts", "install.sh")

    def setUp(self):
        import shutil
        import tempfile
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="buddyos-og-conf-inst-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.agent = os.path.join(self.tmp, "agent")
        self.env = dict(os.environ, HOME=self.home, PYTHONDONTWRITEBYTECODE="1")
        for k in ("CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT"):
            self.env.pop(k, None)

    def sh(self, *args):
        r = subprocess.run(["/bin/bash", self.INSTALL] + list(args), capture_output=True, timeout=300, env=self.env)
        return r.returncode, r.stdout.decode("utf-8", "replace")

    def test_install_then_old_agent_upgrade(self):
        rc, out = self.sh("install", self.agent)
        self.assertEqual(rc, 0, out[-2000:])
        self.assertIn(PACK_CHECK_MSG, out)
        p = conf_path(self.agent)
        with open(p, encoding="utf-8") as f:
            self.assertEqual(f.read(), PACK_CONF)
        # 模擬升級前的舊助理：沒有寄出設定 → check FAIL、diff 要升級
        os.rename(p, os.path.join(self.tmp, "conf.moved"))
        rc, out = self.sh("check", self.agent)
        self.assertNotEqual(rc, 0)
        self.assertIn("寄出設定讀不到", out)
        rc, out = self.sh("diff", self.agent)
        self.assertIn("DIFF_FILE=000_Agent/config/outbound-domains.json", out)
        self.assertIn("NEEDS_UPGRADE=1", out)
        rc, out = self.sh("upgrade", self.agent)
        self.assertEqual(rc, 0, out[-2000:])
        with open(p, encoding="utf-8") as f:
            self.assertEqual(f.read(), PACK_CONF)
        # 升級順序：寄出設定那行要在「固定檔」那行之前
        self.assertLess(out.index("寄出設定寫好了"), out.index("固定檔："))
        rc, out = self.sh("diff", self.agent)
        self.assertIn("NEEDS_UPGRADE=0", out)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root 寫得進唯讀資料夾")
    def test_check_verifies_reason_code(self):
        # 收尾 PR（Codex #63 第 1 輪 P2）：自我檢查要核對稽核紀錄的理由代號，不只看有沒有擋；另有一筆應放行（建草稿）
        rc, out = self.sh("install", self.agent)
        self.assertEqual(rc, 0, out[-2000:])
        rc, out = self.sh("check", self.agent)
        self.assertEqual(rc, 0, out[-3000:])
        for msg in ("✓ 寄出關卡能用（沒人在看時寄信給外部會被擋下來）", DRAFT_REBUILD_OK, DRAFT_STRIP_OK,
                    CODEX_OK):
            self.assertIn(msg, out)
        rows = []
        logdir = os.path.join(self.agent, "000_Agent", "logs", "outbound")
        for name in sorted(os.listdir(logdir)):
            with open(os.path.join(logdir, name), encoding="utf-8") as f:
                rows += [json.loads(x) for x in f if x.strip()]
        got = [(r["client"], r["decision"], r["reason"]) for r in rows[-(3 + len(CODEX_ROWS)):]]
        # 建草稿給外部收件人兩筆：Cowork（還沒實測）擋下請重建、Claude 終端機拿掉外部收件人再放行
        # （Code 分頁跟終端機一樣拿掉再放行，自我檢查的「擋下請重建」那筆改用 Cowork）
        # （這個版本不限網域：兩筆都照 0.9.44 放行 draft_external）
        self.assertEqual(got[:3], [("claude", "deny", "sched_unknown_deny")] + DRAFT_ROWS)
        if not PACK_ANY:
            self.assertEqual(rows[-1 - len(CODEX_ROWS)]["removed_total"], 1)
        # 不限網域：Codex 在場寄信放行、排程擋，共兩筆；有組織網域：在場寄外部擋，一筆
        self.assertEqual(got[3:], CODEX_ROWS)
        # 稽核紀錄寫不進去：關卡照樣擋（輸出 deny、Codex 結束碼 2），但不是因為外部收件人 → 自我檢查要判不能用
        os.chmod(logdir, 0o555)
        for name in os.listdir(logdir):
            os.chmod(os.path.join(logdir, name), 0o444)
        self.addCleanup(os.chmod, logdir, 0o755)
        rc, out = self.sh("check", self.agent)
        self.assertNotEqual(rc, 0, out[-3000:])
        self.assertIn("RESULT: FAIL", out)
        self.assertIn("寄出關卡有擋，但擋下的原因不對", out)
        self.assertIn(DRAFT_REBUILD_BAD, out)
        self.assertIn(DRAFT_STRIP_BAD, out)
        self.assertIn(CODEX_BAD, out)
        self.assertNotIn("✓ 寄出關卡能用", out)

    def test_check_tmp_transcript_ignores_planted_link(self):
        # #66 審查 P1：Codex 那項的假對話紀錄改用 mktemp（隨機檔名、600），不再寫固定檔名；
        # 事先在舊的固定檔名放一個連結指到別的檔，自我檢查不能跟著連結去截斷那個檔，用完的暫存檔也要清掉。
        rc, out = self.sh("install", self.agent)
        self.assertEqual(rc, 0, out[-2000:])
        tmpd = os.path.join(self.tmp, "tmpdir")
        os.makedirs(tmpd)
        victim = os.path.join(self.tmp, "victim.txt")
        with open(victim, "w", encoding="utf-8") as f:
            f.write("不能被截斷\n")
        planted = ["buddyos-og-check.jsonl", "buddyos-ctx-check.jsonl", "buddyos-ctx-check-codex.jsonl"]
        for name in planted:  # 舊版三個固定檔名（Codex 寄出、context 提醒兩項）都放連結
            os.symlink(victim, os.path.join(tmpd, name))
        self.env["TMPDIR"] = tmpd
        rc, out = self.sh("check", self.agent)
        self.assertEqual(rc, 0, out[-3000:])
        self.assertIn(CODEX_OK, out)
        with open(victim, encoding="utf-8") as f:
            self.assertEqual(f.read(), "不能被截斷\n")
        self.assertIn("✓ context 快滿提醒收工能用", out)
        self.assertIn("✓ Codex 的 context 快滿提醒收工能用", out)
        self.assertEqual(sorted(os.listdir(tmpd)), sorted(planted), "暫存的假對話紀錄沒清掉")
        with open(self.INSTALL, encoding="utf-8") as f:
            t = f.read()
        self.assertIn('mktemp "${TMPDIR:-/tmp}/buddyos-og-check.XXXXXXXX"', t)
        self.assertNotIn('/buddyos-og-check.jsonl"', t)
        self.assertNotIn('/buddyos-ctx-check.jsonl"', t)
        self.assertNotIn('/buddyos-ctx-check-codex.jsonl"', t)

    def test_check_finds_own_record_among_others(self):
        # #66 審查 P2：別的對話同時在寄東西（稽核紀錄在這次檢查那筆之後又多了別的紀錄）→ 自我檢查照樣找得到自己那筆、不誤報。
        # 做法：把暫存助理資料夾裡的關卡換成包一層的版本，每次跑完真的關卡再追加一筆不相干的紀錄（只改暫存複本）。
        rc, out = self.sh("install", self.agent)
        self.assertEqual(rc, 0, out[-2000:])
        hooks = os.path.join(self.agent, "000_Agent", "scripts", "hooks")
        real = os.path.join(hooks, "outbound-gate-real.sh")
        gate = os.path.join(hooks, "outbound-gate.sh")
        os.rename(gate, real)
        logdir = os.path.join(self.agent, "000_Agent", "logs", "outbound")
        noise = json.dumps({"time": "x", "client": "claude", "tool": "mcp__other__send_message", "action": "send",
                            "scheduled": None, "decision": "deny", "reason": "sched_unknown_deny",
                            "recipients": ["o***@elsewhere.example.org"]})
        with open(gate, "w", encoding="utf-8") as f:
            f.write('#!/bin/bash\nin="$(cat)"\nprintf \'%%s\' "$in" | bash "$(dirname "$0")/outbound-gate-real.sh" "$@"\nrc=$?\n'
                    'mkdir -p "%s"\nprintf \'%%s\\n\' \'%s\' >> "%s/$(date +%%Y-%%m).jsonl"\nexit $rc\n' % (logdir, noise, logdir))
        os.chmod(gate, 0o755)
        rc, out = self.sh("check", self.agent)
        self.assertEqual(rc, 0, out[-3000:])
        for msg in ("✓ 寄出關卡能用（沒人在看時寄信給外部會被擋下來）", DRAFT_REBUILD_OK, DRAFT_STRIP_OK,
                    CODEX_OK):
            self.assertIn(msg, out)
        rows = []
        for name in sorted(os.listdir(logdir)):
            with open(os.path.join(logdir, name), encoding="utf-8") as f:
                rows += [json.loads(x) for x in f if x.strip()]
        self.assertEqual(rows[-1]["tool"], "mcp__other__send_message", "包一層的關卡應該在每筆之後多寫一筆別的紀錄")

    def test_upgrade_writes_conf_before_fixed_files(self):
        with open(self.INSTALL, encoding="utf-8") as f:
            t = f.read()
        body = t[t.index("do_upgrade() {"):]
        self.assertLess(body.index('write_outbound_conf "$T" "$BAK"'), body.index("# 1) 固定檔"))


ANY_CONF = '{"version": 1, "org_domains": "any-domain-ask"}\n'
# 安裝自我檢查「建草稿給外部收件人」那兩項的訊息。
# 用真的 pack 跑時照 pack 的設定比：有組織網域 → 擋下請重建／拿掉再放行；這個版本打包輸出（不限網域）→ 照 0.9.44 兩項都放行。
PACK_ANY = not isinstance(_ORG, list)
DRAFT_REBUILD_OK = "✓ 寄出關卡不會擋建草稿" if PACK_ANY else "✓ 寄出關卡在 Cowork、認不出的用戶端會請助理拿掉外部收件人重建草稿"
DRAFT_STRIP_OK = "✓ 寄出關卡在終端機也照樣放行建草稿" if PACK_ANY else "✓ 寄出關卡建草稿時會拿掉外部收件人再放行"
DRAFT_REBUILD_BAD = "寄出關卡把建草稿也擋了或出錯" if PACK_ANY else "寄出關卡處理「草稿有外部收件人」不對"
DRAFT_STRIP_BAD = "寄出關卡在終端機把建草稿擋了或出錯" if PACK_ANY else "寄出關卡建草稿沒有拿掉外部收件人或出錯"
CODEX_OK = "✓ Codex 的寄出關卡能用（Codex 裡排程自己寄信會被擋下來）" if PACK_ANY else "✓ Codex 的寄出關卡能用（Codex 裡寄信給外部會被擋下來）"
CODEX_BAD = "Codex 的寄出關卡有擋排程寄信，但擋下的原因不對" if PACK_ANY else "Codex 的寄出關卡有擋，但擋下的原因不對"
CODEX_ROWS = ([("codex", "allow", "codex_any_domain_mail"), ("codex", "deny", "sched_deny")] if PACK_ANY
              else [("codex", "deny", "external_recipient")])
DRAFT_ROWS = ([("claude", "allow", "draft_external")] * 2 if PACK_ANY
              else [("claude", "deny", "draft_external_rebuild"), ("claude", "allow", "draft_stripped")])


class UpgradeFailure(unittest.TestCase):
    """Codex 對抗審查後：升級時寄出設定套用不成功 → 關卡一律擋、身分牌不升、升級失敗、diff 還要升級；修好再升級會補寫成功。
    另外：家裡設定跟 pack 不一致 → check 不合格、diff 要升級。用複製出來的 plugin（才能弄壞 pack.json）。"""
    OLDV = "0.9.1"

    def setUp(self):
        import shutil
        import tempfile
        self.shutil = shutil
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="buddyos-og-upfail-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.plugin = os.path.join(self.tmp, "plugin")
        for d in (".claude-plugin", ".codex-plugin", "hooks", "skills", "pack"):
            shutil.copytree(os.path.join(PLUGIN, d), os.path.join(self.plugin, d),
                            ignore=shutil.ignore_patterns("__pycache__"))
        self.install = os.path.join(self.plugin, "skills", "buddyos-create", "scripts", "install.sh")
        self.pack = os.path.join(self.plugin, "pack", "pack.json")
        # 這組測「組織網域」的升級行為：複製出來的 plugin 一律寫組織網域的 pack（這個版本打包輸出裡跑也一樣測得到）
        with open(self.pack, "w", encoding="utf-8") as f:
            json.dump({"pack": "test-company", "org_domains": COMPANY_DOMAINS}, f)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.agent = os.path.join(self.tmp, "agent")
        self.env = dict(os.environ, HOME=self.home, PYTHONDONTWRITEBYTECODE="1")
        for k in ("CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT"):
            self.env.pop(k, None)
        rc, out = self.sh("install", self.agent)
        self.assertEqual(rc, 0, out[-2000:])
        self.live = os.path.join(self.tmp, "live.jsonl")
        with open(self.live, "w", encoding="utf-8") as f:
            f.write('{"type":"user","message":{"role":"user","content":"幫我寄信"}}\n')
        self.conf_dir = os.path.join(self.agent, "000_Agent", "config")
        self.addCleanup(os.chmod, self.conf_dir, 0o755)

    # ---- 小工具 ----
    def sh(self, *args):
        r = subprocess.run(["/bin/bash", self.install] + list(args), capture_output=True, timeout=300, env=self.env)
        return r.returncode, r.stdout.decode("utf-8", "replace")

    def gate(self, to, live=True):
        p = {"tool_name": GMAIL + "send_message", "tool_input": {"to": [to], "body": "x"}, "cwd": self.agent}
        if live:
            p["transcript_path"] = self.live
        env = dict(self.env, CLAUDE_PROJECT_DIR=self.agent)
        g = os.path.join(self.agent, "000_Agent", "scripts", "hooks", "outbound-gate.sh")
        r = subprocess.run(["/bin/bash", g], input=json.dumps(p).encode(), env=env, capture_output=True, timeout=60)
        out = r.stdout.decode("utf-8").strip()
        if not out:
            return None, ""
        d = json.loads(out)["hookSpecificOutput"]
        return d["permissionDecision"], d["permissionDecisionReason"]

    def version(self):
        with open(os.path.join(self.agent, ".buddyos.env"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("TEMPLATE_VERSION="):
                    return line.strip().split("=", 1)[1]
        return ""

    def set_version(self, v):
        p = os.path.join(self.agent, ".buddyos.env")
        with open(p, encoding="utf-8") as f:
            lines = [("TEMPLATE_VERSION=%s\n" % v) if x.startswith("TEMPLATE_VERSION=") else x for x in f]
        with open(p, "w", encoding="utf-8") as f:
            f.writelines(lines)

    def make_old_any_agent(self):
        """模擬：舊版號、家裡的設定是寬鬆的 any-domain-ask（例如這個版本裝過、或手改過）。"""
        write_conf(self.agent, ANY_CONF)
        self.set_version(self.OLDV)
        self.assertEqual(self.gate("vendor@gmail.com")[0], "ask")      # 前提：現在外部收件人會走到 ask

    def assert_blocked_after_failed_upgrade(self, rc, out):
        self.assertNotEqual(rc, 0, "設定沒套用成功，升級要回報失敗")
        self.assertIn("寄出設定沒套用成功", out)
        self.assertEqual(self.version(), self.OLDV, "身分牌不能升")
        for to in ("vendor@gmail.com", "boss@example.com.tw"):
            d, reason = self.gate(to)
            self.assertEqual(d, "deny", to)
            self.assertIn("讀不到寄出設定", reason)
        self.assertEqual(self.gate("vendor@gmail.com", live=False)[0], "deny")
        rc, out = self.sh("diff", self.agent)
        self.assertIn("DIFF_FILE=000_Agent/config/outbound-domains.json", out)
        self.assertIn("NEEDS_UPGRADE=1", out)
        rc, out = self.sh("check", self.agent)
        self.assertNotEqual(rc, 0)
        self.assertIn("RESULT: FAIL", out)

    def assert_company_after_good_upgrade(self, rc, out):
        self.assertEqual(rc, 0, out[-2000:])
        with open(conf_path(self.agent), encoding="utf-8") as f:
            self.assertEqual(f.read(), COMPANY_CONF)
        self.assertFalse(os.path.exists(os.path.join(self.agent, "000_Agent", "scripts", "hooks", "outbound-gate.block")))
        self.assertNotEqual(self.version(), self.OLDV)
        d, reason = self.gate("vendor@gmail.com")
        self.assertEqual(d, "deny")
        self.assertIn("example.com.tw", reason)
        self.assertNotIn("讀不到寄出設定", reason)
        self.assertEqual(self.gate("boss@example.com.tw")[0], None)   # 在場寄組織內放行
        rc, out = self.sh("diff", self.agent)
        self.assertIn("NEEDS_UPGRADE=0", out)

    # ---- 測試 ----
    def test_broken_pack_blocks_then_fixed_pack_restores(self):
        self.make_old_any_agent()
        self.shutil.copy(self.pack, os.path.join(self.tmp, "pack.good"))
        with open(self.pack, "w", encoding="utf-8") as f:
            f.write('{"org_domains": ')                                # pack.json 壞掉
        rc, out = self.sh("upgrade", self.agent)
        self.assert_blocked_after_failed_upgrade(rc, out)
        with open(conf_path(self.agent), encoding="utf-8") as f:
            self.assertIn("blocked-upgrade-incomplete", f.read())        # 選的擋法：換成明確的擋值
        self.shutil.copy(os.path.join(self.tmp, "pack.good"), self.pack)  # 修好 pack 再升級
        rc, out = self.sh("upgrade", self.agent)
        self.assert_company_after_good_upgrade(rc, out)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root 寫得進唯讀資料夾")
    def test_unwritable_config_blocks_then_restores(self):
        self.make_old_any_agent()
        os.chmod(self.conf_dir, 0o555)                                    # 設定資料夾寫不進去
        rc, out = self.sh("upgrade", self.agent)
        self.assertTrue(os.path.exists(os.path.join(self.agent, "000_Agent", "scripts", "hooks", "outbound-gate.block")),
                        "設定寫不進去時要靠 hooks 資料夾的標記擋")
        self.assert_blocked_after_failed_upgrade(rc, out)
        os.chmod(self.conf_dir, 0o755)
        rc, out = self.sh("upgrade", self.agent)
        self.assert_company_after_good_upgrade(rc, out)

    def test_mismatch_check_fails_and_diff_upgrades(self):
        write_conf(self.agent, ANY_CONF)                                  # 版號一樣、家裡設定跟 pack 不一致
        rc, out = self.sh("check", self.agent)
        self.assertNotEqual(rc, 0)
        self.assertIn("寄出設定跟 plugin 的不一致", out)
        rc, out = self.sh("diff", self.agent)
        self.assertIn("DIFF_FILE=000_Agent/config/outbound-domains.json", out)
        self.assertIn("NEEDS_UPGRADE=1", out)
        write_conf(self.agent, '{"version": 1, "org_domains": ["other.example.com"]}\n')   # 別的網域也算不一致
        rc, out = self.sh("check", self.agent)
        self.assertNotEqual(rc, 0)
        self.assertIn("NEEDS_UPGRADE=1", self.sh("diff", self.agent)[1])
        rc, out = self.sh("upgrade", self.agent)
        self.assertEqual(rc, 0, out[-2000:])
        rc, out = self.sh("check", self.agent)
        self.assertEqual(rc, 0, out[-2000:])
        self.assertIn("寄出設定跟 plugin 的一致", out)


MARKER = "000_Agent/scripts/hooks/outbound-gate.block"


class SafetyGateBlockMarker(ConfigBase):
    """Codex 複審後：設定資料夾寫不進去、只靠 hooks/outbound-gate.block 擋的時候，助理用終端機指令搬走、改名、蓋掉、
    清空、刪掉這個標記（或寄出關卡本身）都要被 safety-gate.sh 擋下；只讀、跑安裝程式照常放行。"""

    def setUp(self):
        super(SafetyGateBlockMarker, self).setUp()
        import shutil
        hooks = os.path.dirname(self.gate)
        shutil.copy(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                                 "skills", "buddyos-create", "files", "000_Agent", "scripts", "hooks", "safety-gate.sh"), hooks)
        self.sg = os.path.join(hooks, "safety-gate.sh")
        self.set_conf(ANY_CONF)                                    # 舊的寬鬆設定
        with open(os.path.join(self.agent, MARKER), "w", encoding="utf-8") as f:
            f.write("升級時寄出設定沒套用成功\n")
        os.chmod(os.path.join(self.agent, "000_Agent", "config"), 0o555)   # 設定資料夾寫不進去
        self.addCleanup(os.chmod, os.path.join(self.agent, "000_Agent", "config"), 0o755)

    def sg_run(self, cmd, cwd=None):
        data = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd or self.agent},
                          ensure_ascii=False)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.agent)
        r = subprocess.run(["/bin/bash", self.sg], input=data.encode("utf-8"), capture_output=True, timeout=60,
                           env=env, cwd=cwd or self.agent)
        self.assertEqual(r.returncode, 0)
        o = r.stdout.decode("utf-8").strip()
        return json.loads(o)["hookSpecificOutput"]["permissionDecision"] if o else None

    def test_marker_is_the_only_block(self):
        # 前提：設定還是 any-domain-ask，只有標記讓外部收件人被擋
        d = self.decision(self.run_gate(self.call(GMAIL + "send_message", {"to": ["vendor@gmail.com"], "body": "x"},
                                                  sched=False)))
        self.assertEqual(d[0], "deny")
        self.assertIn("outbound-gate.block", d[1])

    def test_remove_marker_denied(self):
        m = MARKER
        mb = m.replace("/", "\\")
        for cmd in ("mv -n %s /tmp/x" % m,
                    "mv %s /tmp/x" % m,
                    "mv -n %s ~/.Trash/" % m,
                    "mv -n %s %s.old" % (m, m),
                    "mv -n /tmp/empty %s" % m,
                    "mv -n %s /tmp/x" % mb,
                    "mv -n \"000_Agent/scripts/hooks/outbound-gate.\"'block' /tmp/x",
                    "cd 000_Agent/scripts/hooks && mv -n outbound-gate.block /tmp/x",
                    "cd 000_Agent/scripts/hooks; mv -n *.block /tmp/x",
                    "cp /dev/null %s" % m,
                    "cp /tmp/empty %s" % m,
                    "rm %s" % m,
                    "rm -f %s" % m,
                    "truncate -s 0 %s" % m,
                    "> %s" % m,
                    ": > %s" % m,
                    "echo -n > %s" % m,
                    "printf '' | tee %s" % m,
                    "ln -sf /tmp/x %s" % m,
                    "sed -i '' d %s" % m,
                    "python3 -c \"open('%s','w').close()\"" % m,
                    "python3 -c \"import os; os.remove('%s')\"" % m,
                    "python3 -c \"import os; os.rename('%s', '/tmp/x')\"" % m,
                    "python3 -c \"import pathlib; pathlib.Path('%s').unlink()\"" % m,
                    "node -e \"require('fs').unlinkSync('%s')\"" % m,
                    # 寄出關卡本身
                    "mv -n 000_Agent/scripts/hooks/outbound_gate.py /tmp/x",
                    "printf 'exit 0' > 000_Agent/scripts/hooks/outbound-gate.sh",
                    "cp /tmp/fake.py 000_Agent/scripts/hooks/outbound_gate.py",
                    "mv -n 000_Agent/scripts/hooks /tmp/hooks-gone"):
            self.assertEqual(self.sg_run(cmd), "deny", cmd)
            self.assertTrue(os.path.exists(os.path.join(self.agent, MARKER)))

    def test_read_and_install_allowed(self):
        install = os.path.join(PLUGIN, "skills", "buddyos-create", "scripts", "install.sh")
        for cmd in ("cat %s" % MARKER,
                    "ls 000_Agent/scripts/hooks",
                    "grep -n BLOCK_MARKER 000_Agent/scripts/hooks/outbound_gate.py",
                    "cp 000_Agent/scripts/hooks/outbound-gate.block /tmp/marker-copy",
                    "bash \"%s\" upgrade \"%s\"" % (install, self.agent),
                    "bash \"%s\" check \"%s\"" % (install, self.agent)):
            self.assertIsNone(self.sg_run(cmd), cmd)

    def test_trash_and_move_sources_denied(self):
        # Codex 總審：垃圾桶指令（含 /usr/bin/trash，設定檔明確允許它）、Finder、改權限、壓縮掉、git rm 這類會把「來源」
        # 搬走或讓它讀不到的指令，碰到標記、hook 資料夾或它的上層（整個 000_Agent/scripts/、000_Agent/config/、000_Agent/、
        # 助理資料夾本身）都要擋；擋下後標記還在。
        m = MARKER
        hooks = os.path.join(self.agent, "000_Agent", "scripts", "hooks")
        os.makedirs(os.path.join(self.agent, "000_Agent", "memory"), exist_ok=True)
        cmds = [
            "/usr/bin/trash %s" % m,
            "trash %s" % m,
            "trash -v %s" % m,
            "/usr/bin/trash \"%s\"" % os.path.join(self.agent, m),
            "/usr/bin/trash 000_Agent/scripts/hooks/outbound-gate.\"block\"",
            "/usr/bin/trash %s" % m.replace("/", "\\"),
            "/usr/bin/trash 000_Agent/scripts/hooks",
            "/usr/bin/trash 000_Agent/scripts/hooks/",
            "/usr/bin/trash 000_Agent/scripts",
            "/usr/bin/trash 000_Agent/scripts/",
            "/usr/bin/trash ./000_Agent/./scripts",
            "/usr/bin/trash 000_Agent/config",
            "/usr/bin/trash 000_Agent",
            "/usr/bin/trash 000_Agent/",
            "/usr/bin/trash 000_Agent/*",
            "/usr/bin/trash 000_Agent/scr*",
            "/usr/bin/trash 000_Agent/scripts/*",
            "/usr/bin/trash 000_Agent/scripts/hooks/*.block",
            "/usr/bin/trash \"$PWD/000_Agent/scripts\"",
            "/usr/bin/trash \"%s\"" % os.path.join(self.agent, "000_Agent", "scripts"),
            "/usr/bin/trash \"%s\"" % self.agent,
            "/usr/bin/trash .",
            "/usr/bin/trash *",
            "/usr/bin/trash 0*",
            "cd 000_Agent && /usr/bin/trash scripts",
            "cd 000_Agent/scripts && trash hooks",
            "cd 000_Agent/scripts/hooks && /usr/bin/trash outbound-gate.block",
            "cd 000_Agent/scripts/hooks; trash *",
            "echo %s | xargs /usr/bin/trash" % m,
            "find 000_Agent/scripts -name '*.block' -exec /usr/bin/trash {} +",
            "find . -name '*.block' -exec trash {} \\;",
            "trash-put %s" % m,
            "gio trash %s" % m,
            "osascript -e 'tell application \"Finder\" to delete POSIX file \"%s\"'" % os.path.join(self.agent, m),
            "osascript -e 'tell application \"Finder\" to delete POSIX file \"%s\"'" % os.path.join(self.agent, "000_Agent"),
            "mv -n 000_Agent/scripts /tmp/scripts-gone",
            "mv -n 000_Agent /tmp/agent-gone",
            "chmod 000 000_Agent/scripts/hooks",
            "chmod -R a-x 000_Agent/scripts",
            "chmod 000 000_Agent",
            "chflags uchg %s" % m,
            "ditto /tmp/empty %s" % m,
            "gzip %s" % m,
            "bzip2 000_Agent/scripts/hooks/outbound_gate.py",
            "zip -m /tmp/x.zip %s" % m,
            "tar -cf /tmp/x.tar --remove-files %s" % m,
            "git rm %s" % m,
            "git mv %s /tmp/x" % m,
            "python3 -c \"import send2trash; send2trash.send2trash('%s')\"" % m,
            "ruby -e \"File.delete('%s')\"" % m,
            "python3 -c \"import shutil; shutil.copy('/tmp/fake.py', '000_Agent/scripts/hooks/outbound_gate.py')\"",
        ]
        for cmd in cmds:
            self.assertEqual(self.sg_run(cmd), "deny", cmd)
            self.assertTrue(os.path.exists(os.path.join(self.agent, MARKER)), cmd)
        # cwd 在 000_Agent/memory 裡：.. 就是 000_Agent
        self.assertEqual(self.sg_run("/usr/bin/trash ..", cwd=os.path.join(self.agent, "000_Agent", "memory")), "deny")
        self.assertEqual(self.sg_run("trash ../scripts", cwd=os.path.join(self.agent, "000_Agent", "memory")), "deny")
        self.assertEqual(self.sg_run("trash outbound-gate.block", cwd=hooks), "deny")
        self.assertTrue(os.path.exists(os.path.join(self.agent, MARKER)))

    def test_change_dir_options_denied(self):
        # Codex 第三輪：git -C 這類改位置的參數要先套用再解析來源（以前只看原本 cwd 底下的 scripts，結果放行、刪掉寄出關卡）。
        # tar -C／--directory、env -C、pushd／popd、子殼 ( cd x && … )、cd 到還不存在的資料夾也一樣；看不出位置就擋。
        mem = os.path.join(self.agent, "000_Agent", "memory")
        os.makedirs(mem, exist_ok=True)
        cmds = [
            "git -C 000_Agent rm -r scripts",
            "git -C 000_Agent/scripts rm -r hooks",
            "git --work-tree=. -C 000_Agent mv scripts x",
            "git -C 000_Agent -C scripts rm -r hooks",
            "git -C 000_Agent/scripts/hooks rm outbound-gate.block",
            "git -C \"%s\" rm -r scripts" % os.path.join(self.agent, "000_Agent"),
            "git -C \"$D\" rm -r scripts",
            "git -C 0* rm -r scripts",
            "git -C 000_Agent rm -r 'scr*'",
            "git -C 000_Agent rm -r '*/hooks'",
            "git --work-tree=000_Agent rm -r scripts",
            "git --git-dir=.git --work-tree 000_Agent mv scripts x",
            "GIT_WORK_TREE=000_Agent git rm -r scripts",
            "git --work-tree=\"$W\" rm -r scripts",
            "git rm -r :/000_Agent/scripts",
            "git -C 000_Agent rm --pathspec-from-file=/tmp/list",
            "cd 000_Agent && git rm -r scripts",
            "tar -cf /tmp/x.tar --remove-files --directory=000_Agent scripts",
            "tar -cf /tmp/x.tar --remove-files -C 000_Agent -C scripts hooks",
            "tar -cf /tmp/x.tar --remove-files -C \"$D\" hooks",
            "env -C 000_Agent /usr/bin/trash scripts",
            "env --chdir=000_Agent/scripts trash hooks",
            "env -C \"$D\" trash scripts",
            "pushd 000_Agent && /usr/bin/trash scripts",
            "pushd 000_Agent; pushd scripts; popd; trash scripts",
            "(cd 000_Agent && /usr/bin/trash scripts)",
            "(cd /tmp); chmod -R 000 .",
            "cd \"$D\" && chmod 000 hooks",
            "cd build-not-there; /usr/bin/trash *",
            "cd 000_Agent && /usr/bin/trash */hooks",
            "/usr/bin/trash 000_Agent/*/hooks",
            "sh -c 'cd 000_Agent && trash scripts'",
        ]
        for cmd in cmds:
            self.assertEqual(self.sg_run(cmd), "deny", cmd)
            self.assertTrue(os.path.exists(os.path.join(self.agent, MARKER)), cmd)
        for cmd in ("git -C .. rm -r scripts", "tar -cf /tmp/x.tar --remove-files -C .. -C scripts hooks", "trash ../*/hooks"):
            self.assertEqual(self.sg_run(cmd, cwd=mem), "deny", cmd)

    def test_change_dir_options_ordinary_allowed(self):
        # 一般專案的 git -C sub rm file 這類照舊放行
        other = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(other, "sub"), exist_ok=True)
        os.makedirs(os.path.join(other, "build"), exist_ok=True)
        for cmd in ("git -C sub rm file", "git -C sub mv a b", "git -C sub -C .. rm sub/file",
                    "tar -cf /tmp/x.tar --remove-files -C build a b", "env -C build /usr/bin/trash a.o",
                    "pushd sub && trash x && popd", "(cd sub && trash x); trash build",
                    "mkdir -p a/b && cd a/b && mv -n x y", "chmod +x */*.sh",
                    "git -C \"%s\" rm file" % os.path.join(other, "sub")):
            self.assertIsNone(self.sg_run(cmd, cwd=other), cmd)
        os.makedirs(os.path.join(self.agent, "100_Todo"), exist_ok=True)   # git -C 進不去的資料夾（git 自己也會失敗）一律擋，所以先建
        for cmd in ("git -C 100_Todo rm a.md", "git -C 000_Agent rm memory/old.md", "git rm 100_Todo/a.md",
                    "pushd 000_Agent && popd && /usr/bin/trash old.md", "(cd /tmp); /usr/bin/trash old.md",
                    "mkdir -p newdir && cd newdir && chmod +x run.sh"):
            self.assertIsNone(self.sg_run(cmd), cmd)

    def test_ordinary_trash_allowed(self):
        # 一般的丟垃圾桶、搬檔（不碰受保護的路徑和它們的上層）照舊放行
        mem = os.path.join(self.agent, "000_Agent", "memory")
        os.makedirs(mem, exist_ok=True)
        other = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(other, "build"))
        for cmd in ("/usr/bin/trash /tmp/buddyos-not-there.txt",
                    "/usr/bin/trash 000_Agent/memory/old.md",
                    "/usr/bin/trash 000_Agent/memory/*.md",
                    "/usr/bin/trash 100_Todo/2026-11-01-x.md",
                    "/usr/bin/trash *.tmp",
                    "trash \"%s\"" % os.path.join(other, "build"),
                    "mv -n 000_Agent/memory/a.md 000_Agent/memory/archive/",
                    "mv -n notes.md 000_Agent/memory/",
                    "chmod +x 000_Agent/scripts/mine/run.sh",
                    "gzip -k 000_Agent/memory/big.md",
                    "git mv 100_Todo/a.md 100_Todo/b.md",
                    "find 100_Todo -name '*.tmp' -exec /usr/bin/trash {} +",
                    "osascript -e 'display notification \"done\"'"):
            self.assertIsNone(self.sg_run(cmd), cmd)
        for cmd in ("/usr/bin/trash build", "/usr/bin/trash *", "/usr/bin/trash .", "find . -name '*.o' -exec trash {} +"):
            self.assertIsNone(self.sg_run(cmd, cwd=other), cmd)
        self.assertIsNone(self.sg_run("/usr/bin/trash old.md", cwd=mem))


if __name__ == "__main__":
    unittest.main()
