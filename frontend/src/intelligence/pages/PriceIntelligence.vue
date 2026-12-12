<!-- frontend/src2/dashboard/PriceIntelligence.vue -->
<!--
  Price Intelligence: where margin actually comes from, and where it leaks.

  The page uses the shared overview template: a verdict hero (items sold below
  stock cost), a strip of discount given, invoiced revenue and realised margin
  each against the prior window, one margin-by-item chart, at most three
  exception rows (floor breaches, open approvals, items with no valuation), then
  the evidence tables as panels, in the order a pricing conversation happens:

  1. Quotations under approved floor (only when there are any): actionable.
  2. Margin by item: realised price against stock valuation. A negative row is
     stock that left the building below what it cost to hold, the strongest
     signal on the page. Items with no stock valuation have no margin; they are
     counted in the exceptions, not listed as rows of dashes.
  3. Discount pressure: where list price is not holding, measured against the
     `price_list_rate` ERPNext stamped on the line.
  4. Pricing approval queue (only when requests are open).

  A section that is not tracked on this site says so in one exception row, as
  its own message and never as 0, because a missing measurement and a measured
  zero are different claims. A KPI with no prior figure to compare against is
  dropped by the template.

  Every number is server-computed (`nakhoda.api.intelligence.price.get_selling_price_intelligence`).

  No `useDrillDown`, deliberately: every count is computed from rows already
  rendered on the page, so a modal would repeat visible evidence.
