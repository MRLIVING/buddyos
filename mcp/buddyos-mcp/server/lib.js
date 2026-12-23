// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
// buddyos-mcp 的核心邏輯：路徑防呆、個資檢查、讀規則、寫筆記、刪筆記、寫檔、改檔、通行碼。
// 這裡不叫任何 AI，只做檔案讀寫；只寫死硬性安全線，記什麼、放哪照 buddyos plugin 的 buddyos-remember skill。

import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

// read_rules 要讀的檔（相對助理資料夾）
export const RULE_FILES = [
  "AGENTS.md",
  "000_Agent/profile/user.md",
  "000_Agent/profile/soul.md",
  "000_Agent/memory/MEMORY.md",
];

// add_note 唯一准寫的檔（相對助理資料夾）
export const NOTE_DIR = "100_Todo";
export const NOTE_FILE = "待整理.md";
export const NOTE_HEADER =
  "# 待整理\n\n" +
  "> chat／Cowork 透過 buddyos-mcp 記的，回 Claude Code 時由助理照 buddyos-remember 歸檔。\n";

export const KINDS = ["待辦", "參考", "糾正", "其他"];

// 待整理.md 每一筆的標題行：「## 第 N 筆｜YYYY-MM-DD HH:MM（台北）」
const NOTE_HEADING_RE = /^## 第 (\d+) 筆/;
const NOTE_HEADING_RE_G = /^## 第 (\d+) 筆/gm;

// ---------- 錯誤 ----------

export class UserFacingError extends Error {}

// 非預期的系統錯誤不回 err.message（裡面有絕對路徑），改依錯誤代碼產生，只帶相對路徑
const ERROR_CODE_TEXT = {
  ENOSPC: "磁碟空間不夠",
  EDQUOT: "磁碟配額用完了",
  EACCES: "沒有權限",
  EPERM: "系統不允許這個操作",
  EROFS: "磁碟是唯讀的",
  ENAMETOOLONG: "檔名或路徑太長",
  EEXIST: "檔案已經存在",
  ENOENT: "找不到檔案或資料夾",
  ENOTDIR: "路徑中間有一層不是資料夾",
  EISDIR: "這是資料夾、不是檔案",
  ELOOP: "路徑上有連結",
  EMFILE: "同時開的檔太多",
  ENFILE: "同時開的檔太多",
  EBUSY: "檔案正在被別的程式使用",
  EIO: "磁碟讀寫錯誤",
  EAGAIN: "檔案暫時不能用",
};

/** 相對路徑才顯示（絕對路徑、~、有控制字元的都不顯示） */
export function safeShownRel(rel) {
  if (typeof rel !== "string" || !rel || rel.length > 500) return "";
  try {
    return normalizeRel(rel).join("/");
  } catch {
    return "";
  }
}

export function publicErrorMessage(err, rel) {
  if (err instanceof UserFacingError) return err.message;
  const code = typeof err?.code === "string" && /^E[A-Z0-9]{1,20}$/.test(err.code) ? err.code : "";
  const what = ERROR_CODE_TEXT[code] || "非預期的錯誤";
  const shown = safeShownRel(rel);
  return `buddyos-mcp ${shown ? `處理「${shown}」時` : ""}發生${what}${code ? `（代碼 ${code}）` : ""}，沒有完成。請再試一次；還是不行，請主人回 Claude Code 處理。`;
}

// ---------- 助理資料夾檢查 ----------

// 設定沒填時改讀地址卡（~/.buddyos/home，建／升級助理時 install.sh 寫的，一行助理資料夾完整路徑）
export const HOME_CARD_REL = ".buddyos/home";

/**
 * 設定的 assistant_dir 有沒有填：空字串、只有空白、或 Desktop 沒替換的「${user_config.assistant_dir}」字面值都當沒填，回 ""。
 */
export function configuredDir(rawDir) {
  const s = String(rawDir ?? "").trim();
  if (!s) return "";
  if (/^\$\{\s*user_config\.[^}]*\}$/.test(s)) return "";
  return s;
}

const statIs = (p, kind) => {
  try {
    const st = fs.statSync(p);
    return kind === "dir" ? st.isDirectory() : st.isFile();
  } catch {
    return false;
  }
};

/**
 * 讀地址卡：<homeDir>/.buddyos/home 第一行。照 buddyos 的 find-home 同樣檢查：
 * 路徑底下要有 000_Agent/ 資料夾和 .buddyos.env 檔。
 * 回 { dir } 或 { problem: "none"|"empty"|"not-home", path }（problem 只用來寫錯誤訊息）。
 */
export function readHomeCard(homeDir = os.homedir()) {
  if (!homeDir) return { problem: "none" };
  const card = path.join(homeDir, HOME_CARD_REL);
  let first;
  try {
    const st = fs.statSync(card);
    if (!st.isFile() || st.size > 64 * 1024) return { problem: "none" };
    first = fs.readFileSync(card, "utf8").split("\n")[0].replace(/^﻿/, "").replace(/\r$/, "").trim();
  } catch {
    return { problem: "none" };
  }
  if (!first) return { problem: "empty" };
  if (!path.isAbsolute(first) || !statIs(first, "dir") || !statIs(path.join(first, "000_Agent"), "dir") || !statIs(path.join(first, ".buddyos.env"), "file")) {
    return { problem: "not-home", path: first };
  }
  return { dir: first };
}

/**
 * 決定用哪個助理資料夾：設定有填 → 用設定；沒填 → 地址卡；都沒有 → 清楚的錯誤。
 * 回傳還沒 realpath 的路徑（交給 resolveAssistantDir 做原本的檢查）。
 */
export function locateAssistantDir(rawDir, homeDir = os.homedir()) {
  const set = configuredDir(rawDir);
  if (set) return set;
  const card = readHomeCard(homeDir);
  if (card.dir) return card.dir;
  const tail =
    "請在 Claude Code 打 /buddyos-create 建好助理（已經有助理就打 /buddyos-upgrade 升級），會寫好地址卡；一台電腦有好幾個助理、要指定時，到 Claude Desktop 設定 > Extensions > BuddyOS 個人助理 填「助理資料夾」，再完全關掉 Claude Desktop 重開。";
  if (card.problem === "not-home") {
    throw new UserFacingError(
      `找不到助理資料夾：設定沒填（assistant_dir），地址卡（~/${HOME_CARD_REL}）指的「${card.path}」不是助理資料夾（底下要有 000_Agent/ 和 .buddyos.env；可能搬過或改過名）。${tail}`
    );
  }
  throw new UserFacingError(`還沒設定助理資料夾：設定沒填（assistant_dir），也找不到地址卡（~/${HOME_CARD_REL}）。${tail}`);
}

/**
 * 檢查助理資料夾：要存在、是資料夾、裡面有 AGENTS.md。
 * rawDir 沒填（空的或 ${user_config…} 字面值）時改讀地址卡。
 * 回傳 realpath 後的絕對路徑。
 */
export function resolveAssistantDir(rawDir) {
  const dir = locateAssistantDir(rawDir);
  if (!path.isAbsolute(dir)) {
    throw new UserFacingError(`助理資料夾要填完整路徑（例：/Users/你的帳號/Documents/Agent/my-agent），目前填的是「${dir}」。`);
  }
  let real;
  try {
    real = fs.realpathSync(dir);
  } catch {
    throw new UserFacingError(`找不到助理資料夾「${dir}」。請確認路徑正確，或到 設定 > Extensions 重新填。`);
  }
  if (!fs.statSync(real).isDirectory()) {
    throw new UserFacingError(`「${dir}」不是資料夾。請填助理資料夾的路徑。`);
  }
  const agents = path.join(real, "AGENTS.md");
  if (!fs.existsSync(agents)) {
    throw new UserFacingError(
      `「${dir}」裡沒有 AGENTS.md，看起來不是助理資料夾。請確認填的是助理資料夾本身（裡面有 AGENTS.md、000_Agent/、100_Todo/）。`
    );
  }
  return real;
}

/** target（已 realpath）是否在 root（已 realpath）裡面 */
export function isInside(root, target) {
  const rel = path.relative(root, target);
  return rel !== "" && !rel.startsWith("..") && !path.isAbsolute(rel);
}

// ---------- read_rules ----------

/** 助理怎麼稱呼：有名字 →「你的助理（名字：Dee）」，沒有 →「你的助理」 */
export function assistantLabel(assistantName) {
  const n = String(assistantName ?? "").trim();
  return n ? `你的助理（名字：${n}）` : "你的助理";
}

export const SOUL_REL = "000_Agent/profile/soul.md";
// soul.md 裡 setup 第 6 題寫的那一行：「- 名字：<名字>」（跳過就是空的或「（跳過）」）
const SOUL_NAME_RE = /^[ \t]*[-*][ \t]*名字[ \t]*[：:][ \t]*(.*)$/m;

/**
 * 助理名字一律從 <助理資料夾>/000_Agent/profile/soul.md 的「- 名字：」讀（不再讀設定的 assistant_name）。
 * root 要是 resolveAssistantDir 回的 realpath；讀不到、空白、（跳過）都回 ""（標籤就用「你的助理」）。
 * 同 read_rules 的安全線：連到助理資料夾外面、硬連結、太大、不是一般檔都不讀。
 */
export function readAssistantName(root) {
  try {
    const full = path.join(root, ...SOUL_REL.split("/"));
    const real = fs.realpathSync(full);
    if (!isInside(root, real)) return "";
    const r = openAndRead(real, 256 * 1024);
    if (r.skip) return "";
    const m = r.buf.toString("utf8").replace(/^﻿/, "").replace(/\r/g, "").match(SOUL_NAME_RE);
    if (!m) return "";
    const n = m[1].replace(/\p{Cc}|\p{Cf}/gu, "").trim().slice(0, 40);
    if (!n || /^[（(]\s*跳過\s*[）)]$/.test(n)) return "";
    return n;
  } catch {
    return "";
  }
}

/** 設定 → 地址卡找到助理資料夾後讀名字；找不到資料夾也回 ""（不丟錯，給啟動時產生說明用） */
export function nameFromSettings(rawDir) {
  try {
    return readAssistantName(resolveAssistantDir(rawDir));
  } catch {
    return "";
  }
}

/** 會改檔的工具（都要帶 read_rules 回的通行碼） */
export const WRITE_TOOLS = ["write_file", "edit_file", "add_note", "delete_note", "complete_todo", "write_journal", "answer_question"];
export const READ_TOOLS = ["read_rules", "search_memory", "read_note", "list_todos", "list_questions"];

export function readRules(rawDir, rulesToken) {
  const root = resolveAssistantDir(rawDir);
  const parts = [
    `以下是使用者自己的資料和個人規則（${assistantLabel(readAssistantName(root))}，來自助理資料夾 ${root}），請照做。` +
      `基本規矩在 buddyos plugin 的 buddyos skill，不在這裡；這裡是使用者是誰（user.md）、助理是誰（soul.md，用裡面的名字自稱）、記憶索引（MEMORY.md）和 AGENTS.md 檔尾的個人 NEVER／ALWAYS 清單。` +
      `規則裡說的「主人」就是現在跟你對話的使用者。` +
      `在這裡用擴充的工具處理助理資料夾：查東西用 search_memory → read_note（read_note 可讀助理資料夾裡任何文字檔）；待辦用 list_todos → complete_todo；要主人回答的問題（Ask_God）用 list_questions → answer_question；陪寫日記用 write_journal；` +
      `記東西先照 buddyos plugin 的 buddyos skill 和 buddyos-remember skill 判斷記什麼、放哪、格式，再用 write_file／edit_file 寫到該放的地方，分不出放哪才用 add_note 記到 100_Todo/待整理.md；` +
      `主人說待整理裡某一筆刪掉／記錯了，用 delete_note 直接刪那一筆（不補撤銷標記）；別的檔裡寫錯的內容用 edit_file 拿掉；整個檔要刪，這裡不能刪檔，請主人回 Claude Code。收工要回 Claude Code 做。`,
  ];
  if (rulesToken) {
    parts.push(
      `\n===== 通行碼 =====\n` +
        `rules_token：${rulesToken}\n` +
        `會改檔的工具（${WRITE_TOOLS.join("、")}）每次都要帶 rules_token: "${rulesToken}"；沒帶或不對會被拒絕、不動檔。` +
        `只讀的工具（${READ_TOOLS.join("、")}）不用帶。` +
        `這組通行碼在擴充這次啟動期間都有效；擴充重開（Claude Desktop 重開、擴充關掉再開）後會換，被拒絕說通行碼不對時，再呼叫一次 read_rules 拿新的（順便重讀規則）。`
    );
  }
  for (const rel of RULE_FILES) {
    const full = path.join(root, rel);
    let body;
    if (!fs.existsSync(full)) {
      body = "（沒有這個檔）";
    } else {
      let real;
      try {
        real = fs.realpathSync(full);
      } catch {
        real = null;
      }
      if (!real || !isInside(root, real)) {
        body = "（這個檔連到助理資料夾外面，基於安全不讀）";
      } else {
        // 開檔後 fstat 再檢查（硬連結不讀）
        const r = openAndRead(real, 1024 * 1024);
        if (r.skip === "hardlink") body = "（這個檔有別的硬連結，可能連到助理資料夾外面，基於安全不讀）";
        else if (r.skip === "large") body = "（這個檔太大，略過）";
        else if (r.skip) body = "（這不是一般檔案，略過）";
        else body = r.buf.toString("utf8");
      }
    }
    parts.push(`\n===== ${rel} =====\n${body}`);
  }
  return parts.join("\n");
}

// ---------- 個資檢查 ----------

function luhnOk(digits) {
  let sum = 0;
  let dbl = false;
  for (let i = digits.length - 1; i >= 0; i--) {
    let d = digits.charCodeAt(i) - 48;
    if (dbl) {
      d *= 2;
      if (d > 9) d -= 9;
    }
    sum += d;
    dbl = !dbl;
  }
  return sum % 10 === 0;
}

// 每種個資一條規則：find 回找到的值（只在程式內部比對用，不回給使用者、不印出來）。
// 所有規則都是有界或線性的寫法（擋 ReDoS：200K 字元的惡意字串也要在 200ms 內跑完，見 smoke 的效能回歸測試）。
const allMatches = (re, s) => Array.from(s.matchAll(re), (m) => m[0]);
const digitsOnly = (v) => v.replace(/\D/g, "");

