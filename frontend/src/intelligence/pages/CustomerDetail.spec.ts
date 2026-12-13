import { describe, expect, it } from 'vitest'
import { creditUse } from './customerLogic'

describe('credit limit use (X4)', () => {
  it('is the share of the recommended limit already outstanding', () => {
    expect(creditUse(50, 200)).toEqual({ usedPct: 25, severity: 'low' })
  })

  it('turns amber at 80% and red at 100% or more', () => {
    expect(creditUse(160, 200).severity).toBe('medium')
    expect(creditUse(190, 200).severity).toBe('medium')
    expect(creditUse(200, 200).severity).toBe('high')
    expect(creditUse(300, 200)).toEqual({ usedPct: 150, severity: 'high' })
  })

  it('no recommended limit gives 0 and low, and never divides by zero', () => {
    expect(creditUse(500, 0)).toEqual({ usedPct: 0, severity: 'low' })
    expect(creditUse(undefined, 0).usedPct).toBe(0)
  })

  it('nothing outstanding is a real zero', () => {
    expect(creditUse(null, 200).usedPct).toBe(0)
  })
})
