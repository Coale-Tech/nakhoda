<template>
	<div class="space-y-6">
		<StatStrip v-if="data.exposure_summary?.length" :items="stripItems" :currency="currency" />

		<!-- No open foreign currency invoice: every tile and both tables would be empty, so one line says so. -->
		<div v-else class="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 text-sm text-ink-gray-7">
			<p>No open foreign currency invoice, so there is no exposure or at-risk invoice to show.</p>
			<button
				type="button"
				class="rounded font-medium text-accent-strong underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
				@click="drillDown.open(finEndpoint, 'Foreign currency accounts', { metric: 'forex_exposure' })"
			>View foreign currency accounts</button>
		</div>

		<!-- Exposure by Currency -->
		<div v-if="data.exposure_summary?.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
			<SectionHeader variant="caption" title="Forex exposure by currency" hint="Foreign currency per row; value in base currency" :level="2">
				<template #actions>
					<button
						type="button"
						class="rounded text-sm font-medium text-accent-strong underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
						@click="drillDown.open(finEndpoint, 'Foreign currency accounts', { metric: 'forex_exposure' })"
					>View foreign currency accounts</button>
				</template>
			</SectionHeader>
			<ScrollX class="mt-4" label="Forex exposure by currency">
				<List v-if="data.exposure_summary?.length"
					:columns="['6rem', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', '6rem', 'minmax(0,1fr)', '6rem']"
					class="list-row-px-3 w-full min-w-[52rem]" aria-label="Forex exposure by currency">
					<ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
						<ListHeaderCell>Currency</ListHeaderCell>
						<ListHeaderCell class="justify-end">Receivable</ListHeaderCell>
						<ListHeaderCell class="justify-end">Payable</ListHeaderCell>
						<ListHeaderCell class="justify-end">Net exposure</ListHeaderCell>
						<ListHeaderCell class="justify-end">Rate</ListHeaderCell>
						<ListHeaderCell class="justify-end">Value ({{ currency }})</ListHeaderCell>
						<ListHeaderCell class="justify-center">Position</ListHeaderCell>
					</ListHeader>
					<ListRows :items="data.exposure_summary" row-key="currency">
						<template #default="{ item: exp, value }">
							<ListRow :value="value" class="min-h-10 py-1.5">
								<ListCell class="font-medium text-ink-gray-9">{{ exp.currency }}</ListCell>
								<ListCell class="justify-end text-sm tabular-nums text-ink-gray-9">
									{{ formatCurrency(exp.receivable, exp.currency, { compact: true }) }}
								</ListCell>
								<ListCell class="justify-end text-sm tabular-nums text-ink-gray-9">
									{{ formatCurrency(exp.payable, exp.currency, { compact: true }) }}
								</ListCell>
								<ListCell class="justify-end text-sm font-medium tabular-nums text-ink-gray-9">
									{{ formatCurrency(exp.net_exposure, exp.currency, { compact: true }) }}
								</ListCell>
								<ListCell class="justify-end text-sm tabular-nums text-ink-gray-7">{{ rateText(exp) }}</ListCell>
								<ListCell class="justify-end text-sm font-bold tabular-nums text-ink-gray-9">
									{{ exp.net_exposure_base == null ? NO_VALUE : formatCurrency(exp.net_exposure_base, currency, { compact: true }) }}
								</ListCell>
								<ListCell class="justify-center">
									<span class="text-ink-gray-7">{{ exp.position }}</span>
								</ListCell>
							</ListRow>
						</template>
					</ListRows>
				</List>
			</ScrollX>
			<p v-if="!data.at_risk_invoices?.length" class="mt-3 text-sm text-ink-gray-7">No foreign currency invoice is at risk.</p>
		</div>

		<!-- At-Risk Invoices -->
		<div v-if="data.at_risk_invoices?.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
			<SectionHeader variant="caption" title="At-risk foreign currency invoices" :hint="rankingHint('Largest outstanding first', data.at_risk_invoices?.length ?? 0, INVOICE_CAP, showAllInvoices)" :level="2" />
			<ScrollX class="mt-4" label="At-risk foreign currency invoices">
				<List v-if="data.at_risk_invoices?.length"
					:columns="['4rem', '10rem', 'minmax(0,1fr)', '5rem', 'minmax(0,1fr)', '5rem', '6.5rem', '9rem']"
					class="list-row-px-3 w-full min-w-[60rem]" aria-label="At-risk foreign currency invoices">
					<ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
						<ListHeaderCell>Type</ListHeaderCell>
						<ListHeaderCell>Invoice</ListHeaderCell>
						<ListHeaderCell>Party</ListHeaderCell>
						<ListHeaderCell>Currency</ListHeaderCell>
						<ListHeaderCell class="justify-end">Outstanding</ListHeaderCell>
						<ListHeaderCell class="justify-end">Rate</ListHeaderCell>
						<ListHeaderCell>Due date</ListHeaderCell>
						<ListHeaderCell class="justify-center">Status</ListHeaderCell>
					</ListHeader>
					<ListRows :items="visibleInvoices" row-key="name">
						<template #default="{ item: invoice, value }">
							<ListRow :value="value" class="min-h-10 py-1.5"
								@click="openDocument(invoice.doctype, invoice.name)">
								<ListCell class="text-sm">
									<span class="text-ink-gray-7">{{ invoice.doctype === 'Sales Invoice' ? 'AR' : 'AP' }}</span>
								</ListCell>
								<ListCell class="font-medium text-ink-gray-9"><span class="truncate">{{ invoice.name }}</span></ListCell>
								<ListCell class="text-sm text-ink-gray-9"><span class="truncate">{{ invoice.party_name || invoice.party }}</span></ListCell>
								<ListCell class="text-sm font-medium text-ink-gray-7">{{ invoice.currency }}</ListCell>
								<ListCell class="justify-end text-sm font-medium tabular-nums text-ink-gray-9">
									{{ formatCurrency(invoice.outstanding_amount, invoice.currency, { compact: true }) }}
								</ListCell>
								<ListCell class="justify-end text-sm tabular-nums text-ink-gray-7">{{ invoice.conversion_rate }}</ListCell>
								<ListCell class="text-sm text-ink-gray-7">{{ formatDate(invoice.due_date) }}</ListCell>
								<ListCell class="justify-center">
									<Badge v-bind="severityBadge(invoice.days_to_due < 0 ? 'high' : 'medium')"
										   :label="invoice.days_to_due < 0 ? `${fmtDays(Math.abs(invoice.days_to_due))} overdue` : `due in ${fmtDays(invoice.days_to_due)}`"
										   size="sm" />
								</ListCell>
							</ListRow>
						</template>
					</ListRows>
				</List>
			</ScrollX>
			<ShowAllRow v-model="showAllInvoices" :total="data.at_risk_invoices?.length ?? 0" :limit="INVOICE_CAP" />
		</div>

		<!-- Realised forex gain / loss, from settled foreign currency entries -->
		<div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
			<SectionHeader variant="caption" title="Realised forex gain and loss by month" :hint="`${currency}; last 12 months`" :level="2" />
			<ScrollX class="mt-4" label="Realised forex gain and loss">
				<List v-if="data.realized_forex_trend?.length" :columns="['8rem', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)']"
					class="list-row-px-3 w-full" aria-label="Realised forex gain and loss, last 12 months">
					<ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
						<ListHeaderCell>Period</ListHeaderCell>
						<ListHeaderCell class="justify-end">Gain</ListHeaderCell>
						<ListHeaderCell class="justify-end">Loss</ListHeaderCell>
						<ListHeaderCell class="justify-end">Net</ListHeaderCell>
					</ListHeader>
					<ListRows :items="data.realized_forex_trend" row-key="period">
						<template #default="{ item: row, value }">
							<ListRow :value="value" class="min-h-10 py-1.5">
								<ListCell class="text-sm text-ink-gray-9">{{ formatPeriod(row.period) }}</ListCell>
								<ListCell class="justify-end text-sm tabular-nums text-ink-gray-9">{{ formatCurrency(row.forex_gain, currency) }}</ListCell>
								<ListCell class="justify-end text-sm tabular-nums text-ink-gray-9">{{ formatCurrency(row.forex_loss, currency) }}</ListCell>
								<ListCell class="justify-end text-sm font-bold tabular-nums text-ink-gray-9">
									{{ formatCurrency(row.forex_gain - row.forex_loss, currency) }}
								</ListCell>
							</ListRow>
						</template>
					</ListRows>
				</List>
				<div v-else class="text-center py-8 text-ink-gray-7">
					No realised forex entries in this period
				</div>
			</ScrollX>
		</div>

		<TabSource :sources="['Sales Invoice', 'Purchase Invoice', 'ERPNext General Ledger (exchange gain and loss accounts)']" footnote="Long is a net receivable, short a net payable. Exposure is open foreign currency invoices." />
	</div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Badge } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import SectionHeader from '../SectionHeader.vue'
