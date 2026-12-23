// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
// 「對話快滿了」提示的純函式（不碰 $；用到 $ 的部分都在 register.tsx）。
// context 用到 40%／70% 時，輸入框上方出現一行提示，最右邊一個「交接」按鈕。
// 按下去：請 Claude 寫五段交接摘要存檔，存好後由 Claude 開新對話接手（Claude 桌面 App 有 start_session 工具；
// 終端機沒有就請使用者自己開新對話貼上一句話）。不 /clear：舊對話留著，新對話靠交接檔接手。
// 桌面 App 開新對話時兩邊改名：新對話「(新)原標題」、最後才把舊對話改成「(舊)原標題」（原標題由 Claude 用
// get_session 讀，mod 的 $ 讀不到對話名稱）；終端機版不改名。
// 按鈕送出的那一輪來源是 plugin（$.prompt.submit 的 asUser 只改模型看到的樣子，provenance 還是 plugin），
// 對話開著遠端控制時 App 只准「在桌面輸入框打字的那一輪」用 user_asked 開新對話，所以會被擋；
// 被擋就改送 own_initiative 卡片，使用者點一下就開，不用重打字。

import { joinPath } from './home'

/** 跨過這幾個 context 使用率（%）時跳出提示，每個只跳一次 */
export const THRESHOLDS: readonly number[] = [40, 70]

/** 到這個 % 以上，提示改成「對話會開始遺漏」、按鈕改成比較醒目的樣式 */
export const URGENT_AT = 70

export const SECTIONS = ['目前的目標', '做完了什麼', '還沒做的', '改過哪些檔案（完整路徑）', '要注意的地方'] as const

export type HandoffOffer = { at: number; percent: number }

/** 交接進行到哪一步。寫摘要、開新對話都在 writing 那一輪裡由 Claude 做 */
export type HandoffJob =
  | { step: 'idle' }
  | { step: 'writing'; path: string; marker: string; startedAt: number; turnId?: string }

/**
 * 算出這次量到的使用率要不要跳提示、門檻紀錄變成什麼。
 * 用量掉下去（compact 之後）就把比現在高的門檻重新打開；一次跨過好幾個只跳最高那個。
 */
export function decide(
  percent: number,
  prevFired: readonly number[],
): { offer?: HandoffOffer; fired: number[] } {
  const kept = prevFired.filter(at => at <= percent)
  const crossed = THRESHOLDS.filter(at => percent >= at && !kept.includes(at))
  if (crossed.length === 0) return { fired: [...kept] }
  const at = Math.max(...crossed)

  return { offer: { at, percent }, fired: [...kept, ...crossed].sort((a, b) => a - b) }
}

/** 提示那一行的文字：40～69% 說「開始愚蠢」，70% 以上說「開始遺漏」 */
export function offerText(percent: number): string {
  return percent >= URGENT_AT
    ? `目前此對話已經到 ${percent}%，對話會開始遺漏`
    : `目前此對話已經到 ${percent}%，將會開始愚蠢`
}

export const BUSY_TEXT = '交接中：Claude 正在寫摘要、開新對話…'

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

