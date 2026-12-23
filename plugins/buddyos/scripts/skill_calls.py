#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""誰叫誰：掃 plugin 每個 skill 對其他 buddyos- skill 的引用，抓「叫了人家、人家卻寫不適用」的矛盾。

起因：buddyos-meeting 第 8 步寫「人名照 buddyos-names 對」，但 buddyos-names 的 description
「不適用」寫了「建會議或找受邀人 email（buddyos-meeting）」，助理照 description 判斷就不叫它。
這支把這種互相矛盾在打包前抓出來。

怎麼算「叫」（A 叫 B）：
  - 讀 A 給 AI 看的檔：SKILL.md（含 description）、references/*.md、rules/*.md、checklist.md。
    不讀 README.md、CHANGELOG.md（給人看的）、evals/、files/（範本）、scripts/。
  - B 的名字（完整 skill 名，例 buddyos-names；`buddyos:buddyos` 這種帶 plugin 名的也算）前面緊接著
    「照／叫／用／依／交給／轉給／派／改照／走」這類動詞，或後面緊接著「skill」。
  - 「X skill 第 N 步……叫你來」這種講「誰來叫我」的句子不算 A 叫 B。
  - A 自己的「不適用」那段裡提到的 B 不算叫（那是「這件事歸 B」）。
怎麼算「不適用寫了誰」：
  - description 裡「不適用：」到結尾；本文裡「不適用：」到那行結尾、「## 不適用」整段。
矛盾：A 叫 B，而 B 的「不適用」寫了 A。

用法（toolkit 根目錄）：
  python3 plugins/buddyos/scripts/skill_calls.py                 # 印誰叫誰和矛盾，有矛盾結束碼 1
  python3 plugins/buddyos/scripts/skill_calls.py --write         # 重產 plugins/buddyos/docs/skill-calls.md（有矛盾一樣結束碼 1）
  python3 plugins/buddyos/scripts/skill_calls.py --skills <dir>  # 掃別的 skills 資料夾（打包、測試用）
"""
import argparse
import os
import re
import sys

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # plugins/buddyos
REPO = os.path.dirname(os.path.dirname(PLUGIN))  # toolkit 根目錄
SKILLS_DEFAULT = os.path.join(PLUGIN, "skills")
DOC_DEFAULT = os.path.join(PLUGIN, "docs", "skill-calls.md")

NAME_RE = re.compile(r"(?<![\w-])(buddyos(?:-[a-z0-9]+)*)(?![\w-])")
# 名字前面緊接著的動詞（中間可隔反引號、空白、「（ 這類）
VERB_RE = re.compile(r"(照|叫|用|依|交給|轉給|派|改照|走|跑)\s*[`「（(]*\s*(?:buddyos(?:-dev)?:)?\s*$")
SKILL_AFTER_RE = re.compile(r"^`?\s*skill")
# 「X skill 第 N 步……叫你來」：講的是誰來叫我，不是我叫 X
CALLED_BY_RE = re.compile(r"^`?\s*skill[^。；\n]{0,160}(叫你|來叫|叫這份|叫我)")
EXCL_DESC_RE = re.compile(r"不適用[：:]")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def skill_names(skills_dir):
    return sorted(
        d for d in os.listdir(skills_dir)
        if os.path.isfile(os.path.join(skills_dir, d, "SKILL.md"))
    )


def instruction_files(skills_dir, skill):
    """給 AI 看的檔（相對 skills_dir 的路徑）。"""
    base = os.path.join(skills_dir, skill)
    out = ["SKILL.md"]
    for sub in ("references", "rules"):
        d = os.path.join(base, sub)
        if os.path.isdir(d):
            out += [os.path.join(sub, f) for f in sorted(os.listdir(d)) if f.endswith(".md")]
    if os.path.isfile(os.path.join(base, "checklist.md")):
        out.append("checklist.md")
    return [os.path.join(skill, f) for f in out]


def split_frontmatter(text):
    """回傳 (description, body, body 起始行號)。"""
    if not text.startswith("---\n"):
        return "", text, 1
    end = text.find("\n---", 4)
    if end == -1:
        return "", text, 1
    fm = text[4:end]
    m = re.search(r"^description:\s*(.*)$", fm, re.M)
    desc = m.group(1) if m else ""
    body_start = text.count("\n", 0, end + 4) + 1
    return desc, text[end + 4:], body_start


def exclusion_spans(text, is_desc):
    """「不適用」那幾段在 text 裡的 (start, end)。"""
    spans = []
    if is_desc:
        m = EXCL_DESC_RE.search(text)
        if m:
            spans.append((m.start(), len(text)))
        return spans
    for m in EXCL_DESC_RE.finditer(text):
        e = text.find("\n", m.end())
        spans.append((m.start(), e if e != -1 else len(text)))
    for m in re.finditer(r"^##+\s*不適用.*$", text, re.M):
        nxt = re.search(r"^##+\s", text[m.end():], re.M)
        spans.append((m.start(), m.end() + nxt.start() if nxt else len(text)))
    return spans


def in_spans(pos, spans):
    return any(s <= pos < e for s, e in spans)


def clause_at(text, spans, pos):
    """「不適用」那段裡，pos 所在的那一小句：用括號外的；。切開；「、」只在前一項以括號結尾時才切
    （「A（歸 X）、B（歸 Y）」是兩句，「找 email、借會議室、建行事曆（歸 X）」是一句）。"""
    for s, e in spans:
        if s <= pos < e:
            seg = text[s:e]
            rel = pos - s
            parts, depth, start = [], 0, 0
            for i, ch in enumerate(seg):
                if ch in "（(":
                    depth += 1
                elif ch in "）)":
                    depth = max(0, depth - 1)
                elif depth == 0 and (ch in "；;。\n" or ch == "、" and seg[start:i].rstrip().endswith(("）", ")"))):
                    parts.append((start, i))
                    start = i + 1
            parts.append((start, len(seg)))
            for a, b in parts:
                if a <= rel < b:
                    c = seg[a:b].strip()
                    return re.sub(r"^不適用[：:]\s*", "", c)
    return ""


# 看過、不算矛盾的（A 叫 B、B 的不適用也寫了 A，但講的是兩件事）。
# 鍵：(A, B)；值：(B 的不適用裡提到 A 的每一小句都要含其中一段字, 為什麼不算矛盾)。
# 那一小句改了、或多了一句提到 A 的，就對不上，測試會再失敗一次，逼人重看。
REVIEWED = {
    ("buddyos-meeting", "buddyos-names"): (
        ("找 email、借會議室、建行事曆（歸 buddyos-meeting）",),
        "meeting 叫 names 是把受邀人的名字對成全名；names 不適用的是找 email、借會議室、建行事曆，兩件事。"
        "（舊版 names 寫「建會議或找受邀人 email（buddyos-meeting）」，整個建會議都排除，才是矛盾。）",
    ),
    ("buddyos-create", "buddyos-preflight"): (
        ("Codex 本身的檢查",),
        "create 叫 preflight 做建助理前的健檢；preflight 不適用的是 Codex 本身的檢查（歸 create 的 08），兩件事。",
    ),
    ("buddyos-create", "buddyos-upgrade"): (
        ("還沒有助理、上次沒建完（buddyos-create）",
         "新助理接收舊助理的資料（buddyos-create 的 09）", "Codex 整個沒反應的深度檢查（buddyos-create 的 08）"),
        "互相分流：create 把「升級」轉給 upgrade，upgrade 把建助理、接著建、搬舊助理、Codex 深度檢查轉回 create，不是叫對方做自己的事。",
    ),
    ("buddyos-upgrade", "buddyos-create"): (
        ("已經建好的助理要升級",),
        "互相分流：upgrade 叫 create 是借它的 install.sh 升級、或把建助理轉回去；create 不適用的是「已經建好的助理要升級」這件事本身（歸 upgrade），不是叫對方做自己的事。",
    ),
    ("buddyos-upgrade", "buddyos-todo"): (
        ("舊格式待辦一次轉成新格式（buddyos-upgrade 帶著做）",),
        "upgrade 第 9、14 項叫 todo 是照它的待辦程式規矩、看它的開關段；todo 不適用的是「舊格式待辦一次轉成新格式」這件事本身（由 upgrade 帶著做），兩件事。"
        "（upgrade 檢查列表改寫「叫 buddyos-todo skill」，不再直接讀對方的檔，才被抓成一組。）",
    ),
    ("buddyos-create", "buddyos"): (
        ("用 buddyos-create／buddyos-upgrade",),
        "create 是建完後交代使用者之後要叫 buddyos 用助理；buddyos 不適用的是「建助理、升級助理」本身，兩件事。",
    ),
}


def is_call(text, start, end):
    before = text[max(0, start - 30):start]
    after = text[end:end + 80]
    if CALLED_BY_RE.match(after):
        return False
    return bool(VERB_RE.search(before) or SKILL_AFTER_RE.match(after))


def scan(skills_dir):
    """回傳 (calls, excludes)。
    calls：{(A, B): [位置, ...]}；excludes：{B: {A: [位置, ...]}}（B 的不適用寫了 A）。位置是「檔:行」。
    """
    names = skill_names(skills_dir)
    known = set(names)
    calls, excludes = {}, {}
    for a in names:
        for rel in instruction_files(skills_dir, a):
            text = read(os.path.join(skills_dir, rel))
            parts = []
            if rel.endswith("/SKILL.md"):
                desc, body, body_line = split_frontmatter(text)
                parts.append((desc, True, 3))  # description 在 frontmatter 第 3 行附近
                parts.append((body, False, body_line))
            else:
                parts.append((text, False, 1))
            for chunk, is_desc, line0 in parts:
                spans = exclusion_spans(chunk, is_desc)
                for m in NAME_RE.finditer(chunk):
                    b = m.group(1)
                    if b not in known or b == a:
                        continue
                    line = line0 if is_desc else line0 + chunk.count("\n", 0, m.start())
                    where = "%s:%d" % (rel, line)
                    if in_spans(m.start(), spans):
                        if rel.endswith("/SKILL.md"):
                            excludes.setdefault(a, {}).setdefault(b, []).append(
                                (where, clause_at(chunk, spans, m.start())))
                        continue
                    if is_call(chunk, m.start(), m.end()):
                        calls.setdefault((a, b), []).append(where)
    return calls, excludes


def judge(calls, excludes, reviewed=None):
    """回傳 (矛盾, 看過不算的)。每筆：(A, B, A 叫的位置, [(B 不適用位置, 那一小句)], 理由)。"""
    reviewed = REVIEWED if reviewed is None else reviewed
    bad, ok = [], []
    for (a, b), where in sorted(calls.items()):
        ex = excludes.get(b, {}).get(a)
        if not ex:
            continue
        rv = reviewed.get((a, b))
        if rv and all(any(k in clause for k in rv[0]) for _, clause in ex):
            ok.append((a, b, where, ex, rv[1]))
        else:
            bad.append((a, b, where, ex, None))
    return bad, ok


def conflicts(calls, excludes, reviewed=None):
    return judge(calls, excludes, reviewed)[0]


def _files(where):
    return "、".join(sorted(set(w.rsplit(":", 1)[0] for w in where)))


def render(calls, excludes, skills_dir):
    names = skill_names(skills_dir)
    bad, ok = judge(calls, excludes)
    L = []
    L.append("# 誰叫誰（plugin 裡 skill 互相引用的總表）")
    L.append("")
    L.append("這份是程式產生的，不要手改。重產：`python3 plugins/buddyos/scripts/skill_calls.py --write`（在 toolkit 根目錄跑）。")
    L.append("測試 `python3 plugins/buddyos/tests/skill_calls/test_skill_calls.py -v` 會檢查這份是不是最新、有沒有矛盾；`plugins/buddyos/scripts/build-dev-package.sh` 打包前也會跑一次，有矛盾就停。")
    L.append("")
    L.append("- 「叫」：A 給 AI 看的檔（SKILL.md、references/、rules/、checklist.md；不含 README、範本 files/）裡，B 的名字前面緊接著「照／叫／用／依／交給／轉給／派」，或後面緊接著「skill」（「X skill 第 N 步叫你來」這種講誰來叫我的不算）。")
    L.append("- 「不適用寫了誰」：B 的 description 或本文「不適用：」那段提到的 skill。")
    L.append("- **矛盾**：A 叫 B，B 的「不適用」卻寫了 A。助理照 B 的 description 判斷就不會叫 B，A 的步驟落空。")
    L.append("- 看過、確定是兩件事的列在「看過、不算矛盾」（程式裡的 `REVIEWED`，要對上 B 不適用裡那一小句的原文；那句改了就會再被抓出來重看）。")
    L.append("")
    L.append("## 矛盾")
    L.append("")
    if bad:
        L.append("| 叫的（A） | 被叫的（B） | A 在哪叫 | B 的不適用怎麼寫 |")
        L.append("|---|---|---|---|")
        for a, b, w1, ex, _ in bad:
            L.append("| %s | %s | %s | %s |" % (a, b, _files(w1), "；".join("%s「%s」" % (w, c) for w, c in ex)))
    else:
        L.append("無。")
    L.append("")
    L.append("## 看過、不算矛盾")
    L.append("")
    if ok:
        L.append("| 叫的（A） | 被叫的（B） | B 的不適用怎麼寫 | 為什麼不算 |")
        L.append("|---|---|---|---|")
        for a, b, w1, ex, why in ok:
            L.append("| %s | %s | %s | %s |" % (a, b, "；".join("「%s」" % c for c in dict.fromkeys(c for _, c in ex)), why))
    else:
        L.append("無。")
    L.append("")
    L.append("## 誰叫誰")
    L.append("")
    L.append("| 叫的 | 叫誰 | 在哪（相對 `plugins/buddyos/skills/`） |")
    L.append("|---|---|---|")
    for a in names:
        for (x, b), where in sorted(calls.items()):
            if x == a:
                L.append("| %s | %s | %s |" % (a, b, _files(where)))
    L.append("")
    L.append("## 被誰叫（反查）")
    L.append("")
    L.append("| skill | 被誰叫 |")
    L.append("|---|---|")
    for b in names:
        callers = sorted(set(a for (a, x) in calls if x == b))
        L.append("| %s | %s |" % (b, "、".join(callers) if callers else "—"))
    L.append("")
    L.append("## 「不適用」寫了誰")
    L.append("")
    L.append("| skill | 不適用裡提到的 skill（那一小句） |")
    L.append("|---|---|")
    any_ex = False
    for b in names:
        ex = excludes.get(b, {})
        if ex:
            any_ex = True
            L.append("| %s | %s |" % (b, "；".join(
                "%s「%s」" % (a, "／".join(sorted(set(c for _, c in ex[a])))) for a in sorted(ex))))
    if not any_ex:
        L.append("| — | — |")
    L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--skills", default=SKILLS_DEFAULT)
    ap.add_argument("--write", action="store_true", help="重產 plugins/buddyos/docs/skill-calls.md")
    ap.add_argument("--doc", default=DOC_DEFAULT)
    ap.add_argument("--quiet", action="store_true", help="只印矛盾")
    args = ap.parse_args(argv)
    calls, excludes = scan(args.skills)
    bad, ok = judge(calls, excludes)
    if args.write:
        with open(args.doc, "w", encoding="utf-8") as f:
            f.write(render(calls, excludes, args.skills))
        print("已寫 %s" % os.path.relpath(args.doc, REPO))
    elif not args.quiet:
        for (a, b), where in sorted(calls.items()):
            print("%s → %s（%s）" % (a, b, _files(where)))
    print("誰叫誰 %d 組；看過不算矛盾 %d 組" % (len(calls), len(ok)))
    if bad:
        print("矛盾 %d 個：" % len(bad), file=sys.stderr)
        for a, b, w1, ex, _ in bad:
            print("  %s 叫 %s（%s），但 %s 的不適用寫了 %s：%s" % (
                a, b, "、".join(w1), b, a, "；".join("%s「%s」" % (w, c) for w, c in ex)), file=sys.stderr)
        return 1
    print("矛盾：無")
    return 0


if __name__ == "__main__":
    sys.exit(main())
