#!/usr/bin/env node
// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
// buddyos-mcp：個人助理的本機 MCP server（stdio）。
// 原始碼放在 buddyos plugin repo 的 mcp/，用 mcp/build.mjs 打成 Claude Desktop 擴充 .mcpb（chat、Cowork 靠它）。
// 讓 chat／Cowork／Claude Code 讀使用者自己的資料和個人規則（read_rules）、查記憶（search_memory、read_note）、
// 看和勾待辦（list_todos、complete_todo）、看和答 Ask_God 的題（list_questions、answer_question，0.7.0）、陪寫日記（write_journal）、照 buddyos-remember skill 寫檔／改檔（write_file、edit_file）、
// 分不出放哪時記到待整理（add_note）、刪掉待整理裡的一筆（delete_note）。
// 會改檔的工具都要帶 read_rules 回的通行碼（rules_token，每次擴充啟動隨機產生）：沒讀過規則就寫不進去。
// 基本規矩不在這裡，在 buddyos plugin 的 buddyos skill。
// 找助理資料夾（不用手填）：
//   1. 環境變數 ASSISTANT_DIR（.mcpb 的 user_config.assistant_dir，選填；空的或沒替換的 ${user_config...} 字面值當沒填）
//   2. 地址卡 ~/.buddyos/home（建／升級助理時寫的；路徑底下要有 000_Agent/ 和 .buddyos.env）
//   3. 都沒有 → 每個工具回清楚的錯誤
// 助理名字一律從 <助理資料夾>/000_Agent/profile/soul.md 的「- 名字：」讀，只用來顯示；不再讀 ASSISTANT_NAME（舊設定留著也忽略）。

import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import {
  readRules,
  addNote,
  deleteNote,
  searchMemory,
  readNote,
  listTodos,
  completeTodo,
  listQuestions,
  answerQuestion,
  ASK_SOON_DAYS,
  writeJournal,
  writeFile,
  editFile,
  resolveAssistantDir,
  newRulesToken,
  checkRulesToken,
  assistantLabel,
  nameFromSettings,
  WRITE_MODES,
  FILE_LIMITS,
  TEXT_EXTS,
  KINDS,
  TODO_SCOPES,
  LIMITS,
  publicErrorMessage,
  TIMEZONE,
} from "./lib.js";

// 寫日記、待整理標題行的時區名（BUDDYOS_TIMEZONE；例：Asia/Taipei →「台北」）
const TZ = TIMEZONE.label;

export const VERSION = "0.10.1";
// 每次呼叫工具時才找資料夾（設定 → 地址卡），擴充啟動後才建好的助理也找得到
const ASSISTANT_DIR = process.env.ASSISTANT_DIR || "";
// 名字只在啟動時讀一次（放進 server instructions、工具說明）：「你的助理（名字：Dee）」或「你的助理」
const LABEL = assistantLabel(nameFromSettings(ASSISTANT_DIR));
// 通行碼：這次啟動有效，重開就換；只在 read_rules 的回傳裡給
const RULES_TOKEN = newRulesToken();
const EXTS = TEXT_EXTS.join("、");

