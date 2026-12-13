import { describe, expect, it } from 'vitest'
import { change, changePp, discountPct, measuredMargins, soldBelowCost, wholeMonths } from './priceLogic'

describe('measuredMargins (X3 not measured is not zero)', () => {
  const r = (item: string, margin_pct: number | null | undefined) => ({ item, margin_pct })
  it('drops items without a margin and orders worst first', () => {
    const out = measuredMargins([r('a', 12), r('b', null), r('c', -4), r('d', undefined), r('e', 0)])
    expect(out.map(x => x.item)).toEqual(['c', 'e', 'a'])
  })
  it('does not reorder its input', () => {
    const input = [r('a', 5), r('b', 1)]
    measuredMargins(input)
    expect(input.map(x => x.item)).toEqual(['a', 'b'])
  })
  it('copes with an empty payload (X17)', () => {
    expect(measuredMargins([])).toEqual([])
  })
})

describe('soldBelowCost', () => {
  it('counts only a known negative margin; unknown and zero are not losses', () => {
    const rows = [
      { margin_per_unit: -0.01 },
      { margin_per_unit: 0 },
      { margin_per_unit: 5 },
      { margin_per_unit: null },
      {},
    ]
    expect(soldBelowCost(rows)).toHaveLength(1)
  })
})

describe('change and changePp (X4 every delta has a basis)', () => {
  it('is a relative change against the prior figure', () => {
    expect(change(110, 100)).toBeCloseTo(10)
    expect(change(50, 100)).toBeCloseTo(-50)
  })
  it('measures against the size of a negative prior', () => {
    expect(change(-5, -10)).toBeCloseTo(50)
  })
  it('has no delta without a usable prior', () => {
    expect(change(100, null)).toBeNull()
    expect(change(100, undefined)).toBeNull()
    expect(change(100, 0)).toBeNull()
    expect(change(null, 100)).toBeNull()
  })
  it('reports a percentage in points, not as a relative change', () => {
    expect(changePp(22, 20)).toBe(2)
    expect(changePp(-7.1, 10)).toBeCloseTo(-17.1)
    expect(changePp(5, null)).toBeNull()
    expect(changePp(null, 5)).toBeNull()
    expect(changePp(0, 0)).toBe(0)
  })
})

describe('discountPct (PR1: (list - invoiced) / list)', () => {
  it('is the discount over list value', () => {
    expect(discountPct({ list_value: 2400, discount_value: 200 })).toBeCloseTo(8.333, 2)
    expect(discountPct({ list_value: 100, discount_value: 100 })).toBe(100)
  })
  it('is null, not 0, when list value is missing or not positive', () => {
    expect(discountPct({ list_value: 0, discount_value: 10 })).toBeNull()
    expect(discountPct({ list_value: null, discount_value: 10 })).toBeNull()
    expect(discountPct({ list_value: 100, discount_value: null })).toBeNull()
    expect(discountPct({})).toBeNull()
  })
})

describe('wholeMonths (partial months are never indexed)', () => {
  const months = ['2025-12', '2026-01', '2026-02', '2026-12']
  it('drops the window-start month when the window starts mid-month, and the running month', () => {
    expect(wholeMonths(months, { start: '2025-12-12', end: '2026-12-12' })).toEqual(['2026-01', '2026-02'])
  })
  it('keeps the first month when the window starts on the 1st', () => {
    expect(wholeMonths(months, { start: '2025-12-01', end: '2026-12-12' })).toEqual(['2025-12', '2026-01', '2026-02'])
  })
  it('only drops the running month without a start, and keeps all without a period', () => {
    expect(wholeMonths(months, { end: '2026-12-12' })).toEqual(['2025-12', '2026-01', '2026-02'])
    expect(wholeMonths(months, undefined)).toEqual(months)
  })
})
