import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import IntelligenceChart from './IntelligenceChart.vue'

vi.mock('frappe-ui/charts', () => {
	const stub = { inheritAttrs: false, template: '<div />' }
	return { BarChart: stub, LineChart: stub, AreaChart: stub, DonutChart: stub }
})

const config = (n: number) => ({
	data: Array.from({ length: n }, (_, i) => ({ d: `day ${i}`, v: i })),
	title: '',
	xAxis: { key: 'd', type: 'category' },
	yAxis: {},
	series: [{ name: 'v', type: 'bar' }],
})

describe('the accessible table says when it is cut short', () => {
	it('names the cap and the true row count under the table', () => {
		const w = mount(IntelligenceChart, { props: { label: 'Daily', config: config(300) } })
		expect(w.findAll('tbody tr')).toHaveLength(120)
		expect(w.text()).toContain('Showing the first 120 of 300 rows')
	})

	it('says nothing when every row is shown', () => {
		const w = mount(IntelligenceChart, { props: { label: 'Daily', config: config(120) } })
		expect(w.findAll('tbody tr')).toHaveLength(120)
		expect(w.text()).not.toContain('Showing the first')
	})
})
