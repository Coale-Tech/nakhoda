<!--
  The Cash tab: what we hold, what it is doing, and what it earns.

  Ordered the way the question is actually asked. Position first (and what of
  it can be spent today), then the deposits that hold most of it, then the
  movement that explains the change, then where the money came from and went.

  The deposit section exists because the previous version of this tab reported
  a fixed deposit as a single row in an account list and folded it into "Total
  Cash", so the reader could see that ~103% of the company's cash sits in a
  deposit but nothing about it: no movement, no interest, no turnover, no bank
  reference. It also printed `account_type || 'Fixed Deposit'`, which labelled
  any account with a blank account_type a deposit.

  ERPNext stores no deposit instrument -- `Account.account_type` has no
  term-deposit option and the schema's only native mention of one is
  `Bank Guarantee.fixed_deposit_number`, a margin-money field. Maturity date,
  tenor and contracted rate therefore cannot be shown, and are not implied
  anywhere here. Everything rendered is a ledger fact from
  `_fixed_deposit_analysis`, including the bank's own deposit receipt number
  which the journal remarks carry.
-->
<template>
	<div class="space-y-6">
		<!-- Cash position -->
		<div>
			<SectionHeader
				variant="caption"
				title="Cash position"
				:hint="asOfLabel"
				:level="2"
			/>
			<StatStrip class="mt-3" :items="positionItems" :currency="currency" />
		</div>

		<!--
			Post-dated cheques are posted the day they are written, so the book
			balance above already carries money that has not moved. Stating both
			figures is the difference between "we are overdrawn" and "we are not,
			yet" -- which the balance column alone cannot say.
		-->
		<div v-if="postDated" class="flex items-start gap-3 rounded-lg border border-outline-gray-2 bg-surface-gray-1 p-4">
			<CalendarClock class="mt-0.5 h-5 w-5 shrink-0 text-ink-gray-6" aria-hidden="true" />
			<p class="text-sm text-ink-gray-7">
				<span class="font-medium text-ink-gray-9">{{ formatCurrency(Math.abs(postDated.net), currency) }}</span>
				of cash movement is posted with a future date
				({{ postDated.entries }} {{ postDated.entries === 1 ? 'entry' : 'entries' }},
				latest {{ formatDate(postDated.last_date) }}).
				Balance on the books today is
				<span class="font-medium text-ink-gray-9">{{ formatCurrency(balanceToday, currency) }}</span>.
			</p>
		</div>


		<!-- Movement and accounts -->
		<div class="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
			<div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
				<SectionHeader variant="caption" title="Cash inflow, outflow and closing balance by month"
					:hint="movementHint" :level="2" />
				<template v-if="flowsConfig">
					<IntelligenceChart class="mt-4 h-44" :config="flowsConfig" :value-format="(v) => compactMoney(v)" />
					<IntelligenceChart class="mt-3 h-44" :hide-legend="!hasPy" :config="balanceConfig" :value-format="(v) => compactMoney(v)" />
				</template>
				<div v-else class="flex h-48 items-center justify-center text-sm text-ink-gray-6">
					No cash movement data available
				</div>
				<table v-if="movement.length" class="sr-only">
					<caption>Monthly cash inflows, outflows and closing balance</caption>
					<thead>
						<tr>
							<th scope="col">Month</th>
							<th scope="col">In</th>
							<th scope="col">Out</th>
							<th scope="col">Closing</th>
						</tr>
					</thead>
					<tbody>
						<tr v-for="month in movement" :key="month.period">
							<th scope="row">{{ formatPeriod(month.period) }}</th>
							<td>{{ formatCurrency(month.inflow, currency) }}</td>
							<td>{{ formatCurrency(month.outflow, currency) }}</td>
							<td>{{ formatCurrency(month.closing, currency) }}</td>
						</tr>
					</tbody>
				</table>
			</div>

			<div class="space-y-6">
			<div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
				<SectionHeader variant="caption" title="Where it is held" hint="Ledger balance per account; share of total cash" :level="2" />
				<div class="mt-4 max-h-72 space-y-2 overflow-auto">
					<div v-for="acc in data.cash_accounts" :key="acc.account"
						 class="flex cursor-pointer items-center justify-between rounded bg-surface-gray-1 p-2 transition-colors hover:bg-surface-gray-2 motion-reduce:transition-none"
						 role="button"
						 tabindex="0"
						 @click="drillDown.open(finEndpoint, acc.account_name, { metric: 'cash_accounts', account: acc.account })"
						 @keydown.enter="drillDown.open(finEndpoint, acc.account_name, { metric: 'cash_accounts', account: acc.account })"
						 @keydown.space.prevent="drillDown.open(finEndpoint, acc.account_name, { metric: 'cash_accounts', account: acc.account })">
						<div class="min-w-0">
							<div class="truncate text-sm font-medium text-ink-gray-9">{{ acc.account_name }}</div>
							<div class="text-sm text-ink-gray-7">
								{{ accountSubline(acc) }}
							</div>
						</div>
						<div class="shrink-0 text-right">
							<span class="text-sm font-medium text-ink-gray-9">
								{{ formatCurrency(acc.balance, currency, { compact: true }) }}
							</span>
							<span v-if="acc.balance < 0" class="block text-sm text-ink-gray-7">overdrawn</span>
						</div>
					</div>
					<div v-if="!data.cash_accounts?.length" class="py-4 text-center text-sm text-ink-gray-6">
						No cash or bank accounts found
					</div>
				</div>
			</div>
			<div v-if="flowsConfig && hasPy" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
				<SectionHeader variant="caption" title="Net movement against the same month a year earlier"
					:hint="currency" :level="2" />
				<IntelligenceChart class="mt-4 h-32" hide-legend :config="netVarianceConfig" :value-format="(v) => compactMoney(v)" />
			</div>
			</div>
		</div>

		<!-- Fixed deposits -->
		<div v-if="fd">
			<div class="flex flex-wrap items-start justify-between gap-3">
				<SectionHeader
					variant="caption"
					title="Fixed deposits"
					:hint="fdSubtitle"
					:level="2"
				/>
			</div>

			<StatStrip class="mt-4" :items="fdItems" :currency="currency" />

			<!-- Every movement the bank posted, with its own receipt number. Exact figures: a mix of kINR and INR in one column cannot be compared. -->
			<div class="mt-5">
				<div class="flex items-baseline justify-between gap-3">
					<SectionHeader variant="caption" title="Latest movements" :level="3" />
					<button
						v-if="(fd.recent_activity?.length ?? 0) > MOVE_CAP"
						type="button"
						class="rounded text-sm font-medium text-accent-strong underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
						@click="showAllMoves = !showAllMoves"
					>{{ showAllMoves ? `Show latest ${MOVE_CAP}` : `Show all ${fd.recent_activity?.length}` }}</button>
				</div>
				<ScrollX class="mt-3" label="Latest fixed deposit movements">
					<List v-if="fd.recent_activity?.length" :columns="['6rem', 'minmax(9rem,1fr)', '6rem', '10rem']"
						class="list-row-px-3 w-full" style="min-width: 28rem" aria-label="Latest fixed deposit placements and releases">
						<ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
							<ListHeaderCell>Date</ListHeaderCell>
							<ListHeaderCell>Receipt</ListHeaderCell>
							<ListHeaderCell>Movement</ListHeaderCell>
							<ListHeaderCell class="justify-end">Amount</ListHeaderCell>
						</ListHeader>
						<ListRows :items="visibleMoves" :row-key="(row, i) => `${row.voucher_no}-${i}`">
							<template #default="{ item: row, value }">
								<ListRow :value="value" class="min-h-10 py-1.5">
									<ListCell class="text-sm text-ink-gray-7">{{ formatDate(row.posting_date) }}</ListCell>
									<ListCell class="min-w-0 text-sm font-medium text-ink-gray-9"><span class="truncate">{{ row.reference ?? row.voucher_no ?? NO_VALUE }}</span></ListCell>
									<ListCell class="text-sm text-ink-gray-7">{{ row.direction === 'placement' ? 'Placed' : 'Released' }}</ListCell>
									<ListCell class="justify-end text-sm font-medium tabular-nums text-ink-gray-9">
										{{ formatCurrency(row.amount, currency) }}
									</ListCell>
								</ListRow>
							</template>
						</ListRows>
					</List>
					<div v-else class="py-4 text-center text-sm text-ink-gray-6">No deposit movements recorded</div>
				</ScrollX>
			</div>

			<p class="mt-4 text-sm text-ink-gray-7">
				Maturity date, tenor and contracted rate are not stored by ERPNext for a deposit,
				so nothing above infers them. Figures are ledger movements on
				{{ fdAccountNames }}; receipt numbers are the bank's, taken from the journal remarks.
			</p>
		</div>

		<!--
			Both sides were already computed by the server and rendered nowhere,
			so "where did the money come from and go" was unanswerable on a tab
			that held the answer.
		-->
		<div v-if="sources.length || uses.length" class="grid grid-cols-1 gap-6 lg:grid-cols-2">
			<div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
				<SectionHeader variant="caption" title="Cash receipts by party type"
					:hint="`${currency}; last 3 months`" :level="2" />
				<WaterfallRows v-if="sources.length" class="mt-4" :rows="sources" :currency="currency"
					total="Total receipts" :scale-max="flowScaleMax" />
				<div v-else class="py-4 text-center text-sm text-ink-gray-6">No receipts in this window</div>
			</div>
			<div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
				<SectionHeader variant="caption" title="Cash payments by party type"
					:hint="`${currency}; last 3 months`" :level="2" />
				<WaterfallRows v-if="uses.length" class="mt-4" :rows="uses" :currency="currency"
					total="Total payments" :scale-max="flowScaleMax" />
				<div v-else class="py-4 text-center text-sm text-ink-gray-6">No payments in this window</div>
			</div>
		</div>

		<!-- Large Transactions -->
		<div v-if="data.large_transactions?.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
			<SectionHeader variant="caption" title="Large cash transactions" :hint="rankingHint(`${currency}; last 30 days, largest first`, data.large_transactions?.length ?? 0, TX_CAP, showAllTx)" :level="2" />
			<ScrollX class="mt-4" label="Large cash transactions">
				<List :columns="['6rem', 'minmax(10rem,1fr)', '7rem', '9rem']"
					class="list-row-px-3 w-full" style="min-width: 30rem" aria-label="Large cash transactions in the last 30 days">
					<ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
						<ListHeaderCell>Date</ListHeaderCell>
						<ListHeaderCell>Party</ListHeaderCell>
						<ListHeaderCell>Type</ListHeaderCell>
						<ListHeaderCell class="justify-end">Amount</ListHeaderCell>
					</ListHeader>
					<ListRows :items="visibleTx" row-key="name">
						<template #default="{ item: tx, value }">
							<ListRow :value="value" class="min-h-10 py-1.5">
								<ListCell class="text-sm text-ink-gray-7">{{ formatDate(tx.posting_date) }}</ListCell>
								<ListCell class="font-medium text-ink-gray-9"><span class="truncate">{{ tx.party_name || tx.party }}</span></ListCell>
								<ListCell>
									<span class="text-sm text-ink-gray-7">{{ tx.payment_type }}</span>
								</ListCell>
								<ListCell class="justify-end text-sm font-medium tabular-nums text-ink-gray-9">
									{{ formatCurrency(tx.paid_amount, currency, { compact: true }) }}
								</ListCell>
							</ListRow>
						</template>
					</ListRows>
				</List>
			</ScrollX>
			<ShowAllRow v-model="showAllTx" :total="data.large_transactions?.length ?? 0" :limit="TX_CAP" />
		</div>
		<p v-else class="text-sm text-ink-gray-7">No large cash transactions in the last 30 days.</p>

		<TabSource
			:sources="['ERPNext General Ledger (cash, bank and deposit accounts)', 'Payment Entry']"
			footnote="Closing balance is the running ledger balance at month end; negative balances are plotted below zero. PY is the same month a year earlier; ΔPY is actual less PY."
			:retrieved="data.as_of"
		/>
	</div>
