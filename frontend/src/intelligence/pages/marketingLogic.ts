/** Pure logic of the Marketing and CRM page: thresholds, month series and rate rules, kept out of the component so they can be tested. */

export interface TrendPoint {
  month: string
  leads: number
  converted: number
}

/** Rates on fewer leads than this are grey, show their base as `n =` and carry no verdict (same floor as the server brief). */
export const MIN_RATE_LEADS = 50
/** One conversion threshold for the channel dot and the territory bar. */
export const LOW_CONVERSION_PCT = 3
/** Win rate by value below this is flagged in the strip's sublabel. */
export const LOW_WIN_RATE_PCT = 20
/** An owner's gap to the team rate smaller than this many points is noise and is not coloured. */
export const OWNER_GAP_PP = 2

export const lowSample = (leads: number): boolean => leads < MIN_RATE_LEADS
export const isLowConversion = (rate: number | null, leads: number): boolean => rate != null && !lowSample(leads) && rate < LOW_CONVERSION_PCT

/** Converted over leads in percent; null with no leads, never 0. */
export function conversionRate(row: { leads: number; converted: number }): number | null {
  return row.leads > 0 ? (row.converted / row.leads) * 100 : null
}

/** An owner's conversion rate minus the team rate, in percentage points. Null below the leads floor or without a team rate. */
export function ownerGap(row: { leads: number; conversion_rate: number | null }, teamRate: number | null | undefined): number | null {
  return teamRate == null || row.conversion_rate == null || lowSample(row.leads) ? null : row.conversion_rate - teamRate
}

/** `YYYY-MM` shifted by `n` months. */
export function shiftMonth(month: string, n: number): string {
  const [y, mo] = month.split('-').map(Number)
  const t = y * 12 + (mo - 1) + n
  return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, '0')}`
}

export interface MonthPoint extends TrendPoint {
  /** Leads in the same month a year earlier; null before the series begins. */
  py: number | null
}

/** The latest 12 calendar months with data, each beside the same month a year earlier. A month with no leads is zero, not a gap. */
export function monthSeries(rows: readonly TrendPoint[]): MonthPoint[] {
  if (!rows.length) return []
  const byMonth = new Map(rows.map((r) => [r.month, r]))
  const first = rows[0].month
  const last = rows[rows.length - 1].month
  const start = shiftMonth(last, -11) > first ? shiftMonth(last, -11) : first
  const out: MonthPoint[] = []
  for (let m = start; m <= last; m = shiftMonth(m, 1)) {
    const py = shiftMonth(m, -12)
    out.push({
      month: m,
      leads: byMonth.get(m)?.leads ?? 0,
      converted: byMonth.get(m)?.converted ?? 0,
      py: py >= first ? (byMonth.get(py)?.leads ?? 0) : null,
    })
  }
  return out
}

export interface RecentMonth extends TrendPoint {
  /** Month-on-month change in leads, %; null when the month before had none (no base). */
  mom: number | null
  /** Conversion rate of the month's leads; null with no leads. */
  rate: number | null
}

/** The last six calendar months with month-on-month change, over the zero-filled series so a quiet month shows as zero. */
export function recentMonths(rows: readonly TrendPoint[]): RecentMonth[] {
  const filled = monthSeries(rows).slice(-7)
  return filled
    .map((p, i, a) => {
      const prev = i > 0 ? a[i - 1].leads : 0
      return {
        month: p.month,
        leads: p.leads,
        converted: p.converted,
        mom: prev > 0 ? ((p.leads - prev) / prev) * 100 : null,
        rate: p.leads > 0 ? (p.converted / p.leads) * 100 : null,
      }
    })
    .slice(-6)
}
