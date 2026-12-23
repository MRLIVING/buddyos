// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
import type { EngineInterface, Register, RenderElement, RenderSurface } from 'claude-code'

import {
  ASKGOD_BUTTON,
  ASKGOD_CHECK_MS,
  ASKGOD_COMMAND,
  ASKGOD_COMMAND_DESC,
  ASKGOD_COPY,
  ASKGOD_EMPTY,
  ASKGOD_NONE,
  ASKGOD_OTHER,
  ASKGOD_OTHER_ENTER,
  ASKGOD_OTHER_PLACEHOLDER,
  ASKGOD_PANE,
  ASKGOD_PANE_TITLE,
  ASKGOD_RECOMMEND,
  ASKGOD_RESELECT,
  ASKGOD_SELECT_LABEL,
  ASKGOD_SEND,
  ASKGOD_SENT_MARK,
  answerLines,
  answersText,
  copyFailText,
  askGodDir,
  askGodText,
  choiceButtons,
  effectivePick,
  isScheduledText,
  notPickedText,
  nothingToSendText,
  openFileHint,
  otherText,
  parseQuestion,
  prunePicks,
  pruneSent,
  pruneTexts,
  questionNames,
  selectOptions,
  sendAllLabel,
  sentOther,
  sentOtherText,
  sentPick,
  sentText,
  titleFromName,
} from './askgod'
import type { AskGodItem } from './askgod'
import {
  BUSY_TEXT,
  THRESHOLDS,
  URGENT_AT,
  decide,
  fitLabel,
  handoffPath,
  offerText,
  rowColumns,
  stampOf,
  writePrompt,
} from './handoff'
import type { HandoffJob, HandoffOffer } from './handoff'
import { cardPath, expandHome, joinPath, parentDir } from './home'
import {
  JOURNAL_CHECK_MS,
  JOURNAL_PROMPT,
  JOURNAL_TEXT,
  dayOf,
  isEvening,
  journalPath,
  wantsJournal,
} from './journal'

// buddyos 的三個輸入框上方提示（Claude Code／Claude 桌面 App 的 Code 分頁才有；claude.ai、Cowork、Codex 不跑這段）：
// 1. 對話快滿了：context 用到 40%／70% 時出現一行提示＋「交接」按鈕（純函式在 handoff.ts）
// 2. 日記提醒：在助理資料夾開的對話、主人選了寫日記、18:00 以後、今天的日記還沒寫 → 「今天還沒寫日記」＋「寫日記」（純函式在 journal.ts）
// 3. Ask_God：找得到家（同交接的找法）、100_Todo/ask_god/ 第一層有沒答的題 → 「Ask_God 有 N 題等你回答」＋「開啟」（純函式在 askgod.ts）；
//    按「開啟」在右側開 Ask_God 面板：一題一塊（標題、問題、選項全文、推薦和理由），選項下面一個單選選單（預設選在推薦、沒推薦的題是「還沒選」；選了不送出）、
//    「送出這題」（送出「Ask_God：<標題> 選 <字母>」）和「複製」；面板最上面和最下面各一顆「全部送出（已選 N 題）」把已選的題合成一則、一題一行送出。
//    舊版 Claude 沒有單選選單時，選單那格改成一排選項按鈕（「● A（推薦）」「○ B」「○ 還沒選」），按了一樣只記下來，其餘相同。
//    送出成功的題鎖住：選單和按鈕收起來，改顯示「已送出：<字母>，處理中」＋「重選」，不算進 N、不會再送；題目被收走就整塊消失。
//    選單最後一個是「其他（自己寫）」：選了才在下面出現文字輸入框，有打字才算已選，送出「Ask_God：<標題> 答 <文字>」（換行換成空白）；
//    沒打字就按「送出這題」「複製」→ 提醒先打字；這版 Claude 沒有文字輸入框就不放「其他」這個選項。
//    不分時段、每 5 分鐘和每一輪結束重讀；排程自己跑的對話（第一則訊息開頭 <scheduled-task）不顯示。
//    也可以打 /askgod 開同一個面板（有沒有題目都開，開之前先重讀；排程對話照上一條，面板顯示「目前沒有題目」）。
// 排列：日記 → Ask_God → 交接（交接最貼近輸入框）。
// 狀態放在這個模組的變數裡（一個對話一份）：測試包打包時 plugin 會改名，$.state 要寫死 plugin 名字，所以不用。
// $ 只傳給這個檔裡宣告的函式（舊版 CLI 不准把 $ 傳進別檔 import 的函式，整個模組會載不起來）。
// 任何一步讀不到（Windows 路徑不同、沒有權限、不是助理資料夾）→ 不顯示，不報錯。

