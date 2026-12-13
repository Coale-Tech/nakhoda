import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

const payload = vi.hoisted(() => ({
  current: {
    trained: 0,
    total: 2,
    libraries: { sklearn: '1.5.0' },
    libraries_missing: [],
    models: [
      { key: 'lead', label: 'Lead conversion', kind: 'classifier', gate: 'At least 50 won and lost leads', trained_at: null, state: 'blocked_on_data', method: null, rows: null, quality: null, baseline: null, detail: 'Needs 50 leads' },
      { key: 'gl', label: 'Ledger anomalies', kind: 'detector', gate: 'At least 500 GL entries', trained_at: null, state: 'blocked_on_data', method: null, rows: null, quality: null, baseline: null, detail: 'Needs 500 GL entries' },
    ],
    data: [
      { doctype: 'Lead', used_by: 'Lead conversion', rows: 0, state: 'empty' },
      { doctype: 'GL Entry', used_by: 'Ledger anomalies', rows: 0, state: 'empty' },
    ],
  } as Record<string, unknown>,
}))

vi.mock('vue-router', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  useRoute: () => ({ name: 'MachineLearning', query: {} }),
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
      hasData: computed(() => true),
      reload: () => {},
      retry: () => {},
    }),
  }
})

import MachineLearning from './MachineLearning.vue'

describe('X17: a site with no model trained and no source data renders and says why', () => {
  it('shows every model as not trained, with the reason, and no broken value', async () => {
    const w = mount(MachineLearning, { global: { stubs: { IntelligenceDrillDown: true, RouterLink: true } } })
    await flushPromises()
    const text = w.text()
    expect(text).toContain('Lead conversion')
    expect(text).toContain('Ledger anomalies')
    expect(text).toContain('Never')
    expect(text).toContain('Needs 500 GL entries')
    expect(text).not.toMatch(/NaN|undefined|\bnull\b|Infinity/)
  })
})
