#!/bin/bash
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
# inspect.sh — /buddyos-upgrade 的唯讀檢查
#
# 用法：bash inspect.sh [助理資料夾]
#   沒給資料夾 → 讀地址卡 ~/.buddyos/home 的第一行。
#
# 只讀：不改、不建、不搬任何檔（連暫存檔都不寫）。一行一項 KEY=值，給助理看；助理照 ../checklist.md 翻成白話清單。
# 查的東西（都是「這台電腦上實際的檔」，不是猜的）：
#   SELF          這支腳本所在的 plugin（name、version）＝ 使用者現在用的這一版
#   FOLDER*       助理資料夾在哪、身分牌 .buddyos.env 的 TEMPLATE_VERSION、跟 SELF 比
#   CC            Claude Code（含 Desktop 的 Code 分頁）從 marketplace 裝的：~/.claude/plugins/installed_plugins.json
#                 ＋ 開關 ~/.claude/settings.json 的 enabledPlugins
#   SYNCED        claude.ai 組織／自己上傳同步下來的：~/.claude/plugins/synced/<帳號>/<資料夾>/.claude-plugin/plugin.json
#                 ＋ 同層 <資料夾>.meta.json；開關一樣看 enabledPlugins 的 <name>@synced（沒寫＝unset）
#   SYNCED_OLD    同一個 plugin（同帳號、.meta.json 的 server_plugin_id 一樣）的其他同步副本（資料夾名常多 ~g2 尾巴，不說誰新誰舊）：
#                 只算一份進 SYNCED，其餘印這行、不另計開著
#   CODEX         ~/.codex（或 $CODEX_HOME）/plugins/cache/<marketplace>/<name>/<版本>/ ＋ config.toml 的 [plugins."<name>@<marketplace>"] enabled
#   CODEX_TRUST   config.toml 有沒有 [projects."<助理資料夾>"]（有＝使用者在 Codex 開過這個資料夾）
#   DESKTOP_EXT   Claude Extensions/<id>/manifest.json（name 是 buddyos-mcp 的）的 version；Mac 在 ~/Library/Application Support/Claude，
#                 Windows 在 %APPDATA%\Claude、Store 版 Packages\Claude*\LocalCache\Roaming\Claude、%LOCALAPPDATA%\Claude-Data\claude_*
#                 ＋ Claude Extensions Settings/<同 id>.json 的 isEnabled、userConfig.assistant_dir
#   MEMORY_*      助理資料夾 000_Agent/memory/MEMORY.md 的「給 Claude 的指示：」「排程：」兩行
# 只認 name 是 buddyos 的 plugin，加上這支腳本所在 plugin 自己的名字（測試包打包時會改名）；buddyos-mcp 是 Desktop 擴充，另外查。
# 狀態字：on／off／unset（設定沒寫）、older／same／newer／unknown（跟 SELF 比，只比數字部分，「-」後面的尾巴不算）。
# 查不到的寫 none 或 unknown，後面括號寫原因；不猜。
# 需要 Python；與新建健檢共用探測，支援 Windows py -3／python。
# 測試：HOME、CODEX_HOME 換成假的資料夾就能跑（只讀這兩個底下的檔）；Windows 的擴充位置再加 APPDATA、LOCALAPPDATA。

SELF_ROOT="$(cd "$(dirname "$0")/../../.." 2>/dev/null && pwd)"
FOLDER_ARG="${1:-}"

if ! source "$SELF_ROOT/skills/buddyos-preflight/scripts/python.sh" || ! buddyos_python_detect; then
  echo "ERROR=no-python（Python 健檢沒過，讀不了設定檔；先照 buddyos-preflight/checklist.md 的 Python 項目處理，不算檢查通過）"
  exit 1
fi

buddyos_python_call - "$SELF_ROOT" "$FOLDER_ARG" "$(uname -s 2>/dev/null)" "$HOME" <<'PYEOF'
import json, os, re, sys, glob

self_root, folder_arg, uname = sys.argv[1], sys.argv[2], sys.argv[3]
# Git Bash 會轉換命令參數裡的 /c/...，但不會轉換 HOME 環境變數。
HOME = sys.argv[4]
CODEX = os.environ.get("CODEX_HOME") or os.path.join(HOME, ".codex")
NAMES = ("buddyos",)

def out(k, v):
    print("%s=%s" % (k, v))

def load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def num(v):
    m = re.match(r"^(\d+(?:\.\d+)*)", v or "")
    return tuple(int(x) for x in m.group(1).split(".")) if m else None

