import { describe, expect, it } from 'vitest'
import { annotationNotes, annotationPoints, axisChartProps, prefersHorizontal, type AxisChartConfig } from './chartConfig'

const rows = [
	{ m: 'Jan', total: 10, won: 4 },
	{ m: 'Feb', total: 30, won: 12 },
	{ m: 'Mar', total: 20, won: null },
]
const cfg = (over: Partial<AxisChartConfig> = {}): AxisChartConfig => ({
	data: rows,
	title: '',
	xAxis: { key: 'm', type: 'category' },
	yAxis: {},
	series: [
		{ name: 'total', type: 'bar' },
		{ name: 'won', type: 'bar' },
	],
	...over,
})

type Mark = { data: { coord: unknown[]; value: number; label: { formatter: string } }[] }
const markPoint = (c: AxisChartConfig, name: string) =>
	(axisChartProps(c).seriesConfig[name].echartOptions as { markPoint?: Mark }).markPoint

describe('chart annotations (IBCS SA 4.5)', () => {
	it('numbers the notes 1..n in array order', () => {
		const c = cfg({ annotations: [{ x: 'Feb', text: 'Peak month' }, { x: 'Jan', text: 'Start' }] })
		expect(annotationNotes(c)).toEqual([
			{ n: 1, text: 'Peak month' },
			{ n: 2, text: 'Start' },
		])
	})

	it('puts the marker on the first series by default and on a named series when asked', () => {
		const c = cfg({ annotations: [{ x: 'Feb', text: 'a' }, { x: 'Feb', text: 'b', series: 'won' }] })
		expect(annotationPoints(c)).toEqual([
			{ n: 1, series: 'total', x: 'Feb', y: 30 },
			{ n: 2, series: 'won', x: 'Feb', y: 12 },
		])
		expect(markPoint(c, 'total')?.data.map((d) => d.coord)).toEqual([['Feb', 30]])
		expect(markPoint(c, 'won')?.data[0]).toMatchObject({ coord: ['Feb', 12], value: 2, label: { formatter: '2' } })
	})

	it('keeps the number of a note it cannot place, so the list and the plot stay linked', () => {
		const c = cfg({
			annotations: [
				{ x: 'Dec', text: 'no such month' },
				{ x: 'Mar', text: 'missing value', series: 'won' },
				{ x: 'Jan', text: 'placed' },
			],
		})
		expect(annotationNotes(c).map((n) => n.n)).toEqual([1, 2, 3])
		expect(annotationPoints(c).map((p) => p.n)).toEqual([3])
	})

	it('flips the coordinate for horizontal bars', () => {
		const c = cfg({ swapXY: true, annotations: [{ x: 'Feb', text: 'a' }] })
		expect(markPoint(c, 'total')?.data[0].coord).toEqual([30, 'Feb'])
	})

	it('rides the top of the stack on a stacked chart', () => {
		const c = cfg({ stacked: true, annotations: [{ x: 'Feb', text: 'a', series: 'won' }] })
		expect(annotationPoints(c)[0].y).toBe(42)
	})

	it('keeps peak marks and adds numbered ones to the same series', () => {
		const c = cfg({
			series: [{ name: 'total', type: 'bar', annotate: ['peak'] }, { name: 'won', type: 'bar' }],
			annotations: [{ x: 'Jan', text: 'a' }],
		})
		expect(markPoint(c, 'total')?.data.map((d) => d.coord)).toEqual([['Feb', 30], ['Jan', 10]])
	})

	it('adds no mark when there are no annotations', () => {
		expect(markPoint(cfg(), 'total')).toBeUndefined()
	})

	it('shades a range when the annotation has an end', () => {
		const c = cfg({ annotations: [{ x: 'Jan', x2: 'Feb', text: 'Campaign' }] })
		const area = axisChartProps(c).seriesConfig.total.echartOptions as { markArea?: { data: unknown[] } }
		expect(area.markArea?.data).toEqual([[{ xAxis: 'Jan' }, { xAxis: 'Feb' }]])
		const flipped = axisChartProps({ ...c, swapXY: true }).seriesConfig.total.echartOptions as { markArea?: { data: unknown[] } }
		expect(flipped.markArea?.data).toEqual([[{ yAxis: 'Jan' }, { yAxis: 'Feb' }]])
	})
})

describe('overlapped columns (IBCS)', () => {
	const eo = (c: AxisChartConfig, name: string) => axisChartProps(c).seriesConfig[name].echartOptions as Record<string, unknown>

	it('draws the overlay at half the base width, pulled onto the base centre', () => {
		const c = cfg({ series: [{ name: 'total', type: 'bar' }, { name: 'won', type: 'bar', overlay: true }] })
		expect(eo(c, 'total').barWidth).toBe('60%')
		expect(eo(c, 'won')).toMatchObject({ barWidth: '30%', barMaxWidth: 16, barGap: '-75%' })
	})

	it('leaves charts without an overlay on frappe-ui sizing', () => {
		expect(eo(cfg(), 'total').barWidth).toBeUndefined()
		expect(eo(cfg(), 'won').barGap).toBeUndefined()
	})
})

describe('prefersHorizontal (Ask charts)', () => {
	it('keeps few short names, and time labels, as columns', () => {
		expect(prefersHorizontal(['Kenya', 'Tanzania', 'Uganda'])).toBe(false)
		expect(prefersHorizontal(['Jan 2026', 'Feb 2026', 'Mar 2026'])).toBe(false)
		expect(prefersHorizontal(['2024-01', '2024-02', '2024-03', '2024-04', '2024-05', '2024-06', '2024-07', '2024-08', '2024-09'])).toBe(false)
		expect(prefersHorizontal(['Q1', 'Q2', 'Q3', 'Q4'])).toBe(false)
	})

	it('goes horizontal for long names or many bars', () => {
		expect(prefersHorizontal(['Nairobi Hardware Supplies', 'Acme'])).toBe(true)
		expect(prefersHorizontal(['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i'])).toBe(true)
	})

	it('treats an empty series as columns', () => {
		expect(prefersHorizontal([])).toBe(false)
	})
})
