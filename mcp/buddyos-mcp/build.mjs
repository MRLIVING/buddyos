#!/usr/bin/env node
// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
// buddyos-mcp 的打包程式：把 mcp/server/ 打成 Claude Desktop 擴充 mcp/dist/buddyos-mcp.mcpb。
//   esbuild 把 SDK、zod 一起打進一個檔（server/index.mjs），.mcpb 裡不放 node_modules。
//   擴充用 Claude Desktop 自己帶的 node 跑，使用者電腦不用裝 node。
//
// 用法（在 repo 根目錄）：
//   npm --prefix mcp ci                     第一次先裝依賴（esbuild、SDK、zod）
//   node mcp/build.mjs                      打包 .mcpb（用 npx @anthropic-ai/mcpb 驗證、打包，要網路）
//   node mcp/build.mjs --check              只檢查：解開 mcp/dist/buddyos-mcp.mcpb，看版本對不對、兩個入口檔都在（0.9.6 拿掉 Google 唯讀工具）（Chat 助理入口單獨跑一次、在 Worker 裡再跑一次）、對包裡的 server 跑 smoke 測試
//   node mcp/build.mjs --check-config       只檢查設定：版本一致、manifest 的 BUDDYOS_TIMEZONE 跟 plugin 的 pack/pack.json 一致（不用網路、不用 dist）
// 舊的 .mcpb 不刪，改名成 buddyos-mcp.mcpb.old-<時間> 留在 dist/。
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const MCP = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(MCP, "..");
const DIST = path.join(MCP, "dist");
const OUT = path.join(DIST, "buddyos-mcp.mcpb");
const MCPB_TOOL = "@anthropic-ai/mcpb@2.1.2";
// 授權：.mcpb 裡放一份這個資料夾的 LICENSE，再放打包進去的第三方套件的授權聲明
const LICENSE = path.join(MCP, "LICENSE");
const NOTICES = "THIRD_PARTY_NOTICES.txt";

// 從 esbuild 的 metafile 找出真的有程式碼進到成品的套件，收它們的授權檔全文。套件沒附授權檔 → 停，不發少了聲明的包
function thirdPartyNotices(metafiles) {
  const roots = new Set();
  for (const meta of metafiles) for (const out of Object.values(meta.outputs)) for (const [file, info] of Object.entries(out.inputs)) {
    const at = file.lastIndexOf("node_modules/");
    if (at < 0 || !info.bytesInOutput) continue;
    const cut = at + "node_modules/".length;
    const parts = file.slice(cut).split("/");
    roots.add(path.resolve(MCP, file.slice(0, cut) + parts.slice(0, parts[0].startsWith("@") ? 2 : 1).join("/")));
  }
  const packages = [...roots].map((dir) => {
    const p = JSON.parse(fs.readFileSync(path.join(dir, "package.json"), "utf8"));
    const files = fs.readdirSync(dir).filter((n) => /^(licen[sc]e|copying|notice)([.-].*)?$/i.test(n)).sort();
    if (!files.some((n) => !/^notice/i.test(n))) throw new Error(`第三方套件 ${p.name} ${p.version} 沒有附授權檔，要先補上它的授權聲明`);
    return { title: `${p.name} ${p.version} (${p.license})`, text: files.map((n) => fs.readFileSync(path.join(dir, n), "utf8").trim()).join("\n\n") };
  }).sort((a, b) => (a.title < b.title ? -1 : 1));
  if (!packages.length) throw new Error("找不到任何打包進去的第三方套件，THIRD_PARTY_NOTICES 會是空的");
  const line = "=".repeat(72);
  return `This extension bundles the following third-party packages.\n這個擴充打包了下面這些第三方套件，授權聲明如下。\n\n${packages.map((p) => `${line}\n${p.title}\n${line}\n\n${p.text}\n`).join("\n")}`;
}

