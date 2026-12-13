<template>
	<div class="space-y-6">
		<StatStrip :items="stripItems" :currency="currency" />

		<!-- Aging Analysis -->
		<div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
			<SectionHeader variant="caption" title="Receivables outstanding by age" :hint="`${currency}; open sales invoices`" :level="2">
				<template #actions>
					<button
						type="button"
						class="rounded text-sm font-medium text-accent-strong underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
						@click="open90Plus"
					>View invoices overdue 90+ days</button>
				</template>
			</SectionHeader>
			<div v-if="data.aging_buckets?.length" class="mt-4 grid grid-cols-1 items-center gap-6 lg:grid-cols-2">
			<IntelligenceChart class="h-64" hide-legend :config="arAgingConfig" :value-format="(v) => formatCurrency(v, currency, { compact: true })" />
			<List :columns="['minmax(0,1fr)', 'minmax(0,1fr)', '5rem', '5rem']"
				class="list-row-px-3 w-full text-sm" aria-label="Accounts receivable by aging bucket">
				<ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
					<ListHeaderCell>Bucket</ListHeaderCell>
					<ListHeaderCell class="justify-end">Amount</ListHeaderCell>
					<ListHeaderCell class="justify-end">Invoices</ListHeaderCell>
					<ListHeaderCell class="justify-end">% of AR</ListHeaderCell>
				</ListHeader>
				<ListRows :items="agingRows.rows" row-key="bucket">
					<template #default="{ item: bucket, value }">
						<ListRow :value="value" class="min-h-10 py-1.5">
							<ListCell class="text-ink-gray-9">{{ bucket.bucket }}</ListCell>
							<ListCell class="justify-end tabular-nums text-ink-gray-9">{{ formatCurrency(bucket.amount, currency, { compact: true }) }}</ListCell>
							<ListCell class="justify-end tabular-nums text-ink-gray-7">{{ bucket.count }}</ListCell>
							<ListCell class="justify-end tabular-nums text-ink-gray-7">{{ bucket.share === null ? NO_VALUE : formatPercent(bucket.share) }}</ListCell>
						</ListRow>
					</template>
				</ListRows>
				<ListRow class="min-h-10 py-1.5 font-semibold text-ink-gray-9">
					<ListCell>Total</ListCell>
					<ListCell class="justify-end tabular-nums">{{ formatCurrency(agingRows.amount, currency, { compact: true }) }}</ListCell>
					<ListCell class="justify-end tabular-nums">{{ agingRows.count }}</ListCell>
					<ListCell class="justify-end tabular-nums">{{ agingRows.amount > 0 ? formatPercent(100) : NO_VALUE }}</ListCell>
				</ListRow>
			</List>
			</div>
		</div>

		<!-- Collections -->
		<div v-if="data.collection_trend?.length" class="grid grid-cols-1 items-start gap-6" :class="{ 'lg:grid-cols-2': hasPy }">
		<div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
			<SectionHeader variant="caption" title="Collections by month" :hint="collectionsHint" :level="2" />
			<IntelligenceChart class="mt-4 h-72" :hide-legend="!hasPy" :config="collectionTrendConfig" :value-format="(v) => formatCurrency(v, currency, { compact: true })" />
			<table class="sr-only">
				<caption>Receipts applied to invoices per month</caption>
				<thead>
					<tr>
						<th scope="col">Month</th>
						<th scope="col">Collected</th>
						<th v-if="hasPy" scope="col">Same month a year earlier</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="row in collectionRows" :key="row.period">
						<th scope="row">{{ row.period }}</th>
						<td>{{ formatCurrency(row.AC, currency) }}</td>
						<td v-if="hasPy">{{ formatCurrency(row.PY, currency) }}</td>
					</tr>
				</tbody>
			</table>
		</div>
		<div v-if="hasPy" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
			<SectionHeader variant="caption" title="Change against the same month a year earlier" :hint="`${currency}; ΔPY, collections less the same month a year earlier`" :level="2" />
			<IntelligenceChart class="mt-4 h-72" hide-legend :config="collectionVarianceConfig" :value-format="(v) => formatCurrency(v, currency, { compact: true })" />
		</div>
		</div>

		<!-- Top Debtors -->
		<div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
			<SectionHeader variant="caption" title="Overdue customers" :hint="rankingHint(`${currency}; largest first`, overdueCustomers.length, DEBTOR_CAP, showAllDebtors)" :level="2" />
			<div class="mt-4 overflow-x-auto">
				<List :columns="['minmax(12rem,1fr)', '9rem', '6rem', '9rem']" class="list-row-px-3 w-full" style="min-width: 32rem" aria-label="Top overdue customers">
					<ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
						<ListHeaderCell>Customer</ListHeaderCell>
						<ListHeaderCell class="justify-end">Overdue</ListHeaderCell>
						<ListHeaderCell class="justify-end">Invoices</ListHeaderCell>
						<ListHeaderCell class="justify-end">Oldest overdue</ListHeaderCell>
					</ListHeader>
					<ListRows :items="visibleDebtors" row-key="customer">
						<template #default="{ item: customer, value }">
							<ListRow :value="value" class="min-h-10 py-1.5" @click="openCustomer(customer)">
								<ListCell class="font-medium text-ink-gray-9"><span class="truncate">{{ customer.customer_name || customer.customer }}</span></ListCell>
								<ListCell class="justify-end text-sm font-medium tabular-nums text-ink-gray-9">
									{{ formatCurrency(customer.total_outstanding, currency, { compact: true }) }}
								</ListCell>
								<ListCell class="justify-end text-sm tabular-nums text-ink-gray-7">{{ customer.invoice_count }}</ListCell>
								<ListCell class="justify-end">
									<!-- Oldest overdue: good <= 30, warn <= 60, higherIsBetter: false -->
									<Badge v-bind="severityBadge(scoreSeverity(customer.max_overdue_days, { good: 30, warn: 60, higherIsBetter: false }))"
										   :label="fmtDays(customer.max_overdue_days)" size="sm" />
								</ListCell>
							</ListRow>
						</template>
					</ListRows>
				</List>
			</div>
			<ShowAllRow v-model="showAllDebtors" :total="overdueCustomers.length" :limit="DEBTOR_CAP" />
		</div>

		<TabSource :sources="['Sales Invoice', 'Payment Entry', 'ERPNext General Ledger (receivable accounts)']" footnote="Aging buckets count days past due date. Collections are receipts applied to invoices; advances are excluded. PY is the same month a year earlier; ΔPY is actual less PY." />
	</div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Badge } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import IntelligenceChart from '../IntelligenceChart.vue'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import SectionHeader from '../SectionHeader.vue'
