import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import InsightBanner from './InsightBanner.vue'

describe('InsightBanner', () => {
  it('renders the server headline verbatim', () => {
    const w = mount(InsightBanner, {
      props: { brief: { severity: 'high', headline: 'AR of ₹1,234 is overdue.' } },
    })
    expect(w.get('h2').text()).toBe('AR of ₹1,234 is overdue.')
  })

  it('renders nothing without a headline', () => {
    expect(mount(InsightBanner, { props: { brief: undefined } }).html()).toBe('<!--v-if-->')
    expect(mount(InsightBanner, { props: { brief: { severity: 'low', headline: '' } } }).html()).toBe(
      '<!--v-if-->',
    )
  })

  it('stays on the neutral card at every severity: one dot and one word, no tint, no side stripe', () => {
    const w = mount(InsightBanner, { props: { brief: { severity: 'critical', headline: 'x' } } })
    expect(w.classes()).toContain('bg-card')
    expect(w.classes().some((c) => /^bg-surface-(red|amber|blue|green)/.test(c))).toBe(false)
    expect(w.classes().some((c) => /^border-[lrse]-/.test(c))).toBe(false)
    expect(w.text()).toContain('Critical')
    expect(w.find('.bg-neg-fill').exists()).toBe(true)
  })

  it('omits the status word when the brief is unrated', () => {
    const w = mount(InsightBanner, { props: { brief: { severity: 'none', headline: 'x' } } })
    expect(w.find('.rounded-full').exists()).toBe(false)
  })

  it('lists facts as label: text and shows as-of', () => {
    const w = mount(InsightBanner, {
      props: {
        brief: { severity: 'low', headline: 'x', details: [{ label: 'Largest', text: 'Acme owes 40%' }] },
        asOf: '2026-10-14',
      },
    })
    expect(w.get('dl').text()).toContain('Largest: Acme owes 40%')
    expect(w.text()).toContain('As of 2026-10-14')
  })

  it('shows one fact by default and as many as the page asks for', () => {
    const details = [
      { label: 'One', text: 'a' },
      { label: 'Two', text: 'b' },
      { label: 'Three', text: 'c' },
    ]
    const brief = { severity: 'low', headline: 'x', details }
    expect(mount(InsightBanner, { props: { brief } }).findAll('dt')).toHaveLength(1)
    expect(mount(InsightBanner, { props: { brief, maxDetails: 3 } }).findAll('dt')).toHaveLength(3)
  })
})