def cmp(a, b):
    x, y = num(a), num(b)
    if x is None or y is None:
        return "unknown"
    n = max(len(x), len(y))
    x = x + (0,) * (n - len(x)); y = y + (0,) * (n - len(y))
    return "older" if x < y else ("newer" if x > y else "same")

# ---- SELF ----
self_name = self_ver = ""
for rel in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
    d = load(os.path.join(self_root, rel))
    if isinstance(d, dict) and d.get("version"):
        self_name, self_ver = d.get("name", ""), d["version"]
        break
out("SELF", "%s|%s|%s" % (self_name or "unknown", self_ver or "unknown", self_root))
if self_name and self_name not in NAMES:
    NAMES = NAMES + (self_name,)

# ---- FOLDER ----
folder, how = folder_arg, "arg"
if not folder:
    how = "home-card"
    try:
        with open(os.path.join(HOME, ".buddyos", "home"), encoding="utf-8") as f:
            folder = f.readline().strip()
    except Exception:
        folder = ""
if not folder:
    out("FOLDER", "none（沒給資料夾、也沒有地址卡 ~/.buddyos/home）")
else:
    # Windows 舊地址卡寫的是 Git Bash 路徑 /c/Users/…，Windows 的 Python 看不懂，換成 C:/Users/…（issue #166；升級會把卡改寫掉）
    m = re.match(r"^/([A-Za-z])(/.*)?$", folder) if os.name == "nt" else None
    if m:
        folder = m.group(1).upper() + ":" + (m.group(2) or "/")
    folder = os.path.abspath(os.path.expanduser(folder))
    out("FOLDER", "%s|%s" % (folder, how))
    envf = os.path.join(folder, ".buddyos.env")
    if not os.path.isdir(folder):
        out("FOLDER_STATE", "missing（資料夾不在）")
    elif not os.path.isdir(os.path.join(folder, "000_Agent")):
        out("FOLDER_STATE", "not-agent（沒有 000_Agent）")
    elif not os.path.isfile(envf):
        out("FOLDER_STATE", "no-env（有 000_Agent、沒有身分牌：plugin 出現前手動建的舊助理）")
    else:
        fv = ""
        try:
            for line in open(envf, encoding="utf-8", errors="replace"):
                if line.startswith("TEMPLATE_VERSION="):
                    fv = re.sub(r"[^A-Za-z0-9._-]", "", line.split("=", 1)[1]); break
        except Exception:
            pass
        out("FOLDER_STATE", "agent")
        out("FOLDER_VERSION", "%s|%s" % (fv or "unknown", cmp(fv, self_ver)))
    mem = os.path.join(folder, "000_Agent", "memory", "MEMORY.md")
    got = {}
    try:
        for line in open(mem, encoding="utf-8", errors="replace"):
            line = line.rstrip("\r\n").lstrip()
            for key in ("給 Claude 的指示：", "排程："):
                if key not in got and line.startswith(key):
                    got[key] = line[len(key):].strip()
    except Exception:
        pass
    out("MEMORY_CLAUDE_INSTRUCTIONS", got.get("給 Claude 的指示：", "（沒有這行）") or "（空的）")
    out("MEMORY_SCHEDULES", got.get("排程：", "（沒有這行）") or "（空的）")

# ---- Claude Code：開關 ----
settings = load(os.path.join(HOME, ".claude", "settings.json"))
enabled = settings.get("enabledPlugins", {}) if isinstance(settings, dict) else {}
if not isinstance(enabled, dict):
    enabled = {}
def onoff(key):
    if key not in enabled:
        return "unset"
    return "on" if enabled[key] is True else "off"

# ---- CC（marketplace 裝的）----
ip = os.path.join(HOME, ".claude", "plugins", "installed_plugins.json")
d = load(ip)
n = 0
if isinstance(d, dict) and isinstance(d.get("plugins"), dict):
    for key, recs in sorted(d["plugins"].items()):
        if key.split("@")[0] not in NAMES:
            continue
        for r in (recs if isinstance(recs, list) else [recs]):
            if not isinstance(r, dict):
                continue
            v = r.get("version", "") or "unknown"
            out("CC", "%s|%s|%s|%s|%s" % (key, v, onoff(key), cmp(v, self_ver), r.get("scope", "")))
            n += 1
if n == 0:
    out("CC", "none（%s）" % ("installed_plugins.json 裡沒有 buddyos" if d is not None else "沒有 installed_plugins.json 或讀不懂"))

