import { describe, expect, it } from 'vitest'
import { EINVOICE_COVERAGE_TARGET, NOT_MEASURED, einvoiceStatus, returnStatus, variancePct } from './taxRiskStatus'

describe('returnStatus', () => {
  it('rates only an overdue return red and never shows an unmeasured one as filed', () => {
    expect(returnStatus('Overdue')).toEqual({ severity: 'high', label: 'Overdue' })
    expect(returnStatus('Pending').severity).toBe('medium')
    expect(returnStatus('Filed').severity).toBe('none')
    expect(returnStatus('Not Due').label).toBe('Not due')
    for (const word of ['No Data', 'Not Available', 'Not Tracked', '', null, undefined]) {
      expect(returnStatus(word)).toEqual({ severity: 'none', label: NOT_MEASURED })
    }
  })
})

describe('einvoiceStatus', () => {
  it('has one target and two states', () => {
    expect(einvoiceStatus(EINVOICE_COVERAGE_TARGET).label).toBe('Covered')
    expect(einvoiceStatus(80)).toEqual({ severity: 'medium', label: 'Below target' })
    expect(einvoiceStatus(null).label).toBe(NOT_MEASURED)
  })
  it('honours a server-sent target', () => {
    expect(einvoiceStatus(90, 90).label).toBe('Covered')
  })
})

describe('variancePct', () => {
  it('computes a signed change on a positive base', () => {
    expect(variancePct(110, 100)).toBeCloseTo(10)
    expect(variancePct(-50, -100)).toBeCloseTo(50)
  })
  it('is null when the base is missing, zero or on the other side of zero', () => {
    expect(variancePct(10, null)).toBeNull()
    expect(variancePct(10, 0)).toBeNull()
    expect(variancePct(-10, 40)).toBeNull()
    expect(variancePct(null, 40)).toBeNull()
  })
})
