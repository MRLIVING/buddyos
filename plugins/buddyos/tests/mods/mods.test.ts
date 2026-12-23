// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
// 跑法：claude plugin test plugin/buddyos
// 測輸入框上方的三個提示：對話快滿了（交接）、日記提醒、Ask_God。檔案系統、時間、環境變數都是假的。
import { expect, mock, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'
import type { On, RenderElement, SessionContextUsage } from 'claude-code'

import {
  MAX_TOPIC,
  NEW_PREFIX,
  OLD_PREFIX,
  THRESHOLDS,
  baseTitle,
  decide,
  fitLabel,
  handoffPath,
  handoffTitles,
  offerText,
  rowColumns,
  stampOf,
  writePrompt,
} from '../../hooks/mods/handoff'
import { cardPath, expandHome, joinPath, parentDir } from '../../hooks/mods/home'
import {
  ASKGOD_CHECK_MS,
  ASKGOD_COMMAND,
  ASKGOD_COMMAND_DESC,
  ASKGOD_NONE,
  ASKGOD_OTHER,
  ASKGOD_OTHER_SHOW,
  answerLines,
  answerText,
  answersText,
  askGodDir,
  askGodText,
  choiceButtons,
  countQuestions,
  effectivePick,
  isQuestionName,
  isSent,
  pendingPick,
  isScheduledText,
  notPickedText,
  nothingToSendText,
  otherAnswerText,
  otherText,
  parseOptions,
  parseQuestion,
  parseRecommend,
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
  shortText,
  titleFromName,
} from '../../hooks/mods/askgod'
import { JOURNAL_FROM_HOUR, dayOf, isEvening, journalPath, wantsJournal } from '../../hooks/mods/journal'

const PLUGIN = 'buddyos'
const SURFACES = ['terminal', 'desktop'] as const

const BAND = {
  component: 'AbovePrompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 10,
    bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 9 },
    view: {},
  },
} as const

const USER = '/Users/tester'
const HOME = '/Users/tester/agent'
const EVENING = new Date(2026, 9, 30, 19, 0).getTime()
const AFTERNOON = new Date(2026, 9, 30, 17, 59).getTime()
const MIN = 60_000

type World = {
  now?: number
  cwd?: string
  env?: Record<string, string>
  dirs?: string[]
  files?: Record<string, string>
  /** 記下 $.fs.stat 問過的路徑 */
  statAsked?: string[]
  /** $.ui.copy 回「沒複製」的原因（不給就是複製成功） */
  copyFails?: 'no-surface' | 'no-clipboard' | 'refused'
  /** $.fs.read 讀這些路徑會失敗（權限） */
  unreadable?: string[]
  /** $.prompt.submit 被擋下的原因（不給就是送得出去） */
  submitDrop?: string
  /** $.prompt.submit 直接壞掉（丟錯） */
  submitThrows?: string
}

/** 一個標準的助理資料夾：有 000_Agent/、身分牌、user.md 要日記 */
function agentHome(home: string, userMd = '# 我\n- 名字：測試\n- 日記：要\n'): Pick<World, 'dirs' | 'files'> {
  return {
    dirs: [home, joinPath(home, '000_Agent')],
    files: {
      [joinPath(home, '.buddyos.env')]: 'BUDDYOS_AGENT=1\n',
      [joinPath(home, '000_Agent', 'profile', 'user.md')]: userMd,
    },
  }
}

/** 同一個 plugin 的其他 mod 自己打開的側欄（這個版本沒有）；Ask_God 的測試不算它們 */
const OTHER_PANES: string[] = []
/** 同一個 plugin 的其他 mod 預先放進跨對話儲存的值（這個版本沒有） */
const OTHER_STORE: Record<string, unknown> = {}

function askGodOpened(opened: readonly string[]): string[] {
  return opened.filter(id => !OTHER_PANES.includes(id))
}

function stub(on: On, world: World = {}) {
  const toasts: string[] = []
  const submitted: string[] = []
  const commands: string[] = []
  const opened: string[] = []
  const copied: string[] = []
  const registered: { name: string, description: string }[] = []
  const dirs = new Set(world.dirs ?? [])
  const files = new Map(Object.entries(world.files ?? {}))
  const cwd = world.cwd ?? HOME
  const clock = mock.clock(on, { now: world.now ?? EVENING })
  mock.store(on, { ...OTHER_STORE })
  mock.env(on, world.env ?? { HOME: USER })

  on('ui.toast', ($, e) => (toasts.push(e.text), { value: undefined }))
  on('ui.open', ($, e) => (opened.push(e.id), { value: { isPlaced: true } }))
  on('ui.copy', ($, e) => {
    if (world.copyFails !== undefined) return { value: { isCopied: false, reason: world.copyFails } }
    copied.push(e.text)
    return { value: { isCopied: true } }
  })
  on('session.start', () => ({ cwd }))
  on('session.cwd', () => ({ value: cwd }))
  on('session.id', () => ({ value: 's1' }))
  on('session.usage', () => ({
    value: { startedAt: 0, context: { window: 200_000 }, rateLimits: [] },
  }))
  on('session.measure', ($, e) => ({ changed: e.changed }))
  on('turn.start', ($, e) => ({ turnId: e.turnId }))
  on('turn.complete', ($, e) => ({ text: e.answer }))
  on('prompt.submit', ($, e) => {
    if (world.submitThrows !== undefined) throw new Error(world.submitThrows)
    if (world.submitDrop !== undefined) return { drop: world.submitDrop }
    submitted.push(e.text)
    return { text: e.text }
  })
  on('command.register', ($, e) => {
    registered.push({ name: e.name, description: e.description })
    return { value: { command: e.name } }
  })
  on('command.run', ($, e) => {
    commands.push(e.command)
    return { text: '' }
  })
  on('fs.stat', ($, e) => {
    world.statAsked?.push(e.path)
    if (dirs.has(e.path)) return { value: { kind: 'dir', size: 0, mtimeMs: 0, isLink: false } }
    const text = files.get(e.path)
    if (text === undefined) throw new Error('ENOENT')
    return { value: { kind: 'file', size: text.length, mtimeMs: 0, isLink: false } }
  })
  on('fs.exists', ($, e) => ({ value: dirs.has(e.path) || files.has(e.path) }))
  on('fs.list', ($, e) => {
    const base = e.path.replace(/[\\/]+$/, '')
    if (!dirs.has(base)) throw new Error('ENOENT')
    const names = new Map<string, 'file' | 'dir'>()
    const childOf = (p: string) => (p.startsWith(`${base}/`) ? p.slice(base.length + 1).split('/')[0] : undefined)
    for (const d of dirs) {
      const name = childOf(d)
      if (name !== undefined && name !== '') names.set(name, 'dir')
    }
    for (const f of files.keys()) {
      const rest = f.startsWith(`${base}/`) ? f.slice(base.length + 1) : undefined
      if (rest === undefined) continue
      const [name, ...more] = rest.split('/')
      if (name === undefined || name === '') continue
      names.set(name, more.length > 0 ? 'dir' : 'file')
    }
    return {
      value: [...names].map(([name, kind]) => ({ name, kind, size: 0, mtimeMs: 0, isLink: false })),
    }
  })
  on('fs.read', ($, e) => {
    if (world.unreadable?.includes(e.path)) throw new Error('EACCES')
    const text = files.get(e.path)
    if (text === undefined) throw new Error('ENOENT')
    return { value: text }
  })
  on('ui.render', { component: 'AbovePrompt' }, ($, e) => {
    const { Text } = $.ui.resolve(e)
    return h(Text, { key: 'engine' }, 'engine') as RenderElement
  })

  return { toasts, submitted, commands, clock, files, opened, copied, registered }
}

/** 按鈕掛在 plugin 名下（正式版名字 buddyos） */
const NAMES = ['buddyos'] as const

async function pressBand($: Engine, surface: 'terminal' | 'desktop', key: string) {
  for (const plugin of NAMES) {
    const ui = await $.ui.mount({ plugin, surface, ...BAND })
    try {
      await ui.press({ key })
      return
    } catch (err) {
      if (!/no Button of/.test(String(err))) throw err
    } finally {
      await ui.unmount()
    }
  }
  throw new Error(`沒有畫出按鈕 ${key}`)
}

const start = ($: Engine) => $.session.start({ cwd: HOME, surface: 'terminal', isInteractive: true })

function measure($: Engine, percent: number) {
  const context: SessionContextUsage = { window: 200_000, tokens: percent * 2_000, percent }
  return $.session.measure({ context, rateLimits: [], changed: ['context'] })
}

async function startAndSettle($: Engine, seen: ReturnType<typeof stub>) {
  await start($)
  await seen.clock.settle()
}

// ───────── 純函式 ─────────

test('路徑：接路徑、往上一層、地址卡、~ 展開（含 Windows）', () => {
  expect(joinPath('/a/b/', 'c', 'd.md')).toBe('/a/b/c/d.md')
  expect(joinPath('/', 'x')).toBe('/x')
  expect(joinPath('C:\\Users\\a', '000_Agent')).toBe('C:\\Users\\a\\000_Agent')
  expect(parentDir('/a/b')).toBe('/a')
  expect(parentDir('/a')).toBe('/')
  expect(parentDir('/')).toBe(undefined)
  expect(parentDir('C:\\Users\\a')).toBe('C:\\Users')
  expect(parentDir('C:\\Users')).toBe('C:\\')
  expect(parentDir('C:\\')).toBe(undefined)
  expect(cardPath('/Users/x/agent\r\n')).toBe('/Users/x/agent')
  expect(cardPath('\n')).toBe(undefined)
  expect(expandHome('~/agent', '/Users/x')).toBe('/Users/x/agent')
  expect(expandHome('~/agent', undefined)).toBe(undefined)
  expect(expandHome('', '/Users/x')).toBe(undefined)
  expect(expandHome('/abs', undefined)).toBe('/abs')
})

test('交接：門檻 40／70、文字、交接檔位置', () => {
  expect([...THRESHOLDS]).toEqual([40, 70])
  expect(decide(35, [])).toEqual({ fired: [] })
  expect(decide(45, [])).toEqual({ offer: { at: 40, percent: 45 }, fired: [40] })
  expect(decide(50, [40])).toEqual({ fired: [40] })
  expect(decide(75, [40])).toEqual({ offer: { at: 70, percent: 75 }, fired: [40, 70] })
  expect(decide(75, [])).toEqual({ offer: { at: 70, percent: 75 }, fired: [40, 70] })
  expect(decide(20, [40, 70])).toEqual({ fired: [] })

  expect(offerText(45)).toBe('目前此對話已經到 45%，將會開始愚蠢')
  expect(offerText(70)).toBe('目前此對話已經到 70%，對話會開始遺漏')
  expect(stampOf(new Date(2026, 9, 5, 7, 3))).toBe('2026-10-05-0703')

  // 找得到家 → <家>/100_Todo/handoffs/；找不到 → 對話資料夾的 HANDOFF-<時間>.md
  expect(handoffPath('2026-10-30-1900', '/work/proj', HOME)).toBe(`${HOME}/100_Todo/handoffs/2026-10-30-1900_proj.md`)
  expect(handoffPath('2026-10-30-1900', '/work/proj/', undefined)).toBe('/work/proj/HANDOFF-2026-10-30-1900.md')
  expect(handoffPath('2026-10-30-1900', 'C:\\work\\proj', 'C:\\Users\\a\\agent')).toBe('C:\\Users\\a\\agent\\100_Todo\\handoffs\\2026-10-30-1900_proj.md')

  const asked = writePrompt('/x/h.md', 'handoff-x')
  for (const title of ['## 目前的目標', '## 做完了什麼', '## 還沒做的', '## 改過哪些檔案（完整路徑）', '## 要注意的地方']) {
    expect(asked).toContain(title)
  }
  expect(asked).toContain('繁體中文')
  expect(asked).toContain('mcp__ccd_session__start_session')
  expect(asked).toContain('請讀 /x/h.md 接著做')
  expect(asked).not.toContain('/Users/amy')
  expect(asked).not.toContain('buddyos-handoff')
  expect(asked.split('/clear').length).toBe(2)

  // 改名：先確認兩個工具都有 → 讀原標題 → 開新對話 (新) → 最後才把舊對話改 (舊)
  const checkAt = asked.indexOf('0. 先確認')
  const readAt = asked.indexOf('1. 讀這場對話目前的名稱')
  const openAt = asked.indexOf('用 start_session 開新對話')
  const renameAt = asked.indexOf('再用 set_session_title')
  expect(checkAt).toBeGreaterThan(-1)
  expect(readAt).toBeGreaterThan(checkAt)
  expect(openAt).toBeGreaterThan(readAt)
  expect(renameAt).toBeGreaterThan(openAt)
  const checkStep = asked.slice(checkAt, readAt)
  expect(checkStep).toContain('mcp__ccd_session_mgmt__get_session')
  expect(checkStep).toContain('mcp__ccd_session_mgmt__set_session_title')
  expect(checkStep).toContain('缺任何一個 → 整個不加前綴')
  expect(asked).toContain('新「(新)LVN 交期更新通知」、舊「(舊)LVN 交期更新通知」')
  expect(asked).toContain('「(新)LVN 交期更新通知」再交接 → 新「(新)LVN 交期更新通知」、舊「(舊)LVN 交期更新通知」')
  expect(asked).toContain('新對話沒開成就不要改名')
  // 主題是空的走不加前綴；太長先截短；改名前提醒按同意
  expect(asked).toContain('拿掉前綴後主題是空的（例：原名只有「(新)」）→ 不加前綴')
  expect(asked).toContain('主題超過 56 字就先截短到 56 字再加前綴')
  expect(asked).toContain('如果跳出改名確認卡請按同意')
  // 遠端控制擋下 user_asked → 同樣內容改送 own_initiative 卡片、不叫人重打字、卡片出來先不改名
  const blockedAt = asked.indexOf('被擋下、沒開成')
  expect(blockedAt).toBeGreaterThan(openAt)
  expect(blockedAt).toBeLessThan(renameAt)
  const blocked = asked.slice(blockedAt, renameAt)
  expect(blocked).toContain('Remote Control')
  expect(blocked).toContain('不要叫使用者重打字')
  expect(blocked).toContain('initiation 改成 "own_initiative"')
  expect(blocked).toContain('第 3 步先不做')
  expect(blocked).toContain('請點上面的卡片開新對話')
  expect(blocked).toContain('交接檔已存好：/x/h.md')
  // fresh 的 background 至少 80 字
  expect(asked).toContain('至少 80 字')
  // 終端機那條退路照舊、不提改名
  const terminalLine = asked.split('\n').find(line => line.startsWith('- 沒有這個工具')) ?? ''
  expect(terminalLine).toContain('請讀 /x/h.md 接著做')
  expect(terminalLine).not.toContain('set_session_title')

  expect(fitLabel(offerText(45), 100)).toBe(offerText(45))
  expect(fitLabel(offerText(45), 12).endsWith('…')).toBe(true)
  expect(rowColumns(100)).toBe(84)
})