/** 交接檔檔名用的時間：YYYY-MM-DD-HHMM（本機時間） */
export function stampOf(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}-${pad(date.getHours())}${pad(date.getMinutes())}`
}

/** 資料夾名（交接檔檔名的後半），不能當檔名的字換成底線 */
export function folderName(cwd: string): string {
  const folder = cwd.split(/[\\/]/).filter(part => part !== '').pop() ?? 'session'

  return folder.replace(/[\\/:*?"<>|]/g, '_')
}

/**
 * 交接檔放哪：
 * - 找得到助理資料夾（家）→ <家>/100_Todo/handoffs/<時間>_<對話資料夾名>.md（開場 hook 壓縮後會提醒讀這裡最新一份）
 * - 找不到 → 對話資料夾裡的 HANDOFF-<時間>.md
 */
export function handoffPath(stamp: string, cwd: string, home: string | undefined): string {
  if (home !== undefined) return joinPath(home, '100_Todo', 'handoffs', `${stamp}_${folderName(cwd)}.md`)

  return joinPath(cwd, `HANDOFF-${stamp}.md`)
}

/** 交接後舊對話、新對話名稱的前綴（半形括號、後面不留空格） */
export const OLD_PREFIX = '(舊)'
export const NEW_PREFIX = '(新)'

/** 開頭連續的 (舊)／(新)（半形或全形括號、前後空白）全部拿掉，連續交接才不會疊成 (舊)(新)… */
export function baseTitle(title: string): string {
  return title.replace(/^(?:\s*[(（]\s*[舊新]\s*[)）])+\s*/u, '').trim()
}

/** start_session 的 title 要少於 60 字：主題最多留這麼多字，加上 3 字前綴還在範圍內 */
export const MAX_TOPIC = 56

/**
 * 舊對話改成「(舊)主題」、新對話取名「(新)主題」；主題＝原標題拿掉已有的前綴、超過 MAX_TOPIC 字截短。
 * 拿掉前綴後是空的（例：原名只有「(新)」）回 undefined，交接照舊做法、不加前綴。
 */
export function handoffTitles(title: string): { old: string; new: string } | undefined {
  const base = Array.from(baseTitle(title)).slice(0, MAX_TOPIC).join('').trimEnd()
  if (base === '') return undefined

  return { old: `${OLD_PREFIX}${base}`, new: `${NEW_PREFIX}${base}` }
}

const EXAMPLE_TITLE = 'LVN 交期更新通知'

/** 送給模型、請它寫交接摘要並開新對話的那段話 */
export function writePrompt(path: string, marker: string): string {
  const example = handoffTitles(EXAMPLE_TITLE) ?? { old: '', new: '' }
  const again = handoffTitles(example.new) ?? { old: '', new: '' }

  return [
    `請幫這段對話寫一份交接摘要，接著開一個新對話靠這份接手。（交接代號：${marker}）`,
    '',
    '規則：',
    '- 一律用繁體中文。',
    `- 用 Write 工具存到這個檔案（資料夾不存在會自動建立）：${path}`,
    '- 內容只有下面五段，標題照抄、順序不變：',
    ...SECTIONS.map(title => `  ## ${title}`),
    '- 「改過哪些檔案（完整路徑）」一個檔案一行，寫完整的絕對路徑；沒有就寫「無」。',
    '- 客戶姓名、電話、地址、帳號密碼這類個資一律不寫，要提就用代稱（例：陳先生（電話見訂單系統））。',
    '',
    '存好檔之後：',
    '- 如果你有 `mcp__ccd_session__start_session` 工具（工具清單只列名字、還沒載入的，先用 ToolSearch 載入；下面兩個改名工具也一樣），照順序做：',
    '  0. 先確認讀名稱的 `mcp__ccd_session_mgmt__get_session` 和改名稱的 `mcp__ccd_session_mgmt__set_session_title` 兩個工具都有（載入得到）。',
    '     缺任何一個 → 整個不加前綴（見下面「不加前綴」），免得新的叫 (新)X、舊的還是 X。',
    '  1. 讀這場對話目前的名稱：用 get_session（session_id 填 "self"），拿回傳的 title 當「原標題」。',
    `     原標題開頭有 ${OLD_PREFIX} 或 ${NEW_PREFIX}（半形或全形括號都算，連續好幾個也算）就全部拿掉，剩下的叫「主題」。`,
    `     主題超過 ${MAX_TOPIC} 字就先截短到 ${MAX_TOPIC} 字再加前綴（start_session 的 title 要少於 60 字）。`,
    `     新對話名稱＝${NEW_PREFIX}＋主題，舊對話名稱＝${OLD_PREFIX}＋主題；括號用半形、括號後面不留空格。`,
    `     例：「${EXAMPLE_TITLE}」→ 新「${example.new}」、舊「${example.old}」；「${example.new}」再交接 → 新「${again.new}」、舊「${again.old}」。`,
    `     讀不到名稱（出錯、title 是空的），或拿掉前綴後主題是空的（例：原名只有「${NEW_PREFIX}」）→ 不加前綴。`,
    '     「不加前綴」＝新對話 title 用目前工作的一句話主題、第 3 步不做，舊對話名稱不動。',
    '  2. 用 start_session 開新對話：',
    '     - initiation 用 "user_asked"、context 用 "fresh"',
    '     - title 用第 1 步算出的新對話名稱',
    `     - prompt 寫「這是上一段對話的交接摘要，檔案在 ${path}，請先讀它再接著做。」，後面接上摘要全文`,
    '     - background 寫「這是從舊對話交接過來的：」接一兩句目前的目標（至少 80 字，太短會被拒）',
    '     被擋下、沒開成（回傳說使用者用 Remote Control／遠端控制、或這一輪不能開新對話）時，不要叫使用者重打字：',
    '     - 用同樣的 title、prompt、background、context 再呼叫一次 start_session，只把 initiation 改成 "own_initiative"，會出現一張開新對話的卡片。',
    '     - 卡片出來了 → 第 3 步先不做（新對話還沒開），只回一行：「這場對話開著遠端控制，App 不讓交接按鈕直接開新對話；請點上面的卡片開新對話。」',
    '       之後收到那場新對話的回報時，再照第 3 步把這場改名。',
    `     - 卡片也被擋 → 只回一行：「交接檔已存好：${path}；App 不讓這一輪開新對話，請在桌面 App 的輸入框打「開新對話接手」。」`,
    '  3. 新對話確定開好了，最後才改這場（舊）對話的名稱：先回一句「新對話開好了：連結；這場對話要改名成「舊對話名稱」，如果跳出改名確認卡請按同意。」，',
    '     再用 set_session_title，session_id 填 "self"、title 填第 1 步算出的舊對話名稱（使用者自己取過名字時 App 會先跳確認卡）。',
    '     新對話沒開成就不要改名，舊對話名稱維持原樣；改名失敗（被拒、出錯）也不要重試，在回覆裡多寫一句「舊對話名稱沒改成：原因」。',
    '  - 不加前綴時做完回一行新對話的連結就好。',
    `- 沒有這個工具（例如在終端機）就只回一行：「交接檔已存好：${path}，請開新對話並貼上：請讀 ${path} 接著做」`,
    '- 不要做別的事、不要問問題、不要 /clear。',
  ].join('\n')
}

function charWidth(ch: string): number {
  const code = ch.codePointAt(0) ?? 0
  return code > 0xff && !(code >= 0xff61 && code <= 0xff9f) ? 2 : 1
}

/** 依顯示寬度（全形算 2）截斷，超過加「…」 */
export function fitLabel(text: string, columns: number): string {
  const width = Math.max(8, columns)
  let used = 0
  let out = ''
  for (const ch of Array.from(text)) {
    const w = charWidth(ch)
    if (used + w > width - 1) return `${out.trimEnd()}…`
    used += w
    out += ch
  }

  return out
}

/** 左邊文字能放幾格：扣掉內距、右邊按鈕（留點餘裕） */
export function rowColumns(bodyColumns: number, buttons = 1): number {
  return bodyColumns - 8 - 8 * buttons
}
