import { alphaColor, scenarioInks, themeColor, themeFont } from './chartTheme'
import { fmtSigned } from './format'
import type { TimeGrain } from 'frappe-ui/charts'

/**
 * The config shape every intelligence dashboard hands `IntelligenceChart`.
 *
 * It is the pre-1.0 frappe-ui `AxisChart` config (one object, series described
 * as `{ name, type, color, axis, ... }` and data as wide rows keyed by series
 * name). frappe-ui 1.x charts take flat props instead, so `axisChartProps` below
 * translates it; callers keep this shape unchanged.
 */
type EchartOptions = Record<string, unknown>

/** IBCS scenario: actual, prior year, plan, forecast. */
export type Scenario = 'AC' | 'PY' | 'PL' | 'FC'

export type SeriesConfig = {
	/** Also the row key the series reads its values from. */
	name: string
	type: 'bar' | 'line' | 'area'
	/** Ignored when `scenario` is set: a scenario is told apart by fill pattern, never by hue. */
	color?: string
	/**
	 * Bars/areas: AC solid dark, PY solid light, PL outline only, FC outline + hatch.
	 * Lines: AC thick dark, PY light, PL dashed, FC dotted. Neutral inks only.
	 */
	scenario?: Scenario
	/**
	 * Bar series holding variances (it plots signed deltas): each point is coloured
	 * desirable / undesirable by its sign and labelled `+12` / `-4`.
	 */
	variance?: 'up-good' | 'down-good' | 'neutral'
	axis?: 'y' | 'y2'
	showDataLabels?: boolean
	showDataPoints?: boolean
	/** Line series only. */
	lineType?: 'solid' | 'dashed' | 'dotted'
	/** Area series only. */
	fillOpacity?: number
	/** Bar series only. */
	stackName?: string
	/**
	 * Bar series only: drawn half as wide, centred in front of the bar series before it
	 * (for example converted leads inside total leads).
	 */
	overlay?: boolean
	/** Label the finding on the chart: highest, lowest and/or last value (deduplicated by point). */
	annotate?: ('peak' | 'low' | 'latest')[]
	echartOptions?: EchartOptions
}

export type AxisChartConfig = {
	data: Record<string, unknown>[]
	title: string
	subtitle?: string
	/** Series colours by series index; a series' own `color` wins. */
	colors?: string[]
	xAxis: {
		key: string
		type: 'category' | 'time' | 'value'
		timeGrain?: TimeGrain
		title?: string
		echartOptions?: EchartOptions
	}
	yAxis: { title?: string; yMin?: number; yMax?: number; echartOptions?: EchartOptions }
	y2Axis?: { title?: string; yMin?: number; yMax?: number; echartOptions?: EchartOptions }
	/** Thin horizontal rules with a label at the end: the 100% mark, a target, the plan, a limit. */
	reference?: { value: number; label: string }[]
	/** Numbered findings: a marker on the plot and the text in an ordered list under the chart. */
	annotations?: ChartAnnotation[]
	/** Horizontal bars; bar series only. */
	swapXY?: boolean
	stacked?: boolean
	series: SeriesConfig[]
	echartOptions?: EchartOptions
}

export type DonutChartConfig = {
	data: Record<string, unknown>[]
	title: string
	subtitle?: string
	colors?: string[]
	categoryColumn: string
	valueColumn: string
	maxSliceCount?: number
	showInlineLabels?: boolean
	echartOptions?: EchartOptions
}

export type ValueFormat = (value: number, series: string) => string

/** Which frappe-ui component draws a chart. */
export type ChartMark = 'bar' | 'line' | 'area'

/** Dropped from every chart when the user asks for less motion. */
const NO_MOTION: EchartOptions = { animation: false, animationDuration: 0, animationDurationUpdate: 0 }

const defined = <T extends object>(o: T): T =>
	Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined)) as T

/** `+12`, `-4`, `0`: a variance label. Money formats the magnitude and the sign goes in front. */
function signedLabel(v: number, series: string, format?: ValueFormat): string {
	if (!Number.isFinite(v)) return ''
	if (!format) return fmtSigned(v, { unit: '', digits: Number.isInteger(v) ? 0 : 1 })
	return `${v > 0 ? '+' : v < 0 ? '-' : ''}${format(Math.abs(v), series)}`
}

