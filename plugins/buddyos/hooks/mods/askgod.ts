// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
// Ask_God 提示和右側面板的純函式（不碰 $；用到 $ 的部分都在 register.tsx）。
// 數法跟助理資料夾 000_Agent/scripts/hooks/agent-hook.sh 的 (3.85) 一樣：
// 100_Todo/ask_god/ 第一層、檔名是 YYYY-MM-DD-HHMM-*.md 的檔＝沒答的題；archive/ 裡的（答了的）不算。
// 「答了還沒寫回」不在這裡提（開場 hook 照舊提）。

import { joinPath } from './home'

/** 多久重新數一次（毫秒）：跟日記提醒一樣 5 分鐘 */
export const ASKGOD_CHECK_MS = 5 * 60 * 1000

/** 輸入框上方那行的按鈕：按了在右側開 Ask_God 面板（以前是「回答」直接送出 Ask_God） */
export const ASKGOD_BUTTON = '開啟'
/** 面板的 id 和標題 */
export const ASKGOD_PANE = 'askgod'
export const ASKGOD_PANE_TITLE = 'Ask_God'
export const ASKGOD_EMPTY = '目前沒有題目'
/** 每題選項下面的單選選單：第一個是「還沒選」（值用 '-'，不會撞選項字母）；主人手動選它也用這個值記下來 */
export const ASKGOD_NONE = '-'
export const ASKGOD_NONE_LABEL = '還沒選'
export const ASKGOD_SELECT_LABEL = '你選'
export const ASKGOD_SEND = '送出這題'
export const ASKGOD_COPY = '複製'
export const ASKGOD_NOT_PICKED = '這題還沒選，先在選單選一個'
export const ASKGOD_NONE_PICKED = '還沒選任何一題，先在各題的選單選好再送'
export const ASKGOD_RECOMMEND = '推薦'
/**
 * 選單最後一個選項「其他（自己寫）」：值用 '+'，不會撞選項字母和「還沒選」的 '-'。
 * 選了才在選單下面出現文字輸入框；有打字（去頭尾空白後不是空的）才算已選，送出的句子是「Ask_God：<標題> 答 <文字>」。
 * 「已送出」記錄裡，自己寫的答案記成 '+' 接文字（見 AskGodSent）。
 */
export const ASKGOD_OTHER = '+'
export const ASKGOD_OTHER_LABEL = '其他（自己寫）'
export const ASKGOD_OTHER_PLACEHOLDER = '打你的答案，例：不用了／先不要／選 A 但…'
/** 輸入框有游標時旁邊那個字（說 Enter 做什麼）：Enter 只記下來，送出要按按鈕 */
export const ASKGOD_OTHER_ENTER = '記下（不送出）'
export const ASKGOD_OTHER_EMPTY = '這題選了「其他」但還沒打字，先在輸入框打你的答案'
/** 「已送出：<文字>，處理中」那行，文字最多顯示幾個字（超過截短加「…」） */
export const ASKGOD_OTHER_SHOW = 20
/** 已送出的題：選單和「送出這題」「複製」收起來，只剩一行「已送出：<字母>，處理中」＋「重選」 */
export const ASKGOD_RESELECT = '重選'
/** 已送出的那個選項，全文那行前面加的記號 */
export const ASKGOD_SENT_MARK = '✓'
export const ASKGOD_ALL_SENT = '沒有可以送的題：已選的都送出了，助理處理中；要改答案先按那題的「重選」'
/** 打 /askgod 開同一個面板（有沒有題目都開） */
export const ASKGOD_COMMAND = 'askgod'
export const ASKGOD_COMMAND_DESC = '打開 Ask_God 面板（要你回答的問題）'

/** 排程自己跑的對話：第一則訊息帶 <scheduled-task（跟 agent-hook.sh、每小時日誌排程同一條判斷） */
export const SCHEDULED_MARK = '<scheduled-task'

