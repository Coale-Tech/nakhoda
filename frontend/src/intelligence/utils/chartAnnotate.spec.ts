import { describe, expect, it } from 'vitest'
import { axisChartProps, type AxisChartConfig } from './chartConfig'

type Kind = 'peak' | 'low' | 'latest'
type Mark = { data: { coord: unknown[] }[]; label: { formatter: (p: { value: number }) => string } }

const data = [
	{ m: 'Jan', v: 10 },
	{ m: 'Feb', v: 30 },
	{ m: 'Mar', v: 5 },
	{ m: 'Apr', v: 30 },
	{ m: 'May', v: 20 },
]
const cfg = (annotate?: Kind[], rows = data): AxisChartConfig => ({
	data: rows,
	title: '',
	xAxis: { key: 'm', type: 'category' },
	yAxis: {},
	series: [{ name: 'v', type: 'bar', annotate }],
})
const mark = (props: { seriesConfig: Record<string, { echartOptions?: unknown }> }) =>
	(props.seriesConfig.v.echartOptions as { markPoint?: Mark } | undefined)?.markPoint

describe('series annotate', () => {
	it('labels peak, low and latest at their own x, formatted', () => {
		const m = mark(axisChartProps(cfg(['peak', 'low', 'latest']), { valueFormat: (v) => `$${v}` }))!
		expect(m.data.map((d) => d.coord)).toEqual([
			['Feb', 30],
			['Mar', 5],
			['May', 20],
		])
		expect(m.label.formatter({ value: 30 })).toBe('$30')
	})

	it('does not label the same point twice', () => {
		const rows = [...data.slice(0, 4), { m: 'May', v: 99 }]
		expect(mark(axisChartProps(cfg(['peak', 'latest'], rows)))!.data).toHaveLength(1)
	})

	it('adds nothing without annotate', () => {
		expect(mark(axisChartProps(cfg()))).toBeUndefined()
	})
})