test('交接：新舊對話名稱加 (舊)／(新)，連續交接不疊加', () => {
  expect(OLD_PREFIX).toBe('(舊)')
  expect(NEW_PREFIX).toBe('(新)')
  expect(handoffTitles('LVN 交期更新通知')).toEqual({ old: '(舊)LVN 交期更新通知', new: '(新)LVN 交期更新通知' })
  // 已經有前綴：先拿掉再加
  expect(handoffTitles('(新)LVN 交期更新通知')).toEqual({ old: '(舊)LVN 交期更新通知', new: '(新)LVN 交期更新通知' })
  expect(handoffTitles('(舊)X')).toEqual({ old: '(舊)X', new: '(新)X' })
  // 疊過的、全形括號、括號後有空格的都清乾淨
  expect(baseTitle('(舊)(新)(舊)X')).toBe('X')
  expect(baseTitle('（新） X')).toBe('X')
  expect(baseTitle(' ( 舊 ) X ')).toBe('X')
  // 只拿開頭的；中間的、別的括號不動
  expect(baseTitle('X(新)')).toBe('X(新)')
  expect(baseTitle('(新品)上架')).toBe('(新品)上架')
  expect(baseTitle('(新)')).toBe('')
  // 拿掉前綴後是空的 → 不加前綴（不產生只叫「(新)」的對話）
  expect(handoffTitles('(新)')).toBe(undefined)
  expect(handoffTitles('(舊)(新) ')).toBe(undefined)
  expect(handoffTitles('')).toBe(undefined)
  // 主題超過 56 字截短，加前綴後少於 60 字
  expect(MAX_TOPIC).toBe(56)
  const long = handoffTitles(`(新)${'交'.repeat(70)}`)
  expect(long?.new).toBe(`(新)${'交'.repeat(56)}`)
  expect(Array.from(long?.old ?? '').length).toBeLessThan(60)
  expect(handoffTitles('交'.repeat(56))?.new).toBe(`(新)${'交'.repeat(56)}`)
})

test('日記：時間、user.md、日記檔位置', () => {
  expect(JOURNAL_FROM_HOUR).toBe(18)
  expect(isEvening(new Date(2026, 9, 30, 17, 59))).toBe(false)
  expect(isEvening(new Date(2026, 9, 30, 18, 0))).toBe(true)
  expect(isEvening(new Date(2026, 9, 30, 23, 59))).toBe(true)
  expect(isEvening(new Date(2026, 9, 31, 0, 30))).toBe(false)
  expect(wantsJournal('- 日記：要\n')).toBe(true)
  expect(wantsJournal('x\r\n- 日記: 要\r\n')).toBe(true)
  expect(wantsJournal('- 日記：不要\n')).toBe(false)
  expect(wantsJournal('- 日記：（跳過）\n')).toBe(false)
  expect(wantsJournal('')).toBe(false)
  expect(dayOf(new Date(2026, 0, 5, 20))).toBe('2026-01-05')
  expect(journalPath(HOME, new Date(2026, 9, 30, 19))).toBe(`${HOME}/300_Journal/2026-10/2026-10-30.md`)
  expect(journalPath('C:\\a\\agent', new Date(2026, 9, 30, 19))).toBe('C:\\a\\agent\\300_Journal\\2026-10\\2026-10-30.md')
})

// ───────── 日記提醒 ─────────

for (const surface of SURFACES) {
  test(`日記：四個條件都成立才出現「今天還沒寫日記」＋「寫日記」（${surface}）`, async ($, on) => {
    const seen = stub(on, agentHome(HOME))
    await startAndSettle($, seen)

    const ui = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect((await ui.find({ type: 'Text', text: /今天還沒寫日記/ }))?.text).toBe('今天還沒寫日記')
    expect((await ui.find({ key: 'journal-write' }))?.props.label).toBe('寫日記')
    const close = await ui.find({ key: 'journal-dismiss' })
    expect(close?.props.role).toBe('dismiss')
    expect(await ui.find({ text: 'engine' }), '下面的東西還在').toBeDefined()
    expect(await ui.find({ key: 'handoff' }), '交接沒跳').toBe(undefined)
    await ui.unmount()
  })

  test(`日記：按「寫日記」送出「寫日記」、提示收起（${surface}）`, async ($, on) => {
    const seen = stub(on, agentHome(HOME))
    await startAndSettle($, seen)

    await pressBand($, surface, 'journal-write')
    await seen.clock.settle()
    expect(seen.submitted).toEqual(['寫日記'])

    await seen.clock.advance(10 * MIN)
    const after = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect(await after.find({ key: 'journal-write' })).toBe(undefined)
    await after.unmount()
  })

  test(`日記：按關閉，同一天這個對話不再出現（${surface}）`, async ($, on) => {
    const seen = stub(on, agentHome(HOME))
    await startAndSettle($, seen)

    await pressBand($, surface, 'journal-dismiss')
    await seen.clock.advance(30 * MIN)
    await seen.clock.settle()

    const after = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect(await after.find({ key: 'journal-write' })).toBe(undefined)
    await after.unmount()
    expect(seen.submitted).toEqual([])
  })
}

test('日記：17:59 不出現，過了 18:00 下一次檢查就出現', async ($, on) => {
  const seen = stub(on, { ...agentHome(HOME), now: AFTERNOON })
  await startAndSettle($, seen)

  const before = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await before.find({ key: 'journal-write' })).toBe(undefined)
  await before.unmount()

  await seen.clock.advance(6 * MIN)
  await seen.clock.settle()
  const after = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await after.find({ key: 'journal-write' })).toBeDefined()
  await after.unmount()
})

test('日記：今天的日記已經有了就不出現；寫好後那一輪結束就收起', async ($, on) => {
  const today = journalPath(HOME, new Date(EVENING))
  const world = agentHome(HOME)
  const seen = stub(on, world)
  await startAndSettle($, seen)

  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'terminal', ...BAND })
  expect(await ui.find({ key: 'journal-write' })).toBeDefined()
  await ui.unmount()

  seen.files.set(today, '# 今天\n')
  await $.turn.complete({ answer: '寫好了', durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer' })
  await seen.clock.settle()
  const after = await $.ui.mount({ plugin: PLUGIN, surface: 'terminal', ...BAND })
  expect(await after.find({ key: 'journal-write' })).toBe(undefined)
  await after.unmount()
})

test('日記：已經有日記檔，一開始就不出現', async ($, on) => {
  const world = agentHome(HOME)
  const seen = stub(on, { ...world, files: { ...world.files, [journalPath(HOME, new Date(EVENING))]: 'x' } })
  await startAndSettle($, seen)
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await ui.find({ key: 'journal-write' })).toBe(undefined)
  await ui.unmount()
})

test('日記：user.md 不是「日記：要」就不出現', async ($, on) => {
  const seen = stub(on, agentHome(HOME, '- 日記：不要\n'))
  await startAndSettle($, seen)
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await ui.find({ key: 'journal-write' })).toBe(undefined)
  await ui.unmount()
})

test('日記：對話不在助理資料夾（就算地址卡指得到家）不出現', async ($, on) => {
  const world = agentHome(HOME)
  const seen = stub(on, {
    ...world,
    cwd: '/work/proj',
    dirs: [...(world.dirs ?? []), '/work/proj'],
    files: { ...world.files, [`${USER}/.buddyos/home`]: `${HOME}\n` },
  })
  await startAndSettle($, seen)
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await ui.find({ key: 'journal-write' })).toBe(undefined)
  await ui.unmount()
})

test('日記：沒有身分牌就不算助理資料夾', async ($, on) => {
  const world = agentHome(HOME)
  const files = { ...world.files }
  delete files[joinPath(HOME, '.buddyos.env')]
  const seen = stub(on, { ...world, files })
  await startAndSettle($, seen)
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await ui.find({ key: 'journal-write' })).toBe(undefined)
  await ui.unmount()
})

test('日記：Windows 路徑（反斜線、沒有 HOME）用反斜線接路徑去找身分牌', async ($, on) => {
  const winHome = 'C:\\Users\\a\\agent'
  const asked: string[] = []
  const seen = stub(on, { ...agentHome(winHome), cwd: winHome, env: { USERPROFILE: 'C:\\Users\\a' }, statAsked: asked })
  await startAndSettle($, seen)
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  // Mac 上跑測試時引擎把 C:\ 當相對路徑、前面補上工作目錄，所以只看結尾
  expect(asked.some(p => p.endsWith('C:\\Users\\a\\agent\\000_Agent'))).toBe(true)
  expect(await ui.find({ text: 'engine' })).toBeDefined()
  await ui.unmount()
  expect(seen.toasts).toEqual([])
})

test('日記：什麼都讀不到（權限、路徑怪）→ 不顯示、不報錯', async ($, on) => {
  const seen = stub(on, { cwd: 'Z:\\??', env: {} })
  await startAndSettle($, seen)
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'terminal', ...BAND })
  expect(await ui.find({ key: 'journal-write' })).toBe(undefined)
  expect(await ui.find({ text: 'engine' })).toBeDefined()
  await ui.unmount()
  expect(seen.toasts).toEqual([])
})

// ───────── 對話快滿了（交接） ─────────

