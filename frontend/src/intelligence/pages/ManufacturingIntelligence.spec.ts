import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  ALL_TABS,
  OEE_BENCHMARK_PCT,
  OEE_WARN_PCT,
  OVERLOAD_PCT,
  oeeSeverity,
  oeeTone,
  utilizationLabel,
  utilizationSeverity,
  visibleTabs,
} from './manufacturingLogic'

const payload = vi.hoisted(() => ({ current: null as Record<string, unknown> | null }))

vi.mock('vue-router', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  useRoute: () => ({ name: 'ManufacturingIntelligence', query: {} }),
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

import ManufacturingIntelligence from './ManufacturingIntelligence.vue'

/** What the endpoint returns on a site with no Work Orders (scratch site, YTD). */
const EMPTY_SITE = {
  period: 'YTD',
  generated_at: '2026-12-12T12:23:47',
  period_start: '2026-01-01',
  period_end: '2026-12-12',
  companies: ['JKM Chemtrade'],
  production_metrics: {
    total_work_orders: 0,
    completed_orders: 0,
    completion_rate_pct: null,
    total_production_qty: 0,
    planned_production_qty: 0,
    quantity_achievement_pct: null,
    monthly_growth_rate: null,
    pending_material_requests: 2,
    production_health: 'No Work Orders recorded, 2 pending material requests need action',
    production_health_severity: 'medium',
  },
  oee_analysis: { message: 'No workstation data available for OEE calculation' },
  quality_metrics: { quality_data_note: 'First pass yield needs a QC doctype not present on this site' },
  capacity_utilization: { message: 'No workstation capacity data available' },
  bottleneck_analysis: { message: 'No data available for bottleneck analysis' },
  production_forecast: { message: 'Insufficient data for production forecasting' },
  recommendations: [] as unknown[],
  tab_briefs: {
    oee: { severity: 'medium', headline: 'OEE is unmeasurable: 0 Work Orders recorded.' },
  },
}

const withOrders = () => ({
  ...EMPTY_SITE,
  production_metrics: { ...EMPTY_SITE.production_metrics, total_work_orders: 4, completed_orders: 3, completion_rate_pct: 75 },
  recommendations: [{ priority: 'high', title: 'Fix it', description: 'Do it' }],
})

function page() {
  return mount(ManufacturingIntelligence, {
    global: { stubs: { IntelligenceDrillDown: true, RouterLink: true, IntelligenceChart: true } },
  })
}

describe('MF2: tabs with no data are hidden, not empty', () => {
  it('keeps only the overview when there are no Work Orders and no recommendations', () => {
    expect(visibleTabs(true, 0).map((t) => t.id)).toEqual(['overview'])
  })

  it('keeps recommendations while any exist', () => {
    expect(visibleTabs(true, 2).map((t) => t.id)).toEqual(['overview', 'recommendations'])
  })

  it('shows every tab once Work Orders exist, numbering them from zero', () => {
    const tabs = visibleTabs(false, 0)
    expect(tabs.map((t) => t.id)).toEqual(ALL_TABS.map((t) => t.id))
    expect(tabs.map((t) => t.value)).toEqual([0, 1, 2, 3, 4])
  })

  describe('on the page', () => {
    beforeEach(() => {
      payload.current = EMPTY_SITE
    })

    const tabLabels = () => page().findAll('[role="tab"]').map((t) => t.text())

    it('renders no OEE, capacity or forecast tab on an empty site', () => {
      expect(tabLabels()).not.toEqual(expect.arrayContaining(['OEE analysis']))
      expect(tabLabels()).not.toEqual(expect.arrayContaining(['Capacity']))
      expect(tabLabels()).not.toEqual(expect.arrayContaining(['Production forecast']))
    })

    it('renders every tab once there are Work Orders', () => {
      payload.current = withOrders()
      expect(tabLabels()).toEqual(ALL_TABS.map((t) => t.label))
    })
  })
})

describe('X17: an empty site renders and says why', () => {
  beforeEach(() => {
    payload.current = EMPTY_SITE
  })

  it('shows the server verdict and the missing prerequisites in words', () => {
    const text = page().text()
    expect(text).toContain('No Work Orders recorded, 2 pending material requests need action')
    expect(text).toContain('No production to measure yet')
    expect(text).toContain('There are none on this site, so no figure is shown.')
  })

  it('never prints a broken value (X4)', async () => {
    const w = page()
    await nextTick()
    expect(w.text()).not.toMatch(/NaN|undefined|\bnull\b|Infinity/)
  })

  it('shows unmeasured figures as "-" or "Not measured", never 0%', () => {
    const text = page().text()
    expect(text).not.toMatch(/\b0(\.0)?\s?%/)
  })
})

describe('OEE and utilization rules', () => {
  it('judges OEE at 85 and 65 percent, the cut-points the server brief uses', () => {
    expect([OEE_BENCHMARK_PCT, OEE_WARN_PCT]).toEqual([85, 65])
    expect(oeeSeverity(85)).toBe('low')
    expect(oeeSeverity(84.9)).toBe('medium')
    expect(oeeSeverity(65)).toBe('medium')
    expect(oeeSeverity(64.9)).toBe('high')
  })

  it('has no verdict, and no colour, for an unmeasured OEE', () => {
    expect(oeeSeverity(undefined)).toBe('none')
    expect(oeeSeverity(null)).toBe('none')
    expect(oeeTone(undefined)).toBeUndefined()
    expect(oeeTone(0)).toBe('neg')
    expect(oeeTone(70)).toBe('warn')
    expect(oeeTone(90)).toBe('pos')
  })

  it('colours only overload', () => {
    expect(utilizationSeverity(OVERLOAD_PCT)).toBe('critical')
    expect(utilizationSeverity(89.9)).toBe('none')
    expect(utilizationSeverity(null)).toBe('none')
    expect(utilizationSeverity(Number.NaN)).toBe('none')
  })

  it('labels utilization, with "Not measured" for no value', () => {
    expect(utilizationLabel(95)).toBe('Overloaded')
    expect(utilizationLabel(40)).toBe('Within capacity')
    expect(utilizationLabel(0)).toBe('Within capacity')
    expect(utilizationLabel(null)).toBe('Not measured')
    expect(utilizationLabel(undefined)).toBe('Not measured')
    expect(utilizationLabel(Number.NaN)).toBe('Not measured')
  })
})