</template>

<script setup lang="ts">
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { CalendarClock } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import ScrollX from './ScrollX.vue'
import TabSource from './TabSource.vue'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import SectionHeader from '../SectionHeader.vue'
import WaterfallRows from '../WaterfallRows.vue'
import type { useDrillDown } from '../../composables/useDrillDown'
import { themeColor } from '../../utils/chartTheme'
import {
	NO_VALUE,
	formatCount,
	formatDate,
	formatFiscalYear,
	formatMoney as formatCurrency,
	formatPercent,
} from '../../utils/format'
import type { Severity } from '../../utils/status'
import { formatPeriod, hasPriorYear, withPriorYear } from './format'
import ShowAllRow from '../ShowAllRow.vue'
import { capRows, rankingHint } from './ranking'
import type { CashFlowData } from './types'

const props = defineProps<{
	data: CashFlowData
	currency: string
	finEndpoint: string
	drillDown: ReturnType<typeof useDrillDown>
}>()

const fd = computed(() => props.data.fixed_deposits ?? null)
const postDated = computed(() => props.data.post_dated ?? null)
const movement = computed(() => props.data.monthly_cash_movement ?? [])

const MOVE_CAP = 5
const showAllMoves = ref(false)
const visibleMoves = computed(() => (fd.value?.recent_activity ?? []).slice(0, showAllMoves.value ? undefined : MOVE_CAP))