for (const surface of SURFACES) {
  test(`交接：跨門檻才出現，45% 愚蠢、75% 遺漏＋secondary，compact 後收起（${surface}）`, async ($, on) => {
    const seen = stub(on, { now: AFTERNOON, cwd: '/work/proj', dirs: ['/work/proj'] })
    await startAndSettle($, seen)

    await measure($, 35)
    const none = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect(await none.find({ key: 'handoff' }), '35% 不跳').toBe(undefined)
    await none.unmount()

    await measure($, 45)
    const ui = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect((await ui.find({ type: 'Text', text: /目前此對話/ }))?.text).toBe('目前此對話已經到 45%，將會開始愚蠢')
    const button = await ui.find({ key: 'handoff' })
    expect(button?.props.label).toBe('交接')
    expect(button?.props.variant).toBe(undefined)
    expect(button?.props.hotkey).toBe(undefined)
    expect((await ui.findAll({ type: 'Button' })).length, '只有一顆按鈕').toBe(1)
    expect(await ui.find({ text: 'engine' })).toBeDefined()
    await ui.unmount()

    await measure($, 75)
    const urgent = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect((await urgent.find({ type: 'Text', text: /目前此對話/ }))?.text).toBe('目前此對話已經到 75%，對話會開始遺漏')
    expect((await urgent.find({ key: 'handoff' }))?.props.variant).toBe('secondary')
    await urgent.unmount()

    await measure($, 20)
    const gone = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect(await gone.find({ key: 'handoff' })).toBe(undefined)
    await gone.unmount()
  })

  test(`交接：在助理資料夾按交接 → 交接檔放 <家>/100_Todo/handoffs/，存好就 toast（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...agentHome(HOME), now: AFTERNOON })
    await startAndSettle($, seen)
    await measure($, 42)

    await pressBand($, surface, 'handoff')
    await seen.clock.settle()

    const path = `${HOME}/100_Todo/handoffs/2026-10-30-1759_agent.md`
    expect(seen.submitted.length).toBe(1)
    const asked = seen.submitted[0]!
    expect(asked).toContain(path)

    const busy = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect((await busy.find({ type: 'Text', text: /交接中/ }))?.text).toContain('寫摘要')
    expect((await busy.find({ key: 'cancel' }))?.props.label).toBe('取消交接')
    await busy.unmount()

    await $.turn.start({ text: asked, turnId: 't-handoff' })
    seen.files.set(path, '## 目前的目標\n做提示\n')
    await $.turn.complete({ answer: '新對話已開', durationMs: 1000, isAborted: false, turnId: 't-handoff', reason: 'answer' })
    await seen.clock.settle()

    expect(seen.commands).not.toContain('clear')
    expect(seen.submitted.length, '不再送第二句').toBe(1)
    expect(seen.toasts).toContain(`交接檔已存好：${path}`)
    const after = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect(await after.find({ type: 'Text', text: /交接中/ })).toBe(undefined)
    expect(await after.find({ key: 'handoff' })).toBe(undefined)
    await after.unmount()
  })
}

test('交接：找不到助理資料夾 → 交接檔放對話資料夾的 HANDOFF-<時間>.md', async ($, on) => {
  const seen = stub(on, { now: AFTERNOON, cwd: '/work/proj', dirs: ['/work/proj'] })
  await startAndSettle($, seen)
  await measure($, 50)
  await pressBand($, 'desktop', 'handoff')
  await seen.clock.settle()
  expect(seen.submitted[0]).toContain('/work/proj/HANDOFF-2026-10-30-1759.md')
})

test('交接：在專案資料夾開對話，地址卡指到家 → 交接檔還是放家裡', async ($, on) => {
  const world = agentHome(HOME)
  const seen = stub(on, {
    ...world,
    now: AFTERNOON,
    cwd: '/work/proj',
    dirs: [...(world.dirs ?? []), '/work/proj'],
    files: { ...world.files, [`${USER}/.buddyos/home`]: `${HOME}\n` },
  })
  await startAndSettle($, seen)
  await measure($, 50)
  await pressBand($, 'terminal', 'handoff')
  await seen.clock.settle()
  expect(seen.submitted[0]).toContain(`${HOME}/100_Todo/handoffs/2026-10-30-1759_proj.md`)
})

// 開在哪個助理資料夾就用哪個，不看地址卡（一台電腦好幾個助理，地址卡只記得其中一個）
const OTHER = '/Users/tester/agent-b'

test('交接：在助理資料夾 A 開對話、地址卡指到 B → 交接檔放 A（不放 B）', async ($, on) => {
  const a = agentHome(HOME)
  const b = agentHome(OTHER)
  const seen = stub(on, {
    now: AFTERNOON,
    cwd: HOME,
    dirs: [...(a.dirs ?? []), ...(b.dirs ?? [])],
    files: { ...a.files, ...b.files, [`${USER}/.buddyos/home`]: `${OTHER}\n` },
  })
  await startAndSettle($, seen)
  await measure($, 50)
  await pressBand($, 'terminal', 'handoff')
  await seen.clock.settle()
  expect(seen.submitted[0]).toContain(`${HOME}/100_Todo/handoffs/2026-10-30-1759_agent.md`)
  expect(seen.submitted[0]).not.toContain(OTHER)
})

test('交接：在 A 底下的子資料夾開對話、地址卡指到 B → 往上找到 A', async ($, on) => {
  const a = agentHome(HOME)
  const b = agentHome(OTHER)
  const sub = `${HOME}/400_Project/x`
  const seen = stub(on, {
    now: AFTERNOON,
    cwd: sub,
    dirs: [...(a.dirs ?? []), ...(b.dirs ?? []), sub],
    files: { ...a.files, ...b.files, [`${USER}/.buddyos/home`]: `${OTHER}\n` },
  })
  await startAndSettle($, seen)
  await measure($, 50)
  await pressBand($, 'desktop', 'handoff')
  await seen.clock.settle()
  expect(seen.submitted[0]).toContain(`${HOME}/100_Todo/handoffs/2026-10-30-1759_x.md`)
})

test('交接：只有 000_Agent/、沒有身分牌的資料夾不算家 → 照地址卡放 B', async ($, on) => {
  const b = agentHome(OTHER)
  const fake = '/work/fake'
  const seen = stub(on, {
    now: AFTERNOON,
    cwd: fake,
    dirs: [...(b.dirs ?? []), fake, `${fake}/000_Agent`],
    files: { ...b.files, [`${USER}/.buddyos/home`]: `${OTHER}\n` },
  })
  await startAndSettle($, seen)
  await measure($, 50)
  await pressBand($, 'terminal', 'handoff')
  await seen.clock.settle()
  expect(seen.submitted[0]).toContain(`${OTHER}/100_Todo/handoffs/2026-10-30-1759_fake.md`)
})

test('交接：取消交接回到可以再按；交接檔沒寫出來跳失敗 toast', async ($, on) => {
  const seen = stub(on, { now: AFTERNOON, cwd: '/work/proj', dirs: ['/work/proj'] })
  await startAndSettle($, seen)
  await measure($, 72)

  await pressBand($, 'desktop', 'handoff')
  await seen.clock.settle()
  await pressBand($, 'desktop', 'cancel')
  const after = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await after.find({ type: 'Text', text: /交接中/ })).toBe(undefined)
  await after.unmount()

  // 再跑一次，這次那一輪結束了檔案卻不在
  await measure($, 20)
  await measure($, 72)
  await pressBand($, 'terminal', 'handoff')
  await seen.clock.settle()
  const asked = seen.submitted[seen.submitted.length - 1]!
  await $.turn.start({ text: asked, turnId: 't2' })
  await $.turn.complete({ answer: '', durationMs: 10, isAborted: false, turnId: 't2', reason: 'answer' })
  await seen.clock.settle()
  expect(seen.toasts.find(t => t.startsWith('交接失敗'))).toContain('找不到交接檔')
})

test('兩個提示同時成立：日記一行、交接一行都在', async ($, on) => {
  const seen = stub(on, agentHome(HOME))
  await startAndSettle($, seen)
  await measure($, 45)
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await ui.find({ key: 'journal-write' })).toBeDefined()
  expect(await ui.find({ key: 'handoff' })).toBeDefined()
  expect(await ui.find({ key: 'journal-card' })).toBeDefined()
  expect(await ui.find({ key: 'handoff-card' })).toBeDefined()
  await ui.unmount()
})

// ───────── Ask_God ─────────

const AG = askGodDir(HOME)

/** 助理資料夾＋ask_god/ 裡的題目檔（名字 → 內容） */
function askGodHome(questions: string[], extra: Record<string, string> = {}, userMd = '- 日記：不要\n'): World {
  const world = agentHome(HOME, userMd)
  const files: Record<string, string> = { ...world.files, ...extra }
  for (const name of questions) files[`${AG}/${name}`] = '---\ntitle: x\n---\n'
  return { ...world, dirs: [...(world.dirs ?? []), `${HOME}/100_Todo`, AG], files }
}

const Q1 = '2026-11-05-1030-要不要改範本.md'
const Q2 = '2026-11-06-0900-週報格式.md'

test('Ask_God：檔名、數題、文字、排程判斷', () => {
  expect(AG).toBe(`${HOME}/100_Todo/ask_god`)
  expect(askGodDir('C:\\a\\agent')).toBe('C:\\a\\agent\\100_Todo\\ask_god')
  expect(isQuestionName(Q1)).toBe(true)
  expect(isQuestionName('2026-11-05-1030-.md')).toBe(true)
  expect(isQuestionName('2026-11-05-103-x.md')).toBe(false)
  expect(isQuestionName('2026-11-05-1030-x.txt')).toBe(false)
  expect(isQuestionName('README.md')).toBe(false)
  expect(isQuestionName('FORMAT.md')).toBe(false)
  expect(countQuestions([
    { name: Q1, kind: 'file' },
    { name: Q2, kind: 'file' },
    { name: 'archive', kind: 'dir' },
    { name: '2026-11-05-1030-x.md', kind: 'dir' },
    { name: 'README.md', kind: 'file' },
  ])).toBe(2)
  expect(askGodText(3)).toBe('Ask_God 有 3 題等你回答')
  expect(ASKGOD_CHECK_MS).toBe(5 * MIN)
  expect(isScheduledText('<scheduled-task name="daily-log">…')).toBe(true)
  expect(isScheduledText('  <scheduled-task>')).toBe(true)
  expect(isScheduledText('幫我看 <scheduled-task')).toBe(false)
})

// ───────── Ask_God 面板：解析題目檔 ─────────

/** FORMAT.md 第 4 節的範例 */
const SAMPLE = [
  '---',
  'title: 參考資料清單要不要建',
  'from: buddyos-memory-tidy',
  'asked: 2026-10-31',
  'by:',
  'about: 000_Agent/memory/MEMORY.md',
  'seen:',
  'answered:',
  '---',
  '',
  '# 參考資料清單要不要建',
  '',
  '## 問題',
  '',
  '記憶索引裡有 12 行是參考資料，越來越長；要不要搬到另一份清單？',
  '',
  '## 選項',
  '',
  '- A：建參考資料清單，索引只留一行指過去',
  '- B：先照舊掛在索引',
  '',
  '## 我推',
  '',
  'A：開場要讀的索引會變短，參考資料一份一句話也比較好找。',
  '',
].join('\n')

test('Ask_God 解析：FORMAT.md 範例 → 標題、問題、選項、推薦、理由', () => {
  expect(parseQuestion(SAMPLE, '2026-10-31-1700-參考資料清單要不要建.md')).toEqual({
    title: '參考資料清單要不要建',
    question: '記憶索引裡有 12 行是參考資料，越來越長；要不要搬到另一份清單？',
    options: [
      { letter: 'A', text: '建參考資料清單，索引只留一行指過去' },
      { letter: 'B', text: '先照舊掛在索引' },
    ],
    recommend: 'A',
    reason: '開場要讀的索引會變短，參考資料一份一句話也比較好找。',
  })
  // Windows 換行一樣
  expect(parseQuestion(SAMPLE.replace(/\n/g, '\r\n')).options.length).toBe(2)
  expect(answerText('參考資料清單要不要建', 'B')).toBe('Ask_God：參考資料清單要不要建 選 B')
})

test('Ask_God 解析：手寫的變化（「A，」「推 A：」「- A：A：」、半形冒號、引號標題、三個選項）', () => {
  expect(parseOptions('- A：A：收成一頁\n- B：B：先不收\n')).toEqual([
    { letter: 'A', text: '收成一頁' },
    { letter: 'B', text: '先不收' },
  ])
  expect(parseOptions('- A: one\n* b. two\n- C、three\n不是選項\n- A：重複的不要')).toEqual([
    { letter: 'A', text: 'one' },
    { letter: 'B', text: 'two' },
    { letter: 'C', text: 'three' },
  ])
  const abc = parseOptions('- A：x\n- B：y\n- C：z')
  expect(parseRecommend('A，Amy 明確在等你驗', abc)).toEqual({ recommend: 'A', reason: 'Amy 明確在等你驗' })
  expect(parseRecommend('推 B：比較省事', abc)).toEqual({ recommend: 'B', reason: '比較省事' })
  expect(parseRecommend('我推 C：第三個', abc)).toEqual({ recommend: 'C', reason: '第三個' })
  expect(parseRecommend('B', abc)).toEqual({ recommend: 'B', reason: '' })
  // 開頭不是選項字母（Amy 的 A 不算）、字母不在選項裡 → 不標推薦，整段當理由
  expect(parseRecommend('Amy 說都可以', abc)).toEqual({ recommend: undefined, reason: 'Amy 說都可以' })
  expect(parseRecommend('D：沒有這個', abc)).toEqual({ recommend: undefined, reason: 'D：沒有這個' })
  expect(parseRecommend('照建議封存：重整已經做完', abc)).toEqual({ recommend: undefined, reason: '照建議封存：重整已經做完' })
  expect(parseRecommend('', abc)).toEqual({ recommend: undefined, reason: '' })

  const quoted = parseQuestion('---\ntitle: "要不要改: 範本"\n---\n\n## 問題\n\n要嗎？\n第二行\n\n## 選項\n\n- A: 要\n- B: 不要\n\n## 我推\n\nB，先不動\n')
  expect(quoted.title).toBe('要不要改: 範本')
  expect(quoted.question).toBe('要嗎？\n第二行')
  expect(quoted.recommend).toBe('B')
  expect(quoted.reason).toBe('先不動')
})

test('Ask_God 解析：我推開頭的字母後面接全形句號、分號、驚嘆號、問號也認得；英文單字開頭不算', () => {
  const abc = parseOptions('- A：x\n- B：y\n- C：z')
  expect(parseRecommend('A。現在沒有數字，先照舊', abc)).toEqual({ recommend: 'A', reason: '現在沒有數字，先照舊' })
  expect(parseRecommend('B；理由是比較省事', abc)).toEqual({ recommend: 'B', reason: '理由是比較省事' })
  expect(parseRecommend('B;半形分號', abc)).toEqual({ recommend: 'B', reason: '半形分號' })
  expect(parseRecommend('C！一定要', abc)).toEqual({ recommend: 'C', reason: '一定要' })
  expect(parseRecommend('A? 不太確定', abc)).toEqual({ recommend: 'A', reason: '不太確定' })
  expect(parseRecommend('我推 A。先這樣', abc)).toEqual({ recommend: 'A', reason: '先這樣' })
  expect(parseRecommend('推（B）。括號', abc)).toEqual({ recommend: 'B', reason: '括號' })
  // 英文單字開頭不是推那個字母
  expect(parseRecommend('Apple 比較好', abc)).toEqual({ recommend: undefined, reason: 'Apple 比較好' })
  expect(parseRecommend('Both。都可以', abc)).toEqual({ recommend: undefined, reason: 'Both。都可以' })
  expect(parseRecommend('C3PO。不是選項', abc)).toEqual({ recommend: undefined, reason: 'C3PO。不是選項' })
  const full = parseQuestion(SAMPLE.replace('A：開場要讀', 'A。開場要讀'))
  expect(full.recommend).toBe('A')
  expect(full.reason).toBe('開場要讀的索引會變短，參考資料一份一句話也比較好找。')
})

test('Ask_God 面板的純函式：選單選項、實際生效的選擇（沒動過用推薦）、已選的題合成多行、還沒選的不算、重讀後丟掉不在的題', () => {
  const items = [
    { name: Q1, title: '要不要改範本', options: parseOptions('- A：要\n- B：不要'), recommend: 'B' },
    { name: Q2, title: '週報格式', options: parseOptions('- A：x\n- B：y\n- C：z'), recommend: undefined },
    { name: '2026-11-07-1200-第三題.md', title: '第三題', options: parseOptions('- A：x\n- B：y'), recommend: 'A' },
  ]
  expect(ASKGOD_NONE, '「還沒選」的值不是字母').toBe('-')
  expect(selectOptions(items[0]!)).toEqual([
    { value: '-', label: '還沒選' },
    { value: 'A', label: 'A' },
    { value: 'B', label: 'B（推薦）' },
  ])
  expect(selectOptions(items[1]!).map(o => o.label)).toEqual(['還沒選', 'A', 'B', 'C'])
  expect(sendAllLabel(0)).toBe('全部送出（已選 0 題）')
  expect(sendAllLabel(2)).toBe('全部送出（已選 2 題）')

  const Q3 = '2026-11-07-1200-第三題.md'
  // 實際生效的選擇：有推薦沒動過 → 推薦；沒推薦沒動過 → 還沒選
  expect(effectivePick(items[0]!, {})).toBe('B')
  expect(effectivePick(items[1]!, {})).toBe(undefined)
  expect(effectivePick(items[2]!, {})).toBe('A')
  // 明確改成別的 → 用明確的；明確改回「還沒選」→ 不算已選（不會跳回推薦）
  expect(effectivePick(items[0]!, { [Q1]: 'A' })).toBe('A')
  expect(effectivePick(items[0]!, { [Q1]: '-' })).toBe(undefined)
  expect(effectivePick(items[1]!, { [Q2]: 'C' })).toBe('C')
  expect(effectivePick(items[1]!, { [Q2]: '-' })).toBe(undefined)
  // 明確選的字母已經不是選項 → 當成沒動過（有推薦回推薦、沒推薦還沒選）；別題的選擇不影響這題
  expect(effectivePick(items[0]!, { [Q1]: 'C' })).toBe('B')
  expect(effectivePick(items[1]!, { [Q2]: 'Z' })).toBe(undefined)
  expect(effectivePick(items[0]!, { [Q3]: 'B' })).toBe('B')
  // 推薦的字母不在選項裡（解析保證不會，保險）→ 還沒選
  expect(effectivePick({ ...items[1]!, recommend: 'Z' }, {})).toBe(undefined)

  // 都沒動過：有推薦的兩題照推薦各一行，沒推薦的那題不在裡面（全部送出會送這兩行）
  const untouched = answerLines(items, {})
  expect(untouched).toEqual([
    { name: Q1, letter: 'B', text: 'Ask_God：要不要改範本 選 B' },
    { name: Q3, letter: 'A', text: 'Ask_God：第三題 選 A' },
  ])
  expect(answersText(untouched)).toBe('Ask_God：要不要改範本 選 B\nAsk_God：第三題 選 A')
  expect(answersText([])).toBe('')
  expect(untouched[0]?.text).toBe(answerText('要不要改範本', 'B'))
  // 明確選的跟沒動過的混在一起：Q1 改成 A、Q2 選 C、第三題沒動過（照推薦 A）→ 照題目順序、一題一行
  const picks = { [Q2]: 'C', [Q1]: 'A' }
  const lines = answerLines(items, picks)
  expect(lines).toEqual([
    { name: Q1, letter: 'A', text: 'Ask_God：要不要改範本 選 A' },
    { name: Q2, letter: 'C', text: 'Ask_God：週報格式 選 C' },
    { name: Q3, letter: 'A', text: 'Ask_God：第三題 選 A' },
  ])
  expect(answersText(lines)).toBe('Ask_God：要不要改範本 選 A\nAsk_God：週報格式 選 C\nAsk_God：第三題 選 A')
  // 只看某一題（送出這題、複製）
  expect(answerLines(items, picks, [Q1])).toEqual([{ name: Q1, letter: 'A', text: 'Ask_God：要不要改範本 選 A' }])
  expect(answerLines(items, {}, [Q2]), '沒推薦、沒動過：還沒選').toEqual([])
  expect(answerLines(items, {}, [Q3]), '沒動過：照推薦').toEqual([{ name: Q3, letter: 'A', text: 'Ask_God：第三題 選 A' }])
  // 明確改回「還沒選」的題不送（有推薦也不送）；全部都改回還沒選 → 一行都沒有
  expect(answerLines(items, { [Q1]: '-' })).toEqual([{ name: Q3, letter: 'A', text: 'Ask_God：第三題 選 A' }])
  expect(answerLines(items, { [Q1]: '-', [Q2]: '-', [Q3]: '-' })).toEqual([])
  // 重讀：不在的題、字母已經不是選項的 → 丟掉；明確的「還沒選」只要題目還在就留著
  expect(prunePicks({ [Q1]: 'B', [Q2]: 'C', '2026-01-01-0000-不見了.md': 'A' }, [items[0]!, { ...items[1]!, options: parseOptions('- A：x\n- B：y') }]))
    .toEqual({ [Q1]: 'B' })
  expect(prunePicks({ [Q1]: '-', [Q2]: '-', '2026-01-01-0000-不見了.md': '-' }, [items[0]!, items[1]!]))
    .toEqual({ [Q1]: '-', [Q2]: '-' })
  expect(prunePicks({ [Q1]: 'B' }, [])).toEqual({})

  // 已送出的題：不算已選、不會再送；選單顯示（effectivePick）不受影響
  const sent = { [Q1]: 'A' }
  expect(sentPick(items[0]!, sent)).toBe('A')
  expect(sentPick(items[1]!, sent), '沒送過').toBe(undefined)
  expect(sentPick(items[0]!, { [Q1]: 'Z' }), '送出的字母已經不是選項 → 不算已送出').toBe(undefined)
  expect(pendingPick(items[0]!, {}, sent), '已送出：不算已選').toBe(undefined)
  expect(pendingPick(items[0]!, { [Q1]: 'B' }, sent), '已送出：明確選了別的也不算').toBe(undefined)
  expect(pendingPick(items[0]!, {}, {}), '沒送過：照推薦').toBe('B')
  expect(pendingPick(items[1]!, { [Q2]: 'C' }, sent), '別題已送出不影響這題').toBe('C')
  expect(answerLines(items, {}, undefined, sent)).toEqual([{ name: Q3, letter: 'A', text: 'Ask_God：第三題 選 A' }])
  expect(answerLines(items, {}, [Q1], sent), '已送出的題單獨送也送不了').toEqual([])
  expect(answerLines(items, {}, undefined, { [Q1]: 'A', [Q3]: 'A' })).toEqual([])
  expect(sentText('B')).toBe('已送出：B，處理中')
  // 重讀：題目被收走、字母已經不是選項 → 已送出的記錄丟掉
  expect(pruneSent({ [Q1]: 'A', [Q2]: 'C', '2026-01-01-0000-不見了.md': 'A' }, [items[0]!, { ...items[1]!, options: parseOptions('- A：x\n- B：y') }]))
    .toEqual({ [Q1]: 'A' })
  expect(pruneSent(sent, [])).toEqual({})
  // 全部送出但沒有可送的：有題已送出 → 說都送出了；沒有 → 說還沒選
  expect(nothingToSendText(items, sent)).toBe('沒有可以送的題：已選的都送出了，助理處理中；要改答案先按那題的「重選」')
  expect(nothingToSendText(items, {})).toBe('還沒選任何一題，先在各題的選單選好再送')
})

test('Ask_God 解析：讀不出來不報錯，至少有標題', () => {
  // 沒有檔頭 title → 用 # 標題；再沒有 → 用檔名去掉時間
  expect(parseQuestion('# 從標題來\n\n隨便寫').title).toBe('從標題來')
  expect(parseQuestion('隨便寫的', Q1).title).toBe('要不要改範本')
  expect(parseQuestion('', Q2)).toEqual({ title: '週報格式', question: '', options: [], recommend: undefined, reason: '' })
  // 檔頭沒收尾、亂碼
  expect(parseQuestion('---\ntitle: 壞掉\n沒有收尾', Q1).title).toBe('要不要改範本')
  expect(parseQuestion('\u0000\u0001', Q1).options).toEqual([])
  expect(titleFromName('2026-11-05-1030-要不要改範本.md')).toBe('要不要改範本')
  expect(questionNames([
    { name: Q2, kind: 'file' },
    { name: Q1, kind: 'file' },
    { name: 'archive', kind: 'dir' },
    { name: 'README.md', kind: 'file' },
  ])).toEqual([Q1, Q2])
})

for (const surface of SURFACES) {
  test(`Ask_God：有沒答的題 → 「Ask_God 有 N 題等你回答」＋「開啟」，按了開右側面板、不送出（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...askGodHome([Q1, Q2]), now: AFTERNOON })
    await startAndSettle($, seen)

    const ui = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect((await ui.find({ type: 'Text', text: /Ask_God 有/ }))?.text).toBe('Ask_God 有 2 題等你回答')
    const button = await ui.find({ key: 'askgod-open' })
    expect(button?.props.label).toBe('開啟')
    expect(await ui.find({ key: 'askgod-answer' }), '舊的「回答」不在了').toBe(undefined)
    expect((await ui.findAll({ type: 'Button' })).length, '只有一顆按鈕').toBe(1)
    expect(await ui.find({ text: 'engine' }), '下面的東西還在').toBeDefined()
    await ui.unmount()

    await pressBand($, surface, 'askgod-open')
    await seen.clock.settle()
    expect(askGodOpened(seen.opened)).toEqual(['askgod'])
    expect(seen.submitted, '不再直接送出 Ask_God').toEqual([])
    const after = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    expect(await after.find({ key: 'askgod-open' }), '按了那行還在（題目還沒答）').toBeDefined()
    await after.unmount()
  })
}

