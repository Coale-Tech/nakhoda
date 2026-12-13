/** Pure logic behind the Tax page: the legal register order and the GSTR-3B dot calendar. */
import type { Severity } from '../utils/status'

export interface LegalRow {
  name?: string
  title?: string
  exposure?: number | null
  next_date?: string | null
  next_date_label?: string | null
  due_in_days?: number | null
  overdue?: boolean
}

export type DotStatus = 'filed' | 'overdue' | 'pending' | 'notdue' | 'unknown'

/** Days left inside which a matter is flagged amber; the server's due-soon window. */
const SOON_DAYS = 14

/** Overdue is red, close is amber, a dated matter is green, and a matter with no date is "none", never green. */
export function legalSeverity(row: LegalRow): Severity {
  if (row.overdue) return 'high'
  if (row.due_in_days == null) return 'none'
  return row.due_in_days <= SOON_DAYS ? 'medium' : 'low'
}

/** Overdue first, then the nearest binding date, undated last, ties by the larger exposure. */
export function sortLegalRows<T extends LegalRow>(rows: readonly T[]): T[] {
  return [...rows].sort((a, b) => {
    if (!!a.overdue !== !!b.overdue) return a.overdue ? -1 : 1
    if ((a.next_date == null) !== (b.next_date == null)) return a.next_date == null ? 1 : -1
    if (a.next_date && b.next_date && a.next_date !== b.next_date) return a.next_date.localeCompare(b.next_date)
    return (b.exposure ?? 0) - (a.exposure ?? 0)
  })
}

/** "Reply 2026-12-01, overdue by 3 days" / "Hearing 2027-01-04, in 20 days" / null when the matter has no date. */
export function legalDeadline(row: LegalRow): { label: string; date: string; note: string } | null {
  if (!row.next_date) return null
  const d = row.due_in_days
  const plural = (n: number) => `${n} ${n === 1 ? 'day' : 'days'}`
  const note = d == null ? '' : row.overdue ? `overdue by ${plural(-d)}` : d === 0 ? 'due today' : `in ${plural(d)}`
  return { label: row.next_date_label || 'Due', date: row.next_date, note }
}

/** The 12 fiscal-year months as dots: a logged state wins, a month not yet reached is "not due", an unlogged past month is "unknown". */
export function gstr3bDots(
  periods: readonly Record<string, unknown>[],
  fyStart: string | null | undefined,
  runningMonth: string,
  monthAbbr: readonly string[],
): { key: string; label: string; status: DotStatus }[] {
  if (!fyStart) return []
  const byPeriod: Record<string, DotStatus> = {}
  for (const p of periods) {
    const period = String(p.period ?? '')
    if (p.filing_state === 'filed') byPeriod[period] = 'filed'
    else if (p.overdue) byPeriod[period] = 'overdue'
    else if (p.filing_state === 'not_filed' || p.filing_state === 'not_logged') byPeriod[period] = 'pending'
    else byPeriod[period] = 'unknown'
  }
  const [fyY, fyM] = fyStart.split('-').map(Number)
  return Array.from({ length: 12 }, (_, i) => {
    let m = fyM + i
    let y = fyY
    if (m > 12) {
      m -= 12
      y++
    }
    const key = `${y}-${String(m).padStart(2, '0')}`
    return { key, label: monthAbbr[m - 1] ?? '', status: byPeriod[key] ?? (key >= runningMonth ? 'notdue' : 'unknown') }
  })
}