# ---- SYNCED（claude.ai 同步下來的）----
# 同一個 plugin 在 claude.ai 更新後，上一份資料夾可能還留著（資料夾名尾巴多 ~g2 這種）。兩份 .meta.json 的
# server_plugin_id 一樣、key 都是 <name>@synced、開關共用：是同一個 plugin 的新舊世代，不是兩份同時開著。
# → 同帳號、同 server_plugin_id 只算一份（SYNCED），挑法：這支腳本就在那份 > 版本跟 SELF 一樣 > 資料夾修改時間最新；
#   其餘印 SYNCED_OLD，標「同一個 plugin 的其他同步副本、不另計開著」（腳本所在那份優先，留下的不一定最新，所以不說舊）。不看資料夾名猜：~g2 不一定是舊的（實例有 ~g2 比較新的）。
#   server_plugin_id 沒寫或不同 → 各算一份（例：舊名 buddyos 和測試版 buddyos-dev 是兩個 plugin，照舊都列）。
n = 0
self_real = os.path.realpath(self_root)
groups, order = {}, []
for pj in sorted(glob.glob(os.path.join(HOME, ".claude", "plugins", "synced", "*", "*", ".claude-plugin", "plugin.json"))):
    pd = load(pj)
    if not isinstance(pd, dict) or pd.get("name") not in NAMES:
        continue
    pdir = os.path.dirname(os.path.dirname(pj))
    meta = load(pdir + ".meta.json")
    meta = meta if isinstance(meta, dict) else {}
    try:
        mt = os.path.getmtime(pdir)
    except OSError:
        mt = 0
    rec = {"pdir": pdir, "pd": pd, "meta": meta, "v": pd.get("version", "") or "unknown", "mt": mt}
    sid = meta.get("server_plugin_id")
    gk = ("id", os.path.dirname(pdir), sid) if isinstance(sid, str) and sid else ("dir", pdir)
    if gk not in groups:
        groups[gk] = []
        order.append(gk)
    groups[gk].append(rec)
def keep_rank(r):
    return (os.path.realpath(r["pdir"]) == self_real, bool(self_ver) and r["v"] == self_ver, r["mt"])
for gk in order:
    recs = sorted(groups[gk], key=keep_rank, reverse=True)
    r = recs[0]
    key = r["pd"]["name"] + "@synced"
    out("SYNCED", "%s|%s|%s|%s|%s|%s" % (key, r["v"], onoff(key), cmp(r["v"], self_ver),
        r["meta"].get("marketplace_name", ""), r["meta"].get("installation_preference", "")))
    n += 1
    for o in recs[1:]:
        out("SYNCED_OLD", "%s|%s|%s|同一個 plugin 的其他同步副本、不另計開著（留下的是 %s）" % (
            o["pd"]["name"] + "@synced", o["v"], os.path.basename(o["pdir"]), os.path.basename(r["pdir"])))
if n == 0:
    out("SYNCED", "none（~/.claude/plugins/synced 底下沒有 buddyos）")

# ---- CODEX ----
cfg = ""
try:
    cfg = open(os.path.join(CODEX, "config.toml"), encoding="utf-8", errors="replace").read()
except Exception:
    pass
def codex_onoff(key):
    m = re.search(r'^\[plugins\."' + re.escape(key) + r'"\]\s*\n((?:(?!\[).*\n?)*)', cfg, re.M)
    if not m:
        return "unset"
    e = re.search(r"^\s*enabled\s*=\s*(true|false)", m.group(1), re.M)
    return ("on" if e.group(1) == "true" else "off") if e else "unset"
n = 0
for mk in sorted(glob.glob(os.path.join(CODEX, "plugins", "cache", "*"))):
    for name in NAMES:
        vdirs = sorted([p for p in glob.glob(os.path.join(mk, name, "*")) if os.path.isdir(p)],
                       key=lambda p: num(os.path.basename(p)) or ())
        if not vdirs:
            continue
        v = os.path.basename(vdirs[-1])
        key = "%s@%s" % (name, os.path.basename(mk))
        allv = ",".join(os.path.basename(p) for p in vdirs)
        out("CODEX", "%s|%s|%s|%s|%s" % (key, v, codex_onoff(key), cmp(v, self_ver), allv))
        n += 1
if n == 0:
    out("CODEX", "none（%s）" % ("沒有 ~/.codex" if not os.path.isdir(CODEX) else "Codex 沒裝 buddyos plugin"))
