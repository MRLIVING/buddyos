# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# pytest 共用設定（第一次在 windows-latest 跑 CI 後加的）。只影響「測試程式自己」，不改產品程式的環境變數或行為。
#
# 1. Windows：測試叫的 bash 換成 Git Bash
#    測試用 subprocess 跑 "/bin/bash"、"bash" 去驗 plugin 的 .sh。Windows 上 "/bin/bash" 不存在，"bash" 又會先找到
#    System32\bash.exe（WSL 的啟動器）。使用者電腦上這些 .sh 是 Claude Code 用 Git Bash 跑的，所以測試也用 Git Bash。
#    只換「要跑哪支 bash」，參數、環境、腳本內容都不動。
# 2. Windows：測試讀寫子程序的文字一律用 UTF-8
#    測試用 text=True 卻沒寫 encoding，Windows CI 預設用 cp1252 解，碰到中文就在讀取執行緒出錯、拿到的輸出變成 None
#    （第 4 輪約 210 項失敗是這個）。這裡只在「測試沒指定 encoding」時補 encoding="utf-8"，只管測試這端怎麼讀寫，
#    不設 PYTHONUTF8、PYTHONIOENCODING 這類會傳給子程序的變數：產品程式在 Windows 印字會不會出錯，照樣測得到。
# 3. 失敗時多印診斷（各平台都有）
#    - 這一項跑過的子程序（subprocess.run）的指令、結束碼、stderr 完整附在失敗報告裡（寄出關卡在 codex 模式會把錯誤原因印在 stderr）。
#    - send_ticket.check 把例外吞掉、只回 error:<類別名>：這裡在它回 error: 的當下記下那個例外的完整 traceback，附在失敗報告裡。
#    只是多印，不改任何一項的結果。
import os
import shutil
import subprocess
import sys
import traceback

import pytest

_DIAG = []  # 這一項跑過的子程序：(指令, 結束碼, stderr)
_SWALLOWED = []  # send_ticket 吞掉的例外 traceback

if os.name == "nt":
    def _git_bash():
        git = shutil.which("git")
        if git:
            root = os.path.dirname(os.path.dirname(os.path.realpath(git)))  # ...\Git\cmd\git.exe → ...\Git
            for rel in (("bin", "bash.exe"), ("usr", "bin", "bash.exe")):
                p = os.path.join(root, *rel)
                if os.path.isfile(p):
                    return p
        p = shutil.which("bash")
        if p and "system32" not in p.lower():
            return p
        return None

    _BASH = _git_bash()
    _SHELLS = {"/bin/bash", "bash", "/usr/bin/bash", "/bin/sh", "sh", "/usr/bin/sh"}
    _Popen = subprocess.Popen

    class _WinTestPopen(_Popen):
        def __init__(self, args, *a, **kw):
            if _BASH and isinstance(args, (list, tuple)) and args and isinstance(args[0], str) and args[0] in _SHELLS:
                args = [_BASH, *args[1:]]
            if (kw.get("text") or kw.get("universal_newlines")) and kw.get("encoding") is None:
                kw["encoding"] = "utf-8"
            super().__init__(args, *a, **kw)

    subprocess.Popen = _WinTestPopen

_run = subprocess.run


def _diag_run(*a, **kw):
    r = _run(*a, **kw)
    try:
        err = r.stderr
        if isinstance(err, bytes):
            err = err.decode("utf-8", "replace")
        cmd = r.args if isinstance(r.args, str) else " ".join(str(x) for x in r.args)
        _DIAG.append((cmd[:300], r.returncode, err or ""))
    except Exception:
        pass
    return r


subprocess.run = _diag_run


@pytest.fixture(autouse=True)
def _diag_reset():
    _DIAG.clear()
    _SWALLOWED.clear()
    st = sys.modules.get("send_ticket")
    orig = getattr(st, "_fail", None) if st else None
    if orig is not None:
        def _fail(why, _orig=orig):
            if isinstance(why, str) and why.startswith("error:") and sys.exc_info()[0] is not None:
                _SWALLOWED.append(traceback.format_exc())
            return _orig(why)
        st._fail = _fail
    yield
    if orig is not None:
        st._fail = orig


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when != "call" or not rep.failed:
        return
    if _SWALLOWED:
        rep.sections.append(("診斷：send_ticket 吞掉的例外", "\n".join(_SWALLOWED)))
    if _DIAG:
        lines = []
        for cmd, rc, err in _DIAG:
            lines.append("$ %s\n結束碼 %s\n%s" % (cmd, rc, err.rstrip() or "（stderr 沒有內容）"))
        rep.sections.append(("診斷：這一項跑過的子程序 stderr", "\n\n".join(lines)))