const args = new Set(process.argv.slice(2));
const pkg = JSON.parse(fs.readFileSync(path.join(MCP, "package.json"), "utf8"));
// 不帶 Chat 助理：.mcpb 裡不該有 Chat 助理的入口
let WITH_CHAT = false;
const manifest = JSON.parse(fs.readFileSync(path.join(MCP, "manifest.json"), "utf8"));
if (pkg.version !== manifest.version) throw new Error(`版本不一致：package.json ${pkg.version}、manifest.json ${manifest.version}`);
const src = fs.readFileSync(path.join(MCP, "server", "index.js"), "utf8");
if (!src.includes(`VERSION = "${pkg.version}"`)) throw new Error(`server/index.js 的 VERSION 不是 ${pkg.version}`);

// 時區要跟 plugin 的 pack/pack.json 一致：manifest 的 mcp_config.env.BUDDYOS_TIMEZONE 帶給 server/lib.js。
//   pack timezone 有值（例：Asia/Taipei）↔ manifest 寫同一個值；timezone 空字串（電腦的時區）↔ manifest "system"。
//   這個版本的 manifest 由 plugins/buddyos/scripts/build-external.py 用 pack/external-overrides/ 蓋上去。
//   找不到 pack.json（單獨拿 mcp/ 出來打包）就只檢查 manifest 有寫這個值。
const tzInManifest = manifest.server?.mcp_config?.env?.BUDDYOS_TIMEZONE;
if (typeof tzInManifest !== "string" || !tzInManifest) throw new Error("manifest.json 的 server.mcp_config.env 要寫 BUDDYOS_TIMEZONE（Asia/Taipei 這種時區名，或 system＝電腦的時區）");
const packFile = path.join(ROOT, "..", "plugins", "buddyos", "pack", "pack.json");
if (fs.existsSync(packFile)) {
  const pack = JSON.parse(fs.readFileSync(packFile, "utf8"));
  const want = pack.timezone ? pack.timezone : "system";
  if (tzInManifest !== want) throw new Error(`manifest.json 的 BUDDYOS_TIMEZONE 是 ${tzInManifest}，pack/pack.json（${pack.pack}）要的是 ${want}`);
}
if (args.has("--check-config")) {
  console.log(`OK：版本 ${pkg.version} 一致；BUDDYOS_TIMEZONE=${tzInManifest}${fs.existsSync(packFile) ? "（跟 pack/pack.json 一致）" : ""}`);
  process.exit(0);
}

if (args.has("--check")) {
  // 解開現有的 .mcpb（.mcpb 就是 zip），確認版本、入口檔在，再對包裡的 server 跑同一套 smoke 測試
  if (!fs.existsSync(OUT)) {
    console.log(`沒有 ${path.relative(ROOT, OUT)}：請先跑 node mcp/build.mjs`);
    process.exit(1);
  }
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "buddyos-mcpb-check-"));
  execFileSync("unzip", ["-q", OUT, "-d", dir], { stdio: "inherit" });
  const m = JSON.parse(fs.readFileSync(path.join(dir, "manifest.json"), "utf8"));
  const entry = path.join(dir, m.server.entry_point);
  if (m.version !== pkg.version) {
    console.log(`不一致：.mcpb 裡是 ${m.version}，原始碼是 ${pkg.version}，請跑 node mcp/build.mjs`);
    process.exit(1);
  }
  if (!fs.existsSync(entry)) {
    console.log(`.mcpb 裡找不到入口檔 ${m.server.entry_point}`);
    process.exit(1);
  }
  const packed = (n) => (fs.existsSync(path.join(dir, n)) ? fs.readFileSync(path.join(dir, n), "utf8") : "");
  const missing = Object.keys(pkg.dependencies).filter((n) => !packed(NOTICES).includes(`\n${n} `));
  if (packed("LICENSE") !== fs.readFileSync(LICENSE, "utf8") || missing.length) {
    console.log(`.mcpb 裡的授權檔不對（LICENSE 要跟原始碼那份一樣；${NOTICES} 少了：${missing.join("、") || "無"}），請重新打包`);
    process.exit(1);
  }
  console.log(`授權檔：LICENSE、${NOTICES} 都在包裡`);
  // Google 唯讀工具（google-readonly-mcp.mjs）拿掉了，包裡不該再有
  if (fs.existsSync(path.join(path.dirname(entry), "google-readonly-mcp.mjs"))) {
    console.log(".mcpb 裡還有 server/google-readonly-mcp.mjs（0.9.6 已拿掉），請重新打包");
    process.exit(1);
  }
  if (!WITH_CHAT && fs.existsSync(path.join(path.dirname(entry), "chat-listener-main.mjs"))) {
    console.log(".mcpb 裡還有 server/chat-listener-main.mjs，但這一版不帶 Chat 助理，請重新打包");
    process.exit(1);
  }
  console.log(`.mcpb 版本 ${m.version}，入口 ${m.server.entry_point}；解開在 ${dir}，對它跑 smoke：`);
  execFileSync(process.execPath, [path.join(MCP, "test", "smoke.mjs")], {
    stdio: "inherit",
    env: { ...process.env, SMOKE_SERVER: entry },
  });
  console.log(`OK：.mcpb（${m.version}）能跑`);
  process.exit(0);
}