const TOAST_MS = 8_000
const ERROR_TOAST_MS = 15_000
const MAX_UP = 64

function errorText(err: unknown): string {
  if (err instanceof Error) return err.message
  return String(err)
}

/** plugin 設定 assistant_dir（選填）；register 時填進來 */
let configured = ''

// ───────── 找家（助理資料夾） ─────────

async function kindOf($: EngineInterface, path: string): Promise<string | undefined> {
  const stat = await $.fs.stat(path).catch(() => undefined)
  return stat?.kind
}

/** 家＝底下同時有 000_Agent/ 和身分牌 .buddyos.env */
async function isHome($: EngineInterface, dir: string | undefined): Promise<boolean> {
  if (dir === undefined || dir === '') return false
  try {
    return (await kindOf($, joinPath(dir, '000_Agent'))) === 'dir'
      && (await kindOf($, joinPath(dir, '.buddyos.env'))) === 'file'
  } catch {
    return false
  }
}

async function userHome($: EngineInterface): Promise<string | undefined> {
  const home = await $.env.get('HOME').catch(() => undefined)
  if (home !== undefined && home !== '') return home
  const profile = await $.env.get('USERPROFILE').catch(() => undefined)
  return profile !== undefined && profile !== '' ? profile : undefined
}

/**
 * ① 從 cwd 往上找（開在哪個助理資料夾就用哪個，找到就不看設定和地址卡）
 * ② 不在任何助理資料夾裡才看設定 assistant_dir ③ 地址卡 ~/.buddyos/home；都沒有回 undefined。
 * 的順序，跟 hooks/lib/find-home.sh、skills/buddyos/rules/find-home.md 一致（舊版是 設定 → 地址卡 → 往上找）。
 */
async function findHome($: EngineInterface, cwd: string): Promise<string | undefined> {
  let dir: string | undefined = cwd
  for (let i = 0; dir !== undefined && i < MAX_UP; i += 1) {
    if (await isHome($, dir)) return dir
    dir = parentDir(dir)
  }
  const home = await userHome($)
  const fromConfig = expandHome(configured, home)
  if (await isHome($, fromConfig)) return fromConfig
  if (home !== undefined) {
    const card = await $.fs.read(joinPath(home, '.buddyos', 'home')).then(cardPath).catch(() => undefined)
    if (await isHome($, card)) return card
  }

  return undefined
}

// ───────── 1. 對話快滿了（交接） ─────────

let offer: HandoffOffer | null = null
let fired: number[] = []
let job: HandoffJob = { step: 'idle' }

function setOffer($: EngineInterface, next: HandoffOffer | null): void {
  offer = next
  $.ui.invalidate('ui.render')
}

function setJob($: EngineInterface, next: HandoffJob): void {
  job = next
  $.ui.invalidate('ui.render')
}

function fail($: EngineInterface, step: string, reason: string, path: string): void {
  $.ui.toast(`交接失敗（${step}）：${reason}。交接檔：${path}`, { timeoutMs: ERROR_TOAST_MS })
  setJob($, { step: 'idle' })
}

/** 按下「交接」：請模型寫摘要存檔、再開新對話 */
async function startHandoff($: EngineInterface): Promise<void> {
  if (job.step !== 'idle') {
    $.ui.toast('交接已經在跑了；卡住的話先按「取消交接」', { timeoutMs: TOAST_MS })
    return
  }
  setOffer($, null)

  let path = ''
  try {
    const cwd = await $.session.cwd()
    const now = await $.clock.now()
    path = handoffPath(stampOf(new Date(now)), cwd, await findHome($, cwd))
    const marker = `handoff-${now.toString(36)}`
    setJob($, { step: 'writing', path, marker, startedAt: now })
    $.clock.after(0, () => {
      void (async () => {
        try {
          const result = await $.prompt.submit({ text: writePrompt(path, marker), asUser: true })
          if (result.drop !== undefined) fail($, '送出寫摘要的指示', `被擋下：${result.drop}`, path)
        } catch (err) {
          fail($, '送出寫摘要的指示', errorText(err), path)
        }
      })()
    })
    $.ui.toast(`交接開始：請 Claude 寫摘要到 ${path}`, { timeoutMs: TOAST_MS })
  } catch (err) {
    fail($, '準備交接', errorText(err), path || '（還沒決定）')
  }
}

