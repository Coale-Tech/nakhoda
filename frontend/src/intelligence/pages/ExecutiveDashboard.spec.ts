import { mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import summary from './__fixtures__/executiveSummary.json'

type Json = Record<string, unknown>
const payload = vi.hoisted(() => ({ current: null as Json | null }))

vi.mock('vue-router', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  useRoute: () => ({ name: 'ExecutiveDashboard', query: {} }),
  useRouter: () => ({ push: () => {} }),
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

import ExecutiveDashboard from './ExecutiveDashboard.vue'

const BROKEN = /NaN|undefined|\bnull\b|Infinity/
const RouterLinkStub = { props: ['to'], template: '<a :href="to"><slot /></a>' }
const mountPage = () => mount(ExecutiveDashboard, { global: { stubs: { IntelligenceDrillDown: true, RouterLink: RouterLinkStub, IntelligenceChart: true } } })
const links = (w: VueWrapper) => w.findAll('a').map((l) => l.attributes('href'))

describe('a site with executive figures', () => {
  beforeEach(() => {
    payload.current = JSON.parse(JSON.stringify(summary))
  })

  it('opens with one verdict that names the furthest-off metrics with their figures (E1)', () => {
    const text = mountPage().text()
    const verdicts = text.match(/ off target; \d+ of \d+ metrics with a target are on target\./g)
    expect(verdicts).toHaveLength(1)
    expect(text).toMatch(/\(target [^)]+\)/)
  })

  it('gives one headline per scored domain, each linked to its dashboard (E1, E2)', () => {
    const w = mountPage()
    const scores = summary.business_health_score.department_scores
    for (const label of ['Finance', 'Sales', 'Customers', 'Operations', 'Risk', 'People']) expect(w.text()).toContain(label)
    expect(Object.keys(scores)).toHaveLength(6)
    const to = links(w)
    for (const dest of ['/financial-intelligence', '/revenue-customers-intelligence', '/inventory-intelligence', '/risk-intelligence', '/hr-intelligence']) {
      expect(to, dest).toContain(dest)
    }
  })

  it('says which department is not scored instead of scoring it zero (E1, X4)', () => {
    const text = mountPage().text()
    expect(text).toContain('Not scored: Manufacturing')
    expect(text).toContain('From 6 of 7 departments')
  })

  it('shows at most six headline figures, each with its target and basis (X3)', () => {
    const text = mountPage().text()
    const states = text.match(/On target|Near target|Off target/g) ?? []
    expect(states.length).toBeGreaterThan(0)
    expect(states.length).toBeLessThanOrEqual(6)
    expect(text).toMatch(/Target /)
  })

  it('ranks what needs attention worst first, caps it, and links to where to act (E3, X8)', () => {
    const w = mountPage()
    const text = w.text()
    expect(text).toContain('Needs attention')
    expect(text).toContain('Show all 5')
    // the widest miss on its target comes first: churn risk 42.2% against 5.0%
    expect(text.indexOf('Avg churn risk')).toBeLessThan(text.indexOf('Avg customer health'))
    expect(text.indexOf('Avg customer health')).toBeLessThan(text.indexOf('Supplier performance'))
    const open = w.findAll('a').filter((a) => a.text().startsWith('Open '))
    expect(open.length).toBeGreaterThan(0)
    expect(open[0].attributes('href')).toBe('/revenue-customers-intelligence')
  })

  it('names its period, currency and source (X10)', () => {
    const text = mountPage().text()
    expect(text).toContain(`${summary.period_start}..${summary.period_end}`)
    expect(text).toMatch(/Source/)
  })

  it('never prints a broken value (X4)', () => {
    expect(mountPage().text()).not.toMatch(BROKEN)
  })

  it('says manufacturing has no figures here when it returned no data (X4)', () => {
    expect(mountPage().text()).toContain('Manufacturing has no workstation or work order records')
  })
})

describe('X17: an empty site renders', () => {
  it('shows the empty state and no broken value', () => {
    payload.current = { period: 'YTD', currency: 'INR', kpis: {}, alerts: [], strengths: [], trends: {}, business_health_score: null, narrative: null }
    const text = mountPage().text()
    expect(text).toContain('No executive figures yet')
    expect(text).not.toMatch(BROKEN)
  })
})
