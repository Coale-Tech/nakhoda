import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const payload = vi.hoisted(() => ({ current: null as Record<string, unknown> | null }))

vi.mock('vue-router', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  useRoute: () => ({ name: 'RiskIntelligence', query: {} }),
}))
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

import RiskIntelligence from './RiskIntelligence.vue'

const suppliers = Array.from({ length: 12 }, (_, i) => ({
  supplier: `SUP-${i + 1}`,
  supplier_name: `Supplier ${i + 1}`,
  outstanding: 700_000 - i * 20_000,
  avg_overdue_days: 10 + i,
  risk_category: ['High', 'Medium', 'Low'][i % 3],
  risk_score: 70 - (i % 3) * 25,
}))
const concentration = [
  { customer: 'CUST-001', customer_name: 'Customer 01', revenue: 1_840_000, revenue_share: 18.4 },
  { customer: 'CUST-002', customer_name: 'Customer 02', revenue: 1_200_000, revenue_share: 12 },
]

const site = (extra: { suppliers?: number; customers?: number }) => ({
  status: 'success',
  payables_risk: {
    total_outstanding: 2_900_000,
    high_risk_suppliers: 4,
    supplier_risk_scores: suppliers,
    ...(extra.suppliers == null ? {} : { supplier_risk_scores_total: extra.suppliers }),
  },
  cashflow_risk: {
    top_customer_share: 18.4,
    concentration_limit_pct: 20,
    customer_concentration: concentration,
    ...(extra.customers == null ? {} : { customer_concentration_total: extra.customers }),
  },
})

async function openTab(w: ReturnType<typeof mount>, label: string) {
  const tab = w.findAll('[role="tab"]').find((t) => t.text() === label)
  expect(tab, `tab ${label}`).toBeTruthy()
  await tab!.trigger('mousedown', { button: 0 })
  await nextTick()
  await flushPromises()
}

async function page(data: Record<string, unknown>, tab: string) {
  payload.current = data
  const w = mount(RiskIntelligence, { global: { stubs: { IntelligenceDrillDown: true, RouterLink: true, IntelligenceChart: true } } })
  await flushPromises()
  await openTab(w, tab)
  return w
}

describe('Risk lists read "Top N of M" when the server sent the true total', () => {
  beforeEach(() => {
    payload.current = null
  })

  it('suppliers: counts the whole scored set, not the list it sent', async () => {
    const w = await page(site({ suppliers: 88 }), 'Payables risk')
    expect(w.text()).toContain('Top 10 of 88 suppliers, by amount owed')
    expect(w.text()).toContain('of 88 scored')
    w.unmount()
  })

  it('suppliers: without a total it falls back to the length of the list it was sent', async () => {
    const w = await page(site({}), 'Payables risk')
    expect(w.text()).toContain('Top 10 of 12 suppliers, by amount owed')
    expect(w.text()).toContain('of 12 scored')
    w.unmount()
  })

  it('concentration: "Top 2 of 40 customers" with a total, "Top 2 customers" without', async () => {
    let w = await page(site({ customers: 40 }), 'Cash flow risk')
    expect(w.text()).toContain('Top 2 of 40 customers by revenue share')
    w.unmount()
    w = await page(site({}), 'Cash flow risk')
    expect(w.text()).toContain('Top 2 customers by revenue share')
    expect(w.text()).not.toMatch(/Top 2 of \d+ customers/)
    w.unmount()
  })
})
