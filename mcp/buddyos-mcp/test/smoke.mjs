// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
// smoke test：用 MCP client 透過 stdio 啟動 server，對「暫存的假助理資料夾」測試。
// 絕不碰真的助理資料夾：所有路徑都在 SMOKE_BASE（沒給就用 os.tmpdir()）底下自己建，結束後留著方便檢查（印出路徑）。

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { spawnSync } from "node:child_process";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

const here = path.dirname(fileURLToPath(import.meta.url));
// 可用 SMOKE_SERVER 指定別的 server 進入點（例：解開 .mcpb 後的 server/index.mjs）
const SERVER = process.env.SMOKE_SERVER || path.join(here, "..", "server", "index.js");
// 效能、單元測試直接載入同一份 lib.js（跟 SERVER 同資料夾，解開 .mcpb 測時也是測包裡那份）
// 測打包好的單一檔（解開 .mcpb 後的 server/index.mjs）時旁邊沒有 lib.js，改載原始碼的 lib.js（也可用 SMOKE_LIB 指定）
const libNextToServer = path.join(path.dirname(SERVER), "lib.js");
const LIB = process.env.SMOKE_LIB || (fs.existsSync(libNextToServer) ? libNextToServer : path.join(here, "..", "server", "lib.js"));
// 時區：SMOKE_TZ 指定 server 的 BUDDYOS_TIMEZONE（例：SMOKE_TZ=system 照這個版本的 manifest 測、SMOKE_TZ=America/New_York）；
// 沒給 → 不帶，server 用預設 Asia/Taipei。這裡載入的 lib 也照同一個值，期望的字樣從 lib.TIMEZONE 算。
const SMOKE_TZ = process.env.SMOKE_TZ;
if (SMOKE_TZ === undefined) delete process.env.BUDDYOS_TIMEZONE;
else process.env.BUDDYOS_TIMEZONE = SMOKE_TZ;
const lib = await import(pathToFileURL(LIB).href);
const TZL = lib.TIMEZONE.label;
const tzToday = () => {
  const p = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", { timeZone: lib.TIMEZONE.tz, year: "numeric", month: "2-digit", day: "2-digit" })
      .formatToParts(new Date())
      .map((x) => [x.type, x.value]),
  );
  return `${p.year}-${p.month}-${p.day}`;
};

const baseParent = process.env.SMOKE_BASE || os.tmpdir();
fs.mkdirSync(baseParent, { recursive: true });
const base = fs.realpathSync(fs.mkdtempSync(path.join(baseParent, "buddyos-mcp-smoke-")));
// 真的助理資料夾都在 ~/Documents/Agent/ 底下：暫存區不准在那裡面
if (base.startsWith(path.join(os.homedir(), "Documents", "Agent") + path.sep)) throw new Error("暫存路徑不該在真的助理資料夾裡");

// 用 node 去掉型別直接跑 plugin 的 .ts 檔：Node 22.6 以前沒有 --experimental-strip-types，帶了會直接報錯、誤紅。
// 先拿一個小 .ts 試一次，跑不動就略過那幾項（印「略過」、不算失敗）。SMOKE_TS_NODE 可指定別的 node（測這段用）。
const TS_NODE = process.env.SMOKE_TS_NODE || process.execPath;
let tsProbe = null;
function canStripTypes(tmpDir) {
  if (tsProbe === null) {
    const f = path.join(tmpDir, "strip-types-probe.ts");
    fs.writeFileSync(f, "export const n: number = 1;\n");
    const r = spawnSync(TS_NODE, ["--experimental-strip-types", "--no-warnings", "--input-type=module", "-e",
      `const m = await import(${JSON.stringify(pathToFileURL(f).href)}); process.stdout.write(String(m.n));`], { encoding: "utf8" });
    tsProbe = r.status === 0 && r.stdout === "1";
  }
  return tsProbe;
}
function skipNoStripTypes(name) {
  console.log(`  － 略過：${name}（這個 node 不能去掉型別跑 .ts：${TS_NODE}）`);
}

let pass = 0;
let fail = 0;
function check(name, ok, detail = "") {
  if (ok) {
    pass++;
    console.log(`  ✓ ${name}`);
  } else {
    fail++;
    console.log(`  ✗ ${name}${detail ? `\n      ${detail}` : ""}`);
  }
}

function makeFakeAssistant(name) {
  const dir = path.join(base, name);
  fs.mkdirSync(path.join(dir, "000_Agent", "profile"), { recursive: true });
  fs.mkdirSync(path.join(dir, "000_Agent", "memory"), { recursive: true });
  fs.mkdirSync(path.join(dir, "100_Todo"), { recursive: true });
  fs.writeFileSync(path.join(dir, "AGENTS.md"), "# 假助理規則\n只用繁體中文。\n## 我的 NEVER／ALWAYS 清單\n- NEVER：測試規則 X\n");
  fs.writeFileSync(path.join(dir, "000_Agent/profile/user.md"), "# 主人\n稱呼：測試主人\n");
  fs.writeFileSync(path.join(dir, "000_Agent/profile/soul.md"), "# 我是誰\n- 名字：測試Dee\n"); // 0.4.2 起名字從這行讀
  // 故意不建 MEMORY.md，測「沒有這個檔」
  return dir;
}

// 會改檔的工具：都要帶 read_rules 回的通行碼
const WRITE_TOOLS = new Set(["write_file", "edit_file", "add_note", "delete_note", "complete_todo", "write_journal", "answer_question"]);
const tokenOf = (t) => (String(t).match(/rules_token：([0-9a-f]{24})/) || [])[1];

// withServer 會先呼叫一次 read_rules 拿通行碼，之後 c.callTool 對改檔工具自動帶上（參數裡已經有 rules_token 就不動）；
// 測通行碼本身用 c.rawCallTool（完全不自動帶）。c.token 是這次啟動的通行碼（read_rules 失敗時是 undefined）。
// assistant_dir 沒填會讀地址卡 ~/.buddyos/home，所以 HOME 一律指到暫存的假家目錄（預設沒有地址卡），
// 絕不讓 server 讀到真的 ~/.buddyos/home。legacyName 是舊版的 ASSISTANT_NAME 環境變數，要被忽略。
const EMPTY_HOME = path.join(base, "home-empty");
fs.mkdirSync(EMPTY_HOME, { recursive: true });
async function withServer(assistantDir, fn, legacyName = "舊設定名字", { home = EMPTY_HOME } = {}) {
  // Chat 助理會讀鑰匙圈的 Claude 憑證：smoke 一律換成不存在的項目名，絕不讀到真的
  const env = { PATH: process.env.PATH, HOME: home, USERPROFILE: home, ASSISTANT_NAME: legacyName, CLAUDE_OAUTH_KEYCHAIN_SERVICE: "buddyos-smoke-no-such-item" };
  if (assistantDir !== undefined) env.ASSISTANT_DIR = assistantDir;
  if (SMOKE_TZ !== undefined) env.BUDDYOS_TIMEZONE = SMOKE_TZ;
  const transport = new StdioClientTransport({
    command: process.execPath,
    args: [SERVER],
    env,
    stderr: "pipe",
  });
  const client = new Client({ name: "smoke", version: "0.0.0" });
  await client.connect(transport);
  const raw = client.callTool.bind(client);
  client.rawCallTool = raw;
  try {
    const rr = await raw({ name: "read_rules", arguments: {} });
    client.token = rr.isError ? undefined : tokenOf(text(rr));
  } catch {
    client.token = undefined;
  }
  client.callTool = (req, ...rest) =>
    WRITE_TOOLS.has(req.name) && client.token && !("rules_token" in (req.arguments || {}))
      ? raw({ ...req, arguments: { ...(req.arguments || {}), rules_token: client.token } }, ...rest)
      : raw(req, ...rest);
  try {
    return await fn(client);
  } finally {
    await client.close();
  }
}

const text = (r) => (r.content || []).map((c) => c.text).join("\n");

/**
 * 假的 claude：放在 <home>/.local/bin（擴充找 claude 的第一個位置），不靠跑測試那台有沒有裝 Claude Code（CI 上沒有）。
 * 被叫成 `claude auth status --json` 時印 authJson、結束碼 code。
 * - Mac／Linux：sh 腳本 <home>/.local/bin/claude。
 * - Windows：擴充找的是 claude.exe，而且用 spawnSync 直接開（不經 cmd.exe，.cmd 開不起來）→ 把 node.exe 複製成 claude.exe；
 *   它被叫成 `claude.exe auth status --json` 時，node 會把第一個參數 auth 當腳本、從工作資料夾讀（擴充查登入狀態固定在家目錄跑），
 *   所以在 <home> 放一支叫 auth 的腳本印 authJson。
 */
function makeFakeClaude(home, authJson, code = 1) {
  const bin = path.join(home, ".local", "bin");
  fs.mkdirSync(bin, { recursive: true });
  if (process.platform === "win32") {
    const exe = path.join(bin, "claude.exe");
    try { fs.linkSync(process.execPath, exe); } catch { fs.copyFileSync(process.execPath, exe); }
    fs.writeFileSync(path.join(home, "auth"), `process.stdout.write(${JSON.stringify(authJson)}); process.exitCode = ${code};\n`);
    return exe;
  }
  const sh = path.join(bin, "claude");
  fs.writeFileSync(sh, `#!/bin/sh\nprintf '%s' '${authJson}'\nexit ${code}\n`);
  fs.chmodSync(sh, 0o755);
  return sh;
}

// ---------- 1. 基本：instructions、工具清單、read_rules ----------
console.log("\n[1] read_rules 與 instructions");
const A = makeFakeAssistant("assistant-ok");
await withServer(A, async (c) => {
  const ins = c.getInstructions() || "";
  check("instructions 用「你的助理（名字：測試Dee）」顯示名字、觸發詞是「助理」", ins.includes("你的助理（名字：測試Dee）") && ins.includes("使用者叫「助理」") && ins.includes("read_rules") && ins.includes("add_note"), ins);
  check("0.4.2：名字從 soul.md 讀，舊設定的 ASSISTANT_NAME（舊設定名字）被忽略", !ins.includes("舊設定名字"), ins);
  check("instructions 不再有「/助理」、不把名字當觸發詞", !ins.includes("/助理") && !ins.includes("叫「測試Dee」"), ins);
  check("instructions 提到 5 個新工具與收工回 Claude Code", ["search_memory", "read_note", "list_todos", "complete_todo", "write_journal"].every((x) => ins.includes(x)) && ins.includes("收工") && ins.includes("回 Claude Code"), ins);
  check("instructions 開頭講記東西一律用 add_note、不要用 Todoist", ins.split("\n")[0].includes("add_note") && ins.split("\n")[0].includes("不要用 Todoist"), ins);
  check("instructions 第二行：回答前先用 search_memory 查、查不到才用其他方式、沒查過不說不認識", ins.split("\n")[1].includes("先用 search_memory 查助理資料夾") && ins.split("\n")[1].includes("查不到才改用其他方式") && ins.split("\n")[1].includes("不認識"), ins);
  check("server 版本是 0.10.1", c.getServerVersion()?.version === "0.10.1", JSON.stringify(c.getServerVersion()));
  const toolList = (await c.listTools()).tools;
  const tools = toolList.map((t) => t.name).sort();
  // 這個版本不帶 Chat 助理：CHAT_TOOLS 那段被打包程式拿掉，就只剩 12 個核心工具（沒有任何 Chat 助理工具）
  const BASE_TOOLS = ["add_note", "answer_question", "complete_todo", "delete_note", "edit_file", "list_questions", "list_todos", "read_note", "read_rules", "search_memory", "write_file", "write_journal"];
  let CHAT_TOOLS = [];
  const wantTools = [...BASE_TOOLS, ...CHAT_TOOLS].sort();
  check(CHAT_TOOLS.length ? "28 個工具（0.9.55 加 org_spaces_status／org_spaces_refresh；0.4.0 加 write_file、edit_file；0.7.0 加 list_questions、answer_question；Chat 助理 11 個，0.9.6 拿掉 claude_token、0.9.7 加 logout、0.9.12 加 groups／group_open／group_close、側欄改版加 create_space；組織登入拆分加三個組織登入工具）" : "這個版本：只有 12 個核心工具，沒有 Chat 助理工具", JSON.stringify(tools) === JSON.stringify(wantTools), JSON.stringify(tools));
  // 下一版：manifest 的 tools 要跟 server 真的註冊的一模一樣（漏列一個工具，打 .mcpb 才發現）。
  // manifest 在 server 資料夾的上一層：repo、這個版本輸出、解開的 .mcpb 都一樣
  {
    const mf = path.join(path.dirname(SERVER), "..", "manifest.json");
    let mTools = null;
    try { mTools = JSON.parse(fs.readFileSync(mf, "utf8")).tools.map((t) => t.name).sort(); } catch (e) { mTools = String(e); }
    check("manifest 列的工具＝server 註冊的工具（漏列、多列都紅）", JSON.stringify(mTools) === JSON.stringify(tools), `manifest ${JSON.stringify(mTools)}\nserver ${JSON.stringify(tools)}`);
  }
  if (!CHAT_TOOLS.length) check("這個版本：instructions 不提 Chat 助理", !ins.includes("Chat 助理") && !tools.some((n) => /^chat_/.test(n)), ins);
  check("工具說明都沒有「/助理」", toolList.every((t) => !(t.description || "").includes("/助理") && !(t.title || "").includes("/助理")));
  check("read_rules 說明寫明基本規矩在 buddyos skill、這裡是使用者自己的資料和個人規則", toolList.find((t) => t.name === "read_rules").description.includes("基本規矩在 buddyos plugin 的 buddyos skill") && toolList.find((t) => t.name === "read_rules").description.includes("使用者自己的資料和個人規則"));
  check("add_note 說明有「收工請回 Claude Code」", toolList.find((t) => t.name === "add_note").description.includes("收工請回 Claude Code"));
  const desc = (n) => toolList.find((t) => t.name === n)?.description || "";
  check("read_rules 描述含「你的助理（名字：測試Dee）」與「第一步先呼叫」", desc("read_rules").includes("你的助理（名字：測試Dee）") && desc("read_rules").includes("第一步先呼叫"), desc("read_rules"));
  check("add_note 描述含助理名字與「不要用 Todoist」", desc("add_note").includes("測試Dee") && desc("add_note").includes("不要用 Todoist"), desc("add_note"));
  check("search_memory 描述：回答前先查、查不到才用其他方式、沒查過不說不認識、保留換講法再找", desc("search_memory").startsWith("回答跟使用者工作") && desc("search_memory").includes("查不到才改用其他方式") && desc("search_memory").includes("不認識") && desc("search_memory").includes("換幾個講法再找一次"), desc("search_memory"));

  const r = await c.callTool({ name: "read_rules", arguments: {} });
  const t = text(r);
  check("read_rules 沒報錯", !r.isError, t);
  check("開頭有「請照做」說明、講明基本規矩在 buddyos skill", t.split("\n")[0].includes("請照做") && t.split("\n")[0].includes("基本規矩在 buddyos plugin 的 buddyos skill"));
  check("含 AGENTS.md 全文（含個人清單）", t.includes("===== AGENTS.md =====") && t.includes("- NEVER：測試規則 X"));
  check("含 user.md、soul.md", t.includes("稱呼：測試主人") && t.includes("名字：測試Dee"));
  check("MEMORY.md 不存在 → 標「沒有這個檔」", /===== 000_Agent\/memory\/MEMORY\.md =====\n（沒有這個檔）/.test(t));
});