/** 寫摘要那一輪結束後：確認交接檔存在且不是空的 → toast → 回到 idle */
async function finishHandoff($: EngineInterface, path: string): Promise<void> {
  const stat = await $.fs.stat(path).catch(() => undefined)
  const problem = stat === undefined
    ? '找不到交接檔'
    : stat.kind !== 'file' ? '交接檔路徑不是一般檔案' : stat.size === 0 ? '交接檔是空的' : undefined
  if (problem !== undefined) {
    fail($, '確認交接檔', problem, path)
    return
  }
  $.ui.toast(`交接檔已存好：${path}`, { timeoutMs: TOAST_MS })
  setJob($, { step: 'idle' })
  setOffer($, null)
}

function applyPercent($: EngineInterface, percent: number | undefined): void {
  if (percent === undefined) return
  const result = decide(percent, fired)
  fired = result.fired
  if (result.offer !== undefined) {
    setOffer($, result.offer)
    return
  }
  if (offer === null) return
  // 掉回第一個門檻以下（compact 之後）：提示收起
  if (percent < (THRESHOLDS[0] ?? 0)) {
    setOffer($, null)
    return
  }
  if (offer.percent !== percent) setOffer($, { ...offer, percent })
}

// ───────── 2. 日記提醒 ─────────

let journalDue = false
/** 按過「寫日記」或關掉的那一天（YYYY-MM-DD）；同一天這個對話不再出現 */
let journalDismissed: string | undefined

/** 四個條件都成立才 true：對話資料夾是家、user.md 要日記、18:00 以後、今天的日記檔還沒有 */
async function journalWanted($: EngineInterface): Promise<boolean> {
  const now = new Date(await $.clock.now())
  if (journalDismissed === dayOf(now)) return false
  if (!isEvening(now)) return false
  const cwd = await $.session.cwd()
  if (!(await isHome($, cwd))) return false
  const userMd = await $.fs.read(joinPath(cwd, '000_Agent', 'profile', 'user.md'))
  if (!wantsJournal(userMd)) return false

  return !(await $.fs.exists(journalPath(cwd, now)))
}

async function refreshJournal($: EngineInterface): Promise<void> {
  let due = false
  try {
    due = await journalWanted($)
  } catch {
    due = false
  }
  if (due !== journalDue) {
    journalDue = due
    $.ui.invalidate('ui.render')
  }
}

async function hideJournal($: EngineInterface): Promise<void> {
  journalDismissed = dayOf(new Date(await $.clock.now()))
  journalDue = false
  $.ui.invalidate('ui.render')
}

async function writeJournal($: EngineInterface): Promise<void> {
  await hideJournal($)
  $.clock.after(0, () => {
    void $.prompt.submit({ text: JOURNAL_PROMPT, asUser: true }).catch(err => {
      $.ui.toast(`送出「${JOURNAL_PROMPT}」失敗：${errorText(err)}`, { timeoutMs: ERROR_TOAST_MS })
    })
  })
}

// ───────── 3. Ask_God ─────────

/** 第一層沒答的題（解析好的）；數量＝輸入框上方那行的 N */
let askGodItems: AskGodItem[] = []
/** 上一次的內容（比對有沒有變，沒變不重畫） */
let askGodSeen = '[]'
/**
 * 面板上主人「明確選的」：題目檔名 → 字母，或 ASKGOD_NONE（手動改回「還沒選」）。
 * 沒動過的題不在裡面，照推薦算（effectivePick）。重讀題目時，已經不在的題（或字母不在選項裡）就丟掉
 */
let askGodPicks: Record<string, string> = {}
/**
 * 已送出的題：題目檔名 → 送出的字母，或 '+' 接自己寫的文字。送出成功才記（被擋下、失敗不記）；按「重選」拿掉；
 * 重讀題目時已經不在的題（助理收走了）一起丟掉。在裡面的題鎖住：不算已選、不會再送
 */
let askGodSent: Record<string, string> = {}
/**
 * 「其他」輸入框裡打的字：題目檔名 → 原樣的字。每打一個字就記（onInput），重畫時當輸入框的 value 帶回去，
 * 所以打到一半被重畫也不會清掉。改選別的選項不丟（選回「其他」字還在）；題目被收走才丟
 */
