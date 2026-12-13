import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import {
  abcPareto,
  agingZones,
  capRows,
  coveragePct,
  deltaBasisFor,
  groupGm,
  itemCv,
  suffixed,
} from './inventoryLogic'

const payload = vi.hoisted(() => ({ current: null as Record<string, unknown> | null }))

vi.mock('../helpers/api', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  apiCall: vi.fn(async () => ({})),
}))
vi.mock('../composables/useIntelligenceDashboard', async () => {
  const { computed, ref } = await import('vue')
  return {
    useIntelligenceDashboard: () => ({
      data: computed(() => payload.current),
      loading: computed(() => false),
      refreshing: ref(false),
      error: ref(null),
      isPermissionError: ref(false),
      warming: ref(false),
      notImplemented: ref(false),
      notImplementedMessage: ref(null),
      hasData: computed(() => payload.current !== null),
      reload: () => {},
      retry: () => {},
    }),
  }
})

import InventoryIntelligence from './InventoryIntelligence.vue'

const bucket = (count: number, value: number) => ({ count, value })
const BUCKETS = {
  '0-30 days': bucket(0, 0),
  '31-60 days': bucket(1, 100),
  '61-90 days': bucket(0, 0),
  '91-180 days': bucket(3, 700),
  '181-365 days': bucket(2, 150),
  '365+ days': bucket(1, 50),
}

describe('I5: aging fills carry the meaning, not decoration', () => {
  const zones = agingZones(BUCKETS)

  it('is grey when safe, amber at risk and red for write-off', () => {
    expect(zones.map((z) => [z.label, z.fill])).toEqual([
      ['Safe stock (0-180d)', 'bg-muted-fill'],
      ['At risk (181-365d)', 'bg-warn-fill'],
      ['Write-off (365+d)', 'bg-neg-fill'],
    ])
  })

  it('splits the buckets at 180 and 365 days and loses none of them', () => {
    expect(zones.map((z) => z.value)).toEqual([800, 150, 50])
    expect(zones.map((z) => z.count)).toEqual([4, 2, 1])
    expect(zones.reduce((s, z) => s + z.value, 0)).toBe(1000)
  })

  it('states shares of the snapshot total, which sum to 100', () => {
    expect(zones.map((z) => z.pct)).toEqual([80, 15, 5])
    expect(zones.every((z) => z.total === 1000)).toBe(true)
  })

  it('has no zones without buckets and no share for an empty total', () => {
    expect(agingZones(undefined)).toEqual([])
    const empty = agingZones({ '0-30 days': bucket(0, 0) })
    expect(empty.map((z) => z.pct)).toEqual([null, null, null])
  })
})

describe('X8: capped rankings', () => {
  const rows = Array.from({ length: 25 }, (_, i) => i)

  it('shows ten rows until expanded, twenty when asked', () => {
    expect(capRows(rows, false)).toHaveLength(10)
    expect(capRows(rows, false, 20)).toHaveLength(20)
    expect(capRows(rows, true)).toHaveLength(25)
  })

  it('copes with no rows and does not alias the payload', () => {
    expect(capRows(undefined, false)).toEqual([])
    const all = capRows(rows, true)
    all.pop()
    expect(rows).toHaveLength(25)
  })
})

describe('X5: every delta states its basis', () => {
  it('compares a 12-month window with the prior year', () => {
    expect(deltaBasisFor('12m')).toEqual({ deltaBasis: 'PY' })
  })

  it('names the prior period for any other window', () => {
    for (const range of ['3m', '6m', 'all', 'custom:2026-01-01:2026-03-31']) {
      expect(deltaBasisFor(range)).toEqual({ deltaLabel: 'vs prior period' })
    }
  })
})

