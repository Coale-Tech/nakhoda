import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { dailyCashShares, projectionSeries, showsDelta } from './revenueLogic'

const label = (p: string) => `L${p}`

describe('actual and forecast series (R2, X6)', () => {
  const rows = [
    { period: '2026-03', revenue: 30, is_forecast: true },
    { period: '2026-01', revenue: 10 },
    { period: '2026-02', revenue: 20 },
    { period: '2026-02', revenue: 5 },
  ]

  it('sorts by period, sums product groups and puts history in AC, projection in FC', () => {
    const d = projectionSeries(rows, label)!
    expect(d.map(r => r.period)).toEqual(['L2026-01', 'L2026-02', 'L2026-03'])
    expect(d.map(r => r.AC)).toEqual([10, 25, null])
    expect(d[2].FC).toBe(30)
  })

  it('repeats the last actual month in FC so the dotted line starts where the solid one ends', () => {
    const d = projectionSeries(rows, label)!
    expect(d[1].FC).toBe(25)
    expect(d[0].FC).toBeNull()
  })

  it('has no forecast point when there is no forecast, and nothing when there are no rows', () => {
    expect(projectionSeries([{ period: '2026-01', revenue: 1 }], label)![0].FC).toBeNull()
    expect(projectionSeries([], label)).toBeNull()
  })

  it('a month with no revenue figure adds nothing rather than NaN', () => {
    expect(projectionSeries([{ period: '2026-01', revenue: null }, { period: '2026-01', revenue: 4 }], label)![0].AC).toBe(4)
  })
})

describe('growth deltas (X5)', () => {
  it('shows a delta only when it was measured against a month that had sales', () => {
    expect(showsDelta(7.9, 100)).toBe(true)
    expect(showsDelta(0, 100)).toBe(true)
    expect(showsDelta(null, 100)).toBe(false)
    expect(showsDelta(12, 0)).toBe(false)
    expect(showsDelta(12, undefined)).toBe(false)
  })
})

describe('daily cash and credit shares (R3)', () => {
  it('shares add to 100 and days without sales are left out', () => {
    const out = dailyCashShares([
      { sale_date: '2026-08-15', Cash: 15000, Credit: 11400, total: 26400 },
      { sale_date: '2026-08-16', Cash: 0, Credit: 0, total: 0 },
      { sale_date: '2026-08-17' },
    ])
    expect(out).toHaveLength(1)
    expect(out[0].Cash + out[0].Credit).toBeCloseTo(100, 9)
    expect(out[0].Cash).toBeCloseTo(56.818, 2)
  })
})

describe('Revenue page contract (R2, X5, X6, X10)', () => {
  const src = readFileSync(join(process.cwd(), 'src/intelligence/pages/RevenueSections.vue'), 'utf8')

  it('states the basis under both month deltas', () => {
    expect(src).toContain("basisOf('mom_basis')")
    expect(src).toContain("basisOf('yoy_basis')")
  })

  it('labels actual solid and forecast dotted on the projection chart', () => {
    expect(src).toContain('Solid line: AC. Dotted line: FC.')
    expect(src).toContain("scenario: 'AC'")
    expect(src).toContain("scenario: 'FC'")
  })

  it('cash and credit sublabels name net sales as their base', () => {
    expect(src).toContain('of net sales')
  })

  it('every tab names its source', () => {
    for (const tab of ['rev-payment', 'rev-reps', 'rev-margins', 'rev-forecasts', 'rev-sources']) expect(src).toContain(`'${tab}': [`)
  })
})
