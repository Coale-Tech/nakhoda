<template>
	<div class="space-y-6">
		<StatStrip :items="stripItems" :currency="currency" />

		<!-- 7-day cash adequacy bridge + concentration: arithmetic on payload fields only -->
		<div class="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
			<div v-if="bridge" class="bg-surface-white rounded-lg p-6 border border-outline-gray-1">
				<SectionHeader variant="caption" title="Liquid cash and fixed deposits against bills due within 7 days" :hint="currency" :level="2" />
				<dl class="mt-4 space-y-3 text-sm">
					<div
						v-for="(row, i) in bridge.rows"
						:key="row.label"
						class="flex items-baseline justify-between gap-4"
						:class="{ 'border-t border-outline-gray-1 pt-3 font-semibold': i === bridge.rows.length - 1 }"
					>
						<dt class="text-ink-gray-7">{{ row.label }}</dt>
						<dd class="tnum text-right font-medium text-ink-gray-9">{{ row.text }}</dd>
					</div>
				</dl>
				<p class="mt-4 text-sm text-ink-gray-7">
					{{ bridge.note }}
				</p>
			</div>
			<div class="bg-surface-white rounded-lg p-6 border border-outline-gray-1">
				<SectionHeader variant="caption" title="Concentration" :level="2" />
				<dl class="mt-4 space-y-3 text-sm">
					<div v-for="f in concentration" :key="f.label" class="flex items-baseline justify-between gap-4">
						<dt class="text-ink-gray-7">{{ f.label }}</dt>
						<dd class="tnum text-right font-medium text-ink-gray-9">{{ f.value }}</dd>
					</div>
				</dl>
			</div>
		</div>

		<!-- Aging Analysis -->
		<div class="bg-surface-white rounded-lg p-6 border border-outline-gray-1">
			<SectionHeader variant="caption" title="Payables outstanding by age" :hint="`${currency}; open purchase invoices`" :level="2">
				<template #actions>
					<button
						type="button"
						class="text-sm font-medium text-accent-strong underline underline-offset-2"
						@click="open90Plus"
					>View bills overdue 90+ days</button>
				</template>
			</SectionHeader>
			<div v-if="data.aging_buckets?.length" class="mt-4 grid grid-cols-1 items-center gap-6 lg:grid-cols-2">
				<IntelligenceChart class="h-64" hide-legend :config="apAgingConfig" :value-format="(v) => formatCurrency(v, currency, { compact: true })" />
				<List :columns="['minmax(0,1fr)', 'minmax(0,1fr)', '5rem', '5rem']" class="list-row-px-3 w-full text-sm" aria-label="Accounts payable by aging bucket">
					<ListHeader>
						<ListHeaderCell>Bucket</ListHeaderCell>
						<ListHeaderCell class="justify-end">Amount</ListHeaderCell>
						<ListHeaderCell class="justify-end">Bills</ListHeaderCell>
						<ListHeaderCell class="justify-end">% of AP</ListHeaderCell>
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

		<!-- Due soon + schedule -->
		<div class="grid grid-cols-1 items-start gap-6" :class="{ 'lg:grid-cols-2': data.upcoming_payments?.length }">
			<div v-if="data.upcoming_payments?.length" class="bg-surface-white rounded-lg p-6 border border-outline-gray-1">
				<SectionHeader variant="caption" title="Bills falling due" :hint="`${currency}; soonest first`" :level="2" />
				<div class="mt-4 overflow-x-auto max-h-72 overflow-y-auto">
					<List :columns="['minmax(0,1fr)', '8rem', '8rem']" class="list-row-px-3 w-full" aria-label="Bills falling due soon">
						<ListHeader>
							<ListHeaderCell>Supplier</ListHeaderCell>
							<ListHeaderCell class="justify-end">Due</ListHeaderCell>
							<ListHeaderCell class="justify-end">Amount</ListHeaderCell>
						</ListHeader>
						<ListRows :items="data.upcoming_payments" row-key="name">
							<template #default="{ item: bill, value }">
								<ListRow :value="value" class="min-h-12 py-1.5">
									<ListCell class="font-medium text-ink-gray-9"><span class="truncate">{{ bill.supplier_name || bill.supplier }}</span></ListCell>
									<ListCell class="flex-col items-end justify-center text-sm tabular-nums text-ink-gray-7">
										{{ formatDate(bill.due_date) }}
										<span class="text-sm">{{ bill.days_until_due === 0 ? 'today' : `in ${fmtDays(bill.days_until_due)}` }}</span>
									</ListCell>
									<ListCell class="justify-end text-sm font-medium tabular-nums text-ink-gray-9">
										{{ formatCurrency(bill.outstanding_amount, currency, { compact: true }) }}
									</ListCell>
								</ListRow>
							</template>
						</ListRows>
					</List>
				</div>
			</div>

			<div class="bg-surface-white rounded-lg p-6 border border-outline-gray-1">
				<SectionHeader variant="caption" title="Payment schedule by period" :hint="currency" :level="2" />
				<div v-if="data.payment_schedule?.length" class="mt-4 overflow-x-auto">
					<List :columns="['minmax(0,1fr)', '5rem', '8rem']" class="list-row-px-3 w-full" aria-label="Payment schedule">
						<ListHeader>
							<ListHeaderCell>Period</ListHeaderCell>
							<ListHeaderCell class="justify-end">Bills</ListHeaderCell>
							<ListHeaderCell class="justify-end">Amount</ListHeaderCell>
						</ListHeader>
						<ListRows :items="data.payment_schedule" row-key="period">
							<template #default="{ item: row, value }">
								<ListRow :value="value" class="min-h-10 py-1.5">
									<ListCell class="font-medium text-ink-gray-9">{{ row.period }}</ListCell>
									<ListCell class="justify-end text-sm tabular-nums text-ink-gray-7">{{ row.count }}</ListCell>
									<ListCell class="justify-end text-sm font-medium tabular-nums text-ink-gray-9">
										{{ formatCurrency(row.amount, currency, { compact: true }) }}
									</ListCell>
								</ListRow>
							</template>
						</ListRows>
					</List>
				</div>
				<div v-else class="mt-4 py-4 text-center text-sm text-ink-gray-6">No open bills</div>
				<p v-if="!data.upcoming_payments?.length" class="mt-4 text-sm text-ink-gray-7">No bills falling due soon.</p>
			</div>
		</div>

		<!-- Top Creditors -->
		<div class="bg-surface-white rounded-lg p-6 border border-outline-gray-1">
			<SectionHeader variant="caption" title="Suppliers by outstanding amount" :hint="`${currency}; largest first`" :level="2">
				<template #actions>
					<button
						v-if="topSuppliers.length > SUPPLIER_CAP"
						type="button"
						class="text-sm font-medium text-accent-strong underline underline-offset-2"
						@click="showAllSuppliers = !showAllSuppliers"
					>{{ showAllSuppliers ? 'Show top 5' : `Show all ${topSuppliers.length}` }}</button>
				</template>
			</SectionHeader>
			<div class="mt-4 overflow-x-auto">
				<List :columns="['minmax(0,1fr)', '9rem', '6rem']" class="list-row-px-3 w-full" aria-label="Top outstanding suppliers">
					<ListHeader>
						<ListHeaderCell>Supplier</ListHeaderCell>
						<ListHeaderCell class="justify-end">Outstanding</ListHeaderCell>
						<ListHeaderCell class="justify-end">Invoices</ListHeaderCell>
					</ListHeader>
					<ListRows :items="visibleSuppliers" row-key="supplier">
						<template #default="{ item: supplier, value }">
							<ListRow :value="value" class="min-h-10 py-1.5" @click="openSupplier(supplier)">
								<ListCell class="font-medium text-ink-gray-9"><span class="truncate">{{ supplier.supplier_name || supplier.supplier }}</span></ListCell>
								<ListCell class="justify-end text-sm font-medium tabular-nums text-ink-gray-9">
									{{ formatCurrency(supplier.total_outstanding, currency, { compact: true }) }}
								</ListCell>
								<ListCell class="justify-end text-sm tabular-nums text-ink-gray-7">{{ supplier.invoice_count }}</ListCell>
							</ListRow>
						</template>
					</ListRows>
				</List>
			</div>
		</div>

		<TabSource :sources="['Purchase Invoice', 'ERPNext General Ledger (payable accounts, cash and deposit accounts)']" footnote="Aging buckets count days past due date." />
	</div>