test('Ask_God：0 題（只有 archive/ 裡的、README）不顯示', async ($, on) => {
  const seen = stub(on, askGodHome([], { [`${AG}/archive/${Q1}`]: 'written_back: no\n', [`${AG}/README.md`]: 'x' }))
  await startAndSettle($, seen)
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await ui.find({ key: 'askgod-open' })).toBe(undefined)
  expect(await ui.find({ text: 'engine' })).toBeDefined()
  await ui.unmount()
  expect(seen.toasts).toEqual([])
})

test('Ask_God：沒有 ask_god 資料夾、找不到家 → 不顯示、不報錯', async ($, on) => {
  const seen = stub(on, { ...agentHome(HOME), now: AFTERNOON })
  await startAndSettle($, seen)
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await ui.find({ key: 'askgod-open' })).toBe(undefined)
  await ui.unmount()

  const other = await $.ui.mount({ plugin: PLUGIN, surface: 'terminal', ...BAND })
  expect(await other.find({ key: 'askgod-open' })).toBe(undefined)
  await other.unmount()
  expect(seen.toasts).toEqual([])
})

test('Ask_God：在專案資料夾開對話，地址卡指到家 → 照樣數家裡的題', async ($, on) => {
  const world = askGodHome([Q1], { [`${USER}/.buddyos/home`]: `${HOME}\n` })
  const seen = stub(on, { ...world, now: AFTERNOON, cwd: '/work/proj', dirs: [...(world.dirs ?? []), '/work/proj'] })
  await startAndSettle($, seen)
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect((await ui.find({ type: 'Text', text: /Ask_God 有/ }))?.text).toBe('Ask_God 有 1 題等你回答')
  await ui.unmount()
})

test('Ask_God：新增題目，5 分鐘後重數就出現；答完那一輪結束就收起', async ($, on) => {
  const seen = stub(on, { ...askGodHome([]), now: AFTERNOON })
  await startAndSettle($, seen)
  const none = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await none.find({ key: 'askgod-open' })).toBe(undefined)
  await none.unmount()

  seen.files.set(`${AG}/${Q1}`, 'x')
  await seen.clock.advance(6 * MIN)
  await seen.clock.settle()
  const shown = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect((await shown.find({ type: 'Text', text: /Ask_God 有/ }))?.text).toBe('Ask_God 有 1 題等你回答')
  await shown.unmount()

  // 答了：題目搬進 archive/
  seen.files.delete(`${AG}/${Q1}`)
  seen.files.set(`${AG}/archive/${Q1}`, 'x')
  await $.turn.complete({ answer: '記好了', durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer' })
  await seen.clock.settle()
  const gone = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await gone.find({ key: 'askgod-open' })).toBe(undefined)
  await gone.unmount()
})

test('Ask_God：排程自己跑的對話（第一則開頭 <scheduled-task）不顯示，之後重數也不出現', async ($, on) => {
  const seen = stub(on, { ...askGodHome([Q1]), now: AFTERNOON })
  await startAndSettle($, seen)
  await $.turn.start({ text: '<scheduled-task name="daily-log-bb">跑每小時日誌</scheduled-task>', turnId: 't1' })
  await seen.clock.settle()
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await ui.find({ key: 'askgod-open' })).toBe(undefined)
  await ui.unmount()

  await $.turn.complete({ answer: '', durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer' })
  await seen.clock.advance(6 * MIN)
  await seen.clock.settle()
  const later = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await later.find({ key: 'askgod-open' })).toBe(undefined)
  await later.unmount()
})

test('Ask_God：一般對話第一則不是排程 → 照常顯示', async ($, on) => {
  const seen = stub(on, { ...askGodHome([Q1]), now: AFTERNOON })
  await startAndSettle($, seen)
  await $.turn.start({ text: '早安', turnId: 't1' })
  await $.turn.start({ text: '<scheduled-task 貼上來的字', turnId: 't2' })
  const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...BAND })
  expect(await ui.find({ key: 'askgod-open' })).toBeDefined()
  await ui.unmount()
})

test('三個提示同時成立：日記、Ask_God、交接照順序各一行', async ($, on) => {
  const seen = stub(on, askGodHome([Q1, Q2], {}, '- 日記：要\n'))
  await startAndSettle($, seen)
  await measure($, 45)
  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ plugin: PLUGIN, surface, ...BAND })
    const buttons = (await ui.findAll({ type: 'Button' })).map(b => b.key)
    expect(buttons).toEqual(['journal-write', 'journal-dismiss', 'askgod-open', 'handoff'])
    if (surface === 'desktop') expect(await ui.find({ key: 'askgod-card' })).toBeDefined()
    await ui.unmount()
  }
})

// ───────── Ask_God 右側面板 ─────────

const PANE = {
  component: 'Pane',
  requestId: 'askgod',
  props: {
    title: 'Ask_God',
    isFocused: false,
    bodyColumns: 40,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 30 },
    view: {},
  },
} as const

const BROKEN = '2026-11-07-1200-讀不出來的題.md'

/** 兩題好的（Q1 用 FORMAT 範例、Q2 推 B）＋一題沒有選項的 */
function paneHome(): World {
  const world = askGodHome([])
  const q2 = SAMPLE
    .replace('title: 參考資料清單要不要建', 'title: 週報格式')
    .replace('# 參考資料清單要不要建', '# 週報格式')
    .replace('A：開場要讀', 'B，開場要讀')
  return {
    ...world,
    files: {
      ...world.files,
      [`${AG}/${Q1}`]: SAMPLE,
      [`${AG}/${Q2}`]: q2,
      [`${AG}/${BROKEN}`]: '---\ntitle: 讀不出來的題\n---\n\n隨便寫，沒有選項\n',
      [`${AG}/archive/2026-11-01-0900-答過的.md`]: SAMPLE,
    },
  }
}

/** 第 i 題（從 0 算）的「已送出：<字母>，處理中」那行；那題沒有已送出（沒有「重選」）回 undefined */
async function sentLine(
  pane: { findAll(query: { type: 'Button' | 'Text' }): Promise<ReadonlyArray<{ key?: unknown, text?: unknown }>> },
  i: number,
): Promise<string | undefined> {
  const reselects = (await pane.findAll({ type: 'Button' })).map(b => String(b.key)).filter(k => k.endsWith('-reselect'))
  const at = reselects.indexOf(`askgod-q${i}-reselect`)
  if (at < 0) return undefined

  return (await pane.findAll({ type: 'Text' })).map(t => String(t.text)).filter(t => t.startsWith('已送出'))[at]
}

