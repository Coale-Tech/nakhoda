import { describe, expect, it } from 'vitest'
import { deptBarFill, varianceInk } from './budgetVarianceInk'

describe('budget variance colour (F5)', () => {
	it('is red only when the backend marks the line adverse', () => {
		expect(varianceInk(12, false)).toBe('text-neg')
		expect(deptBarFill(false)).toBe('bg-surface-red-5')
	})

	it('a favourable line is never red, whatever the sign of the variance', () => {
		// an expense under budget has a negative variance; income over budget a positive one: both favourable
		for (const pct of [-30, -0.1, 0, 0.1, 30]) {
			expect(varianceInk(pct, true)).toBe('text-pos')
		}
		expect(deptBarFill(true)).toBe('bg-surface-green-3')
	})

	it('a line without a budget (no flag) stays neutral, not red or green', () => {
		for (const flag of [null, undefined]) {
			expect(varianceInk(50, flag)).toBe('text-ink-gray-9')
			expect(deptBarFill(flag)).toBe('bg-surface-gray-5')
		}
	})

	it('ignores the percentage when the flag is present (a positive expense variance is adverse, a positive income variance is not)', () => {
		expect(varianceInk(10, false)).toBe('text-neg')
		expect(varianceInk(10, true)).toBe('text-pos')
	})
})