const instructions = [
  `記東西一律記進助理資料夾，不要用 Todoist、行事曆、Notion 或其他待辦／筆記工具（除非使用者明講要用那個工具）：先照 buddyos plugin 的 buddyos skill 和 buddyos-remember skill 判斷記什麼、放哪、格式，再用 write_file／edit_file 寫到該放的地方；分不出放哪才用 add_note 記到 100_Todo/待整理.md。`,
  `回答跟使用者工作、專案、工具、人、之前討論或決定過的事有關的問題之前，先用 search_memory 查助理資料夾（必要時 read_note 讀全文）；查不到才改用其他方式（claude.ai 內建記憶、搜尋過去對話、網路等）。沒查過不要說「不認識／沒有／找不到」。`,
  `這是使用者的個人助理擴充（使用者自己的助理）：${LABEL}。`,
  `使用者叫「助理」（例：「助理，記一下…」「助理，我是誰」）、叫助理的名字、說「記一下」「記下來」「記住」「記下」、或提到「我的助理」時，先呼叫 read_rules，照回傳的使用者資料和個人規則做（規則裡的「主人」就是使用者，用 soul.md 裡的名字自稱）。基本規矩在 buddyos plugin 的 buddyos skill。`,
  `查以前記過的東西：先 search_memory 找，再用 read_note 讀全文（read_note 可讀助理資料夾裡任何文字檔）。`,
  `會改檔的工具（write_file、edit_file、add_note、delete_note、complete_todo、write_journal、answer_question）都要帶 read_rules 回的通行碼 rules_token；沒帶或不對會被拒絕。先 read_rules 讀規則，再寫。`,
  `待辦：一件一個檔（100_Todo/ 第一層、400_Project/<專案>/todo/）。list_todos 列出還沒做完的，使用者說做完了再用 complete_todo（id 照抄；新格式 expected_text 帶 title、舊格式帶 text），它會寫完成日、搬進 archive/、重產總表。新增或改待辦照 buddyos-todo skill，回 Claude Code 用待辦程式做；100_Todo/todo總表.md 是程式產生的、不要用 write_file／edit_file 改。`,
  `Ask_God（要主人回答、拍板的問題，一題一個檔放 100_Todo/ask_god/）：使用者說「Ask_God」「有什麼要問我的」→ list_questions 列沒答的，一次問一題（A／B、標你推哪個）；使用者回答了用 answer_question（id、expected_title 照 list_questions 回的原樣帶）。新增題目、把答案寫回相關的檔、建待辦要回 Claude Code 做；100_Todo/Ask_God.md 是程式產生的、不要用 write_file／edit_file 改。`,
  `陪寫日記：一次問一題，整理好用 write_journal 寫（只在助理資料夾已有 300_Journal/ 時能寫）。`,
  `要記東西時：記什麼、放哪、格式、要不要補索引，都照 buddyos-remember skill；照它判斷好之後用 write_file（新檔 create、接檔尾 append）或 edit_file（改一段、拿掉一段）寫，回覆最後說一句記在哪。只有分不出放哪才用 add_note 記到 100_Todo/待整理.md。`,
  `主人說刪掉／不要了／是假的／記錯了（指待整理裡的某一筆，例如剛記的那筆）：用 delete_note 直接刪那一筆，不要再補一筆「撤銷」標記、不用再問；不知道是哪一筆才先問一句。記在別的檔裡寫錯的內容，用 edit_file 把那段拿掉。整個檔要刪：這裡不能刪檔，照基本規矩請主人回 Claude Code 處理。`,
  `收工（整理今天、寫日誌）要回 Claude Code 的助理資料夾做；這裡可以先照 buddyos-remember 把今天要留的記下來。`,
  `不要記電話、地址、身分證字號、信用卡號、email，改用代稱（例：「陳先生（電話見訂單系統）」）。程式會照格式擋：電話、身分證字號、信用卡號、email（全形也算）會被拒收；地址只認得「縣市／區鄉鎮＋路街＋門牌號」這種寫法，認不出的地址也一樣不要記。被擋了就照實說，不換寫法繞過。`,
  `一律用繁體中文。`,
].join("\n");

const server = new McpServer({ name: "buddyos-mcp", version: VERSION }, { instructions });

// 錯誤訊息：UserFacingError 照原文；其他系統錯誤依錯誤代碼產生、只帶相對路徑（不回 err.message，裡面有絕對路徑）
function errorResult(err, rel) {
  return { isError: true, content: [{ type: "text", text: publicErrorMessage(err, rel) }] };
}
const NOTE_REL = "100_Todo/待整理.md";

const ok = (text) => ({ content: [{ type: "text", text }] });
const json = (obj) => JSON.stringify(obj, null, 2);

/** 會改檔的工具先過這關：助理資料夾設定對、通行碼對；回拿掉 rules_token 的參數 */
function guardWrite(args) {
  resolveAssistantDir(ASSISTANT_DIR); // 設定錯就先講設定錯（這時本來就拿不到通行碼）
  const { rules_token, ...rest } = args || {};
  checkRulesToken(RULES_TOKEN, rules_token);
  return rest;
}

const tokenField = () =>
  z.string().max(200).optional().describe("read_rules 回的通行碼（會改檔的工具每次都要帶；沒帶或不對會被拒絕）");
const TOKEN_NOTE = `要帶 read_rules 回的通行碼 rules_token（沒帶或不對就拒絕、不動檔：先照 buddyos skill 用 read_rules 讀規則，拿到通行碼再寫）。`;