for (const surface of SURFACES) {
  test(`Ask_God 面板：一題一塊（標題、問題、選項、推薦、理由），讀不出的叫人開檔（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)

    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    const texts = (await pane.findAll({ type: 'Text' })).map(t => t.text)
    expect(texts).toContain('1. 參考資料清單要不要建')
    expect(texts).toContain('記憶索引裡有 12 行是參考資料，越來越長；要不要搬到另一份清單？')
    expect(texts).toContain('A：建參考資料清單，索引只留一行指過去（推薦）')
    expect(texts).toContain('B：先照舊掛在索引')
    expect(texts).toContain('我推 A 的理由：開場要讀的索引會變短，參考資料一份一句話也比較好找。')
    expect(texts).toContain('2. 週報格式')
    expect(texts).toContain('B：先照舊掛在索引（推薦）')
    expect(texts).toContain('3. 讀不出來的題')
    expect(texts).toContain(`這題讀不出選項，請開檔看：${AG}/${BROKEN}`)
    expect(texts.some(t => t.includes('答過的')), 'archive/ 裡的不列').toBe(false)
    // 選項下面沒有按鈕了；每題一個選單＋「送出這題」「複製」，最上面一顆「全部送出」；讀不出的那題沒有選單和按鈕
    expect(await pane.find({ key: 'askgod-q0-pick-A' }), '舊的「選這個」不在了').toBe(undefined)
    expect(await pane.find({ key: 'askgod-q0-copy-A' }), '舊的每個選項「複製」不在了').toBe(undefined)
    const select = await pane.find({ key: 'askgod-q0-select' })
    expect(select?.props.value, '預設選在推薦').toBe('A')
    expect(select?.props.options).toEqual([
      { value: '-', label: '還沒選' },
      { value: 'A', label: 'A（推薦）' },
      { value: 'B', label: 'B' },
      { value: '+', label: '其他（自己寫）' },
    ])
    expect(await pane.findAll({ type: 'Input' }), '沒選「其他」：沒有輸入框').toEqual([])
    expect((await pane.find({ key: 'askgod-q1-select' }))?.props.value, '第二題推 B').toBe('B')
    expect(await pane.find({ key: 'askgod-q2-select' })).toBe(undefined)
    expect((await pane.findAll({ type: 'Select' })).length).toBe(2)
    expect((await pane.find({ key: 'askgod-q0-send' }))?.props.label).toBe('送出這題')
    expect((await pane.find({ key: 'askgod-q0-copy' }))?.props.label).toBe('複製')
    expect((await pane.find({ key: 'askgod-send-all' }))?.props.label, '一開面板 N＝有推薦的題數').toBe('全部送出（已選 2 題）')
    expect((await pane.findAll({ type: 'Button' })).map(b => b.key)).toEqual([
      'askgod-send-all', 'askgod-q0-send', 'askgod-q0-copy', 'askgod-q1-send', 'askgod-q1-copy', 'askgod-send-all-bottom',
    ])
    expect((await pane.find({ key: 'askgod-send-all-bottom' }))?.props.label, '最下面那顆題數一樣').toBe('全部送出（已選 2 題）')
    expect(await pane.find({ key: 'askgod-q0-reselect' }), '還沒送出：沒有「重選」').toBe(undefined)
    await pane.unmount()
    expect(seen.toasts).toEqual([])
    expect(seen.submitted).toEqual([])
  })

  test(`Ask_God 面板：在選單選了不送出，只記下來、題數跟著變，可以改、可以改回還沒選（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)

    // 第二題（週報格式）推 B：改成 A
    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    await pane.select({ key: 'askgod-q1-select', value: 'A' })
    await pane.unmount()
    await seen.clock.settle()
    expect(seen.submitted, '選了不送出').toEqual([])
    expect(seen.toasts).toEqual([])

    const picked = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await picked.find({ key: 'askgod-q1-select' }))?.props.value, '明確選的優先').toBe('A')
    expect((await picked.find({ key: 'askgod-q0-select' }))?.props.value, '沒動過的照推薦').toBe('A')
    expect((await picked.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 2 題）')
    // 手動改回「還沒選」：要記住，重畫、重讀題目都不能跳回推薦
    await picked.select({ key: 'askgod-q1-select', value: '-' })
    await picked.unmount()

    const cleared = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await cleared.find({ key: 'askgod-q1-select' }))?.props.value, '手動改回還沒選，不跳回推薦').toBe('-')
    expect((await cleared.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 1 題）')
    await cleared.unmount()
    await seen.clock.advance(6 * MIN)
    await seen.clock.settle()
    await $.turn.complete({ answer: '好', durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer' })
    await seen.clock.settle()
    const reread = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await reread.find({ key: 'askgod-q1-select' }))?.props.value, '重讀題目後還是還沒選').toBe('-')
    expect((await reread.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 1 題）')
    // 再選回推薦的 B
    await reread.select({ key: 'askgod-q1-select', value: 'B' })
    await reread.unmount()
    const again = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await again.find({ key: 'askgod-q1-select' }))?.props.value).toBe('B')
    expect((await again.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 2 題）')
    await again.unmount()
    await seen.clock.settle()
    expect(seen.submitted).toEqual([])
  })

  test(`Ask_God 面板：都沒動過 → 有推薦的題照推薦算已選，「複製」「全部送出」照推薦；沒推薦的題還沒選、不送（${surface}）`, async ($, on) => {
    const world = paneHome()
    const q3 = '2026-11-06-1000-沒推薦的題.md'
    const noRecommend = SAMPLE
      .replace('title: 參考資料清單要不要建', 'title: 沒推薦的題')
      .replace('A：開場要讀', '都可以，開場要讀')
    expect(parseQuestion(noRecommend).recommend, '這題看不出推哪個').toBe(undefined)
    expect(parseQuestion(noRecommend).options.length).toBe(2)
    const seen = stub(on, { ...world, now: AFTERNOON, files: { ...world.files, [`${AG}/${q3}`]: noRecommend } })
    await startAndSettle($, seen)

    // 順序：Q1（q0，推 A）、Q2 週報格式（q1，推 B）、沒推薦的題（q2）、讀不出來的（q3）
    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await pane.find({ key: 'askgod-q0-select' }))?.props.value).toBe('A')
    expect((await pane.find({ key: 'askgod-q1-select' }))?.props.value).toBe('B')
    expect((await pane.find({ key: 'askgod-q2-select' }))?.props.value, '沒推薦：還沒選').toBe('-')
    expect((await pane.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 2 題）')
    await pane.press({ key: 'askgod-q2-send' })
    await pane.press({ key: 'askgod-q1-copy' })
    await pane.press({ key: 'askgod-send-all' })
    await pane.unmount()
    await seen.clock.settle()
    expect(seen.copied).toEqual(['Ask_God：週報格式 選 B'])
    expect(seen.toasts).toEqual(['這題還沒選，先在選單選一個', '已複製：Ask_God：週報格式 選 B'])
    expect(seen.submitted, '沒動過的兩題照推薦送出，沒推薦的不送').toEqual([
      'Ask_God：參考資料清單要不要建 選 A\nAsk_God：週報格式 選 B',
    ])

    // 送出後那兩題標「已送出」、鎖住（題還沒收走前再按不會重送）；沒推薦的那題照舊可選
    const after = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await after.find({ key: 'askgod-q0-select' })).toBe(undefined)
    expect(await after.find({ key: 'askgod-q1-select' })).toBe(undefined)
    expect((await after.find({ key: 'askgod-q2-select' }))?.props.value).toBe('-')
    expect(await sentLine(after, 0)).toBe('已送出：A，處理中')
    expect(await sentLine(after, 1)).toBe('已送出：B，處理中')
    expect((await after.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 0 題）')
    await after.press({ key: 'askgod-send-all' })
    await after.unmount()
    await seen.clock.settle()
    expect(seen.submitted.length).toBe(1)
    expect(seen.toasts.at(-1)).toBe('沒有可以送的題：已選的都送出了，助理處理中；要改答案先按那題的「重選」')
  })

  test(`Ask_God 面板：「送出這題」只送那一題那一句，送完那題標已送出並鎖住、別題的留著（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)

    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    // 第一題改成 B（推的是 A）；第二題沒動過（推 B）直接按「送出這題」
    await pane.select({ key: 'askgod-q0-select', value: 'B' })
    await pane.press({ key: 'askgod-q1-send' })
    await pane.unmount()
    await seen.clock.settle()
    expect(seen.submitted, '沒動過照推薦送').toEqual(['Ask_God：週報格式 選 B'])
    expect(seen.copied).toEqual([])

    const after = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    // 送出的那題：選單、「送出這題」「複製」收起來，改成「已送出：B，處理中」＋「重選」；選項全文照列，送出的那個前面加 ✓
    expect(await after.find({ key: 'askgod-q1-select' }), '選單收起來').toBe(undefined)
    expect(await after.find({ key: 'askgod-q1-send' }), '「送出這題」收起來').toBe(undefined)
    expect(await after.find({ key: 'askgod-q1-copy' }), '「複製」收起來').toBe(undefined)
    expect(await sentLine(after, 1)).toBe('已送出：B，處理中')
    expect((await after.find({ key: 'askgod-q1-reselect' }))?.props.label).toBe('重選')
    const texts = (await after.findAll({ type: 'Text' })).map(t => t.text)
    expect(texts, '已送出的選項加 ✓，推薦標示照舊').toContain('✓ B：先照舊掛在索引（推薦）')
    expect(texts, '同一題沒送出的選項照舊').toContain('A：建參考資料清單，索引只留一行指過去')
    expect(texts.filter(t => t.startsWith('✓')).length, '只有送出的那個選項有 ✓').toBe(1)
    expect((await after.find({ key: 'askgod-q0-select' }))?.props.value, '沒送的留著').toBe('B')
    expect(await after.find({ key: 'askgod-q0-reselect' })).toBe(undefined)
    // N 少一題（上下兩顆一樣）；再按全部送出只送沒送過的那題
    expect((await after.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 1 題）')
    expect((await after.find({ key: 'askgod-send-all-bottom' }))?.props.label).toBe('全部送出（已選 1 題）')
    expect((await after.findAll({ type: 'Button' })).map(b => b.key)).toEqual([
      'askgod-send-all', 'askgod-q0-send', 'askgod-q0-copy', 'askgod-q1-reselect', 'askgod-send-all-bottom',
    ])
    await after.press({ key: 'askgod-send-all' })
    await after.unmount()
    await seen.clock.settle()
    expect(seen.submitted, '已送出的不會再送').toEqual(['Ask_God：週報格式 選 B', 'Ask_God：參考資料清單要不要建 選 B'])

    // 重讀題目（5 分鐘、那一輪結束）：題還在 → 已送出照舊鎖著
    await seen.clock.advance(6 * MIN)
    await seen.clock.settle()
    const still = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await sentLine(still, 0)).toBe('已送出：B，處理中')
    expect(await sentLine(still, 1)).toBe('已送出：B，處理中')
    expect((await still.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 0 題）')
    await still.unmount()
  })

  test(`Ask_God 面板：已送出按「重選」→ 解鎖、選單是送出時的字母（不跳回推薦或還沒選），可以改了再送（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)

    // 第一題推 A，改成 B 送出
    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    await pane.select({ key: 'askgod-q0-select', value: 'B' })
    await pane.press({ key: 'askgod-q0-send' })
    await pane.unmount()
    await seen.clock.settle()
    expect(seen.submitted).toEqual(['Ask_God：參考資料清單要不要建 選 B'])

    const locked = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await locked.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 1 題）')
    await locked.press({ key: 'askgod-q0-reselect' })
    await locked.unmount()

    const open = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await sentLine(open, 0), '已送出那行不見了').toBe(undefined)
    expect(await open.find({ key: 'askgod-q0-reselect' })).toBe(undefined)
    expect((await open.find({ key: 'askgod-q0-select' }))?.props.value, '回到送出時的 B，不是推薦的 A').toBe('B')
    expect((await open.find({ key: 'askgod-q0-send' }))?.props.label).toBe('送出這題')
    expect((await open.find({ key: 'askgod-q0-copy' }))?.props.label).toBe('複製')
    expect((await open.findAll({ type: 'Text' })).some(t => t.text.startsWith('✓')), '✓ 拿掉').toBe(false)
    expect((await open.find({ key: 'askgod-send-all' }))?.props.label, '又算已選').toBe('全部送出（已選 2 題）')
    // 改成 A 再送一次
    await open.select({ key: 'askgod-q0-select', value: 'A' })
    await open.press({ key: 'askgod-q0-send' })
    await open.unmount()
    await seen.clock.settle()
    expect(seen.submitted).toEqual(['Ask_God：參考資料清單要不要建 選 B', 'Ask_God：參考資料清單要不要建 選 A'])
    const again = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await sentLine(again, 0)).toBe('已送出：A，處理中')
    await again.unmount()
    expect(seen.toasts).toEqual([])
  })

  test(`Ask_God 面板：最下面那顆「全部送出」跟最上面的同一個行為；全部都已送出再按 → 提醒沒有可送的（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)

    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    await pane.press({ key: 'askgod-send-all-bottom' })
    await pane.unmount()
    await seen.clock.settle()
    expect(seen.submitted).toEqual(['Ask_God：參考資料清單要不要建 選 A\nAsk_God：週報格式 選 B'])

    const after = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await after.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 0 題）')
    expect((await after.find({ key: 'askgod-send-all-bottom' }))?.props.label).toBe('全部送出（已選 0 題）')
    expect((await after.findAll({ type: 'Button' })).map(b => b.key)).toEqual([
      'askgod-send-all', 'askgod-q0-reselect', 'askgod-q1-reselect', 'askgod-send-all-bottom',
    ])
    await after.press({ key: 'askgod-send-all-bottom' })
    await after.press({ key: 'askgod-send-all' })
    await after.unmount()
    await seen.clock.settle()
    expect(seen.submitted.length, '不會重送').toBe(1)
    expect(seen.toasts).toEqual([
      '沒有可以送的題：已選的都送出了，助理處理中；要改答案先按那題的「重選」',
      '沒有可以送的題：已選的都送出了，助理處理中；要改答案先按那題的「重選」',
    ])
  })

  for (const world of [{ submitDrop: '現在不能送' }, { submitThrows: '壞了' }] as const) {
    const how = 'submitDrop' in world ? '被擋下' : '失敗'
    test(`Ask_God 面板：送出${how} → 不標已送出，選擇原樣留著（${surface}）`, async ($, on) => {
      const seen = stub(on, { ...paneHome(), now: AFTERNOON, ...world })
      await startAndSettle($, seen)
      const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
      await pane.select({ key: 'askgod-q0-select', value: 'B' })
      await pane.press({ key: 'askgod-q0-send' })
      await pane.press({ key: 'askgod-send-all-bottom' })
      await pane.unmount()
      await seen.clock.settle()
      expect(seen.submitted).toEqual([])
      expect(seen.toasts.length).toBe(2)
      // 丟錯的那種：測試引擎會跳過丟錯的假 hook，錯誤文字是引擎的，所以只對開頭
      expect(seen.toasts[0]?.startsWith('submitDrop' in world
        ? '送出「Ask_God：參考資料清單要不要建 選 B」被擋下：現在不能送'
        : '送出「Ask_God：參考資料清單要不要建 選 B」失敗：')).toBe(true)

      const after = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
      expect(await sentLine(after, 0), '沒標已送出').toBe(undefined)
      expect(await after.find({ key: 'askgod-q0-reselect' })).toBe(undefined)
      expect((await after.find({ key: 'askgod-q0-select' }))?.props.value, '選的 B 還在').toBe('B')
      expect((await after.find({ key: 'askgod-q1-select' }))?.props.value).toBe('B')
      expect((await after.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 2 題）')
      await after.unmount()
    })
  }

  test(`Ask_God 面板：還沒選就按「送出這題」「複製」「全部送出」→ toast 提醒、不送不複製（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)

    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    // 兩題都有推薦：先都手動改回「還沒選」
    await pane.select({ key: 'askgod-q0-select', value: '-' })
    await pane.select({ key: 'askgod-q1-select', value: '-' })
    await pane.press({ key: 'askgod-q0-send' })
    await pane.press({ key: 'askgod-q0-copy' })
    await pane.press({ key: 'askgod-send-all' })
    // 別題選了，這題還是沒選
    await pane.select({ key: 'askgod-q1-select', value: 'A' })
    await pane.press({ key: 'askgod-q0-send' })
    await pane.unmount()
    await seen.clock.settle()
    expect(seen.submitted, '還沒選不送').toEqual([])
    expect(seen.copied).toEqual([])
    expect(seen.toasts).toEqual([
      '這題還沒選，先在選單選一個',
      '這題還沒選，先在選單選一個',
      '還沒選任何一題，先在各題的選單選好再送',
      '這題還沒選，先在選單選一個',
    ])
  })

  test(`Ask_God 面板：「全部送出」把已選的題合成一則、一題一行，沒選的不送，送完標已送出（${surface}）`, async ($, on) => {
    const world = paneHome()
    const q3 = '2026-11-06-1000-第三題.md'
    const seen = stub(on, {
      ...world,
      now: AFTERNOON,
      files: { ...world.files, [`${AG}/${q3}`]: SAMPLE.replace('title: 參考資料清單要不要建', 'title: 第三題') },
    })
    await startAndSettle($, seen)

    // 順序：Q1（q0）、Q2 週報格式（q1）、第三題（q2）、讀不出來的（q3）
    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    // 第三題改成 B（推 A）、週報格式手動改回還沒選、Q1 沒動過（推 A）
    await pane.select({ key: 'askgod-q2-select', value: 'B' })
    await pane.select({ key: 'askgod-q1-select', value: '-' })
    await pane.unmount()
    const ready = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await ready.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 2 題）')
    await ready.press({ key: 'askgod-send-all' })
    await ready.unmount()
    await seen.clock.settle()
    expect(seen.submitted, '沒動過的照推薦、改過的照改的、改回還沒選的不送').toEqual(['Ask_God：參考資料清單要不要建 選 A\nAsk_God：第三題 選 B'])

    const after = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await after.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 0 題）')
    expect(await sentLine(after, 0)).toBe('已送出：A，處理中')
    expect((await after.find({ key: 'askgod-q1-select' }))?.props.value, '沒送的那題照舊還沒選、沒鎖').toBe('-')
    expect(await sentLine(after, 1)).toBe(undefined)
    expect(await sentLine(after, 2)).toBe('已送出：B，處理中')
    // 再按一次：沒有可送的 → 提醒、不再送
    await after.press({ key: 'askgod-send-all' })
    await after.unmount()
    await seen.clock.settle()
    expect(seen.submitted.length).toBe(1)
    expect(seen.toasts).toEqual(['沒有可以送的題：已選的都送出了，助理處理中；要改答案先按那題的「重選」'])
  })

  test(`Ask_God 面板：選了按「複製」放剪貼簿、toast 說成功，不送出、選擇留著（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)

    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    await pane.select({ key: 'askgod-q0-select', value: 'B' })
    await pane.press({ key: 'askgod-q0-copy' })
    await pane.unmount()
    await seen.clock.settle()
    expect(seen.copied).toEqual(['Ask_God：參考資料清單要不要建 選 B'])
    expect(seen.toasts).toEqual(['已複製：Ask_God：參考資料清單要不要建 選 B'])
    expect(seen.submitted, '複製不送出').toEqual([])
    const after = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await after.find({ key: 'askgod-q0-select' }))?.props.value).toBe('B')
    await after.unmount()
  })
}

test('Ask_God 面板：複製失敗 → toast 說失敗和原因', async ($, on) => {
  const seen = stub(on, { ...paneHome(), now: AFTERNOON, copyFails: 'no-clipboard' })
  await startAndSettle($, seen)
  const pane = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  await pane.select({ key: 'askgod-q0-select', value: 'A' })
  await pane.press({ key: 'askgod-q0-copy' })
  await pane.unmount()
  await seen.clock.settle()
  expect(seen.toasts).toEqual(['複製失敗：這台電腦沒有可用的剪貼簿'])
})

test('Ask_God 面板：重讀題目時，已經不在的題的選擇丟掉（同名的題再出現當成沒動過，回到推薦）', async ($, on) => {
  const seen = stub(on, { ...paneHome(), now: AFTERNOON })
  await startAndSettle($, seen)
  const pane = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  // Q1 推 A，改成 B；週報格式推 B，改成 A
  await pane.select({ key: 'askgod-q0-select', value: 'B' })
  await pane.select({ key: 'askgod-q1-select', value: 'A' })
  await pane.unmount()

  // Q1 答了（搬進 archive/），那一輪結束重讀
  seen.files.delete(`${AG}/${Q1}`)
  await $.turn.complete({ answer: '記好了', durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer' })
  await seen.clock.settle()
  const after = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect((await after.find({ key: 'askgod-send-all' }))?.props.label, '只剩週報格式那題的選擇').toBe('全部送出（已選 1 題）')
  expect((await after.find({ key: 'askgod-q0-select' }))?.props.value, '週報格式變成第一題，選擇還在').toBe('A')
  await after.unmount()

  // Q1 又出現：不沿用之前選的 B，當成沒動過 → 回到推薦的 A
  seen.files.set(`${AG}/${Q1}`, SAMPLE)
  await seen.clock.advance(6 * MIN)
  await seen.clock.settle()
  const back = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect((await back.find({ key: 'askgod-q0-select' }))?.props.value, '不沿用之前的 B').toBe('A')
  expect((await back.find({ key: 'askgod-q1-select' }))?.props.value).toBe('A')
  await back.press({ key: 'askgod-send-all' })
  await back.unmount()
  await seen.clock.settle()
  expect(seen.submitted).toEqual(['Ask_God：參考資料清單要不要建 選 A\nAsk_God：週報格式 選 A'])
})

test('Ask_God 面板：已送出的題被收走（那一輪結束重讀時檔不在了）→ 那一塊消失、已送出的記錄丟掉；同名的題再出現當成沒送過', async ($, on) => {
  const seen = stub(on, { ...paneHome(), now: AFTERNOON })
  await startAndSettle($, seen)
  const pane = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  await pane.select({ key: 'askgod-q0-select', value: 'B' })
  await pane.press({ key: 'askgod-send-all' })
  await pane.unmount()
  await seen.clock.settle()
  expect(seen.submitted).toEqual(['Ask_God：參考資料清單要不要建 選 B\nAsk_God：週報格式 選 B'])

  // 助理把 Q1 收走（搬進 archive/），那一輪結束重讀；週報格式還沒收
  seen.files.delete(`${AG}/${Q1}`)
  seen.files.set(`${AG}/archive/${Q1}`, SAMPLE)
  await $.turn.complete({ answer: '記好了', durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer' })
  await seen.clock.settle()
  const after = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  const texts = (await after.findAll({ type: 'Text' })).map(t => t.text)
  expect(texts.some(t => t.includes('參考資料清單要不要建')), '收走的那題整塊不見').toBe(false)
  expect(texts).toContain('1. 週報格式')
  expect(await sentLine(after, 0), '還沒收走的照舊已送出').toBe('已送出：B，處理中')
  await after.unmount()

  // 同名的題又出現：不沿用已送出，也不沿用之前選的 B → 回到推薦的 A、可選可送
  seen.files.set(`${AG}/${Q1}`, SAMPLE)
  await seen.clock.advance(6 * MIN)
  await seen.clock.settle()
  const back = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect(await sentLine(back, 0), '不是已送出').toBe(undefined)
  expect((await back.find({ key: 'askgod-q0-select' }))?.props.value).toBe('A')
  expect(await sentLine(back, 1)).toBe('已送出：B，處理中')
  expect((await back.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 1 題）')
  await back.unmount()
})

test('Ask_God 面板：沒有題 →「目前沒有題目」；5 分鐘後重讀就出現新題；答完那一輪結束就不見', async ($, on) => {
  const seen = stub(on, { ...askGodHome([]), now: AFTERNOON })
  await startAndSettle($, seen)
  const empty = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect((await empty.findAll({ type: 'Text' })).map(t => t.text)).toEqual(['目前沒有題目'])
  expect(await empty.findAll({ type: 'Button' }), '沒有題就沒有「全部送出」').toEqual([])
  await empty.unmount()

  seen.files.set(`${AG}/${Q1}`, SAMPLE)
  await seen.clock.advance(6 * MIN)
  await seen.clock.settle()
  const shown = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect(await shown.find({ type: 'Text', text: '1. 參考資料清單要不要建' })).toBeDefined()
  await shown.unmount()

  seen.files.delete(`${AG}/${Q1}`)
  seen.files.set(`${AG}/archive/${Q1}`, SAMPLE)
  await $.turn.complete({ answer: '記好了', durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer' })
  await seen.clock.settle()
  const gone = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect((await gone.findAll({ type: 'Text' })).map(t => t.text)).toEqual(['目前沒有題目'])
  await gone.unmount()
})

test('Ask_God 面板：排程自己跑的對話 →「目前沒有題目」', async ($, on) => {
  const seen = stub(on, { ...paneHome(), now: AFTERNOON })
  await startAndSettle($, seen)
  await $.turn.start({ text: '<scheduled-task name="daily-log-bb">跑</scheduled-task>', turnId: 't1' })
  await seen.clock.settle()
  const pane = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect((await pane.findAll({ type: 'Text' })).map(t => t.text)).toEqual(['目前沒有題目'])
  await pane.unmount()
})

test('Ask_God 面板：縮成小視窗（widget）只顯示題數', async ($, on) => {
  const seen = stub(on, { ...paneHome(), now: AFTERNOON })
  await startAndSettle($, seen)
  const pane = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE, props: { ...PANE.props, placement: 'widget' } })
  expect((await pane.findAll({ type: 'Text' })).map(t => t.text)).toEqual(['Ask_God 有 3 題等你回答'])
  await pane.unmount()
})

test('Ask_God 面板：題目檔讀不到（權限）→ 只給檔名當標題＋開檔看，不報錯', async ($, on) => {
  const seen = stub(on, { ...askGodHome([Q1]), now: AFTERNOON, unreadable: [`${AG}/${Q1}`] })
  await startAndSettle($, seen)
  const pane = await $.ui.mount({ plugin: PLUGIN, surface: 'terminal', ...PANE })
  const texts = (await pane.findAll({ type: 'Text' })).map(t => t.text)
  expect(texts).toEqual(['1. 要不要改範本', `這題讀不出選項，請開檔看：${AG}/${Q1}`])
  await pane.unmount()
  expect(seen.toasts).toEqual([])
})

// ───────── /askgod 指令 ─────────

/** 人在輸入框打 /askgod 按 Enter */
const TYPED_ASKGOD = {
  command: 'askgod',
  args: '',
  origin: { kind: 'composer' },
  presentation: { isFullscreen: false, columns: 100 },
} as const

test('/askgod：對話開始就註冊，描述是繁中', async ($, on) => {
  const seen = stub(on, { ...askGodHome([]), now: AFTERNOON })
  await startAndSettle($, seen)
  expect(ASKGOD_COMMAND).toBe('askgod')
  // 同一個 plugin 的其他 mod 也可能註冊指令，這裡只核 /askgod 那筆
  expect(seen.registered.filter(r => r.name === 'askgod')).toEqual([{ name: 'askgod', description: '打開 Ask_God 面板（要你回答的問題）' }])
  expect(ASKGOD_COMMAND_DESC).toBe('打開 Ask_God 面板（要你回答的問題）')
})

test('/askgod：沒有題也開面板，面板顯示「目前沒有題目」', async ($, on) => {
  const seen = stub(on, { ...askGodHome([]), now: AFTERNOON })
  await startAndSettle($, seen)
  const ran = await $.command.run(TYPED_ASKGOD)
  await seen.clock.settle()
  expect(askGodOpened(seen.opened)).toEqual(['askgod'])
  expect(ran.text).toBe('已打開 Ask_God 面板（目前沒有題目）')
  expect(seen.submitted, '不送出任何字').toEqual([])
  const pane = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect((await pane.findAll({ type: 'Text' })).map(t => t.text)).toEqual(['目前沒有題目'])
  await pane.unmount()
})

for (const surface of SURFACES) {
  test(`/askgod：開之前先重數，剛加的題馬上在面板裡（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...askGodHome([]), now: AFTERNOON })
    await startAndSettle($, seen)
    // 剛加一題，還沒到 5 分鐘重數
    seen.files.set(`${AG}/${Q1}`, SAMPLE)
    const ran = await $.command.run(TYPED_ASKGOD)
    await seen.clock.settle()
    expect(askGodOpened(seen.opened)).toEqual(['askgod'])
    expect(ran.text).toBe('已打開 Ask_God 面板（1 題）')
    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await pane.find({ type: 'Text', text: '1. 參考資料清單要不要建' })).toBeDefined()
    await pane.unmount()
  })
}