const QUESTION_NAME = /^[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{4}-.*\.md$/

export function askGodText(count: number): string {
  return `Ask_God 有 ${count} 題等你回答`
}

/** <家>/100_Todo/ask_god */
export function askGodDir(home: string): string {
  return joinPath(home, '100_Todo', 'ask_god')
}

/** 檔名是不是一題沒答的題（YYYY-MM-DD-HHMM-*.md） */
export function isQuestionName(name: string): boolean {
  return QUESTION_NAME.test(name)
}

/** 數第一層沒答的題：只算一般檔案（資料夾、archive/ 不算） */
export function countQuestions(entries: ReadonlyArray<{ name: string, kind: string }>): number {
  return entries.filter(entry => entry.kind === 'file' && isQuestionName(entry.name)).length
}

/** 這一輪的文字是不是排程自己跑的 */
export function isScheduledText(text: string): boolean {
  return text.trimStart().startsWith(SCHEDULED_MARK)
}

// ───────── 面板：讀題目檔 ─────────
// 格式照助理資料夾 000_Agent/scripts/ask_god/FORMAT.md 第 3、4 節：
// YAML 檔頭 title；內文 `## 問題`、`## 選項`（`- A：…` 一行一個）、`## 我推`（開頭字母是推的選項，例「A：理由」）。
// 手寫的題常有變化（「A，理由」「推 A：…」「- A：A：…」、半形冒號），都盡量認；認不出就只給標題，面板叫人開檔看。

export type AskGodOption = { letter: string, text: string }

export type AskGodQuestion = {
  /** 檔頭 title；沒有就用 # 標題，再沒有就用檔名去掉時間 */
  title: string
  /** `## 問題` 那段（去頭尾空白）；沒有是空字串 */
  question: string
  /** `## 選項` 裡一行一個；讀不出來是空陣列 */
  options: AskGodOption[]
  /** 我推的選項字母（一定是 options 裡有的）；看不出來是 undefined */
  recommend: string | undefined
  /** 我推的理由（拿掉開頭的字母和標點）；沒有是空字串 */
  reason: string
}

/** 面板一題：解析結果＋檔名（讀不出選項時叫人開這個檔） */
export type AskGodItem = AskGodQuestion & { name: string, path: string }

const OPTION_LINE = /^\s*[-*+]\s*([A-Za-z])\s*[：:.．、，,)）]\s*(.*)$/
// 字母後面要接：結尾、空白、標點（含全形句號、分號、驚嘆號、問號）或「選項」；接英文字母的（Apple、Amy）不算
const LEAD_PICK = /^(?:我推|推薦|推)?\s*[（(]?\s*([A-Za-z])(?=$|[\s：:.．、，,)）。；;！!？?]|選項)/