import { severityBadge, scoreSeverity } from '../../utils/status'
import TabSource from './TabSource.vue'
import ShowAllRow from '../ShowAllRow.vue'
import { capRows, rankingHint } from './ranking'
import type { useDrillDown } from '../../composables/useDrillDown'
import { get90PlusOverdue, glBalanceDiffers, hasPriorYear, withPriorYear } from './format'
import { formatMoney as formatCurrency, formatPercent, fmtDays, NO_VALUE } from '../../utils/format'
import type { OverdueCustomerRow, ReceivablesData } from './types'

const props = defineProps<{
	data: ReceivablesData
	currency: string
	finEndpoint: string
	drillDown: ReturnType<typeof useDrillDown>
}>()

const over90 = computed(() => get90PlusOverdue(props.data.aging_buckets))
const stripItems = computed<StatItem[]>(() => [
	{
		label: 'Total outstanding',
		amount: props.data.total_outstanding,
		sublabel: glBalanceDiffers(props.data.gl_balance, props.data.total_outstanding)
			? `Open invoices. GL balance ${formatCurrency(props.data.gl_balance, props.currency, { compact: true })}, ${formatCurrency(Math.abs((props.data.gl_balance ?? 0) - (props.data.total_outstanding ?? 0)), props.currency, { compact: true })} ${(props.data.gl_balance ?? 0) < (props.data.total_outstanding ?? 0) ? 'lower' : 'higher'}`
			: undefined,
	},
	{ label: 'Overdue 90+ days', amount: over90.value, tone: (over90.value ?? 0) > 0 ? 'neg' : undefined },
	{ label: 'Days sales outstanding', value: fmtDays(props.data.current_dso, 1) },
	{ label: 'Average overdue days', value: fmtDays(props.data.avg_overdue_days, 1), sublabel: props.data.avg_overdue_basis },
	{ label: 'Average invoice age', value: fmtDays(props.data.avg_open_receivable_age_days, 1) },
	{ label: 'Open invoices', value: props.data.invoice_count ?? null },
])