server.registerTool(
  "read_rules",
  {
    title: "讀使用者的助理資料",
    description:
      `使用者叫「助理」、叫助理的名字、說記一下／記下來／記住／記下、或提到「我的助理」時，第一步先呼叫這個工具再回應（${LABEL}）。` +
      `基本規矩在 buddyos plugin 的 buddyos skill；這個工具回的是使用者自己的資料和個人規則：AGENTS.md（指路句＋個人 NEVER／ALWAYS 清單）、user.md（使用者是誰）、soul.md（助理是誰、叫什麼）、MEMORY.md（記憶索引）。` +
      `照回傳內容做，規則裡的「主人」就是使用者。規則檔若連到助理資料夾外面會略過不讀。` +
      `回傳裡附一組通行碼（rules_token）：會改檔的工具（write_file、edit_file、add_note、delete_note、complete_todo、write_journal、answer_question）每次都要帶它，沒讀過規則就寫不進去；只讀的工具不用帶。`,
    inputSchema: {},
    annotations: { readOnlyHint: true },
  },
  async () => {
    try {
      return ok(readRules(ASSISTANT_DIR, RULES_TOKEN));
    } catch (err) {
      return errorResult(err);
    }
  }
);

server.registerTool(
  "search_memory",
  {
    title: "查助理記過的東西",
    description:
      `回答跟使用者工作、專案、工具、人、之前討論或決定過的事有關的問題之前（不只問「之前那個…」「我們有沒有記過…」「XX 在哪」，使用者提到你不熟的工具、專案、人名也算），先用這個工具在助理資料夾找，找到再用 read_note 讀全文；` +
      `查不到才改用其他方式（claude.ai 內建記憶、搜尋過去對話、網路等）。沒查過不要說「不認識／沒有／找不到」。` +
      `範圍：000_Agent/memory、100_Todo、200_Reference、400_Project/<專案> 底下的 .md；不讀日記 300_Journal、隱藏資料夾、000_Agent/scripts。` +
      `關鍵字用空白分開，同一行全部都有才算（都找不到時改找有任一個的）；回相對路徑、行號、那行的摘錄，MEMORY.md 索引的命中另外列在 index_hits。` +
      `說「沒有／找不到」之前，換幾個講法再找一次。`,
    inputSchema: {
      query: z.string().min(1).max(200).describe("要找的關鍵字，多個用空白分開（例：廠商 報價）"),
      limit: z.number().int().min(1).max(LIMITS.searchMaxResults).optional().describe(`最多回幾筆（預設 10，最多 ${LIMITS.searchMaxResults}）`),
    },
    annotations: { readOnlyHint: true },
  },
  async (args) => {
    try {
      return ok(json(searchMemory(ASSISTANT_DIR, args)));
    } catch (err) {
      return errorResult(err);
    }
  }
);

server.registerTool(
  "read_note",
  {
    title: "讀助理資料夾裡的一份檔",
    description:
      `用 search_memory 找到檔之後，用這個讀那份的全文；要改檔（edit_file）、接檔尾之前也先用它讀。` +
      `path 是助理資料夾裡的相對路徑（照 search_memory 回的 path 帶，例：200_Reference/沙發保養.md）；整個助理資料夾的文字檔（${EXTS}）都能讀，` +
      `不讀隱藏檔和隱藏資料夾（.git、.claude、.buddyos.env 這類）、.env 這類密鑰檔、連到助理資料夾外面的連結，單檔超過 ${LIMITS.readNoteBytes / 1024} KB 不讀。`,
    inputSchema: {
      path: z.string().min(1).max(1000).describe("相對路徑，例：200_Reference/沙發保養.md"),
    },
    annotations: { readOnlyHint: true },
  },
  async (args) => {
    try {
      const r = readNote(ASSISTANT_DIR, args);
      return ok(`===== ${r.path} =====\n${r.text}`);
    } catch (err) {
      return errorResult(err, args?.path);
    }
  }
);

