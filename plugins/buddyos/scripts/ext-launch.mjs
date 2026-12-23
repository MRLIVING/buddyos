// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
// ext-launch.mjs：讓終端機的 Claude Code 也用得到 Claude App 裝好的助理擴充。
//
// plugin 根目錄的 .mcp.json 開這支（node ${CLAUDE_PLUGIN_ROOT}/scripts/ext-launch.mjs）。它不複製、不重寫擴充：
// 找到 App 裝好的那份，用 import 在同一個程序跑它的入口檔。照順序判斷：
//   1. 在哪裡：CLAUDE_CODE_ENTRYPOINT 是 cli（終端機互動）或 sdk-cli（claude -p）才開；其他（App 的 Code 分頁是 claude-desktop、
//      Cowork、IDE、沒帶值）一律當成「App 裡或沒查過的地方」，當一個沒有工具的 MCP（App 裡已經有擴充那一份，免得兩份同名工具）。
//   2. node 版本：不到 18 → 只開一個工具 extension_help，回白話原因（這支不用新語法，舊 node 也讀得懂）。
//   3. 找擴充：先看 App 的安裝紀錄（extensions-installations.json 的擴充 ID 對到 Claude Extensions/<ID>），沒有才掃整個 Claude Extensions；
//      manifest 的 name 是 buddyos-mcp 的才算。App 設定（Claude Extensions Settings/<ID>.json）寫 isEnabled: false 的不用。
//      好幾份都可以用 → 版本大的（只比前三段數字，0.9.100＞0.9.99，後面的尾巴不算）。
//   4. 版本門檻：要大於 0.9.29（有「終端機那份不跑常駐工作」旗標的版本）；讀不到版號、格式怪 → 當太舊、不開。
//      舊版的擴充沒有那個旗標，開了會在終端機跑常駐工作。
//   5. 入口檔：照裝好那份 manifest 的 server.entry_point（裝好的是打包過的 server/index.mjs）；要在那個資料夾裡、不能是連結、要是一般檔。
//   6. 都過 → 補上 manifest mcp_config.env 裡沒設的固定值（例：BUDDYOS_TIMEZONE；${user_config.*} 的不補），
//      一定帶 BUDDYOS_CHAT_DISABLED=1（這一份不跑常駐工作），import 入口檔。
//   找不到、停用、太舊、檔案怪、不是 Mac／Windows → 同 2，extension_help 回對應的白話。
// 已知限制：
//   - 同一個帳號的程式可以在 Claude Extensions 放一個假的資料夾冒充最大版（App 的安裝紀錄裡有就以紀錄為準，但紀錄沒有版本，
//     掃資料夾那條擋不住）；跟同帳號程式本來就能改 plugin、改設定一樣，不另外防。
//   - App 設定檔讀不到（沒有、壞掉）時當成啟用（App 沒寫設定檔的擴充預設是開的，沒實測）。
//   - BUDDYOS_EXT_LAUNCH_APP_DIR（絕對路徑）只給測試用：換掉 Claude App 資料夾的位置。
//   - Windows 沒實測（路徑照 %APPDATA%\Claude）。

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

export const EXT_NAME = "buddyos-mcp";
/** 版本門檻：大於這個才開（擴充 0.9.29 還沒有 BUDDYOS_CHAT_DISABLED 旗標；升版 PR 會把擴充升過這個數字） */
export const MIN_EXCLUSIVE = "0.9.29";
export const MIN_NODE_MAJOR = 18;
/** 在這幾個地方才開工具（實測 2026-12-17：終端機互動 cli、claude -p sdk-cli；App Code 分頁 claude-desktop〔維護者實測〕） */
export const OPEN_ENTRYPOINTS = ["cli", "sdk-cli"];
export const HELP_TOOL = "extension_help";
const ID_RE = /^[A-Za-z0-9._-]{1,200}$/;

const AFTER = "再重開終端機的 Claude Code。Claude App 裡的助理照常能用。";
export const HELP_TEXT = {
  node_old: function (v) { return "助理擴充在終端機開不起來：這台電腦的 node 是 " + v + "，要 18 以上。請到 nodejs.org 下載裝好新版（LTS），" + AFTER; },
  missing: function () { return "這台的 Claude App 還沒裝助理擴充：終端機借用的就是 Claude App 裝的那一份。請先在 Claude App 的設定 → 擴充功能裝好助理擴充，" + AFTER; },
  disabled: function () { return "Claude App 裡的助理擴充被關掉了。請到 Claude App 的設定 → 擴充功能把它打開，" + AFTER; },
  too_old: function (v) { return "Claude App 裡的助理擴充版本太舊（" + (v || "看不出版本") + "），終端機要用新版。請在 Claude App 把助理擴充升到最新版，" + AFTER; },
  bad_files: function () { return "Claude App 裡的助理擴充檔案看起來不完整。請在 Claude App 移除助理擴充再重新裝，" + AFTER; },
  unsupported: function () { return "終端機借用 Claude App 的助理擴充，目前只支援 Mac 和 Windows。"; },
  start_failed: function () { return "助理擴充在終端機開的時候出錯了。請重開終端機的 Claude Code；一直這樣就截圖給維護者。Claude App 裡的助理照常能用。"; },
};