const DEBTOR_CAP = 5
const showAllDebtors = ref(false)
const overdueCustomers = computed(() => props.data.overdue_customers ?? [])
const visibleDebtors = computed(() => capRows(overdueCustomers.value, showAllDebtors.value, DEBTOR_CAP))

/** Aging buckets with each one's share of the bucket total, plus the totals. */
const agingRows = computed(() => {
	const buckets = props.data.aging_buckets ?? []
	const amount = buckets.reduce((s, b) => s + Number(b.amount), 0)
	const count = buckets.reduce((s, b) => s + Number(b.count), 0)
	return {
		amount,
		count,
		rows: buckets.map(b => ({ ...b, share: amount > 0 ? (Number(b.amount) / amount) * 100 : null })),
	}
})

const arAgingConfig = computed(() => ({
	title: '',
	data: (props.data.aging_buckets ?? []).map(b => ({
		bucket: b.bucket,
		Amount: b.amount,
	})),
	xAxis: { key: 'bucket', type: 'category' as const },
	yAxis: { title: props.currency, yMin: 0 },
	series: [{ name: 'Amount', type: 'bar' as const, scenario: 'AC' as const }],
}))

/** Receipts by month with the same month a year earlier (PY) beside them, and AC less PY below. */
const collectionRows = computed(() =>
	withPriorYear(props.data.collection_trend ?? [], props.data.collection_trend_prior_year, r => r.collected, r => r.collected),
)
const hasPy = computed(() => hasPriorYear(collectionRows.value))
const collectionsHint = computed(() =>
	`${props.currency}; receipts applied to invoices${hasPy.value ? '; PY prior year' : ''}`,
)

const collectionTrendConfig = computed(() => ({
	title: '',
	data: collectionRows.value.map(r => ({ period: r.period, AC: r.AC, PY: r.PY })),
	xAxis: { key: 'period', type: 'category' as const },
	yAxis: { title: props.currency, yMin: 0 },
	series: [
		...(hasPy.value ? [{ name: 'PY', type: 'bar' as const, scenario: 'PY' as const }] : []),
		{ name: 'AC', type: 'bar' as const, scenario: 'AC' as const },
	],
}))

const collectionVarianceConfig = computed(() => ({
	title: '',
	data: collectionRows.value.map(r => ({ period: r.period, 'ΔPY': r['ΔPY'] })),
	xAxis: { key: 'period', type: 'category' as const },
	yAxis: { title: props.currency },
	// More money collected than a year ago is the good direction.
	series: [{ name: 'ΔPY', type: 'bar' as const, variance: 'up-good' as const }],
}))

const open90Plus = () =>
	props.drillDown.open(props.finEndpoint, 'Overdue 90+ days AR', { metric: 'overdue_ar_90' })

const openCustomer = (c: OverdueCustomerRow) =>
	props.drillDown.open(props.finEndpoint, (c.customer_name || c.customer) + ' AR', {
		metric: 'top_customers_ar',
		customer: c.customer,
	})
</script>