const TX_CAP = 5
const showAllTx = ref(false)
const visibleTx = computed(() => capRows(props.data.large_transactions ?? [], showAllTx.value, TX_CAP))

const toneOf = (s: Severity | string | undefined): StatItem['tone'] =>
	s === 'critical' || s === 'high' ? 'neg' : s === 'medium' ? 'warn' : undefined

/** Five figures that answer "what do we hold and for how long": the rest lives in the sections below. */
const positionItems = computed<StatItem[]>(() => {
	const d = props.data
	const overdrawn = d.bank_balance != null && d.bank_balance < 0
	return [
		{ label: 'Total cash', amount: d.total_cash, sublabel: accountCountLabel.value },
		{ label: 'Liquid cash', amount: d.liquid_cash, tone: toneOf(d.runway_severity ?? freeCashSeverity.value), sublabel: 'Bank and cash, fixed deposits excluded' },
		{ label: 'In fixed deposits', amount: d.fd_balance, sublabel: fdShareLabel.value },
		{ label: 'Bank', amount: d.bank_balance, tone: overdrawn ? 'neg' : undefined, sublabel: overdrawn ? 'Overdrawn on the books' : 'Current accounts' },
		{
			label: 'Cash runway, months',
			value: runwayLabel.value,
			tone: toneOf((d.runway_severity as Severity | undefined) ?? runwaySeverity(d.runway_months)),
			sublabel: burnLabel.value,
		},
	]
})