const EMAIL_LOCAL_CH = /[A-Za-z0-9._%+-]/;
const EMAIL_DOMAIN_STICKY = /[A-Za-z0-9.-]+\.[A-Za-z]{2,}/y;
/**
 * Email：不用一條「[...]+@[...]+」的大 regex（長字串會變成平方時間），改成先找 @，
 * 再看 @ 前一個字是不是 email 用字、@ 後面從那一點開始比 domain（sticky，每段只往後掃到下一個不是 domain 用字的地方）。
 */
function findEmails(s) {
  const out = [];
  let i = s.indexOf("@");
  while (i !== -1) {
    if (i > 0 && EMAIL_LOCAL_CH.test(s[i - 1])) {
      EMAIL_DOMAIN_STICKY.lastIndex = i + 1;
      const m = EMAIL_DOMAIN_STICKY.exec(s);
      if (m) {
        let j = i;
        while (j > 0 && i - j < 64 && EMAIL_LOCAL_CH.test(s[j - 1])) j--;
        out.push(`${s.slice(j, i)}@${m[0]}`.toLowerCase());
      }
    }
    i = s.indexOf("@", i + 1);
  }
  return out;
}

// 台灣地址（啟發式，保守）：〔縣市〕＋區／鄉／鎮／市＋路／街／大道（可接 段、巷、弄）＋門牌數字＋號。
// 只認得這種寫法：沒寫門牌號、只寫「大安區」「忠孝東路」、或寫法差很多的地址認不出來（也就擋不到）。
const ADDRESS_RE =
  /(?:[一-鿿]{1,3}[縣市])?[一-鿿]{1,3}[區鄉鎮市][一-鿿0-9]{1,8}?(?:路|街|大道)(?:[0-9一二三四五六七八九十]{1,3}段)?(?:[0-9]{1,5}巷)?(?:[0-9]{1,5}弄)?[0-9]{1,5}(?:之[0-9]{1,3})?號/gu;

// 0.9.12（Codex 第二輪複審 4）：沒有分隔符號的市話（0223456789、037123456；全形數字先 NFKC 成半形再比）。
// 台灣市話＝0＋區碼（2～8 開頭）＋號碼，含 0 共 9～10 碼；前後接數字的（訂單編號、卡號一段）不算。
// 0.9.12（第三輪複審 4）：前面接英數字、連字號、底線的也不算（SO-0223456789、ORD_0223456789、A0223456789 是編號，不是電話）；
// 後面不能接數字。比對前已 NFKC（全形英數、全形連字號都變半形），全形的也列進來當保險。不用全面的數字白名單。
const LANDLINE_PLAIN_RE = /(?<![A-Za-z0-9０-９Ａ-Ｚａ-ｚ_\-－])0[2-8]\d{7,8}(?!\d)/g;
// 0.9.12（第四輪複審 2）：上面的編號排除只給「沒標籤」的用；前面有明確的電話標籤（電話、市話、手機、聯絡、tel、phone，大小寫不拘；
// 全形先 NFKC 成半形）再接冒號、連字號、空白或什麼都不接的，一律當電話遮（tel0223456789、電話-0223456789 以前被排除規則漏掉）。
// 只遮號碼本身（標籤留著）。
// 0.9.12（第五輪複審 第 4 項）：英文標籤 tel／phone 加左邊界：前面不能接英文字母或數字（HOTEL-0223456789、MICROPHONE0223456789
// 不是電話標籤，不遮）；中文標籤不變。
// 0.9.12（第六輪複審 第 6 項）：第五輪的「標籤和號碼中間最多 10 個分隔字」會漏遮（電話：----------0223456789 這種 11 個以上的），
// 改成不用正規式往回看，改用線性掃描（labeledPhones）：找到標籤 → 往後跳過任意長度的空白、冒號、連字號（含全形）→ 看接著的是不是
// 市話（0＋2～8＋共 9～10 碼）或手機（09＋共 10 碼），後面不能再接數字。每個分隔字只會被它前面那一個標籤掃過一次（標籤本身不是分隔字），
// 整段是線性時間，超長空白、連字號也不會變慢（ReDoS）。只遮號碼本身（標籤留著）。
const PHONE_LABEL_RE = /(?<![A-Za-z0-9])(?:tel|phone)|電話|市話|手機|聯絡/giu;
const PHONE_SEP_RE = /[\s:\-：－]/u;
/** 有電話標籤的號碼 → [{ index, end, kind: "landline"|"mobile" }]（s 先 NFKC 過；全形的分隔字也認得當保險）。 */
export function labeledPhones(s) {
  const t = String(s ?? "");
  const out = [];
  for (const m of t.matchAll(PHONE_LABEL_RE)) {
    let i = m.index + m[0].length;
    while (i < t.length && PHONE_SEP_RE.test(t[i])) i++;
    let j = i;
    while (j < t.length && t.charCodeAt(j) >= 48 && t.charCodeAt(j) <= 57) j++;
    const len = j - i;
    if (t[i] !== "0" || len < 9 || len > 10) continue;
    const d = t[i + 1];
    if (d >= "2" && d <= "8") out.push({ index: i, end: j, kind: "landline" });
    else if (d === "9" && len === 10) out.push({ index: i, end: j, kind: "mobile" });
  }
  return out;
}
/** 0.9.12（第五輪複審 第 4 項）：給測試量時間用（沒標籤的市話規則；有標籤的改成 labeledPhones，第六輪）。 */
export const LANDLINE_RES = Object.freeze({ plain: LANDLINE_PLAIN_RE });

const PII_RULES = [
  {
    label: "手機號碼",
    find: (s) => [...allMatches(/(?<!\d)09(?:[-\s]?\d){8}(?!\d)/g, s), ...allMatches(/\+886[-\s]?9(?:[-\s]?\d){8}(?!\d)/g, s),
      ...labeledPhones(s).filter((p) => p.kind === "mobile").map((p) => s.slice(p.index, p.end))].map(digitsOnly),
  },
  {
    label: "市話號碼",
    // 0X-XXXXXXX、0XX-XXXXXXX、(02)2345-6789、02 2345 6789、+886-2-2345-6789
    find: (s) =>
      [
        ...allMatches(/(?<!\d)0[2-8]\d{0,2}[-\s]\d{3,4}[-\s]?\d{3,4}(?!\d)/g, s),
        ...allMatches(LANDLINE_PLAIN_RE, s),
        ...labeledPhones(s).filter((p) => p.kind === "landline").map((p) => s.slice(p.index, p.end)),
        ...allMatches(/\(0[2-8]\d{0,2}\)\s?\d{3,4}[-\s]?\d{3,4}(?!\d)/g, s),
        ...allMatches(/\+886[-\s]?[2-8]\d{0,2}[-\s]?\d{3,4}[-\s]?\d{3,4}(?!\d)/g, s),
      ].map(digitsOnly),
  },
  {
    label: "身分證字號",
    find: (s) => allMatches(/(?<![A-Za-z0-9])[A-Za-z]\d{9}(?!\d)/g, s).map((v) => v.toUpperCase()),
  },
  {
    label: "信用卡號",
    find: (s) =>
      allMatches(/(?<!\d)\d(?:[-\s]?\d){12,18}(?!\d)/g, s)
        .map(digitsOnly)
        .filter((d) => d.length >= 13 && d.length <= 19 && luhnOk(d)),
  },
  { label: "Email", find: findEmails },
  { label: "地址", find: (s) => allMatches(ADDRESS_RE, s) },
];

// 0.9.8（Codex 審查第 8 項）：把個資換成「［個資已遮］」再貼到 Chat／寫進 outbox。
// 一個字一個字做 NFKC（全形數字、全形＠ 也認得），比對在正規化後的副本上做，再對回原文的位置換掉；沒對到的字原樣保留（不改全形標點）。
const PII_MASK = "［個資已遮］";
const PII_MASK_RES = [
  /(?<!\d)09(?:[-\s]?\d){8}(?!\d)/g,
  /\+886[-\s]?9(?:[-\s]?\d){8}(?!\d)/g,
  /(?<!\d)0[2-8]\d{0,2}[-\s]\d{3,4}[-\s]?\d{3,4}(?!\d)/g,
  LANDLINE_PLAIN_RE,
  /\(0[2-8]\d{0,2}\)\s?\d{3,4}[-\s]?\d{3,4}(?!\d)/g,
  /\+886[-\s]?[2-8]\d{0,2}[-\s]?\d{3,4}[-\s]?\d{3,4}(?!\d)/g,
  /(?<![A-Za-z0-9])[A-Za-z]\d{9}(?!\d)/g,
  /[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}/g,
];
export function maskPii(text) {
  const src = String(text ?? "");
  if (!src) return src;
  let norm = "";
  const from = []; // 正規化後第 i 個字元 → 原文的 [開始, 結束)
  for (let i = 0; i < src.length; ) {
    const cp = src.codePointAt(i);
    const ch = String.fromCodePoint(cp);
    const n = ch.normalize("NFKC");
    for (let k = 0; k < n.length; k++) from.push([i, i + ch.length]);
    norm += n;
    i += ch.length;
  }
  const ranges = [];
  const add = (s, e) => { if (e > s) ranges.push([from[s][0], from[e - 1][1]]); };
  for (const re of PII_MASK_RES) for (const m of norm.matchAll(re)) add(m.index, m.index + m[0].length);
  for (const p of labeledPhones(norm)) add(p.index, p.end); // 0.9.12（第六輪複審 第 6 項）：有電話標籤的（線性掃描，分隔字不限長度）
  for (const m of norm.matchAll(/(?<!\d)\d(?:[-\s]?\d){12,18}(?!\d)/g)) {
    const d = digitsOnly(m[0]);
    if (d.length >= 13 && d.length <= 19 && luhnOk(d)) add(m.index, m.index + m[0].length);
  }
  for (const m of norm.matchAll(ADDRESS_RE)) add(m.index, m.index + m[0].length);
  if (!ranges.length) return src;
  ranges.sort((a, b) => a[0] - b[0]);
  const merged = [];
  for (const r of ranges) {
    const last = merged[merged.length - 1];
    if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]);
    else merged.push([...r]);
  }
  let out = "";
  let pos = 0;
  for (const [s, e] of merged) {
    out += src.slice(pos, s) + PII_MASK;
    pos = e;
  }
  return out + src.slice(pos);
}

/** 回找到的 [{label, value}]。先對副本做 NFKC（全形數字、全形＠ 這類變形字還原）再偵測。 */
export function findPiiMatches(text) {
  const s = String(text ?? "").normalize("NFKC");
  const out = [];
  for (const r of PII_RULES) for (const value of r.find(s)) out.push({ label: r.label, value });
  return out;
}

/** 回找到的個資類型名稱（不回原文，避免再被印出來） */
export function findPii(text) {
  return [...new Set(findPiiMatches(text).map((m) => m.label))];
}

/** 個資拒收訊息：照實講這是程式照格式猜的（地址尤其是），不叫人換寫法繞過 */
export function piiRejectMessage(verb, labels, hint = "請把這些改成代稱再記一次，例：「陳先生（電話見訂單系統）」。") {
  return (
    `沒有${verb}：內容裡看起來有個資（${labels.join("、")}）。助理的規矩：電話、地址、身分證字號、信用卡號、email 不寫進助理資料夾。${hint}` +
    `（這是程式照格式猜的：電話、身分證字號、信用卡號、email 看數字和符號的樣子〔全形也算〕；地址只認得「縣市／區鄉鎮＋路街＋門牌號」這種寫法，可能誤判。` +
    `如果其實不是個資，請照實跟主人說被擋的原因，由主人決定怎麼寫，不要自己換寫法繞過。）`
  );
}

// ---------- 時區 ----------
// 寫日記的「今天」、待整理每一筆的時間用哪個時區：看環境變數 BUDDYOS_TIMEZONE（擴充 manifest.json 的 mcp_config.env 帶進來，
// 值跟 plugin 的 pack/pack.json 的 timezone 對應，mcp/build.mjs 檢查兩邊一致）。
//   沒設（舊的 manifest、直接跑 server）→ Asia/Taipei；
//   "system" 或空字串 → 電腦的時區（這個版本）；其他 → 那個 IANA 時區名（這台 node 不認得就用電腦的時區）。
// label 是說明文字和待整理標題行用的名字：Asia/Taipei →「台北」（跟以前的字一樣）；電腦的時區 →「本機」；其他 → 時區名。
export function resolveTimezone(raw = process.env.BUDDYOS_TIMEZONE) {
  if (raw === undefined || raw === null) return { tz: "Asia/Taipei", label: "台北" };
  const v = String(raw).trim();
  if (v === "" || v.toLowerCase() === "system") return { tz: undefined, label: "本機" };
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: v });
  } catch {
    return { tz: undefined, label: "本機" };
  }
  return { tz: v, label: v === "Asia/Taipei" ? "台北" : v };
}

export const TIMEZONE = resolveTimezone();

// ---------- add_note ----------