/** 在哪裡：open＝開工具；none＝App 裡或沒查過的地方，不開 */
export function whereMode(entry) {
  return OPEN_ENTRYPOINTS.indexOf(String(entry || "")) >= 0 ? "open" : "none";
}

/** "0.9.100" → [0,9,100]；後面的尾巴（-beta、+x）不算；格式怪 → null */
export function parseVersion(v) {
  const m = /^(\d{1,6})\.(\d{1,6})\.(\d{1,6})(?:$|[^0-9])/.exec(String(v == null ? "" : v));
  if (!m) return null;
  return [Number(m[1]), Number(m[2]), Number(m[3])];
}

/** 比版本（parseVersion 的結果）；null 當最小 */
export function cmpVersion(a, b) {
  if (!a && !b) return 0;
  if (!a) return -1;
  if (!b) return 1;
  for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
  return 0;
}

export function newEnough(v) {
  const p = parseVersion(v);
  return !!p && cmpVersion(p, parseVersion(MIN_EXCLUSIVE)) > 0;
}

/**
 * Claude App 資料夾（可能不只一個）：Mac ~/Library/Application Support/Claude；
 * Windows 照 buddyos-upgrade 的 inspect.sh（#142 第 1 輪 P2-4）：%APPDATA%\Claude、
 * %LOCALAPPDATA%\Packages\Claude*（或含 anthropic）\LocalCache\Roaming\Claude（Store 版）、%LOCALAPPDATA%\Claude-Data\claude_* 和 Claude-Data 本身；
 * 其他 → 空的。BUDDYOS_EXT_LAUNCH_APP_DIR（絕對路徑，測試用）→ 只看它。
 */
export function appDirsFor(platform, env, home, ls) {
  const list = ls || listDir;
  const o = env.BUDDYOS_EXT_LAUNCH_APP_DIR;
  if (typeof o === "string" && o && path.isAbsolute(o)) return [o];
  if (platform === "darwin") return [path.join(home, "Library", "Application Support", "Claude")];
  if (platform !== "win32") return [];
  const roaming = env.APPDATA || path.join(home, "AppData", "Roaming");
  const local = env.LOCALAPPDATA || path.join(home, "AppData", "Local");
  const out = [path.join(roaming, "Claude")];
  const pk = path.join(local, "Packages");
  list(pk).forEach(function (n) {
    const l = n.toLowerCase();
    if (l.indexOf("claude") === 0 || l.indexOf("anthropic") >= 0) out.push(path.join(pk, n, "LocalCache", "Roaming", "Claude"));
  });
  const cd = path.join(local, "Claude-Data");
  list(cd).forEach(function (n) {
    if (n.toLowerCase().indexOf("claude") === 0) out.push(path.join(cd, n));
  });
  out.push(cd);
  return out;
}

/** 舊介面：第一個 App 資料夾（沒有 → null） */
export function appDirFor(platform, env, home, ls) {
  const d = appDirsFor(platform, env, home, ls);
  return d.length ? d[0] : null;
}

function listDir(d) {
  try {
    return fs.readdirSync(d).sort();
  } catch (e) {
    return [];
  }
}

function readJson(p) {
  try {
    return JSON.parse(fs.readFileSync(p, "utf8"));
  } catch (e) {
    return undefined;
  }
}

function isPlainDir(p) {
  try {
    const st = fs.lstatSync(p);
    return st.isDirectory() && !st.isSymbolicLink();
  } catch (e) {
    return false;
  }
}

/** App 的安裝紀錄裡的擴充 ID（讀不到、格式不對 → 空的） */
export function recordedIds(appDir) {
  const j = readJson(path.join(appDir, "extensions-installations.json"));
  const ex = j && typeof j === "object" ? j.extensions : null;
  if (!ex || typeof ex !== "object" || Array.isArray(ex)) return [];
  return Object.keys(ex).filter(function (k) { return ID_RE.test(k) && k !== "." && k !== ".."; }).sort();
}