</template>

<script setup lang="ts">
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { computed, ref } from 'vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import SectionHeader from '../SectionHeader.vue'
import TabSource from './TabSource.vue'
import type { useDrillDown } from '../../composables/useDrillDown'
import { formatDate, get90PlusOverdue, glBalanceDiffers } from './format'
import { formatMoney as formatCurrency, formatPercent, fmtDays, NO_VALUE } from '../../utils/format'
import type { CashFlowData, PayablesData, TopSupplierRow } from './types'

const props = defineProps<{
	data: PayablesData
	currency: string
	finEndpoint: string
	drillDown: ReturnType<typeof useDrillDown>
	cashFlow?: CashFlowData
}>()

const apAgingConfig = computed(() => ({
	title: '',
	data: (props.data.aging_buckets ?? []).map(b => ({
		bucket: b.bucket,
		Amount: b.amount,
	})),
	xAxis: { key: 'bucket', type: 'category' as const },
	yAxis: { title: props.currency, yMin: 0 },
	series: [{ name: 'Amount', type: 'bar' as const, scenario: 'AC' as const }],
}))

const agingRows = computed(() => {
	const rows = props.data.aging_buckets ?? []
	const amount = rows.reduce((s, b) => s + Number(b.amount), 0)
	const count = rows.reduce((s, b) => s + Number(b.count), 0)
	return { rows: rows.map(b => ({ ...b, share: amount > 0 ? (Number(b.amount) / amount) * 100 : null })), amount, count }
})