/**
 * How one scenario draws, in neutral inks only (IBCS UN 3.2): actual is solid dark, prior year
 * solid light, plan an empty frame, forecast a frame with a diagonal hatch. Lines vary by
 * weight and dash instead. `color` is the swatch colour for tooltips and legends.
 */
function scenarioLook(type: SeriesConfig['type'], scenario: Scenario): { color: string; echartOptions: EchartOptions } {
	const n = scenarioInks()
	const hatch = { symbol: 'rect', symbolSize: 1, color: n.dark, dashArrayX: [1, 0], dashArrayY: [2, 4], rotation: Math.PI / 4 }
	if (type === 'bar') {
		const frame = { color: 'transparent', borderColor: n.dark, borderWidth: 1 }
		const itemStyle = {
			AC: { color: n.dark },
			PY: { color: n.lightFill },
			PL: frame,
			FC: { ...frame, decal: hatch },
		}[scenario]
		return { color: scenario === 'PY' ? n.lightFill : n.dark, echartOptions: { itemStyle } }
	}
	const stroke = {
		AC: { color: n.dark, width: type === 'area' ? 2 : 3, type: 'solid' },
		PY: { color: n.lightLine, width: 2, type: 'solid' },
		PL: { color: n.dark, width: type === 'area' ? 1 : 2, type: type === 'area' ? 'solid' : 'dashed' },
		FC: { color: n.dark, width: type === 'area' ? 1 : 2, type: type === 'area' ? 'solid' : 'dotted' },
	}[scenario]
	const echartOptions: EchartOptions = { lineStyle: stroke, itemStyle: { color: stroke.color } }
	if (type === 'area') {
		echartOptions.areaStyle = {
			AC: { color: n.dark, opacity: 0.85 },
			PY: { color: n.lightFill, opacity: 1 },
			PL: { opacity: 0 },
			FC: { color: n.dark, opacity: 0.12 },
		}[scenario]
		if (scenario === 'FC') echartOptions.itemStyle = { color: stroke.color, decal: hatch }
	}
	return { color: stroke.color, echartOptions }
}

/**
 * Several line/area series on one axis name themselves at the line end, so the frappe-ui
 * legend is not needed (IBCS UN 2.3). Not on a two-axis chart: the end labels would sit
 * where the second value axis draws its ticks.
 */
export function usesDirectLabels(config: AxisChartConfig): boolean {
	const { series } = config
	return series.length > 1 && !config.swapXY && series.every((s) => s.type !== 'bar' && s.axis !== 'y2')
}

export type SeriesKeyItem = { name: string; color: string; mark: 'bar' | 'line'; scenario?: Scenario }

/**
 * The key for a multi-series chart that holds a bar: round legend dots cannot show an empty
 * frame or a hatch, so the wrapper draws its own swatches. `null` when the frappe-ui legend
 * stays (one series, direct labels, or a series whose colour only frappe-ui knows).
 */
export function seriesKey(config: AxisChartConfig): SeriesKeyItem[] | null {
	if (config.series.length < 2 || usesDirectLabels(config)) return null
	const items = config.series.map((s, i) => {
		const color = (s.scenario ? scenarioLook(s.type, s.scenario).color : undefined) ?? s.color ?? config.colors?.[i]
		return color ? { name: s.name, color, mark: s.type === 'bar' ? ('bar' as const) : ('line' as const), scenario: s.scenario } : null
	})
	return items.every((it) => it !== null) ? (items as SeriesKeyItem[]) : null
}

export type ChartAnnotation = {
	/** Category the marker sits on (the row's x value). */
	x: string | number
	/** Optional end of a range: the span from `x` to `x2` is shaded. */
	x2?: string | number
	text: string
	/** Series the marker rides on; the first series when omitted. */
	series?: string
}

export type AnnotationPoint = { n: number; series: string; x: string | number; y: number }

/** The linked notes drawn under a chart, numbered 1..n in array order (IBCS SA 4.5). */
export function annotationNotes(config: AxisChartConfig): { n: number; text: string }[] {
	return (config.annotations ?? []).map((a, i) => ({ n: i + 1, text: a.text }))
}

/**
 * Where each numbered marker sits: on its series at the category `x`. A note whose series or
 * category is not in the data keeps its number in the list and gets no marker.
 */