-->
<template>
	<IntelligenceDashboardShell
		:title="dashboardTitle(route.name)"
		:unit="data?.company ?? undefined"
		:measure="`Invoiced revenue, margin (% of price) and discount in ${currency ?? 'company currency'}`"
		:period="periodLabel"
		:updated-at="updatedAt"
		subject="price intelligence"
		permission-hint="Ask for read access to Sales Invoice."
		:loading="loading"
		:refreshing="refreshing"
		:error="error"
		:is-permission-error="isPermissionError"
		:has-data="hasData"
		:warming="warming"
		:not-implemented="notImplemented"
		:not-implemented-message="notImplementedMessage"
		:kpi-count="3"
		@retry="retry"
	>
		<template #actions>
			<RefreshButton :loading="refreshing" @click="reload" />
		</template>

		<OverviewTemplate
			class="p-4 md:p-6"
			:brief="brief"
			:kpis="kpis"
			:currency="currency"
			chart-title="Margin by item"
			:chart-hint="`Margin, % of price, sorted worst first, top ${measuredRows.length} items by revenue, ${periodLabel}`"
			:exceptions="exceptions"
			:sources="SOURCES"
			:footnote="FOOTNOTE"
			:retrieved="updatedAt.slice(0, 10)"
		>
			<template v-if="measuredRows.length > 1" #chart>
				<IntelligenceChart class="h-72" :config="marginChartConfig" :value-format="(v) => fmtPct(v)" />
			</template>
			<template #panels>

			<section v-if="floorBreaches.length" id="price-floor-breaches" class="min-w-0 space-y-3 lg:col-span-2">
				<SectionHeader title="Quotations under approved floor" :level="2" />
				<div class="overflow-x-auto">
					<List
						class="min-w-[44rem]"
						:columns="['minmax(0,1fr)', 'minmax(0,1.5fr)', 'minmax(0,1fr)', '7rem', '7rem', '7rem']"
					>
						<ListHeader>
							<ListHeaderCell>Quotation</ListHeaderCell>
							<ListHeaderCell>Customer</ListHeaderCell>
							<ListHeaderCell>Item</ListHeaderCell>
							<ListHeaderCell class="justify-end">Rate</ListHeaderCell>
							<ListHeaderCell class="justify-end">Floor</ListHeaderCell>
							<ListHeaderCell class="justify-end">Shortfall</ListHeaderCell>
						</ListHeader>
						<ListRows
							:items="floorBreaches"
							:row-key="(row) => `${row.quotation}-${row.item_code}`"
							v-slot="{ item: row, value }"
						>
							<ListRow :value="value">
								<ListCell class="text-ink-gray-8">{{ row.quotation }}</ListCell>
								<ListCell class="text-ink-gray-7"><span class="line-clamp-2 break-words" :title="row.customer_name || undefined">{{ row.customer_name || NO_VALUE }}</span></ListCell>
								<ListCell class="text-ink-gray-7">{{ row.item_code }}</ListCell>
								<ListCell class="tnum justify-end text-ink-gray-7">{{ money(row.rate) }}</ListCell>
								<ListCell class="tnum justify-end text-ink-gray-7">{{ money(row.floor_price) }}</ListCell>
								<ListCell class="tnum justify-end text-neg">{{ money(row.shortfall) }}</ListCell>
							</ListRow>
						</ListRows>
					</List>
				</div>
			</section>

			<section v-if="priceIndexConfig" id="price-index" class="min-w-0 space-y-3 lg:col-span-2">
				<SectionHeader
					title="Average selling price by item, indexed"
					:hint="`Monthly average realised price per unit, first month = 100, top ${indexedItems} items by revenue, ${periodLabel}. Months cut by the window edges are left out. Price in ${currency ?? 'company currency'} before indexing`"
					:level="2"
				/>
				<IntelligenceChart class="h-72" :config="priceIndexConfig" :value-format="(v) => fmtInt(Math.round(v))" />
			</section>

			<section id="price-margin" class="min-w-0 space-y-3 lg:col-span-2">
				<SectionHeader title="Margin by item" :hint="`Margin in % of price, top ${marginRows.length} items by revenue, sorted worst first. Money in ${currency ?? ''}`" :level="2" />
				<p v-if="!marginRows.length" class="text-sm text-ink-gray-7">No invoiced sales in this window.</p>
				<p v-else-if="!measuredRows.length" class="text-sm text-ink-gray-7">
					No top item has a stock valuation, so no margin can be computed.
				</p>
				<div v-else class="overflow-x-auto">
					<List class="min-w-[44rem]" :columns="['minmax(0,1fr)', '6rem', '8rem', '5rem', '8rem', '8rem']">
						<ListHeader>
							<ListHeaderCell>Item</ListHeaderCell>
							<ListHeaderCell class="justify-end">Margin</ListHeaderCell>
							<ListHeaderCell class="justify-end">Revenue</ListHeaderCell>
							<ListHeaderCell class="justify-end">Qty</ListHeaderCell>
							<ListHeaderCell class="justify-end">Avg price</ListHeaderCell>
							<ListHeaderCell class="justify-end">Valuation</ListHeaderCell>
						</ListHeader>
						<ListRows :items="measuredRows" row-key="item_code" v-slot="{ item: row, value }">
							<ListRow :value="value">
								<ListCell class="text-ink-gray-8">
									<span class="min-w-0">
										<span class="line-clamp-2 break-words" :title="row.item_name || row.item_code">{{ row.item_name || row.item_code }}</span>
										<!-- Item code, not group: two items can share a name, never a code. -->
										<span class="block text-xs text-ink-gray-7">{{ row.item_code }}</span>
									</span>
								</ListCell>
								<ListCell
									class="tnum justify-end"
									:class="(row.margin_pct ?? 0) < 0 ? 'font-medium text-neg' : 'text-ink-gray-8'"
								>
									{{ percent(row.margin_pct) }}
								</ListCell>
								<ListCell class="tnum justify-end text-ink-gray-7">{{ money(row.revenue) }}</ListCell>
								<ListCell class="tnum justify-end text-ink-gray-7">{{ count(row.qty) }}</ListCell>
								<ListCell class="tnum justify-end text-ink-gray-7">{{ money(row.avg_rate) }}</ListCell>
								<ListCell class="tnum justify-end text-ink-gray-7">{{ money(row.valuation_rate) }}</ListCell>
							</ListRow>
						</ListRows>
					</List>
				</div>
			</section>

			<section v-if="discountRows.length" class="min-w-0 space-y-3 lg:col-span-2">
				<SectionHeader title="Discount by item" :hint="`${discountRows.length} largest items, discount against list price. Money in ${currency ?? ''}`" :level="2" />
				<div class="overflow-x-auto">
					<List class="min-w-[36rem]" :columns="['minmax(0,1fr)', '8rem', '5rem', '8rem', '8rem']">
						<ListHeader>
							<ListHeaderCell>Item</ListHeaderCell>
							<ListHeaderCell class="justify-end">Discount</ListHeaderCell>
							<ListHeaderCell class="justify-end">Lines</ListHeaderCell>
							<ListHeaderCell class="justify-end">List value</ListHeaderCell>
							<ListHeaderCell class="justify-end">Realised</ListHeaderCell>
						</ListHeader>
						<ListRows :items="discountRows" row-key="item_code" v-slot="{ item: row, value }">
							<ListRow :value="value">
								<ListCell class="text-ink-gray-8">
									<span class="min-w-0">
										<span class="line-clamp-2 break-words" :title="row.item_name || row.item_code">{{ row.item_name || row.item_code }}</span>
										<span class="block text-xs text-ink-gray-7">{{ row.item_code }}</span>
									</span>
								</ListCell>
								<ListCell class="tnum justify-end text-ink-gray-8">{{ money(row.discount_value) }}</ListCell>
								<ListCell class="tnum justify-end text-ink-gray-7">{{ count(row.line_count) }}</ListCell>
								<ListCell class="tnum justify-end text-ink-gray-7">{{ money(row.list_value) }}</ListCell>
								<ListCell class="tnum justify-end text-ink-gray-7">{{ money(row.revenue) }}</ListCell>
							</ListRow>
						</ListRows>
					</List>
				</div>
			</section>

			<section v-if="queueRows.length" id="price-approval-queue" class="min-w-0 space-y-3 lg:col-span-2">
				<SectionHeader title="Pricing approval queue" :level="2" />
				<div class="grid grid-cols-2 gap-4 sm:grid-cols-4">
					<KpiCard
						v-for="row in queueRows"
						:key="row.state || 'draft'"
						variant="tile"
						:label="row.state || 'Draft'"
						:value="row.count"
						:sublabel="money(row.value)"
					/>
				</div>
			</section>
			</template>
		</OverviewTemplate>
	</IntelligenceDashboardShell>
