# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""共用 Python 探測、升級檢查與安裝入口的回歸測試；只在暫存目錄操作。"""
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[2]  # plugins/buddyos
SKILLS = PLUGIN / 'skills'
HELPER = SKILLS / 'buddyos-preflight/scripts/python.sh'
INSTALL = SKILLS / 'buddyos-create/scripts/install.sh'
INSPECT = SKILLS / 'buddyos-upgrade/scripts/inspect.sh'
REAL = shlex.quote(sys.executable)


class PythonPreflight(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='buddyos-python-')
        self.base = Path(self.tmp.name)
        self.bin = self.base / 'bin'
        self.bin.mkdir()
        self.home = self.base / 'home'
        self.home.mkdir()
        self.env = dict(os.environ, PATH=str(self.bin) + ':/usr/bin:/bin',
                        HOME=str(self.home), CODEX_HOME=str(self.home / '.codex'),
                        GIT_CONFIG_NOSYSTEM='1')
        self.write('uname', 'printf "MINGW64_NT-10.0\\n"\n')
        for name in ('python3', 'python', 'py'):
            self.write(name, 'exit 1\n')

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, body):
        p = self.bin / name
        p.write_text('#!/bin/bash\n' + body, encoding='utf-8')
        p.chmod(0o755)

    def working(self, name):
        prefix = ''
        if name == 'py':
            prefix = '[ "$1" = -3 ] || exit 7\nshift\n'
        self.write(name, prefix +
                   '[ "$PYTHON_MANAGER_AUTOMATIC_INSTALL" = false ] || exit 8\n'
                   '[ -z "${PYLAUNCHER_ALLOW_INSTALL+x}" ] || exit 9\n' +
                   'exec ' + REAL + ' "$@"\n')

    def run_script(self, script, *args):
        return subprocess.run(['/bin/bash', str(script), *map(str, args)],
                              env=self.env, cwd=self.base, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)

    def test_windows_py3_and_no_automatic_install(self):
        self.working('py')
        self.env['PYLAUNCHER_ALLOW_INSTALL'] = '1'
        r = self.run_script(HELPER, 'check')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('|py -3|', r.stdout)

    def test_python_fallback_and_run_preserves_arguments(self):
        self.working('python')
        r = self.run_script(HELPER, 'run', '-c', 'import sys;print(sys.argv[1])', '空白 path')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), '空白 path')

    def test_python3_fallback(self):
        self.working('python3')
        r = self.run_script(HELPER, 'check')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('|python3|', r.stdout)

    def test_version_string_without_executing_probe_is_not_success(self):
        self.write('py', 'printf "Python 3.12.0\\n"\n')
        r = self.run_script(HELPER, 'check')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('PYTHON=missing', r.stderr)

    def test_python_too_old_rejected(self):
        self.write('python', 'exec ' + REAL + ' -c '
                   + shlex.quote('import sys; sys.version_info=(3,6,9);exec(sys.argv[1])')
                   + ' "$2"\n')
        self.assertNotEqual(self.run_script(HELPER, 'check').returncode, 0)

    def test_probe_failure_can_fall_back(self):
        self.write('py', 'exit 23\n')
        self.working('python')
        self.assertEqual(self.run_script(HELPER, 'check').returncode, 0)

    def test_missing_blocks_inspect_and_install_before_writes(self):
        r = self.run_script(INSPECT, self.base / 'agent')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('ERROR=no-python', r.stdout)
        self.assertNotIn('SELF=', r.stdout)
        r = self.run_script(INSTALL, 'install', self.base / 'agent')
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.base / 'agent').exists())
        r = self.run_script(INSTALL, 'upgrade', self.base / 'agent')
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.base / 'agent').exists())
        r = self.run_script(INSTALL, 'check', self.base / 'agent')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('RESULT: FAIL', r.stderr)
        self.assertNotIn('RESULT: OK', r.stdout)

    def test_inspect_with_only_py(self):
        self.working('py')
        r = self.run_script(INSPECT, self.base / 'agent')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('SELF=buddyos|', r.stdout)
        self.assertIn('FOLDER_STATE=missing', r.stdout)

    def test_install_with_only_python_builds_index(self):
        self.working('python')
        agent = self.base / 'agent with space'
        r = self.run_script(INSTALL, 'install', agent)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((agent / '100_Todo/todo總表.md').is_file())
        self.assertIn('RESULT: OK', r.stdout)

    def test_program_startup_failure_is_not_pass(self):
        self.write('python', 'if [ "$1" = -c ]; then exec ' + REAL + ' "$@"; fi\nexit 24\n')
        r = self.run_script(HELPER, 'check')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('PYTHON=broken', r.stderr)

    def test_mac_developer_stub_skipped_without_launch(self):
        self.working('python')
        self.write('uname', 'printf "Darwin\\n"\n')
        self.write('xcode-select', 'exit 1\n')
        marker = self.base / 'stub-was-called'
        self.write('python3', 'touch ' + shlex.quote(str(marker)) + '\nexit 1\n')
        code = '''source "$1"
command() {
  if [ "$1" = -v ] && [ "$2" = python3 ]; then printf '/usr/bin/python3\\n'
  else builtin command "$@"; fi
}
buddyos_python_detect || exit 1
printf '%s\\n' "${BUDDYOS_PYTHON_CMD[*]}"
'''
        r = subprocess.run(['/bin/bash', '-c', code, 'test', str(HELPER)],
                           env=self.env, text=True, capture_output=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), 'python')
        self.assertFalse(marker.exists())

    def test_windows_store_alias_skipped_without_launch(self):
        self.working('python3')
        marker = self.base / 'store-was-called'
        self.write('python', 'touch ' + shlex.quote(str(marker)) + '\nexit 1\n')
        code = '''source "$1"
command() {
  if [ "$1" = -v ] && [ "$2" = python ]; then printf '/c/Users/test/AppData/Local/Microsoft/WindowsApps/python.exe\\n'
  else builtin command "$@"; fi
}
buddyos_python_detect || exit 1
printf '%s\\n' "${BUDDYOS_PYTHON_CMD[*]}"
'''
        r = subprocess.run(['/bin/bash', '-c', code, 'test', str(HELPER)],
                           env=self.env, text=True, capture_output=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), 'python3')
        self.assertFalse(marker.exists())

    def run_with_resolved(self, name, path, tail='buddyos_python_detect || { printf "FAIL|%s\\n" "$BUDDYOS_PYTHON_STORE"; exit 1; }\nprintf "%s\\n" "${BUDDYOS_PYTHON_CMD[*]}"\n'):
        """假裝 command -v <name> 找到 <path>（模擬 Windows 路徑），其他照常。"""
        code = 'source "$1"\ncommand() {\n  if [ "$1" = -v ] && [ "$2" = ' + name + ' ]; then printf \'%s\\n\' ' + shlex.quote(path) + '\n  else builtin command "$@"; fi\n}\n' + tail
        return subprocess.run(['/bin/bash', '-c', code, 'test', str(HELPER)],
                              env=self.env, text=True, capture_output=True, timeout=20)

    def test_windows_store_py_is_probed_not_skipped(self):
        """R6 審查：照健檢裝的 Python Install Manager（商店版）py 在 WindowsApps；不跳過，照樣探測、能用就選。"""
        self.working('py')
        r = self.run_with_resolved('py', '/c/Users/test/AppData/Local/Microsoft/WindowsApps/py.exe')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), 'py -3')

    def test_store_shortcuts_unusable_reports_store(self):
        """R6 審查：WindowsApps 的 python 捷徑被跳過、其他都不能用 → 記下有 Store 版，check 多印一句。"""
        r = self.run_with_resolved('python', '/c/Users/test/AppData/Local/Microsoft/WindowsApps/python.exe')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), 'FAIL|/c/Users/test/AppData/Local/Microsoft/WindowsApps/python.exe')
        r = self.run_with_resolved('python', '/c/Users/test/AppData/Local/Microsoft/WindowsApps/python.exe',
                                   tail='bash "$1" check\n')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('PYTHON=missing', r.stderr)

    def test_crlf_probe_output_is_stripped(self):
        """R6 審查：Windows Python 輸出到管線是 CRLF；版本、執行檔尾巴不能帶 \\r。"""
        self.write('python', 'if [ "$1" = -c ]; then ' + REAL + ' "$@" | sed "s/\\$/$(printf \'\\r\')/"; exit "${PIPESTATUS[0]}"; fi\nexec ' + REAL + ' "$@"\n')
        r = subprocess.run(['/bin/bash', str(HELPER), 'check'], env=self.env, cwd=self.base,
                           capture_output=True, timeout=60)   # 用 bytes：text 模式會把 \r\n 換成 \n，看不出來
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(b'\r', r.stdout)
        self.assertTrue(r.stdout.rstrip(b'\n').endswith(('|' + sys.executable).encode()), repr(r.stdout))

    def test_crlf_py_launcher_falls_back_to_real_executable(self):
        """R6 審查：py -3 探測輸出帶 \\r、範本程式跑不動 → sys.executable 去掉 \\r 後照樣能改用。"""
        self.write('py', '[ "$1" = -3 ] || exit 7\nshift\nif [ "$1" = -c ]; then ' + REAL + ' "$@" | sed "s/\\$/$(printf \'\\r\')/"; exit "${PIPESTATUS[0]}"; fi\nexit 24\n')
        r = self.run_script(HELPER, 'check')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('|' + sys.executable + '|', r.stdout)
        self.assertNotIn('\r', r.stdout)

    def test_program_failure_tries_next_candidate(self):
        """R6：python 能跑探測、跑不動範本程式 → 不判 broken，試下一個 python3。"""
        self.write('python', 'if [ "$1" = -c ]; then exec ' + REAL + ' "$@"; fi\nexit 24\n')
        self.working('python3')
        r = self.run_script(HELPER, 'check')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('|python3|', r.stdout)

    def test_py_launcher_program_failure_uses_real_executable(self):
        """R6：py -3 能跑探測、跑不動範本程式 → 改用它回報的 sys.executable 真實路徑。"""
        self.write('py', '[ "$1" = -3 ] || exit 7\nshift\nif [ "$1" = -c ]; then exec ' + REAL + ' "$@"; fi\nexit 24\n')
        r = self.run_script(HELPER, 'check')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('PYTHON=ok|', r.stdout)
        self.assertNotIn('|py -3|', r.stdout)
        self.assertIn('|' + sys.executable + '|', r.stdout)

    def test_inspect_finds_windows_desktop_extension(self):
        """R3：Windows 也找 %APPDATA%\\Claude、%LOCALAPPDATA%\\Claude-Data\\claude_* 的擴充，用 manifest name 認。"""
        import json
        self.working('py')
        roaming, local = self.base / 'Roaming', self.base / 'Local'
        self.env.update(APPDATA=str(roaming), LOCALAPPDATA=str(local))
        app = local / 'Claude-Data' / 'claude_pzs8sxrjxfjjc'
        ext = app / 'Claude Extensions' / 'ant.dir.ant.0x2b8c2fb.buddyos-mcp'
        ext.mkdir(parents=True)
        (ext / 'manifest.json').write_text(json.dumps({'name': 'buddyos-mcp', 'version': '0.7.1'}))
        other = roaming / 'Claude' / 'Claude Extensions' / 'local.unpacked.renamed'
        other.mkdir(parents=True)
        (other / 'manifest.json').write_text(json.dumps({'name': 'buddyos-mcp', 'version': '0.6.0'}))
        decoy = roaming / 'Claude' / 'Claude Extensions' / 'x.buddyos-mcp-lookalike'
        decoy.mkdir(parents=True)
        (decoy / 'manifest.json').write_text(json.dumps({'name': 'something-else', 'version': '9.9.9'}))
        st = app / 'Claude Extensions Settings'
        st.mkdir(parents=True)
        (st / 'ant.dir.ant.0x2b8c2fb.buddyos-mcp.json').write_text(json.dumps({'isEnabled': True}))
        r = self.run_script(INSPECT, self.base / 'agent')
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = [l for l in r.stdout.splitlines() if l.startswith('DESKTOP_EXT=')]
        self.assertEqual(len(lines), 2, r.stdout)
        self.assertIn('DESKTOP_EXT=ant.dir.ant.0x2b8c2fb.buddyos-mcp|0.7.1|on|', r.stdout)
        self.assertIn('DESKTOP_EXT=local.unpacked.renamed|0.6.0|unknown|', r.stdout)
        self.assertNotIn('9.9.9', r.stdout)

    def test_inspect_finds_windows_store_claude_extension(self):
        """R3 審查：Store 版 Claude 的位置 %LOCALAPPDATA%\\Packages\\Claude*\\LocalCache\\Roaming\\Claude 也找。"""
        import json
        self.working('py')
        local = self.base / 'Local'
        self.env.update(APPDATA=str(self.base / 'Roaming'), LOCALAPPDATA=str(local))
        app = local / 'Packages' / 'Claude_pzs8sxrjxfjjc' / 'LocalCache' / 'Roaming' / 'Claude'
        ext = app / 'Claude Extensions' / 'ant.dir.ant.0x2b8c2fb.buddyos-mcp'
        ext.mkdir(parents=True)
        (ext / 'manifest.json').write_text(json.dumps({'name': 'buddyos-mcp', 'version': '0.7.1'}))
        r = self.run_script(INSPECT, self.base / 'agent')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('DESKTOP_EXT=ant.dir.ant.0x2b8c2fb.buddyos-mcp|0.7.1|unknown|', r.stdout)

    def test_inspect_mac_unreadable_manifest_keeps_folder_name_match(self):
        """R3 審查：Mac 舊行為——資料夾名有 buddyos-mcp 但 manifest 讀不到 → 照舊列出、版本 unknown，不是 none。"""
        self.working('python3')
        self.write('uname', 'printf "Darwin\\n"\n')
        ext = self.home / 'Library' / 'Application Support' / 'Claude' / 'Claude Extensions' / 'ant.dir.ant.x.buddyos-mcp'
        ext.mkdir(parents=True)
        (ext / 'manifest.json').write_text('{壞掉的 json', encoding='utf-8')
        r = self.run_script(INSPECT, self.base / 'agent')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('DESKTOP_EXT=ant.dir.ant.x.buddyos-mcp|unknown|', r.stdout)
        self.assertNotIn('DESKTOP_EXT=none', r.stdout)

    def test_inspect_windows_without_extension_says_none(self):
        self.working('py')
        self.env.update(APPDATA=str(self.base / 'Roaming'), LOCALAPPDATA=str(self.base / 'Local'))
        r = self.run_script(INSPECT, self.base / 'agent')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('DESKTOP_EXT=none（', r.stdout)
        self.assertNotIn('DESKTOP_EXT=unknown', r.stdout)

    # ---- SYNCED：同一個 plugin 的新舊同步世代只算一份（2026-12-08 實例：buddyos-dev／buddyos-dev~g2 同 id，誤報同時開著）----
    def synced(self, folder, version, sid, mtime, acct='acct_1', name='buddyos'):
        import json
        base = self.home / '.claude' / 'plugins' / 'synced' / acct
        d = base / folder
        (d / '.claude-plugin').mkdir(parents=True)
        (d / '.claude-plugin' / 'plugin.json').write_text(json.dumps({'name': name, 'version': version}))
        if sid is not None:
            (base / (folder + '.meta.json')).write_text(json.dumps({
                'server_plugin_id': sid, 'marketplace_name': 'My Uploads', 'installation_preference': 'available'}))
        os.utime(d, (mtime, mtime))

    def synced_lines(self):
        r = self.run_script(INSPECT, self.base / 'agent')
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        return ([l for l in lines if l.startswith('SYNCED=')],
                [l for l in lines if l.startswith('SYNCED_OLD=')], r.stdout)

    def test_synced_same_id_old_generation_in_g2_counts_once(self):
        """同 id 兩世代、舊的在 ~g2（12/8 實例那種）：只算一份新的，舊的另列、不算開著。"""
        self.working('python3')
        self.synced('buddyos-dev', '0.0.44-dev', 'plugin_same', 2000000000)
        self.synced('buddyos-dev~g2', '0.0.43-dev', 'plugin_same', 1900000000)
        on, old, out = self.synced_lines()
        self.assertEqual(on, ['SYNCED=buddyos@synced|0.0.44-dev|unset|older|My Uploads|available'], out)
        self.assertEqual(old, ['SYNCED_OLD=buddyos@synced|0.0.43-dev|buddyos-dev~g2|'
                               '同一個 plugin 的其他同步副本、不另計開著（留下的是 buddyos-dev）'], out)

    def test_synced_same_id_new_generation_in_g2_counts_once(self):
        """同 id 兩世代、新的在 ~g2：不看資料夾名猜，照修改時間留 ~g2 那份。"""
        self.working('python3')
        self.synced('buddyos', '0.0.1', 'plugin_same', 1900000000)
        self.synced('buddyos~g2', '0.0.2', 'plugin_same', 2000000000)
        on, old, out = self.synced_lines()
        self.assertEqual(on, ['SYNCED=buddyos@synced|0.0.2|unset|older|My Uploads|available'], out)
        self.assertEqual(len(old), 1, out)
        self.assertIn('|0.0.1|buddyos|同一個 plugin 的其他同步副本、不另計開著（留下的是 buddyos~g2）', old[0])

    def test_synced_same_id_prefers_self_version_over_mtime(self):
        """同 id 兩世代：版本跟 SELF 一樣的那份優先，就算它的修改時間比較舊。"""
        import json
        self.working('python3')
        self_ver = json.loads((PLUGIN / '.claude-plugin' / 'plugin.json').read_text())['version']
        self.synced('buddyos', self_ver, 'plugin_same', 1900000000)
        self.synced('buddyos~g2', '0.0.1', 'plugin_same', 2000000000)
        on, old, out = self.synced_lines()
        self.assertEqual(on, ['SYNCED=buddyos@synced|%s|unset|same|My Uploads|available' % self_ver], out)
        self.assertEqual(len(old), 1, out)
        self.assertIn('|0.0.1|buddyos~g2|', old[0])

    def test_synced_running_copy_wins_over_newer_mtime(self):
        """從同步副本執行（使用者實際叫到的那份）：就算修改時間比較舊，仍留它；另一份同 id 的版本不同也一樣。
        兩份用同一個版本號隔開「跟 SELF 同版」那條，只剩「腳本所在那份」能讓它勝出；另做一次版本不同的。"""
        import json, shutil
        self.working('python3')
        for other_ver in ('0.0.43', '0.0.44'):
            with self.subTest(other_ver=other_ver):
                syn = self.home / '.claude' / 'plugins' / 'synced'
                if syn.exists():
                    shutil.rmtree(syn)
                self.synced('buddyos~g2', other_ver, 'plugin_same', 2000000000)
                run = syn / 'acct_1' / 'buddyos'
                for rel in ('skills/buddyos-upgrade/scripts/inspect.sh', 'skills/buddyos-preflight/scripts/python.sh'):
                    (run / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(PLUGIN / rel, run / rel)
                for rel in ('todo', 'ask_god'):  # python.sh 選 Python 時要跑得動這兩支範本程式
                    sub = 'skills/buddyos-create/files/000_Agent/scripts/' + rel
                    shutil.copytree(PLUGIN / sub, run / sub, ignore=shutil.ignore_patterns('__pycache__'))
                (run / '.claude-plugin').mkdir(parents=True)
                (run / '.claude-plugin' / 'plugin.json').write_text(json.dumps({'name': 'buddyos', 'version': '0.0.43'}))
                (syn / 'acct_1' / 'buddyos.meta.json').write_text(json.dumps({
                    'server_plugin_id': 'plugin_same', 'marketplace_name': 'My Uploads', 'installation_preference': 'available'}))
                os.utime(run, (1900000000, 1900000000))
                r = self.run_script(run / 'skills/buddyos-upgrade/scripts/inspect.sh', self.base / 'agent')
                self.assertEqual(r.returncode, 0, r.stderr)
                on = [l for l in r.stdout.splitlines() if l.startswith('SYNCED=')]
                old = [l for l in r.stdout.splitlines() if l.startswith('SYNCED_OLD=')]
                self.assertEqual(on, ['SYNCED=buddyos@synced|0.0.43|unset|same|My Uploads|available'], r.stdout)
                self.assertEqual(len(old), 1, r.stdout)
                self.assertIn('|%s|buddyos~g2|' % other_ver, old[0])
                self.assertIn('（留下的是 buddyos）', old[0])

    def test_synced_same_mtime_keeps_first_folder(self):
        """同 id、修改時間一樣、版本都跟 SELF 不同：照資料夾名排序留第一份，結果固定、一樣只算一份。"""
        self.working('python3')
        self.synced('buddyos', '0.0.1', 'plugin_same', 1900000000)
        self.synced('buddyos~g2', '0.0.2', 'plugin_same', 1900000000)
        on, old, out = self.synced_lines()
        self.assertEqual(on, ['SYNCED=buddyos@synced|0.0.1|unset|older|My Uploads|available'], out)
        self.assertEqual(len(old), 1, out)
        self.assertIn('|0.0.2|buddyos~g2|', old[0])

    def test_synced_bad_meta_or_empty_id_not_merged(self):
        """.meta.json 壞掉、不是物件、server_plugin_id 是空字串：當沒有 id，各算一份，不炸。"""
        self.working('python3')
        base = self.home / '.claude' / 'plugins' / 'synced' / 'acct_1'
        self.synced('buddyos', '0.0.1', 'x', 1900000000)
        (base / 'buddyos.meta.json').write_text('{壞掉的 json', encoding='utf-8')
        self.synced('buddyos~g2', '0.0.2', 'x', 1900000000)
        (base / 'buddyos~g2.meta.json').write_text('["不是物件"]', encoding='utf-8')
        self.synced('buddyos~g3', '0.0.3', '', 1900000000)
        self.synced('buddyos~g4', '0.0.4', '', 1900000000)
        on, old, out = self.synced_lines()
        self.assertEqual(len(on), 4, out)
        self.assertEqual(old, [], out)
        self.assertIn('SYNCED=buddyos@synced|0.0.1|unset|older||', out)

    def test_synced_different_ids_both_count(self):
        """不同 id 的兩份（真的是兩個 plugin，例：舊名和測試版）：照舊兩份都列進 SYNCED，沒有舊副本行。"""
        self.working('python3')
        self.synced('buddyos', '0.0.1', 'plugin_a', 1900000000)
        self.synced('buddyos~g2', '0.0.2', 'plugin_b', 2000000000)
        on, old, out = self.synced_lines()
        self.assertEqual(len(on), 2, out)
        self.assertEqual(old, [], out)

    def test_synced_missing_id_or_other_account_not_merged(self):
        """沒有 .meta.json（沒有 id）、或同 id 在不同帳號底下：都不合併，各算一份（照舊）。"""
        self.working('python3')
        self.synced('buddyos', '0.0.1', None, 1900000000)
        self.synced('buddyos~g2', '0.0.2', None, 2000000000)
        self.synced('buddyos', '0.0.3', 'plugin_same', 1900000000, acct='acct_2')
        self.synced('buddyos', '0.0.4', 'plugin_same', 1900000000, acct='acct_3')
        on, old, out = self.synced_lines()
        self.assertEqual(len(on), 4, out)
        self.assertEqual(old, [], out)

    def test_failed_initial_index_returns_failure(self):
        self.write('python', 'case "$1" in */todo.py) [ "${!#}" != index ] || exit 29 ;; esac\nexec ' + REAL + ' "$@"\n')
        agent = self.base / 'partial-agent'
        r = self.run_script(INSTALL, 'install', agent)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('RESULT: FAIL', r.stdout)
        self.assertNotIn('RESULT: OK', r.stdout)
        self.assertTrue((agent / '000_Agent').is_dir())

    def test_documents_gate_before_inspect_and_share_rule(self):
        preflight = (SKILLS / 'buddyos-preflight/checklist.md').read_text()
        upgrade = (SKILLS / 'buddyos-upgrade/SKILL.md').read_text()
        self.assertIn('### 3.5. Python', preflight)
        self.assertLess(preflight.index('### 3.5. Python'), preflight.index('## 建議有'))
        self.assertLess(upgrade.index('先查 Python'), upgrade.index('### 1. 先查'))
        self.assertIn('Python 官方安裝的例外', upgrade)


if __name__ == '__main__':
    unittest.main(verbosity=2)