export function annotationPoints(config: AxisChartConfig): AnnotationPoint[] {
	const points: AnnotationPoint[] = []
	;(config.annotations ?? []).forEach((a, i) => {
		const idx = config.series.findIndex((s) => s.name === (a.series ?? config.series[0]?.name))
		const row = config.data.find((r) => String(r[config.xAxis.key]) === String(a.x))
		if (idx < 0 || !row) return
		const own = config.series[idx]
		const num = (name: string): number | undefined => {
			const v = row[name]
			return typeof v === 'number' && Number.isFinite(v) ? v : undefined
		}
		let y = num(own.name)
		if (y === undefined) return
		// shortcut: a stacked marker rides the positive top of its stack and ignores negative segments.
		if (config.stacked && own.type !== 'line' && y >= 0) {
			for (const s of config.series.slice(0, idx)) {
				const v = num(s.name)
				if (s.type === own.type && s.stackName === own.stackName && v !== undefined && v > 0) y += v
			}
		}
		points.push({ n: i + 1, series: own.name, x: a.x, y })
	})
	return points
}

const TIME_LABEL = /^(\d{4}([-/ ]\d{1,2})?|q[1-4]\b|w\d+|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b)/i

/**
 * An Ask answer whose categories are names (customer, item) reads better as horizontal bars
 * (IBCS CH 2.1): long labels or many bars. Time-like labels stay vertical columns, as do the few,
 * short names the column layout fits.
 */
export function prefersHorizontal(labels: unknown[]): boolean {
	const text = labels.map((l) => String(l ?? '').trim())
	if (!text.length || text.every((l) => TIME_LABEL.test(l))) return false
	return text.length > 8 || text.some((l) => l.length > 12)
}

/**
 * The chart component a config maps to: the shared mark when every series draws
 * the same one; with a mix, `BarChart` if any series is a bar, else `LineChart`.
 * Every series also carries its own `type`, so the choice only sets the default.
 */
export function axisMark(series: SeriesConfig[]): ChartMark {
	const types = new Set(series.map((s) => s.type))
	if (types.size === 1) return series[0].type
	return types.has('bar') ? 'bar' : 'line'
}

/** frappe-ui 1.x `DonutChart` props for a legacy donut config. */
export function donutChartProps(
	config: DonutChartConfig,
	opts: { valueFormat?: ValueFormat; reduceMotion?: boolean } = {},
) {
	return defined({
		data: config.data,
		category: config.categoryColumn,
		value: config.valueColumn,
		title: config.title || undefined,
		subtitle: config.subtitle,
		maxSlices: config.maxSliceCount,
		showDataLabels: config.showInlineLabels,
		palette: config.colors,
		format: opts.valueFormat ? (v: number) => opts.valueFormat!(v, '') : undefined,
		echartOptions: opts.reduceMotion ? { ...config.echartOptions, ...NO_MOTION } : config.echartOptions,
	})
}

/**
 * frappe-ui 1.x axis-chart props for a legacy config.
 *
 * Throws for a combination the old builder also rejected (`swapXY` with a
 * non-bar series); the caller shows that as the chart's error state.
 */