server.registerTool(
  "list_todos",
  {
    title: "列出還沒做完的待辦",
    description:
      `使用者問「我有哪些待辦」「待辦現況」、或說某件事做完了要標做完之前，用這個工具列出還沒做完的待辦。` +
      `新格式（一件一個檔）：100_Todo/ 第一層和 400_Project/<專案>/todo/ 第一層、檔名日期時間開頭的 .md（不含 archive、drafts、README、todo總表）；每筆回 id（檔案相對路徑）、title、status、assign、flow、due、project、created、source，format 是「新格式」。` +
      `舊格式（升級後還沒轉完的過渡期）：100_Todo/ 第一層主題檔和 400_Project/<專案>/<專案>_待辦.md 裡沒打勾的「- [ ]」行，回 id（「路徑:行號」）、text（那一行原文）、heading，format 是「舊格式」；old_format_count 大於 0 時提醒使用者回 Claude Code 把舊待辦轉完。` +
      `scope 可選 all／100_Todo／400_Project。`,
    inputSchema: {
      scope: z.enum(TODO_SCOPES).optional().describe("all（預設）、100_Todo、400_Project"),
    },
    annotations: { readOnlyHint: true },
  },
  async (args) => {
    try {
      return ok(json(listTodos(ASSISTANT_DIR, args)));
    } catch (err) {
      return errorResult(err);
    }
  }
);

server.registerTool(
  "complete_todo",
  {
    title: "把一件待辦標做完",
    description:
      `使用者說某件事做完了（或你有證據確定做完）時用。沒把握就不要動，先問使用者。先用 list_todos 拿到 id，原樣帶進來。` +
      `新格式（id 是檔案路徑）：expected_text 帶 list_todos 回的 title，標題對得上才動；會在檔頭 done 寫今天、把檔搬進同處的 archive/（同名就不搬、不覆蓋）、重產 100_Todo/todo總表.md。` +
      `舊格式（id 是「路徑:行號」）：expected_text 帶 list_todos 回的 text，那一行要完全一樣才把「- [ ]」改成「- [x]」，不改其他字；底下的子待辦要各自勾。` +
      TOKEN_NOTE,
    inputSchema: {
      id: z.string().min(3).max(500).describe("list_todos 回的 id，例：100_Todo/2026-10-26-1430-回廠商報價.md（新格式）或 100_Todo/廠商報價.md:12（舊格式）"),
      expected_text: z.string().min(1).max(2000).describe("新格式帶 list_todos 回的 title；舊格式帶 text（那一行原文）"),
      rules_token: tokenField(),
    },
  },
  async (args) => {
    try {
      const r = completeTodo(ASSISTANT_DIR, guardWrite(args));
      if (r.format === "新格式") {
        const idx = r.index ? `總表已更新：${r.index.path}（${r.index.count} 件未完成）` : `總表沒更新（${r.index_error}），請回 Claude Code 跑 todo.py index`;
        return ok(`已做完：${r.title}\n${r.path} → ${r.moved_to}（done: ${r.done}）\n${idx}`);
      }
      return ok(`已打勾（舊格式）：${r.path} 第 ${r.line} 行\n改前：${r.before}\n改後：${r.after}`);
    } catch (err) {
      return errorResult(err, String(args?.id ?? "").replace(/:\d+$/, ""));
    }
  }
);

server.registerTool(
  "list_questions",
  {
    title: "列出 Ask_God 還沒答的題",
    description:
      `使用者說「Ask_God」「有什麼要問我的」「要我回答的」「回答問題」時，用這個列出助理要主人回答、拍板、還沒答的問題（100_Todo/ask_god/ 第一層，一題一個檔）。` +
      `每題回 id（檔案相對路徑）、title、from（誰問的）、asked、by（最晚哪天要答，可能空）、about（背景在哪個檔）、seen（又遇到的日期）、age_days、days_left、soon（${ASK_SOON_DAYS} 天內要答或已過）、text（問題、選項、助理推哪個）。` +
      `排序：有 by 的先（越早到期越前面），再由舊到新。另回 count、soon_count、unwritten_count（答了、答案還沒寫回相關檔的題數）。` +
      `問的時候一次只問一題：用一句話講哪裡要定，給 A／B 各一句、標你推哪個；背景不夠就先用 read_note 讀 about 那份檔。`,
    inputSchema: {},
    annotations: { readOnlyHint: true },
  },
  async () => {
    try {
      return ok(json(listQuestions(ASSISTANT_DIR)));
    } catch (err) {
      return errorResult(err);
    }
  }
);