const fdItems = computed<StatItem[]>(() => {
	const f = fd.value
	if (!f) return []
	const months = f.window_months ?? 12
	return [
		{ label: `Placed, last ${months} months`, amount: f.placed, sublabel: placementLabel.value },
		{ label: `Released, last ${months} months`, amount: f.released, sublabel: releaseLabel.value },
		{
			label: 'Interest booked',
			amount: f.interest_booked_fy,
			sublabel: [f.fiscal_year ? `${formatFiscalYear(f.fiscal_year)} to date` : null, f.interest_accrued != null ? `${formatCurrency(f.interest_accrued, props.currency, { compact: true })} accrued, unrealised` : null].filter(Boolean).join(' · ') || undefined,
		},
		// A term deposit yielding under 3% usually means interest is posted elsewhere.
		{ label: 'Implied yield', percent: f.yield_pct ?? null, tone: toneOf(yieldSeverity.value), sublabel: yieldNote.value },
	]
})

/** Class and share on one line; the class is dropped when the account name already says it. */
const accountSubline = (acc: { account_name?: string; account_class?: string; account_type?: string; share_pct?: number | null }) => {
	const kind = acc.account_class || acc.account_type || 'Unclassified'
	return [
		(acc.account_name ?? '').toLowerCase().includes(kind.trim().toLowerCase()) ? null : kind,
		acc.share_pct != null ? `${formatPercent(acc.share_pct)} of cash` : null,
	].filter(Boolean).join(' · ')
}

const asOfLabel = computed(() =>
	props.data.as_of ? `${props.currency}; as of ${formatDate(props.data.as_of)}` : props.currency,
)

