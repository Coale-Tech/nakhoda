import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { barPct, capRows, cohortShade, median, quadrantCut, quadrantOf } from './customerLogic'

describe('median', () => {
  it('handles odd, even and empty lists', () => {
    expect(median([3, 1, 2])).toBe(2)
    expect(median([4, 1, 3, 2])).toBe(2.5)
    expect(median([])).toBeNull()
  })
})

describe('customer quadrants', () => {
  const rows = [
    { margin_pct: 10, consistency_score: 80 },
    { margin_pct: 20, consistency_score: 60 },
    { margin_pct: 30, consistency_score: 40 },
    { margin_pct: null, consistency_score: 90 },
    { margin_pct: 15, consistency_score: null },
  ]
  const cut = quadrantCut(rows)

  it('cuts at the median of the customers that have the figure', () => {
    expect(cut).toEqual({ margin: 17.5, consistency: 70 })
  })

  it('names the four quadrants, a customer on the median is not "high"', () => {
    expect(quadrantOf({ margin_pct: 30, consistency_score: 80 }, cut)).toBe('Stars')
    expect(quadrantOf({ margin_pct: 30, consistency_score: 60 }, cut)).toBe('Growing')
    expect(quadrantOf({ margin_pct: 10, consistency_score: 80 }, cut)).toBe('Cash traps')
    expect(quadrantOf({ margin_pct: 17.5, consistency_score: 70 }, cut)).toBe('Drag')
  })

  it('a customer missing a figure has no quadrant, and no data gives no cut', () => {
    expect(quadrantOf({ margin_pct: null, consistency_score: 90 }, cut)).toBeNull()
    expect(quadrantOf({ margin_pct: 15, consistency_score: null }, cut)).toBeNull()
    expect(quadrantCut([])).toBeNull()
    expect(quadrantOf({ margin_pct: 1, consistency_score: 1 }, null)).toBeNull()
  })
})

describe('ranking caps (X8)', () => {
  const rows = Array.from({ length: 25 }, (_, i) => i)
  it('shows ten until the reader asks for all', () => {
    expect(capRows(rows, false)).toHaveLength(10)
    expect(capRows(rows, undefined)).toHaveLength(10)
    expect(capRows(rows, true)).toHaveLength(25)
    expect(capRows(rows, false, 3)).toEqual([0, 1, 2])
  })
  it('does not mutate the list', () => {
    capRows(rows, false)
    expect(rows).toHaveLength(25)
  })
})

describe('bars and cohort shading (R6, X4)', () => {
  it('bar length is a clamped share of the column maximum, and a missing value draws nothing', () => {
    expect(barPct(50, 200)).toBe('25%')
    expect(barPct(500, 200)).toBe('100%')
    expect(barPct(-5, 200)).toBe('0%')
    expect(barPct(null, 200)).toBe('0%')
    expect(barPct(10, 0)).toBe('0%')
  })

  it('cohort cells shade from the accent, strongest at the best cell', () => {
    expect(cohortShade(30, 30).backgroundColor).toContain('var(--app-accent) 55%')
    expect(cohortShade(0, 30).backgroundColor).toContain('var(--app-accent) 0%')
    expect(cohortShade(10, 0).backgroundColor).toContain('var(--app-accent) 0%')
  })
})

describe('Customers page contract (R6, R8, X10)', () => {
  const src = readFileSync(join(process.cwd(), 'src/intelligence/pages/CustomerSections.vue'), 'utf8')

  it('says retention can rise on reactivation', () => {
    expect(src).toContain('It can rise when a lapsed customer buys again')
  })

  it('opens the customer page from a row', () => {
    expect(src).toContain("emit('view-customer', customerId)")
    expect(src).toContain('viewCustomerDetail(')
  })

  it('every tab names its source', () => {
    expect(src).toContain("'cust-cohorts': [")
    expect(src).toContain('Source: ${s.join')
  })

  it('missing territory or group is never a blank cell', () => {
    expect(src).toContain('customer.territory || NO_VALUE')
  })
})
