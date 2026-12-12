import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import AttentionList from './AttentionList.vue'

const RouterLink = { props: ['to'], template: '<a :href="to"><slot /></a>' }
const mountList = (props: Record<string, unknown>) =>
  mount(AttentionList, { props, global: { stubs: { RouterLink } } })

describe('AttentionList', () => {
  it('renders one row per item with its text and consequence', () => {
    const w = mountList({
      items: [
        { severity: 'critical', text: 'Acme is 90 days overdue', consequence: '₹4.2M at risk' },
        { severity: 'low', text: 'Beta renewal due' },
      ],
    })
    const rows = w.findAll('li')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('Acme is 90 days overdue')
    expect(rows[0].text()).toContain('₹4.2M at risk')
    expect(w.get('h3').text()).toBe('Exceptions')
  })

  it('keeps severity readable without colour: the dot has a screen-reader word', () => {
    const w = mountList({ items: [{ severity: 'critical', text: 'x' }] })
    expect(w.get('.sr-only').text()).toBe('Critical')
    expect(w.get('.bg-neg-fill').attributes('aria-hidden')).toBe('true')
  })

  it('links inside the app with `to`, and says when a link opens a new tab', () => {
    const w = mountList({
      items: [
        { text: 'a', link: { label: 'Open aging', to: '/aging' } },
        { text: 'b', link: { label: 'Open invoice', href: '/app/sales-invoice/SINV-1' } },
      ],
    })
    const [inApp, external] = w.findAll('a')
    expect(inApp.attributes('href')).toBe('/aging')
    expect(inApp.attributes('target')).toBeUndefined()
    expect(external.attributes('target')).toBe('_blank')
    expect(external.text()).toContain('(opens in new tab)')
  })

  it('says so when nothing needs attention instead of vanishing', () => {
    const w = mountList({ items: [] })
    expect(w.find('ul').exists()).toBe(false)
    expect(w.text()).toContain('Nothing needs attention.')
  })
})
