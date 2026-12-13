import { NO_VALUE } from '../../utils/format'
/**
 * Date/period formatters and helpers for the Financial actuals tabs.
 *
 * The old `formatCurrency` this file exported (a different locale and symbol
 * style) was retired: every consumer now imports `formatMoney` from
 * `../../utils/format` directly (aliased to `formatCurrency` at the import site
 * where the shorter name reads better), so one currency vocabulary is used
 * everywhere on this surface.
 *
 * `formatForeignCurrency` is unrelated to that fork — it renders a value
 * that is already in a *different* currency (e.g. USD exposure on an INR
 * company), so it deliberately keeps its own explicit currency code and
 * en-US notation, matching `formatMoney`'s locale.
 */

export const formatForeignCurrency = (value: number | undefined, currency: string) => {
	if (value === undefined || value === null) return NO_VALUE
	return new Intl.NumberFormat('en-US', {
		style: 'currency',
		currency,
		minimumFractionDigits: 0,
		maximumFractionDigits: 0,
	}).format(value)
}

/**
 * Re-exported rather than redefined: this file previously carried its own
 * byte-identical copy, which is how the surface ended up with thirteen.
 */
export { formatDate } from '../../utils/format'

/** ISO 8601 month, `2026-04`. The period keys the server sends are already `YYYY-MM`. */
export const formatPeriod = (period: string) => {
	if (!period) return NO_VALUE
	const [year, month] = period.split('-')
	return month ? `${year}-${month.padStart(2, '0')}` : year
}

/** One month of a metric: actual (AC), the same month a year earlier (PY) and the signed difference. */
export interface PriorYearRow {
	period: string
	AC: number | null
	PY: number | null
	'ΔPY': number | null
}

/**
 * Joins current-year rows to prior-year rows by month. The server keys each prior-year row to the
 * current-year month it lines up with, so the join is on `period`. A month the prior year has no
 * figure for is a gap (null), never a zero, and carries no variance.
 */
export function withPriorYear<C extends { period: string }, P extends { period: string }>(
	current: C[],
	prior: P[] | undefined,
	field: (row: C) => number | null | undefined,
	priorField: (row: P) => number | null | undefined,
): PriorYearRow[] {
	const py = new Map((prior ?? []).map(p => [p.period, priorField(p) ?? null]))
	return current.map(c => {
		const AC = field(c) ?? null
		const PY = py.get(c.period) ?? null
		return { period: formatPeriod(c.period), AC, PY, 'ΔPY': AC !== null && PY !== null ? AC - PY : null }
	})
}

export const hasPriorYear = (rows: PriorYearRow[]) => rows.some(r => r.PY !== null)

/** 90+ days overdue amount from an aging bucket list (AR or AP). */
export const get90PlusOverdue = (buckets: Array<{ bucket: string; amount: number }> | undefined) => {
	if (!buckets) return null
	const bucket90Plus = buckets.find(b => b.bucket === '90+ Days' || b.bucket === '90+')
	return bucket90Plus?.amount ?? 0
}

/** GL control-account balance worth showing: only when it parts from the invoice total. */
export const glBalanceDiffers = (gl: number | null | undefined, total: number | undefined) =>
	Number.isFinite(gl) && Math.abs((gl as number) - (total ?? 0)) >= 1