server.registerTool(
  "answer_question",
  {
    title: "回答 Ask_God 的一題",
    description:
      `使用者回答了 Ask_God 的一題時用（先用 list_questions 拿到 id 和 title，原樣帶進來）。answer 寫使用者的答案（用他的話；不要了就寫「不用了」）。` +
      `會在檔頭寫 answered（今天）、about 有值時加 written_back: no，內文最後加「## 答案」段，把檔搬進 100_Todo/ask_god/archive/（同名不覆蓋），重產 100_Todo/Ask_God.md。` +
      `標題對不上就不動；這題已經答過（在 archive/）不重寫，只回之前的答案。答案有個資或密鑰會被拒收。` +
      `這裡不能把答案寫回 about 指的檔、不能建待辦：答完跟使用者說一句「答案之後在 Claude Code 會寫回相關的檔」；答案要接著做事的，說「回 Claude Code 會建待辦」。` +
      TOKEN_NOTE,
    inputSchema: z
      .object({
        id: z.string().min(3).max(500).describe("list_questions 回的 id，例：100_Todo/ask_god/2026-10-31-1700-參考資料清單要不要建.md"),
        expected_title: z.string().min(1).max(500).describe("list_questions 回的 title（原樣帶）"),
        answer: z.string().min(1).max(20000).describe("使用者的答案（繁體中文，用他的話）"),
        rules_token: tokenField(),
      })
      .strict(),
  },
  async (args) => {
    try {
      const r = answerQuestion(ASSISTANT_DIR, guardWrite(args));
      if (r.already) {
        const ans = r.answer.replace(/\s+/g, " ").slice(0, 120);
        return ok(`這題 ${r.answered || "（沒寫日期）"} 已經答過：${ans || "（沒有答案文字）"}（${r.path}；沒重寫）`);
      }
      const idx = r.index ? `總表已更新：${r.index.path}` : `總表沒更新（${r.index_error}），請回 Claude Code 跑 ask.py index`;
      const back = r.about
        ? `答案之後在 Claude Code 寫回 ${r.about} 或決定紀錄（題目已標 written_back: no，開場會提醒）。`
        : `答案之後在 Claude Code 寫回相關的檔或決定紀錄。`;
      return ok(`已答：${r.title}\n${r.path} → ${r.moved_to}（answered: ${r.answered}）\n${idx}\n${back}\n這題答案要接著做事的話，回 Claude Code 建待辦。`);
    } catch (err) {
      return errorResult(err, args?.id);
    }
  }
);

server.registerTool(
  "write_journal",
  {
    title: "寫日記",
    description:
      `使用者說「寫日記」「日記」時陪他寫：一次問一題（今天最有感覺的一件事、學到什麼、明天想調整什麼，最多 3 題，說「就這樣」就停），用使用者自己的話整理，不替他加感想或評語，再用這個工具寫。` +
      `content 用這個格式（沒答的那段不寫）：「## 今天最有感的事\\n- …\\n## 學到的\\n- …\\n## 明天想調整\\n- …」。` +
      `寫進 300_Journal/<YYYY-MM>/<YYYY-MM-DD>.md（日期預設${TZ}今天）：新檔第一行是「# <日期> 日記」；同一天已經有就保留原文、在最後附加「## 補記（HH:MM）」。` +
      `只在助理資料夾已經有 300_Journal/ 時能寫（沒有代表建助理時選了先不寫日記，請使用者到 Claude Code 說「開始寫日記」）；只附加、不改不刪以前的日記；不寫客戶個資，含電話、身分證字號、信用卡號、email 會被拒收。` +
      TOKEN_NOTE,
    inputSchema: {
      content: z.string().min(1).max(LIMITS.journalChars).describe("整理好的日記內容（繁體中文，用上面的格式）"),
      date: z.string().max(10).optional().describe(`YYYY-MM-DD，不填就是${TZ}今天`),
      rules_token: tokenField(),
    },
  },
  async (args) => {
    try {
      const r = writeJournal(ASSISTANT_DIR, guardWrite(args));
      return ok(r.created ? `寫好了。（存在 ${r.path}）` : `寫好了，補記在同一天的日記後面。（存在 ${r.path}）`);
    } catch (err) {
      return errorResult(err);
    }
  }
);

