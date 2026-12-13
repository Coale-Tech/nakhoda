<!--
  The Finance overview, on the shared overview template: the server's verdict,
  five KPIs that each carry a comparison, the monthly net profit chart, at most
  three exceptions, then the aging and expense panels. One home per figure: the
  verdict names the state in words, the strip holds the numbers, and the
  exception list only carries what neither says.

  Keep this comment outside <template>: a comment before the root element makes
  the component multi-root, which silently drops inherited class and attrs.
-->
<template>
	<div class="flex min-w-0 flex-col gap-6" :class="{ 'opacity-60': refreshing }" :aria-busy="refreshing">
		<p v-if="error" role="alert" class="text-sm text-ink-gray-7">{{ error }}</p>

		<OverviewTemplate
			:brief="brief"
			:as-of="asOf"
			:kpis="kpis"
			:currency="currency"
			:chart-title="chartTitle"
			:chart-hint="heroHint"
			:exceptions="attentionItems"
			exceptions-title="Needs attention"
			:sources="['ERPNext General Ledger', 'Sales Invoice', 'Purchase Invoice']"
			footnote="Change is against the preceding period of equal length (receivables, payables and liquid cash: against 30 days earlier). Aging counts days past due date."
			:retrieved="retrievedLabel"
		>
			<template #chart>
				<div v-if="trend.length" class="grid min-w-0 grid-cols-1 gap-6" :class="{ 'xl:grid-cols-2': hasPy }">
					<IntelligenceChart
						class="h-80 min-w-0"
						:hide-legend="!hasPy"
						label="Monthly net profit"
						:config="profitChartConfig"
						:value-format="(v) => fmtMoney(v, currency, { compact: true })"
					/>
					<div v-if="hasPy" class="flex min-w-0 flex-col gap-2">
						<p class="subhead">Net profit against the same month a year earlier, {{ currency }}</p>
						<IntelligenceChart
							class="h-72 min-w-0"
							hide-legend
							label="Net profit change against the same month a year earlier"
							:config="profitVarianceConfig"
							:value-format="(v) => fmtMoney(v, currency, { compact: true })"
						/>
					</div>
				</div>
				<p v-else class="flex h-56 items-center justify-center text-sm text-ink-gray-7">
					No postings in the selected date window
				</p>

				<table v-if="trend.length" class="sr-only">
					<caption>Monthly net profit</caption>
					<thead>
						<tr><th scope="col">Month</th><th scope="col">Revenue</th><th scope="col">Net profit</th></tr>
					</thead>
					<tbody>
						<tr v-for="m in trend" :key="m.period">
							<th scope="row">{{ formatPeriod(m.period) }}</th>
							<td>{{ fmtMoney(m.revenue, currency) }}</td>
							<td>{{ fmtMoney(m.profit, currency) }}</td>
						</tr>
					</tbody>
				</table>
			</template>

			<template #panels>
				<section class="min-w-0 space-y-5 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
					<SectionHeader variant="caption" title="Receivables and payables outstanding by age" hint="Share of amount owed, %" :level="2" />
					<div v-for="block in agingBlocks" :key="block.title" class="space-y-2">
						<div class="flex items-baseline justify-between gap-3">
							<h3 class="text-sm font-medium text-ink-gray-9">{{ block.title }}</h3>
							<button
								type="button"
								class="rounded text-sm font-medium text-accent-strong underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
								@click="drillDown.open(finEndpoint, block.drillTitle, { metric: block.metric })"
							>View invoices<span class="sr-only"> for {{ block.title.toLowerCase() }}</span></button>
						</div>
						<div class="flex h-3 w-full overflow-hidden rounded-full bg-surface-gray-2" role="img" :aria-label="block.label">
							<div
								v-for="seg in block.segments"
								:key="seg.bucket"
								:class="seg.colorClass"
								:style="{ width: seg.pct + '%' }"
							></div>
						</div>
						<ul class="flex flex-wrap gap-x-4 gap-y-1">
							<li v-for="seg in block.segments" :key="seg.bucket" class="tnum flex items-center gap-1.5 text-sm text-ink-gray-7">
								<span class="inline-block size-2 shrink-0 rounded-full" :class="seg.colorClass" aria-hidden="true"></span>
								{{ seg.bucket }} {{ seg.pct }}%
							</li>
						</ul>
					</div>

					<div v-if="healthScoreItems.length" class="space-y-3 border-t border-outline-gray-1 pt-5">
						<SectionHeader variant="caption" title="Financial health" hint="Score out of 100" :level="2" />
						<div class="grid grid-cols-3 gap-3">
							<div v-for="score in healthScoreItems" :key="score.label">
								<p class="tnum text-xl font-semibold text-ink-gray-9">{{ fmtInt(score.value) }}</p>
								<p class="text-sm text-ink-gray-7">{{ score.label }}</p>
								<StatusDot class="mt-1 text-sm" :severity="score.severity" :label="score.status" />
							</div>
						</div>
					</div>
				</section>

				<section class="min-w-0 space-y-6 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
					<div class="space-y-3">
						<SectionHeader
							variant="caption"
							title="Expenses by category"
							:hint="period?.expenses != null ? `${currency}; total ${fmtMoney(period.expenses, currency, { compact: true })}` : currency"
							:level="2"
						/>
						<div v-if="expenseSplit.length" class="grid grid-cols-2 gap-3">
							<div v-for="s in expenseSplit" :key="s.label">
								<p class="text-sm text-ink-gray-7">{{ s.label }}</p>
								<p class="tnum text-sm font-semibold text-ink-gray-9">{{ fmtMoney(s.amount, currency, { compact: true }) }}</p>
								<p class="tnum text-sm text-ink-gray-7">{{ fmtPct(s.pct) }} of expenses</p>
							</div>
						</div>
						<ul v-if="topExpenses.length" class="space-y-2">
							<li
								v-for="row in topExpenses"
								:key="row.category"
								class="grid grid-cols-[minmax(5rem,9rem)_minmax(0,1fr)_4.5rem_3.5rem] items-center gap-3"
							>
								<span class="break-words text-sm text-ink-gray-7">{{ categoryName(row.category) }}</span>
								<div class="h-2 overflow-hidden rounded-full bg-surface-gray-2" aria-hidden="true">
									<div class="h-full rounded-full bg-accent" :style="{ width: row.pct + '%' }"></div>
								</div>
								<span class="tnum text-right text-sm font-medium text-ink-gray-9">{{ fmtMoney(row.amount, currency, { compact: true }) }}</span>
								<span class="tnum text-right text-sm text-ink-gray-7">{{ fmtPct(row.pct) }}</span>
							</li>
						</ul>
						<p v-else class="text-sm text-ink-gray-7">No expenses posted in the selected date window</p>
					</div>
				</section>
			</template>
		</OverviewTemplate>
	</div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { AttentionItem } from '../AttentionList.vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import OverviewTemplate from '../OverviewTemplate.vue'