function taipeiNow() {
  const fmt = new Intl.DateTimeFormat("zh-TW", {
    timeZone: TIMEZONE.tz,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  const p = Object.fromEntries(fmt.formatToParts(new Date()).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day} ${p.hour === "24" ? "00" : p.hour}:${p.minute}`;
}

function oneLine(s, max) {
  return String(s).replace(/[\r\n]+/g, " ").trim().slice(0, max);
}

/**
 * 附加一筆到 {assistant_dir}/100_Todo/待整理.md。
 * 只 append、不覆寫、不刪；路徑 realpath 後必須剛好是那個檔。
 * 回傳 { file, index }。
 */
export function addNote(rawDir, { content, kind, source }) {
  const root = resolveAssistantDir(rawDir);

  const text = String(content ?? "").trim();
  if (!text) throw new UserFacingError("content 是空的，沒有東西可以記。");

  const pii = findPii(`${text}\n${source ?? ""}`);
  if (pii.length) throw new UserFacingError(piiRejectMessage("記", pii));
  // 跟 write_file／edit_file 同一條安全管線（\0、密鑰、開檔後 fstat、UTF-8、完整結果檢查、1 MB 上限）
  assertSafeText(`${text}\n${source ?? ""}`, undefined, undefined, "記");

  const k = kind && KINDS.includes(kind) ? kind : "其他";
  const src = source ? oneLine(source, 50) || "未註明" : "未註明";

  // 1) 100_Todo 資料夾：存在就 realpath 檢查；不存在就建（只建這一層）
  const dirPath = path.join(root, NOTE_DIR);
  const expectedDir = path.join(root, NOTE_DIR);
  if (fs.existsSync(dirPath) || isSymlink(dirPath)) {
    let realDir;
    try {
      realDir = fs.realpathSync(dirPath);
    } catch {
      throw new UserFacingError(`沒有記：${NOTE_DIR} 是壞掉的連結，基於安全拒寫。`);
    }
    if (realDir !== expectedDir || !isInside(root, realDir)) {
      throw new UserFacingError(`沒有記：${NOTE_DIR} 連到助理資料夾外面（或別的位置），基於安全拒寫。`);
    }
    if (!fs.statSync(realDir).isDirectory()) {
      throw new UserFacingError(`沒有記：${NOTE_DIR} 不是資料夾。`);
    }
  } else {
    fs.mkdirSync(dirPath);
  }

  // 2) 待整理.md：存在就 realpath 檢查，必須剛好是 root/100_Todo/待整理.md（擋 symlink 逃逸）
  const filePath = path.join(expectedDir, NOTE_FILE);
  let isNew = false;
  if (isSymlink(filePath)) {
    throw new UserFacingError(`沒有記：${NOTE_DIR}/${NOTE_FILE} 是連結檔，基於安全拒寫。`);
  }
  if (fs.existsSync(filePath)) {
    const realFile = fs.realpathSync(filePath);
    if (realFile !== filePath || !isInside(root, realFile)) {
      throw new UserFacingError(`沒有記：${NOTE_DIR}/${NOTE_FILE} 指到別的位置，基於安全拒寫。`);
    }
    if (!fs.statSync(realFile).isFile()) {
      throw new UserFacingError(`沒有記：${NOTE_DIR}/${NOTE_FILE} 不是一般檔案。`);
    }
  } else {
    isNew = true;
  }

  // 3) 開檔後檢查、從同一個 fd 讀原文，算第幾筆：取現有最大筆號 +1（delete_note 刪筆不重新編號，用筆數 +1 會撞號）
  // 4) 只 append；O_NOFOLLOW 再擋一次 symlink；新檔用 O_EXCL 避免蓋掉同時出現的檔
  const rel = `${NOTE_DIR}/${NOTE_FILE}`;
  const now = taipeiNow();
  let index;
  appendChecked(
    filePath,
    rel,
    "記",
    isNew,
    (existing) => {
      const nums = [...existing.matchAll(NOTE_HEADING_RE_G)].map((m) => Number(m[1]));
      index = (nums.length ? Math.max(...nums) : 0) + 1;
      const entry =
        (existing && !existing.endsWith("\n") ? "\n" : "") +
        `\n## 第 ${index} 筆｜${now}（${TIMEZONE.label}）\n` +
        `- 類型：${k}\n` +
        `- 來源：${src}\n\n` +
        `${text}\n`;
      return (existing ? "" : NOTE_HEADER) + entry;
    },
    `${text}\n${src}`
  );

  return { file: filePath, rel, index, kind: k, source: src };
}

function isSymlink(p) {
  try {
    return fs.lstatSync(p).isSymbolicLink();
  } catch {
    return false;
  }
}

// =====================================================================
// search_memory、read_note、list_todos、complete_todo、write_journal
// =====================================================================

// 搜尋、讀檔的白名單（相對助理資料夾，第一層）。300_Journal 不在裡面：日記預設不讀。
export const SEARCH_ROOTS = ["000_Agent/memory", "100_Todo", "200_Reference", "400_Project"];
export const MEMORY_INDEX = "000_Agent/memory/MEMORY.md";
export const JOURNAL_DIR = "300_Journal";

// 上限
export const LIMITS = {
  searchFileBytes: 512 * 1024, // 搜尋時單檔超過就跳過
  searchMaxFiles: 3000, // 最多掃幾個檔
  searchMaxResults: 20,
  snippetChars: 200,
  readNoteBytes: 256 * 1024, // read_note 單檔上限
  todoFileBytes: 512 * 1024, // list_todos／complete_todo 單檔上限
  todoMaxItems: 300,
  journalChars: 20000,
};

const SKIP_DIR_NAMES = new Set(["node_modules"]);

// 路徑裡不准的字：控制字元、看不見的格式字元（零寬字元、左右方向控制這類，用來偽裝檔名）
// 控制字元用 \p{Cc}（含 C0、DEL、C1 的 U+0080–U+009F）
const BAD_PATH_CHARS_RE = /\p{Cc}|[\u2028\u2029]|\p{Cf}/u;

/** 把使用者給的相對路徑整理成用「/」分隔的段落；不合法就丟錯（不准絕對路徑、..、.、隱藏檔、空段、看不見的字元） */
export function normalizeRel(input) {
  const s = String(input ?? "").trim();
  if (!s) throw new UserFacingError("沒有給路徑。");
  if (s.includes("\0") || BAD_PATH_CHARS_RE.test(s)) throw new UserFacingError("路徑格式不對（有控制字元或看不見的字元）。");
  if (path.isAbsolute(s) || /^[A-Za-z]:/.test(s) || s.startsWith("/") || s.startsWith("\\") || s.startsWith("~")) {
    throw new UserFacingError("請給助理資料夾裡的相對路徑（例：200_Reference/沙發保養.md），不收完整路徑。");
  }
  const segs = s.replace(/\\/g, "/").split("/");
  for (const seg of segs) {
    if (seg === "" || seg === "." || seg === "..") {
      throw new UserFacingError("路徑不能有 ..、. 或空的段落（基於安全，只能讀助理資料夾裡的檔）。");
    }
    // NFKC 把全形「．」「／」這類變形字還原再檢查，擋「．git」這種偽裝
    const k = seg.normalize("NFKC");
    if (seg.startsWith(".") || k.startsWith(".")) {
      throw new UserFacingError("不碰隱藏檔或隱藏資料夾（.git、.claude、.codex、.buddyos.env 這類）。");
    }
    if (k === ".." || k.includes("/") || k.includes("\\")) {
      throw new UserFacingError("路徑格式不對（有變形的 / 或 ..）。");
    }
  }
  return segs;
}

/** 段落是否在搜尋／讀檔白名單裡（只收 .md） */
export function isReadableSegs(segs) {
  if (!segs.length || !segs[segs.length - 1].toLowerCase().endsWith(".md")) return false;
  if (segs.some((x) => x.startsWith(".") || x === "" || x === ".." || SKIP_DIR_NAMES.has(x))) return false;
  const [a, b] = segs;
  if (a === "000_Agent") return b === "memory" && segs.length >= 3;
  if (a === "100_Todo" || a === "200_Reference") return segs.length >= 2;
  if (a === "400_Project") return segs.length >= 3; // 400_Project/<專案>/** 才算
  return false;
}

function toPosixRel(root, abs) {
  return path.relative(root, abs).split(path.sep).join("/");
}

function lstatOrNull(p) {
  try {
    return fs.lstatSync(p);
  } catch {
    return null;
  }
}

/**
 * 寫入用：full 必須存在、是一般檔，而且路上沒有任何 symlink（realpath 要剛好等於 full）。
 */
function assertPlainFile(root, full, relShown) {
  const st = lstatOrNull(full);
  if (!st) throw new UserFacingError(`找不到 ${relShown}。`);
  if (st.isSymbolicLink()) throw new UserFacingError(`${relShown} 是連結檔，基於安全不動它。`);
  let real;
  try {
    real = fs.realpathSync(full);
  } catch {
    throw new UserFacingError(`${relShown} 讀不到。`);
  }
  if (real !== full || !isInside(root, real)) {
    throw new UserFacingError(`${relShown} 經過連結指到別的位置，基於安全不動它。`);
  }
  if (!st.isFile()) throw new UserFacingError(`${relShown} 不是一般檔案。`);
  return st;
}

// ---------- 開檔後再檢查（所有讀寫入口共用） ----------

const FC = fs.constants;
const O_NOFOLLOW = FC.O_NOFOLLOW ?? 0;
const O_NONBLOCK = FC.O_NONBLOCK ?? 0;

/** 從 fd 的開頭讀全部（用 pread，不動 fd 的位置）；超過 maxBytes 回 null */
function readAllFd(fd, maxBytes) {
  const chunks = [];
  let total = 0;
  const chunk = Buffer.allocUnsafe(64 * 1024);
  for (;;) {
    const n = fs.readSync(fd, chunk, 0, chunk.length, total);
    if (n === 0) break;
    total += n;
    if (total > maxBytes) return null;
    chunks.push(Buffer.from(chunk.subarray(0, n)));
  }
  return Buffer.concat(chunks, total);
}

function writeAll(fd, data) {
  const b = Buffer.isBuffer(data) ? data : Buffer.from(String(data), "utf8");
  let off = 0;
  while (off < b.length) off += fs.writeSync(fd, b, off, b.length - off);
}

/**
 * 開檔後用 fstat 檢查開到的那個檔（擋「檢查完、開檔前被換掉」）：
 * O_NOFOLLOW（最後一層是連結就開不了）、O_NONBLOCK（被換成 FIFO 也不會卡住）；要是一般檔、沒有別的硬連結（nlink>1）、在大小上限內。
 * 回 { buf, st } 或 { skip: "link"|"not-file"|"hardlink"|"large", size }。
 */