const accountCountLabel = computed(() => {
	const n = props.data.cash_accounts?.length ?? 0
	return n ? `${formatCount(n)} ${n === 1 ? 'account' : 'accounts'}` : undefined
})

const fdShareLabel = computed(() => {
	const pct = fd.value?.pct_of_cash
	if (pct == null) return undefined
	// Over 100% means the other accounts are net negative (overdrawn), not a data error.
	return pct > 100 ? `${formatPercent(pct)} of total cash: bank is overdrawn` : `${formatPercent(pct)} of total cash`
})

/**
 * The book balance includes future-dated entries, so today's balance is the
 * total with that movement taken back out.
 */
const balanceToday = computed(
	() => (props.data.total_cash ?? 0) - (postDated.value?.net ?? 0),
)

/** Nothing spendable left is a red flag, not a neutral figure. */
const freeCashSeverity = computed<Severity>(() => {
	const free = props.data.liquid_cash
	if (free == null) return 'none'
	if (free < 0) return 'critical'
	return free < (props.data.avg_monthly_outflow ?? 0) ? 'medium' : 'low'
})

/** The figure is the number of months, like every other tile; the unit sits in the label. The server
 * sends `null` when the company is not burning cash and 999 as the same flag. */
const runwayLabel = computed(() => {
	const months = props.data.runway_months
	if (months === null) return 'Not burning cash'
	if (months === undefined || !Number.isFinite(months)) return undefined
	return months >= 999 ? 'No net burn' : formatCount(months, { decimals: 1 })
})

function runwaySeverity(months: number | null | undefined): Severity {
	if (months === null) return 'low'
	if (months === undefined) return 'none'
	if (months < 3) return 'critical'
	return months < 6 ? 'medium' : 'low'
}

/** Average monthly net cash movement over the last 6 complete months, from the
 * same figure the runway is computed from (the server's `net_burn_rate`). */
const burnLabel = computed(() => {
	const burn = props.data.net_burn_rate
	if (burn == null) return undefined
	return `${formatCurrency(Math.abs(burn), props.currency)}/mo ${burn <= 0 ? 'building' : 'drawing down'}`
})

const fdSubtitle = computed(() => {
	const swept = fd.value?.swept_with?.[0]
	if (!swept) return 'Ledger movements on deposit accounts'
	// The account a deposit is placed from and released to. On a sweep
	// facility that is the operating current account, which is what makes the
	// principal callable rather than locked away.
	return `Placed from and released to ${swept.split(' - ').slice(0, 2).join(' - ')}`
})

const fdAccountNames = computed(
	() => fd.value?.accounts?.map(a => a.account_name).join(', ') || 'the deposit accounts',
)

const placementLabel = computed(() => {
	const f = fd.value
	if (!f?.placement_count) return undefined
	// Compact, because a tile's sublabel is one line at ~200px and the exact
	// figure is already the headline above it.
	const avg = f.avg_ticket
		? formatCurrency(f.avg_ticket, props.currency, { compact: true })
		: null
	return `${formatCount(f.placement_count)} lots${avg ? ` · avg ${avg}` : ''}`
})

const releaseLabel = computed(() => {
	const f = fd.value
	if (!f?.release_count) return undefined
	return `${formatCount(f.release_count)} releases`
})

/**
 * A term deposit does not pay under 3%. A yield that low is evidence that
 * interest is being posted elsewhere (or not at all), which is a finding for
 * the reader rather than a number to accept.
 */
const yieldSeverity = computed<Severity>(() => {
	const y = fd.value?.yield_pct
	if (y == null) return 'none'
	return y < 3 ? 'medium' : 'low'
})

const yieldNote = computed(() => {
	const y = fd.value?.yield_pct
	if (y == null) return 'no interest booked'
	return y < 3 ? 'check interest posting' : `interest booked · ${fd.value?.window_months ?? 12} mo`
})

/** The row with the smallest `pick`, or null when no row has a value. */
function lowest<T>(rows: T[], pick: (row: T) => number | null | undefined): T | null {
	let best: T | null = null
	for (const row of rows) {
		const v = pick(row)
		if (v != null && (best === null || v < (pick(best) as number))) best = row
	}
	return best
}