if folder and cfg:
    real = os.path.realpath(folder)
    hit = any(('[projects."%s"]' % p) in cfg for p in {folder, real})
    out("CODEX_TRUST", "yes" if hit else "no")
else:
    out("CODEX_TRUST", "no（%s）" % ("沒有 Codex 設定檔" if not cfg else "沒有助理資料夾"))

# ---- DESKTOP_EXT（Claude Desktop 的助理擴充 buddyos-mcp）----
# 找法照 buddyos-office/scripts/roll_call.py 的 claude_app_dirs：Mac 看 Application Support/Claude；
# Windows 看 %APPDATA%\Claude、%LOCALAPPDATA%\Packages\Claude*\LocalCache\Roaming\Claude（Store 版）、
# %LOCALAPPDATA%\Claude-Data\claude_*（2026-11-05 Windows 11 實機）。擴充看 manifest.json 的 name；manifest 讀不到才退回看資料夾名有沒有 buddyos-mcp（版本 unknown）。
def _ls(d):
    try:
        return sorted(os.listdir(d))
    except Exception:
        return []

is_win = bool(re.match(r"(MINGW|MSYS|CYGWIN|Windows)", uname, re.I))
if is_win:
    roaming = os.environ.get("APPDATA") or os.path.join(HOME, "AppData", "Roaming")
    local = os.environ.get("LOCALAPPDATA") or os.path.join(HOME, "AppData", "Local")
    bases = [os.path.join(roaming, "Claude")]
    pk = os.path.join(local, "Packages")
    bases += [os.path.join(pk, n, "LocalCache", "Roaming", "Claude") for n in _ls(pk)
              if n.lower().startswith("claude") or "anthropic" in n.lower()]
    cd = os.path.join(local, "Claude-Data")
    bases += [os.path.join(cd, n) for n in _ls(cd) if n.lower().startswith("claude") and os.path.isdir(os.path.join(cd, n))]
    bases.append(cd)
elif uname == "Darwin":
    bases = [os.path.join(HOME, "Library", "Application Support", "Claude")]
else:
    bases = []

if not bases:
    out("DESKTOP_EXT", "unknown（不是 Mac 也不是 Windows，查不到 Desktop 擴充；請使用者在 Claude Desktop 設定 > Extensions 看）")
else:
    exts, seen, had_dir = [], set(), False
    for base in bases:
        ed = os.path.join(base, "Claude Extensions")
        if not os.path.isdir(ed):
            continue
        had_dir = True
        for n in _ls(ed):
            ex = os.path.join(ed, n)
            man = load(os.path.join(ex, "manifest.json"))
            # manifest 的 name 是 buddyos-mcp 才算；manifest 讀不到時照舊（舊版的 Mac 寫法）看資料夾名，
            # 名字有 buddyos-mcp 就列出來、版本寫 unknown，不當成沒裝。
            ok = man.get("name") == "buddyos-mcp" if isinstance(man, dict) else "buddyos-mcp" in n
            if os.path.isdir(ex) and ok:
                man = man if isinstance(man, dict) else {}
                rp = os.path.realpath(ex)
                if rp not in seen:
                    seen.add(rp)
                    exts.append((base, ex, man))
    if not exts:
        out("DESKTOP_EXT", "none（%s）" % ("沒裝 buddyos-mcp 擴充" if had_dir else
            "沒裝 Claude Desktop 或沒裝過擴充；找過 " + "、".join(os.path.join(b, "Claude Extensions") for b in bases)))
    for base, ex, man in exts:
        eid = os.path.basename(ex)
        st = load(os.path.join(base, "Claude Extensions Settings", eid + ".json"))
        en = "unknown"; ad = ""
        if isinstance(st, dict):
            en = "on" if st.get("isEnabled") is True else ("off" if st.get("isEnabled") is False else "unknown")
            uc = st.get("userConfig") if isinstance(st.get("userConfig"), dict) else {}
            ad = (uc.get("assistant_dir") or "").strip() if isinstance(uc.get("assistant_dir"), str) else ""
        match = "unset"
        if ad:
            match = "same" if folder and os.path.realpath(ad) == os.path.realpath(folder) else "other"
        out("DESKTOP_EXT", "%s|%s|%s|assistant_dir=%s|%s" % (eid, man.get("version", "unknown"), en, ad or "（沒填，讀地址卡）", match))
PYEOF
exit $?
