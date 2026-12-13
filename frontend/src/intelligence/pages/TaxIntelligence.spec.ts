import { describe, expect, it } from 'vitest'
import { gstr3bDots, legalDeadline, legalSeverity, sortLegalRows, type LegalRow } from './taxLogic'
import { NOT_MEASURED, returnStatus } from '../components/taxRiskStatus'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

describe('legal register order (T6)', () => {
  const rows: LegalRow[] = [
    { name: 'far', next_date: '2027-03-01', due_in_days: 90, exposure: 500 },
    { name: 'undated', next_date: null, due_in_days: null, exposure: 9000 },
    { name: 'late', next_date: '2026-10-01', due_in_days: -40, overdue: true, exposure: 100 },
    { name: 'near', next_date: '2026-12-10', due_in_days: 5, exposure: 50 },
    { name: 'later-overdue', next_date: '2026-11-20', due_in_days: -3, overdue: true, exposure: 10 },
  ]

  it('puts overdue first, then by nearest date, with undated matters last', () => {
    expect(sortLegalRows(rows).map((r) => r.name)).toEqual(['late', 'later-overdue', 'near', 'far', 'undated'])
  })

  it('does not mutate the payload and breaks date ties by larger exposure', () => {
    const tie: LegalRow[] = [
      { name: 'a', next_date: '2026-12-01', exposure: 1 },
      { name: 'b', next_date: '2026-12-01', exposure: 2 },
    ]
    expect(sortLegalRows(tie).map((r) => r.name)).toEqual(['b', 'a'])
    expect(tie.map((r) => r.name)).toEqual(['a', 'b'])
    expect(sortLegalRows([])).toEqual([])
  })

  it('shows the binding deadline with its basis, and overdue by the day count', () => {
    expect(legalDeadline({ next_date: '2026-10-01', next_date_label: 'Reply', due_in_days: -1, overdue: true })).toEqual({
      label: 'Reply',
      date: '2026-10-01',
      note: 'overdue by 1 day',
    })
    expect(legalDeadline({ next_date: '2027-01-04', next_date_label: 'Hearing', due_in_days: 20 })?.note).toBe('in 20 days')
    expect(legalDeadline({ next_date: '2026-12-01', due_in_days: 0 })?.note).toBe('due today')
  })

  it('has no deadline for an undated matter, never a made-up one', () => {
    expect(legalDeadline({ next_date: null })).toBeNull()
    expect(legalSeverity({ next_date: null, due_in_days: null })).toBe('none')
  })

  it('rates overdue red, close amber and distant green', () => {
    expect(legalSeverity({ overdue: true, due_in_days: -2 })).toBe('high')
    expect(legalSeverity({ due_in_days: 14 })).toBe('medium')
    expect(legalSeverity({ due_in_days: 15 })).toBe('low')
  })
})

describe('GSTR-3B dot calendar (T7)', () => {
  it('lists the fiscal year April to March', () => {
    const dots = gstr3bDots([], '2026-04-01', '2026-12', MONTHS)
    expect(dots.map((d) => d.key)).toEqual([
      '2026-04', '2026-05', '2026-06', '2026-07', '2026-08', '2026-09',
      '2026-10', '2026-11', '2026-12', '2027-01', '2027-02', '2027-03',
    ])
    expect(dots[0].label).toBe('Apr')
    expect(dots[11].label).toBe('Mar')
  })

  it('maps filed, overdue and not-filed, and never calls an unlogged past month filed', () => {
    const periods = [
      { period: '2026-04', filing_state: 'filed' },
      { period: '2026-05', filing_state: 'not_filed', overdue: true },
      { period: '2026-11', filing_state: 'not_filed' },
    ]
    const byKey = Object.fromEntries(gstr3bDots(periods, '2026-04-01', '2026-12', MONTHS).map((d) => [d.key, d.status]))
    expect(byKey['2026-04']).toBe('filed')
    expect(byKey['2026-05']).toBe('overdue')
    expect(byKey['2026-06']).toBe('unknown')
    expect(byKey['2026-11']).toBe('pending')
    expect(byKey['2026-12']).toBe('notdue')
    expect(byKey['2027-03']).toBe('notdue')
  })

  it('renders nothing without a fiscal year start', () => {
    expect(gstr3bDots([], null, '2026-12', MONTHS)).toEqual([])
  })
})

describe('return status vocabulary (T1)', () => {
  it('never shows Pending as overdue, and an unknown status as not measured and at least medium', () => {
    expect(returnStatus('Pending').label).not.toMatch(/overdue/i)
    expect(returnStatus('Overdue').severity).toBe('high')
    expect(returnStatus('Unknown')).toEqual({ severity: 'medium', label: NOT_MEASURED })
  })
})