/** Month-end balance and net movement against the same month a year earlier (PY); a month without a PY figure is a gap. */
const priorYear = computed(() => props.data.monthly_cash_movement_prior_year)
const closingRows = computed(() => withPriorYear(movement.value, priorYear.value, r => r.closing, r => r.closing))
const netRows = computed(() => withPriorYear(movement.value, priorYear.value, r => r.net, r => r.net))
const hasPy = computed(() => hasPriorYear(netRows.value))

const movementHint = computed(
	() =>
		`${props.currency}; all ledger movement on cash, bank and deposit accounts; outflows are negative${hasPy.value ? '; AC actual, PY prior year' : ''}`,
)

const compactMoney = (v: number) => formatCurrency(v, props.currency, { compact: true })

/**
 * Three panels on one month axis, one unit each: the monthly flows (outflows below zero), the
 * month-end balance (a running total, so not on the flows' scale), and the net movement against PY.
 * The balance axis has no `yMin`: an overdrawn balance extends below zero instead of being clipped.
 */
const flowsConfig = computed(() => {
	const rows = movement.value
	if (!rows.length) return null
	const peak = lowest(rows, r => -r.outflow)
	return {
		title: '',
		data: rows.map(r => ({ period: formatPeriod(r.period), In: r.inflow, Out: -r.outflow })),
		xAxis: { key: 'period', type: 'category' as const },
		yAxis: { title: `Monthly flow, ${props.currency}` },
		stacked: true,
		series: [
			{ name: 'In', type: 'bar' as const, color: themeColor('--app-pos-fill'), stackName: 'in' },
			{ name: 'Out', type: 'bar' as const, color: themeColor('--app-neg-fill'), stackName: 'out' },
		],
		annotations: rows.length > 1 && peak && peak.outflow > 0
			? [{ x: formatPeriod(peak.period), series: 'Out', text: `Largest outflow, ${compactMoney(peak.outflow)}` }]
			: [],
	}
})

const balanceConfig = computed(() => {
	const rows = closingRows.value
	const low = lowest(rows, r => r.AC)
	return {
		title: '',
		data: rows.map(r => ({ period: r.period, AC: r.AC, PY: r.PY })),
		xAxis: { key: 'period', type: 'category' as const },
		yAxis: { title: `Month-end balance, ${props.currency}` },
		series: [
			{ name: 'AC', type: 'line' as const, scenario: 'AC' as const, showDataPoints: true },
			...(hasPy.value ? [{ name: 'PY', type: 'line' as const, scenario: 'PY' as const }] : []),
		],
		annotations: rows.length > 1 && low && low.AC !== null
			? [{ x: low.period, text: `Lowest month-end balance, ${compactMoney(low.AC)}${low.AC < 0 ? ', overdrawn' : ''}` }]
			: [],
	}
})

const netVarianceConfig = computed(() => ({
	title: '',
	data: netRows.value.map(r => ({ period: r.period, 'ΔPY': r['ΔPY'] })),
	xAxis: { key: 'period', type: 'category' as const },
	yAxis: { title: props.currency },
	// More net cash than a year earlier is the good direction.
	series: [{ name: 'ΔPY', type: 'bar' as const, variance: 'up-good' as const }],
}))

/**
 * Receipts and payments by party type as two bridges, each from zero to its total. Steps are
 * neutral (a payment is not "bad"): payments are negative so they run left of the zero line.
 */
const sources = computed(() =>
	(props.data.inflow_by_source ?? []).map(row => ({
		label: row.source,
		amount: row.amount,
		direction: 'neutral' as const,
	})),
)

const uses = computed(() =>
	(props.data.outflow_by_use ?? []).map(row => ({
		label: row.category,
		amount: -Math.abs(row.amount),
		direction: 'neutral' as const,
	})),
)

/**
 * One scale across both bridges below. They are a pair -- the same money, arriving and leaving --
 * in adjacent panels, and each normalises to its own extent by default. The larger of the two
 * totals sets the common length, so the receipts total and the payments total compare directly.
 */
const flowScaleMax = computed(() => {
	const total = (rows: { amount: number }[]) => Math.abs(rows.reduce((s, r) => s + (Number.isFinite(r.amount) ? r.amount : 0), 0))
	return Math.max(total(sources.value), total(uses.value))
})
</script>