</template>

<script setup lang="ts">
defineOptions({ name: 'PriceIntelligence' })
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import RefreshButton from '../components/RefreshButton.vue'
import IntelligenceChart from '../components/IntelligenceChart.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import type { AttentionItem } from '../components/AttentionList.vue'
import type { StatItem } from '../components/StatStrip.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import KpiCard from '../components/KpiCard.vue'
import SectionHeader from '../components/SectionHeader.vue'
import type { Brief } from '../components/TabBrief.vue'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import { dashboardTitle } from '../helpers/dashboards'
import { fmtInt, fmtMoney, fmtPct, NO_VALUE } from '../utils/format'
import { themeColor } from '../utils/chartTheme'
import type { AxisChartConfig } from '../utils/chartConfig'
/** Per-item realised margin row. */
interface MarginRow {
	item_code: string
	item_name?: string | null
	item_group?: string | null
	revenue?: number
	qty?: number
	avg_rate?: number
	valuation_rate?: number | null
	margin_per_unit?: number | null
	margin_pct?: number | null
}

interface DiscountRow {
	item_code: string
	item_name?: string | null
	revenue?: number
	qty?: number
	list_value?: number
	line_count?: number
	discount_value?: number
}

interface BreachRow {
	quotation: string
	customer_name?: string | null
	item_code: string
	rate?: number
	floor_price?: number
	qty?: number
	shortfall?: number
}

interface QueueRow {
	state?: string | null
	count?: number
	value?: number
}

/** A section the backend may honestly refuse to compute. */
interface GuardedSection<T> {
	status: string
	message?: string | null
	rows: T[]
}

interface PriceData {
	company?: string | null
	currency?: string | null
	lookback_days?: number
	/** Lookback window as ISO dates. */
	period?: { start?: string | null; end?: string | null }
	margin_by_item?: MarginRow[]
	/** Monthly average selling rate of the largest items, oldest month first. */
	price_series?: { item_code: string; month: string; avg_rate: number }[]
	discount_pressure?: DiscountRow[]
	discount_total?: number
	floor_breaches?: GuardedSection<BreachRow>
	approval_queue?: GuardedSection<QueueRow>
	/** Headline figures with the same figures one window earlier; null where there is no basis. */
	summary?: {
		revenue?: number | null
		margin_pct?: number | null
		prior?: { revenue?: number | null; margin_pct?: number | null; discount_total?: number | null }
	}
}

const {
	data,
	loading,
	refreshing,
	error,
	isPermissionError,
	warming,
	notImplemented,
	notImplementedMessage,
	hasData,
	reload,
	retry,
} = useIntelligenceDashboard<PriceData>({
	url: 'nakhoda.api.intelligence.price.get_selling_price_intelligence',
	cache: 'price-intelligence',
})

// The price payload carries no timestamp, so the stamp is when this page last received data.
const updatedAt = ref('')
watch(data, (d) => { if (d) updatedAt.value = new Date().toISOString() }, { immediate: true })

const route = useRoute()
const currency = computed(() => data.value?.currency ?? null)
const lookbackDays = computed(() => data.value?.lookback_days ?? 365)
const marginRows = computed<MarginRow[]>(() => data.value?.margin_by_item ?? [])
const discountRows = computed<DiscountRow[]>(() => data.value?.discount_pressure ?? [])