const { build } = await import("esbuild");

// 暫存資料夾放 manifest（入口改成單一檔）＋ server/index.mjs，再用官方工具驗證、打包
const stage = fs.mkdtempSync(path.join(os.tmpdir(), "buddyos-mcpb-"));
const bundled = path.join(stage, "server", "index.mjs");
// 0.7.3～0.9.5 另外打的 server/google-readonly-mcp.mjs（一年期憑證備用模式的 Google 唯讀工具）0.9.6 拿掉
// Chat 助理常駐迴圈的入口打成旁邊的 server/chat-listener-main.mjs（由 Worker 在擴充程序裡開）
const metafiles = [];
for (const [entry, outfile] of [
  ["index.js", bundled],
]) metafiles.push((await build({
  metafile: true,
  entryPoints: [path.join(MCP, "server", entry)],
  outfile,
  absWorkingDir: MCP, // 路徑註解以 mcp/ 為準，在哪個資料夾跑都一樣
  bundle: true,
  platform: "node",
  format: "esm",
  target: "node18",
  legalComments: "none",
  logLevel: "warning",
  banner: {
    js:
      `// buddyos-mcp ${pkg.version}：這個檔是 mcp/build.mjs 自動產生的，不要手改；原始碼在 buddyos repo 的 mcp/server/。\n` +
      `import { createRequire as __buddyosCreateRequire } from "node:module";\nconst require = __buddyosCreateRequire(import.meta.url);`,
  },
})).metafile);
fs.copyFileSync(LICENSE, path.join(stage, "LICENSE"));
fs.writeFileSync(path.join(stage, NOTICES), thirdPartyNotices(metafiles));
const m = structuredClone(manifest);
m.server.entry_point = "server/index.mjs";
m.server.mcp_config.args = ["${__dirname}/server/index.mjs"];
fs.writeFileSync(path.join(stage, "manifest.json"), JSON.stringify(m, null, 2) + "\n");
fs.mkdirSync(DIST, { recursive: true });
if (fs.existsSync(OUT)) fs.renameSync(OUT, path.join(DIST, `buddyos-mcp.mcpb.old-${Date.now()}`)); // 不刪舊檔，改名留著
execFileSync("npx", ["-y", MCPB_TOOL, "validate", path.join(stage, "manifest.json")], { stdio: "inherit" });
execFileSync("npx", ["-y", MCPB_TOOL, "pack", stage, OUT], { stdio: "inherit" });
console.log(`.mcpb：${path.relative(ROOT, OUT)}（${(fs.statSync(OUT).size / 1024).toFixed(0)} KB）`);
