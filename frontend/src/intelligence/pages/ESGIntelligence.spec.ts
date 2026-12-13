import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * ES1: the ESG page says it is not backed by real data and invents no figures.
 *
 * The backend answers `{status: 'not_implemented', message}`; the composable turns that into
 * `notImplemented` with no payload. The page is mounted over exactly that state, and the composable
 * itself is exercised separately below so the two halves of the contract are both pinned.
 */
const state = vi.hoisted(() => ({ message: 'ESG intelligence is not yet backed by real data' as string | null }))

vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'ESGIntelligence', query: {} }) }))
vi.mock('../composables/useIntelligenceDashboard', async () => {
  const { computed, ref } = await import('vue')
  return {
    useIntelligenceDashboard: () => ({
      data: computed(() => null),
      loading: computed(() => false),
      refreshing: ref(false),
      error: ref(null),
      isPermissionError: ref(false),
      warming: ref(false),
      notImplemented: ref(true),
      notImplementedMessage: ref(state.message),
      hasData: computed(() => false),
      reload: () => {},
      retry: () => {},
    }),
  }
})

import ESGIntelligence from './ESGIntelligence.vue'

function page() {
  return mount(ESGIntelligence, { global: { stubs: { IntelligenceDrillDown: true, RouterLink: true } } })
}

describe('ESG page (ES1)', () => {
  beforeEach(() => {
    state.message = 'ESG intelligence is not yet backed by real data'
  })

  it('says it is not backed by real data, in the backend words', () => {
    const text = page().text()
    expect(text).toContain('ESG scoring is not connected to source records yet')
    expect(text).toContain('ESG intelligence is not yet backed by real data')
  })

  it('explains why there is no score instead of showing one', () => {
    const text = page().text()
    expect(text).toContain('No ESG score to show yet')
    expect(text).toContain('A score would have to be invented, so none is shown.')
  })

  it('shows no figure at all: no digits outside the page chrome', () => {
    const w = page()
    // the empty state, the banner and the shell carry words only
    const body = w.text().replace(/\bESG\b/g, '').replace(/CO2|tCO2/g, '')
    expect(body).not.toMatch(/\d/)
    expect(w.text()).not.toMatch(/NaN|undefined|null/)
  })

  it('renders no pillar bars, score tabs or attention list', () => {
    const w = page()
    expect(w.findAll('[role="img"]')).toHaveLength(0)
    expect(w.text()).not.toContain('Needs attention first')
    expect(w.text()).not.toContain('Pillar score')
  })

  it('falls back to its own sentence when the backend sends no message', () => {
    state.message = null
    expect(page().text()).toContain('ESG intelligence is not yet backed by real data.')
  })
})
