import { describe, expect, it } from 'vitest'
import { axisChartProps, type AxisChartConfig } from './chartConfig'

const cfg = (series: AxisChartConfig['series']): AxisChartConfig => ({
	data: [{ m: 'Jan', a: 10, f: 12 }],
	title: '',
	xAxis: { key: 'm', type: 'category' },
	series,
})
type Look = { echartOptions?: { lineStyle?: { type?: string }; itemStyle?: { color?: string; decal?: unknown } } }
const opts = (series: AxisChartConfig['series']): Look[] => {
	const byName = axisChartProps(cfg(series)).seriesConfig as unknown as Record<string, Look>
	return series.map((s) => byName[s.name])
}

describe('X6: forecast is drawn differently from actual, in every chart', () => {
	it('draws an actual line solid and a forecast line dotted', () => {
		const [ac, fc] = opts([
			{ name: 'a', type: 'line', scenario: 'AC' },
			{ name: 'f', type: 'line', scenario: 'FC' },
		])
		expect(ac.echartOptions?.lineStyle?.type).toBe('solid')
		expect(fc.echartOptions?.lineStyle?.type).toBe('dotted')
	})

	it('draws an actual bar filled and a forecast bar as a hatched frame', () => {
		const [ac, fc] = opts([
			{ name: 'a', type: 'bar', scenario: 'AC' },
			{ name: 'f', type: 'bar', scenario: 'FC' },
		])
		expect(ac.echartOptions?.itemStyle?.decal).toBeUndefined()
		expect(ac.echartOptions?.itemStyle?.color).not.toBe('transparent')
		expect(fc.echartOptions?.itemStyle?.color).toBe('transparent')
		expect(fc.echartOptions?.itemStyle?.decal).toBeDefined()
	})
})