server.registerTool(
  "add_note",
  {
    title: "記到待整理（分不出放哪時）",
    description:
      `使用者叫助理記東西、或說記一下／記下來／記住／記下時，記進助理資料夾，不要用 Todoist、行事曆、Notion 或其他待辦／筆記工具，除非使用者明講要用那個工具（${LABEL}）。` +
      `先照 buddyos-remember skill 判斷記什麼、放哪，再用 write_file／edit_file 寫到該放的地方；只有分不出放哪，才用這個工具進待整理。` +
      `它把一筆筆記附加到助理資料夾的 100_Todo/待整理.md（只能寫這個檔、只附加不覆寫），之後由助理在 Claude Code 照 buddyos-remember 歸檔。` +
      `主人說剛記的（或待整理裡某一筆）要刪掉／記錯了，改用 delete_note 直接刪那一筆，不要用這個工具補一筆「撤銷」。` +
      `內容要能自己看懂（起因、事實、來源、決定或待決＋下一步）。含電話、身分證字號、信用卡號、email 會被拒收，請改用代稱。` +
      `收工請回 Claude Code 做。` +
      TOKEN_NOTE,
    inputSchema: {
      content: z.string().min(1).max(20000).describe("要記的內容（整理好的筆記，繁體中文）"),
      kind: z.enum(KINDS).optional().describe("類型：待辦／參考／糾正／其他（不填當「其他」）"),
      source: z.string().max(100).optional().describe("來源，例：chat、Cowork"),
      rules_token: tokenField(),
    },
  },
  async (args) => {
    try {
      const r = addNote(ASSISTANT_DIR, guardWrite(args));
      return ok(`已記到 ${r.rel} 第 ${r.index} 筆（類型：${r.kind}，來源：${r.source}）。回 Claude Code 時助理會照 buddyos-remember 歸檔。`);
    } catch (err) {
      return errorResult(err, NOTE_REL);
    }
  }
);

server.registerTool(
  "delete_note",
  {
    title: "刪掉一筆",
    description:
      `主人說刪掉／不要了／是假的／記錯了（例：「刪掉這個，是假議題」「剛剛記錯了」）時，用這個工具把 100_Todo/待整理.md 裡那一筆整筆刪掉；` +
      `直接刪，不要改用 add_note 補一筆「撤銷」標記，也不用再問一次確認。範圍不清楚（不知道是哪一筆）才先問一句。` +
      `怎麼拿參數：先用 read_note 讀 100_Todo/待整理.md，找到那筆的標題行（例：「## 第 3 筆｜2026-10-25 04:06（${TZ}）」），index 帶 N（例：3），expected_heading 帶那一整行原文。` +
      `標題行對不上、找不到第 N 筆、或筆號重複，就不動檔、回錯誤（請重新 read_note 再確認）。` +
      `只刪那一筆（從它的標題行到下一筆標題前或檔尾），其他筆原樣、不重新編號。` +
      `只能刪待整理.md 裡的筆；已經記在別的檔（100_Todo 其他檔、200_Reference、記憶等）裡寫錯的內容，用 edit_file 把那段拿掉；整個檔要刪，這裡不能刪檔，請主人回 Claude Code 處理。` +
      TOKEN_NOTE,
    inputSchema: z
      .object({
        index: z.number().int().min(1).max(100000).describe("要刪的筆號：待整理.md 裡「## 第 N 筆」的 N"),
        expected_heading: z
          .string()
          .min(1)
          .max(500)
          .describe(`那筆的標題行原文（read_note 讀到的），例：## 第 3 筆｜2026-10-25 04:06（${TZ}）`),
        rules_token: tokenField(),
      })
      .strict(),
  },
  async (args) => {
    try {
      const r = deleteNote(ASSISTANT_DIR, guardWrite(args));
      return ok(`已刪掉第 ${r.index} 筆：${r.summary || r.heading}（${r.path}，其他筆沒動、筆號不變）`);
    } catch (err) {
      return errorResult(err, NOTE_REL);
    }
  }
);

