import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import IntelligenceChart from './IntelligenceChart.vue'

/**
 * The contract this wrapper holds: dashboards keep passing the legacy axis/donut
 * config, and it reaches the right frappe-ui chart with `prefers-reduced-motion`
 * forced through `echartOptions` (frappe-ui animates the entry and never reads it).
 */

// frappe-ui's charts mount real echarts; stub each and capture the props it receives.
const received: { chart: string; props: Record<string, any> }[] = []
vi.mock('frappe-ui/charts', () => {
	const stub = (chart: string) => ({
		name: chart,
		inheritAttrs: false,
		template: `<div data-testid="${chart}" />`,
		created() {
			// @ts-expect-error runtime stub reads its own attrs
			received.push({ chart, props: { ...this.$attrs } })
		},
	})
	return {
		BarChart: stub('bar'),
		LineChart: stub('line'),
		AreaChart: stub('area'),
		DonutChart: stub('donut'),
	}
})

const axisConfig = {
	data: [{ month: 'Jan', Leads: 4 }],
	title: '',
	xAxis: { key: 'month', type: 'category' as const },
	yAxis: {},
	series: [{ name: 'Leads', type: 'bar' as const }],
}

function stubMatchMedia(matches: boolean) {
	vi.stubGlobal(
		'matchMedia',
		vi.fn(() => ({
			matches,
			media: '(prefers-reduced-motion: reduce)',
			addEventListener: vi.fn(),
			removeEventListener: vi.fn(),
		})),
	)
}

const last = () => received[received.length - 1]

describe('IntelligenceChart', () => {
	beforeEach(() => {
		received.length = 0
		vi.unstubAllGlobals()
	})

	it('leaves frappe-ui animation alone when no preference is set', () => {
		stubMatchMedia(false)
		mount(IntelligenceChart, { props: { config: axisConfig } })
		expect(last().props.echartOptions).toBeUndefined()
	})

	it('disables animation when the user prefers reduced motion', () => {
		stubMatchMedia(true)
		mount(IntelligenceChart, { props: { config: axisConfig } })
		expect(last().props.echartOptions).toMatchObject({
			animation: false,
			animationDuration: 0,
			animationDurationUpdate: 0,
		})
	})

	it('still hands over the full chart, it only drops the tween', () => {
		stubMatchMedia(true)
		mount(IntelligenceChart, { props: { config: axisConfig } })
		expect(last().props).toMatchObject({ x: 'month', y: ['Leads'], data: axisConfig.data })
	})

	it('picks the chart component from the series marks', () => {
		stubMatchMedia(false)
		const mark = (series: { name: string; type: 'bar' | 'line' | 'area' }[]) => {
			mount(IntelligenceChart, { props: { config: { ...axisConfig, series } } })
			return last().chart
		}
		expect(mark([{ name: 'A', type: 'bar' }])).toBe('bar')
		expect(mark([{ name: 'A', type: 'line' }])).toBe('line')
		expect(mark([{ name: 'A', type: 'area' }])).toBe('area')
		expect(mark([{ name: 'A', type: 'line' }, { name: 'B', type: 'bar' }])).toBe('bar')
		expect(mark([{ name: 'A', type: 'area' }, { name: 'B', type: 'line' }])).toBe('line')
	})

	it('splits series across the two value axes and maps per-series style', () => {
		stubMatchMedia(false)
		mount(IntelligenceChart, {
			props: {
				valueFormat: (v: number, s: string) => `${s}:${v}`,
				config: {
					...axisConfig,
					yAxis: { title: 'KES', yMin: 0 },
					y2Axis: { title: 'Margin %', yMin: 0 },
					colors: ['#111111'],
					series: [
						{ name: 'Net Sales', type: 'bar' as const, axis: 'y' as const },
						{ name: 'Margin %', type: 'line' as const, axis: 'y2' as const, showDataPoints: true, color: '#222222', lineType: 'dashed' as const },
					],
				},
			},
		})
		const p = last().props
		expect(p.y).toEqual(['Net Sales'])
		expect(p.y2).toEqual(['Margin %'])
		// Tick labels go through the same `valueFormat`, so INR reads 20L, not frappe-ui's 2M.
		expect(p.yAxis).toEqual({ title: 'KES', min: 0, echartOptions: { axisLabel: { formatter: expect.any(Function) } } })
		expect(p.yAxis.echartOptions.axisLabel.formatter(5)).toBe(':5')
		expect(p.y2Axis).toEqual({ title: 'Margin %', min: 0, echartOptions: { axisLabel: { formatter: expect.any(Function) } } })
		expect(p.seriesConfig['Net Sales'].color).toBe('#111111')
		expect(p.seriesConfig['Margin %']).toMatchObject({ color: '#222222', type: 'line', showDataPoints: true, dashed: true })
		expect(p.seriesConfig['Margin %'].format(3)).toBe('Margin %:3')
	})

	it('hands a missing value over as a gap, not a zero', () => {
		stubMatchMedia(false)
		mount(IntelligenceChart, {
			props: { config: { ...axisConfig, data: [{ month: 'Jan', Leads: null }] } },
		})
		expect(last().props.data[0].Leads).toBeUndefined()
	})

	it('maps a donut config to DonutChart props', () => {
		stubMatchMedia(false)
		mount(IntelligenceChart, {
			props: {
				kind: 'donut',
				config: { data: [{ k: 'a', v: 1 }], title: '', categoryColumn: 'k', valueColumn: 'v', maxSliceCount: 5 },
			},
		})
		expect(last().chart).toBe('donut')
		expect(last().props).toMatchObject({ category: 'k', value: 'v', maxSlices: 5 })
	})

	it('hides frappe-ui legend only when asked', () => {
		stubMatchMedia(false)
		const hidden = mount(IntelligenceChart, { props: { config: axisConfig, hideLegend: true } })
		const shown = mount(IntelligenceChart, { props: { config: axisConfig } })
		expect(hidden.classes()).toContain('ic-hide-legend')
		expect(shown.classes()).not.toContain('ic-hide-legend')
	})

	it('surfaces a message instead of throwing on an invalid config', () => {
		stubMatchMedia(false)
		// swapXY is unsupported for a line series; the translation throws
		mount(IntelligenceChart, {
			props: {
				config: { ...axisConfig, swapXY: true, series: [{ name: 'Leads', type: 'line' as const }] },
			},
		})
		expect(last().props.error).toMatch(/swapXY/)
	})
})
