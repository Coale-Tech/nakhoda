import { describe, expect, it } from 'vitest'
import { atRiskCount, topStripItems } from './revenueLogic'

const summary = { total_revenue: 131071751.04, overall_margin: 8.1 }

describe('revenue and customer top strip (X3, X4, X5)', () => {
  it('reads each figure from its payload and gives growth its basis', () => {
    const items = topStripItems(summary, { growth_pct: -14.9, basis: '2025-12-13 to 2026-12-12 vs 2024-12-13 to 2025-12-12' }, 'net_of_tax', 214)
    expect(items.map(i => i.label)).toEqual([
      'Net sales', 'Net sales growth, trailing 12 months', 'Gross margin %', 'Customers at risk',
    ])
    expect(items[0]).toMatchObject({ amount: 131071751.04, sublabel: 'Net of tax' })
    expect(items[1].sublabel).toContain('vs 2024-12-13')
    expect(items[1].tone).toBe('neg')
    expect(items[2].percent).toBe(8.1)
    expect(items[3]).toMatchObject({ value: '214', tone: 'neg' })
  })

  it('a missing figure is null, never zero', () => {
    const items = topStripItems({}, null, undefined, null)
    expect(items[0].amount).toBeNull()
    expect(items[1].value).toBeNull()
    expect(items[2].percent).toBeNull()
    expect(items[3].value).toBeNull()
    expect(items[3].tone).toBeUndefined()
  })

  it('positive growth carries no alarm colour and zero at-risk customers is a real zero', () => {
    const items = topStripItems(summary, { growth_pct: 4.2, basis: 'b' }, 'net_of_tax', 0)
    expect(items[1].tone).toBeUndefined()
    expect(items[3].value).toBe('0')
    expect(items[3].tone).toBeUndefined()
  })

  it('counts High and Critical churn risk, and is not measured without a distribution', () => {
    expect(atRiskCount({ Low: 217, Medium: 184, High: 113, Critical: 101 })).toBe(214)
    expect(atRiskCount({ Low: 5 })).toBe(0)
    expect(atRiskCount(undefined)).toBeNull()
  })
})