test('/askgod：排程自己跑的對話也開得起來，照現有規則面板顯示「目前沒有題目」', async ($, on) => {
  const seen = stub(on, { ...paneHome(), now: AFTERNOON })
  await startAndSettle($, seen)
  await $.turn.start({ text: '<scheduled-task name="daily-log-bb">跑</scheduled-task>', turnId: 't1' })
  await seen.clock.settle()
  await $.command.run(TYPED_ASKGOD)
  await seen.clock.settle()
  expect(askGodOpened(seen.opened)).toEqual(['askgod'])
  const pane = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect((await pane.findAll({ type: 'Text' })).map(t => t.text)).toEqual(['目前沒有題目'])
  await pane.unmount()
})

// ───────── 舊版 Claude 沒有單選選單（Select）：改用一排選項按鈕 ─────────

test('Ask_God 選項按鈕（純函式）：跟選單同一組選項，生效的那顆實心', () => {
  const item = parseQuestion(SAMPLE)
  expect(choiceButtons(item, 'A')).toEqual([
    { value: '-', label: '○ 還沒選', key: 'none' },
    { value: 'A', label: '● A（推薦）', key: 'A' },
    { value: 'B', label: '○ B', key: 'B' },
  ])
  expect(choiceButtons(item, undefined).map(c => c.label)).toEqual(['● 還沒選', '○ A（推薦）', '○ B'])
  expect(choiceButtons(item, 'B').map(c => c.label)).toEqual(['○ 還沒選', '○ A（推薦）', '● B'])
})

