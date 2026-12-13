/** Pure rules behind the Customers tabs: quadrant split, bar and cohort shading, ranking caps. */

// Quadrants split the whole scorecard at its own median margin and median consistency; a
// customer is "high" only when strictly above the median (many customers share the median
// consistency of a single active month).
export type Quadrant = 'Stars' | 'Cash traps' | 'Growing' | 'Drag'

export interface QuadrantInput {
  margin_pct: number | null
  consistency_score: number | null
}

export function median(xs: number[]): number | null {
  if (!xs.length) return null
  const s = [...xs].sort((a, b) => a - b)
  const n = s.length
  return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2
}

export function quadrantCut(rows: QuadrantInput[]): { margin: number; consistency: number } | null {
  const m = median(rows.filter(r => r.margin_pct != null).map(r => Number(r.margin_pct)))
  const k = median(rows.filter(r => r.consistency_score != null).map(r => Number(r.consistency_score)))
  return m != null && k != null ? { margin: m, consistency: k } : null
}

/** A customer missing either figure has no quadrant: it is never read as zero. */
export function quadrantOf(r: QuadrantInput, cut: { margin: number; consistency: number } | null): Quadrant | null {
  if (!cut || r.margin_pct == null || r.consistency_score == null) return null
  const hiMargin = Number(r.margin_pct) > cut.margin
  const hiConsistency = Number(r.consistency_score) > cut.consistency
  return hiMargin ? (hiConsistency ? 'Stars' : 'Growing') : (hiConsistency ? 'Cash traps' : 'Drag')
}

export const barPct = (value: number | null | undefined, max: number): string =>
  `${max > 0 && typeof value === 'number' ? Math.max(0, Math.min(100, (value / max) * 100)) : 0}%`

/** Single-hue shade for a retention cell from M1 on: the accent, stronger as the share nears the best cell; the figure stays printed. */
export const cohortShade = (v: number, max: number): Record<string, string> => ({
  backgroundColor: `color-mix(in srgb, var(--app-accent) ${max > 0 ? Math.round(Math.min(1, Math.max(0, v) / max) * 55) : 0}%, transparent)`,
})

/** A ranking shows its first `limit` rows until the reader asks for all of them. */
export function capRows<T>(rows: T[], expanded: boolean | undefined, limit = 10): T[] {
  return expanded ? rows : rows.slice(0, limit)
}

/** Share of the recommended credit limit already used. With no limit recommended there is nothing to judge: 0 and low, and the page does not draw the block. */
export function creditUse(outstanding: number | null | undefined, limit: number): { usedPct: number; severity: 'high' | 'medium' | 'low' } {
  const usedPct = limit > 0 ? Math.round(((outstanding ?? 0) / limit) * 100) : 0
  return { usedPct, severity: usedPct >= 100 ? 'high' : usedPct >= 80 ? 'medium' : 'low' }
}

export interface CustomerVerdictInput {
  /** Churn score as a whole-number percentage, undefined when the server did not measure it. */
  churnScorePct?: number
  /** The server's churn label (Low, Medium, High, Critical) or 'Unknown'. */
  churnRisk: string
  healthScore?: number
  /** The server's health label, or 'Unknown'. */
  healthStatus: string
  overdueCount?: number
  /** Outstanding amount already formatted in the customer's currency, or undefined when not measured. */
  outstandingText?: string
  /** Share of the recommended credit limit used; only passed when a limit is recommended. */
  creditUsedPct?: number
}

/**
 * One sentence that leads the customer page, made only of figures the page already shows and the
 * labels the server already assigned. A figure that was not measured says so; none is read as zero.
 */
export function customerVerdict(v: CustomerVerdictInput): string {
  const known = (label: string) => label && label !== 'Unknown'
  const clauses: string[] = []

  clauses.push(
    v.churnScorePct === undefined
      ? 'Churn risk is not measured'
      : `Churn risk is ${v.churnScorePct}%${known(v.churnRisk) ? `, ${v.churnRisk.toLowerCase()}` : ''}`,
  )
  clauses.push(
    v.healthScore === undefined
      ? 'health is not measured'
      : `health is ${known(v.healthStatus) ? `${v.healthStatus.toLowerCase()} at ` : ''}${Math.round(v.healthScore)} of 100`,
  )

  if (v.overdueCount === undefined) {
    clauses.push('overdue invoices are not measured')
  } else if (v.overdueCount === 0) {
    clauses.push('no invoices are overdue')
  } else {
    clauses.push(
      `${v.overdueCount} ${v.overdueCount === 1 ? 'invoice is' : 'invoices are'} overdue` +
        (v.outstandingText ? `, ${v.outstandingText} outstanding` : ''),
    )
  }

  if (v.creditUsedPct !== undefined) clauses.push(`${v.creditUsedPct}% of the recommended credit limit is used`)

  return `${clauses.join('; ')}.`
}