export function openAndRead(p, maxBytes) {
  let fd;
  try {
    fd = fs.openSync(p, FC.O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
  } catch (e) {
    return { skip: e.code === "ELOOP" ? "link" : "not-file" };
  }
  try {
    const st = fs.fstatSync(fd);
    if (!st.isFile()) return { skip: "not-file" };
    if (st.nlink > 1) return { skip: "hardlink" };
    if (st.size > maxBytes) return { skip: "large", size: st.size };
    const buf = readAllFd(fd, maxBytes);
    if (!buf) return { skip: "large", size: st.size };
    return { buf, st };
  } finally {
    fs.closeSync(fd);
  }
}

const hardlinkMsg = (verb, rel) => `沒有${verb}：「${rel}」有別的硬連結（可能連到助理資料夾外面），基於安全不動它。`;
const tooBigMsg = (verb, rel, size, max) =>
  `沒有${verb}：「${rel}」太大（${Math.round((size || 0) / 1024)} KB，上限 ${Math.round(max / 1024)} KB），請回 Claude Code 處理。`;

/** openAndRead 的 skip 轉成給使用者看的錯誤 */
function throwSkip(r, verb, rel, max) {
  if (r.skip === "hardlink") throw new UserFacingError(hardlinkMsg(verb, rel));
  if (r.skip === "large") throw new UserFacingError(tooBigMsg(verb, rel, r.size, max));
  if (r.skip === "link") throw new UserFacingError(`沒有${verb}：「${rel}」是連結檔，基於安全不動它。`);
  throw new UserFacingError(`沒有${verb}：「${rel}」不是一般檔案（或剛剛被換掉了），請再試一次。`);
}

/**
 * 附加寫入（add_note、write_journal 共用）：開檔（O_APPEND＋O_NOFOLLOW；新檔 O_CREAT|O_EXCL）→ fstat 檢查
 * （一般檔、nlink=1、1 MB 內）→ 從同一個 fd 讀原文（UTF-8、沒有 \0）→ build(原文) 算出要附加的段落 →
 * 寫完的整份過大小上限與個資／密鑰完整結果檢查（checkText 是使用者給的內容）→ 才寫。任何一關不過就不寫。
 */
function appendChecked(full, rel, verb, isNew, build, checkText) {
  if (isNew) {
    // 新檔：開檔前先檢查完，避免檢查失敗留下空檔
    const piece = build("");
    assertResultSize(piece, rel, verb);
    assertSafeText(checkText, "", piece, verb);
  }
  let fd;
  try {
    fd = fs.openSync(full, FC.O_RDWR | FC.O_APPEND | O_NOFOLLOW | O_NONBLOCK | (isNew ? FC.O_CREAT | FC.O_EXCL : 0), 0o644);
  } catch (e) {
    if (e.code === "ELOOP") throw new UserFacingError(`沒有${verb}：「${rel}」是連結檔，基於安全拒寫。`);
    if (e.code === "EEXIST") throw new UserFacingError(`沒有${verb}：「${rel}」剛剛被別的程式建立了，請再試一次。`);
    throw e;
  }
  try {
    const st = fs.fstatSync(fd);
    if (!st.isFile()) throw new UserFacingError(`沒有${verb}：「${rel}」不是一般檔案。`);
    if (st.nlink > 1) throw new UserFacingError(hardlinkMsg(verb, rel));
    if (st.size > FILE_LIMITS.fileBytes) throw new UserFacingError(tooBigMsg(verb, rel, st.size, FILE_LIMITS.fileBytes));
    const buf = readAllFd(fd, FILE_LIMITS.fileBytes);
    if (!buf) throw new UserFacingError(tooBigMsg(verb, rel, st.size, FILE_LIMITS.fileBytes));
    const existing = decodeUtf8(buf, rel, verb);
    const piece = build(existing);
    const updated = existing + piece;
    assertResultSize(updated, rel, verb);
    assertSafeText(checkText, existing, updated, verb);
    writeAll(fd, piece);
    fs.fsyncSync(fd);
    return { existing, piece };
  } finally {
    fs.closeSync(fd);
  }
}

// ---------- search_memory ----------

function* walkMd(root, relDir, state) {
  const abs = path.join(root, ...relDir.split("/"));
  let entries;
  try {
    entries = fs.readdirSync(abs, { withFileTypes: true });
  } catch {
    return;
  }
  entries.sort((x, y) => (x.name < y.name ? -1 : x.name > y.name ? 1 : 0));
  for (const e of entries) {
    if (state.files >= LIMITS.searchMaxFiles) {
      state.truncatedFiles = true;
      return;
    }
    if (e.name.startsWith(".") || SKIP_DIR_NAMES.has(e.name)) continue;
    if (e.isSymbolicLink()) {
      state.skippedLinks++;
      continue;
    }
    const rel = `${relDir}/${e.name}`;
    if (e.isDirectory()) {
      yield* walkMd(root, rel, state);
    } else if (e.isFile() && e.name.toLowerCase().endsWith(".md")) {
      if (!isReadableSegs(rel.split("/"))) continue;
      state.files++;
      yield rel;
    }
  }
}

function makeSnippet(line, terms) {
  const t = line.trim();
  const max = LIMITS.snippetChars;
  if (t.length <= max) return t;
  const low = t.toLowerCase();
  let pos = low.indexOf(terms[0]);
  if (pos < 0) pos = 0;
  const start = Math.max(0, pos - Math.floor(max / 3));
  const out = t.slice(start, start + max);
  return (start > 0 ? "…" : "") + out + (start + max < t.length ? "…" : "");
}

function readSmallText(root, rel, maxBytes) {
  const full = path.join(root, ...rel.split("/"));
  const st = lstatOrNull(full);
  if (!st || !st.isFile() || st.isSymbolicLink()) return { skip: "not-file" };
  if (st.size > maxBytes) return { skip: "large", size: st.size };
  let real;
  try {
    real = fs.realpathSync(full);
  } catch {
    return { skip: "not-file" };
  }
  if (real !== full || !isInside(root, real)) return { skip: "link" };
  // 開檔後 fstat 再檢查（nlink>1 的硬連結跳過，算在 skipped_links）
  const r = openAndRead(real, maxBytes);
  if (r.skip) return r;
  return { text: r.buf.toString("utf8") };
}

/**
 * 在白名單資料夾裡找含關鍵字的行。關鍵字用空白分開，同一行全部都有才算；全部都沒找到時退一步找「有任一個」。
 * 回 { query, index_hits, results, total, truncated, skipped_large, files_scanned }，路徑一律相對。
 */
export function searchMemory(rawDir, { query, limit }) {
  const root = resolveAssistantDir(rawDir);
  const q = String(query ?? "").trim();
  if (!q) throw new UserFacingError("query 是空的，請給要找的關鍵字。");
  const terms = [...new Set(q.toLowerCase().split(/\s+/).filter(Boolean))];
  const lim = Math.min(Math.max(1, Number(limit) || 10), LIMITS.searchMaxResults);

  const state = { files: 0, skippedLinks: 0, truncatedFiles: false };
  const files = []; // [{rel, lines}]
  let skippedLarge = 0;
  for (const top of SEARCH_ROOTS) {
    const topAbs = path.join(root, ...top.split("/"));
    const st = lstatOrNull(topAbs);
    if (!st || st.isSymbolicLink() || !st.isDirectory()) continue;
    for (const rel of walkMd(root, top, state)) {
      const r = readSmallText(root, rel, LIMITS.searchFileBytes);
      if (r.skip === "large") skippedLarge++;
      if (r.skip === "hardlink" || r.skip === "link") state.skippedLinks++;
      if (r.text === undefined) continue;
      files.push({ rel, lines: r.text.split(/\r?\n/) });
    }
  }

  const run = (mode) => {
    const match = (s) => {
      const low = s.toLowerCase();
      return mode === "all" ? terms.every((t) => low.includes(t)) : terms.some((t) => low.includes(t));
    };
    const index = [];
    const hits = [];
    for (const f of files) {
      const isIndex = f.rel === MEMORY_INDEX;
      let any = false;
      f.lines.forEach((ln, i) => {
        if (ln.trim() && match(ln)) {
          any = true;
          (isIndex ? index : hits).push({ path: f.rel, line: i + 1, snippet: makeSnippet(ln, terms) });
        }
      });
      // 檔名符合、內文沒有：回第一行當線索
      if (!any && !isIndex && match(f.rel)) {
        const first = f.lines.findIndex((x) => x.trim());
        hits.push({ path: f.rel, line: first >= 0 ? first + 1 : 1, snippet: `（檔名符合）${first >= 0 ? makeSnippet(f.lines[first], terms) : ""}` });
      }
    }
    return { index, hits };
  };

  let mode = "all";
  let r = run("all");
  if (!r.index.length && !r.hits.length && terms.length > 1) {
    mode = "any";
    r = run("any");
  }
  return {
    query: q,
    match: mode === "all" ? "每個關鍵字都有" : "有任一個關鍵字（全部都有的找不到）",
    index_hits: r.index.slice(0, lim),
    results: r.hits.slice(0, lim),
    total: r.hits.length,
    truncated: r.hits.length > lim || r.index.length > lim || state.truncatedFiles,
    files_scanned: files.length,
    skipped_large: skippedLarge,
    skipped_links: state.skippedLinks,
    scope: `${SEARCH_ROOTS.join("、")}（不含 300_Journal、隱藏資料夾、000_Agent/scripts）`,
  };
}

// ---------- read_note ----------

// read_note 範圍放寬到整個助理資料夾的文字檔（守同樣的安全線，見下面「整個助理資料夾的讀寫」）
export function readNote(rawDir, { path: relInput }) {
  const root = resolveAssistantDir(rawDir);
  const rootN = fs.realpathSync.native(root);
  const segs = normalizeFileRel(relInput, "讀");
  const rel = segs.join("/");
  const full = path.join(rootN, ...segs);
  const st = lstatOrNull(full);
  if (!st) throw new UserFacingError(`找不到「${rel}」。可以先用 search_memory 找正確路徑。`);
  let real;
  try {
    real = fs.realpathSync.native(full);
  } catch {
    throw new UserFacingError(`「${rel}」是壞掉的連結，不讀。`);
  }
  if (!isInside(rootN, real)) throw new UserFacingError(`「${rel}」連到助理資料夾外面，基於安全不讀。`);
  // 連結指到資料夾裡的別處也要再過一次安全線（例：連到 .git 裡、連到非文字檔）
  try {
    normalizeFileRel(toPosixRel(rootN, real), "讀");
  } catch {
    throw new UserFacingError(`「${rel}」連到不能讀的位置，基於安全不讀。`);
  }
  // 開檔後 fstat 再檢查（一般檔、沒有別的硬連結、大小上限），從同一個 fd 讀
  const r = openAndRead(real, LIMITS.readNoteBytes);
  if (r.skip === "hardlink") throw new UserFacingError(`「${rel}」有別的硬連結（可能連到助理資料夾外面），基於安全不讀。`);
  if (r.skip === "large") {
    throw new UserFacingError(
      `「${rel}」太大（${Math.round((r.size || 0) / 1024)} KB，上限 ${LIMITS.readNoteBytes / 1024} KB），不整份讀。請用 search_memory 找要的那幾行，或回 Claude Code 讀。`
    );
  }
  if (r.skip) throw new UserFacingError(`「${rel}」不是一般檔案（或剛剛被換掉了），不讀。`);
  const text = decodeUtf8(r.buf, rel, "讀");
  return { path: rel, text, bytes: r.buf.length };
}

// ---------- 待辦（一件一個檔；舊格式 `- [ ]` 行只在過渡期讀）----------
//
// 新格式規則照 buddyos plugin 範本 000_Agent/scripts/todo/FORMAT.md（todo.py 也照那份）：
//   位置：100_Todo/ 第一層、400_Project/<專案>/todo/ 第一層；做完搬到同處的 archive/。
//   檔名：YYYY-MM-DD-HHMM-<標題>.md；檔頭 YAML 9 個鍵：title、status、assign、flow、due、project、created、done、source。
//   總表 100_Todo/todo總表.md：程式產生、唯讀；每行一般條列（不放勾選框），格式跟 todo.py index 逐字一樣。
// 舊格式（100_Todo 第一層非日期開頭的主題檔、400_Project/<專案>/<專案>_待辦.md 裡的 `- [ ]` 行）：
//   使用者升級後舊待辦還沒轉完的過渡期照舊列、照舊改 `- [x]`，標「舊格式」。

export const TODO_NAME_RE = /^\d{4}-\d{2}-\d{2}-\d{4}-.+\.md$/;
export const TODO_STATUSES = ["進行中", "等回覆", "要討論", "想做"];
export const TODO_KEYS = ["title", "status", "assign", "flow", "due", "project", "created", "done", "source"];
export const TODO_INDEX_NAME = "todo總表.md";
export const TODO_INDEX_REL = `100_Todo/${TODO_INDEX_NAME}`;
const NON_PROJECT = "非專案";
// 100_Todo 第一層不是待辦主題檔的（跟 todo.py 的 NOT_TOPIC_FILES 一致；另外檔名含「總表」的都不算）
// Ask_God 的總表 Ask_God.md 也不算（todo.py 0.9.2 也列了）
const NOT_TOPIC_FILES = new Set(["README.md", TODO_INDEX_NAME, "待整理.md", "Ask_God.md"]);

/** 段落是否是新格式、還沒做完的待辦檔（100_Todo/<名> 或 400_Project/<專案>/todo/<名>） */
export function isNewTodoSegs(segs) {
  if (segs.some((x) => x.startsWith("."))) return false;
  const f = segs[segs.length - 1];
  if (!TODO_NAME_RE.test(f)) return false;
  if (segs.length === 2 && segs[0] === "100_Todo") return true;
  return segs.length === 4 && segs[0] === "400_Project" && segs[2] === "todo";
}

/** 段落是否是舊格式待辦檔（過渡期用） */
export function isTodoSegs(segs) {
  if (segs.some((x) => x.startsWith("."))) return false;
  if (segs.length === 2 && segs[0] === "100_Todo") {
    const f = segs[1];
    return f.toLowerCase().endsWith(".md") && !TODO_NAME_RE.test(f) && !NOT_TOPIC_FILES.has(f) && !f.includes("總表");
  }
  if (segs.length === 3 && segs[0] === "400_Project") {
    return segs[2].endsWith("_待辦.md");
  }
  return false;
}

/** 讀檔頭：跟 todo.py 的 parse_full 同一套（去 BOM、換行統一成 \n、--- 開頭、找下一個 \n---、值的引號去掉） */
export function parseTodoFrontMatter(raw) {
  const text = String(raw).replace(/^﻿/, "").replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  const meta = {};
  let body = text;
  if (text.startsWith("---\n")) {
    const end = text.indexOf("\n---", 3);
    if (end !== -1) {
      const head = end > 3 ? text.slice(4, end) : "";
      const rest = text.slice(end + 4);
      body = rest.startsWith("\n") ? rest.slice(1) : rest;
      for (const line of head.split("\n")) {
        if (!line.trim() || !line.includes(":")) continue;
        const i = line.indexOf(":");
        const k = line.slice(0, i).trim();
        let v = line.slice(i + 1).trim();
        if (v.length >= 2 && v.startsWith('"') && v.endsWith('"')) {
          try {
            v = JSON.parse(v);
          } catch {
            v = v.slice(1, -1);
          }
        } else if (v.length >= 2 && v.startsWith("'") && v.endsWith("'")) {
          v = v.slice(1, -1).replace(/''/g, "'");
        }
        meta[k] = typeof v === "string" ? v : String(v);
      }
    }
  }
  return { meta, body };
}

function listDirSorted(abs) {
  const st = lstatOrNull(abs);
  if (!st || st.isSymbolicLink() || !st.isDirectory()) return [];
  try {
    return fs.readdirSync(abs, { withFileTypes: true }).sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  } catch {
    return [];
  }
}

/** 新格式待辦所在的資料夾（只含未完成區）：[{ rel, project }] */
function newTodoDirs(root, scope) {
  const out = [];
  if (scope === "all" || scope === "100_Todo") out.push({ rel: "100_Todo", project: "" });
  if (scope === "all" || scope === "400_Project") {
    for (const p of listDirSorted(path.join(root, "400_Project"))) {
      if (!p.isDirectory() || p.isSymbolicLink() || p.name.startsWith(".")) continue;
      const st = lstatOrNull(path.join(root, "400_Project", p.name, "todo"));
      if (st && st.isDirectory() && !st.isSymbolicLink()) out.push({ rel: `400_Project/${p.name}/todo`, project: p.name });
    }
  }
  return out;
}

/** 掃新格式未完成的待辦：[{ rel, name, dirProject, meta, title, project }]；大檔、連結、硬連結跳過 */
function scanNewTodos(root, scope = "all", counters = {}) {
  const items = [];
  for (const d of newTodoDirs(root, scope)) {
    for (const e of listDirSorted(path.join(root, ...d.rel.split("/")))) {
      if (!e.isFile() || e.isSymbolicLink() || !TODO_NAME_RE.test(e.name)) continue;
      const rel = `${d.rel}/${e.name}`;
      const r = readSmallText(root, rel, LIMITS.todoFileBytes);
      if (r.skip === "large") counters.skippedLarge = (counters.skippedLarge || 0) + 1;
      if (r.text === undefined) continue;
      const { meta } = parseTodoFrontMatter(r.text);
      items.push({
        rel,
        name: e.name,
        dirProject: d.project,
        meta,
        title: meta.title || e.name.slice(16, -3),
        project: meta.project || d.project,
      });
    }
  }
  return items;
}

// ---------- 總表（跟 todo.py 的 build_index 逐字一樣）----------

function linkPath(p) {
  return p.replace(/%/g, "%25").replace(/ /g, "%20").replace(/\(/g, "%28").replace(/\)/g, "%29");
}

function indexLine(it) {
  const m = it.meta;
  const extra = [];
  if (m.assign) extra.push(`等：${m.assign}`);
  if (m.flow) extra.push(`流程：${m.flow}`);
  if (m.due) extra.push(`期限：${m.due}`);
  // 相對 100_Todo/ 的路徑
  const r = it.rel.startsWith("100_Todo/") ? it.rel.slice("100_Todo/".length) : `../${it.rel}`;
  let s = `- ${it.title}`;
  if (extra.length) s += `（${extra.join("｜")}）`;
  s += `（[${r}](${linkPath(r)})）`;
  return s;
}

function cmpStr(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

function statusRank(st) {
  const i = TODO_STATUSES.indexOf(st || "");
  return i === -1 ? TODO_STATUSES.length : i;
}

/** 產生總表內容（items 是 scanNewTodos 的結果） */
export function buildTodoIndex(items) {
  const groups = new Map();
  for (const it of items) {
    const g = it.project || "";
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g).push(it);
  }
  const order = (groups.has("") ? [""] : []).concat([...groups.keys()].filter((k) => k).sort(cmpStr));
  const out = [
    "# 待辦總表",
    "",
    "> 程式產生、不要手改，改待辦跟助理說。",
    "> 由 `000_Agent/scripts/todo/todo.py index` 產生；每件待辦是一個檔，放在 `100_Todo/` 第一層和 `400_Project/<專案>/todo/`。",
    "",
  ];
  if (!items.length) out.push("目前沒有未完成的待辦。");
  for (const g of order) {
    out.push(`## ${g || NON_PROJECT}`);
    out.push("");
    let cur = null;
    const list = [...groups.get(g)].sort((a, b) => statusRank(a.meta.status) - statusRank(b.meta.status) || cmpStr(a.name, b.name));
    for (const it of list) {
      const st = it.meta.status || "（沒有狀態）";
      if (st !== cur) {
        if (cur !== null) out.push("");
        out.push(`### ${st}`);
        out.push("");
        cur = st;
      }
      out.push(indexLine(it));
    }
    out.push("");
  }
  return out.join("\n").replace(/\n+$/, "") + "\n";
}

/** 重產 100_Todo/todo總表.md（路徑安全檢查照寫檔那套；不做個資比對，因為內容全是既有待辦的標題）。回 { path, count } */
function writeTodoIndex(rootN) {
  const items = scanNewTodos(rootN, "all");
  const text = buildTodoIndex(items);
  const segs = TODO_INDEX_REL.split("/");
  const rel = TODO_INDEX_REL;
  const full = path.join(rootN, ...segs);
  if (lstatOrNull(full)) {
    const { st, buf, original } = loadExistingText(rootN, segs, rel, "更新總表", { maxBytes: FILE_LIMITS.fileBytes });
    if (original !== text) {
      atomicReplace(rootN, full, rel, st, buf, text, `沒有更新總表：「${rel}」剛剛被別的程式改過。`);
    }
  } else {
    planParents(rootN, segs, false, rel, "更新總表");
    assertParentInside(rootN, full, rel, "更新總表");
    atomicCreate(full, text, `沒有更新總表：「${rel}」剛剛被別的程式建了。`, rel);
  }
  return { path: rel, count: items.length };
}

// ---------- list_todos ----------

const OPEN_TODO_RE = /^(\s*)- \[ \](?=\s|$)/;

/** 解析一份舊格式待辦檔：回所有沒打勾的 `- [ ]` 行（跳過 ``` 圍起來的程式區塊） */
export function parseOpenTodos(text) {
  const lines = text.split("\n");
  const out = [];
  let fence = null;
  let heading = "";
  lines.forEach((raw, i) => {
    // 第一行開頭的 BOM 看不見、也帶不回來，不算在那行內容裡
    const ln0 = i === 0 && raw.startsWith("﻿") ? raw.slice(1) : raw;
    const ln = ln0.endsWith("\r") ? ln0.slice(0, -1) : ln0;
    const f = ln.match(/^\s*(`{3,}|~{3,})/);
    if (f) {
      if (!fence) fence = f[1][0];
      else if (f[1][0] === fence) fence = null;
      return;
    }
    if (fence) return;
    const h = ln.match(/^#{1,6}\s+(.*)$/);
    if (h) {
      heading = h[1].trim();
      return;
    }
    if (OPEN_TODO_RE.test(ln)) {
      out.push({ line: i + 1, text: ln, heading, sub: /^\s+/.test(ln) });
    }
  });
  return out;
}

/** 舊格式待辦檔（過渡期） */
function oldTodoFiles(root, scope) {
  const files = [];
  if (scope === "all" || scope === "100_Todo") {
    for (const e of listDirSorted(path.join(root, "100_Todo"))) {
      if (e.isFile() && !e.isSymbolicLink() && isTodoSegs(["100_Todo", e.name])) files.push(`100_Todo/${e.name}`);
    }
  }
  if (scope === "all" || scope === "400_Project") {
    for (const p of listDirSorted(path.join(root, "400_Project"))) {
      if (!p.isDirectory() || p.isSymbolicLink() || p.name.startsWith(".")) continue;
      for (const e of listDirSorted(path.join(root, "400_Project", p.name))) {
        if (e.isFile() && !e.isSymbolicLink() && isTodoSegs(["400_Project", p.name, e.name])) {
          files.push(`400_Project/${p.name}/${e.name}`);
        }
      }
    }
  }
  return files;
}

export const TODO_SCOPES = ["all", "100_Todo", "400_Project"];

export function listTodos(rawDir, { scope } = {}) {
  const root = resolveAssistantDir(rawDir);
  const sc = TODO_SCOPES.includes(scope) ? scope : "all";
  const items = [];
  const counters = { skippedLarge: 0 };
  let truncated = false;
  // 1) 新格式：一件一個檔；總表的排序（非專案先、專案名排序、狀態、檔名）
  const fresh = scanNewTodos(root, sc, counters);
  const groupKey = (it) => (it.project ? `1${it.project}` : "0");
  fresh.sort((a, b) => cmpStr(groupKey(a), groupKey(b)) || statusRank(a.meta.status) - statusRank(b.meta.status) || cmpStr(a.name, b.name));
  for (const it of fresh) {
    if (items.length >= LIMITS.todoMaxItems) {
      truncated = true;
      break;
    }
    const m = it.meta;
    items.push({
      id: it.rel,
      format: "新格式",
      title: it.title,
      status: m.status || "",
      assign: m.assign || "",
      flow: m.flow || "",
      due: m.due || "",
      project: it.project || "",
      created: m.created || "",
      source: m.source || "",
      file: it.rel,
    });
  }
  // 2) 舊格式（過渡期）：還沒轉完的 `- [ ]` 行
  let oldCount = 0;
  if (!truncated) {
    for (const rel of oldTodoFiles(root, sc)) {
      const r = readSmallText(root, rel, LIMITS.todoFileBytes);
      if (r.skip === "large") counters.skippedLarge++;
      if (r.text === undefined) continue;
      for (const t of parseOpenTodos(r.text)) {
        if (items.length >= LIMITS.todoMaxItems) {
          truncated = true;
          break;
        }
        items.push({ id: `${rel}:${t.line}`, format: "舊格式", text: t.text, file: rel, heading: t.heading, sub: t.sub });
        oldCount++;
      }
      if (truncated) break;
    }
  }
  return {
    scope: sc,
    items,
    count: items.length,
    old_format_count: oldCount,
    truncated,
    skipped_large: counters.skippedLarge,
  };
}

// ---------- complete_todo ----------

function localToday() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** 新格式：檔頭 done 寫今天（只改那一行）→ 搬進同處 archive/（不覆蓋）→ 重產總表 */
function completeNewTodo(root, segs, expected) {
  const rel = segs.join("/");
  const rootN = fs.realpathSync.native(root);
  const { full, buf, original } = loadExistingText(rootN, segs, rel, "改", {
    maxBytes: LIMITS.todoFileBytes,
    notFound: `沒有改：找不到「${rel}」（可能已經做完搬進 archive/、或被改名），請重新 list_todos。`,
  });
  const { meta } = parseTodoFrontMatter(original);
  const title = meta.title || segs[segs.length - 1].slice(16, -3);
  if (expected !== title) {
    throw new UserFacingError(`沒有改：「${rel}」的標題跟 expected_text 不一樣（檔案可能被改過），請重新 list_todos 再做。目前標題是：${title.slice(0, 200)}`);
  }

  // 檔頭裡的 done: 那一行改成今天；沒有這行就加在檔頭收尾的 --- 前
  const bom = original.startsWith("﻿") ? "﻿" : "";
  const lines = original.slice(bom.length).split("\n");
  const strip = (s) => (s.endsWith("\r") ? s.slice(0, -1) : s);
  if (strip(lines[0]) !== "---") throw new UserFacingError(`沒有改：「${rel}」沒有檔頭（第一行不是 ---），請回 Claude Code 跑 todo.py check。`);
  let close = -1;
  for (let i = 1; i < lines.length; i++) {
    if (strip(lines[i]).startsWith("---")) {
      close = i;
      break;
    }
  }
  if (close === -1) throw new UserFacingError(`沒有改：「${rel}」的檔頭沒有收尾的 ---，請回 Claude Code 跑 todo.py check。`);
  const today = localToday();
  const eol = lines[0].endsWith("\r") ? "\r" : "";
  let doneIdx = -1;
  for (let i = 1; i < close; i++) {
    if (/^done\s*:/.test(strip(lines[i]))) doneIdx = i;
  }
  if (doneIdx === -1) lines.splice(close, 0, `done: ${today}${eol}`);
  else lines[doneIdx] = `done: ${today}${lines[doneIdx].endsWith("\r") ? "\r" : ""}`;
  const updated = bom + lines.join("\n");
  assertResultSize(updated, rel, "改");

  // 目的地：同處 archive/<同檔名>，已有就停
  const dir = segs.slice(0, -1);
  const destSegs = [...dir, "archive", segs[segs.length - 1]];
  const destRel = destSegs.join("/");
  const missing = planParents(rootN, destSegs, true, destRel, "搬");
  const destFull = path.join(rootN, ...destSegs);
  const existsMsg = `沒有改也沒有搬：「${destRel}」已經有同名檔，不覆蓋。請回 Claude Code 處理。`;
  if (!missing.length && lstatOrNull(destFull)) throw new UserFacingError(existsMsg);
  for (const d of missing) fs.mkdirSync(d, { mode: 0o755 }); // 只會是 archive/ 這一層
  assertParentInside(rootN, destFull, destRel, "搬");

  // 先在 archive 建好寫了 done 的新檔（link 方式，同名就失敗、不覆蓋），確認原檔沒被改過才拿掉原檔
  atomicCreate(destFull, updated, existsMsg, destRel);
  const cur = openAndRead(full, Math.max(buf.length, LIMITS.todoFileBytes));
  if (cur.skip || !cur.buf.equals(buf)) {
    try {
      fs.unlinkSync(destFull); // 只收掉自己剛建的那份
    } catch {}
    throw new UserFacingError(`沒有改：「${rel}」剛剛被別的程式改過，請重新 list_todos 再做。`);
  }
  fs.unlinkSync(full);

  let index;
  let indexError = "";
  try {
    index = writeTodoIndex(rootN);
  } catch (err) {
    indexError = err instanceof UserFacingError ? err.message : "總表寫不進去";
  }
  return { format: "新格式", path: rel, moved_to: destRel, done: today, title, index, index_error: indexError };
}

export function completeTodo(rawDir, { id, expected_text }) {
  const root = resolveAssistantDir(rawDir);
  const sid = String(id ?? "").trim();
  const expected = String(expected_text ?? "").replace(/\r$/, "");
  if (!expected.trim()) throw new UserFacingError("expected_text 是空的；請把 list_todos 回的 title（新格式）或 text（舊格式）原樣帶上。");
  const pii = findPii(expected);
  if (pii.length) {
    throw new UserFacingError(`沒有改：這行看起來有個資（${pii.join("、")}，程式照格式猜的），請回 Claude Code 處理。`);
  }

  // 新格式：id 是檔案的相對路徑（沒有「:行號」）
  if (!/:\d+$/.test(sid)) {
    const segs = normalizeRel(sid);
    if (!isNewTodoSegs(segs)) {
      throw new UserFacingError(
        `沒有改：「${segs.join("/")}」不是還沒做完的待辦檔。新格式只收 100_Todo/ 第一層和 400_Project/<專案>/todo/ 第一層、檔名日期時間開頭的 .md（list_todos 回的 id 照抄）。`
      );
    }
    return completeNewTodo(root, segs, expected);
  }

  // 舊格式（過渡期）：id 是「路徑:行號」，那一行的 - [ ] 改成 - [x]
  const cut = sid.lastIndexOf(":");
  const relPart = sid.slice(0, cut);
  const lineNo = Number(sid.slice(cut + 1));
  if (!Number.isInteger(lineNo) || lineNo < 1) throw new UserFacingError("id 的行號不對（list_todos 回的 id 照抄）。");
  const segs = normalizeRel(relPart);
  const rel = segs.join("/");
  if (!isTodoSegs(segs)) {
    throw new UserFacingError(`沒有改：「${rel}」不是待辦檔。舊格式只能勾 100_Todo/ 第一層的主題檔和 400_Project/<專案>/<專案>_待辦.md 裡的待辦。`);
  }

  // 跟 write_file／edit_file 同一條安全管線（開檔後 fstat 擋硬連結、UTF-8、沒有 \0、完整結果檢查）
  const rootN = fs.realpathSync.native(root);
  const { full, st, buf, original } = loadExistingText(rootN, segs, rel, "改", {
    maxBytes: LIMITS.todoFileBytes,
    notFound: `沒有改：找不到「${rel}」（檔案可能被搬走或改名），請重新 list_todos。`,
  });
  const lines = original.split("\n");
  if (lineNo > lines.length) throw new UserFacingError(`沒有改：「${rel}」沒有第 ${lineNo} 行（檔案可能被改過），請重新 list_todos。`);
  const bom = lineNo === 1 && lines[0].startsWith("﻿") ? "﻿" : ""; // 第一行的 BOM 不算內容、寫回時保留
  const raw = lines[lineNo - 1].slice(bom.length);
  const hasCR = raw.endsWith("\r");
  const cur = hasCR ? raw.slice(0, -1) : raw;
  if (cur !== expected) {
    throw new UserFacingError(
      `沒有改：「${rel}」第 ${lineNo} 行的內容跟 expected_text 不一樣（檔案可能被改過），請重新 list_todos 再勾。目前那行是：${cur.slice(0, 200)}`
    );
  }
  if (!parseOpenTodos(original).some((t) => t.line === lineNo)) {
    throw new UserFacingError(`沒有改：「${rel}」第 ${lineNo} 行不是沒打勾的待辦（- [ ]）。`);
  }
  const after = cur.replace(OPEN_TODO_RE, "$1- [x]");
  lines[lineNo - 1] = bom + after + (hasCR ? "\r" : "");
  const updated = lines.join("\n");
  // 防呆：只差那一個字元（空白 → x），行數不變
  if (updated.length !== original.length || updated.split("\n").length !== lines.length) {
    throw new UserFacingError("沒有改：內部檢查不過（改動超出一行），已停止。");
  }

  assertSafeText("", original, updated, "改");
  atomicReplace(rootN, full, rel, st, buf, updated, `沒有改：「${rel}」剛剛被別的程式改過，請重新 list_todos 再勾。`);
  return { format: "舊格式", path: rel, line: lineNo, before: cur, after };
}

/** 暫存檔名：固定短名（不隨原檔名變長，255 byte 的檔名也不會讓暫存檔名超過上限） */
function tmpNameIn(dir) {
  return path.join(dir, `.buddyos-mcp-${crypto.randomBytes(6).toString("hex")}.tmp`);
}

/**
 * 換名的目的地用磁碟上原本的檔名（2026-12-20，第一次在 windows-latest 跑 CI 發現）：NTFS（和 APFS）不分大小寫，
 * Claude 傳來的路徑大小寫跟磁碟上不一樣（例：PLAN.md vs Plan.md）時，換名蓋過去會把使用者的檔改成傳進來的大小寫。
 * 只換最後一段檔名、而且只有「不分大小寫、NFC/NFD 後一樣」時才換；查不到就照原路徑。
 */
function onDiskName(full) {
  try {
    const real = path.basename(fs.realpathSync.native(full));
    const norm = (x) => x.normalize("NFC").toLowerCase();
    if (real !== path.basename(full) && norm(real) === norm(path.basename(full))) return path.join(path.dirname(full), real);
  } catch {}
  return full;
}

/**
 * 原子寫入：同資料夾暫存檔（O_EXCL、O_NOFOLLOW，權限照原檔）→ fsync → rename。
 * rename 前再確認原檔沒被別人改（比原始 bytes，BOM 也算）、也沒被換成連結或多出硬連結；失敗只清自己剛建的暫存檔。
 */
function atomicReplace(root, full, rel, st, originalBuf, updated, changedMsg) {
  const dir = path.dirname(full);
  const tmp = tmpNameIn(dir);
  const C = fs.constants;
  let fd;
  try {
    fd = fs.openSync(tmp, C.O_WRONLY | C.O_CREAT | C.O_EXCL | (C.O_NOFOLLOW ?? 0), st.mode & 0o777);
    writeAll(fd, updated);
    fs.fsyncSync(fd);
    fs.closeSync(fd);
    fd = undefined;
    assertPlainFile(root, full, rel);
    const cur = openAndRead(full, Math.max(originalBuf.length, FILE_LIMITS.fileBytes));
    if (cur.skip === "hardlink") throw new UserFacingError(hardlinkMsg("寫", rel));
    if (cur.skip || !cur.buf.equals(originalBuf)) {
      throw new UserFacingError(changedMsg);
    }
    fs.renameSync(tmp, onDiskName(full));
  } catch (err) {
    if (fd !== undefined) {
      try {
        fs.closeSync(fd);
      } catch {}
    }
    try {
      if (lstatOrNull(tmp)) fs.unlinkSync(tmp); // 只清自己剛建的暫存檔
    } catch {}
    throw err;
  }
}

// ---------- delete_note----------

/** 把使用者帶的標題行整理成比對用：去頭尾空白、允許省略開頭的「## 」 */
function normHeading(s) {
  return String(s ?? "")
    .replace(/\r/g, "")
    .trim()
    .replace(/^##\s+/, "");
}

/**
 * 從 100_Todo/待整理.md 刪掉第 index 筆的整個區塊（標題行到下一個「## 第 N 筆」前或檔尾）。
 * 不重新編號、不動其他筆。expected_heading 要跟那筆的標題行一樣（可省略開頭「## 」）。
 */
export function deleteNote(rawDir, { index, expected_heading }) {
  const root = resolveAssistantDir(rawDir);
  const n = Number(index);
  if (!Number.isInteger(n) || n < 1) throw new UserFacingError("index 要是正整數（待整理.md 裡「## 第 N 筆」的 N）。");
  const expected = normHeading(expected_heading);
  if (!expected) {
    throw new UserFacingError(`expected_heading 是空的；請先用 read_note 讀 100_Todo/待整理.md，把那筆的標題行（例：## 第 3 筆｜2026-10-25 04:06（${TIMEZONE.label}））原樣帶上。`);
  }

  const rel = `${NOTE_DIR}/${NOTE_FILE}`;
  // 跟 write_file／edit_file 同一條安全管線（開檔後 fstat 擋硬連結、UTF-8、沒有 \0、完整結果檢查）
  const rootN = fs.realpathSync.native(root);
  const { full, st, buf, original } = loadExistingText(rootN, [NOTE_DIR, NOTE_FILE], rel, "刪", {
    maxBytes: LIMITS.todoFileBytes,
    notFound: `沒有刪：找不到「${rel}」。`,
  });
  const lines = original.split("\n");
  const strip = (x) => (x.endsWith("\r") ? x.slice(0, -1) : x);

  const heads = []; // [{i, num}]
  lines.forEach((raw, i) => {
    const m = strip(raw).match(NOTE_HEADING_RE);
    if (m) heads.push({ i, num: Number(m[1]) });
  });
  const hits = heads.filter((h) => h.num === n);
  if (!hits.length) {
    const have = heads.map((h) => h.num).join("、") || "（沒有任何一筆）";
    throw new UserFacingError(`沒有刪：${rel} 裡沒有第 ${n} 筆（目前有：${have}）。請重新 read_note 讀一次再確認是哪一筆。`);
  }
  if (hits.length > 1) {
    throw new UserFacingError(`沒有刪：${rel} 裡有 ${hits.length} 個「第 ${n} 筆」（筆號重複），分不出是哪一個，請回 Claude Code 處理。`);
  }
  const start = hits[0].i;
  const headLine = strip(lines[start]);
  if (normHeading(headLine) !== expected) {
    throw new UserFacingError(
      `沒有刪：第 ${n} 筆的標題行跟 expected_heading 不一樣（檔案可能被改過，或筆號弄錯），請重新 read_note 讀 ${rel} 再確認。目前那行是：${headLine.slice(0, 200)}`
    );
  }
  const next = heads.find((h) => h.i > start);
  const end = next ? next.i : lines.length; // 不含
  const block = lines.slice(start, end);
  let rest = [...lines.slice(0, start), ...lines.slice(end)];
  // 刪的是最後一筆：檔尾會留下前一筆後面的空行，收成剛好一個換行
  if (!next) {
    while (rest.length > 1 && strip(rest[rest.length - 1]) === "" && strip(rest[rest.length - 2]) === "") rest.pop();
    if (rest.length && strip(rest[rest.length - 1]) !== "") rest.push("");
  }
  const updated = rest.join("\n");

  // 防呆：其他筆的標題一筆都沒少、沒變；被刪的那筆不見了
  const headsAfter = (updated.match(NOTE_HEADING_RE_G) || []).map((x) => x);
  const headsBefore = heads.filter((h) => h.i !== start).map((h) => strip(lines[h.i]).match(NOTE_HEADING_RE)[0]);
  if (JSON.stringify(headsAfter) !== JSON.stringify(headsBefore)) {
    throw new UserFacingError("沒有刪：內部檢查不過（其他筆的標題會被動到），已停止。");
  }

  assertSafeText("", original, updated, "刪");
  atomicReplace(rootN, full, rel, st, buf, updated, `沒有刪：「${rel}」剛剛被別的程式改過，請重新 read_note 讀一次再刪。`);

  // 摘要：跳過「- 類型／- 來源」和空行的第一行
  const body = block.slice(1).map(strip).find((x) => x.trim() && !/^- (類型|來源)：/.test(x));
  const summary = oneLine(body ?? "", 60);
  return { path: rel, index: n, heading: headLine, summary, removedLines: end - start };
}

// ---------- write_journal ----------

function validDate(s) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const [y, m, d] = s.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
}

export function writeJournal(rawDir, { content, date }) {
  const root = resolveAssistantDir(rawDir);
  const text = String(content ?? "").trim();
  if (!text) throw new UserFacingError("content 是空的，沒有日記可以寫。");
  if (text.length > LIMITS.journalChars) throw new UserFacingError(`日記太長（上限 ${LIMITS.journalChars} 字）。`);
  const pii = findPii(text);
  if (pii.length) throw new UserFacingError(piiRejectMessage("寫", pii, "日記不寫客戶個資，提到客戶請用「一位客戶」這類說法再寫一次。"));
  // 跟 write_file／edit_file 同一條安全管線（\0、密鑰、開檔後 fstat、UTF-8、完整結果檢查、1 MB 上限）
  assertSafeText(text, undefined, undefined, "寫");
  const now = taipeiNow(); // "YYYY-MM-DD HH:MM"
  const day = date === undefined || date === null || String(date).trim() === "" ? now.slice(0, 10) : String(date).trim();
  if (!validDate(day)) throw new UserFacingError(`date 要是 YYYY-MM-DD（例：2026-10-21），目前是「${day}」。`);
  const month = day.slice(0, 7);

  // 1) 300_Journal 要已經存在（建助理時選了寫日記才有），而且是真的資料夾、不是連結
  const jdir = path.join(root, JOURNAL_DIR);
  const jst = lstatOrNull(jdir);
  if (!jst) {
    throw new UserFacingError(
      "沒有寫：助理資料夾裡沒有 300_Journal/（建助理時選了先不寫日記）。想開始寫，請到 Claude Code 跟助理說「開始寫日記」。"
    );
  }
  if (jst.isSymbolicLink() || !jst.isDirectory() || fs.realpathSync(jdir) !== jdir) {
    throw new UserFacingError("沒有寫：300_Journal 是連結或不是資料夾，基於安全拒寫。");
  }

  // 2) 月份資料夾：有就檢查，沒有只建這一層
  const mdir = path.join(jdir, month);
  const mst = lstatOrNull(mdir);
  if (mst) {
    if (mst.isSymbolicLink() || !mst.isDirectory()) throw new UserFacingError(`沒有寫：300_Journal/${month} 是連結或不是資料夾，基於安全拒寫。`);
  } else {
    fs.mkdirSync(mdir);
  }

  // 3) 當天的檔：連結就拒；有就附加「補記」，沒有就用 O_EXCL 新建
  const file = path.join(mdir, `${day}.md`);
  const rel = `${JOURNAL_DIR}/${month}/${day}.md`;
  const fst = lstatOrNull(file);
  const isNew = !fst;
  if (fst && (fst.isSymbolicLink() || !fst.isFile())) throw new UserFacingError(`沒有寫：${rel} 是連結或不是一般檔案，基於安全拒寫。`);
  appendChecked(
    file,
    rel,
    "寫",
    isNew,
    (existing) =>
      existing
        ? (existing.endsWith("\n") ? "" : "\n") + `\n## 補記（${now.slice(11)}）\n\n${text}\n`
        : `# ${day} 日記\n\n${text}\n`,
    text
  );
  return { path: rel, created: isNew };
}

// =====================================================================
// 整個助理資料夾的讀寫（write_file、edit_file、read_note）＋通行碼
// 擴充只當「手」（像 Claude Code 的 Read／Write／Edit）：位置不寫死，記什麼、放哪、格式照 buddyos-remember skill；
// 這裡只守硬性安全線：只在助理資料夾裡、不碰隱藏檔（含 .git）、不刪檔、擋個資和密鑰、只處理文字檔、大小上限、UTF-8、原子寫入。
// =====================================================================

export const TEXT_EXTS = [".md", ".markdown", ".txt", ".csv", ".tsv"];
export const WRITE_MODES = ["create", "append"];
export const FILE_LIMITS = {
  contentChars: 200000, // write_file 的 content、edit_file 的 new_text 一次最多幾個字
  oldTextChars: 50000, // edit_file 的 old_text 最多幾個字
  fileBytes: 1024 * 1024, // 寫完（或要改）的檔最大 1 MB
  maxSegs: 12, // 路徑最多幾層
  segBytes: 255, // 每一層名稱最多幾個 byte
};

// 檔名像放密鑰的設定檔（xxx.env、xxx.env.local、prod.env.md 這類）一律不碰
const SECRET_NAME_RE = /\.env(\.|$)/i;

/**
 * 整個助理資料夾都能用的相對路徑檢查：normalizeRel 那套（..、絕對路徑、隱藏檔、看不見的字元、變形的 . 和 /）
 * ＋層數、名稱長度、node_modules、密鑰檔名、只收文字檔副檔名。回 NFC 後的段落。
 */
export function normalizeFileRel(input, verb = "處理") {
  const segs = normalizeRel(String(input ?? "").normalize("NFC"));
  const rel = segs.join("/");
  if (segs.length > FILE_LIMITS.maxSegs) throw new UserFacingError(`不${verb}「${rel}」：路徑太深（最多 ${FILE_LIMITS.maxSegs} 層）。`);
  if (segs.some((s) => Buffer.byteLength(s, "utf8") > FILE_LIMITS.segBytes)) throw new UserFacingError(`不${verb}「${rel}」：有一層名稱太長。`);
  if (segs.some((s) => SKIP_DIR_NAMES.has(s.normalize("NFKC").toLowerCase()))) throw new UserFacingError(`不${verb}「${rel}」：不碰 node_modules。`);
  // 副檔名用實際落盤的名稱（NFC）判斷：「x．md」「x.ｍｄ」這類 NFKC 後才像 .md 的名稱，落盤時不是 .md，一律不收
  const actual = segs[segs.length - 1].toLowerCase();
  const folded = segs[segs.length - 1].normalize("NFKC").toLowerCase();
  if (SECRET_NAME_RE.test(actual) || SECRET_NAME_RE.test(folded)) {
    throw new UserFacingError(`不${verb}「${rel}」：檔名看起來是放密鑰的設定檔（.env 這類），基於安全不碰。`);
  }
  if (!TEXT_EXTS.includes(path.extname(actual))) {
    throw new UserFacingError(`不${verb}「${rel}」：只處理文字檔（${TEXT_EXTS.join("、")}）。`);
  }
  return segs;
}

/** 檔案內容要是 UTF-8 文字（沒有 \0、解得開） */
function decodeUtf8(buf, rel, verb) {
  if (buf.includes(0)) throw new UserFacingError(`不${verb}「${rel}」：看起來不是文字檔（有二進位內容）。`);
  try {
    // ignoreBOM：開頭的 BOM 留在字串裡，寫回去時原樣保留
    return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(buf);
  } catch {
    throw new UserFacingError(`不${verb}「${rel}」：不是 UTF-8 文字檔。`);
  }
}

// ---------- 密鑰檢查（寫入時；回類型名稱，不回原文） ----------

// 每條都是「固定開頭＋有界或單一字元類的重複」，不會回溯爆炸（見 smoke 的效能回歸測試）
const SECRET_RULES = [
  { label: "私鑰", re: /-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----/g },
  { label: "API 金鑰（sk-…）", re: /(?<![A-Za-z0-9])sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}/g },
  { label: "GitHub token", re: /(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})/g },
  { label: "AWS 金鑰", re: /(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])/g },
  { label: "Slack token", re: /(?<![A-Za-z0-9])xox[abprs]-[A-Za-z0-9-]{10,}/g },
  { label: "Google API 金鑰", re: /(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{35}/g },
];

export function findSecretMatches(text) {
  const s = String(text ?? "");
  const out = [];
  for (const r of SECRET_RULES) for (const value of allMatches(r.re, s)) out.push({ label: r.label, value });
  return out;
}

export function findSecrets(text) {
  return [...new Set(findSecretMatches(text).map((m) => m.label))];
}

/**
 * 寫進去的這段（piece）不能有個資、密鑰；有給 before／after 時，寫完的整份不能多出原本沒有的個資／密鑰「值」
 * （比對實際找到的值和次數，不是只比類型：檔裡原本有一支電話，也擋「接起來才變成另一支電話」）。
 */
export function assertSafeText(piece, before, after, verb) {
  if (String(piece).includes("\0") || (after !== undefined && String(after).includes("\0"))) {
    throw new UserFacingError(`沒有${verb}：內容有二進位字元（\\0），只收文字。`);
  }
  const grew = (finder) => {
    const out = new Set(finder(piece).map((m) => m.label));
    if (after !== undefined) {
      const count = new Map();
      for (const m of finder(before ?? "")) count.set(`${m.label}\0${m.value}`, (count.get(`${m.label}\0${m.value}`) || 0) + 1);
      for (const m of finder(after)) {
        const k = `${m.label}\0${m.value}`;
        const left = count.get(k) || 0;
        if (left > 0) count.set(k, left - 1);
        else out.add(m.label);
      }
    }
    return [...out];
  };
  const pii = grew(findPiiMatches);
  if (pii.length) throw new UserFacingError(piiRejectMessage(verb, pii, "請改成代稱再寫一次，例：「陳先生（電話見訂單系統）」。"));
  const sec = grew(findSecretMatches);
  if (sec.length) {
    throw new UserFacingError(`沒有${verb}：內容裡看起來有密鑰（${sec.join("、")}）。密鑰、token、密碼不寫進助理資料夾。`);
  }
}

// ---------- 通行碼 ----------

export const TOKEN_HINT = "先照 buddyos skill 用 read_rules 讀規則，拿到通行碼再寫";

/** 每次擴充啟動產生一組（24 個十六進位字元） */
export function newRulesToken() {
  return crypto.randomBytes(12).toString("hex");
}

/** 沒帶或不對就丟錯（不動檔） */
export function checkRulesToken(expected, given) {
  const g = String(given ?? "").trim();
  if (!g) throw new UserFacingError(`沒有改檔：沒帶通行碼（rules_token）。${TOKEN_HINT}。`);
  const a = Buffer.from(g, "utf8");
  const b = Buffer.from(String(expected), "utf8");
  if (a.length !== b.length || !crypto.timingSafeEqual(a, b)) {
    throw new UserFacingError(`沒有改檔：通行碼（rules_token）不對（擴充重開過的話通行碼會換）。${TOKEN_HINT}。`);
  }
}

// ---------- 寫檔用的路徑檢查 ----------

/**
 * 從助理資料夾一層一層往下看父資料夾：路上不能有連結、要是資料夾。
 * 回還不存在、需要建的資料夾（由淺到深）；allowCreate=false 時有缺就丟錯。
 */
function planParents(rootN, segs, allowCreate, rel, verb) {
  const missing = [];
  let cur = rootN;
  for (let i = 0; i < segs.length - 1; i++) {
    cur = path.join(cur, segs[i]);
    if (missing.length) {
      missing.push(cur);
      continue;
    }
    const shown = segs.slice(0, i + 1).join("/");
    const st = lstatOrNull(cur);
    if (!st) {
      if (!allowCreate) throw new UserFacingError(`沒有${verb}：找不到「${rel}」（${shown} 資料夾不存在）。`);
      missing.push(cur);
      continue;
    }
    if (st.isSymbolicLink()) throw new UserFacingError(`沒有${verb}：「${shown}」是連結，基於安全不寫（連結可能指到助理資料夾外面）。`);
    if (!st.isDirectory()) throw new UserFacingError(`沒有${verb}：「${shown}」不是資料夾。`);
  }
  return missing;
}

/** 已存在的父資料夾 realpath 後要還在助理資料夾裡，而且路上沒有隱藏資料夾（再擋一次） */
function assertParentInside(rootN, full, rel, verb) {
  const parent = path.dirname(full);
  let real;
  try {
    real = fs.realpathSync.native(parent);
  } catch {
    throw new UserFacingError(`沒有${verb}：「${rel}」的資料夾讀不到。`);
  }
  if (real !== rootN && !isInside(rootN, real)) throw new UserFacingError(`沒有${verb}：「${rel}」連到助理資料夾外面，基於安全不寫。`);
  if (real !== rootN && toPosixRel(rootN, real).split("/").some((s) => s.normalize("NFKC").startsWith("."))) {
    throw new UserFacingError(`沒有${verb}：「${rel}」在隱藏資料夾裡，基於安全不寫。`);
  }
}

/**
 * 原子建新檔：同資料夾暫存檔（固定短名、O_EXCL、O_NOFOLLOW）→ fsync → link 成正式檔名（已存在就失敗，不會蓋掉）→ 清掉自己的暫存檔。
 * 檔案系統不支援 link 時明確失敗（不再退回非原子的直接寫），請主人回 Claude Code 建。
 */
function atomicCreate(full, data, existsMsg, rel) {
  const C = fs.constants;
  const tmp = tmpNameIn(path.dirname(full));
  let fd;
  try {
    fd = fs.openSync(tmp, C.O_WRONLY | C.O_CREAT | C.O_EXCL | (C.O_NOFOLLOW ?? 0), 0o644);
    writeAll(fd, data);
    fs.fsyncSync(fd);
    fs.closeSync(fd);
    fd = undefined;
    try {
      fs.linkSync(tmp, full);
    } catch (e) {
      if (e.code === "EEXIST") throw new UserFacingError(existsMsg);
      if (["ENOTSUP", "EPERM", "EOPNOTSUPP", "ENOSYS", "EXDEV"].includes(e.code)) {
        throw new UserFacingError(
          `沒有寫：「${rel}」所在的磁碟不支援安全建檔（硬連結，代碼 ${e.code}）。為了不寫一半、不蓋掉同時出現的檔，這裡不建；請主人回 Claude Code 建這個檔。`
        );
      }
      throw e;
    }
  } finally {
    if (fd !== undefined) {
      try {
        fs.closeSync(fd);
      } catch {}
    }
    try {
      if (lstatOrNull(tmp)) fs.unlinkSync(tmp); // 只清自己剛建的暫存檔
    } catch {}
  }
}

/**
 * 讀要改（append／edit／勾待辦／刪一筆）的既有檔：路上沒連結、一般檔；開檔後 fstat 再檢查（nlink=1、大小上限、跟 lstat 看到的是同一個檔），
 * 從同一個 fd 讀、是 UTF-8 文字（沒有 \0）。回 { full, st, buf（原始 bytes，給並行檢查比對）, original }。
 */
function loadExistingText(rootN, segs, rel, verb, { maxBytes = FILE_LIMITS.fileBytes, notFound } = {}) {
  planParents(rootN, segs, false, rel, verb);
  const full = path.join(rootN, ...segs);
  const fst = lstatOrNull(full);
  if (!fst) throw new UserFacingError(notFound ?? `沒有${verb}：找不到「${rel}」。要建新檔請用 write_file 的 mode=create；不確定路徑可以先用 search_memory 找。`);
  if (fst.isSymbolicLink()) throw new UserFacingError(`沒有${verb}：「${rel}」是連結檔，基於安全不動它。`);
  assertParentInside(rootN, full, rel, verb);
  assertPlainFile(rootN, full, rel);
  const r = openAndRead(full, maxBytes);
  if (r.skip) throwSkip(r, verb, rel, maxBytes);
  if (r.st.ino !== fst.ino || r.st.dev !== fst.dev) throw new UserFacingError(`沒有${verb}：「${rel}」剛剛被換掉了，請重新 read_note 再試。`);
  const original = decodeUtf8(r.buf, rel, verb);
  return { full, st: r.st, buf: r.buf, original };
}

function assertResultSize(text, rel, verb) {
  const bytes = Buffer.byteLength(text, "utf8");
  if (bytes > FILE_LIMITS.fileBytes) {
    throw new UserFacingError(`沒有${verb}：寫完「${rel}」會太大（${Math.round(bytes / 1024)} KB，上限 ${FILE_LIMITS.fileBytes / 1024} KB）。`);
  }
}

// ---------- write_file ----------

/**
 * mode=create：建新檔（已存在就拒絕；中間資料夾沒有就在助理資料夾裡一層一層建）。
 * mode=append：接在既有檔的檔尾（檔不存在就拒絕）。不支援整檔覆寫、不刪檔。
 */
export function writeFile(rawDir, { path: relInput, content, mode }) {
  const root = resolveAssistantDir(rawDir);
  const rootN = fs.realpathSync.native(root);
  const verb = "寫";
  if (!WRITE_MODES.includes(mode)) throw new UserFacingError(`mode 要是 create（建新檔）或 append（接在檔尾），目前是「${mode}」。`);
  const segs = normalizeFileRel(relInput, verb);
  const rel = segs.join("/");
  assertWritableRel(rootN, segs, rel, verb);
  const body = String(content ?? "");
  if (!body.trim()) throw new UserFacingError("content 是空的，沒有東西可以寫。");
  if (body.length > FILE_LIMITS.contentChars) throw new UserFacingError(`content 太長（上限 ${FILE_LIMITS.contentChars} 字）。`);

  if (mode === "append") {
    const { full, st, buf, original } = loadExistingText(rootN, segs, rel, verb);
    const eol = original.includes("\r\n") ? "\r\n" : "\n";
    let piece = body.replace(/\r\n/g, "\n").replace(/\n/g, eol);
    if (!piece.endsWith(eol)) piece += eol;
    const sep = original && !original.endsWith("\n") ? eol : "";
    const updated = original + sep + piece;
    assertResultSize(updated, rel, verb);
    assertSafeText(body, original, updated, verb);
    atomicReplace(rootN, full, rel, st, buf, updated, `沒有寫：「${rel}」剛剛被別的程式改過，請重新 read_note 再寫。`);
    return { path: rel, mode, created: false, createdDirs: [], bytes: Buffer.byteLength(updated, "utf8") };
  }

  // create
  const missing = planParents(rootN, segs, true, rel, verb);
  const full = path.join(rootN, ...segs);
  const existsMsg = `沒有寫：已經有「${rel}」了，create 不覆寫。要接在檔尾用 mode=append，要改內容用 edit_file。`;
  if (!missing.length && lstatOrNull(full)) throw new UserFacingError(existsMsg);
  const data = body.endsWith("\n") ? body : body + "\n";
  assertResultSize(data, rel, verb);
  assertSafeText(data, undefined, undefined, verb);

  const made = [];
  try {
    for (const d of missing) {
      fs.mkdirSync(d, { mode: 0o755 }); // 一次只建一層；已存在（被別人搶先建）會丟錯
      made.push(d);
    }
    assertParentInside(rootN, full, rel, verb);
    atomicCreate(full, data, existsMsg, rel);
  } catch (err) {
    // 寫失敗：只收掉自己剛建、還是空的資料夾
    for (const d of made.reverse()) {
      try {
        fs.rmdirSync(d);
      } catch {}
    }
    throw err;
  }
  return { path: rel, mode, created: true, createdDirs: made.map((d) => toPosixRel(rootN, d)), bytes: Buffer.byteLength(data, "utf8") };
}

// ---------- 寫入擋整個 000_Agent/config/（0.9.55，#125 第 1 輪 P1）----------
// 寄出關卡讀這裡的檔決定放不放行（手寫白名單、組織內對話清單、寄出設定、README）：助理用通用工具改了，
// 就能把外部對話塞進清單、或把檔頭換掉讓關卡放行。權限範本那兩條擋的是 Claude 內建的 Edit／Write，擋不到擴充的工具，
// 所以擴充自己擋：write_file、edit_file 一律不碰這個資料夾（組織內對話清單只由產清單的工具 chat-org-list.js 自己寫）。
const PROTECTED_WRITE_DIRS = [["000_Agent", "config"]];

/** 路徑（含大小寫、全形變形、連結繞進去）落在受保護資料夾裡 → 拒絕 */
export function assertWritableRel(rootN, segs, rel, verb) {
  const folded = segs.map((s) => s.normalize("NFKC").toLowerCase());
  const msg = `不${verb}「${rel}」：000_Agent/config/ 是寄出關卡讀的設定（白名單、組織內對話清單、寄出設定），助理的工具不改；要改請主人自己改。`;
  for (const dir of PROTECTED_WRITE_DIRS) {
    const want = dir.map((s) => s.normalize("NFKC").toLowerCase());
    if (want.every((s, i) => folded[i] === s)) throw new UserFacingError(msg);
  }
  // 連結繞路：找最深一層已經存在的上層，實際位置在受保護資料夾裡（或就是它）也拒絕
  let cur = rootN;
  let real = rootN;
  for (const s of segs) {
    const next = path.join(cur, s);
    try {
      real = fs.realpathSync.native(next);
      cur = next;
    } catch {
      break;
    }
  }
  for (const dir of PROTECTED_WRITE_DIRS) {
    let guarded;
    try {
      guarded = fs.realpathSync.native(path.join(rootN, ...dir));
    } catch {
      continue;
    }
    const a = real.toLowerCase();
    const b = guarded.toLowerCase();
    if (a === b || a.startsWith(b + path.sep)) throw new UserFacingError(msg);
  }
}

// ---------- edit_file ----------

/** old_text 在檔裡要剛好出現一次，換成 new_text（空字串＝拿掉那段）。 */
export function editFile(rawDir, { path: relInput, old_text, new_text }) {
  const root = resolveAssistantDir(rawDir);
  const rootN = fs.realpathSync.native(root);
  const verb = "改";
  const segs = normalizeFileRel(relInput, verb);
  const rel = segs.join("/");
  assertWritableRel(rootN, segs, rel, verb);
  const oldT = String(old_text ?? "");
  const newT = String(new_text ?? "");
  if (!oldT) throw new UserFacingError("old_text 是空的；請先用 read_note 讀全文，帶要換掉的那一段原文。");
  if (oldT.length > FILE_LIMITS.oldTextChars) throw new UserFacingError(`old_text 太長（上限 ${FILE_LIMITS.oldTextChars} 字）。`);
  if (newT.length > FILE_LIMITS.contentChars) throw new UserFacingError(`new_text 太長（上限 ${FILE_LIMITS.contentChars} 字）。`);
  if (oldT === newT) throw new UserFacingError("old_text 跟 new_text 一樣，沒有要改的。");

  const { full, st, buf, original } = loadExistingText(rootN, segs, rel, verb);
  // 不准整檔清空或整份換掉（old_text 以外只剩空白＝等於整份檔案；改完只剩空白＝清空）
  const wholeMsg = `沒有改：這樣會把「${rel}」整個清空或整份換掉，edit_file 只改一段。整個檔要刪或要整份重寫，請主人回 Claude Code 處理。`;
  const count = original.split(oldT).length - 1;
  if (count === 1 && original.replace(oldT, () => "").replace(/^﻿/, "").trim() === "") throw new UserFacingError(wholeMsg);
  if (count === 0) {
    const crlfHint = original.includes("\r\n") && oldT.includes("\n") && !oldT.includes("\r\n") ? "（這個檔是 Windows 換行 \\r\\n，跨行的 old_text 要照原樣帶）" : "";
    throw new UserFacingError(`沒有改：「${rel}」裡找不到 old_text${crlfHint}。請重新 read_note 讀全文，照原文（含空白、換行）帶。`);
  }
  if (count > 1) {
    throw new UserFacingError(`沒有改：old_text 在「${rel}」裡出現 ${count} 次，分不出是哪一個。請多帶前後幾個字，讓它只出現一次。`);
  }
  const at = original.indexOf(oldT);
  const updated = original.slice(0, at) + newT + original.slice(at + oldT.length);
  if (updated.replace(/^﻿/, "").trim() === "") throw new UserFacingError(wholeMsg);
  assertResultSize(updated, rel, verb);
  assertSafeText(newT, original, updated, verb);
  atomicReplace(rootN, full, rel, st, buf, updated, `沒有改：「${rel}」剛剛被別的程式改過，請重新 read_note 再改。`);
  return { path: rel, removedChars: oldT.length, addedChars: newT.length, bytes: Buffer.byteLength(updated, "utf8") };
}

// =====================================================================
// Ask_God（要主人回答的問題）——list_questions、answer_question
// =====================================================================
//
// 規則照 buddyos plugin 範本 000_Agent/scripts/ask_god/FORMAT.md（ask.py 也照那份）：
//   位置：100_Todo/ask_god/ 第一層（沒答）、100_Todo/ask_god/archive/（答完）；總表 100_Todo/Ask_God.md（程式產生、唯讀，格式跟 ask.py index 逐字一樣）。
//   檔頭：title、from、asked、by、about、seen、answered、written_back、todo（不用 status 鍵）。
//   擴充只列和答；新增題目、把答案寫回 about 指的檔、建待辦要回 Claude Code（用 ask.py、buddyos-ask-god skill）。
// Ask_God.md 不算待辦主題檔：擴充這邊（上面 NOT_TOPIC_FILES）和 todo.py 的 NOT_TOPIC_FILES 都排除。

export const ASK_DIR_REL = "100_Todo/ask_god";
export const ASK_INDEX_REL = "100_Todo/Ask_God.md";
export const ASK_SOON_DAYS = 3; // 跟 ask.py 的 SOON_DAYS 一樣
const ASK_ANSWER_HEAD = "## 答案";
const ASK_TEXT_MAX = 4000; // list_questions 每題回的內文上限（字）

function askSeenList(v) {
  let s = String(v ?? "").trim();
  if (s.startsWith("[") && s.endsWith("]")) s = s.slice(1, -1);
  return s
    .split(",")
    .map((x) => x.trim().replace(/^["']|["']$/g, ""))
    .filter((x) => x);
}

function ymdToUtc(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s ?? "").trim());
  if (!m) return null;
  const t = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  const d = new Date(t);
  if (d.getUTCFullYear() !== Number(m[1]) || d.getUTCMonth() !== Number(m[2]) - 1 || d.getUTCDate() !== Number(m[3])) return null;
  return t;
}

const DAY_MS = 86400000;

function askAgeDays(it, today) {
  const t = ymdToUtc(it.meta.asked || it.name.slice(0, 10));
  return t === null ? 0 : Math.round((ymdToUtc(today) - t) / DAY_MS);
}

function askDaysLeft(it, today) {
  const b = String(it.meta.by ?? "").trim();
  if (!b) return null;
  const t = ymdToUtc(b);
  return t === null ? null : Math.round((t - ymdToUtc(today)) / DAY_MS);
}

function askSortCmp(today) {
  return (a, b) => {
    const da = askDaysLeft(a, today);
    const db = askDaysLeft(b, today);
    const ka = da === null ? 1 : 0;
    const kb = db === null ? 1 : 0;
    return ka - kb || (da ?? 0) - (db ?? 0) || cmpStr(a.name, b.name);
  };
}

function askAnswerText(body) {
  const m = /^## 答案[ \t]*$/m.exec(body);
  if (!m) return "";
  let seg = body.slice(m.index + m[0].length);
  const nxt = /^## /m.exec(seg);
  if (nxt) seg = seg.slice(0, nxt.index);
  return seg.trim();
}

/** 掃 100_Todo/ask_god/（sub="archive" 就掃 archive/）：[{ rel, name, meta, body, title }]；大檔、連結、硬連結跳過 */
function scanQuestions(root, sub = "") {
  const rel0 = sub ? `${ASK_DIR_REL}/${sub}` : ASK_DIR_REL;
  const items = [];
  for (const e of listDirSorted(path.join(root, ...rel0.split("/")))) {
    if (!e.isFile() || e.isSymbolicLink() || !TODO_NAME_RE.test(e.name)) continue;
    const rel = `${rel0}/${e.name}`;
    const r = readSmallText(root, rel, LIMITS.todoFileBytes);
    if (r.text === undefined) continue;
    const { meta, body } = parseTodoFrontMatter(r.text);
    items.push({ rel, name: e.name, meta, body, title: meta.title || e.name.slice(16, -3) });
  }
  return items;
}

function askItemLine(it, today) {
  const m = it.meta;
  const extra = [];
  if (m.from) extra.push(`誰問：${m.from}`);
  if (m.asked) extra.push(`問了：${m.asked}`);
  extra.push(`掛 ${askAgeDays(it, today)} 天`);
  const d = askDaysLeft(it, today);
  if (d !== null) extra.push(`最晚：${m.by}${d < 0 ? "（已過）" : d <= ASK_SOON_DAYS ? "（快到期）" : ""}`);
  const n = askSeenList(m.seen).length;
  if (n) extra.push(`又遇到 ${n} 次`);
  const r = `ask_god/${it.name}`;
  return `- ${it.title}（${extra.join("｜")}）（[${r}](${linkPath(r)})）`;
}

/** 產生 Ask_God.md 內容（跟 ask.py 的 build_index 逐字一樣） */
export function buildAskIndex(items, today) {
  const list = [...items].sort(askSortCmp(today));
  const out = [
    "# Ask_God",
    "",
    "> 唯讀，程式產生、不要手改；要回答跟助理說（「Ask_God」「回答問題」），或用助理擴充的 answer_question。",
    "> 由 `000_Agent/scripts/ask_god/ask.py index` 產生；一題一個檔，放在 `100_Todo/ask_god/`，答完搬 `100_Todo/ask_god/archive/`。",
    "",
  ];
  if (!list.length) out.push("目前沒有要你回答的問題。");
  else {
    const soon = list.filter((it) => {
      const d = askDaysLeft(it, today);
      return d !== null && d <= ASK_SOON_DAYS;
    }).length;
    let head = `共 ${list.length} 題沒答`;
    if (soon) head += `，其中 ${soon} 題 ${ASK_SOON_DAYS} 天內要答（或已過）`;
    out.push(head + "。", "");
    for (const it of list) out.push(askItemLine(it, today));
  }
  return out.join("\n").replace(/\n+$/, "") + "\n";
}

function writeAskIndex(rootN, today) {
  const text = buildAskIndex(scanQuestions(rootN), today);
  const segs = ASK_INDEX_REL.split("/");
  const rel = ASK_INDEX_REL;
  const full = path.join(rootN, ...segs);
  if (lstatOrNull(full)) {
    const { st, buf, original } = loadExistingText(rootN, segs, rel, "更新總表", { maxBytes: FILE_LIMITS.fileBytes });
    if (original !== text) atomicReplace(rootN, full, rel, st, buf, text, `沒有更新總表：「${rel}」剛剛被別的程式改過。`);
  } else {
    planParents(rootN, segs, false, rel, "更新總表");
    assertParentInside(rootN, full, rel, "更新總表");
    atomicCreate(full, text, `沒有更新總表：「${rel}」剛剛被別的程式建了。`, rel);
  }
  return { path: rel };
}

// ---------- list_questions ----------

/** full：回全文不截（Chat 助理發題、算題目指紋用；0.9.3 Codex 第 4 項：主人看到的要是整題）。MCP 工具 list_questions 照舊截到 ASK_TEXT_MAX。 */
export function listQuestions(rawDir, { full = false } = {}) {
  const root = resolveAssistantDir(rawDir);
  const today = localToday();
  const open = scanQuestions(root).sort(askSortCmp(today));
  const items = open.map((it) => {
    const m = it.meta;
    const d = askDaysLeft(it, today);
    const text = it.body.trim();
    return {
      id: it.rel,
      title: it.title,
      from: m.from || "",
      asked: m.asked || "",
      by: m.by || "",
      about: m.about || "",
      seen: askSeenList(m.seen),
      age_days: askAgeDays(it, today),
      days_left: d,
      soon: d !== null && d <= ASK_SOON_DAYS,
      text: !full && text.length > ASK_TEXT_MAX ? text.slice(0, ASK_TEXT_MAX) + "…（後略，全文用 read_note 讀）" : text,
    };
  });
  const unwritten = scanQuestions(root, "archive").filter((it) => String(it.meta.written_back ?? "").trim() === "no").length;
  return { items, count: items.length, soon_count: items.filter((x) => x.soon).length, unwritten_count: unwritten };
}

// ---------- answer_question ----------

/** 已經在 archive/ 的同名檔 → 回之前的答案（不重寫） */
function askAlready(root, name) {
  const rel = `${ASK_DIR_REL}/archive/${name}`;
  const r = readSmallText(root, rel, LIMITS.todoFileBytes);
  if (r.text === undefined) return null;
  const { meta, body } = parseTodoFrontMatter(r.text);
  return { already: true, path: rel, title: meta.title || name.slice(16, -3), answered: meta.answered || "", answer: askAnswerText(body) };
}

export function answerQuestion(rawDir, { id, expected_title, answer }) {
  const root = resolveAssistantDir(rawDir);
  const rootN = fs.realpathSync.native(root);
  const expected = String(expected_title ?? "").trim();
  const text = String(answer ?? "").replace(/\r\n?/g, "\n").trim();
  if (!expected) throw new UserFacingError("expected_title 是空的；請把 list_questions 回的 title 原樣帶上。");
  if (!text) throw new UserFacingError("answer 是空的；請寫主人的答案（不要了就寫「不用了」）。");
  const segs = normalizeRel(id);
  const name = segs[segs.length - 1];
  const isOpen = segs.length === 3 && segs[0] === "100_Todo" && segs[1] === "ask_god" && TODO_NAME_RE.test(name);
  const isDone = segs.length === 4 && segs[0] === "100_Todo" && segs[1] === "ask_god" && segs[2] === "archive" && TODO_NAME_RE.test(name);
  if (!isOpen && !isDone) {
    throw new UserFacingError(`沒有答：「${segs.join("/")}」不是 Ask_God 的題目檔（只收 100_Todo/ask_god/ 第一層、檔名日期時間開頭的 .md；list_questions 回的 id 照抄）。`);
  }
  const rel = segs.join("/");
  if (isDone || !lstatOrNull(path.join(rootN, ...segs))) {
    const prev = askAlready(rootN, name);
    if (prev) return prev;
    throw new UserFacingError(`沒有答：找不到「${rel}」（可能被改名或搬走），請重新 list_questions。`);
  }
  const { full, buf, original } = loadExistingText(rootN, segs, rel, "答", {
    maxBytes: LIMITS.todoFileBytes,
    notFound: `沒有答：找不到「${rel}」，請重新 list_questions。`,
  });
  const { meta } = parseTodoFrontMatter(original);
  const title = meta.title || name.slice(16, -3);
  if (expected !== title) {
    throw new UserFacingError(`沒有答：「${rel}」的標題跟 expected_title 不一樣（檔案可能被改過），請重新 list_questions 再答。目前標題是：${title.slice(0, 200)}`);
  }

  // 檔頭：answered 寫今天；about 有值 → written_back: no（之後回 Claude Code 寫回再改 yes）
  const bom = original.startsWith("﻿") ? "﻿" : "";
  const lines = original.slice(bom.length).split("\n");
  const strip = (x) => (x.endsWith("\r") ? x.slice(0, -1) : x);
  const eol = lines[0].endsWith("\r") ? "\r" : "";
  if (strip(lines[0]) !== "---") throw new UserFacingError(`沒有答：「${rel}」沒有檔頭（第一行不是 ---），請回 Claude Code 跑 ask.py check。`);
  let close = -1;
  for (let i = 1; i < lines.length; i++) {
    if (strip(lines[i]).startsWith("---")) {
      close = i;
      break;
    }
  }
  if (close === -1) throw new UserFacingError(`沒有答：「${rel}」的檔頭沒有收尾的 ---，請回 Claude Code 跑 ask.py check。`);
  const today = localToday();
  const setKey = (key, value) => {
    for (let i = 1; i < close; i++) {
      if (new RegExp(`^${key}\\s*:`).test(strip(lines[i]))) {
        lines[i] = `${key}: ${value}${eol}`;
        return;
      }
    }
    lines.splice(close, 0, `${key}: ${value}${eol}`);
    close++;
  };
  setKey("answered", today);
  const about = String(meta.about ?? "").trim();
  if (about) setKey("written_back", "no");
  let updated = bom + lines.join("\n");
  const nl = eol ? "\r\n" : "\n";
  updated = updated.replace(/(\r?\n)+$/, "") + `${nl}${nl}${ASK_ANSWER_HEAD}${nl}${nl}${text.replace(/\n/g, nl)}${nl}`;
  assertResultSize(updated, rel, "答");
  assertSafeText(text, original, updated, "答");

  // 搬進 archive/（同名不覆蓋）：先建 archive 那份，確認原檔沒被改過才拿掉原檔
  const destSegs = [...segs.slice(0, -1), "archive", name];
  const destRel = destSegs.join("/");
  const missing = planParents(rootN, destSegs, true, destRel, "搬");
  const destFull = path.join(rootN, ...destSegs);
  const existsMsg = `沒有答也沒有搬：「${destRel}」已經有同名檔，不覆蓋。請回 Claude Code 處理。`;
  if (!missing.length && lstatOrNull(destFull)) throw new UserFacingError(existsMsg);
  for (const d of missing) fs.mkdirSync(d, { mode: 0o755 }); // 只會是 archive/ 這一層
  assertParentInside(rootN, destFull, destRel, "搬");
  atomicCreate(destFull, updated, existsMsg, destRel);
  const cur = openAndRead(full, Math.max(buf.length, LIMITS.todoFileBytes));
  if (cur.skip || !cur.buf.equals(buf)) {
    try {
      fs.unlinkSync(destFull); // 只收掉自己剛建的那份
    } catch {}
    throw new UserFacingError(`沒有答：「${rel}」剛剛被別的程式改過，請重新 list_questions 再答。`);
  }
  fs.unlinkSync(full);

  let index;
  let indexError = "";
  try {
    index = writeAskIndex(rootN, today);
  } catch (err) {
    indexError = err instanceof UserFacingError ? err.message : "總表寫不進去";
  }
  return { already: false, path: rel, moved_to: destRel, answered: today, title, about, index, index_error: indexError };
}