/** App 設定：isEnabled 明寫 false＝停用；沒有、讀不到 → 當啟用（已知限制） */
export function enabledInApp(appDir, id) {
  const j = readJson(path.join(appDir, "Claude Extensions Settings", id + ".json"));
  return !(j && typeof j === "object" && j.isEnabled === false);
}

/** 一個擴充資料夾 → { id, dir, manifest, version } 或 null（不是助理擴充） */
function readCandidate(root, id) {
  if (!ID_RE.test(id) || id === "." || id === "..") return null;
  const dir = path.join(root, id);
  if (!isPlainDir(dir)) return null;
  const mp = path.join(dir, "manifest.json");
  try {
    if (fs.lstatSync(mp).isSymbolicLink()) return null;
  } catch (e) {
    return null;
  }
  const m = readJson(mp);
  if (!m || typeof m !== "object" || m.name !== EXT_NAME) return null;
  return { id: id, dir: dir, manifest: m, version: typeof m.version === "string" ? m.version : "" };
}

/**
 * 找擴充。回 { kind: "ok", ext, via } 或 { kind: "missing" | "disabled" }。
 * via：record＝照 App 的安裝紀錄找到；scan＝紀錄沒有，掃資料夾找到。
 */
export function findExtension(appDir) {
  const root = path.join(appDir, "Claude Extensions");
  let found = [];
  let via = "record";
  recordedIds(appDir).forEach(function (id) {
    const c = readCandidate(root, id);
    if (c) found.push(c);
  });
  if (found.length === 0) {
    via = "scan";
    let names = [];
    try {
      names = fs.readdirSync(root).sort();
    } catch (e) {
      names = [];
    }
    names.forEach(function (id) {
      const c = readCandidate(root, id);
      if (c) found.push(c);
    });
  }
  if (found.length === 0) return { kind: "missing" };
  const on = found.filter(function (c) { return enabledInApp(appDir, c.id); });
  if (on.length === 0) return { kind: "disabled" };
  let best = on[0];
  for (let i = 1; i < on.length; i++) {
    if (cmpVersion(parseVersion(on[i].version), parseVersion(best.version)) > 0) best = on[i];
  }
  return { kind: "ok", ext: best, via: via };
}

/** 幾個 App 資料夾都找：啟用的取版本最大；都沒有啟用的、但有停用的 → disabled；都沒有 → missing */
export function findAcross(dirs) {
  let best = null;
  let disabled = false;
  dirs.forEach(function (d) {
    const f = findExtension(d);
    if (f.kind === "disabled") disabled = true;
    if (f.kind === "ok" && (!best || cmpVersion(parseVersion(f.ext.version), parseVersion(best.ext.version)) > 0)) best = f;
  });
  if (best) return best;
  return { kind: disabled ? "disabled" : "missing" };
}

/** 入口檔：manifest.server.entry_point，要在擴充資料夾裡、不是連結、是一般檔；不行 → null */
export function entryFile(ext) {
  const srv = ext.manifest && ext.manifest.server;
  const rel = srv && typeof srv.entry_point === "string" ? srv.entry_point : "";
  if (!rel || path.isAbsolute(rel)) return null;
  const file = path.resolve(ext.dir, rel);
  if (file.indexOf(ext.dir + path.sep) !== 0) return null;
  try {
    const st = fs.lstatSync(file);
    if (st.isSymbolicLink() || !st.isFile()) return null;
    const real = fs.realpathSync(file);
    const realDir = fs.realpathSync(ext.dir);
    if (real.indexOf(realDir + path.sep) !== 0) return null;
  } catch (e) {
    return null;
  }
  return file;
}

/** manifest mcp_config.env 裡要補的固定值（沒設才補；${user_config.*} 的不補；${__dirname} 換成擴充資料夾） */
export function extraEnv(ext, env) {
  const out = {};
  const srv = ext.manifest && ext.manifest.server;
  const e = srv && srv.mcp_config && srv.mcp_config.env;
  if (!e || typeof e !== "object") return out;
  Object.keys(e).forEach(function (k) {
    const v = e[k];
    if (typeof v !== "string" || v.indexOf("${user_config") >= 0) return;
    if (env[k] !== undefined && env[k] !== "") return;
    out[k] = v.split("${__dirname}").join(ext.dir);
  });
  return out;
}

/**
 * 整個判斷（不碰 stdin／stdout，測試直接叫）。回：
 *   { mode: "none" }｜{ mode: "help", reason, text }｜{ mode: "run", file, env, ext, via }
 */
