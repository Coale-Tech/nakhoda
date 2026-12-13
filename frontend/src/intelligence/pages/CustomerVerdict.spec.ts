import { describe, expect, it } from 'vitest'
import { customerVerdict } from './customerLogic'

describe('customer verdict sentence', () => {
  it('names each figure with its basis', () => {
    expect(
      customerVerdict({
        churnScorePct: 62, churnRisk: 'High', healthScore: 45, healthStatus: 'Fair',
        overdueCount: 3, outstandingText: '12,000', creditUsedPct: 85,
      }),
    ).toBe('Churn risk is 62%, high; health is fair at 45 of 100; 3 invoices are overdue, 12,000 outstanding; 85% of the recommended credit limit is used.')
  })

  it('says not measured rather than printing zero', () => {
    expect(customerVerdict({ churnRisk: 'Unknown', healthStatus: 'Unknown' }))
      .toBe('Churn risk is not measured; health is not measured; overdue invoices are not measured.')
  })

  it('keeps real zeros and the singular', () => {
    expect(customerVerdict({ churnScorePct: 0, churnRisk: 'Low', healthScore: 80, healthStatus: 'Good', overdueCount: 0 }))
      .toBe('Churn risk is 0%, low; health is good at 80 of 100; no invoices are overdue.')
    expect(customerVerdict({ churnRisk: 'Unknown', healthStatus: 'Unknown', overdueCount: 1 }))
      .toContain('1 invoice is overdue.')
  })

  it('omits the credit clause when no limit is recommended', () => {
    expect(customerVerdict({ churnRisk: 'Unknown', healthStatus: 'Unknown', overdueCount: 0 })).not.toContain('credit')
  })
})