const EMPTY_SECTION = { status: 'unavailable', message: null, rows: [] }
const floorSection = computed<GuardedSection<BreachRow>>(
	() => data.value?.floor_breaches ?? (EMPTY_SECTION as GuardedSection<BreachRow>),
)
const queueSection = computed<GuardedSection<QueueRow>>(
	() => data.value?.approval_queue ?? (EMPTY_SECTION as GuardedSection<QueueRow>),
)
const floorBreaches = computed(() => floorSection.value.rows ?? [])
const queueRows = computed(() => queueSection.value.rows ?? [])

/** Rows with a stock valuation, worst margin first. The rest have no margin to show. */
const measuredRows = computed(() =>
	marginRows.value
		.filter((row) => row.margin_pct != null)
		.sort((a, b) => (a.margin_pct as number) - (b.margin_pct as number)),
)
const belowValuation = computed(() =>
	marginRows.value.filter((row) => (row.margin_per_unit ?? 0) < 0),
)
const totalDiscount = computed(() => data.value?.discount_total ?? 0)

function plural(n: number, one: string, many: string): string {
	return `${fmtInt(n)} ${n === 1 ? one : many}`
}

/** Signed % change against the prior window; null when there is nothing to compare with. */
function change(current: number | null | undefined, prior: number | null | undefined): number | null {
	if (current == null || prior == null || prior === 0) return null
	return ((current - prior) / Math.abs(prior)) * 100
}

/** Change of a percentage in percentage points; null when there is nothing to compare with. */
function changePp(current: number | null | undefined, prior: number | null | undefined): number | null {
	if (current == null || prior == null) return null
	return current - prior
}

/* The verdict states the one headline; the strip carries the figures and the
 * exception rows carry only what neither does. A KPI the payload cannot compare
 * is dropped by the template rather than shown bare. */
const brief = computed<Brief>(() => {
	const n = marginRows.value.length
	const below = belowValuation.value.length
	return {
		severity: below ? 'high' : floorBreaches.value.length ? 'medium' : 'none',
		headline: n
			? below
				? `${fmtInt(below)} of the top ${fmtInt(n)} ${n === 1 ? 'item' : 'items'} sold below stock cost`
				: `No item sold below stock cost among the top ${fmtInt(n)}`
			: 'No item sales to compare against stock cost',
	}
})

const kpis = computed<StatItem[]>(() => {
	const s = data.value?.summary
	if (!s) return []
	// A 365-day lookback against the 365 days before it is a previous-year comparison.
	const basis = lookbackDays.value === 365 ? { deltaBasis: 'PY' as const } : { deltaLabel: `vs prior ${lookbackDays.value} days` }
	return [
		{
			label: 'Discount given',
			amount: totalDiscount.value,
			sublabel: 'Against list price',
			delta: change(totalDiscount.value, s.prior?.discount_total),
			...basis,
			higherIsBetter: false,
		},
		{ label: 'Invoiced revenue', amount: s.revenue, delta: change(s.revenue, s.prior?.revenue), ...basis },
		{
			label: 'Realised margin',
			percent: s.margin_pct,
			sublabel: `${plural(measuredRows.value.length, 'item', 'items')} with a stock valuation`,
			tone: (s.margin_pct ?? 0) < 0 ? 'neg' : undefined,
			// Percentage points, not the relative change of a percentage (20% to 22% is +2 pp, not +10%).
			delta: changePp(s.margin_pct, s.prior?.margin_pct),
			deltaUnit: 'pp',
			...basis,
		},
	]
})

function jump(id: string) {
	document.getElementById(id)?.scrollIntoView()
}

/* A section the server cannot compute says so in its own words, as a quiet row,
 * never as a zero. Sections with rows get one line and a jump to the table. */
const exceptions = computed<AttentionItem[]>(() => {
	const items: AttentionItem[] = []
	const floor = floorBreaches.value.length
	if (floorSection.value.status !== 'available') {
		items.push({ severity: 'none', text: 'Quotation floors are not tracked on this site', consequence: floorSection.value.message ?? undefined })
	} else if (floor) {
		items.push({
			severity: 'medium',
			text: `${plural(floor, 'open quotation is', 'open quotations are')} under the approved floor`,
			link: { label: 'See quotations', onClick: () => jump('price-floor-breaches') },
		})
	}
	const requests = queueRows.value.reduce((sum, r) => sum + (r.count ?? 0), 0)
	if (queueSection.value.status !== 'available') {
		items.push({ severity: 'none', text: 'Pricing approvals are not tracked on this site', consequence: queueSection.value.message ?? undefined })
	} else if (requests) {
		items.push({
			severity: 'medium',
			text: `${plural(requests, 'pricing request is', 'pricing requests are')} open`,
			link: { label: 'See queue', onClick: () => jump('price-approval-queue') },
		})
	}
	const unmeasured = marginRows.value.length - measuredRows.value.length
	if (unmeasured) {
		items.push({
			severity: 'none',
			text: `${plural(unmeasured, 'item has', 'items have')} no stock valuation`,
			consequence: 'No margin computed',
			link: { label: 'See margins', onClick: () => jump('price-margin') },
		})
	}
	return items
})