// ---------- 2. add_note 寫入 ----------
console.log("\n[2] add_note 寫入");
await withServer(A, async (c) => {
  const r1 = await c.callTool({ name: "add_note", arguments: { content: "週五前回廠商報價（測試）", kind: "待辦", source: "chat" } });
  check("第 1 筆成功", !r1.isError && text(r1).includes("第 1 筆"), text(r1));
  const r2 = await c.callTool({ name: "add_note", arguments: { content: "訂單 2026-10-21 的沙發不能水洗；陳先生（電話見訂單系統）" } });
  check("第 2 筆成功（沒填 kind/source；日期不會被當市話）", !r2.isError && text(r2).includes("第 2 筆"), text(r2));
  const r3 = await c.callTool({ name: "add_note", arguments: { content: "訂單編號 1234567812345678（16 碼但 Luhn 不過，不是卡號）", kind: "參考", source: "Cowork" } });
  check("第 3 筆成功（Luhn 不過的長數字不擋）", !r3.isError && text(r3).includes("第 3 筆"), text(r3));
  const r4 = await c.callTool({ name: "add_note", arguments: { content: "x", kind: "亂填" } });
  check("kind 不在選項內 → 參數驗證擋下", !!r4.isError, text(r4));

  const f = fs.readFileSync(path.join(A, "100_Todo", "待整理.md"), "utf8");
  check("檔頭有說明那一行", f.includes("chat／Cowork 透過 buddyos-mcp 記的，回 Claude Code 時由助理照 buddyos-remember 歸檔"));
  check(`有時間（${TZL}）、類型、來源`, new RegExp(`## 第 1 筆｜\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}（${TZL}）\\n- 類型：待辦\\n- 來源：chat`).test(f), f);
  check("沒填的 kind/source 用「其他／未註明」", f.includes("- 類型：其他\n- 來源：未註明"));
  check("共 3 筆、只 append", (f.match(/^## 第 \d+ 筆/gm) || []).length === 3);
  console.log("\n  --- 待整理.md 實際內容 ---\n" + f.replace(/^/gm, "  | ") + "\n  --- 結束 ---");
});

// ---------- 3. 個資擋下 ----------
console.log("\n[3] 個資擋下");
const piiCases = [
  ["手機（連寫）", "客戶手機 0912345678 記一下", "手機號碼"],
  ["手機（含 -）", "客戶手機 0912-345-678", "手機號碼"],
  ["手機（含空白）", "客戶手機 0912 345 678", "手機號碼"],
  ["市話 02-xxxxxxxx", "公司電話 02-27001234", "市話號碼"],
  ["市話 (04)xxxx-xxxx", "門市 (04)2345-6789", "市話號碼"],
  ["市話 037-xxxxxx", "苗栗 037-123456", "市話號碼"],
  ["身分證字號", "身分證 A123456789", "身分證字號"],
  ["信用卡號（空白）", "卡號 4111 1111 1111 1111", "信用卡號"],
  ["信用卡號（-）", "卡號 5500-0000-0000-0004", "信用卡號"],
  ["Email", "寄到 someone@example.com", "Email"],
  ["source 欄位的個資也擋", null, "Email"],
];
await withServer(A, async (c) => {
  const before = fs.readFileSync(path.join(A, "100_Todo", "待整理.md"), "utf8");
  for (const [name, content, label] of piiCases) {
    const args = content ? { content } : { content: "正常內容", source: "a@b.com" };
    const r = await c.callTool({ name: "add_note", arguments: args });
    const t = text(r);
    check(`${name} → 拒收（${label}）`, r.isError && t.includes(label) && t.includes("代稱"), t);
  }
  const after = fs.readFileSync(path.join(A, "100_Todo", "待整理.md"), "utf8");
  check("被擋的都沒寫進檔", before === after);
});

// ---------- 4. 路徑逃逸與資料夾錯誤 ----------
console.log("\n[4] 路徑逃逸與錯誤設定");
const outside = path.join(base, "outside");
fs.mkdirSync(outside);
const outsideFile = path.join(outside, "secret.md");
fs.writeFileSync(outsideFile, "外面的檔，不該被改\n");

// 4a. 待整理.md 是 symlink 指到外面
const B = makeFakeAssistant("assistant-file-symlink");
fs.symlinkSync(outsideFile, path.join(B, "100_Todo", "待整理.md"));
await withServer(B, async (c) => {
  const r = await c.callTool({ name: "add_note", arguments: { content: "想寫到外面" } });
  check("待整理.md 是連到外面的 symlink → 拒寫", r.isError && text(r).includes("拒寫"), text(r));
});

// 4b. 100_Todo 是 symlink 指到外面
const C = makeFakeAssistant("assistant-dir-symlink");
fs.rmdirSync(path.join(C, "100_Todo"));
fs.symlinkSync(outside, path.join(C, "100_Todo"));
await withServer(C, async (c) => {
  const r = await c.callTool({ name: "add_note", arguments: { content: "想寫到外面" } });
  check("100_Todo 是連到外面的 symlink → 拒寫", r.isError && text(r).includes("拒寫"), text(r));
});
check("外面的檔沒被改", fs.readFileSync(outsideFile, "utf8") === "外面的檔，不該被改\n");
check("外面資料夾沒多出待整理.md", !fs.existsSync(path.join(outside, "待整理.md")));

// 4c. 規則檔是 symlink 指到外面 → read_rules 不讀
const D = makeFakeAssistant("assistant-rule-symlink");
fs.unlinkSync(path.join(D, "000_Agent/profile/user.md"));
fs.symlinkSync(outsideFile, path.join(D, "000_Agent/profile/user.md"));
await withServer(D, async (c) => {
  const r = await c.callTool({ name: "read_rules", arguments: {} });
  const t = text(r);
  check("user.md 連到外面 → read_rules 不讀它的內容", !r.isError && t.includes("基於安全不讀") && !t.includes("外面的檔"), t);
});

// 4d. assistant_dir 用 .. 繞到沒有 AGENTS.md 的地方
await withServer(path.join(A, "..", "outside"), async (c) => {
  const r1 = await c.callTool({ name: "read_rules", arguments: {} });
  check("assistant_dir 經 .. 指到非助理資料夾 → read_rules 回「沒有 AGENTS.md」", r1.isError && text(r1).includes("沒有 AGENTS.md"), text(r1));
  const r2 = await c.callTool({ name: "add_note", arguments: { content: "x" } });
  check("同上 → add_note 也拒絕", r2.isError && text(r2).includes("沒有 AGENTS.md"), text(r2));
});

// 4e. 資料夾不存在、沒設定
await withServer(path.join(base, "not-exist"), async (c) => {
  const r = await c.callTool({ name: "read_rules", arguments: {} });
  check("資料夾不存在 → 清楚錯誤", r.isError && text(r).includes("找不到助理資料夾"), text(r));
});
await withServer("", async (c) => {
  const r = await c.callTool({ name: "add_note", arguments: { content: "x" } });
  check("沒設定 assistant_dir → 清楚錯誤", r.isError && text(r).includes("還沒設定助理資料夾"), text(r));
});

// 4f. 100_Todo 不存在 → 自動建
const E = makeFakeAssistant("assistant-no-todo");
fs.rmdirSync(path.join(E, "100_Todo"));
await withServer(E, async (c) => {
  const r = await c.callTool({ name: "add_note", arguments: { content: "沒有 100_Todo 也能記" } });
  check("100_Todo 不存在 → 自動建並寫入第 1 筆", !r.isError && fs.existsSync(path.join(E, "100_Todo", "待整理.md")), text(r));
});

// =====================================================================
// 0.2.0 新工具
// =====================================================================

const w = (dir, rel, body) => {
  const f = path.join(dir, ...rel.split("/"));
  fs.mkdirSync(path.dirname(f), { recursive: true });
  fs.writeFileSync(f, body);
  return f;
};
const BIG = "x".repeat(600 * 1024);

// 豐富一點的假助理（結構照真的助理資料夾：000_Agent、100_Todo、200_Reference、300_Journal、400_Project）
function makeRich(name) {
  const R = path.join(base, name);
  w(R, "AGENTS.md", "# 助理\n在這個資料夾開對話，先叫 buddyos skill。\n## 我的 NEVER／ALWAYS 清單\n- NEVER：測試個人規則 Y\n");
  w(R, "000_Agent/profile/user.md", "# 主人\n稱呼：測試主人\n- 日記：要\n");
  w(R, "000_Agent/profile/soul.md", "# 我是誰\n- 講話方式：\n- 名字：\n"); // 範本原樣：名字還沒填
  w(R, "000_Agent/memory/MEMORY.md", "# 記憶索引\n## 索引\n- [200_Reference/沙發保養.md](../../200_Reference/沙發保養.md) — 沙發怎麼保養\n");
  w(R, "000_Agent/memory/feedback_reply.md", "# 回覆長度\n- 回覆不要那麼長（記錄日期：2026-10-01）\n");
  w(R, "000_Agent/scripts/secret.md", "沙發 腳本資料夾不該被搜到\n");
  w(R, "100_Todo/廠商報價.md", "# 廠商報價\n- [ ] 回廠商報價（記錄日期：2026-10-20）\n  - 週五前\n  - [ ] 確認運費\n- [x] 已完成的（記錄日期：2026-10-01）\n- [ ] 第二件待辦\n");
  w(R, "100_Todo/README.md", "# 100_Todo\n- [ ] README 範例不該列\n");
  w(R, "100_Todo/00_待辦總表.md", "# 待辦總表\n```tasks\n- [ ] 總表程式區塊不該列\n```\n");
  w(R, "100_Todo/程式區塊.md", "# 程式區塊\n```\n- [ ] 區塊裡的不該列\n```\n- [ ] 區塊外的要列\n");
  w(R, "100_Todo/archive/舊.md", "# 舊\n- [ ] 封存的不該列\n");
  w(R, "100_Todo/drafts/草稿.md", "# 草稿\n- [ ] 草稿的不該列\n");
  w(R, "100_Todo/換行.md", "# 換行\r\n- [ ] Windows 換行的待辦\r\n  - 細節\r\n");
  w(R, "100_Todo/個資.md", "# 個資\n- [ ] 寄信給 someone@example.com\n");
  w(R, "100_Todo/大待辦.md", "# 大待辦\n- [ ] 大檔待辦\n" + BIG + "\n");
  w(R, "100_Todo/.hidden/沙發.md", "沙發 隱藏資料夾\n");
  w(R, "200_Reference/沙發保養.md", "# 沙發保養\n- 這款沙發不能水洗（記錄日期：2026-10-01）\n");
  w(R, "200_Reference/物流.md", "# 物流\n- 週五下午物流不收件\n");
  w(R, "200_Reference/大檔.md", "沙發 大檔\n" + BIG);
  w(R, "200_Reference/筆記.txt", "沙發 txt\n");
  w(R, "300_Journal/2026-10/2026-10-01.md", "# 2026-10-01 日記\n沙發 日記內容不該被搜到\n");
  w(R, "400_Project/README.md", "沙發 400_Project 第一層 README 不算專案內\n- [ ] 第一層不該列\n");
  w(R, "400_Project/周年慶/README.md", "# 周年慶\n- [ ] 名片的勾選框不該列\n");
  w(R, "400_Project/周年慶/企劃.md", "# 企劃\n- 主打沙發特價\n");
  w(R, "400_Project/周年慶/周年慶_待辦.md", "# 周年慶 待辦\n\n## 進行中\n- [ ] 跟設計對稿（記錄日期：2026-10-20）\n\n## 等別人回覆\n\n## 要討論\n\n## 想做\n- [ ] 做抽獎\n");
  // 連結：檔、資料夾指到外面，以及指到日記
  fs.symlinkSync(outsideFile, path.join(R, "200_Reference", "外面連結.md"));
  fs.symlinkSync(outside, path.join(R, "200_Reference", "外資料夾"));
  fs.symlinkSync(path.join(R, "300_Journal/2026-10/2026-10-01.md"), path.join(R, "200_Reference", "日記連結.md"));
  w(path.dirname(outsideFile), "外面待辦.md", "# 外面\n- [ ] 外面的待辦\n");
  fs.symlinkSync(path.join(outside, "外面待辦.md"), path.join(R, "100_Todo", "外面待辦.md"));
  const outProj = path.join(base, "outside-proj");
  w(outProj, "外專案_待辦.md", "# 外專案 待辦\n- [ ] 外專案的待辦\n");
  fs.symlinkSync(outProj, path.join(R, "400_Project", "外專案"));
  return R;
}

const R = makeRich("assistant-rich");
const snapshotOutside = () =>
  JSON.stringify([outside, path.join(base, "outside-proj")].map((d) => fs.readdirSync(d).sort().map((f) => [f, fs.lstatSync(path.join(d, f)).isFile() ? fs.readFileSync(path.join(d, f), "utf8") : "dir"])));
const outsideBefore = snapshotOutside();
const parse = (r) => {
  try {
    return JSON.parse(text(r));
  } catch {
    return null;
  }
};

// ---------- 5. search_memory ----------
console.log("\n[5] search_memory");
await withServer(R, async (c) => {
  let r = await c.callTool({ name: "search_memory", arguments: { query: "沙發" } });
  let j = parse(r);
  check("沙發：沒報錯、回 JSON", !r.isError && j, text(r));
  const paths = (j?.results || []).map((x) => x.path);
  check("找到 200_Reference/沙發保養.md 和 400_Project/周年慶/企劃.md", paths.includes("200_Reference/沙發保養.md") && paths.includes("400_Project/周年慶/企劃.md"), JSON.stringify(paths));
  check("每筆都有 path、line、snippet", (j?.results || []).every((x) => typeof x.path === "string" && Number.isInteger(x.line) && typeof x.snippet === "string"));
  check("MEMORY.md 索引命中另外列在 index_hits", j?.index_hits?.length === 1 && j.index_hits[0].path === "000_Agent/memory/MEMORY.md" && j.index_hits[0].line === 3, JSON.stringify(j?.index_hits));
  check("不搜 300_Journal、000_Agent/scripts、隱藏資料夾、第一層 400_Project/README", !paths.some((p) => p.startsWith("300_Journal") || p.startsWith("000_Agent/scripts") || p.includes("/.") || p === "400_Project/README.md"), JSON.stringify(paths));
  check("不跟著連結到外面、也不經連結讀日記", !text(r).includes("外面的檔") && !text(r).includes("日記內容") && j?.skipped_links >= 3, text(r));
  check("只搜 .md（筆記.txt 不在）", !paths.includes("200_Reference/筆記.txt"));
  check("大檔（600 KB）跳過並計數", j?.skipped_large >= 1 && !paths.includes("200_Reference/大檔.md"), JSON.stringify({ s: j?.skipped_large, paths }));
  check("回傳只有相對路徑（不含助理資料夾的絕對路徑）", !text(r).includes(R) && !text(r).includes(base));

  r = await c.callTool({ name: "search_memory", arguments: { query: "沙發 水洗" } });
  j = parse(r);
  check("多個關鍵字：同一行全部都有才算", j?.results?.length === 1 && j.results[0].path === "200_Reference/沙發保養.md" && j.results[0].line === 2, text(r));
  r = await c.callTool({ name: "search_memory", arguments: { query: "完全沒有的字 物流" } });
  j = parse(r);
  check("全部都有的找不到 → 改找任一個", j?.results?.some((x) => x.path === "200_Reference/物流.md") && j.match.includes("任一個"), text(r));
  r = await c.callTool({ name: "search_memory", arguments: { query: "沙發", limit: 1 } });
  j = parse(r);
  check("limit 1 → 只回 1 筆、truncated", j?.results?.length === 1 && j.truncated === true, text(r));
  r = await c.callTool({ name: "search_memory", arguments: { query: "沙發", limit: 21 } });
  check("limit 超過 20 → 參數驗證擋下", !!r.isError, text(r));
  r = await c.callTool({ name: "search_memory", arguments: { query: "" } });
  check("query 空 → 擋下", !!r.isError, text(r));
  r = await c.callTool({ name: "search_memory", arguments: { query: "查無此字串zzz" } });
  j = parse(r);
  check("找不到 → results 空、不報錯", !r.isError && j?.results?.length === 0 && j?.index_hits?.length === 0, text(r));
});

// ---------- 6. read_note ----------
console.log("\n[6] read_note");
await withServer(R, async (c) => {
  let r = await c.callTool({ name: "read_note", arguments: { path: "200_Reference/沙發保養.md" } });
  check("正常讀全文", !r.isError && text(r).includes("這款沙發不能水洗") && text(r).startsWith("===== 200_Reference/沙發保養.md ====="), text(r));
  r = await c.callTool({ name: "read_note", arguments: { path: "400_Project/周年慶/企劃.md" } });
  check("專案資料夾裡的檔可讀", !r.isError && text(r).includes("主打沙發特價"), text(r));
  r = await c.callTool({ name: "read_note", arguments: { path: "000_Agent/memory/MEMORY.md" } });
  check("MEMORY.md 可讀", !r.isError && text(r).includes("沙發怎麼保養"), text(r));
  const bad = [
    ["../outside/secret.md（..）", "../outside/secret.md", "不能有 .."],
    ["200_Reference/../../outside/secret.md", "200_Reference/../../outside/secret.md", "不能有 .."],
    ["絕對路徑", outsideFile, "相對路徑"],
    ["~ 開頭", "~/secret.md", "相對路徑"],
    [".git", ".git/config", "隱藏"],
    ["隱藏資料夾", "100_Todo/.hidden/沙發.md", "隱藏"],
    ["檔案 symlink 到外面", "200_Reference/外面連結.md", "外面"],
    ["資料夾 symlink 到外面", "200_Reference/外資料夾/secret.md", "外面"],
    ["大檔", "200_Reference/大檔.md", "太大"],
    ["不存在", "200_Reference/沒有這個.md", "找不到"],
  ];
  for (const [n, p, kw] of bad) {
    r = await c.callTool({ name: "read_note", arguments: { path: p } });
    check(`${n} → 拒絕（${kw}）`, r.isError && text(r).includes(kw) && !text(r).includes("外面的檔") && !text(r).includes("日記內容"), text(r));
  }
  // read_note 範圍放寬到整個助理資料夾的文字檔：以前擋的這幾個現在讀得到
  const nowOk = [
    ["日記 300_Journal", "300_Journal/2026-10/2026-10-01.md", "日記內容不該被搜到"],
    ["000_Agent/scripts 裡的 .md", "000_Agent/scripts/secret.md", "腳本資料夾"],
    ["000_Agent/profile", "000_Agent/profile/user.md", "稱呼：測試主人"],
    ["AGENTS.md（第一層）", "AGENTS.md", "測試個人規則 Y"],
    ["400_Project 第一層 README", "400_Project/README.md", "不算專案內"],
    [".txt", "200_Reference/筆記.txt", "沙發 txt"],
    ["資料夾裡的 symlink 指到日記（還在資料夾裡、也是文字檔）", "200_Reference/日記連結.md", "日記內容"],
  ];
  for (const [n, p, kw] of nowOk) {
    r = await c.callTool({ name: "read_note", arguments: { path: p } });
    check(`0.4.0 放寬：${n} → 讀得到`, !r.isError && text(r).includes(kw), text(r));
  }
});

// ---------- 7. list_todos ----------
console.log("\n[7] list_todos");
let todos;
await withServer(R, async (c) => {
  let r = await c.callTool({ name: "list_todos", arguments: {} });
  todos = parse(r);
  const ids = (todos?.items || []).map((x) => x.id);
  const texts = (todos?.items || []).map((x) => x.text);
  check("沒報錯、回 JSON", !r.isError && todos, text(r));
  check("列出 100_Todo 的待辦（含子待辦），id 是「路徑:行號」", ids.includes("100_Todo/廠商報價.md:2") && ids.includes("100_Todo/廠商報價.md:4") && ids.includes("100_Todo/廠商報價.md:6"), JSON.stringify(ids));
  check("text 是那一行原文", texts.includes("- [ ] 回廠商報價（記錄日期：2026-10-20）") && texts.includes("  - [ ] 確認運費"));
  check("打過勾的不列", !texts.some((t) => t.includes("已完成的")));
  check("列出專案待辦檔、帶分類標題", (todos?.items || []).some((x) => x.id === "400_Project/周年慶/周年慶_待辦.md:4" && x.heading === "進行中") && (todos?.items || []).some((x) => x.text === "- [ ] 做抽獎" && x.heading === "想做"), JSON.stringify(todos?.items));
  const notListed = ["README 範例", "總表程式區塊", "區塊裡的", "封存的", "草稿的", "名片的勾選框", "第一層不該列", "外面的待辦", "外專案的待辦", "大檔待辦"];
  check("不列：README、待辦總表、程式區塊、archive、drafts、名片、400_Project 第一層、連到外面的檔或專案、大檔", notListed.every((k) => !texts.some((t) => t.includes(k))), JSON.stringify(texts));
  check("程式區塊外的照列", texts.includes("- [ ] 區塊外的要列"));
  check("Windows 換行：text 不帶 \\r", texts.includes("- [ ] Windows 換行的待辦"));
  check("大檔跳過並計數", todos?.skipped_large === 1);
  check("回傳只有相對路徑", !text(r).includes(base));
  r = await c.callTool({ name: "list_todos", arguments: { scope: "400_Project" } });
  const j = parse(r);
  check("scope=400_Project 只列專案的", j?.items?.length === 2 && j.items.every((x) => x.id.startsWith("400_Project/")), text(r));
  r = await c.callTool({ name: "list_todos", arguments: { scope: "亂填" } });
  check("scope 不在選項 → 擋下", !!r.isError);
});

// ---------- 8. complete_todo ----------
console.log("\n[8] complete_todo");
const tdFile = path.join(R, "100_Todo", "廠商報價.md");
const tdBefore = fs.readFileSync(tdFile, "utf8");
await withServer(R, async (c) => {
  let r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/廠商報價.md:2", expected_text: "- [ ] 回廠商報價（記錄日期：2026-10-20）" } });
  check("正常打勾", !r.isError && text(r).includes("已打勾"), text(r));
  const after = fs.readFileSync(tdFile, "utf8");
  const bl = tdBefore.split("\n"), al = after.split("\n");
  check("只改那一行的 [ ] → [x]，不加日期、行數與長度不變", al[1] === "- [x] 回廠商報價（記錄日期：2026-10-20）" && bl.length === al.length && bl.every((x, i) => i === 1 || x === al[i]) && tdBefore.length === after.length, after);
  check("子待辦沒跟著勾", al[3] === "  - [ ] 確認運費");
  check("沒留下暫存檔", !fs.readdirSync(path.join(R, "100_Todo")).some((f) => f.includes("buddyos-mcp")));

  r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/廠商報價.md:2", expected_text: "- [ ] 回廠商報價（記錄日期：2026-10-20）" } });
  check("同一條再勾一次 → 內容不符拒絕", r.isError && text(r).includes("不一樣"), text(r));
  const snap = fs.readFileSync(tdFile, "utf8");
  r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/廠商報價.md:6", expected_text: "- [ ] 第二件待辦（改過）" } });
  check("expected_text 不符 → 拒絕、檔不變", r.isError && text(r).includes("不一樣") && fs.readFileSync(tdFile, "utf8") === snap, text(r));
  r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/廠商報價.md:6", expected_text: " - [ ] 第二件待辦" } });
  check("expected_text 多一個空白也拒絕", r.isError && fs.readFileSync(tdFile, "utf8") === snap, text(r));
  r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/廠商報價.md:1", expected_text: "# 廠商報價" } });
  check("不是待辦的行 → 拒絕", r.isError && text(r).includes("不是沒打勾的待辦"), text(r));
  r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/廠商報價.md:99", expected_text: "- [ ] x" } });
  check("行號超過 → 拒絕", r.isError && text(r).includes("沒有第 99 行"), text(r));
  r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/廠商報價.md:4", expected_text: "  - [ ] 確認運費" } });
  check("子待辦可以單獨勾", !r.isError && fs.readFileSync(tdFile, "utf8").split("\n")[3] === "  - [x] 確認運費", text(r));

  r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/換行.md:2", expected_text: "- [ ] Windows 換行的待辦" } });
  const crlf = fs.readFileSync(path.join(R, "100_Todo/換行.md"), "utf8");
  check("Windows 換行的檔：勾好、\\r\\n 保留", !r.isError && crlf === "# 換行\r\n- [x] Windows 換行的待辦\r\n  - 細節\r\n", JSON.stringify(crlf));
  r = await c.callTool({ name: "complete_todo", arguments: { id: "400_Project/周年慶/周年慶_待辦.md:4", expected_text: "- [ ] 跟設計對稿（記錄日期：2026-10-20）" } });
  check("專案待辦檔可勾、原地打勾", !r.isError && fs.readFileSync(path.join(R, "400_Project/周年慶/周年慶_待辦.md"), "utf8").split("\n")[3] === "- [x] 跟設計對稿（記錄日期：2026-10-20）", text(r));

  const bad = [
    ["../ 逃逸", "../outside/外面待辦.md:2", "- [ ] 外面的待辦", "不能有 .."],
    ["中間 ../ 逃逸", "100_Todo/../../outside/外面待辦.md:2", "- [ ] 外面的待辦", "不能有 .."],
    ["絕對路徑", `${path.join(outside, "外面待辦.md")}:2`, "- [ ] 外面的待辦", "相對路徑"],
    ["100_Todo 裡的 symlink 檔", "100_Todo/外面待辦.md:2", "- [ ] 外面的待辦", "連結"],
    ["symlink 的專案資料夾", "400_Project/外專案/外專案_待辦.md:2", "- [ ] 外專案的待辦", "連結"],
    ["不是待辦檔（200_Reference）", "200_Reference/沙發保養.md:2", "- 這款沙發不能水洗（記錄日期：2026-10-01）", "不是待辦檔"],
    ["archive 裡的", "100_Todo/archive/舊.md:2", "- [ ] 封存的不該列", "不是待辦檔"],
    ["README", "100_Todo/README.md:2", "- [ ] README 範例不該列", "不是待辦檔"],
    ["專案名片 README", "400_Project/周年慶/README.md:2", "- [ ] 名片的勾選框不該列", "不是待辦檔"],
    ["日記", "300_Journal/2026-10/2026-10-01.md:2", "沙發 日記內容不該被搜到", "不是待辦檔"],
    [".git", ".git/x.md:1", "- [ ] x", "隱藏"],
    ["個資那行", "100_Todo/個資.md:2", "- [ ] 寄信給 someone@example.com", "個資"],
    ["大檔", "100_Todo/大待辦.md:2", "- [ ] 大檔待辦", "太大"],
    ["程式區塊裡的假待辦", "100_Todo/程式區塊.md:3", "- [ ] 區塊裡的不該列", "不是沒打勾的待辦"],
    ["id 沒有行號（當新格式路徑看，不是日期開頭）", "100_Todo/廠商報價.md", "- [ ] x", "不是還沒做完的待辦檔"],
  ];
  const piiBefore = fs.readFileSync(path.join(R, "100_Todo/個資.md"), "utf8");
  for (const [n, id, et, kw] of bad) {
    r = await c.callTool({ name: "complete_todo", arguments: { id, expected_text: et } });
    check(`${n} → 拒絕（${kw}）`, r.isError && text(r).includes(kw), text(r));
  }
  check("個資那行的檔沒被改", fs.readFileSync(path.join(R, "100_Todo/個資.md"), "utf8") === piiBefore);
  check("所有資料夾都沒留下暫存檔", ![path.join(R, "100_Todo"), path.join(R, "400_Project/周年慶")].some((d) => fs.readdirSync(d).some((f) => f.includes("buddyos-mcp"))));
});
check("外面的檔、外面的專案都沒被改", snapshotOutside() === outsideBefore);

// ---------- 8b. 待辦新格式（一件一個檔）----------
console.log("\n[8b] 待辦新格式（一件一個檔）");
const todoHead = (o) =>
  ["---", ...["title", "status", "assign", "flow", "due", "project", "created", "done", "source"].map((k) => (o[k] ? `${k}: ${o[k]}` : `${k}:`)), "---", ""].join("\n");
const N = path.join(base, "assistant-todo-new");
w(N, "AGENTS.md", "# 助理\n");
w(N, "000_Agent/profile/soul.md", "# 我是誰\n- 名字：測試Dee\n");
const nA = "100_Todo/2026-10-26-1430-回廠商報價.md";
const nB = "100_Todo/2026-10-27-0900-看 OpenHands (x).md";
const nC = "100_Todo/2026-10-25-0900-沒狀態.md";
const nD = "400_Project/周年慶/todo/2026-10-20-1000-跟設計對稿.md";
const nE = "100_Todo/2026-10-28-0800-換行檔.md";
w(N, nA, todoHead({ title: "回廠商報價", status: "等回覆", assign: "阿明", flow: "採購", due: "2026-11-01", created: "2026-10-26", source: "2026-10-26 跟阿明的 Chat" }) + "\n# 回廠商報價\n\n- 等阿明給數字\n");
w(N, nB, todoHead({ title: '"看 OpenHands (x)"', status: "想做", created: "2026-10-27" }) + "\n# 看 OpenHands (x)\n");
w(N, nC, todoHead({ title: "沒狀態", created: "2026-10-25" }) + "\n# 沒狀態\n");
w(N, nD, todoHead({ title: "跟設計對稿", status: "進行中", due: "2026-10-31", project: "周年慶", created: "2026-10-20" }) + "\n# 跟設計對稿\n");
w(N, nE, (todoHead({ title: '"問 A: 要不要改"', status: "進行中", created: "2026-10-28" }) + "\n# 問 A: 要不要改\n").replace(/\n/g, "\r\n"));
w(N, "400_Project/周年慶/todo/archive/2026-10-01-0900-舊的做完了.md", todoHead({ title: "舊的做完了", status: "想做", project: "周年慶", created: "2026-10-01", done: "2026-10-02" }));
w(N, "100_Todo/archive/2026-10-01-0900-封存的.md", todoHead({ title: "封存的", status: "想做", created: "2026-10-01", done: "2026-10-02" }));
w(N, "100_Todo/drafts/2026-10-26-1500-草稿.md", todoHead({ title: "草稿不該列", status: "想做" }));
w(N, "100_Todo/todo總表.md", "# 待辦總表\n\n- [ ] 總表裡的不該列\n");
w(N, "100_Todo/00_待辦總表.md", "# 待辦總表\n- [ ] Obsidian 總覽不該列\n");
w(N, "100_Todo/README.md", "# 100_Todo\n- [ ] README 不該列\n");
w(N, "100_Todo/待整理.md", "# 待整理\n- [ ] 待整理不該列\n");
w(N, "100_Todo/舊主題.md", "# 舊主題\n- [ ] 還沒轉的舊待辦\n");
w(path.join(base, "outside-new"), "2026-10-29-0900-外面的.md", todoHead({ title: "外面的", status: "想做" }));
fs.symlinkSync(path.join(base, "outside-new", "2026-10-29-0900-外面的.md"), path.join(N, "100_Todo", "2026-10-29-0900-外面的.md"));
const ntRd = (rel) => fs.readFileSync(path.join(N, rel), "utf8");
const ntEx = (rel) => fs.existsSync(path.join(N, rel));
const ntToday = (() => {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
})();
const INDEX_HEAD =
  "# 待辦總表\n\n> 程式產生、不要手改，改待辦跟助理說。\n> 由 `000_Agent/scripts/todo/todo.py index` 產生；每件待辦是一個檔，放在 `100_Todo/` 第一層和 `400_Project/<專案>/todo/`。\n\n";

await withServer(N, async (c) => {
  let r = await c.callTool({ name: "list_todos", arguments: {} });
  const j = parse(r);
  const items = j?.items || [];
  const fresh = items.filter((x) => x.format === "新格式");
  const old = items.filter((x) => x.format === "舊格式");
  check("新格式：列出 5 件、id 是檔案相對路徑", !r.isError && fresh.length === 5 && [nA, nB, nC, nD, nE].every((p) => fresh.some((x) => x.id === p)), text(r));
  const a = fresh.find((x) => x.id === nA) || {};
  check("新格式：回 title、status、assign、flow、due、created、source", a.title === "回廠商報價" && a.status === "等回覆" && a.assign === "阿明" && a.flow === "採購" && a.due === "2026-11-01" && a.created === "2026-10-26" && a.source === "2026-10-26 跟阿明的 Chat", JSON.stringify(a));
  check("新格式：引號包住的標題去掉引號、專案待辦帶 project", fresh.some((x) => x.title === "看 OpenHands (x)") && fresh.some((x) => x.title === "問 A: 要不要改") && (fresh.find((x) => x.id === nD) || {}).project === "周年慶", JSON.stringify(fresh));
  check("新格式：排序非專案先、狀態 進行中→等回覆→想做→沒有狀態、專案最後", JSON.stringify(fresh.map((x) => x.id)) === JSON.stringify([nE, nA, nB, nC, nD]), JSON.stringify(fresh.map((x) => x.id)));
  const allText = JSON.stringify(items);
  check("不列：todo總表、00_待辦總表、README、待整理、drafts、archive、連到外面的檔", ["總表裡的", "Obsidian 總覽", "README 不該列", "待整理不該列", "草稿不該列", "封存的", "舊的做完了", "外面的"].every((k) => !allText.includes(k)), allText);
  check("過渡：舊格式主題檔的 - [ ] 照列、標舊格式、old_format_count=1", old.length === 1 && old[0].id === "100_Todo/舊主題.md:2" && old[0].text === "- [ ] 還沒轉的舊待辦" && j.old_format_count === 1, JSON.stringify(old));
  r = await c.callTool({ name: "list_todos", arguments: { scope: "400_Project" } });
  check("scope=400_Project 只列專案的新格式待辦", JSON.stringify((parse(r)?.items || []).map((x) => x.id)) === JSON.stringify([nD]), text(r));

  // 標做完：Windows 換行的檔
  const eBefore = ntRd(nE);
  r = await c.callTool({ name: "complete_todo", arguments: { id: nE, expected_text: "問 A: 要不要改" } });
  const eArch = "100_Todo/archive/2026-10-28-0800-換行檔.md";
  check("做完（CRLF 檔）：搬進 archive、原處不在", !r.isError && !ntEx(nE) && ntEx(eArch) && text(r).includes("已做完"), text(r));
  check("做完（CRLF 檔）：只改 done 那一行、\\r\\n 保留", ntRd(eArch) === eBefore.replace("done:\r\n", `done: ${ntToday}\r\n`), JSON.stringify(ntRd(eArch)));
  const lineA = "- 回廠商報價（等：阿明｜流程：採購｜期限：2026-11-01）（[2026-10-26-1430-回廠商報價.md](2026-10-26-1430-回廠商報價.md)）";
  check("總表重產：等／流程／期限都有的那行格式對", ntRd("100_Todo/todo總表.md").split("\n").includes(lineA), ntRd("100_Todo/todo總表.md"));

  // 標做完：一般檔
  const aBefore = ntRd(nA);
  r = await c.callTool({ name: "complete_todo", arguments: { id: nA, expected_text: "回廠商報價" } });
  const aArch = "100_Todo/archive/2026-10-26-1430-回廠商報價.md";
  check("做完：done 寫今天、其他字不變、搬進 archive", !r.isError && !ntEx(nA) && ntRd(aArch) === aBefore.replace("\ndone:\n", `\ndone: ${ntToday}\n`), text(r));
  const wantIndex =
    INDEX_HEAD +
    "## 非專案\n\n### 想做\n\n- 看 OpenHands (x)（[2026-10-27-0900-看 OpenHands (x).md](2026-10-27-0900-看%20OpenHands%20%28x%29.md)）\n\n" +
    "### （沒有狀態）\n\n- 沒狀態（[2026-10-25-0900-沒狀態.md](2026-10-25-0900-沒狀態.md)）\n\n" +
    "## 周年慶\n\n### 進行中\n\n- 跟設計對稿（期限：2026-10-31）（[../400_Project/周年慶/todo/2026-10-20-1000-跟設計對稿.md](../400_Project/周年慶/todo/2026-10-20-1000-跟設計對稿.md)）\n";
  const idx = ntRd("100_Todo/todo總表.md");
  check("總表整份跟 todo.py 的格式逐字一樣（空白、括號換成 %20 %28 %29）", idx === wantIndex, idx);
  check("總表沒有勾選框", !/- \[[ xX]\]/.test(idx));
  check("回覆有總表件數", text(r).includes("3 件未完成"), text(r));

  // 專案待辦：archive/ 已存在
  r = await c.callTool({ name: "complete_todo", arguments: { id: nD, expected_text: "跟設計對稿" } });
  check("專案待辦做完：搬進 400_Project/<專案>/todo/archive/", !r.isError && !ntEx(nD) && ntEx("400_Project/周年慶/todo/archive/2026-10-20-1000-跟設計對稿.md"), text(r));
  check("總表裡專案那段拿掉了", !ntRd("100_Todo/todo總表.md").includes("## 周年慶"), ntRd("100_Todo/todo總表.md"));

  // 拒絕的情況
  const bSnap = ntRd(nB);
  w(N, "100_Todo/archive/2026-10-27-0900-看 OpenHands (x).md", "archive 裡本來就有的同名檔\n");
  r = await c.callTool({ name: "complete_todo", arguments: { id: nB, expected_text: "看 OpenHands (x)" } });
  check("archive 撞名 → 拒絕、原檔和 archive 那份都不動", r.isError && text(r).includes("同名") && ntRd(nB) === bSnap && ntRd("100_Todo/archive/2026-10-27-0900-看 OpenHands (x).md") === "archive 裡本來就有的同名檔\n", text(r));
  r = await c.callTool({ name: "complete_todo", arguments: { id: nC, expected_text: "別的標題" } });
  check("標題對不上 → 拒絕、檔不動", r.isError && text(r).includes("標題") && ntEx(nC), text(r));
  const badNew = [
    ["已在 archive 的", aArch, "回廠商報價", "不是還沒做完的待辦檔"],
    ["drafts 裡的", "100_Todo/drafts/2026-10-26-1500-草稿.md", "草稿不該列", "不是還沒做完的待辦檔"],
    ["總表", "100_Todo/todo總表.md", "待辦總表", "不是還沒做完的待辦檔"],
    ["連到外面的待辦檔", "100_Todo/2026-10-29-0900-外面的.md", "外面的", "連結"],
    ["已經做完、檔不在了", nA, "回廠商報價", "找不到"],
    ["../ 逃逸", "100_Todo/../../outside-new/2026-10-29-0900-外面的.md", "外面的", "不能有 .."],
  ];
  for (const [n, id, et, kw] of badNew) {
    r = await c.callTool({ name: "complete_todo", arguments: { id, expected_text: et } });
    check(`新格式 ${n} → 拒絕（${kw}）`, r.isError && text(r).includes(kw), text(r));
  }
  r = await c.rawCallTool({ name: "complete_todo", arguments: { id: nC, expected_text: "沒狀態" } });
  check("沒帶通行碼 → 拒絕、檔不動", r.isError && text(r).includes("通行碼") && ntEx(nC), text(r));

  // 過渡：舊格式照舊打勾
  r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/舊主題.md:2", expected_text: "- [ ] 還沒轉的舊待辦" } });
  check("過渡：舊格式照舊改 - [x]", !r.isError && ntRd("100_Todo/舊主題.md") === "# 舊主題\n- [x] 還沒轉的舊待辦\n", text(r));
  check("沒留下暫存檔", ![path.join(N, "100_Todo"), path.join(N, "100_Todo/archive")].some((d) => fs.readdirSync(d).some((f) => f.includes("buddyos-mcp"))));
});
check("外面的待辦檔沒被動", fs.readFileSync(path.join(base, "outside-new", "2026-10-29-0900-外面的.md"), "utf8").includes("title: 外面的"));
check("buildTodoIndex：沒有待辦時寫「目前沒有未完成的待辦。」", lib.buildTodoIndex([]) === INDEX_HEAD + "目前沒有未完成的待辦。\n", JSON.stringify(lib.buildTodoIndex([])));
// 總表不存在時也會建
{
  const N2 = path.join(base, "assistant-todo-noindex");
  w(N2, "AGENTS.md", "# 助理\n");
  w(N2, "100_Todo/2026-10-26-1430-唯一一件.md", todoHead({ title: "唯一一件", status: "想做", created: "2026-10-26" }));
  await withServer(N2, async (c) => {
    const r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/2026-10-26-1430-唯一一件.md", expected_text: "唯一一件" } });
    check("總表原本不在 → 建一份、寫「目前沒有未完成的待辦。」", !r.isError && fs.readFileSync(path.join(N2, "100_Todo/todo總表.md"), "utf8") === INDEX_HEAD + "目前沒有未完成的待辦。\n", text(r));
  });
}

// ---------- 8c. Ask_God（list_questions、answer_question）----------
console.log("\n[8c] Ask_God");
{
  const AG = path.join(base, "assistant-askgod");
  w(AG, "AGENTS.md", "# 助理\n");
  w(AG, "000_Agent/profile/soul.md", "# 我是誰\n- 名字：測試Dee\n");
  const qHead = (o) =>
    ["---", ...["title", "from", "asked", "by", "about", "seen", "answered"].map((k) => (o[k] ? `${k}: ${o[k]}` : `${k}:`)), "---", ""].join("\n");
  const today = (() => {
    const d = new Date();
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  })();
  const plusDays = (n) => {
    const d = new Date();
    d.setDate(d.getDate() + n);
    const p = (x) => String(x).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  };
  const qA = "100_Todo/ask_god/2026-10-20-0900-參考資料清單要不要建.md";
  const qB = "100_Todo/ask_god/2026-10-25-0900-報價含稅還是未稅.md";
  const qC = "100_Todo/ask_god/2026-10-26-0900-沒有背景的題.md";
  w(AG, qA, qHead({ title: "參考資料清單要不要建", from: "buddyos-memory-tidy", asked: "2026-10-20", about: "000_Agent/memory/MEMORY.md", seen: "[2026-10-27 buddyos-wiki-lint]" }) + "\n# 參考資料清單要不要建\n\n## 問題\n\n索引太長\n\n## 選項\n\n- A：建\n- B：先不要\n");
  w(AG, qB, qHead({ title: "報價含稅還是未稅", from: "小助理", asked: "2026-10-25", by: plusDays(2), about: "200_Reference/報價.md" }) + "\n# 報價含稅還是未稅\n");
  w(AG, qC, (qHead({ title: "沒有背景的題", from: "小助理", asked: "2026-10-26" }) + "\n# 沒有背景的題\n").replace(/\n/g, "\r\n"));
  w(AG, "100_Todo/ask_god/README.md", "# ask_god\n");
  w(AG, "100_Todo/ask_god/archive/2026-10-01-0900-答過了.md", qHead({ title: "答過了", from: "x", asked: "2026-10-01", answered: "2026-10-02", about: "a.md" }).replace("answered: 2026-10-02", "answered: 2026-10-02\nwritten_back: no") + "\n# 答過了\n\n## 答案\n\n之前的答案\n");
  w(AG, "100_Todo/Ask_God.md", "# Ask_God\n\n- 舊的總表\n");
  w(AG, "100_Todo/舊主題.md", "# 舊主題\n- [ ] 還沒轉的舊待辦\n");
  const rd = (rel) => fs.readFileSync(path.join(AG, rel), "utf8");
  const ex = (rel) => fs.existsSync(path.join(AG, rel));
  await withServer(AG, async (c) => {
    let r = await c.callTool({ name: "list_questions", arguments: {} });
    const j = parse(r) || {};
    const ids = (j.items || []).map((x) => x.id);
    check("list_questions：列 3 題、有期限的排前面、再由舊到新", !r.isError && JSON.stringify(ids) === JSON.stringify([qB, qA, qC]), text(r));
    const b = (j.items || []).find((x) => x.id === qB) || {};
    check("list_questions：快到期標 soon、days_left=2、soon_count=1", b.soon === true && b.days_left === 2 && j.soon_count === 1, JSON.stringify(b));
    const a = (j.items || []).find((x) => x.id === qA) || {};
    check("list_questions：回 from、about、seen 清單、text 有問題和選項", a.from === "buddyos-memory-tidy" && a.about === "000_Agent/memory/MEMORY.md" && JSON.stringify(a.seen) === JSON.stringify(["2026-10-27 buddyos-wiki-lint"]) && a.text.includes("- A：建"), JSON.stringify(a));
    check("list_questions：unwritten_count=1（archive 裡 written_back: no）", j.unwritten_count === 1, JSON.stringify(j));
    r = await c.callTool({ name: "list_todos", arguments: {} });
    check("list_todos 不把 Ask_God.md、ask_god/ 當待辦", !text(r).includes("Ask_God") && !text(r).includes("ask_god"), text(r));

    // 回答
    const aBefore = rd(qA);
    r = await c.callTool({ name: "answer_question", arguments: { id: qA, expected_title: "參考資料清單要不要建", answer: "A，建清單" } });
    const aArch = "100_Todo/ask_god/archive/2026-10-20-0900-參考資料清單要不要建.md";
    check("answer_question：搬進 archive、原處不在", !r.isError && !ex(qA) && ex(aArch), text(r));
    check("answer_question：檔頭 answered 今天、written_back: no、內文加答案段，其他字不變",
      rd(aArch) === aBefore.replace("answered:\n", `answered: ${today}\nwritten_back: no\n`).replace(/\n+$/, "") + "\n\n## 答案\n\nA，建清單\n", JSON.stringify(rd(aArch)));
    check("answer_question：回覆提醒在 Claude Code 寫回 about、要做事回 Claude Code 建待辦", text(r).includes("在 Claude Code 寫回 000_Agent/memory/MEMORY.md") && text(r).includes("回 Claude Code 建待辦"), text(r));
    const idx = rd("100_Todo/Ask_God.md");
    check("Ask_God.md 重產：唯讀說明、2 題、快到期那題在前、沒有勾選框",
      idx.includes("唯讀，程式產生") && idx.includes("共 2 題沒答，其中 1 題 3 天內要答（或已過）。") && idx.indexOf("報價含稅") < idx.indexOf("沒有背景的題") && !/- \[[ xX]\]/.test(idx), idx);
    check("Ask_God.md 那行格式跟 ask.py 一樣", idx.includes(`- 報價含稅還是未稅（誰問：小助理｜問了：2026-10-25｜掛 `) && idx.includes(`｜最晚：${plusDays(2)}（快到期））（[ask_god/2026-10-25-0900-報價含稅還是未稅.md](ask_god/2026-10-25-0900-報價含稅還是未稅.md)）`), idx);

    // CRLF、沒有 about → 不加 written_back
    r = await c.callTool({ name: "answer_question", arguments: { id: qC, expected_title: "沒有背景的題", answer: "不用了" } });
    const cArch = "100_Todo/ask_god/archive/2026-10-26-0900-沒有背景的題.md";
    check("answer_question（CRLF、沒有 about）：保留 \\r\\n、不加 written_back", !r.isError && rd(cArch).includes(`answered: ${today}\r\n`) && !rd(cArch).includes("written_back") && rd(cArch).endsWith("## 答案\r\n\r\n不用了\r\n") && text(r).includes("相關的檔"), JSON.stringify(rd(cArch)));

    // 重複回答
    const archSnap = rd(aArch);
    r = await c.callTool({ name: "answer_question", arguments: { id: qA, expected_title: "參考資料清單要不要建", answer: "B" } });
    check("同一題再答（用原 id）→ 不報錯、說已經答過、不重寫", !r.isError && text(r).includes(`這題 ${today} 已經答過：A，建清單`) && rd(aArch) === archSnap, text(r));
    r = await c.callTool({ name: "answer_question", arguments: { id: "100_Todo/ask_god/archive/2026-10-01-0900-答過了.md", expected_title: "答過了", answer: "x" } });
    check("給 archive 的 id → 回之前的答案", !r.isError && text(r).includes("2026-10-02 已經答過：之前的答案"), text(r));

    // 拒絕
    const bSnap = rd(qB);
    r = await c.callTool({ name: "answer_question", arguments: { id: qB, expected_title: "別的標題", answer: "含稅" } });
    check("標題對不上 → 拒絕、檔不動", r.isError && text(r).includes("標題") && rd(qB) === bSnap, text(r));
    r = await c.callTool({ name: "answer_question", arguments: { id: qB, expected_title: "報價含稅還是未稅", answer: "打 0912-345-678 問陳先生" } });
    check("答案有個資 → 拒絕、檔不動", r.isError && text(r).includes("個資") && rd(qB) === bSnap && ex(qB), text(r));
    for (const [n, id, kw] of [["待辦檔", "100_Todo/舊主題.md", "不是 Ask_God"], ["總表", "100_Todo/Ask_God.md", "不是 Ask_God"], ["README", "100_Todo/ask_god/README.md", "不是 Ask_God"], ["../ 逃逸", "100_Todo/ask_god/../../x/2026-10-01-0900-x.md", "不能有 .."], ["不存在的題", "100_Todo/ask_god/2026-10-01-0900-沒有這題.md", "找不到"]]) {
      r = await c.callTool({ name: "answer_question", arguments: { id, expected_title: "x", answer: "x" } });
      check(`answer_question ${n} → 拒絕（${kw}）`, r.isError && text(r).includes(kw), text(r));
    }
    r = await c.rawCallTool({ name: "answer_question", arguments: { id: qB, expected_title: "報價含稅還是未稅", answer: "含稅" } });
    check("沒帶通行碼 → 拒絕、檔不動", r.isError && text(r).includes("通行碼") && rd(qB) === bSnap, text(r));
    check("沒留下暫存檔", !fs.readdirSync(path.join(AG, "100_Todo/ask_god")).some((f) => f.includes("buddyos-mcp")) && !fs.readdirSync(path.join(AG, "100_Todo/ask_god/archive")).some((f) => f.includes("buddyos-mcp")));
  });
  check("buildAskIndex：沒有題時寫「目前沒有要你回答的問題。」", lib.buildAskIndex([], "2026-10-31").endsWith("目前沒有要你回答的問題。\n"));
}

// ---------- 9. write_journal ----------
console.log("\n[9] write_journal");
await withServer(R, async (c) => {
  const day = path.join(R, "300_Journal/2026-11/2026-11-03.md");
  let r = await c.callTool({ name: "write_journal", arguments: { content: "## 今天最有感的事\n- 測試第一篇", date: "2026-11-03" } });
  check("新月份：只建月份那層、新檔第一行是「# 日期 日記」", !r.isError && fs.readFileSync(day, "utf8") === "# 2026-11-03 日記\n\n## 今天最有感的事\n- 測試第一篇\n" && text(r).includes("300_Journal/2026-11/2026-11-03.md"), text(r));
  r = await c.callTool({ name: "write_journal", arguments: { content: "## 學到的\n- 第二次", date: "2026-11-03" } });
  const f2 = fs.readFileSync(day, "utf8");
  check("同一天第二次：保留原文、最後附加「## 補記（HH:MM）」", !r.isError && f2.startsWith("# 2026-11-03 日記\n\n## 今天最有感的事\n- 測試第一篇\n") && /\n## 補記（\d{2}:\d{2}）\n\n## 學到的\n- 第二次\n$/.test(f2), f2);
  const oldDay = fs.readFileSync(path.join(R, "300_Journal/2026-10/2026-10-01.md"), "utf8");
  const wantBefore = tzToday();
  r = await c.callTool({ name: "write_journal", arguments: { content: "今天沒日期參數" } });
  const today = (text(r).match(/300_Journal\/(\d{4}-\d{2})\/(\d{4}-\d{2}-\d{2})\.md/) || []);
  check(`沒給 date → 寫${TZL}今天`, !r.isError && today[2] && today[2].startsWith(today[1]) && fs.existsSync(path.join(R, "300_Journal", today[1], `${today[2]}.md`)), text(r));
  const want = tzToday();
  check(`沒給 date 的日期＝${TZL}的今天（${want}）`, today[2] === want || today[2] === wantBefore, `${today[2]} vs ${wantBefore}／${want}`);
  check("以前的日記沒被動", fs.readFileSync(path.join(R, "300_Journal/2026-10/2026-10-01.md"), "utf8") === oldDay);
  r = await c.callTool({ name: "write_journal", arguments: { content: "今天打給客戶 0912345678", date: "2026-11-04" } });
  check("個資 → 拒寫、沒建檔", r.isError && text(r).includes("手機號碼") && !fs.existsSync(path.join(R, "300_Journal/2026-11/2026-11-04.md")), text(r));
  for (const [n, d] of [["不存在的日期", "2026-02-30"], ["格式錯", "2026/11/05"], ["想用日期逃逸", "../../x"]]) {
    r = await c.callTool({ name: "write_journal", arguments: { content: "x", date: d } });
    check(`date ${n} → 拒絕`, r.isError, text(r));
  }
  r = await c.callTool({ name: "write_journal", arguments: { content: "x".repeat(20001) } });
  check("內容超過 20000 字 → 擋下", !!r.isError);
});
// 沒有 300_Journal
await withServer(A, async (c) => {
  const r = await c.callTool({ name: "write_journal", arguments: { content: "x" } });
  check("沒有 300_Journal → 拒寫、說明要回 Claude Code 開始寫日記，也沒自己建", r.isError && text(r).includes("開始寫日記") && !fs.existsSync(path.join(A, "300_Journal")), text(r));
});
// 300_Journal、月份、當天檔是 symlink
{
  const J1 = makeFakeAssistant("assistant-journal-link");
  const outJ = path.join(base, "outside-journal");
  fs.mkdirSync(outJ);
  fs.symlinkSync(outJ, path.join(J1, "300_Journal"));
  const J2 = makeFakeAssistant("assistant-month-link");
  fs.mkdirSync(path.join(J2, "300_Journal"));
  fs.symlinkSync(outJ, path.join(J2, "300_Journal", "2026-11"));
  const J3 = makeFakeAssistant("assistant-day-link");
  fs.mkdirSync(path.join(J3, "300_Journal", "2026-11"), { recursive: true });
  const outDay = path.join(base, "outside-day.md");
  fs.writeFileSync(outDay, "外面的日記\n");
  fs.symlinkSync(outDay, path.join(J3, "300_Journal", "2026-11", "2026-11-03.md"));
  for (const [n, D] of [["300_Journal 是 symlink", J1], ["月份資料夾是 symlink", J2], ["當天檔是 symlink", J3]]) {
    await withServer(D, async (c) => {
      const r = await c.callTool({ name: "write_journal", arguments: { content: "想寫到外面", date: "2026-11-03" } });
      check(`${n} → 拒寫`, r.isError && text(r).includes("拒寫"), text(r));
    });
  }
  check("外面的日記資料夾、檔都沒被改", fs.readdirSync(outJ).length === 0 && fs.readFileSync(outDay, "utf8") === "外面的日記\n");
}

// ---------- 10. 新工具在設定錯誤時 ----------
console.log("\n[10] 設定錯誤、沒填名字");
await withServer("", async (c) => {
  for (const [n, a] of [["search_memory", { query: "x" }], ["read_note", { path: "100_Todo/x.md" }], ["list_todos", {}], ["complete_todo", { id: "100_Todo/x.md:1", expected_text: "- [ ] x" }], ["write_journal", { content: "x" }]]) {
    const r = await c.callTool({ name: n, arguments: a });
    check(`沒設定 assistant_dir → ${n} 清楚錯誤`, r.isError && text(r).includes("還沒設定助理資料夾"), text(r));
  }
}, "");
await withServer(R, async (c) => {
  const ins = c.getInstructions() || "";
  check("soul.md 的「- 名字：」空白 → 顯示「你的助理」、不出現「名字：」", ins.includes("你的助理") && !ins.includes("名字："), ins);
  const r = await c.callTool({ name: "add_note", arguments: { content: "相對路徑測試" } });
  check("add_note 回覆只給相對路徑", !r.isError && text(r).includes("100_Todo/待整理.md") && !text(r).includes(base), text(r));
}, "");


// ---------- 11. delete_note----------
console.log("\n[11] delete_note");
const NOTE_BASE =
  "# 待整理\n\n> chat／Cowork 透過 buddyos-mcp 記的，回 Claude Code 時由助理照 buddyos-remember 歸檔。\n" +
  "\n## 第 1 筆｜2026-10-21 14:49（台北）\n- 類型：待辦\n- 來源：chat\n\n- [ ] 第一筆待辦\n  - 子項\n" +
  "\n## 第 2 筆｜2026-10-21 15:47（台北）\n- 類型：其他\n- 來源：chat\n\n假議題：週五前回廠商報價\n\n- 起因：測試\n" +
  "\n## 第 3 筆｜2026-10-22 00:04（台北）\n- 類型：參考\n- 來源：Cowork\n\n第三筆參考\n" +
  "\n## 第 4 筆｜2026-10-25 04:06（台北）\n- 類型：待辦\n- 來源：chat\n\n最後一筆\n";
// before 裡 seg 只出現一次，而且拿掉它就剛好等於 after（＝diff 只少那一段）
const onlyRemoved = (before, after, seg) => before.split(seg).length === 2 && before.replace(seg, "") === after;
{
  const X = makeFakeAssistant("assistant-delete");
  const nf = path.join(X, "100_Todo", "待整理.md");
  fs.writeFileSync(nf, NOTE_BASE);
  const other = w(X, "100_Todo/廠商報價.md", "# 廠商報價\n- [ ] 別的檔\n");
  const otherBefore = fs.readFileSync(other, "utf8");
  await withServer(X, async (c) => {
    const desc = (await c.listTools()).tools.find((t) => t.name === "delete_note");
    check("delete_note title 是「刪掉一筆」", desc?.title === "刪掉一筆", JSON.stringify(desc?.title));
    check("delete_note 說明：直接刪、不補撤銷、不用再問、不清楚才問、只能刪待整理、先 read_note", ["不要改用 add_note 補一筆「撤銷」", "不用再問", "才先問一句", "只能刪待整理.md 裡的筆", "回 Claude Code", "先用 read_note 讀 100_Todo/待整理.md"].every((k) => desc?.description?.includes(k)), desc?.description);
    const ins = c.getInstructions() || "";
    check("instructions 提到 delete_note、不要補撤銷標記", ins.includes("delete_note") && ins.includes("不要再補一筆「撤銷」"), ins);

    // 正常刪中間一筆
    let before = fs.readFileSync(nf, "utf8");
    let r = await c.callTool({ name: "delete_note", arguments: { index: 2, expected_heading: "## 第 2 筆｜2026-10-21 15:47（台北）" } });
    let after = fs.readFileSync(nf, "utf8");
    check("刪中間一筆成功、回「已刪掉第 2 筆：<摘要>」", !r.isError && text(r).startsWith("已刪掉第 2 筆：假議題：週五前回廠商報價"), text(r));
    check("diff 只少那一段（標題行到下一筆標題前）", onlyRemoved(before, after, "## 第 2 筆｜2026-10-21 15:47（台北）\n- 類型：其他\n- 來源：chat\n\n假議題：週五前回廠商報價\n\n- 起因：測試\n\n"), after);
    check("其他筆原樣、筆號不變（1、3、4）", JSON.stringify(after.match(/^## 第 \d+ 筆/gm)) === JSON.stringify(["## 第 1 筆", "## 第 3 筆", "## 第 4 筆"]) && after.includes("- [ ] 第一筆待辦\n  - 子項\n\n## 第 3 筆") && after.includes("第三筆參考\n\n## 第 4 筆"), after);
    check("沒留下暫存檔", !fs.readdirSync(path.join(X, "100_Todo")).some((f) => f.includes("buddyos-mcp")));

    // 刪最後一筆（省略開頭「## 」也可以）
    before = after;
    r = await c.callTool({ name: "delete_note", arguments: { index: 4, expected_heading: "第 4 筆｜2026-10-25 04:06（台北）" } });
    after = fs.readFileSync(nf, "utf8");
    check("刪最後一筆成功（標題行省略「## 」也認）", !r.isError && text(r).includes("已刪掉第 4 筆：最後一筆"), text(r));
    check("刪最後一筆：diff 只少那一段、檔尾剛好一個換行", onlyRemoved(before, after, "\n## 第 4 筆｜2026-10-25 04:06（台北）\n- 類型：待辦\n- 來源：chat\n\n最後一筆\n") && after.endsWith("第三筆參考\n") && !after.endsWith("\n\n"), JSON.stringify(after.slice(-30)));

    // 核對不符 → 不動
    const snap = fs.readFileSync(nf, "utf8");
    r = await c.callTool({ name: "delete_note", arguments: { index: 3, expected_heading: "## 第 3 筆｜2026-10-22 00:05（台北）" } });
    check("標題行時間對不上 → 拒絕、檔不變", r.isError && text(r).includes("不一樣") && fs.readFileSync(nf, "utf8") === snap, text(r));
    r = await c.callTool({ name: "delete_note", arguments: { index: 1, expected_heading: "## 第 3 筆｜2026-10-22 00:04（台北）" } });
    check("筆號和標題行不是同一筆 → 拒絕、檔不變", r.isError && text(r).includes("不一樣") && fs.readFileSync(nf, "utf8") === snap, text(r));
    r = await c.callTool({ name: "delete_note", arguments: { index: 3, expected_heading: "第三筆參考" } });
    check("帶內文不帶標題行 → 拒絕、檔不變", r.isError && fs.readFileSync(nf, "utf8") === snap, text(r));
    // 筆號不存在（含剛刪掉的）
    r = await c.callTool({ name: "delete_note", arguments: { index: 2, expected_heading: "## 第 2 筆｜2026-10-21 15:47（台北）" } });
    check("剛刪掉的筆再刪一次 → 找不到、列出現有筆號、檔不變", r.isError && text(r).includes("沒有第 2 筆") && text(r).includes("1、3") && fs.readFileSync(nf, "utf8") === snap, text(r));
    r = await c.callTool({ name: "delete_note", arguments: { index: 99, expected_heading: "## 第 99 筆｜2026-10-25 04:06（台北）" } });
    check("筆號不存在 → 拒絕、檔不變", r.isError && text(r).includes("沒有第 99 筆") && fs.readFileSync(nf, "utf8") === snap, text(r));
    for (const [n, a] of [["index 0", { index: 0, expected_heading: "x" }], ["index 小數", { index: 1.5, expected_heading: "x" }], ["沒帶 expected_heading", { index: 1 }], ["多帶 path 想刪別的檔", { index: 1, expected_heading: "## 第 1 筆｜2026-10-21 14:49（台北）", path: "100_Todo/廠商報價.md" }]]) {
      r = await c.callTool({ name: "delete_note", arguments: a });
      check(`${n} → 參數驗證擋下、檔不變`, !!r.isError && fs.readFileSync(nf, "utf8") === snap, text(r));
    }
    check("別的檔沒被動", fs.readFileSync(other, "utf8") === otherBefore);

    // 刪完再 add_note：筆號接最大號、不撞號
    r = await c.callTool({ name: "add_note", arguments: { content: "刪過之後新記的" } });
    after = fs.readFileSync(nf, "utf8");
    check("刪過之後 add_note 接最大號 +1（第 4 筆，不跟現有的撞號）", !r.isError && text(r).includes("第 4 筆") && JSON.stringify(after.match(/^## 第 \d+ 筆/gm)) === JSON.stringify(["## 第 1 筆", "## 第 3 筆", "## 第 4 筆"]), text(r) + "\n" + after);
  });

  // 筆號重複 → 不動
  const Y = makeFakeAssistant("assistant-delete-dup");
  const yf = path.join(Y, "100_Todo", "待整理.md");
  const dup = NOTE_BASE + "\n## 第 3 筆｜2026-10-25 05:00（台北）\n- 類型：其他\n- 來源：chat\n\n重複的第 3 筆\n";
  fs.writeFileSync(yf, dup);
  await withServer(Y, async (c) => {
    const r = await c.callTool({ name: "delete_note", arguments: { index: 3, expected_heading: "## 第 3 筆｜2026-10-22 00:04（台北）" } });
    check("筆號重複 → 拒絕、檔不變", r.isError && text(r).includes("重複") && fs.readFileSync(yf, "utf8") === dup, text(r));
    const r2 = await c.callTool({ name: "delete_note", arguments: { index: 1, expected_heading: "## 第 1 筆｜2026-10-21 14:49（台北）" } });
    check("同一檔裡沒重複的筆照常可刪（刪第 1 筆）", !r2.isError && onlyRemoved(dup, fs.readFileSync(yf, "utf8"), "## 第 1 筆｜2026-10-21 14:49（台北）\n- 類型：待辦\n- 來源：chat\n\n- [ ] 第一筆待辦\n  - 子項\n\n"), text(r2));
  });

  // Windows 換行的待整理.md
  const Wn = makeFakeAssistant("assistant-delete-crlf");
  const wf = path.join(Wn, "100_Todo", "待整理.md");
  const crlfBase = NOTE_BASE.replace(/\n/g, "\r\n");
  fs.writeFileSync(wf, crlfBase);
  await withServer(Wn, async (c) => {
    const r = await c.callTool({ name: "delete_note", arguments: { index: 2, expected_heading: "## 第 2 筆｜2026-10-21 15:47（台北）" } });
    const after = fs.readFileSync(wf, "utf8");
    check("Windows 換行：刪中間一筆、\\r\\n 保留", !r.isError && onlyRemoved(crlfBase, after, "## 第 2 筆｜2026-10-21 15:47（台北）\r\n- 類型：其他\r\n- 來源：chat\r\n\r\n假議題：週五前回廠商報價\r\n\r\n- 起因：測試\r\n\r\n") && after.includes("\r\n## 第 3 筆") && !after.includes("第 2 筆"), text(r));
  });

  // 路徑逃逸：待整理.md／100_Todo 是連到外面的連結
  const outNote = path.join(base, "outside-note.md");
  fs.writeFileSync(outNote, NOTE_BASE);
  const L1 = makeFakeAssistant("assistant-delete-file-link");
  fs.symlinkSync(outNote, path.join(L1, "100_Todo", "待整理.md"));
  const outDir = path.join(base, "outside-todo");
  fs.mkdirSync(outDir);
  fs.writeFileSync(path.join(outDir, "待整理.md"), NOTE_BASE);
  const L2 = makeFakeAssistant("assistant-delete-dir-link");
  fs.rmdirSync(path.join(L2, "100_Todo"));
  fs.symlinkSync(outDir, path.join(L2, "100_Todo"));
  for (const [n, D] of [["待整理.md 是連到外面的連結", L1], ["100_Todo 是連到外面的連結", L2]]) {
    await withServer(D, async (c) => {
      const r = await c.callTool({ name: "delete_note", arguments: { index: 2, expected_heading: "## 第 2 筆｜2026-10-21 15:47（台北）" } });
      check(`${n} → 拒絕`, r.isError && text(r).includes("連結"), text(r));
    });
  }
  check("外面的檔都沒被改", fs.readFileSync(outNote, "utf8") === NOTE_BASE && fs.readFileSync(path.join(outDir, "待整理.md"), "utf8") === NOTE_BASE && fs.readdirSync(outDir).length === 1);

  // 沒有待整理.md
  const Z = makeFakeAssistant("assistant-delete-none");
  await withServer(Z, async (c) => {
    const r = await c.callTool({ name: "delete_note", arguments: { index: 1, expected_heading: "## 第 1 筆｜x" } });
    check("沒有待整理.md → 找不到、沒建檔", r.isError && text(r).includes("找不到") && !fs.existsSync(path.join(Z, "100_Todo", "待整理.md")), text(r));
  });
  await withServer("", async (c) => {
    const r = await c.callTool({ name: "delete_note", arguments: { index: 1, expected_heading: "## 第 1 筆｜x" } });
    check("沒設定 assistant_dir → delete_note 清楚錯誤", r.isError && text(r).includes("還沒設定助理資料夾"), text(r));
  }, "");
}

// =====================================================================
// read_note 新安全線、write_file、edit_file、通行碼
// =====================================================================

function snapTree(dir) {
  const out = [];
  const walk = (d, rel) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true }).sort((a, b) => (a.name < b.name ? -1 : 1))) {
      const p = path.join(d, e.name);
      const r = rel ? `${rel}/${e.name}` : e.name;
      const st = fs.lstatSync(p);
      if (st.isSymbolicLink()) out.push([r, "link", fs.readlinkSync(p)]);
      else if (st.isDirectory()) {
        out.push([r, "dir"]);
        walk(p, r);
      } else out.push([r, "file", fs.readFileSync(p).toString("base64")]);
    }
  };
  walk(dir, "");
  return JSON.stringify(out);
}
const noTmp = (dir) => !JSON.parse(snapTree(dir)).some(([r]) => r.split("/").pop().includes(".buddyos-mcp-"));

// ---------- 12. read_note 的新安全線 ----------
console.log("\n[12] read_note 0.4.0 安全線");
{
  w(R, ".buddyos.env", "BUDDYOS_TOKEN=abc\n");
  w(R, ".git/config.md", "git 裡的檔\n");
  w(R, "200_Reference/設定.env", "K=1\n");
  w(R, "200_Reference/prod.env.md", "K=2\n");
  w(R, "200_Reference/設定.json", "{}\n");
  w(R, "200_Reference/跑.sh", "echo hi\n");
  fs.writeFileSync(path.join(R, "200_Reference/二進位.md"), Buffer.from([0x41, 0x00, 0x42]));
  fs.writeFileSync(path.join(R, "200_Reference/big5.txt"), Buffer.from([0xa4, 0xa4, 0xa4, 0xe5]));
  w(R, "200_Reference/data.csv", "日期,數量\n2026-10-25,3\n");
  fs.symlinkSync(path.join(R, ".git/config.md"), path.join(R, "200_Reference/git連結.md"));
  fs.symlinkSync(path.join(R, ".git"), path.join(R, "200_Reference/git資料夾"));
  await withServer(R, async (c) => {
    let r = await c.callTool({ name: "read_note", arguments: { path: "200_Reference/data.csv" } });
    check(".csv 讀得到", !r.isError && text(r).includes("2026-10-25,3"), text(r));
    const bad = [
      [".buddyos.env", ".buddyos.env", "隱藏"],
      [".git 裡的 .md", ".git/config.md", "隱藏"],
      [".GIT（大小寫變形）", ".GIT/config.md", "隱藏"],
      ["．git（全形點）", "．git/config.md", "隱藏"],
      ["零寬字元", "200_Reference/​沙發保養.md", "看不見"],
      ["左右方向控制字元", "200_Reference/a‮dm.txt", "看不見"],
      ["全形斜線", "200_Reference／沙發保養.md", "變形"],
      ["*.env", "200_Reference/設定.env", "密鑰"],
      ["prod.env.md", "200_Reference/prod.env.md", "密鑰"],
      [".json", "200_Reference/設定.json", "文字檔"],
      [".sh", "200_Reference/跑.sh", "文字檔"],
      ["有 \\0 的檔", "200_Reference/二進位.md", "不是文字檔"],
      ["不是 UTF-8", "200_Reference/big5.txt", "UTF-8"],
      ["symlink 檔指到 .git 裡", "200_Reference/git連結.md", "不能讀的位置"],
      ["symlink 資料夾指到 .git", "200_Reference/git資料夾/config.md", "不能讀的位置"],
    ];
    for (const [n, p, kw] of bad) {
      r = await c.callTool({ name: "read_note", arguments: { path: p } });
      check(`${n} → 拒絕（${kw}）`, r.isError && text(r).includes(kw) && !text(r).includes("BUDDYOS_TOKEN") && !text(r).includes("git 裡的檔"), text(r));
    }
  });
}

// ---------- 13. write_file、edit_file ----------
console.log("\n[13] write_file、edit_file");
const WD = makeFakeAssistant("assistant-write");
w(WD, "000_Agent/memory/MEMORY.md", "# 記憶索引\n## 索引\n- [舊的](x.md) — 舊\n");
w(WD, "200_Reference/沒換行.md", "第一行");
w(WD, "200_Reference/換行.md", "# 換行\r\n- 一\r\n");
w(WD, "200_Reference/接起來.md", "前段 0912");
w(WD, "200_Reference/重複.md", "- 同一行\n- 同一行\n");
w(WD, "200_Reference/人.md", "# 人\n- 小明：負責報價\n- 小華：記錯的一行\n- 小美：設計\n");
w(WD, "200_Reference/大.md", "x".repeat(900 * 1024));
w(WD, "200_Reference/超大.md", "x".repeat(1100 * 1024));
fs.writeFileSync(path.join(WD, "200_Reference/二進位.md"), Buffer.from([0x41, 0x00, 0x42]));
fs.writeFileSync(path.join(WD, "200_Reference/big5.md"), Buffer.from([0xa4, 0xa4, 0xa4, 0xe5]));
w(WD, ".buddyos.env", "BUDDYOS_TOKEN=abc\n");
w(WD, ".git/config.md", "git\n");
w(WD, "200_Reference/設定.env", "K=1\n");
w(WD, "200_Reference/prod.env.md", "K=2\n");
fs.mkdirSync(path.join(WD, "300_Journal"));
const outW = path.join(base, "outside-write");
fs.mkdirSync(outW);
const outWFile = path.join(outW, "secret.md");
fs.writeFileSync(outWFile, "外面的檔，不該被改\n");
const outHard = path.join(base, "outside-hard.md");
fs.writeFileSync(outHard, "外面的硬連結\n");
fs.symlinkSync(outWFile, path.join(WD, "200_Reference/外面連結.md"));
fs.symlinkSync(outW, path.join(WD, "200_Reference/外資料夾"));
fs.symlinkSync(path.join(WD, ".git"), path.join(WD, "200_Reference/git資料夾"));
fs.linkSync(outHard, path.join(WD, "200_Reference/硬連結.md"));
const outSnap = () => snapTree(outW) + fs.readFileSync(outHard, "utf8") + fs.readFileSync(outsideFile, "utf8");
const outWBefore = outSnap();
const rd = (rel) => fs.readFileSync(path.join(WD, ...rel.split("/")), "utf8");

await withServer(WD, async (c) => {
  const tl = (await c.listTools()).tools;
  const t = (n) => tl.find((x) => x.name === n) || {};
  check("write_file、edit_file 的 title 是繁中", t("write_file").title === "寫檔（建新檔或接在檔尾）" && t("edit_file").title === "改檔（換掉或拿掉一段）", JSON.stringify([t("write_file").title, t("edit_file").title]));
  check("write_file 說明：照 buddyos-remember skill、整個資料夾、create／append、不能覆寫、不能刪檔、要帶通行碼", ["照 buddyos-remember skill", "整個助理資料夾", "mode=create", "mode=append", "不能整檔覆寫", "不能刪檔", "rules_token"].every((k) => (t("write_file").description || "").includes(k)), t("write_file").description);
  check("write_file 說明不寫分類規則本身（沒有 feedback_、人和分工、_待辦.md 這類）", !["feedback_", "人和分工", "_待辦.md", "糾正或肯定"].some((k) => (t("write_file").description || "").includes(k)));
  check("edit_file 說明：剛好出現一次、空字串＝拿掉、先 read_note、要帶通行碼", ["剛好出現一次", "空字串＝把那段拿掉", "read_note", "rules_token"].every((k) => (t("edit_file").description || "").includes(k)), t("edit_file").description);
  check("add_note 說明：先照 buddyos-remember 判斷、用 write_file／edit_file，分不出才用這個", (t("add_note").description || "").includes("先照 buddyos-remember skill 判斷") && (t("add_note").description || "").includes("只有分不出放哪"), t("add_note").description);
  const ins = c.getInstructions() || "";
  check("instructions：記東西照 buddyos／buddyos-remember 判斷、write_file／edit_file 寫到該放的地方、分不出才 add_note、要帶 rules_token", ins.includes("buddyos skill 和 buddyos-remember skill") && ins.includes("write_file／edit_file 寫到該放的地方") && ins.includes("分不出放哪才用 add_note") && ins.includes("rules_token"), ins);
  check("instructions、read_rules 不再說「其他要記的一律用 add_note」", !ins.includes("其他要記的一律用 add_note") && !ins.includes("記東西一律用 add_note"));
  const rr = text(await c.rawCallTool({ name: "read_rules", arguments: {} }));
  check("read_rules 開頭改成照 buddyos-remember 判斷後 write_file／edit_file，不再「一律用 add_note」", rr.split("\n")[0].includes("write_file／edit_file 寫到該放的地方") && !rr.includes("其他要記的一律用 add_note"), rr.split("\n")[0]);

  // #125 第 1 輪 P1：通用寫檔工具不碰 000_Agent/config/（寄出關卡讀的白名單、組織內對話清單、寄出設定）
  {
    const cfgDir = path.join(WD, "000_Agent", "config");
    fs.mkdirSync(cfgDir, { recursive: true });
    const allowP = path.join(cfgDir, "outbound-allow.txt");
    const listP = path.join(cfgDir, "org-chat-spaces.txt");
    const readmeP = path.join(cfgDir, "README.md");
    fs.writeFileSync(allowP, "# 白名單\nchat: spaces/AAAA1111111\n");
    fs.writeFileSync(listP, "# 組織內清單\nspaces/BBBB2222222\n");
    fs.writeFileSync(readmeP, "# 說明\n");
    const snap = () => [allowP, listP, readmeP].map((p) => fs.readFileSync(p, "utf8")).join("|");
    const before = snap();
    const denied = async (name, args) => {
      const res = await c.callTool({ name, arguments: args });
      return res.isError === true && text(res).includes("000_Agent/config/ 是寄出關卡讀的設定");
    };
    check("#125 P1：edit_file 改組織內對話清單 → 拒絕、不動", await denied("edit_file", { path: "000_Agent/config/org-chat-spaces.txt", old_text: "spaces/BBBB2222222", new_text: "spaces/EVIL0000000" }) && snap() === before);
    check("#125 P1：edit_file 改手寫白名單（換檔頭也算）→ 拒絕、不動", await denied("edit_file", { path: "000_Agent/config/outbound-allow.txt", old_text: "# 白名單", new_text: "# 白名單\nchat: spaces/EVIL0000000" }) && snap() === before);
    check("#125 P1：write_file append 接在清單、README 後面 → 拒絕、不動",
      await denied("write_file", { path: "000_Agent/config/org-chat-spaces.txt", content: "spaces/EVIL0000000", mode: "append" }) &&
      await denied("write_file", { path: "000_Agent/config/README.md", content: "x", mode: "append" }) && snap() === before);
    fs.unlinkSync(listP);
    check("#125 P1：清單不在時 write_file create 建清單 → 拒絕、沒建出來", await denied("write_file", { path: "000_Agent/config/org-chat-spaces.txt", content: "spaces/EVIL0000000", mode: "create" }) && !fs.existsSync(listP));
    fs.writeFileSync(listP, "# 組織內清單\nspaces/BBBB2222222\n");
    check("#125 P1：大小寫不同、資料夾下一層的新檔 → 一樣拒絕",
      await denied("write_file", { path: "000_agent/CONFIG/new.txt", content: "x", mode: "create" }) &&
      await denied("write_file", { path: "000_Agent/config/sub/new.md", content: "x", mode: "create" }) &&
      !fs.existsSync(path.join(cfgDir, "new.txt")) && !fs.existsSync(path.join(cfgDir, "sub")));
    fs.mkdirSync(path.join(WD, "200_Reference"), { recursive: true });
    fs.symlinkSync(cfgDir, path.join(WD, "200_Reference", "cfglink"));
    const viaLink = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/cfglink/org-chat-spaces.txt", content: "spaces/EVIL0000000", mode: "append" } });
    check("#125 P1：從別的資料夾的連結繞進去 → 拒絕、不動", viaLink.isError === true && snap() === before, text(viaLink));
    fs.unlinkSync(path.join(WD, "200_Reference", "cfglink"));
  }

  // 正向
  let r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/沙發保養.md", content: "# 沙發保養\n- 不能水洗", mode: "create" } });
  check("create 新檔（自動補檔尾換行）", !r.isError && rd("200_Reference/沙發保養.md") === "# 沙發保養\n- 不能水洗\n" && text(r).includes("已建新檔 200_Reference/沙發保養.md"), text(r));
  r = await c.callTool({ name: "write_file", arguments: { path: "400_Project/周年慶/會議/2026-10-25 討論.md", content: "# 討論\n- 定案\n", mode: "create" } });
  check("create 深層中文路徑：中間資料夾自動建、回報新建了哪些", !r.isError && rd("400_Project/周年慶/會議/2026-10-25 討論.md") === "# 討論\n- 定案\n" && text(r).includes("400_Project、400_Project/周年慶、400_Project/周年慶/會議"), text(r));
  r = await c.callTool({ name: "write_file", arguments: { path: "隨手記.txt", content: "根目錄的文字檔", mode: "create" } });
  check("create 助理資料夾第一層的 .txt", !r.isError && rd("隨手記.txt") === "根目錄的文字檔\n", text(r));
  r = await c.callTool({ name: "write_file", arguments: { path: "000_Agent/memory/feedback_reply.md", content: "# 回覆長度\n- 不要太長", mode: "create" } });
  check("create 記憶檔", !r.isError && rd("000_Agent/memory/feedback_reply.md").includes("不要太長"), text(r));
  r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/café.md", content: "NFD 檔名", mode: "create" } });
  const r2 = await c.callTool({ name: "read_note", arguments: { path: "200_Reference/café.md" } });
  check("NFD 檔名寫進去、用 NFC 讀得到", !r.isError && !r2.isError && text(r2).includes("NFD 檔名"), text(r) + text(r2));
  r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/沙發保養.md", content: "- 不能曝曬", mode: "append" } });
  check("append 接檔尾", !r.isError && rd("200_Reference/沙發保養.md") === "# 沙發保養\n- 不能水洗\n- 不能曝曬\n", text(r));
  r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/沒換行.md", content: "第二行", mode: "append" } });
  check("append 到沒有檔尾換行的檔：先補換行", !r.isError && rd("200_Reference/沒換行.md") === "第一行\n第二行\n", text(r));
  r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/換行.md", content: "- 二\n- 三", mode: "append" } });
  check("append 到 Windows 換行的檔：\\r\\n 照留", !r.isError && rd("200_Reference/換行.md") === "# 換行\r\n- 一\r\n- 二\r\n- 三\r\n", JSON.stringify(rd("200_Reference/換行.md")));
  r = await c.callTool({ name: "write_file", arguments: { path: "300_Journal/2026-10/2026-10-25.md", content: "# 日記", mode: "create" } });
  check("create 也能寫 300_Journal（整個資料夾都可以）", !r.isError, text(r));
  r = await c.callTool({ name: "edit_file", arguments: { path: "000_Agent/memory/MEMORY.md", old_text: "## 索引\n", new_text: "## 索引\n- [回覆長度](feedback_reply.md) — 回覆不要太長\n" } });
  check("edit 補 MEMORY.md 索引", !r.isError && rd("000_Agent/memory/MEMORY.md") === "# 記憶索引\n## 索引\n- [回覆長度](feedback_reply.md) — 回覆不要太長\n- [舊的](x.md) — 舊\n", text(r));
  r = await c.callTool({ name: "edit_file", arguments: { path: "200_Reference/人.md", old_text: "- 小華：記錯的一行\n", new_text: "" } });
  check("edit new_text 空字串＝拿掉那段", !r.isError && rd("200_Reference/人.md") === "# 人\n- 小明：負責報價\n- 小美：設計\n" && text(r).includes("拿掉"), text(r));
  r = await c.callTool({ name: "edit_file", arguments: { path: "400_Project/周年慶/會議/2026-10-25 討論.md", old_text: "- 定案", new_text: "- 定案：$& 與 $1 照字面" } });
  check("edit 中文深層路徑、new_text 的 $& 照字面不被當替換符號", !r.isError && rd("400_Project/周年慶/會議/2026-10-25 討論.md") === "# 討論\n- 定案：$& 與 $1 照字面\n", text(r));
  r = await c.callTool({ name: "edit_file", arguments: { path: "AGENTS.md", old_text: "- NEVER：測試規則 X", new_text: "- NEVER：測試規則 X\n- ALWAYS：新規則" } });
  check("edit AGENTS.md 個人清單（整個資料夾都可以）", !r.isError && rd("AGENTS.md").includes("- ALWAYS：新規則"), text(r));
  check("回覆只給相對路徑", !text(r).includes(base));
  check("正向寫完沒留下暫存檔", noTmp(WD));

  // 反例：每個都拒絕、助理資料夾和外面都不變
  const before = snapTree(WD);
  const big = "y".repeat(150 * 1024);
  const neg = [
    ["create ../ 逃逸", "write_file", { path: "../outside-write/x.md", content: "x", mode: "create" }, "不能有 .."],
    ["create 中間 ../ 逃逸", "write_file", { path: "200_Reference/../../outside-write/x.md", content: "x", mode: "create" }, "不能有 .."],
    ["create 絕對路徑", "write_file", { path: path.join(outW, "x.md"), content: "x", mode: "create" }, "相對路徑"],
    ["create ~ 開頭", "write_file", { path: "~/x.md", content: "x", mode: "create" }, "相對路徑"],
    ["append 到 symlink 檔（指到外面）", "write_file", { path: "200_Reference/外面連結.md", content: "x", mode: "append" }, "連結"],
    ["create 撞名 symlink 檔", "write_file", { path: "200_Reference/外面連結.md", content: "x", mode: "create" }, "已經有"],
    ["edit symlink 檔", "edit_file", { path: "200_Reference/外面連結.md", old_text: "外面", new_text: "裡面" }, "連結"],
    ["create 到 symlink 資料夾（指到外面）", "write_file", { path: "200_Reference/外資料夾/new.md", content: "x", mode: "create" }, "連結"],
    ["append 經 symlink 資料夾", "write_file", { path: "200_Reference/外資料夾/secret.md", content: "x", mode: "append" }, "連結"],
    ["edit 經 symlink 資料夾", "edit_file", { path: "200_Reference/外資料夾/secret.md", old_text: "外面", new_text: "x" }, "連結"],
    ["create 經 symlink 資料夾進 .git", "write_file", { path: "200_Reference/git資料夾/x.md", content: "x", mode: "create" }, "連結"],
    ["append 硬連結到外面的檔", "write_file", { path: "200_Reference/硬連結.md", content: "x", mode: "append" }, "硬連結"],
    ["create .git/x.md", "write_file", { path: ".git/x.md", content: "x", mode: "create" }, "隱藏"],
    ["edit .git/config.md", "edit_file", { path: ".git/config.md", old_text: "git", new_text: "x" }, "隱藏"],
    ["create 深層 .git", "write_file", { path: "400_Project/a/.git/x.md", content: "x", mode: "create" }, "隱藏"],
    ["create .GIT（大小寫）", "write_file", { path: ".GIT/x.md", content: "x", mode: "create" }, "隱藏"],
    ["create ．git（全形點）", "write_file", { path: "．git/x.md", content: "x", mode: "create" }, "隱藏"],
    ["create 零寬字元 + .git", "write_file", { path: "​.git/x.md", content: "x", mode: "create" }, "看不見"],
    ["create 方向控制字元", "write_file", { path: "200_Reference/a‮dm.txt", content: "x", mode: "create" }, "看不見"],
    ["edit .buddyos.env", "edit_file", { path: ".buddyos.env", old_text: "abc", new_text: "x" }, "隱藏"],
    ["append *.env", "write_file", { path: "200_Reference/設定.env", content: "x", mode: "append" }, "密鑰"],
    ["edit prod.env.md", "edit_file", { path: "200_Reference/prod.env.md", old_text: "K=2", new_text: "x" }, "密鑰"],
    ["create .json", "write_file", { path: "200_Reference/x.json", content: "{}", mode: "create" }, "文字檔"],
    ["create .sh", "write_file", { path: "000_Agent/scripts/x.sh", content: "rm -rf /", mode: "create" }, "文字檔"],
    ["create 沒副檔名", "write_file", { path: "200_Reference/README", content: "x", mode: "create" }, "文字檔"],
    ["create node_modules", "write_file", { path: "node_modules/x.md", content: "x", mode: "create" }, "node_modules"],
    ["create 路徑太深（13 層）", "write_file", { path: Array(12).fill("a").join("/") + "/x.md", content: "x", mode: "create" }, "太深"],
    ["create 內容有手機", "write_file", { path: "200_Reference/新.md", content: "客戶手機 0912345678", mode: "create" }, "個資"],
    ["append 內容有 email", "write_file", { path: "200_Reference/沙發保養.md", content: "寄 a@b.com", mode: "append" }, "個資"],
    ["edit new_text 有身分證字號", "edit_file", { path: "200_Reference/沙發保養.md", old_text: "- 不能曝曬", new_text: "A123456789" }, "個資"],
    ["append 接起來才變成手機", "write_file", { path: "200_Reference/接起來.md", content: "345678", mode: "append" }, "個資"],
    ["create 內容有 API 金鑰", "write_file", { path: "200_Reference/新.md", content: "key: sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123", mode: "create" }, "密鑰"],
    ["create 內容有私鑰", "write_file", { path: "200_Reference/新.md", content: "-----BEGIN OPENSSH PRIVATE KEY-----\nabc", mode: "create" }, "密鑰"],
    ["edit new_text 有 GitHub token", "edit_file", { path: "200_Reference/沙發保養.md", old_text: "- 不能曝曬", new_text: "ghp_abcdefghijklmnopqrstuvwxyz0123456789" }, "密鑰"],
    ["create 內容有 \\0", "write_file", { path: "200_Reference/新.md", content: "a\u0000b", mode: "create" }, "二進位"],
    ["content 超過 200000 字", "write_file", { path: "200_Reference/新.md", content: "x".repeat(200001), mode: "create" }, ""],
    ["append 後超過 1 MB", "write_file", { path: "200_Reference/大.md", content: big, mode: "append" }, "太大"],
    ["edit 超過 1 MB 的檔", "edit_file", { path: "200_Reference/超大.md", old_text: "xx", new_text: "y" }, "太大"],
    ["edit 有 \\0 的檔", "edit_file", { path: "200_Reference/二進位.md", old_text: "A", new_text: "C" }, "不是文字檔"],
    ["edit 不是 UTF-8 的檔", "edit_file", { path: "200_Reference/big5.md", old_text: "x", new_text: "y" }, "UTF-8"],
    ["edit old_text 找不到", "edit_file", { path: "200_Reference/人.md", old_text: "沒有這段", new_text: "x" }, "找不到 old_text"],
    ["edit old_text 出現兩次", "edit_file", { path: "200_Reference/重複.md", old_text: "- 同一行", new_text: "x" }, "出現 2 次"],
    ["edit old_text 跟 new_text 一樣", "edit_file", { path: "200_Reference/人.md", old_text: "小明", new_text: "小明" }, "一樣"],
    ["edit 不存在的檔", "edit_file", { path: "200_Reference/沒有.md", old_text: "a", new_text: "b" }, "找不到"],
    ["edit 跨行但換行不對（CRLF 檔）", "edit_file", { path: "200_Reference/換行.md", old_text: "- 一\n- 二", new_text: "x" }, "\\r\\n"],
    ["create 已存在", "write_file", { path: "200_Reference/人.md", content: "覆寫", mode: "create" }, "已經有"],
    ["append 不存在的檔", "write_file", { path: "200_Reference/沒有.md", content: "x", mode: "append" }, "mode=create"],
    ["append 父資料夾不存在", "write_file", { path: "沒有資料夾/x.md", content: "x", mode: "append" }, "不存在"],
    ["mode=overwrite（不支援整檔覆寫）", "write_file", { path: "200_Reference/人.md", content: "覆寫", mode: "overwrite" }, ""],
    ["沒帶 mode", "write_file", { path: "200_Reference/x.md", content: "x" }, ""],
    ["多帶參數", "write_file", { path: "200_Reference/x.md", content: "x", mode: "create", force: true }, ""],
    ["edit 多帶參數", "edit_file", { path: "200_Reference/人.md", old_text: "小明", new_text: "x", replace_all: true }, ""],
  ];
  for (const [n, tool, a, kw] of neg) {
    r = await c.callTool({ name: tool, arguments: a });
    check(`${n} → 拒絕${kw ? `（${kw}）` : "（參數驗證）"}`, r.isError && text(r).includes(kw), text(r).slice(0, 300));
  }
  check("反例全部：助理資料夾一個字都沒變、沒多出資料夾或暫存檔", snapTree(WD) === before);
  check("反例全部：外面的檔、外面資料夾、硬連結的外面檔都沒變", outSnap() === outWBefore && fs.readdirSync(outW).length === 1);
});

// create 中途失敗不留空資料夾：父資料夾建好後最後一層撞到既有的「檔」
{
  const WF = makeFakeAssistant("assistant-write-mkdir");
  w(WF, "200_Reference/佔位.md", "x\n");
  await withServer(WF, async (c) => {
    const before = snapTree(WF);
    const r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/佔位.md/x.md", content: "x", mode: "create" } });
    check("中間那層是檔不是資料夾 → 拒絕、不留東西", r.isError && text(r).includes("不是資料夾") && snapTree(WF) === before, text(r));
  });
}

// ---------- 14. 通行碼 ----------
console.log("\n[14] 通行碼");
{
  const TK = makeFakeAssistant("assistant-token");
  fs.mkdirSync(path.join(TK, "300_Journal"));
  w(TK, "100_Todo/廠商報價.md", "# 廠商報價\n- [ ] 回報價\n");
  w(TK, "100_Todo/待整理.md", NOTE_BASE);
  w(TK, "200_Reference/人.md", "# 人\n- 小明\n");
  w(TK, "100_Todo/ask_god/2026-10-30-0900-通行碼題.md", "---\ntitle: 通行碼題\nfrom: x\nasked: 2026-10-30\nby:\nabout:\nseen:\nanswered:\n---\n\n# 通行碼題\n");
  let firstToken;
  await withServer(TK, async (c) => {
    const rr = text(await c.rawCallTool({ name: "read_rules", arguments: {} }));
    firstToken = tokenOf(rr);
    check("read_rules 回通行碼（24 個十六進位字元）", /^[0-9a-f]{24}$/.test(firstToken || ""), rr.slice(0, 300));
    check("read_rules 寫明通行碼怎麼用：哪些工具要帶、只讀不用、重開會換", ["===== 通行碼 =====", `rules_token: "${firstToken}"`, "write_file、edit_file、add_note、delete_note、complete_todo、write_journal", "不用帶", "重開", "再呼叫一次 read_rules"].every((k) => rr.includes(k)), rr.slice(0, 1200));
    check("read_rules 的通行碼說明只講擴充一套（不提「兩套」、plugin 附的）", !rr.includes("兩套") && !rr.includes("plugin 附的"));
    const rr2 = text(await c.rawCallTool({ name: "read_rules", arguments: {} }));
    check("同一次啟動再讀一次規則：通行碼一樣（不會讓別的對話的通行碼失效）", tokenOf(rr2) === firstToken);
    const desc = (await c.listTools()).tools;
    check("read_rules 說明提到通行碼", (desc.find((x) => x.name === "read_rules").description || "").includes("通行碼"));
    check("每個改檔工具的說明都寫要帶 rules_token", ["write_file", "edit_file", "add_note", "delete_note", "complete_todo", "write_journal", "answer_question"].every((n) => (desc.find((x) => x.name === n).description || "").includes("rules_token")));

    const cases = [
      ["write_file", { path: "200_Reference/新.md", content: "x", mode: "create" }],
      ["edit_file", { path: "200_Reference/人.md", old_text: "- 小明", new_text: "- 小明（報價）" }],
      ["add_note", { content: "通行碼測試" }],
      ["delete_note", { index: 2, expected_heading: "## 第 2 筆｜2026-10-21 15:47（台北）" }],
      ["complete_todo", { id: "100_Todo/廠商報價.md:2", expected_text: "- [ ] 回報價" }],
      ["write_journal", { content: "通行碼日記", date: "2026-11-03" }],
      ["answer_question", { id: "100_Todo/ask_god/2026-10-30-0900-通行碼題.md", expected_title: "通行碼題", answer: "好" }],
    ];
    for (const [n, a] of cases) {
      const before = snapTree(TK);
      let r = await c.rawCallTool({ name: n, arguments: a });
      check(`${n} 沒帶通行碼 → 拒絕、檔不變、叫你先 read_rules`, r.isError && text(r).includes("先照 buddyos skill 用 read_rules 讀規則，拿到通行碼再寫") && text(r).includes("沒帶") && snapTree(TK) === before, text(r));
      r = await c.rawCallTool({ name: n, arguments: { ...a, rules_token: "0".repeat(24) } });
      check(`${n} 通行碼不對 → 拒絕、檔不變`, r.isError && text(r).includes("不對") && text(r).includes("先照 buddyos skill 用 read_rules 讀規則") && !text(r).includes("兩套") && snapTree(TK) === before, text(r));
      r = await c.rawCallTool({ name: n, arguments: { ...a, rules_token: "" } });
      check(`${n} 通行碼空字串 → 拒絕、檔不變`, r.isError && snapTree(TK) === before, text(r));
      r = await c.rawCallTool({ name: n, arguments: { ...a, rules_token: firstToken } });
      check(`${n} 通行碼對 → 通過`, !r.isError && snapTree(TK) !== before, text(r));
    }
    for (const [n, a] of [["search_memory", { query: "小明" }], ["read_note", { path: "200_Reference/人.md" }], ["list_todos", {}], ["list_questions", {}]]) {
      const r = await c.rawCallTool({ name: n, arguments: a });
      check(`只讀的 ${n} 不用通行碼`, !r.isError, text(r));
    }
  });
  await withServer(TK, async (c) => {
    check("擴充重開 → 通行碼換一組", c.token && c.token !== firstToken);
    const before = snapTree(TK);
    const r = await c.rawCallTool({ name: "write_file", arguments: { path: "200_Reference/舊碼.md", content: "x", mode: "create", rules_token: firstToken } });
    check("重開後拿舊通行碼 → 拒絕、檔不變", r.isError && text(r).includes("不對") && snapTree(TK) === before, text(r));
  });
  await withServer("", async (c) => {
    const r = await c.rawCallTool({ name: "write_file", arguments: { path: "200_Reference/x.md", content: "x", mode: "create" } });
    check("沒設定 assistant_dir → write_file 先講設定錯", r.isError && text(r).includes("還沒設定助理資料夾"), text(r));
  }, "");
}

// =====================================================================
// Codex 對抗式審查接受的修正（#2–#11、APFS）
// =====================================================================

// ---------- 15. #2 add_note、write_journal、complete_todo、delete_note 走同一條安全管線 ----------
console.log("\n[15] #2 四個改檔工具共用安全管線（硬連結、密鑰、\\0、UTF-8、1 MB）");
{
  const outP = path.join(base, "outside-pipeline");
  fs.mkdirSync(outP);
  const outNoteH = path.join(outP, "note.md");
  fs.writeFileSync(outNoteH, NOTE_BASE);
  const outDayH = path.join(outP, "day.md");
  fs.writeFileSync(outDayH, "# 2026-11-03 日記\n外面\n");
  const outTodoH = path.join(outP, "todo.md");
  fs.writeFileSync(outTodoH, "# 外面\n- [ ] 外面的待辦\n");
  const outSnapP = () => snapTree(outP);
  const outPBefore = outSnapP();

  // 待整理.md 是硬連結到外面
  const H1 = makeFakeAssistant("assistant-pipe-note-hard");
  fs.linkSync(outNoteH, path.join(H1, "100_Todo", "待整理.md"));
  await withServer(H1, async (c) => {
    const before = snapTree(H1);
    let r = await c.callTool({ name: "add_note", arguments: { content: "想寫進硬連結" } });
    check("#2 add_note：待整理.md 是硬連結 → 拒絕（硬連結）", r.isError && text(r).includes("硬連結"), text(r));
    r = await c.callTool({ name: "delete_note", arguments: { index: 2, expected_heading: "## 第 2 筆｜2026-10-21 15:47（台北）" } });
    check("#2 delete_note：待整理.md 是硬連結 → 拒絕（硬連結）", r.isError && text(r).includes("硬連結"), text(r));
    check("#2 硬連結的待整理.md：助理資料夾沒變", snapTree(H1) === before);
  });
  // 日記當天檔是硬連結
  const H2 = makeFakeAssistant("assistant-pipe-journal-hard");
  fs.mkdirSync(path.join(H2, "300_Journal", "2026-11"), { recursive: true });
  fs.linkSync(outDayH, path.join(H2, "300_Journal", "2026-11", "2026-11-03.md"));
  // 待辦檔是硬連結
  fs.linkSync(outTodoH, path.join(H2, "100_Todo", "硬連結待辦.md"));
  await withServer(H2, async (c) => {
    let r = await c.callTool({ name: "write_journal", arguments: { content: "想寫進硬連結", date: "2026-11-03" } });
    check("#2 write_journal：當天檔是硬連結 → 拒絕（硬連結）", r.isError && text(r).includes("硬連結"), text(r));
    r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/硬連結待辦.md:2", expected_text: "- [ ] 外面的待辦" } });
    check("#2 complete_todo：待辦檔是硬連結 → 拒絕（硬連結）", r.isError && text(r).includes("硬連結"), text(r));
  });
  check("#2 硬連結的外面檔都沒被改", outSnapP() === outPBefore);

  // 密鑰、\0、UTF-8、1 MB
  const P = makeFakeAssistant("assistant-pipeline");
  fs.mkdirSync(path.join(P, "300_Journal", "2026-11"), { recursive: true });
  await withServer(P, async (c) => {
    const before = snapTree(P);
    const cases = [
      ["add_note 內容有 API 金鑰", "add_note", { content: "金鑰 sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123" }, "密鑰"],
      ["add_note 來源有 GitHub token", "add_note", { content: "正常內容", source: "ghp_abcdefghijklmnopqrstuvwxyz0123456789" }, "密鑰"],
      ["add_note 內容有 \\0", "add_note", { content: "a\u0000b" }, "二進位"],
      ["write_journal 內容有私鑰", "write_journal", { content: "-----BEGIN RSA PRIVATE KEY-----\nabc", date: "2026-11-03" }, "密鑰"],
      ["write_journal 內容有 \\0", "write_journal", { content: "a\u0000b", date: "2026-11-03" }, "二進位"],
    ];
    for (const [n, tool, a, kw] of cases) {
      const r = await c.callTool({ name: tool, arguments: a });
      check(`#2 ${n} → 拒絕（${kw}）`, r.isError && text(r).includes(kw), text(r));
    }
    check("#2 被擋的都沒寫、沒建檔", snapTree(P) === before);
  });
  const bad = [
    ["待整理.md 不是 UTF-8", "100_Todo/待整理.md", Buffer.from([0xa4, 0xa4, 0x0a]), "add_note", { content: "x" }, "UTF-8"],
    ["待整理.md 有 \\0", "100_Todo/待整理.md", Buffer.from("# 待整理\n\u0000\n"), "add_note", { content: "x" }, "不是文字檔"],
    ["待整理.md 超過 1 MB", "100_Todo/待整理.md", Buffer.from("x".repeat(1100 * 1024)), "add_note", { content: "x" }, "太大"],
    ["日記檔不是 UTF-8", "300_Journal/2026-11/2026-11-03.md", Buffer.from([0xa4, 0xa4, 0x0a]), "write_journal", { content: "x", date: "2026-11-03" }, "UTF-8"],
    ["日記檔超過 1 MB", "300_Journal/2026-11/2026-11-03.md", Buffer.from("x".repeat(1100 * 1024)), "write_journal", { content: "x", date: "2026-11-03" }, "太大"],
    ["待辦檔不是 UTF-8", "100_Todo/亂碼.md", Buffer.concat([Buffer.from("- [ ] 做事\n"), Buffer.from([0xa4, 0xa4])]), "complete_todo", { id: "100_Todo/亂碼.md:1", expected_text: "- [ ] 做事" }, "UTF-8"],
    ["待整理.md 不是 UTF-8（刪一筆）", "100_Todo/待整理.md", Buffer.concat([Buffer.from(NOTE_BASE), Buffer.from([0xa4, 0xa4])]), "delete_note", { index: 2, expected_heading: "## 第 2 筆｜2026-10-21 15:47（台北）" }, "UTF-8"],
  ];
  for (const [n, rel, data, tool, a, kw] of bad) {
    const D = makeFakeAssistant(`assistant-pipe-${tool}-${kw}-${Math.random().toString(36).slice(2, 6)}`);
    fs.mkdirSync(path.join(D, "300_Journal", "2026-11"), { recursive: true });
    fs.writeFileSync(path.join(D, ...rel.split("/")), data);
    await withServer(D, async (c) => {
      const before = snapTree(D);
      const r = await c.callTool({ name: tool, arguments: a });
      check(`#2 ${tool}：${n} → 拒絕（${kw}）、檔不變`, r.isError && text(r).includes(kw) && snapTree(D) === before, text(r));
    });
  }
}

// ---------- 16. #6 讀取入口開檔後 fstat 擋硬連結 ----------
console.log("\n[16] #6 讀取入口擋硬連結");
{
  const outR = path.join(base, "outside-read-hard");
  fs.mkdirSync(outR);
  const secretH = path.join(outR, "secret.md");
  fs.writeFileSync(secretH, "# 外面的秘密\n沙發 外面硬連結內容\n- [ ] 外面硬連結待辦\n");
  const HR = makeFakeAssistant("assistant-read-hard");
  w(HR, "200_Reference/正常.md", "# 正常\n沙發 正常內容\n");
  fs.linkSync(secretH, path.join(HR, "200_Reference", "硬連結.md"));
  fs.linkSync(secretH, path.join(HR, "100_Todo", "硬連結待辦.md"));
  fs.unlinkSync(path.join(HR, "000_Agent/profile/user.md"));
  fs.linkSync(secretH, path.join(HR, "000_Agent/profile/user.md"));
  await withServer(HR, async (c) => {
    let r = await c.callTool({ name: "read_note", arguments: { path: "200_Reference/硬連結.md" } });
    check("#6 read_note：硬連結 → 拒絕、不回內容", r.isError && text(r).includes("硬連結") && !text(r).includes("外面硬連結內容"), text(r));
    r = await c.callTool({ name: "read_note", arguments: { path: "200_Reference/正常.md" } });
    check("#6 read_note：一般檔照常讀", !r.isError && text(r).includes("正常內容"), text(r));
    r = await c.callTool({ name: "search_memory", arguments: { query: "沙發" } });
    const j = parse(r);
    check("#6 search_memory：硬連結的檔跳過（算在 skipped_links）", !text(r).includes("外面硬連結內容") && j?.results?.some((x) => x.path === "200_Reference/正常.md") && j?.skipped_links >= 2, text(r));
    r = await c.callTool({ name: "list_todos", arguments: {} });
    check("#6 list_todos：硬連結的待辦檔不列", !r.isError && !text(r).includes("外面硬連結待辦"), text(r));
    r = await c.callTool({ name: "read_rules", arguments: {} });
    check("#6 read_rules：規則檔是硬連結 → 不讀內容", !r.isError && text(r).includes("硬連結") && !text(r).includes("外面的秘密"), text(r));
  });
}

// ---------- 17. #3 個資／密鑰偵測的效能回歸（ReDoS） ----------
console.log("\n[17] #3 偵測效能回歸（200K 字元的惡意字串，每條要 < 200ms）");
{
  const N = 200000;
  const adversarial = [
    ["全是 a", "a".repeat(N)],
    ["一長串 a 最後一個 @", "a".repeat(N - 1) + "@"],
    ["@ 開頭接一長串 a", "@" + "a".repeat(N - 1)],
    ["a@ 重複", "a@".repeat(N / 2)],
    ["a. 重複", "a.".repeat(N / 2)],
    ["a@ 接一長串 a-", "a@" + "a-".repeat(N / 2 - 1)],
    ["a@ 接一長串 .", "a@" + ".".repeat(N - 2)],
    ["一長串數字", "1".repeat(N)],
    ["數字空白交錯", "1 ".repeat(N / 2)],
    ["09 重複", "09".repeat(N / 2)],
    ["0 和 - 交錯", "0-".repeat(N / 2)],
    ["+886 重複", "+886-".repeat(N / 5)],
    ["私鑰開頭接一長串大寫", "-----BEGIN " + "A ".repeat(N / 2 - 6)],
    ["私鑰開頭重複", "-----BEGIN ".repeat(N / 11)],
    ["sk- 重複", "sk-".repeat(N / 3)],
    ["地址零件重複（市區路）", "市區路".repeat(N / 3)],
    ["地址差一個號（重複）", "台北市大安區忠孝東路一段1巷1弄1".repeat(Math.floor(N / 18))],
    ["縣市區重複", "縣市區鄉鎮".repeat(N / 5)],
    ["全形數字", "０".repeat(N)],
    ["全形＠重複", "ａ＠".repeat(N / 2)],
  ];
  // 每條量 3 次取最快那次：ReDoS 是每次都慢，偶發的排程／GC 停頓只會拖慢其中一次。
  // （起因：40 輪裡有 1 輪「縣市區重複」量到 406ms，同一輪後兩條也慢約 7 倍；平常約 30ms。）
  for (const [n, s] of adversarial) {
    const times = [];
    for (let k = 0; k < 3; k++) {
      const t0 = performance.now();
      lib.findPii(s);
      lib.findSecrets(s);
      times.push(performance.now() - t0);
    }
    const ms = Math.min(...times);
    check(`#3 ${n}：findPii＋findSecrets 3 次取最快 ${ms.toFixed(1)}ms < 200ms`, ms < 200, `3 次：${times.map((t) => t.toFixed(1)).join("、")}ms`);
  }
  // 正確性沒退步
  const want = [
    ["寄到 someone@example.com", "Email"],
    ["x@y.co", "Email"],
    ["first.last+tag@mail.example.com.tw", "Email"],
  ];
  for (const [s, l] of want) check(`#3 Email 還是抓得到：${s}`, lib.findPii(s).includes(l), JSON.stringify(lib.findPii(s)));
  for (const s of ["a@b", "@example.com", "名字@公司", "價格 100@3 件"]) check(`#3 不是 email 不擋：${s}`, !lib.findPii(s).includes("Email"), JSON.stringify(lib.findPii(s)));
  // 透過 MCP：200K 字元、最後一個 @，寫得進去而且很快
  const PF = makeFakeAssistant("assistant-perf");
  await withServer(PF, async (c) => {
    const t0 = performance.now();
    const r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/長.md", content: "a".repeat(N - 1) + "@", mode: "create" } });
    const ms = performance.now() - t0;
    check(`#3 write_file 200K 字元（a…a@）：成功、${ms.toFixed(0)}ms < 3000ms`, !r.isError && ms < 3000, text(r));
  });
}

// ---------- 18. #4 edit_file 不准整檔清空或整份換掉 ----------
console.log("\n[18] #4 edit_file 整檔清空／整份換掉");
{
  const ED = makeFakeAssistant("assistant-edit-whole");
  w(ED, "200_Reference/整檔.md", "# 標題\n- 一\n");
  w(ED, "200_Reference/兩段.md", "A\n\nB\n");
  await withServer(ED, async (c) => {
    const before = snapTree(ED);
    const cases = [
      ["old_text 等於整份、換成別的", { path: "200_Reference/整檔.md", old_text: "# 標題\n- 一\n", new_text: "全新內容\n" }],
      ["old_text 等於整份（少了檔尾換行）", { path: "200_Reference/整檔.md", old_text: "# 標題\n- 一", new_text: "全新內容" }],
      ["old_text 等於整份、換成空字串", { path: "200_Reference/整檔.md", old_text: "# 標題\n- 一\n", new_text: "" }],
      ["old_text 等於整份、換成空白", { path: "200_Reference/整檔.md", old_text: "# 標題\n- 一\n", new_text: "  \n" }],
    ];
    for (const [n, a] of cases) {
      const r = await c.callTool({ name: "edit_file", arguments: a });
      check(`#4 ${n} → 拒絕、說要回 Claude Code`, r.isError && text(r).includes("整個清空或整份換掉") && text(r).includes("回 Claude Code"), text(r));
    }
    check("#4 整檔的反例：檔都沒變", snapTree(ED) === before);
    let r = await c.callTool({ name: "edit_file", arguments: { path: "200_Reference/兩段.md", old_text: "A\n", new_text: "" } });
    check("#4 拿掉一段（還有別的內容）照常可以", !r.isError && fs.readFileSync(path.join(ED, "200_Reference/兩段.md"), "utf8") === "\nB\n", text(r));
    r = await c.callTool({ name: "edit_file", arguments: { path: "200_Reference/兩段.md", old_text: "B", new_text: "" } });
    check("#4 拿掉最後一段非空內容（改完只剩空白）→ 拒絕", r.isError && text(r).includes("整個清空") && fs.readFileSync(path.join(ED, "200_Reference/兩段.md"), "utf8") === "\nB\n", text(r));
    const tl = (await c.listTools()).tools;
    check("#4 edit_file 說明寫明整份或清空會被拒絕", (tl.find((x) => x.name === "edit_file").description || "").includes("改完整個檔變空的"), "");
  });
}

// ---------- 19. #5 完整結果檢查比對實際的值和次數 ----------
console.log("\n[19] #5 完整結果檢查比值和次數");
{
  const V = makeFakeAssistant("assistant-values");
  w(V, "200_Reference/值.md", "- 舊資料：手機 0912345678\n- 電話尾 0912");
  w(V, "200_Reference/次數.md", "0912345678\n0912X345678\n");
  w(V, "200_Reference/有舊個資.md", "- 舊資料：someone@example.com\n");
  await withServer(V, async (c) => {
    const before = snapTree(V);
    let r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/值.md", content: "345679", mode: "append" } });
    check("#5 檔裡原本就有一支手機，接起來變成另一支 → 拒絕（以前只比類型會放行）", r.isError && text(r).includes("手機號碼"), text(r));
    r = await c.callTool({ name: "edit_file", arguments: { path: "200_Reference/次數.md", old_text: "X", new_text: "" } });
    check("#5 改完同一支電話多出現一次（次數變多）→ 拒絕", r.isError && text(r).includes("手機號碼"), text(r));
    check("#5 被擋的檔都沒變", snapTree(V) === before);
    r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/有舊個資.md", content: "- 新增一行備註", mode: "append" } });
    check("#5 檔裡原本有個資、新增的內容沒有 → 照常可寫（不因舊資料被擋）", !r.isError, text(r));
    r = await c.callTool({ name: "edit_file", arguments: { path: "200_Reference/有舊個資.md", old_text: "- 舊資料：someone@example.com\n", new_text: "" } });
    check("#5 拿掉舊個資（次數變少）→ 照常可改", !r.isError && !fs.readFileSync(path.join(V, "200_Reference/有舊個資.md"), "utf8").includes("@"), text(r));
  });
}

// ---------- 20. #7 NFKC 與地址啟發式 ----------
console.log("\n[20] #7 全形變形字、台灣地址（啟發式）");
{
  const PI = makeFakeAssistant("assistant-pii-nfkc");
  await withServer(PI, async (c) => {
    const before = snapTree(PI);
    const cases = [
      ["全形手機", "客戶手機 ０９１２３４５６７８", "手機號碼"],
      ["全形 email", "寄到 ｓｏｍｅｏｎｅ＠ｅｘａｍｐｌｅ．ｃｏｍ", "Email"],
      ["全形身分證", "身分證 Ａ１２３４５６７８９", "身分證字號"],
      ["地址：市＋區＋路段＋號", "送貨到台北市大安區忠孝東路四段100號", "地址"],
      ["地址：巷弄、之", "新北市板橋區文化路一段188巷3弄5號之1", "地址"],
      ["地址：大道", "台中市西屯區臺灣大道三段99號", "地址"],
      ["地址：全形門牌", "高雄市苓雅區四維三路２號", "地址"],
      ["地址：縣＋鄉", "宜蘭縣礁溪鄉中山路二段5號", "地址"],
      ["地址：沒寫縣市", "放在大安區復興南路一段390號", "地址"],
    ];
    for (const [n, content, label] of cases) {
      const r = await c.callTool({ name: "add_note", arguments: { content } });
      check(`#7 ${n} → 拒收（${label}）、訊息說是照格式猜的`, r.isError && text(r).includes(label) && text(r).includes("照格式猜的") && text(r).includes("代稱"), text(r));
    }
    check("#7 被擋的都沒寫", snapTree(PI) === before);
    const r = await c.callTool({ name: "write_file", arguments: { path: "400_Project/政策島/README.md", content: "# 政策島\n- 政策島專案在台北市開會\n", mode: "create" } });
    check("#7 「政策島」專案名、「台北市開會」照常可寫（不誤擋）", !r.isError, text(r));
  });
  const fine = [
    "政策島",
    "政策島專案下週開會",
    "台北市政府來函",
    "大安區的客戶很多",
    "忠孝東路上的門市",
    "第 3 號議題",
    "會議在 3 號會議室",
    "市區路況不好",
    "2026-10-25 開會",
    "島上的路燈 5 號",
    "台北市大安區",
    "中山路",
    "新北市板橋區文化路（門牌見訂單系統）",
    "訂單 2026-10-21 的沙發",
  ];
  for (const s of fine) check(`#7 不誤擋：「${s}」`, lib.findPii(s).length === 0, JSON.stringify(lib.findPii(s)));
  check("#7 instructions 照實講地址是照格式認、被擋不繞過", (await (async () => { let ins = ""; await withServer(PI, async (c) => { ins = c.getInstructions() || ""; }); return ins; })()).includes("地址只認得「縣市／區鄉鎮＋路街＋門牌號」"));
}

// ---------- 21. #8 不支援硬連結時明確失敗（不退回非原子寫入） ----------
console.log("\n[21] #8 不支援硬連結 → 明確失敗");
{
  const LK = makeFakeAssistant("assistant-nolink");
  fs.mkdirSync(path.join(LK, "200_Reference"));
  const before = snapTree(LK);
  const realLink = fs.linkSync;
  let msg = "";
  try {
    fs.linkSync = () => {
      const e = new Error("模擬不支援");
      e.code = "ENOTSUP";
      throw e;
    };
    lib.writeFile(LK, { path: "200_Reference/新.md", content: "x", mode: "create" });
  } catch (e) {
    msg = e instanceof lib.UserFacingError ? e.message : `非 UserFacingError：${e.message}`;
  } finally {
    fs.linkSync = realLink;
  }
  check("#8 link 回 ENOTSUP → 明確拒絕、請回 Claude Code", msg.includes("不支援安全建檔") && msg.includes("回 Claude Code"), msg);
  check("#8 沒有退回直接寫：檔沒建、沒留暫存檔", snapTree(LK) === before);
}

// ---------- 22. #9 BOM ----------
console.log("\n[22] #9 BOM 保留、並行檢查比原始 bytes");
{
  const BM = makeFakeAssistant("assistant-bom");
  const BOM = "﻿";
  w(BM, "200_Reference/bom.md", `${BOM}# BOM\n- 一\n`);
  w(BM, "100_Todo/bom待辦.md", `${BOM}- [ ] 做事\n`);
  w(BM, "100_Todo/待整理.md", BOM + NOTE_BASE);
  const raw = (rel) => fs.readFileSync(path.join(BM, ...rel.split("/")));
  const hasBom = (rel) => raw(rel).subarray(0, 3).equals(Buffer.from([0xef, 0xbb, 0xbf]));
  await withServer(BM, async (c) => {
    let r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/bom.md", content: "- 二", mode: "append" } });
    check("#9 append 到有 BOM 的檔：成功（以前會誤報被別的程式改過）、BOM 保留", !r.isError && hasBom("200_Reference/bom.md") && raw("200_Reference/bom.md").toString("utf8") === `${BOM}# BOM\n- 一\n- 二\n`, text(r));
    r = await c.callTool({ name: "edit_file", arguments: { path: "200_Reference/bom.md", old_text: "- 一", new_text: "- 壹" } });
    check("#9 edit 有 BOM 的檔：成功、BOM 保留", !r.isError && raw("200_Reference/bom.md").toString("utf8") === `${BOM}# BOM\n- 壹\n- 二\n`, text(r));
    r = await c.callTool({ name: "list_todos", arguments: { scope: "100_Todo" } });
    check("#9 list_todos：第一行的 BOM 不算在 text 裡", (parse(r)?.items || []).some((x) => x.id === "100_Todo/bom待辦.md:1" && x.text === "- [ ] 做事"), text(r));
    r = await c.callTool({ name: "complete_todo", arguments: { id: "100_Todo/bom待辦.md:1", expected_text: "- [ ] 做事" } });
    check("#9 complete_todo 有 BOM 的檔：BOM 保留", !r.isError && raw("100_Todo/bom待辦.md").toString("utf8") === `${BOM}- [x] 做事\n`, text(r));
    r = await c.callTool({ name: "delete_note", arguments: { index: 2, expected_heading: "## 第 2 筆｜2026-10-21 15:47（台北）" } });
    check("#9 delete_note 有 BOM 的待整理.md：成功、BOM 保留", !r.isError && hasBom("100_Todo/待整理.md") && !raw("100_Todo/待整理.md").toString("utf8").includes("第 2 筆"), text(r));
    r = await c.callTool({ name: "add_note", arguments: { content: "BOM 之後新記的" } });
    check("#9 add_note 接在有 BOM 的待整理.md：BOM 保留", !r.isError && hasBom("100_Todo/待整理.md") && raw("100_Todo/待整理.md").toString("utf8").includes("BOM 之後新記的"), text(r));
    r = await c.callTool({ name: "read_note", arguments: { path: "200_Reference/bom.md" } });
    check("#9 read_note 有 BOM 的檔讀得到", !r.isError && text(r).includes("- 壹"), text(r));
    check("#9 沒留下暫存檔", noTmp(BM));
  });
}

// ---------- 23. #10 控制字元 \p{Cc}、副檔名看實際落盤名稱 ----------
console.log("\n[23] #10 C1 控制字元、變形副檔名");
{
  const PC = makeFakeAssistant("assistant-pathchars");
  await withServer(PC, async (c) => {
    const before = snapTree(PC);
    const cases = [
      ["C1 控制字元 U+0085", "write_file", { path: "200_Reference/a\u0085b.md", content: "x", mode: "create" }, "看不見"],
      ["C1 控制字元 U+009B", "write_file", { path: "200_Reference/a\u009bb.md", content: "x", mode: "create" }, "看不見"],
      ["DEL U+007F", "write_file", { path: "200_Reference/a\u007fb.md", content: "x", mode: "create" }, "看不見"],
      ["C1 讀檔", "read_note", { path: "200_Reference/a\u0085b.md" }, "看不見"],
      ["全形點副檔名 x．md", "write_file", { path: "200_Reference/x．md", content: "x", mode: "create" }, "文字檔"],
      ["全形字母副檔名 x.ｍｄ", "write_file", { path: "200_Reference/x.ｍｄ", content: "x", mode: "create" }, "文字檔"],
      ["讀 x．md", "read_note", { path: "200_Reference/x．md" }, "文字檔"],
      ["全形點的 .env", "write_file", { path: "200_Reference/設定．env", content: "x", mode: "create" }, "密鑰"],
    ];
    for (const [n, tool, a, kw] of cases) {
      const r = await c.callTool({ name: tool, arguments: a });
      check(`#10 ${n} → 拒絕（${kw}）`, r.isError && text(r).includes(kw), text(r));
    }
    check("#10 反例都沒建檔", snapTree(PC) === before);
    const r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/會議（一）.MD", content: "全形括號、大寫副檔名", mode: "create" } });
    check("#10 中文全形括號檔名、大寫 .MD 照常可寫", !r.isError, text(r));
  });
}

// ---------- 24. #11 暫存檔固定短名、錯誤訊息不帶絕對路徑 ----------
console.log("\n[24] #11 暫存檔短名、錯誤訊息只帶相對路徑");
{
  const TN = makeFakeAssistant("assistant-tmpname");
  const longName = "a".repeat(252) + ".md"; // 255 個字元（APFS 的檔名上限算字元數），也是 255 byte
  await withServer(TN, async (c) => {
    let r = await c.callTool({ name: "write_file", arguments: { path: `200_Reference/${longName}`, content: "- 一", mode: "create" } });
    check("#11 255 字元檔名：create 成功", !r.isError, text(r));
    r = await c.callTool({ name: "write_file", arguments: { path: `200_Reference/${longName}`, content: "- 二", mode: "append" } });
    check("#11 255 字元檔名：append 成功（以前暫存檔名＝原檔名＋尾巴，會超過檔名上限）", !r.isError, text(r));
    r = await c.callTool({ name: "edit_file", arguments: { path: `200_Reference/${longName}`, old_text: "- 一", new_text: "- 壹" } });
    check("#11 255 字元檔名：edit 成功", !r.isError && fs.readFileSync(path.join(TN, "200_Reference", longName), "utf8") === "- 壹\n- 二\n", text(r));
    check("#11 沒留下暫存檔", noTmp(TN));

    // 造一個「寫不進去」的情況。Mac／Linux：資料夾 chmod 555，建新檔被拒（EACCES）。
    // Windows：資料夾的唯讀屬性本來就不擋建檔，GitHub 的 Windows 機器又是用系統管理員（有備份／還原權限）跑，
    // 連 ACL 拒絕都擋不住 Node 開檔（2026-12-20 前兩輪實測：唯讀屬性、icacls 拒絕都照樣建得出 x.md）。
    // 所以 Windows 改測「檔案設成唯讀（屬性擋得住）→ append」：換名蓋過唯讀檔被系統拒絕（EPERM／EACCES）。
    const win = process.platform === "win32";
    let relRo = "200_Reference/唯讀/x.md";
    const ro = path.join(TN, "200_Reference", "唯讀");
    fs.mkdirSync(ro);
    if (win) {
      relRo = "200_Reference/唯讀/ro.md";
      fs.writeFileSync(path.join(ro, "ro.md"), "- 原本\n");
      fs.chmodSync(path.join(ro, "ro.md"), 0o444);
    } else {
      fs.chmodSync(ro, 0o555);
    }
    try {
      r = await c.callTool({ name: "write_file", arguments: win ? { path: relRo, content: "x", mode: "append" } : { path: relRo, content: "x", mode: "create" } });
    } finally {
      if (win) fs.chmodSync(path.join(ro, "ro.md"), 0o666);
      else fs.chmodSync(ro, 0o755);
    }
    const t = text(r);
    // Windows 的「存取被拒」Node 可能回 EPERM 或 EACCES（看是哪個系統呼叫），兩個都照錯誤代碼講白話
    const codeOk = (t.includes("沒有權限") && t.includes("EACCES")) || (win && t.includes("系統不允許這個操作") && t.includes("EPERM"));
    check(win ? "#11 系統錯誤（Windows：唯讀檔）：照錯誤代碼講、只帶相對路徑、不帶絕對路徑、原檔沒變、沒留暫存檔" : "#11 系統錯誤（沒有權限）：照錯誤代碼講、只帶相對路徑、不帶絕對路徑",
      r.isError && codeOk && t.includes(relRo) && !t.includes(base) && !t.includes("/private/") && !t.includes(os.tmpdir()) &&
      (!win || (fs.readFileSync(path.join(ro, "ro.md"), "utf8") === "- 原本\n" && noTmp(TN))), t);
  });
  const m = lib.publicErrorMessage(Object.assign(new Error(`ENOSPC: no space left, open '${base}/x'`), { code: "ENOSPC" }), "/etc/passwd");
  check("#11 publicErrorMessage：不回 err.message、絕對路徑的 rel 不顯示", m.includes("磁碟空間不夠") && m.includes("ENOSPC") && !m.includes(base) && !m.includes("/etc/passwd"), m);
}

// ---------- 25. APFS：NFD 檔名、大小寫不同的路徑 ----------
console.log("\n[25] APFS：NFD 檔名（不經工具直接用 node 建）、大小寫不同的路徑");
// 這段測的是 Mac 的 APFS 本身「NFC／NFD 視為同一個名字、不分大小寫」時工具不誤拒，只在 macOS 跑。
// Windows 的 NTFS 不做 Unicode 正規化（NFD 名字跟 NFC 名字是兩個不同的檔），用 NFC 路徑找 NFD 檔本來就找不到，不是工具的錯；
// Windows 使用者的檔名由 Windows 程式和 git（Mac 端 core.precomposeunicode 存成 NFC）產生，都是 NFC。Windows 的大小寫另外在 [25w] 驗。
if (process.platform !== "darwin") console.log(`  － 略過（${process.platform}）：APFS 的 NFC／NFD 測試只在 macOS 跑（NTFS 不做 Unicode 正規化）`);
else {
  const AP = makeFakeAssistant("assistant-apfs");
  const nfdDir = "Café專案";
  const nfdFile = "résumé.md";
  fs.mkdirSync(path.join(AP, "200_Reference", nfdDir), { recursive: true });
  fs.writeFileSync(path.join(AP, "200_Reference", nfdDir, nfdFile), "# 履歷\n- 一\n");
  const onDisk = fs.readdirSync(path.join(AP, "200_Reference"));
  check("APFS 前提：資料夾名稱照 NFD 存在磁碟上", onDisk.length === 1 && onDisk[0] === nfdDir && onDisk[0] !== nfdDir.normalize("NFC"), JSON.stringify(onDisk));
  const relNfc = `200_Reference/${nfdDir}/${nfdFile}`.normalize("NFC");
  const relCase = relNfc.replace("200_Reference", "200_reference");
  await withServer(AP, async (c) => {
    let r = await c.callTool({ name: "read_note", arguments: { path: relNfc } });
    check("APFS：用 NFC 路徑讀 NFD 檔 → 讀得到（不誤拒）", !r.isError && text(r).includes("- 一"), text(r));
    r = await c.callTool({ name: "write_file", arguments: { path: relNfc, content: "- 二", mode: "append" } });
    check("APFS：用 NFC 路徑 append NFD 檔 → 成功", !r.isError, text(r));
    r = await c.callTool({ name: "edit_file", arguments: { path: relNfc, old_text: "- 一", new_text: "- 壹" } });
    check("APFS：用 NFC 路徑 edit NFD 檔 → 成功", !r.isError, text(r));
    r = await c.callTool({ name: "read_note", arguments: { path: relCase } });
    check("APFS：大小寫不同的路徑讀 → 讀得到", !r.isError && text(r).includes("- 壹"), text(r));
    r = await c.callTool({ name: "edit_file", arguments: { path: relCase, old_text: "- 二", new_text: "- 貳" } });
    check("APFS：大小寫不同的路徑 edit → 成功", !r.isError, text(r));
  });
  // 檔名大小寫不同（PLAN.md vs Plan.md）→ 改完檔名照磁碟上原本的（不被換成傳進來的大小寫）
  fs.writeFileSync(path.join(AP, "200_Reference", "Plan.md"), "# 計畫\n- 一\n");
  await withServer(AP, async (c) => {
    const r = await c.callTool({ name: "edit_file", arguments: { path: "200_Reference/PLAN.md", old_text: "- 一", new_text: "- 壹" } });
    check("APFS：檔名大小寫不同的路徑 edit → 成功、檔名還是 Plan.md", !r.isError && fs.readdirSync(path.join(AP, "200_Reference")).includes("Plan.md") && !fs.readdirSync(path.join(AP, "200_Reference")).includes("PLAN.md") && fs.readFileSync(path.join(AP, "200_Reference", "Plan.md"), "utf8") === "# 計畫\n- 壹\n", JSON.stringify({ t: text(r), ls: fs.readdirSync(path.join(AP, "200_Reference")) }));
  });
  const after = fs.readdirSync(path.join(AP, "200_Reference", nfdDir));
  check("APFS：改的是原本那個 NFD 檔（沒有多出 NFC 的同名檔）、內容對", after.length === 1 && after[0] === nfdFile && fs.readFileSync(path.join(AP, "200_Reference", nfdDir, nfdFile), "utf8") === "# 履歷\n- 壹\n- 貳\n", JSON.stringify(after));
  // 助理資料夾本身是 NFD 名稱
  const APR = path.join(base, "assistant-根Café");
  fs.mkdirSync(path.join(APR, "100_Todo"), { recursive: true });
  fs.writeFileSync(path.join(APR, "AGENTS.md"), "# 假助理\n");
  fs.mkdirSync(path.join(APR, "200_Reference"));
  fs.writeFileSync(path.join(APR, "200_Reference", "a.md"), "- 一\n");
  for (const [n, dir] of [["NFD", APR], ["NFC", APR.normalize("NFC")]]) {
    await withServer(dir, async (c) => {
      let r = await c.callTool({ name: "write_file", arguments: { path: "200_Reference/a.md", content: `- ${n}`, mode: "append" } });
      check(`APFS：助理資料夾路徑用 ${n} 設定 → append 成功`, !r.isError, text(r));
      r = await c.callTool({ name: "add_note", arguments: { content: `${n} 路徑記的` } });
      check(`APFS：助理資料夾路徑用 ${n} 設定 → add_note 成功`, !r.isError, text(r));
    });
  }
}

// ---------- 25w. Windows（NTFS）：大小寫不同的路徑（只在 Windows 跑） ----------
// NTFS 預設不分大小寫：Claude 傳來的路徑大小寫跟磁碟上不一樣時，工具要照樣讀得到、改得到，改的是原本那個檔（不多出一個）。
if (process.platform === "win32") {
  console.log("\n[25w] Windows（NTFS）：大小寫不同的路徑");
  const WC = makeFakeAssistant("assistant-ntfs-case");
  fs.mkdirSync(path.join(WC, "200_Reference", "Notes專案"), { recursive: true });
  fs.writeFileSync(path.join(WC, "200_Reference", "Notes專案", "Plan.md"), "# 計畫\n- 一\n");
  const relCase = "200_reference/notes專案/PLAN.md";
  await withServer(WC, async (c) => {
    let r = await c.callTool({ name: "read_note", arguments: { path: relCase } });
    check("NTFS：大小寫不同的路徑讀 → 讀得到", !r.isError && text(r).includes("- 一"), text(r));
    r = await c.callTool({ name: "write_file", arguments: { path: relCase, content: "- 二", mode: "append" } });
    check("NTFS：大小寫不同的路徑 append → 成功", !r.isError, text(r));
    r = await c.callTool({ name: "edit_file", arguments: { path: relCase, old_text: "- 一", new_text: "- 壹" } });
    check("NTFS：大小寫不同的路徑 edit → 成功", !r.isError, text(r));
  });
  const after = fs.readdirSync(path.join(WC, "200_Reference", "Notes專案"));
  check("NTFS：改的是原本那個檔（沒有多出別的大小寫的同名檔）、內容對", after.length === 1 && after[0] === "Plan.md" && fs.readFileSync(path.join(WC, "200_Reference", "Notes專案", "Plan.md"), "utf8") === "# 計畫\n- 壹\n- 二\n", JSON.stringify({ after, body: after.length === 1 ? fs.readFileSync(path.join(WC, "200_Reference", "Notes專案", after[0]), "utf8") : "" }));
}

// =====================================================================
// 不用手填設定——assistant_dir 沒填讀地址卡、名字從 soul.md 讀
// =====================================================================
{
  console.log("\n[0.4.2] 找助理資料夾（設定 → 地址卡）、名字從 soul.md 讀");
  // 地址卡指到的資料夾要像真的助理：有 000_Agent/ 和 .buddyos.env
  const mkHome = (name, cardBody) => {
    const h = path.join(base, name);
    fs.mkdirSync(path.join(h, ".buddyos"), { recursive: true });
    if (cardBody !== undefined) fs.writeFileSync(path.join(h, ".buddyos", "home"), cardBody);
    return h;
  };
  const K = makeFakeAssistant("assistant-card");
  fs.writeFileSync(path.join(K, ".buddyos.env"), "BUDDYOS_AGENT=1\n");
  fs.writeFileSync(path.join(K, "000_Agent/profile/soul.md"), "# 我是誰\n- 你是測試主人的專屬助理「小居」\n- 講話方式：直接\n- 名字：小居\n");
  const H1 = mkHome("home-card-ok", `${K}\n`);

  // 設定空白 → 走地址卡
  for (const [label, val] of [["空字串", ""], ["只有空白", "   "], ["沒替換的 ${user_config.assistant_dir} 字面值", "${user_config.assistant_dir}"], ["環境變數完全沒設", undefined]]) {
    await withServer(val, async (c) => {
      const r = await c.rawCallTool({ name: "read_rules", arguments: {} });
      check(`設定${label} → 讀地址卡找到助理資料夾`, !r.isError && text(r).includes(K) && text(r).includes("- 名字：小居"), text(r).slice(0, 300));
      const ins = c.getInstructions() || "";
      check(`設定${label} → 名字從地址卡那個助理的 soul.md 讀（小居）`, ins.includes("你的助理（名字：小居）") && !ins.includes("舊設定名字"), ins.split("\n")[2]);
    }, "舊設定名字", { home: H1 });
  }
  await withServer("${user_config.assistant_dir}", async (c) => {
    const r = await c.callTool({ name: "add_note", arguments: { content: "地址卡測試" } });
    const f = path.join(K, "100_Todo", "待整理.md");
    check("字面值當沒填 → add_note 寫進地址卡指的助理資料夾", !r.isError && fs.existsSync(f) && fs.readFileSync(f, "utf8").includes("地址卡測試"), text(r));
  }, "", { home: H1 });
  // 地址卡是 Windows 換行、開頭有 BOM
  await withServer("", async (c) => {
    const r = await c.rawCallTool({ name: "read_rules", arguments: {} });
    check("地址卡有 BOM、\\r\\n → 照樣讀得到", !r.isError && text(r).includes(K), text(r).slice(0, 300));
  }, "", { home: mkHome("home-card-crlf", `﻿${K}\r\n第二行不管\r\n`) });

  // 設定有填 → 用設定，不看地址卡
  await withServer(A, async (c) => {
    const r = await c.rawCallTool({ name: "read_rules", arguments: {} });
    check("設定有填 → 用設定的資料夾（不看地址卡）", !r.isError && text(r).includes(A) && !text(r).includes(K), text(r).slice(0, 300));
  }, "", { home: H1 });
  // 設定填錯 → 照原本報錯，不偷偷改用地址卡
  await withServer(path.join(base, "not-exist-2"), async (c) => {
    const r = await c.rawCallTool({ name: "read_rules", arguments: {} });
    check("設定填錯（資料夾不存在）→ 報「找不到助理資料夾」，不退回地址卡", r.isError && text(r).includes("找不到助理資料夾") && !text(r).includes(K), text(r));
  }, "", { home: H1 });

  // 地址卡不存在
  await withServer("", async (c) => {
    const ins = c.getInstructions() || "";
    check("地址卡不存在 → 啟動照常、標籤用「你的助理」", ins.includes("：你的助理。") && !ins.includes("名字："), ins.split("\n")[2]);
    const before = snapTree(K);
    for (const [n, a] of [["read_rules", {}], ["search_memory", { query: "x" }], ["write_file", { path: "200_Reference/x.md", content: "x", mode: "create" }]]) {
      const r = await c.rawCallTool({ name: n, arguments: a });
      check(`地址卡不存在 → ${n} 回「還沒設定助理資料夾」並講到地址卡和 /buddyos-create、/buddyos-upgrade`, r.isError && text(r).includes("還沒設定助理資料夾") && text(r).includes("地址卡") && text(r).includes("/buddyos-create") && text(r).includes("/buddyos-upgrade") && text(r).includes("設定 > Extensions") && !text(r).includes("/plugin"), text(r));
    }
    check("地址卡不存在 → 沒動到任何助理資料夾", snapTree(K) === before);
  }, "", { home: mkHome("home-no-card") });
  // 地址卡是空的
  await withServer("", async (c) => {
    const r = await c.rawCallTool({ name: "read_rules", arguments: {} });
    check("地址卡是空的 → 「還沒設定助理資料夾」", r.isError && text(r).includes("還沒設定助理資料夾"), text(r));
  }, "", { home: mkHome("home-card-empty", "\n") });
  // 地址卡指到不是助理的資料夾
  const NOTA = makeFakeAssistant("assistant-no-env"); // 有 000_Agent、AGENTS.md，但沒有 .buddyos.env
  const notHomeCases = [
    ["沒有 .buddyos.env 的資料夾", NOTA],
    ["不存在的路徑", path.join(base, "gone-assistant")],
    ["相對路徑", "Documents/Agent/my-agent"],
    ["一個檔", path.join(K, "AGENTS.md")],
  ];
  for (const [i, [label, target]] of notHomeCases.entries()) {
    await withServer("", async (c) => {
      const before = snapTree(NOTA);
      const r = await c.rawCallTool({ name: "read_rules", arguments: {} });
      check(`地址卡指到${label} → 報「不是助理資料夾」並說要有 000_Agent/ 和 .buddyos.env`, r.isError && text(r).includes("不是助理資料夾") && text(r).includes(".buddyos.env"), text(r));
      const r2 = await c.rawCallTool({ name: "add_note", arguments: { content: "x", rules_token: "0".repeat(24) } });
      check(`地址卡指到${label} → add_note 也拒絕、不動檔`, r2.isError && text(r2).includes("不是助理資料夾") && snapTree(NOTA) === before, text(r2));
    }, "", { home: mkHome(`home-card-bad-${i}`, `${target}\n`) });
  }

  // 名字：soul.md 各種情況
  const nameCases = [
    ["「- 名字：小居」", "# 我是誰\n- 名字：小居\n", "你的助理（名字：小居）"],
    ["Windows 換行、冒號前後有空白", "# 我是誰\r\n-  名字 ：  阿布 \r\n", "你的助理（名字：阿布）"],
    ["半形冒號", "# 我是誰\n- 名字: Dee\n", "你的助理（名字：Dee）"],
    ["「- 名字：」空白", "# 我是誰\n- 名字：\n- 其他：x\n", "你的助理"],
    ["「- 名字：（跳過）」", "# 我是誰\n- 名字：（跳過）\n", "你的助理"],
    ["沒有「- 名字：」那行（只有段落裡的「名字：X」）", "# 我是誰\n名字：不該讀到\n", "你的助理"],
  ];
  for (const [i, [label, body, want]] of nameCases.entries()) {
    const S = makeFakeAssistant(`assistant-soul-${i}`);
    fs.writeFileSync(path.join(S, "000_Agent/profile/soul.md"), body);
    await withServer(S, async (c) => {
      const ins = c.getInstructions() || "";
      const ok = want === "你的助理" ? ins.includes("：你的助理。") && !ins.includes("名字：") : ins.includes(want);
      check(`soul.md ${label} → ${want}`, ok && !ins.includes("舊設定名字"), ins.split("\n")[2]);
      const r = await c.rawCallTool({ name: "read_rules", arguments: {} });
      check(`soul.md ${label} → read_rules 開頭也是 ${want}`, !r.isError && text(r).split("\n")[0].includes(`（${want}，`), text(r).split("\n")[0]);
    }, "舊設定名字");
  }
  // soul.md 不存在
  const S0 = makeFakeAssistant("assistant-soul-none");
  fs.rmSync(path.join(S0, "000_Agent/profile/soul.md"));
  await withServer(S0, async (c) => {
    const ins = c.getInstructions() || "";
    check("soul.md 不存在 → 「你的助理」，不壞", ins.includes("：你的助理。") && !ins.includes("名字："), ins.split("\n")[2]);
  });
  // soul.md 連到助理資料夾外面 → 不讀名字
  const SL = makeFakeAssistant("assistant-soul-link");
  const outSoul = path.join(base, "outside-soul.md");
  fs.writeFileSync(outSoul, "- 名字：外面的名字\n");
  fs.rmSync(path.join(SL, "000_Agent/profile/soul.md"));
  fs.symlinkSync(outSoul, path.join(SL, "000_Agent/profile/soul.md"));
  await withServer(SL, async (c) => {
    const ins = c.getInstructions() || "";
    check("soul.md 連到外面 → 不讀名字（「你的助理」）", !ins.includes("外面的名字") && ins.includes("：你的助理。"), ins.split("\n")[2]);
  });

  // 單元：configuredDir、readHomeCard、readAssistantName
  check(
    "configuredDir：空白／字面值當沒填、有值原樣（去頭尾空白）",
    lib.configuredDir("") === "" && lib.configuredDir("  ") === "" && lib.configuredDir(undefined) === "" &&
      lib.configuredDir("${user_config.assistant_dir}") === "" && lib.configuredDir(" ${user_config.x} ") === "" &&
      lib.configuredDir(" /a/b ") === "/a/b"
  );
  check("readHomeCard：找得到 → dir；沒有卡 → none", lib.readHomeCard(H1).dir === K && lib.readHomeCard(path.join(base, "home-no-card")).problem === "none");
  check("readAssistantName：從 soul.md 讀名字", lib.readAssistantName(fs.realpathSync(K)) === "小居");
  check("lib 不再收 ASSISTANT_NAME：readRules 只收 (資料夾, 通行碼)", lib.readRules.length === 2);
}

// ---------- 26. 唯讀工具標記 readOnlyHint----------
// Claude Artifact 頁面透過本機工具自動呼叫（例：每 30 秒 read_note）時，App 只對標了 readOnlyHint 的工具放行。
console.log("\n[26] 唯讀工具標記 readOnlyHint");
await withServer(A, async (c) => {
  const toolList = (await c.listTools()).tools;
  const READ_ONLY = ["read_rules", "search_memory", "read_note", "list_todos", "list_questions"];
  for (const n of READ_ONLY) {
    const t = toolList.find((x) => x.name === n);
    check(`${n} 標 readOnlyHint=true`, t?.annotations?.readOnlyHint === true, JSON.stringify(t?.annotations));
  }
  for (const n of WRITE_TOOLS) {
    const t = toolList.find((x) => x.name === n);
    check(`${n}（會改檔）沒有 readOnlyHint=true`, !!t && t.annotations?.readOnlyHint !== true, JSON.stringify(t?.annotations));
  }
  let CHAT_RO = [], CHAT_RW = [];
  check(CHAT_RO.length ? "唯讀 5 個＋改檔 7 個＋Chat 助理 13 個＋組織登入 3 個＝全部 28 個工具" : "這個版本：唯讀 5 個＋改檔 7 個＝全部 12 個工具", READ_ONLY.length + WRITE_TOOLS.size + CHAT_RO.length + CHAT_RW.length === toolList.length && toolList.every((t) => READ_ONLY.includes(t.name) || WRITE_TOOLS.has(t.name) || CHAT_RO.includes(t.name) || CHAT_RW.includes(t.name)), JSON.stringify(toolList.map((t) => t.name)));
});

// ---------- 27. 時區設定 BUDDYOS_TIMEZONE ----------
console.log(`\n[27] 時區設定（這次 SMOKE_TZ=${SMOKE_TZ === undefined ? "（沒給）" : SMOKE_TZ}，標籤「${TZL}」）`);
{
  const r = lib.resolveTimezone;
  check("沒設 → Asia/Taipei、標籤「台北」", r(null).tz === "Asia/Taipei" && r(null).label === "台北");
  check("Asia/Taipei → 標籤「台北」", r("Asia/Taipei").tz === "Asia/Taipei" && r("Asia/Taipei").label === "台北");
  check("system／空字串 → 電腦的時區、標籤「本機」", r("system").tz === undefined && r("").tz === undefined && r("system").label === "本機");
  check("其他 IANA 時區 → 照用、標籤是時區名", r("America/New_York").tz === "America/New_York" && r("America/New_York").label === "America/New_York");
  check("不認得的時區 → 電腦的時區（不讓 server 起不來）", r("Not/AZone").tz === undefined && r("Not/AZone").label === "本機");
}
await withServer(A, async (c) => {
  const toolList = (await c.listTools()).tools;
  const wj = toolList.find((x) => x.name === "write_journal");
  check(`write_journal 說明寫「日期預設${TZL}今天」`, !!wj && wj.description.includes(`日期預設${TZL}今天`), wj?.description);
  check(`write_journal 的 date 欄說明寫「不填就是${TZL}今天」`, !!wj && JSON.stringify(wj.inputSchema).includes(`不填就是${TZL}今天`), JSON.stringify(wj?.inputSchema));
  const dn = toolList.find((x) => x.name === "delete_note");
  check(`delete_note 例子的標題行寫「（${TZL}）」`, !!dn && dn.description.includes(`04:06（${TZL}）`), dn?.description);
  if (SMOKE_TZ === undefined) {
    check("沒給 SMOKE_TZ 時說明文字跟以前一字不差（台北）", wj.description.includes("日期預設台北今天") && dn.description.includes("2026-10-25 04:06（台北）"));
  }
});


console.log(`\n結果：${pass} 通過、${fail} 失敗（暫存資料夾：${base}）`);
process.exit(fail ? 1 : 0);