let askGodTexts: Record<string, string> = {}
/** 這場對話是排程自己跑的（第一則訊息開頭 <scheduled-task）→ 不顯示 Ask_God */
let scheduled = false
/** 這場對話已經看過第一則（主迴圈）訊息了沒 */
let sawFirstTurn = false

/** 讀第一層每一題；單題讀不到 → 只留標題（檔名），面板叫人開檔看 */
async function readAskGod($: EngineInterface): Promise<AskGodItem[]> {
  if (scheduled) return []
  const home = await findHome($, await $.session.cwd())
  if (home === undefined) return []
  const dir = askGodDir(home)
  const entries = await $.fs.list(dir).catch(() => [])
  const items: AskGodItem[] = []
  for (const name of questionNames(entries)) {
    const path = joinPath(dir, name)
    try {
      items.push({ ...parseQuestion(await $.fs.read(path), name), name, path })
    } catch {
      items.push({ title: titleFromName(name) || name, question: '', options: [], recommend: undefined, reason: '', name, path })
    }
  }

  return items
}

function setAskGodItems($: EngineInterface, items: AskGodItem[]): void {
  const seen = JSON.stringify(items)
  if (seen === askGodSeen) return
  askGodItems = items
  askGodSeen = seen
  askGodPicks = prunePicks(askGodPicks, items)
  askGodSent = pruneSent(askGodSent, items)
  askGodTexts = pruneTexts(askGodTexts, items)
  $.ui.invalidate('ui.render')
}

async function refreshAskGod($: EngineInterface): Promise<void> {
  let items: AskGodItem[] = []
  try {
    items = await readAskGod($)
  } catch {
    items = []
  }
  setAskGodItems($, items)
}

/** 按「開啟」或打 /askgod：先重讀，再在右側開面板；開不出來 toast 說原因。回一句結果（給 /askgod 當輸出） */
async function openAskGod($: EngineInterface): Promise<string> {
  await refreshAskGod($)
  try {
    const opened = await $.ui.open({ id: ASKGOD_PANE, title: ASKGOD_PANE_TITLE })
    if (!opened.isPlaced) {
      const text = `Ask_God 面板還沒顯示：${opened.reason}`
      $.ui.toast(text, { timeoutMs: TOAST_MS })
      return text
    }
    return askGodItems.length > 0 ? `已打開 Ask_God 面板（${askGodItems.length} 題）` : `已打開 Ask_God 面板（${ASKGOD_EMPTY}）`
  } catch (err) {
    const text = `開 Ask_God 面板失敗：${errorText(err)}`
    $.ui.toast(text, { timeoutMs: ERROR_TOAST_MS })
    return text
  }
}

/** 在選單選了一個（或改回「還沒選」）：只記下來、重畫，不送出。「還沒選」也記（不然下次重畫又跳回推薦） */
function pickAskGod($: EngineInterface, name: string, value: string): void {
  askGodPicks = prunePicks({ ...askGodPicks, [name]: value }, askGodItems)
  $.ui.invalidate('ui.render')
}

/**
 * 在「其他」的輸入框打字（每個字都會叫到）或按 Enter：只把字記下來，不送出（送出一律靠按鈕）。
 * 不是每個字都重畫：只有「有字 ↔ 沒字」變了才重畫（「全部送出（已選 N 題）」的 N 會變）。
 * 這樣打字途中面板幾乎不重畫；就算別的原因重畫（5 分鐘重讀、別題選了東西），輸入框的 value 帶的就是剛記下的字，不會被清掉。
 */
function typeAskGod($: EngineInterface, name: string, value: string): void {
  if (!askGodItems.some(item => item.name === name)) return
  const had = otherText(askGodTexts[name]) !== ''
  askGodTexts = { ...askGodTexts, [name]: value }
  if ((otherText(value) !== '') !== had) $.ui.invalidate('ui.render')
}

/** 「送出這題」「複製」沒有可送的時候要提醒什麼：選了「其他」沒打字 → 先打字；不然 → 先選 */
function notPickedToast(name: string | undefined): string {
  return notPickedText(askGodItems.find(item => item.name === name), askGodPicks, askGodSent)
}

