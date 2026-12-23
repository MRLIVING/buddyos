#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""從 assets/office_template.html 產生一頁辦公室（發布 Artifact 前由助理跑）。

用法：python3 make_page.py --config <助理資料夾>/000_Agent/office/office_config.json --out <輸出.html> [--title 標題] [--url 發布後的網址]

- 填入：頁面標題（預設「<助理名>辦公室」）、點名 csv 路徑（設定檔 csv_path）、打卡 QR 的網址與圖；
  擴充顯示名、工具代號、時區照 plugin 的 pack/pack.json（時區先看設定檔的 timezone）。
- 第一次發布還沒有網址：先不帶 --url 產生、發布；拿到網址後帶 --url 再產生一次、發到同一個網址。
  帶 --url 時順便把網址寫進設定檔的 page_url（「打開辦公室」從這裡找）。
- QR 圖用 qrencode 指令產生；這台沒有 qrencode 就不放 QR 圖（頁面會自動藏起打卡 QR 區塊）。
- 只用 Python 內建模組；檔案一律 UTF-8 讀寫（Windows 也一樣）。
"""
import argparse
import base64
import json
import os
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "office_template.html")
PACK_JSON = os.path.join(HERE, "..", "..", "..", "pack", "pack.json")

# 時區的頁面寫法：Asia/Taipei → 固定 +8 小時、「台北時間」（跟以前一字不差）；
# 其他（空字串＝電腦的時區、或別的時區名）→ 看頁面的瀏覽器所在時區、「本機時間」（頁面只在主人自己的電腦上打開）。
TZ_TAIPEI = {"{{TZ_LABEL}}": "台北", "{{TZ_OFFSET_MS}}": "8*3600e3", "{{TZ_SUFFIX_JS}}": '"+08:00"'}
TZ_LOCAL = {"{{TZ_LABEL}}": "本機", "{{TZ_OFFSET_MS}}": "-new Date().getTimezoneOffset()*60e3",
            "{{TZ_SUFFIX_JS}}": '(function(o){var s=o<0?"-":"+";o=Math.round(Math.abs(o)/60e3);'
                                'return s+String(Math.floor(o/60)).padStart(2,"0")+":"+String(o%60).padStart(2,"0");})(TP)'}


def load_pack(path=PACK_JSON):
    """plugin 的 pack/pack.json：擴充顯示名、工具代號、時區。讀不到 → 停下來（plugin 沒裝好），不猜。"""
    try:
        with open(path, encoding="utf-8") as f:
            p = json.load(f)
    except (OSError, ValueError):
        raise SystemExit("讀不到 plugin 的 pack/pack.json，可能是 plugin 沒裝好")
    for k in ("mcp_display_name", "mcp_tool_host"):
        if not isinstance(p.get(k), str) or not p.get(k):
            raise SystemExit(f"plugin 的 pack/pack.json 沒寫 {k}，可能是 plugin 沒裝好")
    return p


def pack_values(cfg, pack=None):
    """頁面裡跟組織設定有關的佔位字：擴充顯示名、工具代號（host:<代號>）、時區。時區先看辦公室設定檔，沒寫才看 pack.json。"""
    pack = pack or load_pack()
    tz = cfg.get("timezone", pack.get("timezone", "Asia/Taipei"))
    vals = dict(TZ_TAIPEI if tz == "Asia/Taipei" else TZ_LOCAL)
    vals["{{MCP_NAME}}"] = pack["mcp_display_name"]
    vals["{{MCP_HOST}}"] = pack["mcp_tool_host"]
    return vals


def qr_data_uri(text):
    exe = shutil.which("qrencode")
    if not exe:
        return ""
    try:
        png = subprocess.run([exe, "-o", "-", "-t", "PNG", "-s", "8", "-m", "2", text],
                             check=True, capture_output=True, timeout=20).stdout
        return "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    except Exception:
        return ""


def render(cfg, title=None, url="", template=TEMPLATE, pack=None):
    with open(template, encoding="utf-8") as f:
        html = f.read()
    for k, v in pack_values(cfg, pack).items():      # 組織設定先填（標題、路徑是使用者的字，最後才填）
        html = html.replace(k, v)
    title = title or (cfg["assistant_name"] + "辦公室")
    url = (url or "").split("#")[0].rstrip("/")
    qr = qr_data_uri(url + "#checkin") if url else ""
    csv_path = cfg["csv_path"].replace("\\", "/")
    for k, v in {"{{PAGE_TITLE}}": title, "{{CSV_PATH}}": csv_path,
                 "{{PAGE_URL}}": url or "（發布後補上網址）", "{{QR_SRC}}": qr}.items():
        html = html.replace(k, v)
    return html, title, csv_path, url, qr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, help="助理資料夾裡的 000_Agent/office/office_config.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title")
    ap.add_argument("--url", default="")
    a = ap.parse_args()
    with open(a.config, encoding="utf-8") as f:
        cfg = json.load(f)
    html, title, csv_path, url, qr = render(cfg, a.title, a.url)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    if url and cfg.get("page_url") != url:      # 記下自己那頁的網址，「打開辦公室」用
        cfg["page_url"] = url
        with open(a.config, "w", encoding="utf-8", newline="\n") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
            f.write("\n")
    print(f"產生 {a.out}：標題「{title}」、csv {csv_path}、網址 {url or '（無）'}、QR {'有' if qr else '無'}")


if __name__ == "__main__":
    main()