import SectionHeader from '../SectionHeader.vue'
import type { StatItem } from '../StatStrip.vue'
import StatusDot from '../StatusDot.vue'
import type { Brief } from '../TabBrief.vue'
import { themeColor } from '../../utils/chartTheme'
import { fmtDays, fmtInt, fmtMoney, fmtPct, formatCount, formatDate, formatPeriodRange } from '../../utils/format'
import { HEALTH_SCORE_THRESHOLDS, scoreSeverity } from '../../utils/status'
import { formatPeriod, hasPriorYear, withPriorYear } from './format'
import type { OverviewData, CashFlowData, ReceivablesData, PayablesData, AgingBucket } from './types'
import type { ExecutiveSummaryData } from '../strategic-finance/types'
import type { DrillDownState } from '../../composables/useDrillDown'

// Whole literal strings for the Tailwind scanner. Age runs green to red, as in Coale Insights.
function agingColor(bucket: string): string {
	switch (bucket) {
		case 'Current':    return 'bg-surface-green-2'
		case '1-30 Days':  return 'bg-surface-blue-2'
		case '31-60 Days': return 'bg-surface-amber-2'
		case '61-90 Days': return 'bg-surface-red-2'
		case '90+ Days':   return 'bg-surface-red-2'
		default:           return 'bg-surface-gray-2'
	}
}