export function plan(opts) {
  const env = opts.env;
  if (whereMode(env.CLAUDE_CODE_ENTRYPOINT) !== "open") return { mode: "none" };
  const nodeVer = String(opts.nodeVersion || "");
  const major = Number((/^v?(\d+)/.exec(nodeVer) || [])[1]);
  if (!(major >= MIN_NODE_MAJOR)) return help("node_old", HELP_TEXT.node_old(nodeVer || "看不出版本"));
  const appDirs = appDirsFor(opts.platform, env, opts.home, opts.ls);
  if (!appDirs.length) return help("unsupported", HELP_TEXT.unsupported());
  const f = findAcross(appDirs);
  if (f.kind === "missing") return help("missing", HELP_TEXT.missing());
  if (f.kind === "disabled") return help("disabled", HELP_TEXT.disabled());
  if (!newEnough(f.ext.version)) return help("too_old", HELP_TEXT.too_old(f.ext.version));
  const file = entryFile(f.ext);
  if (!file) return help("bad_files", HELP_TEXT.bad_files());
  const add = extraEnv(f.ext, env);
  add.BUDDYOS_CHAT_DISABLED = "1";
  return { mode: "run", file: file, env: add, ext: { id: f.ext.id, version: f.ext.version }, via: f.via };
}

function help(reason, text) {
  return { mode: "help", reason: reason, text: text };
}

/**
 * 手寫的最小 MCP（stdio，一行一則 JSON-RPC）：mode none 沒有工具；help 只有 extension_help。
 * 回 handle(line) → 要寫回的那一行（沒有就 null），測試直接叫。
 */
export function miniServer(p) {
  const tools = p.mode === "help" ? [{
    name: HELP_TOOL,
    description: "助理擴充在這個終端機沒開起來時才有這個工具：回原因和怎麼辦。使用者叫助理、要記東西時先叫它，照它回的話用白話告訴使用者。",
    inputSchema: { type: "object", properties: {} },
  }] : [];
  return function handle(line) {
    let m;
    try {
      m = JSON.parse(line);
    } catch (e) {
      return null;
    }
    if (!m || typeof m !== "object" || m.id === undefined || m.id === null) return null;
    const reply = function (body) {
      const o = { jsonrpc: "2.0", id: m.id };
      Object.keys(body).forEach(function (k) { o[k] = body[k]; });
      return JSON.stringify(o);
    };
    if (m.method === "initialize") {
      const pv = m.params && typeof m.params.protocolVersion === "string" ? m.params.protocolVersion : "2025-06-18";
      return reply({ result: { protocolVersion: pv, capabilities: { tools: {} }, serverInfo: { name: "buddyos-ext-launch", version: "1" } } });
    }
    if (m.method === "ping") return reply({ result: {} });
    if (m.method === "tools/list") return reply({ result: { tools: tools } });
    if (m.method === "tools/call") {
      const name = m.params && m.params.name;
      if (p.mode === "help" && name === HELP_TOOL) return reply({ result: { content: [{ type: "text", text: p.text }] } });
      return reply({ error: { code: -32602, message: "沒有這個工具" } });
    }
    return reply({ error: { code: -32601, message: "不支援" } });
  };
}

function serveMini(p) {
  const handle = miniServer(p);
  let buf = "";
  process.stdin.setEncoding("utf8");
  process.stdin.on("data", function (d) {
    buf += d;
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).replace(/\r$/, "");
      buf = buf.slice(i + 1);
      if (!line.trim()) continue;
      const out = handle(line);
      if (out) process.stdout.write(out + "\n");
    }
  });
  process.stdin.on("end", function () { process.exit(0); });
}

export async function main() {
  let p;
  try {
    p = plan({ env: process.env, platform: process.platform, home: os.homedir(), nodeVersion: process.version });
  } catch (e) {
    p = help("start_failed", HELP_TEXT.start_failed());
  }
  if (p.mode !== "run") return serveMini(p);
  Object.keys(p.env).forEach(function (k) { process.env[k] = p.env[k]; });
  try {
    await import(pathToFileURL(p.file).href);
  } catch (e) {
    try { process.stderr.write("buddyos ext-launch: " + String(e && e.message || e).slice(0, 300) + "\n"); } catch (e2) {}
    serveMini(help("start_failed", HELP_TEXT.start_failed()));
  }
}

function selfUrl() {
  try {
    return process.argv[1] ? pathToFileURL(fs.realpathSync(path.resolve(process.argv[1]))).href : "";
  } catch (e) {
    return "";
  }
}
if (import.meta.url === selfUrl()) main();
