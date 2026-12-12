import { describe, expect, it } from 'vitest'
import { fmtCompact, fmtDate, fmtDays, fmtInt, fmtMoney, fmtPct, formatAsOf } from './format'

describe('page-facing formatters', () => {
  it('pluralises days and rounds first', () => {
    expect(fmtDays(1)).toBe('1 day')
    expect(fmtDays(0.6)).toBe('1 day')
    expect(fmtDays(62)).toBe('62 days')
    expect(fmtDays(0)).toBe('0 days')
  })

  it('accepts numeric strings, which Frappe sends for Decimal fields', () => {
    expect(fmtInt('3763')).toBe('3,763')
    expect(fmtPct('74.67')).toBe('74.7%')
    expect(fmtPct(74.67, 0)).toBe('75%')
  })

  it('renders absence as a dash, never a confident zero', () => {
    for (const f of [fmtDays, fmtInt, fmtPct, fmtCompact]) {
      expect(f(null)).toBe('-')
      expect(f(undefined)).toBe('-')
    }
    expect(fmtInt(0)).toBe('0')
  })

  it('groups money in millions, not lakh, and keeps negatives', () => {
    expect(fmtMoney(28138168.84, null)).toBe('28,138,169')
    expect(fmtMoney(-1500, null)).toBe('-1,500')
    expect(fmtCompact(1234567)).toBe('1.2m')
  })

  it('formatAsOf keeps a date-only stamp a date', () => {
    expect(formatAsOf('2026-10-14')).toBe('2026-10-14')
    expect(formatAsOf('')).toBe('')
  })

  it('fmtDate gives one shape for ISO strings, timestamps and Date objects', () => {
    expect(fmtDate('2026-10-14')).toBe('2026-10-14')
    expect(fmtDate('2026-10-14 09:30:00')).toBe('2026-10-14')
    expect(fmtDate(new Date(2026, 9, 14))).toBe('2026-10-14')
    expect(fmtDate(null)).toBe('-')
  })

  it('never prints a negative zero', () => {
    expect(fmtMoney(-0.3, 'INR')).toBe('₹0')
    expect(fmtMoney(-0, 'INR', { compact: true })).toBe('₹0')
    expect(fmtCompact(-0.02)).toBe('0')
    expect(fmtPct(-0.01)).toBe('0.0%')
    expect(fmtDays(-0.2)).toBe('0 days')
    expect(fmtMoney(-1500, 'INR')).toBe('-₹1,500')
  })
})
