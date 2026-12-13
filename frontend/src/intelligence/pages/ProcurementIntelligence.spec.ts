import { describe, expect, it } from 'vitest'
import { capRowsOf, concentrationRows, priceMark, riskLabel, topScoredSuppliers, trimEmptyMonths } from './procurementLogic'

const rows = (n: number) => Array.from({ length: n }, (_, i) => ({ id: i }))

describe('capRowsOf (X5 capped rankings)', () => {
  it('shows the first 10 rows until expanded', () => {
    expect(capRowsOf(rows(25), false)).toHaveLength(10)
    expect(capRowsOf(rows(25), undefined)).toHaveLength(10)
    expect(capRowsOf(rows(25), true)).toHaveLength(25)
  })
  it('keeps order and honours a custom limit', () => {
    expect(capRowsOf(rows(25), false, 3).map(r => r.id)).toEqual([0, 1, 2])
  })
  it('does not hand back the original array when expanded', () => {
    const input = rows(12)
    expect(capRowsOf(input, true)).not.toBe(input)
  })
  it('treats a missing list as empty (X17)', () => {
    expect(capRowsOf(undefined, false)).toEqual([])
    expect(capRowsOf(undefined, true)).toEqual([])
  })
})

describe('priceMark', () => {
  const item = { min_rate: 10, max_rate: 20 }
  it('places a rate on the lowest-to-highest line', () => {
    expect(priceMark(item, 10)).toBe(0)
    expect(priceMark(item, 15)).toBe(50)
    expect(priceMark(item, 20)).toBe(100)
  })
  it('clamps rates outside the range', () => {
    expect(priceMark(item, 5)).toBe(0)
    expect(priceMark(item, 99)).toBe(100)
  })
  it('sits mid-line for a single price or an unmeasured rate, never at an end', () => {
    expect(priceMark({ min_rate: 10, max_rate: 10 }, 10)).toBe(50)
    expect(priceMark(item, null)).toBe(50)
    expect(priceMark({}, 12)).toBe(50)
  })
})

describe('concentrationRows', () => {
  it('accumulates the running share and caps the bar and total at 100', () => {
    const out = concentrationRows([{ concentration_pct: 60 }, { concentration_pct: 30 }, { concentration_pct: 25 }])
    expect(out.map(r => r.cum)).toEqual([60, 90, 100])
    expect(out.map(r => r.width)).toEqual([60, 30, 25])
  })
  it('counts a missing share as zero without showing a bar', () => {
    const out = concentrationRows([{ concentration_pct: null }, { concentration_pct: 5 }])
    expect(out.map(r => r.width)).toEqual([0, 5])
    expect(out.map(r => r.cum)).toEqual([0, 5])
  })
  it('returns nothing for a missing list (X17)', () => {
    expect(concentrationRows(undefined)).toEqual([])
  })
})

describe('topScoredSuppliers (X5)', () => {
  const s = (name: string, overall_score: number | null) => ({ name, overall_score })
  it('drops unscored suppliers rather than ranking them as 0, best first', () => {
    const out = topScoredSuppliers([s('a', 50), s('b', null), s('c', 90), s('d', 0)])
    expect(out.map(r => r.name)).toEqual(['c', 'a', 'd'])
  })
  it('caps at 15 and leaves the input order alone', () => {
    const input = Array.from({ length: 20 }, (_, i) => s(String(i), i))
    const copy = [...input]
    expect(topScoredSuppliers(input)).toHaveLength(15)
    expect(input).toEqual(copy)
  })
  it('handles a missing list (X17)', () => {
    expect(topScoredSuppliers(undefined)).toEqual([])
  })
})

describe('riskLabel (X3 not measured is not low)', () => {
  const bands = { good: 30, warn: 60 }
  it('bands a score at the boundaries', () => {
    expect(riskLabel(0, bands)).toBe('Low risk')
    expect(riskLabel(30, bands)).toBe('Low risk')
    expect(riskLabel(30.1, bands)).toBe('Medium risk')
    expect(riskLabel(60, bands)).toBe('Medium risk')
    expect(riskLabel(60.1, bands)).toBe('High risk')
  })
  it('gives no band when the score is not measured', () => {
    expect(riskLabel(null, bands)).toBeUndefined()
    expect(riskLabel(undefined, bands)).toBeUndefined()
    expect(riskLabel(Number.NaN, bands)).toBeUndefined()
  })
})

describe('trimEmptyMonths', () => {
  const m = (period: string, spend: number | null) => ({ period, spend })
  const label = (p: string) => `L${p}`
  const spend = (r: { spend: number | null }) => r.spend

  it('cuts empty months at both edges and names them', () => {
    const out = trimEmptyMonths([m('01', 0), m('02', 5), m('03', 0), m('04', 7), m('05', null)], spend, label)
    expect(out.rows.map(r => r.period)).toEqual(['02', '03', '04'])
    expect(out.dropped).toEqual(['L01', 'L05'])
  })
  it('keeps an empty month inside the window', () => {
    expect(trimEmptyMonths([m('01', 1), m('02', 0), m('03', 1)], spend, label).rows).toHaveLength(3)
  })
  it('plots nothing and names every month when none has activity (X17)', () => {
    const out = trimEmptyMonths([m('01', 0), m('02', null)], spend, label)
    expect(out.rows).toEqual([])
    expect(out.dropped).toEqual(['L01', 'L02'])
    expect(trimEmptyMonths([], spend, label)).toEqual({ rows: [], dropped: [] })
  })
})
