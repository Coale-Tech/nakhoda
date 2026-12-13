import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
vi.setConfig({ testTimeout: 20000 })

const mocks = vi.hoisted(() => ({ call: vi.fn(async () => ({ rows: [], total: 0 })) }))
vi.mock('frappe-ui', async (orig) => ({ ...(await orig<Record<string, unknown>>()), call: mocks.call }))
vi.mock('vue-router', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  useRoute: () => ({ name: 'MarketingCRMIntelligence', query: {} }),
}))
vi.mock('../helpers/api', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  apiCall: vi.fn(async () => ({})),
}))
vi.mock('../composables/useIntelligenceDashboard', async () => {
  const { computed, ref } = await import('vue')
  const data = {
    period: 'TTM',
    currency: 'INR',
    generated_at: '2026-12-12T10:00:00',
    data_freshness: { latest_activity: '2026-12-10 10:00:00', days_stale: 2 },
    kpis: { total_leads: 100, new_leads: 50, period_label: 'x', period_conversion_rate: 10, won_value: 1000, expired_value: 500, win_rate_by_value: 5 },
    period_start: '2025-12-12',
    period_end: '2026-12-12',
    funnel: [{ label: 'Leads', count: 50, value: null, conversion_from_prev: null }],
    source_performance: [],
    lead_trend: [],
    territory_performance: [],
    owner_performance: [],
    alerts: [
      { key: 'expiry', severity: 'high', title: 'Quotations are expiring', description: 'Value lapsed' },
      { key: 'intake', severity: 'medium', title: 'Leads are unqualified', description: 'Many open' },
    ],
    tab_briefs: {},
  }
  return {
    useIntelligenceDashboard: () => ({
      data: computed(() => data),
      loading: computed(() => false),
      refreshing: ref(false),
      error: ref(null),
      isPermissionError: ref(false),
      warming: ref(false),
      notImplemented: ref(false),
      notImplementedMessage: ref(null),
      hasData: computed(() => true),
      reload: () => {},
      retry: () => {},
    }),
  }
})

import MarketingCRMIntelligence from './MarketingCRMIntelligence.vue'

describe('M7: an action on an alert opens the rows behind it', () => {
  beforeEach(() => mocks.call.mockClear())

  const open = async (label: string) => {
    const w = mount(MarketingCRMIntelligence, {
      attachTo: document.body,
      global: { stubs: { IntelligenceDrillDown: true, RouterLink: true, IntelligenceChart: true } },
    })
    await flushPromises()
    const btn = w.findAll('button').find((b) => b.text() === label)
    expect(btn, `button "${label}"`).toBeDefined()
    await btn!.trigger('click')
    await vi.waitFor(() => expect(mocks.call).toHaveBeenCalled())
    const args = (mocks.call.mock.calls[0] as unknown as [string, { metric: string; filters: string }])[1]
    w.unmount()
    return { metric: args.metric, ...(JSON.parse(args.filters) as Record<string, unknown>) }
  }

  it('"View expired quotations" asks for expired quotations in the period', async () => {
    const params = await open('View expired quotations')
    expect(params).toMatchObject({ metric: 'quotations', status: 'Expired', creation_from: '2025-12-12' })
  })

  it('"View open leads" asks for the unqualified leads', async () => {
    const params = await open('View open leads')
    expect(params).toMatchObject({ metric: 'leads' })
  })
})