/**
 * 模擬沒有 Select 的畫面：元件表拿掉 Select。這版引擎會把缺的那格補成「畫空白的函式」，
 * 所以面板要靠「畫出來不是 Select」認出來。（那格直接不是函式的更舊版本，這版引擎模擬不出來：
 * 回一個不是函式的 Select 會被引擎拒絕；程式裡另有 typeof 那一道擋。）
 */
function withoutSelect(on: On): void {
  on('ui.resolve', async ($, e, next) => {
    const table = await next(e)
    const { Select: _dropped, ...rest } = table as Record<string, unknown>
    return rest as unknown as typeof table
  })
}

for (const surface of SURFACES) {
  {
    test(`Ask_God 面板沒有選單：畫得出來、預選推薦、按選項只記不送、送得出去、已送出鎖住＋重選（${surface}）`, async ($, on) => {
      withoutSelect(on)
      const seen = stub(on, { ...paneHome(), now: AFTERNOON })
      await startAndSettle($, seen)

      const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
      const texts = (await pane.findAll({ type: 'Text' })).map(t => t.text)
      expect(texts, '整個面板照畫，不是空白').toContain('1. 參考資料清單要不要建')
      expect(texts).toContain('A：建參考資料清單，索引只留一行指過去（推薦）')
      expect((await pane.findAll({ type: 'Select' })).length, '沒有選單').toBe(0)
      expect((await pane.findAll({ type: 'Button' })).map(b => b.key)).toEqual([
        'askgod-send-all',
        'askgod-q0-choice-none', 'askgod-q0-choice-A', 'askgod-q0-choice-B', 'askgod-q0-choice-other', 'askgod-q0-send', 'askgod-q0-copy',
        'askgod-q1-choice-none', 'askgod-q1-choice-A', 'askgod-q1-choice-B', 'askgod-q1-choice-other', 'askgod-q1-send', 'askgod-q1-copy',
        'askgod-send-all-bottom',
      ])
      expect((await pane.find({ key: 'askgod-q0-choice-other' }))?.props.label, '按鈕排最後一顆是「其他」').toBe('○ 其他（自己寫）')
      expect((await pane.find({ key: 'askgod-q0-choice-A' }))?.props.label, '預選推薦').toBe('● A（推薦）')
      expect((await pane.find({ key: 'askgod-q0-choice-B' }))?.props.label).toBe('○ B')
      expect((await pane.find({ key: 'askgod-q0-choice-none' }))?.props.label).toBe('○ 還沒選')
      expect((await pane.find({ key: 'askgod-q1-choice-B' }))?.props.label, '第二題推 B').toBe('● B（推薦）')
      expect((await pane.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 2 題）')
      // 第一題改成 B、第二題改回「還沒選」：只記下來
      await pane.press({ key: 'askgod-q0-choice-B' })
      await pane.press({ key: 'askgod-q1-choice-none' })
      await pane.unmount()
      await seen.clock.settle()
      expect(seen.submitted, '按選項不送出').toEqual([])

      const picked = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
      expect((await picked.find({ key: 'askgod-q0-choice-B' }))?.props.label).toBe('● B')
      expect((await picked.find({ key: 'askgod-q0-choice-A' }))?.props.label).toBe('○ A（推薦）')
      expect((await picked.find({ key: 'askgod-q1-choice-none' }))?.props.label, '手動改回還沒選會記住').toBe('● 還沒選')
      expect((await picked.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 1 題）')
      await picked.press({ key: 'askgod-q1-send' })
      await picked.press({ key: 'askgod-q0-copy' })
      await picked.press({ key: 'askgod-q0-send' })
      await picked.unmount()
      await seen.clock.settle()
      expect(seen.toasts).toEqual(['這題還沒選，先在選單選一個', '已複製：Ask_God：參考資料清單要不要建 選 B'])
      expect(seen.submitted).toEqual(['Ask_God：參考資料清單要不要建 選 B'])

      // 已送出：選項按鈕、「送出這題」「複製」收起來，只剩「重選」
      const locked = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
      expect(await sentLine(locked, 0)).toBe('已送出：B，處理中')
      expect(await locked.find({ key: 'askgod-q0-choice-B' })).toBe(undefined)
      expect(await locked.find({ key: 'askgod-q0-send' })).toBe(undefined)
      await locked.press({ key: 'askgod-q0-reselect' })
      await locked.unmount()

      // 重選：回到送出時的 B；第二題選 A 後「全部送出」兩題一起送
      const open = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
      expect((await open.find({ key: 'askgod-q0-choice-B' }))?.props.label, '回到送出時的 B').toBe('● B')
      await open.press({ key: 'askgod-q1-choice-A' })
      await open.unmount()
      const all = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
      expect((await all.find({ key: 'askgod-send-all-bottom' }))?.props.label).toBe('全部送出（已選 2 題）')
      await all.press({ key: 'askgod-send-all-bottom' })
      await all.unmount()
      await seen.clock.settle()
      expect(seen.submitted).toEqual([
        'Ask_God：參考資料清單要不要建 選 B',
        'Ask_God：參考資料清單要不要建 選 B\nAsk_God：週報格式 選 A',
      ])
    })
  }
}

// ───────── 「其他（自己寫）」：選單最後一個選項＋文字輸入框 ─────────

test('Ask_God「其他」的純函式：選項、整理文字、送出那一句、有字才算已選、混合送出、已送出、截短、重讀', () => {
  const items = [
    { name: Q1, title: '要不要改範本', options: parseOptions('- A：要\n- B：不要'), recommend: 'B' },
    { name: Q2, title: '週報格式', options: parseOptions('- A：x\n- B：y\n- C：z'), recommend: undefined },
  ]
  expect(ASKGOD_OTHER, '「其他」的值不是字母、也不是「還沒選」').toBe('+')
  expect(/^[A-Za-z]$/.test(ASKGOD_OTHER)).toBe(false)
  expect(ASKGOD_NONE).not.toBe(ASKGOD_OTHER)
  // 選單、按鈕排：有輸入框才多「其他」，放最後；沒給（沒有輸入框）跟以前一樣
  expect(selectOptions(items[0]!, true)).toEqual([
    { value: '-', label: '還沒選' },
    { value: 'A', label: 'A' },
    { value: 'B', label: 'B（推薦）' },
    { value: '+', label: '其他（自己寫）' },
  ])
  expect(selectOptions(items[0]!).map(o => o.value)).toEqual(['-', 'A', 'B'])
  expect(selectOptions(items[0]!, false).map(o => o.value)).toEqual(['-', 'A', 'B'])
  expect(choiceButtons(items[0]!, '+', true)).toEqual([
    { value: '-', label: '○ 還沒選', key: 'none' },
    { value: 'A', label: '○ A', key: 'A' },
    { value: 'B', label: '○ B（推薦）', key: 'B' },
    { value: '+', label: '● 其他（自己寫）', key: 'other' },
  ])
  expect(choiceButtons(items[0]!, 'B', true).map(c => c.label)).toEqual(['○ 還沒選', '○ A', '● B（推薦）', '○ 其他（自己寫）'])
  expect(choiceButtons(items[0]!, 'B').map(c => c.key), '沒有輸入框：沒有「其他」那顆').toEqual(['none', 'A', 'B'])

  // 整理文字：換行、連續空白 → 一個空白；去頭尾；只有空白＝沒打字
  expect(otherText('  不用了\n先不要  ')).toBe('不用了 先不要')
  expect(otherText('第一行\r\n\r\n第二行\t尾巴')).toBe('第一行 第二行 尾巴')
  expect(otherText('  \n \t ')).toBe('')
  expect(otherText(undefined)).toBe('')
  expect(otherAnswerText('週報格式', '不用了')).toBe('Ask_God：週報格式 答 不用了')
  // 截短：超過才加「…」，照字數算
  expect(ASKGOD_OTHER_SHOW).toBe(20)
  expect(shortText('不用了')).toBe('不用了')
  expect(shortText('一二三四五六七八九十一二三四五六七八九十')).toBe('一二三四五六七八九十一二三四五六七八九十')
  expect(shortText('一二三四五六七八九十一二三四五六七八九十多')).toBe('一二三四五六七八九十一二三四五六七八九十…')
  expect(shortText('abcdef', 3)).toBe('abc…')
  expect(sentOtherText('不用了')).toBe('已送出：不用了，處理中')
  expect(sentOtherText('一二三四五六七八九十一二三四五六七八九十多一句')).toBe('已送出：一二三四五六七八九十一二三四五六七八九十…，處理中')

  // 選「其他」：選單顯示「其他」；有字才算已選、那一句是「答 …」；沒字（或只有空白）不算、不送
  expect(effectivePick(items[0]!, { [Q1]: '+' }), '明確選其他，不跳回推薦').toBe('+')
  expect(answerLines(items, { [Q1]: '+' }, undefined, {}, {}), '沒打字：不算已選').toEqual([])
  expect(answerLines(items, { [Q1]: '+' }, undefined, {}, { [Q1]: '  \n ' }), '只有空白：不算已選').toEqual([])
  expect(answerLines(items, { [Q1]: '+' }, [Q1], {}, {}), '沒打字：單獨送也送不了').toEqual([])
  expect(answerLines(items, { [Q1]: '+' }, undefined, {}, { [Q1]: ' 不用了\n先觀望 ' })).toEqual([
    { name: Q1, letter: '+不用了 先觀望', text: 'Ask_God：要不要改範本 答 不用了 先觀望' },
  ])
  // 沒選「其他」：打過的字留著但不送（照字母或推薦）
  expect(answerLines(items, {}, undefined, {}, { [Q1]: '不用了' })).toEqual([
    { name: Q1, letter: 'B', text: 'Ask_God：要不要改範本 選 B' },
  ])
  // 混合：一題選字母、一題自己寫 → 同一則、一題一行
  const mixed = answerLines(items, { [Q1]: 'A', [Q2]: '+' }, undefined, {}, { [Q2]: '選 A 但\n要加日期' })
  expect(answersText(mixed)).toBe('Ask_God：要不要改範本 選 A\nAsk_God：週報格式 答 選 A 但 要加日期')
  expect(answersText(mixed).split('\n').length, '答案裡的換行不會多出一行').toBe(2)
  // 提醒：選了其他沒打字 → 先打字；其他 → 先選
  expect(notPickedText(items[0]!, { [Q1]: '+' })).toBe('這題選了「其他」但還沒打字，先在輸入框打你的答案')
  expect(notPickedText(items[1]!, {})).toBe('這題還沒選，先在選單選一個')
  expect(notPickedText(items[0]!, { [Q1]: '-' })).toBe('這題還沒選，先在選單選一個')
  expect(notPickedText(undefined, {})).toBe('這題還沒選，先在選單選一個')

  // 已送出的是自己寫的文字：鎖住、不算已選、不再送；不是字母所以 sentPick 沒有
  const sent = { [Q1]: '+不用了' }
  expect(sentOther(items[0]!, sent)).toBe('不用了')
  expect(sentPick(items[0]!, sent)).toBe(undefined)
  expect(isSent(items[0]!, sent)).toBe(true)
  expect(isSent(items[1]!, sent)).toBe(false)
  expect(sentOther(items[0]!, { [Q1]: 'A' }), '送的是字母').toBe(undefined)
  expect(sentOther(items[0]!, { [Q1]: '+' }), '沒有文字不算').toBe(undefined)
  expect(pendingPick(items[0]!, { [Q1]: '+' }, sent)).toBe(undefined)
  expect(answerLines(items, { [Q1]: '+' }, undefined, sent, { [Q1]: '不用了' })).toEqual([])
  expect(nothingToSendText(items, sent)).toBe('沒有可以送的題：已選的都送出了，助理處理中；要改答案先按那題的「重選」')
  // 重讀：題目還在 → 選擇、已送出、打的字都留；題目收走 → 都丟
  expect(prunePicks({ [Q1]: '+', '2026-01-01-0000-不見了.md': '+' }, items)).toEqual({ [Q1]: '+' })
  expect(pruneSent({ [Q1]: '+不用了', [Q2]: 'C', '2026-01-01-0000-不見了.md': '+先不要' }, items)).toEqual({ [Q1]: '+不用了', [Q2]: 'C' })
  expect(pruneTexts({ [Q1]: '打到一半', '2026-01-01-0000-不見了.md': '丟掉' }, items)).toEqual({ [Q1]: '打到一半' })
  expect(pruneTexts({ [Q1]: '打到一半' }, [])).toEqual({})
})

for (const surface of SURFACES) {
  test(`Ask_God 面板「其他」：選了才出現輸入框；沒打字不算已選、送不出去；打了字算已選、送出「答 …」（換行變空白、跟「選」混在一則）；送出後鎖住、重選後字還在（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)

    // 第二題（推 B）改成「其他」
    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await pane.findAll({ type: 'Input' }), '還沒選「其他」：沒有輸入框').toEqual([])
    await pane.select({ key: 'askgod-q1-select', value: '+' })
    await pane.unmount()

    const empty = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await empty.find({ key: 'askgod-q1-select' }))?.props.value).toBe('+')
    const field = await empty.find({ key: 'askgod-q1-other' })
    expect(field?.type).toBe('Input')
    expect(field?.props.placeholder).toBe('打你的答案，例：不用了／先不要／選 A 但…')
    expect(field?.props.rows, '多行').toBe(3)
    expect(field?.props.value, '還沒打字').toBe('')
    expect(await empty.find({ key: 'askgod-q0-other' }), '別題沒選「其他」：沒有輸入框').toBe(undefined)
    expect((await empty.findAll({ type: 'Input' })).length).toBe(1)
    expect((await empty.find({ key: 'askgod-send-all' }))?.props.label, '選了其他但沒打字：不算已選').toBe('全部送出（已選 1 題）')
    await empty.press({ key: 'askgod-q1-send' })
    await empty.press({ key: 'askgod-q1-copy' })
    // 只打空白和換行：一樣不算
    await empty.input({ key: 'askgod-q1-other', text: '  \n ', kind: 'change' })
    await empty.press({ key: 'askgod-q1-send' })
    await empty.unmount()
    await seen.clock.settle()
    expect(seen.submitted, '沒打字不送').toEqual([])
    expect(seen.copied).toEqual([])
    expect(seen.toasts).toEqual([
      '這題選了「其他」但還沒打字，先在輸入框打你的答案',
      '這題選了「其他」但還沒打字，先在輸入框打你的答案',
      '這題選了「其他」但還沒打字，先在輸入框打你的答案',
    ])

    // 打字（兩行）：即時記下來，重畫後輸入框的字還在、算已選
    const typing = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await typing.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 1 題）')
    await typing.input({ key: 'askgod-q1-other', text: '不用', kind: 'change' })
    await typing.input({ key: 'askgod-q1-other', text: '不用了\n先觀望', kind: 'change' })
    await typing.unmount()
    await seen.clock.settle()
    expect(seen.submitted, '打字不送出').toEqual([])

    const typed = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await typed.find({ key: 'askgod-q1-other' }))?.props.value, '重畫後打的字還在（原樣，含換行）').toBe('不用了\n先觀望')
    expect((await typed.find({ key: 'askgod-send-all' }))?.props.label, '有字：算已選').toBe('全部送出（已選 2 題）')
    expect((await typed.find({ key: 'askgod-send-all-bottom' }))?.props.label).toBe('全部送出（已選 2 題）')
    // Enter 只記字、不送出
    await typed.input({ key: 'askgod-q1-other', text: '不用了\n先觀望' })
    await typed.press({ key: 'askgod-q1-copy' })
    await typed.unmount()
    await seen.clock.settle()
    expect(seen.submitted, '按 Enter 不送出').toEqual([])
    expect(seen.copied, '複製的那句：換行變空白').toEqual(['Ask_God：週報格式 答 不用了 先觀望'])

    // 全部送出：第一題沒動過照推薦「選 A」，第二題「答 …」，同一則、一題一行
    const ready = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    await ready.press({ key: 'askgod-send-all' })
    await ready.unmount()
    await seen.clock.settle()
    expect(seen.submitted).toEqual(['Ask_God：參考資料清單要不要建 選 A\nAsk_God：週報格式 答 不用了 先觀望'])

    // 送出後鎖住：顯示文字、選單和輸入框收起來、只剩「重選」
    const locked = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await sentLine(locked, 0)).toBe('已送出：A，處理中')
    expect(await sentLine(locked, 1)).toBe('已送出：不用了 先觀望，處理中')
    expect(await locked.find({ key: 'askgod-q1-select' })).toBe(undefined)
    expect(await locked.find({ key: 'askgod-q1-other' }), '輸入框收起來').toBe(undefined)
    expect(await locked.find({ key: 'askgod-q1-send' })).toBe(undefined)
    expect((await locked.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 0 題）')
    await locked.press({ key: 'askgod-send-all' })
    await locked.press({ key: 'askgod-q1-reselect' })
    await locked.unmount()
    await seen.clock.settle()
    expect(seen.submitted.length, '已送出的不會再送').toBe(1)

    // 重選：回到「其他」，輸入框裡的字還在；改了再送一次
    const open = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await sentLine(open, 1)).toBe(undefined)
    expect((await open.find({ key: 'askgod-q1-select' }))?.props.value, '回到「其他」').toBe('+')
    expect((await open.find({ key: 'askgod-q1-other' }))?.props.value, '字還在').toBe('不用了\n先觀望')
    expect((await open.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 1 題）')
    await open.input({ key: 'askgod-q1-other', text: '選 A 但要加日期', kind: 'change' })
    await open.press({ key: 'askgod-q1-send' })
    await open.unmount()
    await seen.clock.settle()
    expect(seen.submitted[1]).toBe('Ask_God：週報格式 答 選 A 但要加日期')
    const again = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await sentLine(again, 1)).toBe('已送出：選 A 但要加日期，處理中')
    await again.unmount()
  })

  test(`Ask_God 面板「其他」：改選別的選項，輸入框收起來、照字母送；選回「其他」字還在（${surface}）`, async ($, on) => {
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)
    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    await pane.select({ key: 'askgod-q0-select', value: '+' })
    await pane.unmount()
    const typing = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    await typing.input({ key: 'askgod-q0-other', text: '先不要', kind: 'change' })
    await typing.select({ key: 'askgod-q0-select', value: 'B' })
    await typing.unmount()

    const lettered = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await lettered.find({ key: 'askgod-q0-other' }), '不是「其他」：沒有輸入框').toBe(undefined)
    await lettered.press({ key: 'askgod-q0-copy' })
    await lettered.select({ key: 'askgod-q0-select', value: '+' })
    await lettered.unmount()
    await seen.clock.settle()
    expect(seen.copied).toEqual(['Ask_God：參考資料清單要不要建 選 B'])

    const back = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await back.find({ key: 'askgod-q0-other' }))?.props.value, '選回「其他」字還在').toBe('先不要')
    await back.unmount()
  })
}

test('Ask_God 面板「其他」：已送出的文字太長 → 那一行截短加「…」，送出的句子是全文', async ($, on) => {
  const seen = stub(on, { ...paneHome(), now: AFTERNOON })
  await startAndSettle($, seen)
  const long = '這題我想先不要決定等下週開完會再說而且要先問過主管'
  const pane = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  await pane.select({ key: 'askgod-q0-select', value: '+' })
  await pane.unmount()
  const typing = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  await typing.input({ key: 'askgod-q0-other', text: long, kind: 'change' })
  await typing.press({ key: 'askgod-q0-send' })
  await typing.unmount()
  await seen.clock.settle()
  expect(seen.submitted).toEqual([`Ask_God：參考資料清單要不要建 答 ${long}`])
  const locked = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect(await sentLine(locked, 0)).toBe(`已送出：${Array.from(long).slice(0, 20).join('')}…，處理中`)
  await locked.unmount()
})

test('Ask_God 面板「其他」：題目被收走，打的字一起丟（同名的題再出現：回到推薦、選「其他」輸入框是空的）', async ($, on) => {
  const seen = stub(on, { ...paneHome(), now: AFTERNOON })
  await startAndSettle($, seen)
  const pane = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  await pane.select({ key: 'askgod-q0-select', value: '+' })
  await pane.unmount()
  const typing = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  await typing.input({ key: 'askgod-q0-other', text: '打到一半', kind: 'change' })
  await typing.unmount()

  // 沒收走時重讀（5 分鐘）：字還在
  await seen.clock.advance(6 * MIN)
  await seen.clock.settle()
  const kept = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect((await kept.find({ key: 'askgod-q0-other' }))?.props.value, '重讀題目字還在').toBe('打到一半')
  await kept.unmount()

  seen.files.delete(`${AG}/${Q1}`)
  await $.turn.complete({ answer: '記好了', durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer' })
  await seen.clock.settle()
  seen.files.set(`${AG}/${Q1}`, SAMPLE)
  await seen.clock.advance(6 * MIN)
  await seen.clock.settle()
  const back = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect((await back.find({ key: 'askgod-q0-select' }))?.props.value, '不沿用「其他」，回到推薦').toBe('A')
  expect(await back.find({ key: 'askgod-q0-other' })).toBe(undefined)
  await back.select({ key: 'askgod-q0-select', value: '+' })
  await back.unmount()
  const fresh = await $.ui.mount({ plugin: PLUGIN, surface: 'desktop', ...PANE })
  expect((await fresh.find({ key: 'askgod-q0-other' }))?.props.value, '之前打的字丟掉了').toBe('')
  expect((await fresh.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 1 題）')
  await fresh.unmount()
  expect(seen.submitted).toEqual([])
})

/** 模擬沒有文字輸入框的畫面：元件表拿掉 Input（引擎會把缺的那格補成畫空白的函式，面板靠「試做出來不是 Input」認出來） */
function withoutInput(on: On, alsoSelect = false): void {
  // 一個測試只能掛一個 ui.resolve，所以「選單和輸入框都沒有」在同一個 hook 裡一起拿掉
  on('ui.resolve', async ($, e, next) => {
    const table = await next(e)
    const { Input: _dropped, ...rest } = table as Record<string, unknown>
    if (alsoSelect) delete rest.Select
    return rest as unknown as typeof table
  })
}

for (const surface of SURFACES) {
  test(`Ask_God 面板沒有輸入框：選單裡沒有「其他」，其餘照舊、不是空白（${surface}）`, async ($, on) => {
    withoutInput(on)
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)
    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    const texts = (await pane.findAll({ type: 'Text' })).map(t => t.text)
    expect(texts, '整個面板照畫').toContain('1. 參考資料清單要不要建')
    expect((await pane.find({ key: 'askgod-q0-select' }))?.props.options, '沒有「其他」').toEqual([
      { value: '-', label: '還沒選' },
      { value: 'A', label: 'A（推薦）' },
      { value: 'B', label: 'B' },
    ])
    expect((await pane.find({ key: 'askgod-q0-select' }))?.props.value).toBe('A')
    expect(await pane.findAll({ type: 'Input' })).toEqual([])
    expect((await pane.findAll({ type: 'Button' })).map(b => b.key)).toEqual([
      'askgod-send-all', 'askgod-q0-send', 'askgod-q0-copy', 'askgod-q1-send', 'askgod-q1-copy', 'askgod-send-all-bottom',
    ])
    await pane.press({ key: 'askgod-send-all' })
    await pane.unmount()
    await seen.clock.settle()
    expect(seen.submitted).toEqual(['Ask_God：參考資料清單要不要建 選 A\nAsk_God：週報格式 選 B'])
  })

  test(`Ask_God 面板沒有選單也沒有輸入框：按鈕排沒有「其他」那顆（${surface}）`, async ($, on) => {
    withoutInput(on, true)
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)
    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await pane.findAll({ type: 'Button' })).map(b => b.key)).toEqual([
      'askgod-send-all',
      'askgod-q0-choice-none', 'askgod-q0-choice-A', 'askgod-q0-choice-B', 'askgod-q0-send', 'askgod-q0-copy',
      'askgod-q1-choice-none', 'askgod-q1-choice-A', 'askgod-q1-choice-B', 'askgod-q1-send', 'askgod-q1-copy',
      'askgod-send-all-bottom',
    ])
    expect(await pane.findAll({ type: 'Input' })).toEqual([])
    await pane.unmount()
  })

  test(`Ask_God 面板沒有選單（有輸入框）：按鈕排最後一顆「其他」，按了出現輸入框，打字後送出「答 …」（${surface}）`, async ($, on) => {
    withoutSelect(on)
    const seen = stub(on, { ...paneHome(), now: AFTERNOON })
    await startAndSettle($, seen)
    const pane = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await pane.findAll({ type: 'Input' })).toEqual([])
    await pane.press({ key: 'askgod-q0-choice-other' })
    await pane.unmount()
    const picked = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await picked.find({ key: 'askgod-q0-choice-other' }))?.props.label).toBe('● 其他（自己寫）')
    expect((await picked.find({ key: 'askgod-q0-choice-A' }))?.props.label).toBe('○ A（推薦）')
    expect((await picked.find({ key: 'askgod-q0-other' }))?.type).toBe('Input')
    expect((await picked.find({ key: 'askgod-send-all' }))?.props.label).toBe('全部送出（已選 1 題）')
    await picked.press({ key: 'askgod-q0-send' })
    await picked.input({ key: 'askgod-q0-other', text: '不用了', kind: 'change' })
    await picked.press({ key: 'askgod-q0-send' })
    await picked.unmount()
    await seen.clock.settle()
    expect(seen.toasts).toEqual(['這題選了「其他」但還沒打字，先在輸入框打你的答案'])
    expect(seen.submitted).toEqual(['Ask_God：參考資料清單要不要建 答 不用了'])
    const locked = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect(await sentLine(locked, 0)).toBe('已送出：不用了，處理中')
    expect(await locked.find({ key: 'askgod-q0-choice-other' })).toBe(undefined)
    await locked.press({ key: 'askgod-q0-reselect' })
    await locked.unmount()
    const open = await $.ui.mount({ plugin: PLUGIN, surface, ...PANE })
    expect((await open.find({ key: 'askgod-q0-choice-other' }))?.props.label, '重選回到「其他」').toBe('● 其他（自己寫）')
    expect((await open.find({ key: 'askgod-q0-other' }))?.props.value, '字還在').toBe('不用了')
    await open.unmount()
  })
}
