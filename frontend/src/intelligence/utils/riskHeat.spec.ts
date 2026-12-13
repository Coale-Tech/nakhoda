import { describe, expect, it } from 'vitest'
import { bandIndexOf, buildHeat, heatBandsFrom } from './riskHeat'

const LIMITS = {
  low: { min: 0, max: 25 },
  medium: { min: 26, max: 50 },
  high: { min: 51, max: 75 },
  critical: { min: 76, max: 100 },
}
const bands = heatBandsFrom(LIMITS)

describe('heat bands', () => {
  it('follow the payload limits in severity order', () => {
    expect(bands.map((b) => [b.key, b.label, b.max])).toEqual([
      ['low', 'Low', 25],
      ['medium', 'Medium', 50],
      ['high', 'High', 75],
      ['critical', 'Critical', 100],
    ])
  })
  it('are empty without limits, and skip a band the payload omits', () => {
    expect(heatBandsFrom(null)).toEqual([])
    expect(heatBandsFrom({ low: LIMITS.low, high: LIMITS.high }).map((b) => b.key)).toEqual(['low', 'high'])
  })
  it('place a value on the band edge in the lower band and an overflow in the top band', () => {
    expect(bandIndexOf(bands, 25)).toBe(0)
    expect(bandIndexOf(bands, 26)).toBe(1)
    expect(bandIndexOf(bands, 50)).toBe(1)
    expect(bandIndexOf(bands, 150)).toBe(3)
  })
})

describe('buildHeat', () => {
  // The three cases the scratch site showed: edge-of-band likelihood must not land on a colour that disagrees with its dot.
  const matrix = [
    { probability: 86, impact: 70, risk_category: 'High' },
    { probability: 48, impact: 60, risk_category: 'Medium' },
    { probability: 56, impact: 40, risk_category: 'Low' },
  ]
  const { rows, register } = buildHeat(bands, matrix)
  const cell = (rowLabel: string, col: number) => rows.find((r) => r.label === rowLabel)!.cells[col]

  it('runs likelihood rows from critical down to low, impact columns from low up', () => {
    expect(rows.map((r) => r.label)).toEqual(['Critical', 'High', 'Medium', 'Low'])
    expect(rows[0].cells.map((c) => c.key)).toEqual(['critical-low', 'critical-medium', 'critical-high', 'critical-critical'])
  })
  it('places each risk by its likelihood row and impact column', () => {
    expect(register.map((r) => [r.n, r.row, r.col])).toEqual([[1, 3, 2], [2, 1, 2], [3, 2, 1]])
    expect(cell('Critical', 2).risks.map((r) => r.n)).toEqual([1])
  })
  it('colours an occupied cell with the risk server category, not the band midpoints', () => {
    // 48 x 60 / 100 = 28.8 is Medium; the midpoints (38 x 63 / 100 = 24) would have said Low.
    expect(cell('Medium', 2).severity).toBe('medium')
    expect(cell('Critical', 2).severity).toBe('high')
    expect(cell('High', 1).severity).toBe('low')
  })
  it('colours an empty cell from the band midpoints multiplied', () => {
    expect(cell('Critical', 0).severity).toBe('low')
    expect(cell('Critical', 3).severity).toBe('critical')
    expect(cell('Low', 3).severity).toBe('low')
  })
  it('takes the worst category when a cell holds several risks', () => {
    const two = buildHeat(bands, [
      { probability: 10, impact: 10, risk_category: 'Low' },
      { probability: 12, impact: 15, risk_category: 'High' },
    ])
    expect(two.rows[3].cells[0].severity).toBe('high')
  })
  it('does not throw on a risk without a category, and renders without bands', () => {
    expect(buildHeat(bands, [{ probability: 5, impact: 5 }]).rows[3].cells[0].severity).toBe('low')
    expect(buildHeat([], [])).toEqual({ register: [], rows: [] })
  })
})
