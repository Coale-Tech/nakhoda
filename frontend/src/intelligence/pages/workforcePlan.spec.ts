import { describe, expect, it } from 'vitest'
import { gapText, planBasis, planRows, positionLabel, type WorkforcePlan } from './workforcePlan'

/** People check H5: what the "Approved positions and gaps" panel prints from the server's rows. */
describe('gapText', () => {
  it('prints an open position as its count', () => {
    expect(gapText({ gap: 3 })).toBe('3')
    expect(gapText({ gap: 0 })).toBe('0')
  })
  it('prints an over-filled position as "over by N", never a negative number', () => {
    expect(gapText({ gap: -2 })).toBe('over by 2')
    expect(gapText({ gap: -2 })).not.toContain('-')
  })
  it('prints a dash when the gap is absent', () => {
    expect(gapText({})).toBe('-')
    expect(gapText({ gap: null })).toBe('-')
    expect(gapText({ gap: Number.NaN })).toBe('-')
  })
})

describe('positionLabel', () => {
  it('names the department, or says the plan is company-wide', () => {
    expect(positionLabel({ designation: 'Welder', department: 'Fab - JKM' })).toEqual({ title: 'Welder', scope: 'Fab - JKM' })
    expect(positionLabel({ designation: 'Welder', department: null })).toEqual({ title: 'Welder', scope: 'All departments' })
  })
})

describe('planBasis', () => {
  const p = { name: 'FY27 plan', from_date: '2026-04-01', to_date: '2027-03-31' }
  it('states the plan and its window', () => {
    expect(planBasis([p])).toContain('Staffing plan in force today: FY27 plan (2026-04-01 to 2027-03-31)')
  })
  it('lists several plans', () => {
    const text = planBasis([p, { ...p, name: 'Sales top-up' }])
    expect(text).toContain('Staffing plans in force today')
    expect(text).toContain('Sales top-up')
  })
  it('is empty with no plan', () => {
    expect(planBasis([])).toBe('')
    expect(planBasis(undefined)).toBe('')
  })
})

describe('planRows', () => {
  const rows = [{ designation: 'A', approved: 1, filled: 1, gap: 0 }]
  it('shows the rows only when a plan is in force', () => {
    expect(planRows({ available: true, rows } as WorkforcePlan)).toEqual(rows)
    expect(planRows({ available: false, rows: [], note: 'none' })).toEqual([])
    expect(planRows(null)).toEqual([])
  })
})
