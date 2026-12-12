import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import WaterfallRows from './WaterfallRows.vue'

const rows = (amounts: number[]) => amounts.map((amount, i) => ({ label: `Row ${i}`, amount, direction: 'neutral' as const }))
const lines = (amounts: number[]) =>
	mount(WaterfallRows, { props: { rows: rows(amounts), currency: 'INR', total: 'Total' } })
		.findAll('dd')
		.map((d) => d.text().replace(/\s+/g, ' '))

describe('WaterfallRows bridge figures', () => {
	it('prints a negative step and its running total in the same form', () => {
		const [first, second, total] = lines([-2_000_000, -300_000])
		// `-₹20L` beside `₹-20L` would be one number written two ways.
		expect(first).toBe('-₹20L')
		expect(second).toBe('-₹3L = -₹23L')
		expect(total).toBe('-₹23L')
	})

	it('adds the plus sign to a positive step only', () => {
		const [first, second] = lines([1_000_000, 500_000])
		expect(first).toBe('+₹10L')
		expect(second).toBe('+₹5L = ₹15L')
	})

	it('leaves out a running total that only repeats the first step', () => {
		expect(lines([1_800_000])[0]).not.toContain('=')
	})
})
