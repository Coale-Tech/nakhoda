/** Pure rules behind ManufacturingIntelligence.vue, kept apart from the template so they can be tested. */
import type { StatItem } from '../components/StatStrip.vue'
import { scoreSeverity, type Severity } from '../utils/status'

/** OEE benchmark. It judges OEE only: completion, efficiency and capacity have their own references. */
export const OEE_BENCHMARK_PCT = 85
export const OEE_WARN_PCT = 65
/** Utilization at or above this is overload; below it is the normal operating range. */
export const OVERLOAD_PCT = 90

export const ALL_TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'oee', label: 'OEE analysis' },
  { id: 'capacity', label: 'Capacity' },
  { id: 'forecast', label: 'Production forecast' },
  { id: 'recommendations', label: 'Recommendations' },
]

/**
 * With no Work Orders the OEE, capacity and forecast tabs have nothing to show but "not measured",
 * which the Overview already says once. Recommendations stay while there are any.
 */
export function visibleTabs(noWorkOrders: boolean, recommendationCount: number) {
  return ALL_TABS.filter((t) =>
    noWorkOrders ? t.id === 'overview' || (t.id === 'recommendations' && recommendationCount > 0) : true,
  ).map((t, value) => ({ ...t, value }))
}

/** OEE is judged against its own benchmark; no other measure borrows it. */
export function oeeSeverity(score: number | undefined | null): Severity {
  return scoreSeverity(score ?? undefined, { good: OEE_BENCHMARK_PCT, warn: OEE_WARN_PCT, higherIsBetter: true })
}

export function oeeTone(score: number | undefined | null): StatItem['tone'] {
  const sev = oeeSeverity(score)
  return sev === 'high' || sev === 'critical' ? 'neg' : sev === 'medium' ? 'warn' : sev === 'low' ? 'pos' : undefined
}

/** Red only for overload. The operating range and headroom are not good or bad, so they carry no colour. */
export function utilizationSeverity(pct: number | null | undefined): Severity {
  return pct !== undefined && pct !== null && !Number.isNaN(pct) && pct >= OVERLOAD_PCT ? 'critical' : 'none'
}

export function utilizationLabel(pct: number | null | undefined): string {
  if (pct === undefined || pct === null || Number.isNaN(pct)) return 'Not measured'
  return pct >= OVERLOAD_PCT ? 'Overloaded' : 'Within capacity'
}
