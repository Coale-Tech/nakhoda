import { describe, expect, it } from 'vitest'
import { axisChartProps, seriesKey, usesDirectLabels, type AxisChartConfig } from './chartConfig'

const rows = [
	{ m: 'Jan', a: 10, b: 4 },
	{ m: 'Feb', a: 30, b: 6 },
]
const cfg = (over: Partial<AxisChartConfig> = {}): AxisChartConfig => ({
	data: rows,
	title: '',
	xAxis: { key: 'm', type: 'category' },
	yAxis: { yMin: 5 },
	series: [{ name: 'a', type: 'bar' }],
	...over,
})

describe('IBCS chart config', () => {
	it('drops a positive yMin on bars (CH 1.1) but keeps it on lines', () => {
		expect(axisChartProps(cfg()).yAxis?.min).toBeUndefined()
		const line = axisChartProps(cfg({ series: [{ name: 'a', type: 'line' }] }))
		expect(line.yAxis).toEqual({ min: 5 })
	})

	it('hides the value scale when bars carry data labels (SI 3.1)', () => {
		const opts = axisChartProps(cfg({ series: [{ name: 'a', type: 'bar', showDataLabels: true }] })).yAxis?.echartOptions
		expect(opts?.axisLabel).toMatchObject({ show: false })
		expect(opts?.splitLine).toMatchObject({ show: false })
	})

	it('maps reference marks to horizontal reference lines', () => {
		const props = axisChartProps(cfg({ reference: [{ value: 100, label: 'Target' }] }))
		expect(props.referenceLines).toEqual([{ axis: 'y', value: 100, label: 'Target' }])
	})

	it('labels lines directly and keeps its own key only for mixed series', () => {
		const lines = cfg({ series: [{ name: 'a', type: 'line' }, { name: 'b', type: 'line' }] })
		expect(usesDirectLabels(lines)).toBe(true)
		expect(seriesKey(lines)).toBeNull()
		const mixed = cfg({ series: [{ name: 'a', type: 'bar', scenario: 'AC' }, { name: 'b', type: 'bar', scenario: 'PY' }] })
		expect(usesDirectLabels(mixed)).toBe(false)
		expect(seriesKey(mixed)).toHaveLength(2)
	})
})
