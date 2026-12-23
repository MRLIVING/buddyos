// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
// 日記提醒的純函式（不碰 $；用到 $ 的部分都在 register.tsx）。

import { joinPath } from './home'

/** 幾點以後才提醒（本機時間，24 小時制）。跟收工問日記同一個時間：18:00。要改就改這兩個數字。 */
export const JOURNAL_FROM_HOUR = 18
export const JOURNAL_FROM_MINUTE = 0

/** 多久重新檢查一次（毫秒）：時間到了沒、今天的日記寫了沒 */
export const JOURNAL_CHECK_MS = 5 * 60 * 1000

export const JOURNAL_TEXT = '今天還沒寫日記'
export const JOURNAL_PROMPT = '寫日記'

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

/** 本機日期 YYYY-MM-DD */
export function dayOf(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/** 本機時間到提醒時間了沒（含 18:00 整） */
export function isEvening(date: Date): boolean {
  const minutes = date.getHours() * 60 + date.getMinutes()

  return minutes >= JOURNAL_FROM_HOUR * 60 + JOURNAL_FROM_MINUTE
}

/** user.md 有沒有一行 `- 日記：要`（全形、半形冒號都算） */
export function wantsJournal(userMd: string): boolean {
  return /^[ \t]*-[ \t]*日記[ \t]*[：:][ \t]*要[ \t]*$/m.test(userMd.replace(/\r/g, ''))
}

/** 今天的日記檔：<家>/300_Journal/<YYYY-MM>/<YYYY-MM-DD>.md */
export function journalPath(home: string, date: Date): string {
  const day = dayOf(date)

  return joinPath(home, '300_Journal', day.slice(0, 7), `${day}.md`)
}
