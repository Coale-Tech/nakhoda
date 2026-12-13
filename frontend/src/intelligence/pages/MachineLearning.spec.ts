import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  STATE_LABEL,
  STATE_SEVERITY,
  baselinePct,
  gateLabel,
  methodLabel,
  mlBrief,
  mlKpis,
  plainQuality,
  stateDot,
  type DataRow,
  type ModelRow,
} from './mlLogic'

const payload = vi.hoisted(() => ({ current: null as Record<string, unknown> | null }))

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
      hasData: computed(() => payload.current !== null),
      reload: () => {},
      retry: () => {},
    }),
  }
})

import MachineLearning from './MachineLearning.vue'

const model = (over: Partial<ModelRow> = {}): ModelRow => ({
  key: 'lead',
  label: 'Lead conversion',
  kind: 'classifier',
  gate: 'At least 50 won and lost leads',
  trained_at: '2026-12-12T10:00:00',
  state: 'trained',
  method: 'logistic_regression',
  rows: 120,
  quality: null,
  baseline: null,
  detail: null,
  ...over,
})
const source = (state: DataRow['state'], rows: number | null = 10): DataRow => ({
  doctype: 'Lead',
  used_by: 'Lead conversion',
  rows,
  state,
})

describe('verdict banner (X2): severity follows the rule table', () => {
  const ok = [model()]
  const populated = [source('populated')]

  it('is high when a library is missing, ahead of every other cause', () => {
    expect(mlBrief([model({ state: 'error' })], ['statsmodels'], populated).severity).toBe('high')
  })

  it('is high for a failed model, medium for an untrained or blocked one', () => {
    expect(mlBrief([model({ state: 'error' })], [], populated).severity).toBe('high')
    expect(mlBrief([model({ state: 'never_trained' })], [], populated).severity).toBe('medium')
    expect(mlBrief([model({ state: 'blocked_on_data' })], [], populated).severity).toBe('medium')
  })

  it('is medium when every model is trained but a source table is empty or absent', () => {
    expect(mlBrief(ok, [], [source('empty', 0)]).severity).toBe('medium')
    expect(mlBrief(ok, [], [source('absent', null)]).severity).toBe('medium')
  })

  it('is none only when all models are trained on populated data', () => {
    expect(mlBrief(ok, [], populated).severity).toBe('none')
  })
})

describe('X3: the strip counts what could be reached, in three figures', () => {
  it('judges each figure against its own total', () => {
    const kpis = mlKpis(2, 3, [source('populated'), source('empty', 0)], [
      { name: 'sklearn', version: '1.5' },
      { name: 'statsmodels', version: null },
    ])
    expect(kpis).toHaveLength(3)
    expect(kpis.map((k) => [k.label, k.value, k.target, k.sublabel])).toEqual([
      ['Models trained', 2, 3, '2 of 3'],
      ['Source tables with data', 1, 2, '1 of 2'],
      ['ML libraries present', 1, 2, '1 of 2'],
    ])
  })
})

describe('X4 and ML1: nothing is made up for a model that has not run', () => {
  it('says "-" for a missing quality, or one that only restates the method', () => {
    expect(plainQuality(null, 'linear_trend')).toBe('-')
    expect(plainQuality('linear trend fit', 'linear_trend')).toBe('-')
    expect(plainQuality('sMAPE 12.3%', 'linear_trend')).toBe('Forecast error 12.3%')
  })

  it('says "-" for a missing baseline error and one decimal otherwise', () => {
    expect(baselinePct(null)).toBe('-')
    expect(baselinePct(12.345)).toBe('12.3%')
    expect(baselinePct(0)).toBe('0.0%')
  })

  it('says "-" for a missing method and words for a code name', () => {
    expect(methodLabel(null)).toBe('-')
    expect(methodLabel('linear_trend')).toBe('Linear trend')
  })

  it('labels every state and dots only a trained model as fine', () => {
    expect(Object.keys(STATE_LABEL).sort()).toEqual(Object.keys(STATE_SEVERITY).sort())
    expect(stateDot('trained')).toBe('low')
    for (const s of ['never_trained', 'blocked_on_data', 'error'] as const) expect(stateDot(s)).toBe('high')
  })

  it('rewrites a "None;" gate as plain words', () => {
    expect(gateLabel('None; uses all history')).toBe('No extra data needed: uses all history')
    expect(gateLabel('At least 500 entries')).toBe('At least 500 entries')
  })
})

describe('ML1 on the page: sample size and training date are shown, blocked models show none', () => {
  beforeEach(() => {
    payload.current = {
      trained: 1,
      total: 2,
      libraries: { sklearn: '1.5.0', statsmodels: null },
      libraries_missing: ['statsmodels'],
      models: [
        model({ rows: 120, trained_at: '2026-12-12T10:00:00' }),
        model({
          key: 'gl',
          label: 'Ledger anomalies',
          state: 'blocked_on_data',
          rows: null,
          trained_at: null,
          method: null,
          detail: 'Needs 500 GL entries',
        }),
      ],
      data: [source('populated', 120), source('empty', 0)],
    }
  })

  it('shows the row count of a trained model and "Never" as the date of a blocked one', async () => {
    const w = mount(MachineLearning, {
      global: { stubs: { IntelligenceDrillDown: true, RouterLink: true } },
    })
    await flushPromises()
    const text = w.text()
    expect(text).toContain('120')
    expect(text).toContain('Never')
    expect(text).toContain('Not enough data')
    expect(text).not.toMatch(/NaN|undefined|\bnull\b/)
  })
})
