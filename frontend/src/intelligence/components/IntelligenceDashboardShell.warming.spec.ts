import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import IntelligenceDashboardShell from './IntelligenceDashboardShell.vue'

// X18: a cold cache answers "warming". The reader is told numbers are coming and can re-check;
// a page that already has figures keeps showing them.
const shell = (props: Record<string, unknown>) =>
  mount(IntelligenceDashboardShell, { props: { subject: 'risk data', ...props }, slots: { default: '<p>real content</p>' } })

describe('IntelligenceDashboardShell warming state', () => {
  it('says the dashboard is being prepared and offers a re-check', () => {
    const w = shell({ warming: true })
    expect(w.text()).toContain('Preparing risk data')
    expect(w.text()).toContain('Check again')
    expect(w.text()).not.toContain('real content')
  })

  it('reports the re-check upward', async () => {
    const w = shell({ warming: true })
    await w.find('button').trigger('click')
    expect(w.emitted('retry')).toHaveLength(1)
  })

  it('keeps showing figures it already has while a refresh warms', () => {
    const w = shell({ warming: true, hasData: true })
    expect(w.text()).toContain('real content')
    expect(w.text()).not.toContain('Preparing')
  })

  it('does not call a not-yet-built dashboard empty or broken', () => {
    const w = shell({ notImplemented: true, notImplementedMessage: 'ESG is not connected.' })
    expect(w.text()).toContain('Not yet available')
    expect(w.text()).toContain('ESG is not connected.')
  })
})
