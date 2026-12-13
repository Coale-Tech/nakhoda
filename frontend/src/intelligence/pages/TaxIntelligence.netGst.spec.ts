import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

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
vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })

import TaxIntelligence from './TaxIntelligence.vue'

const BROKEN = /\bNaN\b|undefined|\bnull\b|Infinity/

let mounted: VueWrapper | null = null

async function mountAt(tab: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', name: 'TaxIntelligence', component: { template: '<div />' } }],
  })
  await router.push({ path: '/', query: { tab } })
  await router.isReady()
  mounted = mount(TaxIntelligence, {
    global: { plugins: [router], stubs: { IntelligenceDrillDown: true, IntelligenceChart: true, RouterLink: true } },
  })
  await flushPromises()
  return mounted
}

afterEach(() => {
  mounted?.unmount()
  mounted = null
  payload.current = null
})

/** The StatStrip cell for a label: the figure as drawn, and the whole cell's text. */
function cell(w: VueWrapper, label: string) {
  const dt = w.findAll('dt').find((d) => d.text().startsWith(label))
  if (!dt) throw new Error(`no figure labelled ${label}`)
  const box = dt.element.parentElement!
  return {
    figure: box.querySelector('dd span[aria-hidden="true"]')!.textContent!.trim(),
    text: box.textContent!.replace(/\s+/g, ' ').trim(),
  }
}

// Closed months well in the past, so the page's "running month" filter keeps every row.
const MONTHS = ['2025-04', '2025-05', '2025-06']
type Row = Record<string, number | string | null>
const output = (): Row[] => MONTHS.map((month) => ({ month, cgst: 90000, sgst: 90000, igst: 20000, total_revenue: 2000000, py_net_gst: 150000 }))
const input = (): Row[] => MONTHS.map((month) => ({ month, cgst: 30000, sgst: 30000, igst: 10000 }))
const site = (gst_summary: Row[], input_tax: Row[]) => ({ status: 'success', base_currency: 'INR', gst_summary, input_tax })

describe('net GST needs both legs', () => {
  it('is output tax less input credit when both are present', async () => {
    payload.current = site(output(), input())
    const w = await mountAt('overview')
    // 200,000 output less 70,000 input
    expect(cell(w, 'Net GST, 2025-06').figure).toMatch(/1,?30,?000/)
    expect(cell(w, 'Input credit, 2025-06').figure).toMatch(/70,?000/)
  })

  it('is "-" for a month with no input credit row, not output less 0', async () => {
    payload.current = site(output(), input().slice(0, 2))
    const w = await mountAt('overview')
    expect(cell(w, 'Net GST, 2025-06').figure).toBe('-')
    expect(cell(w, 'Input credit, 2025-06').figure).toBe('-')
    expect(cell(w, 'Net GST, 2025-06').text).not.toMatch(/2,?00,?000/)
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('is "-" for a month with no output tax, not 0 less the input credit', async () => {
    const out = output()
    out[2] = { ...out[2], cgst: null, sgst: null, igst: null }
    payload.current = site(out, input())
    const w = await mountAt('overview')
    expect(cell(w, 'Net GST, 2025-06').figure).toBe('-')
    expect(cell(w, 'Net GST, 2025-06').text).not.toMatch(/-\s?70,?000/)
    expect(cell(w, 'Input credit, 2025-06').figure).toMatch(/70,?000/)
    expect(w.text()).not.toMatch(BROKEN)
  })
})
