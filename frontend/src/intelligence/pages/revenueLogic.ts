/** Pure rules behind the Revenue tabs: actual vs forecast series, delta guard, daily payment shares, the page's top strip. */
import type { StatItem } from '../components/StatStrip.vue'
import { asNumber, fmtInt, fmtSigned } from '../utils/format'

export interface ProjectionInput {
  period: string
  revenue?: number | null
  is_forecast?: boolean
}

/**
 * Monthly revenue as actual (AC, solid) and forecast (FC, dotted) columns. The last actual
 * month is repeated in FC so the dotted line starts where the solid one ends.
 */
export function projectionSeries(
  rows: ProjectionInput[],
  label: (period: string) => string,
): Record<string, unknown>[] | null {
  if (!rows.length) return null
  const byPeriod = new Map<string, { revenue: number; is_forecast: boolean }>()
  for (const r of rows) {
    const b = byPeriod.get(r.period) ?? { revenue: 0, is_forecast: false }
    b.revenue += r.revenue ?? 0
    if (r.is_forecast) b.is_forecast = true
    byPeriod.set(r.period, b)
  }
  const data = Array.from(byPeriod.keys()).sort().map(p => {
    const { revenue, is_forecast } = byPeriod.get(p)!
    return { period: label(p), AC: is_forecast ? null : revenue, FC: is_forecast ? revenue : null } as Record<string, unknown>
  })
  const lastActual = data.map(d => d.AC !== null).lastIndexOf(true)
  if (lastActual >= 0 && lastActual < data.length - 1) data[lastActual].FC = data[lastActual].AC
  return data
}

/** A growth figure is shown only when it was measured and the period it compares with had sales. */
export const showsDelta = (growth: number | null, priorRevenue: number | null | undefined): growth is number =>
  growth !== null && (priorRevenue ?? 0) > 0

export interface DailyMix {
  sale_date: string
  Cash?: number
  Credit?: number
  total?: number
}

/** Each day's cash and credit as a share of that day's net sales; days without sales have no share and are left out. */
export function dailyCashShares(days: DailyMix[]): { day: string; Cash: number; Credit: number }[] {
  return days
    .filter(d => (d.total ?? 0) > 0)
    .map(d => ({
      day: d.sale_date,
      Cash: ((d.Cash ?? 0) / (d.total as number)) * 100,
      Credit: ((d.Credit ?? 0) / (d.total as number)) * 100,
    }))
}

export interface Trailing12 {
  growth_pct?: number | null
  basis?: string
}

/** Customers at High or Critical churn risk; null (not measured) when the payload has no distribution. */
export function atRiskCount(distribution: Record<string, number> | undefined): number | null {
  return distribution ? (distribution.High ?? 0) + (distribution.Critical ?? 0) : null
}

/** Revenue and customer figures in one strip. A missing figure stays null (shown as not measured), never 0. */
export function topStripItems(
  salesSummary: Record<string, number>,
  trailing: Trailing12 | null,
  revenueBasis: unknown,
  atRisk: number | null,
): StatItem[] {
  const growth = asNumber(trailing?.growth_pct)
  return [
    {
      label: 'Net sales',
      amount: asNumber(salesSummary.total_revenue) ?? null,
      sublabel: revenueBasis === 'net_of_tax' ? 'Net of tax' : undefined,
    },
    {
      label: 'Net sales growth, trailing 12 months',
      value: growth === undefined ? null : fmtSigned(growth, { unit: '%' }),
      sublabel: trailing?.basis,
      tone: growth !== undefined && growth < 0 ? 'neg' : undefined,
    },
    // The server sends 0 for the margin of a window with no revenue; that is not a measurement.
    { label: 'Gross margin %', percent: asNumber(salesSummary.total_revenue) ? (asNumber(salesSummary.overall_margin) ?? null) : null },
    {
      label: 'Customers at risk',
      value: atRisk == null ? null : fmtInt(atRisk),
      sublabel: 'High or critical churn risk',
      tone: (atRisk ?? 0) > 0 ? 'neg' : undefined,
    },
  ]
}