function toAgingSegments(buckets: AgingBucket[]): Array<{ bucket: string; pct: number; colorClass: string }> {
	const total = buckets.reduce((s, b) => s + (b.amount ?? 0), 0)
	return buckets.map(b => ({
		bucket: b.bucket,
		pct: total > 0 ? Math.round((b.amount / total) * 100) : 0,
		colorClass: agingColor(b.bucket),
	}))
}

const props = defineProps<{
	data: OverviewData
	currency: string
	cashFlow: CashFlowData
	receivables: ReceivablesData
	payables: PayablesData
	executiveSummary?: ExecutiveSummaryData | null
	overdueAR90Bucket?: { amount: number; count: number } | null
	brief?: Brief | null
	asOf?: string
	finEndpoint: string
	drillDown: DrillDownState
	refreshing?: boolean
	error?: string
}>()

const plural = (n: number | null | undefined, noun: string) => `${fmtInt(n)} ${n === 1 ? noun : `${noun}s`}`
const categoryName = (c: string) => c.replace(/ - JKM$/, '')
const money = (v: number) => fmtMoney(v, props.currency, { compact: true })

/** Signed percentage change against a real prior figure; none when the prior is missing or zero. */
function pctChange(now: number | null | undefined, prior: number | null | undefined): number | undefined {
	if (now == null || prior == null || prior === 0) return undefined
	return ((now - prior) / Math.abs(prior)) * 100
}

/** "12 invoices, DSO 39 days"; each part only when it exists. */
function countAndDays(count: number | null | undefined, term: string, days: number | null | undefined): string | undefined {
	const parts = [count ? plural(count, 'invoice') : '', days != null ? `${term} ${fmtDays(days, 1)}` : '']
	return parts.filter(Boolean).join(', ') || undefined
}

const period = computed(() => props.data.period)
const periodLabel = computed(() => formatPeriodRange(period.value))

// ── KPI strip: every figure carries a real comparison, or the template drops it ──
const kpis = computed<StatItem[]>(() => {
	const p = period.value
	const prior = p?.prior
	const cf = props.cashFlow
	const rec = props.receivables
	const pay = props.payables
	return [
		{
			label: 'Net profit',
			amount: p?.profit,
			tone: (p?.profit ?? 0) < 0 ? 'neg' : undefined,
			delta: pctChange(p?.profit, prior?.profit),
			deltaLabel: 'vs prior period',
			sublabel: p?.net_margin != null ? `${fmtPct(p.net_margin)} net margin` : undefined,
		},
		{
			label: 'Revenue',
			amount: p?.revenue,
			delta: pctChange(p?.revenue, prior?.revenue),
			deltaLabel: 'vs prior period',
		},
		{
			label: 'Liquid cash',
			amount: cf.liquid_cash,
			tone: toneOf(cf.runway_severity),
			delta: pctChange(cf.liquid_cash, cf.prior?.liquid_cash),
			deltaLabel: cf.prior ? `vs ${cf.prior.days} days ago` : undefined,
			sublabel: cashSublabel.value,
		},
		{
			label: 'Receivables',
			amount: rec.total_outstanding,
			delta: pctChange(rec.total_outstanding, rec.prior?.total),
			deltaLabel: rec.prior ? `vs ${rec.prior.days} days ago` : undefined,
			higherIsBetter: false,
			sublabel: countAndDays(rec.invoice_count, 'DSO', rec.current_dso),
		},
		{
			label: 'Payables',
			amount: pay.total_outstanding,
			delta: pctChange(pay.total_outstanding, pay.prior?.total),
			deltaLabel: pay.prior ? `vs ${pay.prior.days} days ago` : undefined,
			higherIsBetter: false,
			sublabel: countAndDays(pay.invoice_count, 'DPO', pay.current_dpo),
		},
	]
})