function unquote(value: string): string {
  const v = value.trim()
  if (v.length >= 2 && ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'")))) {
    return v.slice(1, -1).replace(/\\"/g, '"').trim()
  }
  return v
}

/** 檔名去掉開頭的 YYYY-MM-DD-HHMM- 和 .md */
export function titleFromName(name: string): string {
  return name.replace(/\.md$/i, '').replace(/^[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{4}-/, '').trim()
}

/** 拆出 YAML 檔頭（只認第一行 ---）和內文 */
function splitFront(text: string): { front: Record<string, string>, body: string } {
  const lines = text.replace(/^﻿/, '').split(/\r?\n/)
  const front: Record<string, string> = {}
  if (lines[0]?.trim() !== '---') return { front, body: lines.join('\n') }
  const end = lines.findIndex((line, i) => i > 0 && line.trim() === '---')
  if (end < 0) return { front, body: lines.join('\n') }
  for (const line of lines.slice(1, end)) {
    const m = /^([A-Za-z_]+)\s*:\s*(.*)$/.exec(line)
    if (m !== null && m[1] !== undefined) front[m[1].toLowerCase()] = unquote(m[2] ?? '')
  }

  return { front, body: lines.slice(end + 1).join('\n') }
}

/** `## 名稱` 到下一個 `#`／`##` 標題之間的文字（去頭尾空白）；沒有這段回 undefined */
function section(body: string, heading: string): string | undefined {
  const lines = body.split('\n')
  const start = lines.findIndex(line => line.trim().replace(/^##\s*/, '') === heading && /^\s*##\s/.test(line))
  if (start < 0) return undefined
  const rest = lines.slice(start + 1)
  const stop = rest.findIndex(line => /^\s*#{1,2}\s/.test(line))

  return (stop < 0 ? rest : rest.slice(0, stop)).join('\n').trim()
}

/** 選項那段 → [{letter, text}]；「- A：A：…」重複的字母拿掉一次 */
export function parseOptions(block: string): AskGodOption[] {
  const options: AskGodOption[] = []
  for (const line of block.split('\n')) {
    const m = OPTION_LINE.exec(line)
    if (m === null || m[1] === undefined) continue
    const letter = m[1].toUpperCase()
    let text = (m[2] ?? '').trim()
    const again = new RegExp(`^${letter}\\s*[：:.．、，,]\\s*`, 'i')
    text = text.replace(again, '').trim()
    if (options.some(o => o.letter === letter)) continue
    options.push({ letter, text })
  }

  return options
}

/** 我推那段 → 推的字母（要在選項裡）和理由 */
export function parseRecommend(block: string, options: ReadonlyArray<AskGodOption>): { recommend: string | undefined, reason: string } {
  const text = block.trim()
  if (text === '') return { recommend: undefined, reason: '' }
  const m = LEAD_PICK.exec(text)
  const letter = m?.[1]?.toUpperCase()
  if (m === null || letter === undefined || !options.some(o => o.letter === letter)) {
    return { recommend: undefined, reason: text }
  }
  const reason = text.slice(m[0].length).replace(/^\s*(?:選項)?\s*[）)]?\s*[：:.．、，,。；;！!？?]?\s*/, '').trim()

  return { recommend: letter, reason }
}

/** 題目檔的文字 → 標題、問題、選項、我推、理由。不丟錯：讀不出的欄位留空 */
export function parseQuestion(text: string, name = ''): AskGodQuestion {
  const { front, body } = splitFront(text ?? '')
  const h1 = /^\s*#\s+(.+?)\s*$/m.exec(body)?.[1]
  const title = (front.title !== undefined && front.title !== '' ? front.title : undefined)
    ?? h1
    ?? (titleFromName(name) || name)
  const question = section(body, '問題') ?? ''
  const options = parseOptions(section(body, '選項') ?? '')
  const { recommend, reason } = parseRecommend(section(body, '我推') ?? '', options)

  return { title, question, options, recommend, reason }
}

/** 一題的答案那一句：按「送出這題」「全部送出」送進對話（全部送出是一題一行）、按「複製」放剪貼簿 */
export function answerText(title: string, letter: string): string {
  return `Ask_God：${title} 選 ${letter}`
}

/** 自己寫的答案那一句（選「其他」時）：跟「選 <字母>」那句同一個開頭，可以混在同一則訊息裡，一題一行 */
export function otherAnswerText(title: string, text: string): string {
  return `Ask_God：${title} 答 ${text}`
}

/**
 * 輸入框裡的字 → 要送的文字：換行（和連續空白）換成一個空白、去頭尾空白。
 * 送出的格式是一題一行，答案裡不能有換行。只有空白 → 空字串（＝沒打字）。
 */
export function otherText(raw: string | undefined): string {
  return (raw ?? '').replace(/\s+/g, ' ').trim()
}

/** 顯示用：太長就截短加「…」（照字數算，不會把一個字切一半） */
export function shortText(text: string, max: number = ASKGOD_OTHER_SHOW): string {
  const chars = Array.from(text)
  return chars.length > max ? `${chars.slice(0, max).join('')}…` : text
}

/**
 * 面板上「明確選的」：題目檔名 → 選的字母、ASKGOD_NONE（主人手動改回「還沒選」）或 ASKGOD_OTHER（其他，自己寫）。
 * 沒動過的題不在裡面（沒動過＝照推薦，見 effectivePick）。
 */
export type AskGodPicks = Readonly<Record<string, string>>

/** 面板上「其他」輸入框裡打的字：題目檔名 → 原樣的字（還沒整理；送出時用 otherText 整理） */
export type AskGodTexts = Readonly<Record<string, string>>

/**
 * 一題「實際生效的選擇」：明確選的優先（明確選「還沒選」→ undefined；明確選「其他」→ ASKGOD_OTHER）；
 * 沒動過就用推薦；沒推薦 → undefined。
 * 明確選的字母已經不是那題的選項 → 當成沒動過（跟 prunePicks 丟掉那筆之後的結果一樣）。
 * 選單顯示用這一個；「已選 N 題」和送出、複製還要扣掉已送出的題、沒打字的「其他」，用 answerLines。
 */
export function effectivePick(
  item: Pick<AskGodItem, 'name' | 'options' | 'recommend'>,
  picks: AskGodPicks,
): string | undefined {
  const has = (letter: string | undefined): letter is string =>
    letter !== undefined && item.options.some(o => o.letter === letter)
  const explicit = picks[item.name]
  if (explicit === ASKGOD_NONE) return undefined
  if (explicit === ASKGOD_OTHER) return ASKGOD_OTHER
  if (has(explicit)) return explicit

  return has(item.recommend) ? item.recommend : undefined
}

/**
 * 面板上「已送出」的題：題目檔名 → 送出的字母，或 ASKGOD_OTHER 接自己寫的文字（例 '+不用了'）。
 * 送出成功才記；按「重選」或題目被收走就拿掉。在裡面的題是鎖住的：不算已選、不會再被送。
 */
export type AskGodSent = Readonly<Record<string, string>>

/** 這題已送出的字母（要還是那題的選項）；沒送過、送的是自己寫的文字、或字母已經不是選項 → undefined */
export function sentPick(
  item: Pick<AskGodItem, 'name' | 'options'>,
  sent: AskGodSent,
): string | undefined {
  const letter = sent[item.name]
  return letter !== undefined && item.options.some(o => o.letter === letter) ? letter : undefined
}

/** 這題已送出的「自己寫的文字」；沒送過、或送的是字母 → undefined */
export function sentOther(item: Pick<AskGodItem, 'name'>, sent: AskGodSent): string | undefined {
  const value = sent[item.name]
  if (value === undefined || !value.startsWith(ASKGOD_OTHER)) return undefined
  const text = value.slice(ASKGOD_OTHER.length)

  return text !== '' ? text : undefined
}

/** 這題是不是已送出（字母或自己寫的文字都算） */
export function isSent(item: Pick<AskGodItem, 'name' | 'options'>, sent: AskGodSent): boolean {
  return sentPick(item, sent) !== undefined || sentOther(item, sent) !== undefined
}

/**
 * 這題「現在選的」：已送出的題 → undefined（不算已選、不再送）；其他照 effectivePick
 * （選「其他」回 ASKGOD_OTHER，有沒有打字要另外看，見 answerLines）。
 */
export function pendingPick(
  item: Pick<AskGodItem, 'name' | 'options' | 'recommend'>,
  picks: AskGodPicks,
  sent: AskGodSent,
): string | undefined {
  if (isSent(item, sent)) return undefined

  return effectivePick(item, picks)
}

/** 重讀題目後留下還算數的「已送出」：題目還在、送的是自己寫的文字或還是那題選項的字母；題目被收走的丟掉 */
export function pruneSent(sent: AskGodSent, items: ReadonlyArray<Pick<AskGodItem, 'name' | 'options'>>): Record<string, string> {
  const kept: Record<string, string> = {}
  for (const item of items) {
    const value = sent[item.name]
    if (value !== undefined && isSent(item, sent)) kept[item.name] = value
  }

  return kept
}

/** 重讀題目後留下的「其他」輸入框的字：題目還在才留；題目被收走，打的字一起丟 */
export function pruneTexts(texts: AskGodTexts, items: ReadonlyArray<Pick<AskGodItem, 'name'>>): Record<string, string> {
  const kept: Record<string, string> = {}
  for (const item of items) {
    const text = texts[item.name]
    if (text !== undefined) kept[item.name] = text
  }

  return kept
}

/** 已送出的題那一行（字母，或截短過的自己寫的文字） */
export function sentText(letter: string): string {
  return `已送出：${letter}，處理中`
}

/** 已送出的是自己寫的文字時那一行：文字太長截短 */
export function sentOtherText(text: string): string {
  return sentText(shortText(text))
}

/** 按「全部送出」但沒有可送的題：有題已送出 → 說都送出了；不然說還沒選 */
export function nothingToSendText(
  items: ReadonlyArray<Pick<AskGodItem, 'name' | 'options'>>,
  sent: AskGodSent,
): string {
  return items.some(item => isSent(item, sent)) ? ASKGOD_ALL_SENT : ASKGOD_NONE_PICKED
}

/** 按「送出這題」「複製」但這題沒有可送的：選了「其他」沒打字 → 提醒先打字；不然提醒先選 */
export function notPickedText(
  item: Pick<AskGodItem, 'name' | 'options' | 'recommend'> | undefined,
  picks: AskGodPicks,
  sent: AskGodSent = {},
): string {
  return item !== undefined && pendingPick(item, picks, sent) === ASKGOD_OTHER ? ASKGOD_OTHER_EMPTY : ASKGOD_NOT_PICKED
}

/** 「全部送出（已選 N 題）」 */
export function sendAllLabel(count: number): string {
  return `全部送出（已選 ${count} 題）`
}

/**
 * 一題的單選選單：「還沒選」＋每個選項的字母（推薦的加「（推薦）」）；
 * withOther＝這版 Claude 有文字輸入框 → 最後多一個「其他（自己寫）」。
 */
export function selectOptions(
  item: Pick<AskGodQuestion, 'options' | 'recommend'>,
  withOther = false,
): { value: string, label: string }[] {
  return [
    { value: ASKGOD_NONE, label: ASKGOD_NONE_LABEL },
    ...item.options.map(o => ({
      value: o.letter,
      label: o.letter === item.recommend ? `${o.letter}（${ASKGOD_RECOMMEND}）` : o.letter,
    })),
    ...(withOther ? [{ value: ASKGOD_OTHER, label: ASKGOD_OTHER_LABEL }] : []),
  ]
}

/** 沒有單選選單的舊版 Claude：選項按鈕上的記號（已選實心、沒選空心） */
export const ASKGOD_CHOICE_ON = '●'
export const ASKGOD_CHOICE_OFF = '○'

/**
 * 沒有單選選單時的退路：一個選項一顆按鈕（跟選單同一組選項、同樣順序，「還沒選」也是一顆），
 * 現在生效的那顆是「● A」，其他是「○ B」。按了跟在選單選一樣：只記下來、不送出。
 * key 是按鈕 key 的尾巴（「還沒選」用 none、「其他」用 other，不拿 '-'、'+' 當 key）。
 * withOther＝這版 Claude 有文字輸入框 → 最後多一顆「其他（自己寫）」。
 */
export function choiceButtons(
  item: Pick<AskGodQuestion, 'options' | 'recommend'>,
  picked: string | undefined,
  withOther = false,
): { value: string, label: string, key: string }[] {
  const current = picked ?? ASKGOD_NONE

  return selectOptions(item, withOther).map(o => ({
    value: o.value,
    label: `${o.value === current ? ASKGOD_CHOICE_ON : ASKGOD_CHOICE_OFF} ${o.label}`,
    key: o.value === ASKGOD_NONE ? 'none' : o.value === ASKGOD_OTHER ? 'other' : o.value,
  }))
}

/**
 * 重讀題目後留下還算數的明確選擇：題目還在，而且選的是那題的選項字母、明確的「還沒選」或「其他」；其他丟掉
 * （丟掉＝變回沒動過，有推薦的題會回到推薦）。
 */
export function prunePicks(picks: AskGodPicks, items: ReadonlyArray<Pick<AskGodItem, 'name' | 'options'>>): Record<string, string> {
  const kept: Record<string, string> = {}
  for (const item of items) {
    const letter = picks[item.name]
    if (letter === undefined) continue
    if (letter === ASKGOD_NONE || letter === ASKGOD_OTHER || item.options.some(o => o.letter === letter)) kept[item.name] = letter
  }

  return kept
}

/**
 * 已選的題各一句（照題目順序）；「已選」看現在選的（pendingPick：明確選的優先，沒動過用推薦），
 * 所以沒動過但有推薦的題也在裡面；還沒選的題、已送出的題（sent 裡的）不在裡面。
 * 選「其他」的題：輸入框有字（texts 裡那題，整理後不是空的）才在裡面，那一句是「Ask_God：<標題> 答 <文字>」；沒打字 → 不在裡面。
 * only 有給就只看那幾題（「送出這題」「複製」用）；沒給是全部（「全部送出」用）。
 * 回的 letter 是送出成功後要記進「已送出」的值：字母，或 ASKGOD_OTHER 接文字。
 */
export function answerLines(
  items: ReadonlyArray<Pick<AskGodItem, 'name' | 'title' | 'options' | 'recommend'>>,
  picks: AskGodPicks,
  only?: ReadonlyArray<string>,
  sent: AskGodSent = {},
  texts: AskGodTexts = {},
): { name: string, letter: string, text: string }[] {
  const lines: { name: string, letter: string, text: string }[] = []
  for (const item of items) {
    if (only !== undefined && !only.includes(item.name)) continue
    const letter = pendingPick(item, picks, sent)
    if (letter === undefined) continue
    if (letter === ASKGOD_OTHER) {
      const words = otherText(texts[item.name])
      if (words === '') continue
      lines.push({ name: item.name, letter: `${ASKGOD_OTHER}${words}`, text: otherAnswerText(item.title, words) })
      continue
    }
    lines.push({ name: item.name, letter, text: answerText(item.title, letter) })
  }

  return lines
}

/** 好幾題合成一則訊息：一題一行 */
export function answersText(lines: ReadonlyArray<{ text: string }>): string {
  return lines.map(line => line.text).join('\n')
}

/** 第一層沒答的題的檔名，照檔名（時間）排 */
export function questionNames(entries: ReadonlyArray<{ name: string, kind: string }>): string[] {
  return entries
    .filter(entry => entry.kind === 'file' && isQuestionName(entry.name))
    .map(entry => entry.name)
    .sort()
}

/** $.ui.copy 沒複製的原因 → 白話 */
export function copyFailText(reason: string): string {
  if (reason === 'no-surface') return '找不到可以複製的畫面'
  if (reason === 'no-clipboard') return '這台電腦沒有可用的剪貼簿'
  if (reason === 'refused') return '被擋下了'
  return reason
}

/** 讀不出選項時面板顯示的提示 */
export function openFileHint(path: string): string {
  return `這題讀不出選項，請開檔看：${path}`
}