const over90 = computed(() => get90PlusOverdue(props.data.aging_buckets))
const stripItems = computed<StatItem[]>(() => [
	{
		label: 'Total outstanding',
		amount: props.data.total_outstanding,
		sublabel: glBalanceDiffers(props.data.gl_balance, props.data.total_outstanding)
			? `Open invoices. GL balance ${formatCurrency(props.data.gl_balance, props.currency, { compact: true })}, ${formatCurrency(Math.abs((props.data.gl_balance ?? 0) - (props.data.total_outstanding ?? 0)), props.currency, { compact: true })} ${(props.data.gl_balance ?? 0) < (props.data.total_outstanding ?? 0) ? 'lower' : 'higher'}`
			: undefined,
	},
	{ label: 'Overdue 90+ days', amount: over90.value, tone: over90.value > 0 ? 'neg' : undefined },
	{ label: 'Days payable outstanding', value: fmtDays(props.data.current_dpo, 1) },
	{ label: 'Average overdue days', value: fmtDays(props.data.avg_overdue_days, 1), sublabel: props.data.avg_overdue_basis },
	{ label: 'Average invoice age', value: fmtDays(props.data.avg_open_payable_age_days, 1) },
	{ label: 'Open invoices', value: props.data.invoice_count ?? null },
])

const SUPPLIER_CAP = 5
const showAllSuppliers = ref(false)
const topSuppliers = computed(() => props.data.top_suppliers ?? [])
const visibleSuppliers = computed(() => topSuppliers.value.slice(0, showAllSuppliers.value ? 10 : SUPPLIER_CAP))

const bridge = computed(() => {
	const cash = props.cashFlow
	if (cash?.liquid_cash == null || !Number.isFinite(Number(cash.liquid_cash))) return null
	const liquid = Number(cash.liquid_cash)
	const fd = Number(cash.fd_balance) || 0
	const due = (props.data.upcoming_payments ?? [])
		.filter(b => b.days_until_due <= 7)
		.reduce((s, b) => s + Number(b.outstanding_amount), 0)
	const net = liquid + fd - due
	const gap = due > 0 ? Math.max(due - liquid, 0) : 0
	const money = (n: number) => formatCurrency(n, props.currency)
	const row = (label: string, amount: number) => ({ label, amount, text: money(amount) })
	return {
		gap,
		rows: [
			row('Liquid cash', liquid),
			row('Fixed deposits', fd),
			row('Due within 7 days', -due),
			row('Net after 7-day payments', net),
		],
		note: due <= 0
			? `Nothing falls due within 7 days.${liquid < 0 ? ` Liquid cash is ${money(liquid)} (overdrawn).` : ''}`
			: gap > 0
				? `Payments due within 7 days exceed liquid cash by ${money(gap)}. After counting fixed deposits the net is ${money(net)}.`
				: `Liquid cash covers the ${money(due)} due within 7 days.`,
	}
})

const concentration = computed(() => {
	const d = props.data
	const total = Number(d.total_outstanding)
	const top = d.top_suppliers?.[0]
	const bucket = [...(d.aging_buckets ?? [])].sort((a, b) => Number(b.amount) - Number(a.amount))[0]
	const share = (n: number) => (total > 0 ? formatPercent(n / total * 100) : NO_VALUE)
	return [
		{
			label: top ? `Largest supplier: ${top.supplier_name || top.supplier}` : 'Largest supplier',
			value: top ? `${formatCurrency(top.total_outstanding, props.currency)} (${share(Number(top.total_outstanding))} of AP, ${top.invoice_count} invoices)` : NO_VALUE,
		},
		{
			label: bucket ? `Largest aging bucket: ${bucket.bucket}` : 'Largest aging bucket',
			value: bucket ? `${formatCurrency(bucket.amount, props.currency)} (${share(Number(bucket.amount))} of AP)` : NO_VALUE,
		},
	]
})

const open90Plus = () =>
	props.drillDown.open(props.finEndpoint, 'Overdue 90+ Days AP', { metric: 'overdue_ap_90' })

const openSupplier = (s: TopSupplierRow) =>
	props.drillDown.open(props.finEndpoint, (s.supplier_name || s.supplier) + ' AP', {
		metric: 'top_suppliers_ap',
		supplier: s.supplier,
	})
</script>
