// SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
// SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
// SPDX-License-Identifier: MIT
// 找「家」（助理資料夾）要用的路徑純函式。步驟跟 hooks/lib/find-home.sh、skills/buddyos/rules/find-home.md 同一套：
// ① 從對話資料夾往上找（開在哪個助理資料夾就用哪個）② 不在助理資料夾才看 plugin 設定 assistant_dir ③ 地址卡 ~/.buddyos/home
// （舊版是 設定 → 地址卡 → 往上找）；家＝底下同時有 000_Agent/ 和身分牌 .buddyos.env。
// 這裡只放純函式，實際讀檔在 register.tsx（$ 只傳給同檔的函式）。Windows 路徑（反斜線、C:\）也照顧到。

/** 這個資料夾用哪種分隔符（Windows 路徑只有反斜線時用反斜線） */
function sepOf(dir: string): string {
  return dir.includes('\\') && !dir.includes('/') ? '\\' : '/'
}

/** 接路徑：去掉 dir 結尾的斜線，再用同一種分隔符接上 */
export function joinPath(dir: string, ...parts: string[]): string {
  const sep = sepOf(dir)
  const base = dir.replace(/[\\/]+$/, '')

  return [base === '' ? sep : base, ...parts].join(sep).replace(/^([\\/])[\\/]+/, '$1')
}

/** 上一層資料夾；已經是根目錄（/、C:\）就回 undefined */
export function parentDir(dir: string): string | undefined {
  const trimmed = dir.replace(/[\\/]+$/, '')
  if (trimmed === '' || /^[A-Za-z]:$/.test(trimmed)) return undefined
  const cut = Math.max(trimmed.lastIndexOf('/'), trimmed.lastIndexOf('\\'))
  if (cut < 0) return undefined
  if (cut === 0) return trimmed.slice(0, 1)
  const up = trimmed.slice(0, cut)

  return /^[A-Za-z]:$/.test(up) ? `${up}${trimmed[cut]}` : up
}

/** 地址卡（~/.buddyos/home）第一行；空的回 undefined */
export function cardPath(text: string): string | undefined {
  const line = text.replace(/\r/g, '').split('\n')[0]?.trim() ?? ''

  return line === '' ? undefined : line
}

/** 設定裡填的路徑：~/ 開頭換成家目錄 */
export function expandHome(path: string, userHome: string | undefined): string | undefined {
  const p = path.trim()
  if (p === '') return undefined
  if (p === '~' || p.startsWith('~/') || p.startsWith('~\\')) {
    if (userHome === undefined || userHome === '') return undefined
    return p === '~' ? userHome : joinPath(userHome, p.slice(2))
  }

  return p
}
