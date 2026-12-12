import { describe, expect, it } from 'vitest'
import {
	NO_VALUE,
	fmtSigned,
	formatCount,
	formatDate,
	formatDateTime,
	formatMoney,
	formatMonth,
	formatPeriodRange,
} from './format'

const NB = '\u00a0'

describe('Money notation', () => {
	it('prints the standard currency format, in lakh and crore for INR', () => {
		expect(formatMoney(316_871_197, 'INR', { compact: true })).toBe('₹31.7Cr')
		expect(formatMoney(340_000, 'INR', { compact: true })).toBe('₹3.4L')
		expect(formatMoney(316_871_197, 'INR')).toBe('₹31,68,71,197')
		expect(formatMoney(316_871_197, 'KES', { compact: true })).toBe(`Ksh${NB}316.9M`)
		expect(formatMoney(1_200_000_000, 'KES', { compact: true })).toBe(`Ksh${NB}1.2B`)
		expect(formatMoney(316_871_197, 'KES')).toBe(`Ksh${NB}316,871,197`)
	})

	it('promotes the unit when rounding reaches the next one so a figure never shows four digits', () => {
		expect(formatMoney(999_950, 'KES', { compact: true })).toBe(`Ksh${NB}1M`)
	})

	it('keeps the sign on the number and prints zero as zero', () => {
		expect(formatMoney(-5_000_000, 'KES', { compact: true })).toBe(`-Ksh${NB}5M`)
		expect(formatMoney(-0.2, 'KES')).toBe(`Ksh${NB}0`)
	})

	it('formats a bare number when no currency is known, and a dash when no value is', () => {
		expect(formatMoney(316_871_197, null, { compact: true })).toBe('316.9M')
		expect(formatMoney(null, 'KES')).toBe(NO_VALUE)
	})

	it('abbreviates counts with a lower-case prefix', () => {
		expect(formatCount(13_500, { compact: true })).toBe('13.5k')
	})
})

describe('fmtSigned', () => {
	it('always signs a non-zero variance', () => {
		expect(fmtSigned(5.2)).toBe('+5.2%')
		expect(fmtSigned(-3.1)).toBe('-3.1%')
	})

	it('never prints +0.0 or -0.0', () => {
		expect(fmtSigned(0)).toBe('0.0%')
		expect(fmtSigned(0.04)).toBe('0.0%')
		expect(fmtSigned(-0.04)).toBe('0.0%')
	})

	it('supports percentage points, other digits and a missing value', () => {
		expect(fmtSigned(2, { unit: 'pp' })).toBe('+2.0pp')
		expect(fmtSigned(12, { unit: '', digits: 0 })).toBe('+12')
		expect(fmtSigned(null)).toBe(NO_VALUE)
		expect(fmtSigned(undefined)).toBe(NO_VALUE)
	})
})

describe('ISO 8601 dates', () => {
	it('prints dates, months, timestamps and ranges the ISO way', () => {
		expect(formatDate('2026-02-03')).toBe('2026-02-03')
		expect(formatMonth('2026-04-15')).toBe('2026-04')
		expect(formatDateTime('2026-02-03T14:30:00')).toBe('2026-02-03 14:30')
		expect(formatPeriodRange({ start: '2026-04-01', end: '2026-11-29' })).toBe('2026-04-01..2026-11-29')
	})

	it('is empty or a dash, never a made-up date, when the input is missing', () => {
		expect(formatPeriodRange({ start: '2026-04-01', end: null })).toBe('')
		expect(formatDate(null)).toBe(NO_VALUE)
	})
})