import ScrollX from './ScrollX.vue'
import TabSource from './TabSource.vue'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import type { useDrillDown } from '../../composables/useDrillDown'
import { severityBadge } from '../../utils/status'
import { formatDate, formatPeriod } from './format'
import { formatMoney as formatCurrency, fmtDays, NO_VALUE } from '../../utils/format'
import type { ForexData } from './types'
import { rateText, unrealisedItem } from './forexFigures'
import ShowAllRow from '../ShowAllRow.vue'
import { capRows, rankingHint } from './ranking'

const props = defineProps<{
	data: ForexData
	currency: string
	finEndpoint: string
	drillDown: ReturnType<typeof useDrillDown>
}>()

const stripItems = computed<StatItem[]>(() => {
	const net = props.data.net_exposure_base
	return [
		{
			label: 'Net forex exposure',
			amount: net == null ? null : Math.abs(net),
			sublabel: net == null ? 'Not measured' : !net ? 'No open position' : net > 0 ? 'Long (net receivable)' : 'Short (net payable)',
			tone: net && net < 0 ? 'neg' : undefined,
		},
		{ label: 'Foreign receivables', amount: props.data.total_receivable_base ?? null, sublabel: `In base currency (${props.currency})` },
		{ label: 'Foreign payables', amount: props.data.total_payable_base ?? null, sublabel: `In base currency (${props.currency})` },
		unrealisedItem(props.data),
	]
})

const INVOICE_CAP = 5
const showAllInvoices = ref(false)
const visibleInvoices = computed(() => capRows(props.data.at_risk_invoices ?? [], showAllInvoices.value, INVOICE_CAP))

const openDocument = (doctype: string, name: string) => {
	window.open(`/app/${doctype.toLowerCase().replace(/ /g, '-')}/${name}`, '_blank')
}
</script>
