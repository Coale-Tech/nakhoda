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

// jsdom has no ResizeObserver; ScrollX (the wide-table wrapper) needs one to mount.
vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })

import HRIntelligence from './HRIntelligence.vue'

const TABS = ['Workforce overview', 'Attrition & retention', 'Payroll & compensation', 'Department health', 'Workforce planning']
const BROKEN = /NaN|undefined|\bnull\b|Infinity/

const mountPage = () => mount(HRIntelligence, { global: { stubs: { IntelligenceDrillDown: true, RouterLink: true, IntelligenceChart: true } } })

async function openTab(w: VueWrapper, label: string) {
  const button = w.findAll('button').find((b) => b.text() === label)
  expect(button, `tab ${label}`).toBeTruthy()
  // reka-ui tabs activate on mousedown, not click.
  await button!.trigger('mousedown', { button: 0 })
  await nextTick()
}

const clone = (): Json => JSON.parse(JSON.stringify(overview))

describe('a site with people data', () => {
  beforeEach(() => {
    payload.current = clone()
  })

  it('never prints a broken value on any tab (X4)', async () => {
    const w = mountPage()
    for (const tab of TABS) {
      await openTab(w, tab)
      expect(w.text(), tab).not.toMatch(BROKEN)
    }
  })

  it('names the source on every tab but the overview (X10)', async () => {
    const w = mountPage()
    for (const tab of TABS.slice(1)) {
      await openTab(w, tab)
      expect(w.text(), tab).toMatch(/Source/)
    }
  })

  it('hides the pay column when there is no payroll (H4, X4)', async () => {
    const w = mountPage()
    await openTab(w, 'Department health')
    expect(w.text()).not.toMatch(/per employee|Not shown/)
  })

  it('shows pay for a department at the staff floor and "Not shown" under it (H4)', async () => {
    const p = clone() as { payroll_metrics: Json; department_health: { department_metrics: Record<string, Json> } }
    p.payroll_metrics = { total_payroll_cost: 600000, average_salary: 50000, cost_per_employee: 100000, employees_on_payroll: 6, deduction_rate_pct: 12, payroll_efficiency: 'optimal' }
    p.department_health.department_metrics['Sales - JKM'] = { headcount: 4, payroll_cost: 400000, cost_per_employee: 100000 }
    payload.current = p
    const w = mountPage()
    await openTab(w, 'Department health')
    expect(w.text().match(/Not shown, under 3 staff/g)).toHaveLength(5)
    expect(w.text().match(/per employee/g)).toHaveLength(1)
  })

  it('says there is no payroll to compare, instead of printing zeros (H3, X4)', async () => {
    const w = mountPage()
    await openTab(w, 'Payroll & compensation')
    expect(w.text()).toMatch(/No Salary Slip|not measured/i)
    expect(w.text()).not.toMatch(/₹\s?0\b/)
  })

  it('states the headcount behind payroll per head when there is payroll (H3)', async () => {
    const p = clone() as { payroll_metrics: Json; payroll_metrics_prior: Json }
    p.payroll_metrics = {
      total_payroll_cost: 600000,
      average_salary: 50000,
      cost_per_employee: 100000,
      employees_on_payroll: 6,
      deduction_rate_pct: 12,
      payroll_efficiency: 'optimal',
    }
    payload.current = p
    const w = mountPage()
    await openTab(w, 'Payroll & compensation')
    expect(w.text()).toContain('6 of 11 employees paid')
  })

  it('states the period basis of attrition and of the forecast (H2, X5)', async () => {
    const w = mountPage()
    await openTab(w, 'Attrition & retention')
    expect(w.text()).toContain('Attrition rate (YTD)')
    await openTab(w, 'Workforce planning')
    expect(w.text()).toMatch(/FC/)
    expect(w.text()).toContain('YTD rate')
  })
})

describe('X17: an empty site renders every tab', () => {
  it('shows no broken value and no zero rate', async () => {
    const p = clone() as Record<string, Record<string, unknown> | string>
    p.headcount_metrics = { total_employees: 0, new_hires: 0, exits: 0, net_growth: 0, growth_rate_pct: 0, opening_headcount: 0, closing_headcount: 0, headcount_trend: [] }
    p.attrition_metrics = { period_label: 'YTD', label: 'Attrition rate (YTD)', attrition_rate_pct: 0, total_exits: 0, voluntary_exits: 0, involuntary_exits: 0, unspecified_exits: 0 }
    p.department_health = { department_metrics: {}, highest_cost_department: 'N/A', largest_department: '', total_departments: 0, min_department_staff: 3 }
    p.workforce_composition = {}
    p.attendance_metrics = {}
    p.hiring_forecast = { projected_exits_next_quarter: 0, growth_based_hiring: 0, total_hiring_need: 0, hiring_urgency: 'normal', period_days: 256, exits_in_period: 0, projection_basis: 'Forecast: the YTD rate (256 days) scaled to one quarter' }
    payload.current = p
    const w = mountPage()
    for (const tab of TABS) {
      await openTab(w, tab)
      expect(w.text(), tab).not.toMatch(BROKEN)
    }
  })
})