export function axisChartProps(
	config: AxisChartConfig,
	opts: { valueFormat?: ValueFormat; reduceMotion?: boolean } = {},
) {
	const { series } = config
	if (config.swapXY && series.some((s) => s.type !== 'bar')) {
		throw new Error('swapXY is only supported when every series is a bar')
	}

	const onY2 = series.filter((s) => s.axis === 'y2')
	const onY = series.filter((s) => s.axis !== 'y2')
	const names = series.map((s) => s.name)

	const peakMarks = (s: SeriesConfig, color: string | undefined) => {
		if (!s.annotate?.length) return undefined
		const points: { i: number; v: number }[] = []
		config.data.forEach((row, i) => {
			const v = row[s.name]
			if (typeof v === 'number' && Number.isFinite(v)) points.push({ i, v })
		})
		if (points.length < 2) return undefined
		const pick = {
			peak: () => points.reduce((a, b) => (b.v > a.v ? b : a)),
			low: () => points.reduce((a, b) => (b.v < a.v ? b : a)),
			latest: () => points[points.length - 1],
		}
		const seen = new Set<number>()
		const data = s.annotate
			.map((kind) => pick[kind]())
			.filter((p) => !seen.has(p.i) && !!seen.add(p.i))
			.map((p) => ({ coord: [config.data[p.i][config.xAxis.key], p.v], value: p.v }))
		return {
			symbol: 'circle',
			symbolSize: 7,
			itemStyle: { color: color ?? themeColor('--app-accent') },
			label: {
				show: true,
				position: 'top',
				color: themeColor('--ink-gray-9'),
				fontWeight: 600,
				fontFamily: themeFont('--font-ui'),
				fontSize: 12,
				formatter: (p: { value: number }) => (opts.valueFormat ? opts.valueFormat(p.value, s.name) : String(p.value)),
			},
			data,
		}
	}

	const notePoints = annotationPoints(config)
	const noteMark = (p: AnnotationPoint) => ({
		coord: config.swapXY ? [p.y, p.x] : [p.x, p.y],
		value: p.n,
		symbol: 'circle',
		symbolSize: 16,
		symbolOffset: config.swapXY ? [14, 0] : [0, -14],
		itemStyle: { color: themeColor('--ink-gray-9') },
		label: {
			show: true,
			position: 'inside',
			formatter: String(p.n),
			color: themeColor('--app-card'),
			fontFamily: themeFont('--font-ui'),
			fontSize: 10,
			fontWeight: 600,
		},
	})

	// Overlapped columns (IBCS): the overlay is half the base's width and sits centred in front of it.
	// ECharts lays each unstacked series out as its own column; a bar gap of -75% pulls two columns of
	// width W and W/2 onto one centre. shortcut: pairs one overlay with the bar series right before it,
	// not an overlay among other side-by-side bars; upgrade if a page needs that.
	const overlayBase = new Set<number>()
	let lastBar = -1
	series.forEach((s, i) => {
		if (s.type !== 'bar') return
		if (!s.overlay) lastBar = i
		else if (lastBar >= 0) overlayBase.add(lastBar)
	})
	const overlayLayout = (s: SeriesConfig, i: number): EchartOptions => {
		if (s.type !== 'bar') return {}
		if (s.overlay) return { barWidth: '30%', barMaxWidth: 16, barGap: '-75%' }
		return overlayBase.has(i) ? { barWidth: '60%' } : {}
	}

	const direct = usesDirectLabels(config)
	const valueOf = (p: { value?: unknown }): number => {
		const v = Array.isArray(p.value) ? p.value[config.swapXY ? 0 : 1] : p.value
		return typeof v === 'number' ? v : Number.NaN
	}

	const seriesConfig = Object.fromEntries(
		series.map((s, i) => {
			const look = s.scenario ? scenarioLook(s.type, s.scenario) : undefined
			const color = look?.color ?? s.color ?? config.colors?.[i]
			const legacy: EchartOptions = {}
			if (!look && s.fillOpacity !== undefined) legacy.areaStyle = { opacity: s.fillOpacity }
			if (!look && s.lineType === 'dotted') legacy.lineStyle = { type: 'dotted' }
			const echartOptions: EchartOptions = { ...legacy, ...overlayLayout(s, i), ...look?.echartOptions, ...s.echartOptions }
			const peak = peakMarks(s, color)
			const mine = notePoints.filter((p) => p.series === s.name)
			if (peak || mine.length) {
				echartOptions.markPoint = { ...(peak ?? { symbol: 'circle' }), data: [...(peak?.data ?? []), ...mine.map(noteMark)] }
			}
			const bands = (config.annotations ?? []).filter((a) => a.x2 !== undefined && (a.series ?? series[0].name) === s.name)
			if (bands.length) {
				echartOptions.markArea = {
					silent: true,
					itemStyle: { color: alphaColor(themeColor('--ink-gray-9'), 0.07) },
					data: bands.map((a) => (config.swapXY ? [{ yAxis: a.x }, { yAxis: a.x2 }] : [{ xAxis: a.x }, { xAxis: a.x2 }])),
				}
			}
			if (s.type === 'bar' && s.variance) {
				const pos = themeColor('--app-pos-fill')
				const neg = themeColor('--app-neg-fill')
				const neutral = themeColor('--app-accent')
				const zero = themeColor('--app-muted-fill')
				const colorOf = (v: number) =>
					s.variance === 'neutral' || Number.isNaN(v) ? neutral : v === 0 ? zero : v > 0 === (s.variance === 'up-good') ? pos : neg
				echartOptions.itemStyle = { color: (p: { value?: unknown }) => colorOf(valueOf(p)) }
				echartOptions.label = {
					show: true,
					minMargin: 8, // frappe-ui already hides overlapping labels; this makes labels that merely touch count too
					formatter: (p: { value?: unknown }) => signedLabel(valueOf(p), s.name, opts.valueFormat),
				}
			}
			if (direct) {
				echartOptions.endLabel = {
					show: true,
					formatter: '{a}',
					distance: 6,
					color: color ?? themeColor('--ink-gray-9'),
					fontFamily: themeFont('--font-ui'),
					fontSize: 12,
				}
			}
			// Motion carries no meaning in a static financial chart (IBCS SI 1.3). Per series, so the
			// chart root stays untouched unless the user also asked for reduced motion.
			Object.assign(echartOptions, NO_MOTION)
			return [
				s.name,
				defined({
					type: s.type,
					color,
					showDataLabels: s.variance ? true : s.showDataLabels,
					showDataPoints: s.showDataPoints,
					dashed:
						s.lineType === 'dashed' || s.lineType === 'dotted' || s.scenario === 'PL' || s.scenario === 'FC' ? true : undefined,
					stackName: s.stackName,
					// frappe-ui prints a raw number in the tooltip; a money chart passes its own formatter.
					format: opts.valueFormat ? (v: number) => opts.valueFormat!(v, s.name) : undefined,
					echartOptions,
				}),
			]
		}),
	)

	// Bars and areas start at zero or below (CH 1.1): a positive `yMin` is dropped, and a `yMin` the
	// data runs under is dropped too, so negatives extend the axis instead of being clipped. With
	// data labels the scale is redundant and goes (SI 3.1).
	const valueAxis = (a: AxisChartConfig['yAxis'] | undefined, on: SeriesConfig[], tickSeries = '') => {
		const labelled = on.some((s) => s.showDataLabels || s.variance)
		if (!a && !labelled) return undefined
		let min = a?.yMin
		if (min !== undefined && on.some((s) => s.type !== 'line')) {
			const lowest = Math.min(...config.data.flatMap((row) => on.map((s) => row[s.name])).filter((v): v is number => typeof v === 'number'))
			if (min > 0 || lowest < min) min = undefined
		}
		const e = a?.echartOptions
		// frappe-ui's own ticks are `en-US` compact (2M); a money chart passes its format so INR reads 20L.
		const ticks = opts.valueFormat ? { ...(e?.axisLabel as object), formatter: (v: number) => opts.valueFormat!(v, tickSeries) } : undefined
		const echartOptions = labelled
			? {
					...e,
					splitLine: { ...(e?.splitLine as object), show: false },
					axisLabel: { ...(e?.axisLabel as object), show: false },
				}
			: ticks
				? { ...e, axisLabel: ticks }
				: e
		return defined({ title: a?.title, min, max: a?.yMax, echartOptions })
	}

	// frappe-ui reads a null as 0 in the tooltip; the old charts dropped a missing value instead
	// (a Loss series in a profit month), so hand it `undefined`, which it reads as a gap.
	const data = config.data.map((row) => {
		const next = { ...row }
		for (const name of names) if (next[name] === null) next[name] = undefined
		return next
	})

	let echartOptions = config.echartOptions
	// End labels hang past the last point; leave them room (the caller's own grid wins).
	if (direct) echartOptions = { grid: { right: Math.min(150, 8 * Math.max(...names.map((n) => n.length)) + 16) }, ...echartOptions }
	if (opts.reduceMotion) echartOptions = { ...echartOptions, ...NO_MOTION }

	return defined({
		data,
		x: config.xAxis.key,
		// `y` is required, so a config with every series on y2 still plots them on the primary axis.
		y: (onY.length ? onY : onY2).map((s) => s.name),
		y2: onY.length && onY2.length ? onY2.map((s) => s.name) : undefined,
		title: config.title || undefined,
		subtitle: config.subtitle,
		xAxis: defined({
			title: config.xAxis.title,
			type: config.xAxis.type,
			timeGrain: config.xAxis.timeGrain,
			echartOptions: config.xAxis.echartOptions,
		}),
		yAxis: valueAxis(config.yAxis, onY.length ? onY : onY2),
		y2Axis: valueAxis(config.y2Axis, onY.length ? onY2 : [], onY2[0]?.name),
		stacked: config.stacked,
		horizontal: config.swapXY,
		referenceLines: config.reference?.length
			? config.reference.map((r) => ({ axis: 'y' as const, value: r.value, label: r.label }))
			: undefined,
		seriesConfig,
		echartOptions,
	})
}