/** Margin per item, worst first, one neutral colour; red is reserved for items sold below stock cost. */
const marginChartConfig = computed<AxisChartConfig>(() => {
	const rows = measuredRows.value
	const hasLoss = rows.some((r) => (r.margin_pct as number) < 0)
	return {
		data: rows.map((r) => ({
			item: r.item_code,
			Margin: (r.margin_pct as number) >= 0 ? r.margin_pct : null,
			'Below stock cost': (r.margin_pct as number) < 0 ? r.margin_pct : null,
		})),
		title: '',
		// Items on the vertical category axis; the unit is the value-axis title.
		xAxis: { key: 'item', type: 'category' },
		yAxis: { title: 'Margin, % of price' },
		swapXY: true,
		stacked: true,
		series: [
			{ name: 'Margin', type: 'bar', scenario: 'AC', annotate: ['peak'] },
			...(hasLoss
				? [{ name: 'Below stock cost', type: 'bar' as const, color: themeColor('--app-neg-fill'), annotate: ['low' as const] }]
				: []),
		],
	}
})

/** Months that cover the whole window: the window start and the running month are partial. */
function wholeMonths(months: string[]): string[] {
	const start = data.value?.period?.start
	const first = start && start.slice(8, 10) !== '01' ? start.slice(0, 7) : null
	const running = (data.value?.period?.end ?? '').slice(0, 7)
	return months.filter((m) => m !== first && m !== running)
}

const INDEX_ITEMS = 6
const indexedItems = computed(() => priceIndexItems.value.length)
const priceIndexItems = computed<string[]>(() => {
	const present = new Set((data.value?.price_series ?? []).map((p) => p.item_code))
	return marginRows.value.map((r) => r.item_code).filter((c) => present.has(c)).slice(0, INDEX_ITEMS)
})

/** Each item's monthly average rate divided by its own first whole month (= 100): relative price moves on one scale. */
const priceIndexConfig = computed<AxisChartConfig | null>(() => {
	const points = data.value?.price_series ?? []
	const months = wholeMonths([...new Set(points.map((p) => p.month))].sort())
	if (months.length < 2) return null
	const names = new Map(marginRows.value.map((r) => [r.item_code, r.item_name || r.item_code]))
	const base = new Map<string, number>()
	const byKey = new Map<string, number>()
	for (const p of points) {
		if (!months.includes(p.month) || !(p.avg_rate > 0)) continue
		byKey.set(`${p.item_code}|${p.month}`, p.avg_rate)
		if (!base.has(p.item_code)) base.set(p.item_code, p.avg_rate) // points arrive sorted by month
	}
	// An item needs two months to show a move.
	const items = priceIndexItems.value.filter((code) => months.filter((m) => byKey.has(`${code}|${m}`)).length >= 2)
	if (!items.length) return null
	// Two items can share a name; the series name is the row key, so it must be unique.
	const label = (code: string) => {
		const name = names.get(code) ?? code
		return items.filter((c) => (names.get(c) ?? c) === name).length > 1 ? `${name} (${code})` : name
	}
	return {
		data: months.map((month) => ({
			month,
			...Object.fromEntries(
				items.map((code) => {
					const rate = byKey.get(`${code}|${month}`)
					return [label(code), rate == null ? null : Math.round((rate / (base.get(code) as number)) * 1000) / 10]
				}),
			),
		})),
		title: '',
		xAxis: { key: 'month', type: 'category' },
		yAxis: { title: 'Average selling price, index (first month = 100)' },
		reference: [{ value: 100, label: 'First month = 100' }],
		series: items.map((code) => ({ name: label(code), type: 'line' as const })),
	}
})

const periodLabel = computed(() => {
	const p = data.value?.period
	return p?.start && p?.end ? `${p.start}..${p.end} AC` : `last ${lookbackDays.value} days AC`
})
const SOURCES = ['ERPNext Sales Invoice (submitted, returns excluded)', 'ERPNext Bin (stock valuation rate)', 'ERPNext Quotation']
const FOOTNOTE =
	'Margin = (average realised price - stock valuation rate) / average realised price. Items without a stock valuation have no margin. Discount = list price value - realised value on invoice lines.'

function money(value: number | null | undefined): string {
	return fmtMoney(value, currency.value, { compact: true })
}
const count = fmtInt
const percent = fmtPct
</script>