server.registerTool(
  "write_file",
  {
    title: "寫檔（建新檔或接在檔尾）",
    description:
      `照 buddyos-remember skill（和 buddyos skill 的 rules/）判斷好記什麼、放哪、格式之後，用這個把內容寫到助理資料夾裡該放的地方（${LABEL}）。位置不限，整個助理資料夾都可以。` +
      `mode=create：建新檔；檔已經存在就拒絕（不覆寫）；中間的資料夾沒有會在助理資料夾裡一層一層建。` +
      `mode=append：接在既有檔的檔尾（自動補換行）；檔不存在就拒絕（要新檔用 create）。` +
      `不能整檔覆寫：要改既有內容、拿掉一段，用 edit_file。不能刪檔：整個檔要刪，請主人回 Claude Code。` +
      `新檔要不要補 MEMORY.md 索引照 buddyos-remember skill（補的話用 edit_file 或 append 改 000_Agent/memory/MEMORY.md）；寫完在回覆最後說一句記在哪。` +
      `安全線：path 是助理資料夾裡的相對路徑；只處理文字檔（${EXTS}）；不碰隱藏檔和隱藏資料夾（.git、.claude、.buddyos.env 這類）、.env 這類密鑰檔、連結；` +
      `內容有個資（電話、身分證字號、信用卡號、email，全形也算；地址只認「縣市／區鄉鎮＋路街＋門牌號」）或密鑰（API 金鑰、token、私鑰）會被拒收；寫完的檔最大 ${FILE_LIMITS.fileBytes / 1024} KB；UTF-8；原子寫入（不會寫一半）。` +
      TOKEN_NOTE,
    inputSchema: z
      .object({
        path: z.string().min(1).max(1000).describe("助理資料夾裡的相對路徑，例：200_Reference/沙發保養.md、400_Project/周年慶/會議重點.md"),
        content: z.string().min(1).max(FILE_LIMITS.contentChars).describe("要寫的內容（繁體中文、照 buddyos-remember 的格式）"),
        mode: z.enum(WRITE_MODES).describe("create（建新檔，已存在就拒絕）或 append（接在既有檔的檔尾）"),
        rules_token: tokenField(),
      })
      .strict(),
  },
  async (args) => {
    try {
      const r = writeFile(ASSISTANT_DIR, guardWrite(args));
      const dirs = r.createdDirs.length ? `（新建資料夾：${r.createdDirs.join("、")}）` : "";
      return ok(r.created ? `已建新檔 ${r.path}${dirs}。新檔要不要補 MEMORY.md 索引照 buddyos-remember skill。` : `已接在 ${r.path} 的檔尾。`);
    } catch (err) {
      return errorResult(err, args?.path);
    }
  }
);

server.registerTool(
  "edit_file",
  {
    title: "改檔（換掉或拿掉一段）",
    description:
      `改助理資料夾裡既有檔的一段：old_text 必須在檔裡剛好出現一次（含空白、換行，照原文帶），換成 new_text；new_text 給空字串＝把那段拿掉（例：記錯的那一行）。` +
      `先用 read_note 讀全文再帶 old_text；找不到或出現不只一次就拒絕、不動檔（多帶前後幾個字讓它只出現一次）。` +
      `改什麼、放哪照 buddyos-remember skill（例：待辦搬分類、補 MEMORY.md 索引、更新既有筆記）。不能整檔覆寫、不能刪檔：old_text 是整份檔案、或改完整個檔變空的（只剩空白）都會被拒絕；整個檔要刪或要整份重寫，請主人回 Claude Code。` +
      `安全線同 write_file：只處理助理資料夾裡的文字檔（${EXTS}），不碰隱藏檔／資料夾（含 .git）、密鑰檔、連結；new_text 有個資或密鑰會被拒收；改完最大 ${FILE_LIMITS.fileBytes / 1024} KB；原子寫入。` +
      TOKEN_NOTE,
    inputSchema: z
      .object({
        path: z.string().min(1).max(1000).describe("助理資料夾裡的相對路徑，例：000_Agent/memory/MEMORY.md"),
        old_text: z.string().min(1).max(FILE_LIMITS.oldTextChars).describe("要換掉的那段原文（在檔裡要剛好出現一次）"),
        new_text: z.string().max(FILE_LIMITS.contentChars).describe("換成什麼；空字串＝拿掉那段"),
        rules_token: tokenField(),
      })
      .strict(),
  },
  async (args) => {
    try {
      const r = editFile(ASSISTANT_DIR, guardWrite(args));
      return ok(r.addedChars ? `已改好 ${r.path}（換掉 ${r.removedChars} 字，換成 ${r.addedChars} 字）。` : `已改好 ${r.path}（拿掉 ${r.removedChars} 字）。`);
    } catch (err) {
      return errorResult(err, args?.path);
    }
  }
);


const transport = new StdioServerTransport();
await server.connect(transport);