/**
 * 按「送出這題」（only＝那一題）或「全部送出」（only 不給）：把已選的題合成一則送進對話，一題一行
 *「Ask_God：<標題> 選 <字母>」（選「其他」的題是「Ask_God：<標題> 答 <文字>」），助理照 Ask_God 流程寫回。
 *「已選」看現在選的（明確選的優先，沒動過用推薦；已送出的題、選了「其他」沒打字的題不算）。沒有可送的 → toast 提醒、不送。
 * 送出成功 → 那幾題記進「已送出」（鎖住，畫面顯示「已送出：<字母或文字>，處理中」）；被擋下或失敗 → 不記，選擇原樣留著。
 * 題目收走後重讀時「已送出」那筆自然丟掉。
 */
function sendAskGod($: EngineInterface, only: string[] | undefined): void {
  const lines = answerLines(askGodItems, askGodPicks, only, askGodSent, askGodTexts)
  if (lines.length === 0) {
    $.ui.toast(only === undefined ? nothingToSendText(askGodItems, askGodSent) : notPickedToast(only[0]), { timeoutMs: TOAST_MS })
    return
  }
  const text = answersText(lines)
  $.clock.after(0, () => {
    void (async () => {
      try {
        const result = await $.prompt.submit({ text, asUser: true })
        if (result.drop !== undefined) {
          $.ui.toast(`送出「${text}」被擋下：${result.drop}`, { timeoutMs: ERROR_TOAST_MS })
          return
        }
        const next = { ...askGodSent }
        for (const line of lines) next[line.name] = line.letter
        askGodSent = pruneSent(next, askGodItems)
        $.ui.invalidate('ui.render')
      } catch (err) {
        $.ui.toast(`送出「${text}」失敗：${errorText(err)}`, { timeoutMs: ERROR_TOAST_MS })
      }
    })()
  })
}

/**
 * 按「重選」：解除那題的已送出，選單回到送出時的那個字母（當成明確選的，不跳回推薦或還沒選），可以再改再送。
 * 送出的是自己寫的文字 → 回到「其他」，輸入框裡的字還在（萬一記的字不見了，用送出的那句補回去）
 */
function reselectAskGod($: EngineInterface, name: string): void {
  const letter = askGodSent[name]
  if (letter === undefined) return
  const rest = { ...askGodSent }
  delete rest[name]
  askGodSent = rest
  if (letter.startsWith(ASKGOD_OTHER)) {
    if (otherText(askGodTexts[name]) === '') askGodTexts = { ...askGodTexts, [name]: letter.slice(ASKGOD_OTHER.length) }
    askGodPicks = prunePicks({ ...askGodPicks, [name]: ASKGOD_OTHER }, askGodItems)
  } else {
    askGodPicks = prunePicks({ ...askGodPicks, [name]: letter }, askGodItems)
  }
  $.ui.invalidate('ui.render')
}

/** 按「複製」：這題那一句放剪貼簿，toast 說有沒有成功；還沒選（或選了「其他」沒打字）→ toast 提醒 */
async function copyAskGod($: EngineInterface, name: string, surface: RenderSurface): Promise<void> {
  const text = answerLines(askGodItems, askGodPicks, [name], askGodSent, askGodTexts)[0]?.text
  if (text === undefined) {
    $.ui.toast(notPickedToast(name), { timeoutMs: TOAST_MS })
    return
  }
  try {
    const copied = await $.ui.copy({ text, surface })
    if (copied.isCopied) {
      $.ui.toast(`已複製：${text}`, { timeoutMs: TOAST_MS })
    } else {
      $.ui.toast(`複製失敗：${copyFailText(copied.reason)}`, { timeoutMs: ERROR_TOAST_MS })
    }
  } catch (err) {
    $.ui.toast(`複製失敗：${errorText(err)}`, { timeoutMs: ERROR_TOAST_MS })
  }
}

