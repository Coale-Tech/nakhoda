/**
 * One status and threshold map for the Tax and Risk dashboards.
 *
 * Both pages rate the same facts (GST return filing, e-invoice coverage) and
 * used to rate them differently: Tax called 95% e-invoice coverage fine and
 * 80-94% "watch", Risk called 80% good, and the same overdue return was
 * "critical" on one page and "high" on the other. A reader switching tabs
 * got two answers for one fact. Everything that rates those facts imports
 * from here, so the answer is the same on both pages.
 */
import type { Severity } from '../utils/status'

/** Word shown when a figure was not measured. One phrase, so it never reads as zero or as fine. */
export const NOT_MEASURED = 'Not measured'

/**
 * Default e-invoice coverage target. The server sends the live value as
 * `einvoice_compliance_info.coverage_target_pct` (Tax) and
 * `gst_status.einvoice_coverage_target_pct` (Risk); this is the fallback for a
 * payload that predates the field.
 */
export const EINVOICE_COVERAGE_TARGET = 95

export interface MarkStatus {
  severity: Severity
  label: string
}

/**
 * Status of a GST return (GSTR-1, GSTR-3B) from the server's status word.
 * Overdue is the only red state: a return that is merely pending, or not yet
 * due, is not a failure. An unmeasured return is never shown as filed.
 */
export function returnStatus(status: string | null | undefined): MarkStatus {
  switch ((status ?? '').trim().toLowerCase()) {
    case 'filed':
    case 'compliant':
      return { severity: 'none', label: 'Filed' }
    case 'not due':
      return { severity: 'none', label: 'Not due' }
    case 'overdue':
      return { severity: 'high', label: 'Overdue' }
    case 'pending':
    case 'due':
      return { severity: 'medium', label: 'Pending' }
    // The server's "Unknown" means no return is logged: unconfirmed filing is never read as low risk (map T1).
    case 'unknown':
      return { severity: 'medium', label: NOT_MEASURED }
    default:
      return { severity: 'none', label: NOT_MEASURED }
  }
}

/**
 * Two-state rating of e-invoice coverage against the target: at or above is
 * covered, below is not. No third band, so 80% reads the same on both pages.
 */
export function einvoiceStatus(
  coveragePct: number | null | undefined,
  target: number | null | undefined = EINVOICE_COVERAGE_TARGET,
): MarkStatus {
  if (coveragePct == null || !Number.isFinite(coveragePct)) {
    return { severity: 'none', label: NOT_MEASURED }
  }
  const limit = target ?? EINVOICE_COVERAGE_TARGET
  return coveragePct >= limit
    ? { severity: 'none', label: 'Covered' }
    : { severity: 'medium', label: 'Below target' }
}

/**
 * Percentage change of `current` on `base`, or null when it has no meaning:
 * a missing or zero base, or a base on the other side of zero (a swing from a
 * 40 payable to a 10 refund is not "-125%").
 */
export function variancePct(current: number | null | undefined, base: number | null | undefined): number | null {
  if (current == null || base == null || !Number.isFinite(current) || !Number.isFinite(base)) return null
  if (base === 0 || current < 0 !== base < 0) return null
  return ((current - base) / Math.abs(base)) * 100
}
