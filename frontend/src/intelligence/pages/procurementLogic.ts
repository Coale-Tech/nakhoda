/** Pure page logic for ProcurementIntelligence.vue, kept apart so it can be tested without mounting the page. */

/** First `limit` rows, or all of them once the table is expanded. A missing list is an empty one. */
export const capRowsOf = <T>(rows: readonly T[] | undefined, expanded: boolean | undefined, limit = 10): T[] =>
  expanded ? [...(rows ?? [])] : (rows ?? []).slice(0, limit)

interface RateRange { min_rate?: number | null; max_rate?: number | null }

/** Position of a rate on the item's lowest-to-highest line, 0-100; a single-price or unmeasured item sits mid-line. */
export function priceMark(item: RateRange, rate: number | null | undefined): number {
  const lo = item.min_rate
  const hi = item.max_rate
  if (rate == null || lo == null || hi == null || hi <= lo) return 50
  return Math.min(100, Math.max(0, ((rate - lo) / (hi - lo)) * 100))
}

/** Concentration rows with the running share of period spend; bars sit on the 0-100% scale. */
export function concentrationRows<T extends { concentration_pct?: number | null }>(rows: readonly T[] | undefined) {
  let cum = 0
  return (rows ?? []).map(s => {
    cum += s.concentration_pct ?? 0
    return { ...s, width: Math.min(100, s.concentration_pct ?? 0), cum: Math.min(100, cum) }
  })
}

/** Suppliers that have a score, best first; the input is not reordered. */
export function topScoredSuppliers<T extends { overall_score?: number | null }>(rows: readonly T[] | undefined, limit = 15): T[] {
  return (rows ?? [])
    .filter(s => Number.isFinite(s.overall_score))
    .sort((a, b) => (b.overall_score as number) - (a.overall_score as number))
    .slice(0, limit)
}

/** Risk band for a 0-100 score (lower is better); undefined when the score is not measured. */
export function riskLabel(score: number | null | undefined, bands: { good: number; warn: number }): string | undefined {
  if (score === null || score === undefined || Number.isNaN(score)) return undefined
  if (score <= bands.good) return 'Low risk'
  if (score <= bands.warn) return 'Medium risk'
  return 'High risk'
}

/**
 * Months at the start or end of the window with nothing in them are not drawn: a ledger that stops
 * early would otherwise plot as a collapse to zero. They are returned by name instead.
 */
export function trimEmptyMonths<T extends { period: string }>(
  rows: T[],
  value: (r: T) => number | null | undefined,
  label: (period: string) => string,
) {
  const has = (r: T) => (value(r) ?? 0) > 0
  const first = rows.findIndex(has)
  if (first < 0) return { rows: [] as T[], dropped: rows.map(r => label(r.period)) }
  const last = rows.length - 1 - [...rows].reverse().findIndex(has)
  return {
    rows: rows.slice(first, last + 1),
    dropped: [...rows.slice(0, first), ...rows.slice(last + 1)].map(r => label(r.period)),
  }
}