export const register: Register = (on, options) => {
  configured = typeof options.assistant_dir === 'string' ? options.assistant_dir : ''

  // ───────── 事件 ─────────

  on('session.start', async ($, e, next) => {
    const started = await next(e)
    // /askgod：打了就開 Ask_God 面板（舊版 CLI 沒有指令功能 → 註冊失敗就算了，其他照跑）
    try {
      await $.command.register({ name: ASKGOD_COMMAND, description: ASKGOD_COMMAND_DESC })
    } catch {
      // 沒有 /askgod，輸入框上方的「開啟」照樣能用
    }
    void (async () => {
      try {
        applyPercent($, (await $.session.usage()).context.percent)
      } catch {
        // 還沒有數字就等 session.measure
      }
      await refreshJournal($)
      $.clock.every(JOURNAL_CHECK_MS, () => {
        void refreshJournal($)
      })
      await refreshAskGod($)
      $.clock.every(ASKGOD_CHECK_MS, () => {
        void refreshAskGod($)
      })
    })().catch(() => undefined)

    return started
  })

  // 打 /askgod：不管有沒有題目都開面板
  on('command.run', { command: ASKGOD_COMMAND }, async $ => ({ text: await openAskGod($) }))

  // 引擎每次量 context 都推過來
  on('session.measure', async ($, e, next) => {
    if (e.changed.includes('context')) {
      try {
        applyPercent($, e.context.percent)
      } catch {
        // 量不到就不動
      }
    }

    return next(e)
  })

  // /clear：門檻重新算、提示收起
  on('session.end', async ($, e, next) => {
    if (e.reason === 'clear') {
      fired = []
      setOffer($, null)
    }

    return next(e)
  })

  // 認出「寫摘要」那一輪
  on('turn.start', async ($, e, next) => {
    // 第一則（主迴圈）訊息開頭是 <scheduled-task → 排程自己跑的，Ask_God 收起
    if (e.agentId === undefined && !sawFirstTurn) {
      sawFirstTurn = true
      if (isScheduledText(e.text)) {
        scheduled = true
        setAskGodItems($, [])
      }
    }
    if (job.step === 'writing' && job.turnId === undefined && e.text.includes(job.marker)) {
      job = { ...job, turnId: e.turnId }
    }

    return next(e)
  }).catch(($, e, next) => next(e))

  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId !== undefined) return result
    // 每一輪結束都重看日記（可能剛寫好）
    $.clock.after(0, () => {
      void refreshJournal($)
      void refreshAskGod($)
    })
    if (job.step !== 'writing' || job.turnId !== e.turnId) return result
    const path = job.path
    if (e.reason !== 'answer') {
      fail($, '寫摘要', `那一輪沒有正常結束（${e.reason}）`, path)
      return result
    }
    $.clock.after(0, () => {
      void finishHandoff($, path).catch(err => fail($, '交接', errorText(err), path))
    })

    return result
  }).catch(($, e, next) => next(e))

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next): Promise<RenderElement> => {
    // 先讓其他 mod 和引擎照畫，自己的接在後面，不蓋掉別人
    const below = await next(e)
    if (e.props.hasSurvey) return below
    const rows: RenderElement[] = []
    const showJournal = journalDue
    const showAskGod = askGodItems.length > 0 && !scheduled
    const isBusy = job.step !== 'idle'
    const showHandoff = isBusy || offer !== null
    if (rows.length === 0 && !showJournal && !showAskGod && !showHandoff) return below

    const { Box, Button, Text } = $.ui.resolve(e)
    const isTerminal = e.surface === 'terminal'

    // 一行：左文字、右按鈕。終端機同一行；desktop 等其他畫面不加外框、上面空一行、上下留白、粗體字
    const line = (key: string, words: string, color: 'warning' | undefined, buttons: RenderElement[]): RenderElement => {
      if (isTerminal) {
        return (
          <Box key={`${key}-row`} flexDirection="row" justifyContent="space-between">
            <Box flexShrink={1}>
              <Text color={color} wrap="truncate-end">{words}</Text>
            </Box>
            <Box flexDirection="row" columnGap={1}>{buttons}</Box>
          </Box>
        )
      }
      const columns = rowColumns(e.props.bodyColumns, buttons.length)

      return (
        <Box key={`${key}-card`} flexDirection="column" marginTop={1} paddingX={1} paddingY={1}>
          <Box key={`${key}-row`} flexDirection="row" justifyContent="space-between" alignItems="center" columnGap={1}>
            <Box flexGrow={1} flexShrink={1}>
              <Text color={color} bold wrap="truncate-end">{fitLabel(words, columns)}</Text>
            </Box>
            <Box flexDirection="row" columnGap={1}>{buttons}</Box>
          </Box>
        </Box>
      )
    }

    if (showJournal) {
      rows.push(line('journal', JOURNAL_TEXT, undefined, [
        <Button key="journal-write" label={JOURNAL_PROMPT} onPress={() => writeJournal($)} />,
        <Button key="journal-dismiss" label="關閉" role="dismiss" onPress={() => hideJournal($)} />,
      ]))
    }
    if (showAskGod) {
      rows.push(line('askgod', askGodText(askGodItems.length), undefined, [
        <Button key="askgod-open" label={ASKGOD_BUTTON} onPress={async () => { await openAskGod($) }} />,
      ]))
    }
    if (showHandoff) {
      const percent = offer?.percent ?? 0
      const isUrgent = !isBusy && percent >= URGENT_AT
      const words = isBusy ? BUSY_TEXT : offerText(percent)
      // 按鈕都不掛 hotkey、不用 primary（desktop 白底）；≥70% 用 secondary 比較醒目
      const button = isBusy
        ? <Button key="cancel" label="取消交接" onPress={() => setJob($, { step: 'idle' })} />
        : <Button key="handoff" label="交接" variant={isUrgent ? 'secondary' : undefined} onPress={() => startHandoff($)} />
      rows.push(line('handoff', words, isBusy || isUrgent ? 'warning' : undefined, [button]))
    }

    return (
      <Box flexDirection="column">
        {below}
        {rows}
      </Box>
    )
  })

  // 右側 Ask_God 面板：最上面、最下面各一顆「全部送出（已選 N 題）」；一題一塊，選項全文＋單選選單＋「送出這題」「複製」；
  // 已送出的題改成「已送出：<字母>，處理中」＋「重選」；讀不出選項的只給標題＋開檔看
  on('ui.render', { component: 'Pane', requestId: ASKGOD_PANE }, async ($, e): Promise<RenderElement> => {
    const { Box, Button, Input, Select, Text } = $.ui.resolve(e)
    // 舊版 Claude 的元件表沒有單選選單：拿到的不是函式（很舊的版本），或是函式但畫出來不是 Select（新版把缺的補成空白）。
    // 兩種都改用一排選項按鈕（choiceButtons），其餘（預選推薦、送出、複製、已送出鎖住）完全一樣
    const hasSelect = typeof Select === 'function'
    // 文字輸入框也用同樣兩道認：不是函式、或試做一個出來不是 Input → 這版沒有輸入框，「其他（自己寫）」這個選項就不放
    // （試做的那個不放進畫面，只看它的 type）
    const hasInput = typeof Input === 'function'
      && (<Input key="askgod-other-probe" onSubmit={() => undefined} /> as RenderElement).type === 'Input'
    const items = scheduled ? [] : askGodItems

    if (items.length === 0) {
      return (
        <Box flexDirection="column">
          <Text dimColor>{ASKGOD_EMPTY}</Text>
        </Box>
      )
    }
    // 縮成小視窗（desktop 的 widget）：只給題數，按鈕可能點不到
    if (e.props.placement === 'widget') {
      return (
        <Box flexDirection="column">
          <Text bold>{askGodText(items.length)}</Text>
        </Box>
      )
    }

    const pickedCount = answerLines(items, askGodPicks, undefined, askGodSent, askGodTexts).length

    const blocks = items.map((item, i) => {
      const id = `askgod-q${i}`
      const sentLetter = sentPick(item, askGodSent)
      const sentWords = sentOther(item, askGodSent)
      const parts: RenderElement[] = [
        <Text key={`${id}-title`} bold wrap="wrap">{`${i + 1}. ${item.title}`}</Text>,
      ]
      if (item.question !== '') parts.push(<Text key={`${id}-question`} wrap="wrap">{item.question}</Text>)
      if (item.options.length === 0) {
        parts.push(<Text key={`${id}-hint`} color="warning" wrap="wrap">{openFileHint(item.path)}</Text>)
      }
      for (const option of item.options) {
        const isRecommended = option.letter === item.recommend
        const isSent = option.letter === sentLetter
        // 已送出的那個選項：前面加「✓ 」、粗體；推薦的照舊綠色＋「（推薦）」
        const words = `${isSent ? `${ASKGOD_SENT_MARK} ` : ''}${option.letter}：${option.text}${isRecommended ? `（${ASKGOD_RECOMMEND}）` : ''}`
        parts.push(
          <Box key={`${id}-${option.letter}`} flexDirection="column" marginTop={1}>
            <Text bold={isRecommended || isSent} color={isRecommended ? 'success' : undefined} wrap="wrap">{words}</Text>
          </Box>,
        )
      }
      if (item.reason !== '') {
        const lead = item.recommend !== undefined ? `我推 ${item.recommend} 的理由：` : '我推：'
        parts.push(<Text key={`${id}-reason`} dimColor wrap="wrap">{`${lead}${item.reason}`}</Text>)
      }
      if (sentLetter !== undefined || sentWords !== undefined) {
        // 已送出：選單、輸入框、「送出這題」「複製」收起來，只剩一行狀態＋「重選」（自己寫的答案太長就截短）
        const words = sentWords !== undefined ? sentOtherText(sentWords) : sentText(sentLetter ?? '')
        parts.push(
          <Box key={`${id}-sent`} flexDirection="row" columnGap={1} marginTop={1} alignItems="center">
            <Text key={`${id}-sent-text`} bold color="success" wrap="wrap">{words}</Text>
            <Button key={`${id}-reselect`} label={ASKGOD_RESELECT} onPress={() => reselectAskGod($, item.name)} />
          </Box>,
        )
      } else if (item.options.length > 0) {
        // 預設選在推薦（沒推薦的題是「還沒選」）；主人改過就照他的（含手動改回「還沒選」）。選了只記下來，按「送出這題」或最上面的「全部送出」才送
        // 選了「其他」但這版沒有輸入框（照理選不到，保險）→ 當成還沒選
        const effective = effectivePick(item, askGodPicks)
        const picked = effective === ASKGOD_OTHER && !hasInput ? undefined : effective
        const select: RenderElement | undefined = hasSelect
          ? (
            <Select
              key={`${id}-select`}
              label={ASKGOD_SELECT_LABEL}
              options={selectOptions(item, hasInput)}
              value={picked ?? ASKGOD_NONE}
              onSelect={value => pickAskGod($, item.name, value)}
            />
          )
          : undefined
        // 畫出來真的是選單才用；不是（這版 Claude 沒有選單）就一個選項一顆按鈕，按了一樣只記下來
        const chooser: RenderElement = select !== undefined && select.type === 'Select'
          ? select
          : (
            <Box key={`${id}-choices`} flexDirection="row" flexWrap="wrap" columnGap={1}>
              <Text key={`${id}-choices-label`}>{ASKGOD_SELECT_LABEL}</Text>
              {choiceButtons(item, picked, hasInput).map(choice => (
                <Button
                  key={`${id}-choice-${choice.key}`}
                  label={choice.label}
                  onPress={() => pickAskGod($, item.name, choice.value)}
                />
              ))}
            </Box>
          )
        // 選了「其他」才出現輸入框（多行）；打的字即時記下來，重畫時帶回去。Enter 只記字、不送出
        const other: RenderElement | undefined = picked === ASKGOD_OTHER
          ? (
            <Input
              key={`${id}-other`}
              placeholder={ASKGOD_OTHER_PLACEHOLDER}
              value={askGodTexts[item.name] ?? ''}
              rows={3}
              submitLabel={ASKGOD_OTHER_ENTER}
              onInput={value => typeAskGod($, item.name, value)}
              onSubmit={value => typeAskGod($, item.name, value)}
            />
          )
          : undefined
        parts.push(
          <Box key={`${id}-answer`} flexDirection="column" marginTop={1}>
            {chooser}
            {other}
            <Box flexDirection="row" columnGap={1}>
              <Button key={`${id}-send`} label={ASKGOD_SEND} onPress={() => sendAskGod($, [item.name])} />
              <Button key={`${id}-copy`} label={ASKGOD_COPY} onPress={press => copyAskGod($, item.name, press.surface)} />
            </Box>
          </Box>,
        )
      }

      return (
        <Box key={id} flexDirection="column" marginBottom={1}>
          {parts}
        </Box>
      )
    })

    // 最上面、最下面各一顆，同一個行為、同一個題數（題目多時不用捲回最上面）
    const sendAll = (key: string): RenderElement => (
      <Button
        key={key}
        label={sendAllLabel(pickedCount)}
        variant={pickedCount > 0 ? 'secondary' : undefined}
        onPress={() => sendAskGod($, undefined)}
      />
    )

    return (
      <Box flexDirection="column">
        <Box key="askgod-top" flexDirection="row" marginBottom={1}>
          {sendAll('askgod-send-all')}
        </Box>
        {blocks}
        <Box key="askgod-bottom" flexDirection="row">
          {sendAll('askgod-send-all-bottom')}
        </Box>
      </Box>
    )
  })
}
