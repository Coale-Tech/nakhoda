import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import IntelligenceChart from './IntelligenceChart.vue'

vi.mock('frappe-ui/charts', () => {
	const stub = { inheritAttrs: false, template: '<div />' }
	return { BarChart: stub, LineChart: stub, AreaChart: stub, DonutChart: stub }
})

describe('a chart also gives its figures as a table for a screen reader', () => {
	it('lists each point with the series as columns, and "-" for a missing value, never 0', () => {
		const w = mount(IntelligenceChart, {
			props: {
				label: 'Revenue by month',
				config: {
					data: [
						{ m: 'Jan', a: 10, b: null },
						{ m: 'Feb', a: 0, b: 6 },
					],
					title: '',
					xAxis: { key: 'm', type: 'category' },
					yAxis: {},
					series: [
						{ name: 'a', type: 'bar' },
						{ name: 'b', type: 'bar' },
					],
				},
			},
		})
		const t = w.find('table.sr-only')
		expect(t.find('caption').text()).toBe('Revenue by month')
		expect(t.findAll('thead th').map((h) => h.text())).toEqual(['m', 'a', 'b'])
		const rows = t.findAll('tbody tr').map((r) => r.findAll('th,td').map((c) => c.text()))
		expect(rows).toEqual([
			['Jan', '10', '-'],
			['Feb', '0', '6'],
		])
	})

	it('draws a donut as category and value', () => {
		const w = mount(IntelligenceChart, {
			props: {
				kind: 'donut',
				config: { data: [{ k: 'North', v: 5 }], title: '', categoryColumn: 'k', valueColumn: 'v' },
			},
		})
		expect(w.findAll('tbody tr').map((r) => r.findAll('th,td').map((c) => c.text()))).toEqual([['North', '5']])
	})
})
