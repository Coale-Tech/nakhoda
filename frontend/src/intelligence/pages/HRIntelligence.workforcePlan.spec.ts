import { mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import overview from './__fixtures__/hrOverview.json'

type Json = Record<string, unknown>
const payload = vi.hoisted(() => ({ current: null as Json | null }))

vi.mock('vue-router', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  useRoute: () => ({ name: 'HRIntelligence', query: {} }),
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
vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })

import HRIntelligence from './HRIntelligence.vue'

const BROKEN = /NaN|undefined|\bnull\b|Infinity/
const mountPage = () => mount(HRIntelligence, { global: { stubs: { IntelligenceDrillDown: true, RouterLink: true, IntelligenceChart: true } } })

async function openPlanning(w: VueWrapper) {
  const button = w.findAll('button').find((b) => b.text() === 'Workforce planning')
  expect(button).toBeTruthy()
  await button!.trigger('mousedown', { button: 0 })
  await nextTick()
}

const withPlan = (plan: unknown): Json => ({ ...JSON.parse(JSON.stringify(overview)), workforce_plan: plan })

describe('H5: approved positions and gaps on Workforce planning', () => {
  beforeEach(() => {
    payload.current = null
  })

  it('lists approved, filled and the gap, and says "over by" for an over-filled position', async () => {
    payload.current = withPlan({
      available: true,
      note: null,
      plans: [{ name: 'FY27', department: null, from_date: '2026-04-01', to_date: '2027-03-31' }],
      rows: [
        { designation: 'Welder', department: null, approved: 5, filled: 2, gap: 3, over_by: 0 },
        { designation: 'Clerk', department: 'Admin - JKM', approved: 1, filled: 3, gap: -2, over_by: 2 },
      ],
      approved_positions: 6, filled_positions: 5, open_positions: 3, over_filled: 2,
    })
    const w = mountPage()
    await openPlanning(w)
    const text = w.text()
    expect(text).toContain('Approved positions and gaps')
    expect(text).toContain('Welder')
    expect(text).toContain('over by 2')
    expect(text).toContain('Admin - JKM')
    expect(text).toContain('FY27 (2026-04-01 to 2027-03-31)')
    expect(text).not.toMatch(BROKEN)
    expect(w.find('[aria-label^="Approved positions"]').exists()).toBe(true)
  })

  it('says there is no active plan and why, with no table and no zero', async () => {
    payload.current = withPlan({
      available: false, plans: [], rows: [], note: 'No submitted Staffing Plan covers today; the latest ended on 2025-05-10.',
      approved_positions: null, filled_positions: null, open_positions: null, over_filled: null,
    })
    const w = mountPage()
    await openPlanning(w)
    const text = w.text()
    expect(text).toContain('No active staffing plan')
    expect(text).toContain('the latest ended on 2025-05-10')
    expect(w.find('[aria-label^="Approved positions"]').exists()).toBe(false)
    expect(text).not.toMatch(BROKEN)
  })

  it('draws nothing for a payload from before the panel existed', async () => {
    payload.current = JSON.parse(JSON.stringify(overview))
    const w = mountPage()
    await openPlanning(w)
    expect(w.text()).not.toContain('Approved positions and gaps')
  })
})