describe('X4: a missing value is "-", never 0', () => {
  it('prints the dash for an unknown coefficient of variation and for the server sentinel 999', () => {
    expect(itemCv(null)).toBe('-')
    expect(itemCv(undefined)).toBe('-')
    expect(itemCv(999)).toBe('-')
    expect(itemCv(0.36)).toBe('0.36')
    expect(itemCv(0)).not.toBe('-')
  })

  it('has no coverage without a break-even quantity, and a real coverage as a percentage', () => {
    expect(coveragePct({ coverage: null })).toBeUndefined()
    expect(coveragePct({})).toBeUndefined()
    expect(coveragePct({ coverage: 1.5 })).toBe(150)
    expect(coveragePct({ coverage: 0 })).toBe(0)
  })

  it('suffixes only real numbers', () => {
    expect(suffixed(null, 'd')).toBe('-')
    expect(suffixed(undefined, 'd')).toBe('-')
    expect(suffixed(12, 'd')).toBe('12d')
  })

  it('has no gross margin for a group with no sales or no cost', () => {
    expect(groupGm(0, 5)).toBeUndefined()
    expect(groupGm(undefined, 5)).toBeUndefined()
    expect(groupGm(100, undefined)).toBeUndefined()
    expect(groupGm(100, 60)).toBe(40)
    expect(groupGm(100, 100)).toBe(0)
  })
})

describe('ABC Pareto (I3 on the page)', () => {
  const rows = [
    { class: 'A', item_count: 10, total_value: 80 },
    { class: 'B', item_count: 30, total_value: 15 },
    { class: 'C', item_count: 60, total_value: 5 },
  ]

  it('gives each class its share of value and of items, each summing to 100', () => {
    const p = abcPareto(rows)
    expect(p.map((r) => r.pct)).toEqual([80, 15, 5])
    expect(p.map((r) => r.itemPct)).toEqual([10, 30, 60])
  })

  it('has no share rather than a zero share when there is no value', () => {
    const p = abcPareto([{ class: 'A', item_count: 0, total_value: 0 }])
    expect(p[0].pct).toBeNull()
    expect(p[0].itemPct).toBeNull()
    expect(abcPareto(undefined)).toEqual([])
  })
})

/** A site with no stock at all: every section present but empty. */
const EMPTY_SITE = {
  status: 'success',
  base_currency: 'USD',
  company: 'Test Co',
  generated_at: '2026-12-12T10:00:00',
  period: { start: '2025-12-12', end: '2026-12-12' },
  stock_overview: { total_skus: 0, total_qty: 0, total_value: 0, out_of_stock_count: 0, by_item_group: [] },
  turnover_analysis: { by_product_group: [], overall_turnover_ratio: null, days_sales_inventory: null },
  aging_analysis: { age_buckets: {}, by_product_group: [], oldest_items: [], total_items_analyzed: 0 },
  warehouse_analysis: { by_warehouse: [], total_stock_value: 0, total_warehouses: 0 },
  transfer_recommendations: [],
  procurement_insights: { reorder_needed: [], pending_orders: [] },
  abc_xyz: null,
  demand_planning: null,
  tab_briefs: {},
}

describe('X17: an empty site renders every tab without broken values', () => {
  beforeEach(() => {
    payload.current = EMPTY_SITE
  })

  async function mountAt(tab: string) {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', name: 'InventoryIntelligence', component: { template: '<div />' } }],
    })
    await router.push({ path: '/', query: { tab } })
    await router.isReady()
    const w = mount(InventoryIntelligence, {
      global: { plugins: [router], stubs: { IntelligenceDrillDown: true, IntelligenceChart: true, RouterLink: true } },
    })
    await flushPromises()
    return w
  }

  for (const tab of ['overview', 'turnover', 'abc-xyz', 'itemwise-be', 'aging', 'warehouses', 'procurement']) {
    it(`${tab} renders with no NaN, undefined or null`, async () => {
      const w = await mountAt(tab)
      expect(w.text().length).toBeGreaterThan(0)
      expect(w.text()).not.toMatch(/NaN|undefined|\bnull\b|Infinity/)
    })
  }
})
