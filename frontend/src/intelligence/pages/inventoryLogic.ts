/** Pure figures behind InventoryIntelligence.vue, kept apart from the template so they can be tested. */
import { asNumber, formatCount, NO_VALUE } from '../utils/format'

export type AgeBucket = { value: number; count: number }

/** Gross margin is (sales - COGS) / sales on the group's own payload figures; nothing sold has no margin. */
export const groupGm = (sales?: number, cogs?: number): number | undefined =>
  sales && cogs !== undefined ? Math.round(((sales - cogs) / sales) * 1000) / 10 : undefined

/** Coefficient of variation; the server sends 999 when it could not be computed. */
export function itemCv(value: unknown): string {
  const n = asNumber(value)
  return n === undefined || n >= 999 ? NO_VALUE : formatCount(n, { decimals: 2 })
}

/** Coverage as a percentage; an item with no break-even quantity has none. */
export function coveragePct(item: unknown): number | undefined {
  const c = asNumber((item as Record<string, unknown>).coverage)
  return c === undefined ? undefined : c * 100
}

/** `${value}${suffix}` only for a real number; null renders NO_VALUE, never a fake 0. */
export function suffixed(value: unknown, suffix: string): string {
  const n = asNumber(value)
  return n === undefined ? NO_VALUE : `${n}${suffix}`
}

/** Prior-period change; a 12-month window compares with the prior year, any other window with the prior period of equal length. */
export const deltaBasisFor = (range: string) =>
  range === '12m' ? { deltaBasis: 'PY' as const } : { deltaLabel: 'vs prior period' }

/** Rows past `limit` are capped until "Show all" is chosen. */
export const capRows = <T,>(rows: readonly T[] | undefined, expanded: boolean, limit = 10): T[] =>
  expanded ? [...(rows ?? [])] : (rows ?? []).slice(0, limit)

/** Portfolio split by age zone (0-180d, 181-365d, 365+d); shares are of the FIFO snapshot total. */
export function agingZones(b: Record<string, AgeBucket> | undefined) {
  if (!b) return []
  const sum = (names: string[], k: 'value' | 'count') => names.reduce((s, n) => s + (Number(b[n]?.[k]) || 0), 0)
  const zones = [
    { label: 'Safe stock (0-180d)', names: ['0-30 days', '31-60 days', '61-90 days', '91-180 days'], fill: 'bg-muted-fill' },
    { label: 'At risk (181-365d)', names: ['181-365 days'], fill: 'bg-warn-fill' },
    { label: 'Write-off (365+d)', names: ['365+ days'], fill: 'bg-neg-fill' },
  ].map((z) => ({ label: z.label, fill: z.fill, value: sum(z.names, 'value'), count: sum(z.names, 'count') }))
  const total = zones.reduce((s, z) => s + z.value, 0)
  return zones.map((z) => ({ ...z, pct: total > 0 ? (z.value / total) * 100 : null, total }))
}

type AbcRow = { class?: string; item_count?: number; total_value?: number }

/** Pareto concentration: each ABC class's share of classified sales value, with its share of items. */
export function abcPareto(rows: readonly AbcRow[] | undefined) {
  const list = rows ?? []
  const total = list.reduce((s, r) => s + (Number(r.total_value) || 0), 0)
  const items = list.reduce((s, r) => s + (Number(r.item_count) || 0), 0)
  return list.map((r) => ({
    cls: r.class ?? '',
    value: Number(r.total_value) || 0,
    items: Number(r.item_count) || 0,
    pct: total > 0 ? ((Number(r.total_value) || 0) / total) * 100 : null,
    itemPct: items > 0 ? ((Number(r.item_count) || 0) / items) * 100 : null,
  }))
}