const toneOf = (s: string | undefined): StatItem['tone'] =>
	s === 'critical' || s === 'high' ? 'neg' : s === 'medium' ? 'warn' : undefined

// Overdrawn cash has no meaningful runway, so say what the cash figure leaves out instead.
// The server sends `null` runway when cash is positive and nothing is consumed, and 999 as a "no net burn" flag.
const cashSublabel = computed((): string | undefined => {
	const cf = props.cashFlow
	if (cf.liquid_cash != null && cf.liquid_cash <= 0) {
		return cf.fd_balance && cf.fd_balance > 0 ? `${money(cf.fd_balance)} more in fixed deposits` : undefined
	}
	const m = cf.runway_months
	if (m === undefined) return undefined
	if (m === null || m >= 999) return 'Not burning cash'
	return `Runway ${formatCount(m, { decimals: 1 })} months`
})

// ── Trend (future-dated posts excluded) ─────────────────────────────────────
const now = new Date()
const currentPeriod = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
const trend = computed(() => (props.data.monthly_trend ?? []).filter(m => m.period <= currentPeriod))

const windowLabel = computed(() => {
	if (!trend.value.length) return ''
	const first = trend.value[0].period
	const last  = trend.value[trend.value.length - 1].period
	return first === last ? formatPeriod(first) : `${formatPeriod(first)}..${formatPeriod(last)}`
})
const chartTitle = 'Net profit by month'
const retrievedLabel = computed(() => (props.asOf ? formatDate(props.asOf) : undefined))

const lossMonths = computed(() =>
	trend.value.filter(m => (m.profit ?? 0) < 0).map(m => formatPeriod(m.period)),
)

// The chart labels its own peak, low and latest; the hint names unit, window and the months below zero.
const heroHint = computed(() =>
	[
		props.currency,
		windowLabel.value || periodLabel.value,
		lossMonths.value.length
			? `${lossMonths.value.length} ${lossMonths.value.length > 1 ? 'months' : 'month'} below zero: ${lossMonths.value.join(', ')}`
			: '',
		hasPy.value ? 'PY is the same month a year earlier' : '',
	].filter(Boolean).join('; '),
)

// ── Chart: actual (AC) net profit on a zero baseline, the same month a year earlier (PY) beside it;
// profit months are green and loss months red, as in Coale Insights. ΔPY is AC less PY in its own panel.
const profitRows = computed(() =>
	withPriorYear(trend.value, props.data.monthly_trend_prior_year, m => m.profit ?? 0, m => m.profit),
)
const hasPy = computed(() => hasPriorYear(profitRows.value))
const profitChartConfig = computed(() => ({
	title: '',
	data: profitRows.value.map(r => ({ period: r.period, 'Net profit': r.AC, 'Net profit PY': r.PY })),
	xAxis: { key: 'period', type: 'category' as const },
	yAxis: { title: '' as const },
	series: [
		...(hasPy.value ? [{ name: 'Net profit PY', type: 'bar' as const, scenario: 'PY' as const }] : []),
		{
			name: 'Net profit',
			type: 'bar' as const,
			color: themeColor('--app-pos-fill'), // the key swatch; the bars colour per sign below
			echartOptions: {
				itemStyle: { color: (p: { value: number }) => themeColor(p.value < 0 ? '--app-neg-fill' : '--app-pos-fill') },
			},
			annotate: ['peak', 'low', 'latest'] as ('peak' | 'low' | 'latest')[],
		},
	],
}))
const profitVarianceConfig = computed(() => ({
	title: '',
	data: profitRows.value.map(r => ({ period: r.period, 'ΔPY': r['ΔPY'] })),
	xAxis: { key: 'period', type: 'category' as const },
	yAxis: { title: '' as const },
	// More profit than a year earlier is the good direction.
	series: [{ name: 'ΔPY', type: 'bar' as const, variance: 'up-good' as const }],
}))

