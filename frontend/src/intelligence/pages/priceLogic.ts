/** Pure page logic for PriceIntelligence.vue, kept apart so it can be tested without mounting the page. */

/** Rows with a margin, worst first. Rows without one (no invoiced cost) are not margin rows. The input is not reordered. */
export function measuredMargins<T extends { margin_pct?: number | null }>(rows: readonly T[]): T[] {
  return rows.filter(r => r.margin_pct != null).sort((a, b) => (a.margin_pct as number) - (b.margin_pct as number))
}

/** Rows whose margin per unit is known and negative: sold below cost. An unknown margin is not a loss. */
export function soldBelowCost<T extends { margin_per_unit?: number | null }>(rows: readonly T[]): T[] {
  return rows.filter(r => r.margin_per_unit != null && r.margin_per_unit < 0)
}

/** Signed % change against the prior window; null when there is nothing to compare with. */
export function change(current: number | null | undefined, prior: number | null | undefined): number | null {
  if (current == null || prior == null || prior === 0) return null
  return ((current - prior) / Math.abs(prior)) * 100
}

/** Change of a percentage in percentage points; null when there is nothing to compare with. */
export function changePp(current: number | null | undefined, prior: number | null | undefined): number | null {
  if (current == null || prior == null) return null
  return current - prior
}

/** Discount given as a share of list value, (list - invoiced) / list, in percent; null without a list value. */
export function discountPct(row: { list_value?: number | null; discount_value?: number | null }): number | null {
  if (row.list_value == null || row.discount_value == null || !(row.list_value > 0)) return null
  return (row.discount_value / row.list_value) * 100
}

/** Months that cover the whole window: the window start (when not on the 1st) and the running month are partial. */
export function wholeMonths(months: string[], period: { start?: string | null; end?: string | null } | undefined): string[] {
  const start = period?.start
  const first = start && start.slice(8, 10) !== '01' ? start.slice(0, 7) : null
  const running = (period?.end ?? '').slice(0, 7)
  return months.filter(m => m !== first && m !== running)
}