// ── Aging ────────────────────────────────────────────────────────────────────
const agingBlocks = computed(() =>
	([
		{ title: 'Receivables', buckets: props.receivables.aging_buckets, metric: 'outstanding_ar', drillTitle: 'Outstanding receivables' },
		{ title: 'Payables', buckets: props.payables.aging_buckets, metric: 'outstanding_ap', drillTitle: 'Outstanding payables' },
	]).map(({ title, buckets, metric, drillTitle }) => {
		const segments = toAgingSegments(buckets ?? [])
		return {
			title,
			metric,
			drillTitle,
			segments,
			label: `${title} aging: ${segments.map(s => `${s.bucket} ${s.pct}%`).join(', ') || 'no data'}`,
		}
	}),
)

// ── Expense breakdown ────────────────────────────────────────────────────────
const topExpenses = computed(() =>
	(period.value?.expense_breakdown ?? []).filter(e => (e.amount ?? 0) > 0),
)
const expenseSplit = computed(() => {
	const p = period.value
	const total = p?.expenses ?? 0
	if (!p || total <= 0) return []
	return [
		...(p.direct_expenses != null ? [{ label: 'Direct expenses', amount: p.direct_expenses }] : []),
		...(p.indirect_expenses != null ? [{ label: 'Indirect expenses', amount: p.indirect_expenses }] : []),
		...(p.other_expenses ? [{ label: 'Other expenses', amount: p.other_expenses }] : []),
	].map(r => ({ ...r, pct: Math.round((r.amount / total) * 1000) / 10 }))
})

// ── Financial health: neutral tiles, the rating is a dot and the server's word ──
const healthScoreItems = computed(() => {
	const hs = props.executiveSummary?.health_scores
	if (!hs) return []
	return [
		{ label: 'Liquidity',     value: hs.liquidity,     status: hs.liquidity_status },
		{ label: 'Profitability', value: hs.profitability, status: hs.profitability_status },
		{ label: 'Efficiency',    value: hs.efficiency,    status: hs.efficiency_status },
	].map(s => ({ ...s, severity: scoreSeverity(s.value, HEALTH_SCORE_THRESHOLDS) }))
})

// ── Needs attention: only what the verdict and the strip do not already say.
// Cash and runway (verdict, cash tile) and the revenue and profit trend (tile deltas) are left out.
const attentionItems = computed((): AttentionItem[] => {
	const items: AttentionItem[] = []
	const open = (title: string, metric: string) => () => props.drillDown.open(props.finEndpoint, title, { metric })

	const over90 = props.overdueAR90Bucket
	if (over90 && over90.amount > 0) {
		items.push({
			severity: 'high',
			text: `${money(over90.amount)} of receivables is over 90 days late`,
			consequence: `${plural(over90.count, 'invoice')}. Collect or provide for them.`,
			link: { label: 'View invoices', onClick: open('Receivables overdue 90+ days', 'overdue_ar_90') },
		})
	}

	const ar3160 = props.receivables.aging_buckets?.find(b => b.bucket === '31-60 Days')
	if (ar3160 != null && ar3160.amount > 0) {
		items.push({
			severity: 'medium',
			text: `${money(ar3160.amount)} of receivables is 31 to 60 days old`,
			consequence: `${plural(ar3160.count, 'invoice')}. Chase these before they age further.`,
			link: { label: 'View invoices', onClick: open('Outstanding receivables', 'outstanding_ar') },
		})
	}

	const gm = period.value?.gross_margin
	const topExp = topExpenses.value[0]
	if (gm != null && gm < 15) {
		items.push({
			severity: 'none',
			text: `Gross margin is ${fmtPct(gm)}`,
			consequence: [
				topExp ? `${categoryName(topExp.category)} is ${fmtPct(topExp.pct)} of operating expenses.` : '',
				'See the cost structure tab.',
			].filter(Boolean).join(' '),
		})
	}

	return items
})
</script>
