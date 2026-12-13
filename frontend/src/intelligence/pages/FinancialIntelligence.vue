<template>
	<div class="flex min-h-0 flex-1 flex-col">
		<!--
			One shell for the whole page. The actuals payload is the primary fetch,
			so the shell's error / warming / skeleton states all key off it. The
			planning payload is a secondary `createResource` whose failure (or
			warming) is surfaced inline within the planning tab itself, scoped per
			group, because the two engines fail independently and a planning outage
			must not blank the actuals tabs.
		-->
		<IntelligenceDashboardShell
			:title="dashboardTitle(route.name)"
			subtitle="Actuals and forward-looking planning"
			:unit="descriptorUnit"
			:measure="descriptorMeasure"
			:period="descriptorPeriod"
			:updated-at="lastUpdated ?? undefined"
			:loading="loading"
			:refreshing="refreshing"
			:error="error ?? undefined"
			:is-permission-error="isPermissionError"
			:warming="warming"
			:not-implemented="notImplemented"
			:not-implemented-message="notImplementedMessage"
			:has-data="hasData"
			subject="finance data"
			permission-hint="Ask an administrator for finance read access."
			:kpi-count="5"
			@retry="retry"
		>
			<template #actions>
				<!-- The planning engines run on fixed windows, so the filter is offered only where it applies. -->
				<IntelligenceDateFilter v-if="activeGroup === 'actuals'" v-model="dateFilter" :options="FINANCE_DATE_RANGES" />
				<RefreshButton :loading="refreshing" @click="refreshData" />
			</template>

			<div class="flex min-w-0 flex-col gap-6 p-4 md:p-6">
				<div class="flex min-w-0 flex-col gap-2">
					<!--
						Two levels, two visual weights: a filled segmented control for the
						group (recorded facts versus projection) and underlined tabs for the
						views inside it.
					-->
					<TabButtons v-model="activeGroup" :options="GROUP_BUTTONS" class="self-start" />
					<Tabs v-model="tabIndex" :tabs="tabDefs" />
					<p v-if="activeGroup === 'planning'" class="text-sm text-ink-gray-7">
						Planning uses fixed windows: the current fiscal year and the trailing 13 weeks. The date range does not apply.
					</p>
				</div>

				<!--
					One panel for the secondary feed the open tab reads (`feed`): the
					planning payload, or the period payload behind Working Capital,
					Ratios and Cost Structure. The actuals engine's failure is handled by
					the shell above, so an outage in either secondary feed must not blank
					the other tabs. Both are computed by background jobs, so a cold cache
					answers `warming`: say so instead of rendering a tab full of blanks
					that reads as "the company has no working capital".
				-->
				<div
					v-if="feed?.permission"
					role="alert"
					class="flex flex-col items-center justify-center gap-3 py-16 text-center"
				>
					<Lock class="h-8 w-8 text-ink-gray-5" aria-hidden="true" />
					<p class="font-medium text-ink-gray-8">Access restricted</p>
					<p class="max-w-md text-sm text-ink-gray-7">{{ feed.error }}</p>
				</div>
				<div
					v-else-if="feed?.error"
					role="alert"
					class="flex flex-col items-center justify-center gap-3 py-16 text-center"
				>
					<AlertTriangle class="h-8 w-8 text-warn-fill" aria-hidden="true" />
					<p class="font-medium text-ink-gray-8">{{ feed.errorTitle }}</p>
					<p class="max-w-md text-sm text-ink-gray-7">{{ feed.error }}</p>
					<Button variant="solid" @click="feed.retry()">Try again</Button>
				</div>
				<div
					v-else-if="feed?.busy"
					role="status"
					class="flex flex-col items-center justify-center gap-3 py-16 text-center"
				>
					<LoadingIndicator class="h-6 w-6 text-ink-gray-5" />
					<p class="font-medium text-ink-gray-8">{{ feed.busyTitle }}</p>
					<p class="max-w-md text-sm text-ink-gray-7">{{ feed.busyText }}</p>
				</div>

				<!--
					Tab bodies for either group. The shell has already gated the slot on
					`hasData` for the primary (actuals) payload; the inline panel above
					handles the secondary feeds. Both groups render the same way once
					those gates have passed.
				-->
				<div v-else class="flex min-w-0 flex-col gap-6">
					<template v-if="activeBrief">
						<InsightBanner :brief="activeBrief" :as-of="briefAsOf">
							<a
								v-if="activeTab === 'budget' && budgetData?.has_budget === false"
								href="/app/budget/new"
								target="_blank"
								rel="noopener"
								class="font-medium text-accent-strong underline underline-offset-2"
							>Create a Budget in ERPNext</a>
						</InsightBanner>
						<AttentionList v-if="attentionItems.length" title="Next actions" :level="2" :items="attentionItems" />
					</template>

					<OverviewTab
						v-if="activeTab === 'overview'"
						:data="overviewData"
						:currency="baseCurrency"
						:cash-flow="cashFlowData"
						:receivables="receivablesData"
						:payables="payablesData"
						:executive-summary="strategicTyped?.executive_summary ?? null"
						:overdue-a-r90-bucket="overdueAR90Bucket ?? null"
						:brief="tabBriefs.overview ?? null"
						:as-of="briefAsOf"
						:fin-endpoint="FIN_ENDPOINT"
						:drill-down="drillDown"
						:refreshing="refreshing"
						:error="error ?? undefined"
					/>
					<CashFlowTab v-else-if="activeTab === 'cashflow'" :data="cashFlowData" :currency="baseCurrency" :fin-endpoint="FIN_ENDPOINT" :drill-down="drillDown" />
					<ReceivablesTab v-else-if="activeTab === 'receivables'" :data="receivablesData" :currency="baseCurrency" :fin-endpoint="FIN_ENDPOINT" :drill-down="drillDown" />
					<PayablesTab v-else-if="activeTab === 'payables'" :data="payablesData" :cash-flow="cashFlowData" :currency="baseCurrency" :fin-endpoint="FIN_ENDPOINT" :drill-down="drillDown" />
					<WorkingCapitalTab v-else-if="activeTab === 'working'" :data="periodData?.working_capital" :fin-endpoint="FIN_ENDPOINT" :drill-down="drillDown" />
					<FinancialRatiosTab v-else-if="activeTab === 'ratios'" :data="periodData?.ratio_trends" :working-capital="periodData?.working_capital ?? null" :currency="baseCurrency" />
					<CostStructureTab
						v-else-if="activeTab === 'cost'"
						:data="periodData?.cost_structure ?? null"
						:forecast="strategicTyped?.expense_forecast ?? null"
						:currency="baseCurrency"
						:fin-endpoint="FIN_ENDPOINT"
						:drill-down="drillDown"
					/>
					<!-- Forex: honest empty state while every invoice is in base currency -->
					<ForexExposureTab v-else-if="activeTab === 'forex'" :data="forexData" :currency="baseCurrency" :fin-endpoint="FIN_ENDPOINT" :drill-down="drillDown" />
					<CashForecastingTab v-else-if="activeTab === 'cashforecast'" :data="strategicTyped?.cash_forecast ?? null" />
					<ThirteenWeekCashFlowTab v-else-if="activeTab === 'cashflow13'" :data="strategicTyped?.thirteen_week_forecast ?? null" />
					<CapitalPlanningTab v-else-if="activeTab === 'capital'" :data="strategicTyped?.capital_planning" />
					<ScenarioAnalysisTab v-else-if="activeTab === 'scenarios'" :data="strategicTyped?.scenario_analysis" />
					<PeriodComparisonTab v-else-if="activeTab === 'comparison'" :data="strategicTyped?.period_comparison" />
					<BudgetVarianceTab
						v-else-if="activeTab === 'budget'"
						:data="budgetData ?? undefined"
						:loading="budgetLoading"
						:error="budgetError ?? undefined"
						:is-permission-error="budgetPermissionError"
						:has-data="budgetHasData"
						@refresh="reloadBudget"
					/>

					<!-- Planning: Break-Even Overview (own lazy feed) -->
					<template v-else-if="activeTab === 'beOverview'">
						<div v-if="beLoading" class="flex items-center justify-center py-12">
							<LoadingIndicator class="h-8 w-8" />
						</div>
						<div v-else-if="bePermissionError" class="flex flex-col items-center justify-center gap-3 py-12 text-center">
							<Lock class="h-8 w-8 text-ink-gray-5" aria-hidden="true" />
							<p class="font-medium text-ink-gray-8">Access restricted</p>
							<p class="text-sm text-ink-gray-7">{{ beError }}</p>
						</div>
						<p v-else-if="beError" class="py-12 text-center text-ink-gray-7">{{ beError }}</p>
						<BreakEvenOverviewTab v-else-if="beData" :data="beData" />
						<p v-else class="py-12 text-center text-ink-gray-7">No break-even data available</p>
					</template>
				</div>
			</div>
		</IntelligenceDashboardShell>

		<IntelligenceDrillDown
			v-model:show="drillDown.show.value"
			:title="drillDown.title.value"
			:columns="drillDown.columns.value"
			:rows="drillDown.rows.value"
			:loading="drillDown.loading.value"
			:error="drillDown.error.value"
			:is-permission-error="drillDown.isPermissionError.value"
			:total="drillDown.total.value"
			:page="drillDown.page.value"
			@next-page="drillDown.nextPage()"
			@prev-page="drillDown.prevPage()"
			@close="drillDown.close()"
			@retry="drillDown.retry()"
		/>
	</div>
</template>

<script setup lang="ts">
defineOptions({ name: 'FinancialIntelligence' })
import { ref, computed, onMounted, onBeforeUnmount, watch, provide } from 'vue'
import { Button, Tabs, TabButtons, createResource, LoadingIndicator } from 'frappe-ui'
import { useQueryParam } from '../composables/useQueryParam'
import { useRoute } from 'vue-router'
import { dashboardTitle } from '../helpers/dashboards'
import { AlertTriangle, Lock } from 'lucide-vue-next'
import { groupButtons, useGroupedTabs } from '../composables/useGroupedTabs'
import IntelligenceDateFilter from '../components/IntelligenceDateFilter.vue'
import { FINANCE_DATE_RANGES } from '../utils/dateRangePresets'
import { useDrillDown } from '../composables/useDrillDown'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import type {
	OverviewData, CashFlowData, ReceivablesData, PayablesData, ForexData,
} from '../components/financial/types'
import type { PeriodFinanceData, StrategicFinanceData } from '../components/strategic-finance/types'

// Actuals tab components (this dashboard's own, extracted verbatim from the
// pre-merge monolith)
import OverviewTab from '../components/financial/OverviewTab.vue'
import CashFlowTab from '../components/financial/CashFlowTab.vue'
import ReceivablesTab from '../components/financial/ReceivablesTab.vue'
import PayablesTab from '../components/financial/PayablesTab.vue'
import ForexExposureTab from '../components/financial/ForexExposureTab.vue'
import type { Brief } from '../components/TabBrief.vue'
import InsightBanner from '../components/InsightBanner.vue'
import AttentionList, { type AttentionItem } from '../components/AttentionList.vue'
import RefreshButton from '../components/RefreshButton.vue'

// Planning tab components (reused from the former Strategic Finance
// dashboard, unmodified — they already self-contain their own formatting
// and severity logic via `inject('currency')`)
import WorkingCapitalTab from '../components/strategic-finance/WorkingCapitalTab.vue'
import FinancialRatiosTab from '../components/strategic-finance/FinancialRatiosTab.vue'
import CostStructureTab from '../components/strategic-finance/CostStructureTab.vue'
import CashForecastingTab from '../components/strategic-finance/CashForecastingTab.vue'
import ThirteenWeekCashFlowTab from '../components/strategic-finance/ThirteenWeekCashFlowTab.vue'
import CapitalPlanningTab from '../components/strategic-finance/CapitalPlanningTab.vue'
import ScenarioAnalysisTab from '../components/strategic-finance/ScenarioAnalysisTab.vue'
import PeriodComparisonTab from '../components/strategic-finance/PeriodComparisonTab.vue'
import BudgetVarianceTab from '../components/strategic-finance/BudgetVarianceTab.vue'
import BreakEvenOverviewTab from '../components/strategic-finance/BreakEvenOverviewTab.vue'
import { ignoreRejection, readInsightsEnvelope, readFrappeError } from '../helpers/api'

interface FrappeResponse { status: string; message?: string; [key: string]: unknown }

/**
 * Typed envelope returned by `nakhoda.api.intelligence.financial.financial_intelligence`.
 *
 * The endpoint wraps the financial sub-objects in a `{status: "success", ...}`
 * envelope; the composable strips the `status` key, so what arrives here is
 * `{ overview, cash_flow, receivables, payables, forex, generated_at,
 * base_currency }`. Treated as a single typed payload so the existing
 * sub-section interfaces can be reused as-is.
 */
interface FinancialPayload {
	overview?: OverviewData
	cash_flow?: CashFlowData
	receivables?: ReceivablesData
	payables?: PayablesData
	forex?: ForexData
	generated_at?: string
	tab_briefs?: Record<string, Brief>
	company?: string
	base_currency?: string
	date_filter?: string
}

// Mirrors BreakEvenOverviewTab.vue's local interfaces; declared here so beData
// can carry the correct type for the tab prop.
interface CashFlowBreakeven {
	breakeven_month: string | null
	total_cash_in: number
	total_cash_out: number
	coverage: number
	rag: string
}
interface BeDeparmtent {
	department: string
	payroll_cost: number
	orders_needed: number
	actual_orders: number
	coverage: number
	rag: string
}
interface RoceData { roce: number; target: number; capital_employed: number; ebit: number; rag: string }
interface IrrData { irr: number | null }
interface BreakevenSummary {
	fixed_costs: number
	variable_costs: number
	be_revenue: number
	be_qty: number
	actual_revenue: number
	coverage: number
	safety_margin: number
	rag: string
	cash_flow_breakeven?: CashFlowBreakeven
	employee_breakeven?: { departments: BeDeparmtent[] }
	roce?: RoceData
	irr?: IrrData
	configured?: boolean
	brief?: Brief
}


type TabGroup = 'actuals' | 'planning'

const tabs: { id: string; label: string; group: TabGroup }[] = [
	{ id: 'overview', label: 'Overview', group: 'actuals' },
	{ id: 'cashflow', label: 'Cash', group: 'actuals' },
	{ id: 'receivables', label: 'Receivables', group: 'actuals' },
	{ id: 'payables', label: 'Payables', group: 'actuals' },
	{ id: 'working', label: 'Working capital', group: 'actuals' },
	{ id: 'ratios', label: 'Ratios', group: 'actuals' },
	{ id: 'cost', label: 'Cost structure', group: 'actuals' },
	{ id: 'forex', label: 'Forex', group: 'actuals' },
	{ id: 'cashforecast', label: 'Cash forecast', group: 'planning' },
	{ id: 'cashflow13', label: '13-week cash flow', group: 'planning' },
	{ id: 'capital', label: 'Capital planning', group: 'planning' },
	{ id: 'scenarios', label: 'Scenario analysis', group: 'planning' },
	{ id: 'comparison', label: 'Period comparison', group: 'planning' },
	{ id: 'budget', label: 'Budget variance', group: 'planning' },
	{ id: 'beOverview', label: 'Break-even overview', group: 'planning' },
]
/**
 * The group is the primary axis, not a caption.
 *
 * Every tab already declared a `group`, the content was already routed by it,
 * and the two groups are fed by two independent fetches whose errors are scoped
 * per group. Only the strip stayed flat, so fourteen peer tabs sat in one row
 * and the group label above them was a read-back of the current selection
 * rather than a control. This completes the structure already declared here; it
 * does not invent one.
 *
 * Actuals are recorded facts, Planning is projection. On an audit surface that
 * distinction is worth making navigable rather than incidental.
 */
const TAB_GROUPS: readonly TabGroup[] = ['actuals', 'planning']
const GROUP_BUTTONS = groupButtons(TAB_GROUPS)

const {
	activeGroup,
	tabItems: tabDefs,
	activeTabIndex: tabIndex,
	activeTab: activeTabDef,
} = useGroupedTabs(tabs, TAB_GROUPS)

/** Template and chat context key off the id, as they did before. */
const activeTab = computed(() => activeTabDef.value?.id ?? 'overview')

/**
 * Tabs fed by the planning payload: every planning tab except Budget /
 * Break-Even (own feeds). Scopes the planning error / warming panel.
 */
const usesStrategic = computed(
	() => activeGroup.value === 'planning' && !['budget', 'beOverview'].includes(activeTab.value),
)
/** Working Capital, Ratios and Cost Structure read the date-filtered period payload. */
const usesPeriod = computed(() => ['working', 'ratios', 'cost'].includes(activeTab.value))

const route = useRoute()
const dateFilter = useQueryParam('range', 'fy')
const baseCurrency = ref('')
provide('currency', baseCurrency)

const FIN_ENDPOINT = 'nakhoda.api.intelligence.financial.get_finance_detail'
const drillDown = useDrillDown()

/**
 * Primary payload — actuals, served by `nakhoda.api.intelligence.financial.financial_intelligence`.
 *
 * The composable owns the fetch lifecycle: `loading` is the first-load flag the
 * shell uses for its skeleton, `refreshing` for user-triggered refetches (the
 * Refresh button and date-filter changes), and `warming` for a cold ML cache
 * responding with `{status: "warming"}`. `params` is reactive, so changing
 * `dateFilter` triggers a refetch with the new filter — no manual watcher.
 */
const {
	data: financialData,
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
} = useIntelligenceDashboard<FinancialPayload>({
	url: 'nakhoda.api.intelligence.financial.financial_intelligence',
	params: computed(() => ({ date_filter: dateFilter.value })),
	cache: 'financial-intelligence',
})

/**
 * `lastUpdated` and `baseCurrency` ride along with the actuals payload, so they
 * track its arrival rather than being separately fetched. Provided as refs
 * because `inject('currency')` consumers (via `useCurrency`) expect a reactive
 * container, not a value snapshot.
 */
const lastUpdated = ref<string | null>(null)
watch(
	financialData,
	(d) => {
		if (!d) return
		if (d.base_currency) baseCurrency.value = d.base_currency
		if (d.generated_at) lastUpdated.value = d.generated_at
	},
	{ immediate: true },
)

/**
 * Empty-object fallbacks for the tabs, not the real payload. The shell's
 * `hasData` gate prevents these fallbacks from rendering during the first fetch.
 */
const overviewData = computed<OverviewData>(() => financialData.value?.overview ?? {})
const cashFlowData = computed<CashFlowData>(() => financialData.value?.cash_flow ?? {})
const receivablesData = computed<ReceivablesData>(() => financialData.value?.receivables ?? {})
const payablesData = computed<PayablesData>(() => financialData.value?.payables ?? {})
const forexData = computed<ForexData>(() => financialData.value?.forex ?? {})
const tabBriefs = computed<Record<string, Brief>>(() => ({
	...(financialData.value?.tab_briefs ?? {}),
	...(strategicTyped.value?.tab_briefs ?? {}),
	...(periodData.value?.tab_briefs ?? {}),
}))
const budgetBrief = computed(() => (budgetData.value?.brief ?? null) as Brief | null)
/**
 * The tab's one-sentence verdict and its ranked actions, shown once above every
 * tab body instead of once per tab. Overview renders its own verdict as the
 * hero of the overview template, so no banner is shown for it.
 */
const activeBrief = computed<Brief | null>(() => {
	switch (activeTab.value) {
		case 'budget': return budgetBrief.value
		case 'beOverview': return beData.value?.brief ?? null
		case 'overview': return null
		default: return tabBriefs.value[activeTab.value] ?? null
	}
})
/**
 * The tab's ranked actions, as one neutral list. An action the banner already
 * says (its title or its amount appears in the headline or a fact) is dropped,
 * so the same fact is not printed in the banner, an action card and a tile.
 */
const attentionItems = computed<AttentionItem[]>(() => {
	const brief = activeBrief.value
	if (!brief?.actions?.length) return []
	const said = [brief.headline, ...(brief.details ?? []).map(d => d.text)].join(' ').toLowerCase()
	const restated = (a: { title: string; impact?: string | null }) =>
		said.includes(a.title.toLowerCase()) || (!!a.impact && said.includes(a.impact.toLowerCase()))
	return brief.actions
		.filter(a => !restated(a))
		.slice(0, 5)
		.map(a => ({
			severity: brief.severity,
			text: a.title,
			consequence: [a.text, a.impact].filter(Boolean).join(' · ') || undefined,
		}))
})
const briefAsOf = computed(() => {
	if (usesPeriod.value) return periodData.value?.generated_at
	if (usesStrategic.value) return strategicTyped.value?.generated_at
	return ['budget', 'beOverview'].includes(activeTab.value) ? undefined : financialData.value?.generated_at
})
// TabSource reads the retrieval date of the open tab's feed from here.
provide('financeRetrieved', briefAsOf)

const MEASURES: Record<string, { measure: string; scenario: string }> = {
	overview: { measure: 'Financial position and flows', scenario: 'AC' },
	cashflow: { measure: 'Cash flow', scenario: 'AC' },
	receivables: { measure: 'Receivables', scenario: 'AC' },
	payables: { measure: 'Payables', scenario: 'AC' },
	working: { measure: 'Working capital', scenario: 'AC' },
	ratios: { measure: 'Financial ratios', scenario: 'AC' },
	cost: { measure: 'Cost structure', scenario: 'AC and FC' },
	forex: { measure: 'Foreign-currency exposure', scenario: 'AC' },
	cashforecast: { measure: 'Cash forecast', scenario: 'FC' },
	cashflow13: { measure: 'Weekly cash flow and closing balance', scenario: 'AC and FC' },
	capital: { measure: 'Capital planning', scenario: 'AC and FC' },
	scenarios: { measure: 'Scenario analysis', scenario: 'FC' },
	comparison: { measure: 'Period comparison', scenario: 'AC' },
	budget: { measure: 'Budget variance', scenario: 'AC and PL' },
	beOverview: { measure: 'Break-even', scenario: 'AC and PL' },
}
const descriptorUnit = computed(() =>
	[financialData.value?.company, baseCurrency.value && `currency ${baseCurrency.value}`].filter(Boolean).join(', '),
)
const descriptorMeasure = computed(() => {
	const m = MEASURES[activeTab.value]?.measure ?? ''
	return baseCurrency.value ? `${m} in ${baseCurrency.value}` : m
})
const descriptorPeriod = computed(() => {
	const scenario = MEASURES[activeTab.value]?.scenario ?? ''
	if (activeGroup.value === 'actuals') {
		const range = FINANCE_DATE_RANGES.find((r) => r.value === dateFilter.value)?.label ?? dateFilter.value
		return `${range}, ${scenario}`
	}
	return `Fixed windows: current fiscal year and trailing 13 weeks, ${scenario}`
})

/**
 * "90+ Days" is Financial's own aging bucket (`financial_intelligence.py`'s
 * `_analyze_receivables`, unrelated to Risk's separate aging_buckets),
 * already computed and shipped in `receivablesData.aging_buckets` -- just
 * never surfaced as its own KPI (TODOS.md, 2026-08-17 drill-down/coverage
 * audit). `get_finance_detail(metric: 'overdue_ar_90')` already serves the
 * matching drill-down list.
 */
const overdueAR90Bucket = computed(() =>
	(receivablesData.value.aging_buckets ?? []).find((b) => b.bucket === '90+ Days'),
)

// Planning data (from nakhoda.api.intelligence.strategic_finance.strategic_finance_intelligence) —
// kept as a raw `createResource` because the planning engine is a secondary,
// tab-scoped feed that fails independently of the actuals engine. The
// composable's single-error shell cannot model two independent error channels,
// so the planning error stays inline within the planning group. What it does
// borrow from the composable is the warming contract: a cold planning cache
// answers `{status: "warming"}` while a background job computes it, which is
// not a failure and must not be rendered as one.
const WARMING_POLL_MS = 4000
let strategicPollTimer: ReturnType<typeof setTimeout> | null = null
// A Refresh was answered with the cached payload while a newer one computes.
let strategicWantsFresh = false
const strategicLoading = ref(false)
const strategicWarming = ref(false)
const strategicData = ref<Record<string, unknown> | null>(null)
/** Mirrors `error` for the planning engine; same two failure paths. */
const strategicError = ref<string | null>(null)
const strategicPermissionError = ref(false)
const strategicTyped = computed<StrategicFinanceData | null>(() => strategicData.value as unknown as StrategicFinanceData | null)
// The strategic type declares this as `unknown[]`; the tab's prop wants rows.
const executiveExpenseBreakdown = computed(
	() => strategicTyped.value?.expense_breakdown as Record<string, number | string | boolean | null | undefined>[] | undefined,
)

const strategicResource = createResource({
	url: 'nakhoda.api.intelligence.strategic_finance.strategic_finance_intelligence',
	auto: false,
	onSuccess(response: FrappeResponse) {
		const { data, error: err, warming, refreshing: stale } = readInsightsEnvelope(response)
		strategicWarming.value = warming
		if (err) {
			strategicWantsFresh = false
			strategicError.value = err
			strategicLoading.value = false
			return
		}
		if (warming) {
			// Held by a background job. Stay in the loading state and re-check,
			// rather than reporting a failure the user cannot act on.
			strategicError.value = null
			strategicPollTimer = setTimeout(() => fetchStrategicData(false), WARMING_POLL_MS)
			return
		}
		strategicData.value = (data as Record<string, unknown> | null) ?? null
		strategicError.value = null
		strategicLoading.value = false
		// Plain re-check (no `refresh`, which would re-queue) until the new payload lands.
		strategicWantsFresh = strategicWantsFresh && Boolean(stale)
		if (strategicWantsFresh) {
			strategicPollTimer = setTimeout(() => ignoreRejection(strategicResource.submit({ refresh: false })), WARMING_POLL_MS)
		}
	},
	onError(err: unknown) {
		strategicWantsFresh = false
		console.error('Strategic Finance Intelligence error:', err)
		const decoded = readFrappeError(err, 'Planning data could not be loaded')
		strategicWarming.value = false
		strategicPermissionError.value = decoded.permission
		strategicError.value = decoded.message
		strategicLoading.value = false
	},
})

/**
 * `refresh` rides only the request that starts a check: poll ticks pass
 * `false` so a warming payload cannot re-queue a recompute on every tick.
 */
const fetchStrategicData = (refresh = false) => {
	if (strategicPollTimer) {
		clearTimeout(strategicPollTimer)
		strategicPollTimer = null
	}
	strategicLoading.value = true
	strategicPermissionError.value = false
	if (refresh) strategicWantsFresh = true
	ignoreRejection(strategicResource.submit({ refresh }))
}

/**
 * Period feed: Working Capital, Ratios and Cost Structure over the selected
 * date window. Own endpoint (ledger reads for those three tabs, not the whole
 * planning engine) and lazy like Budget: params stay empty until one of those
 * tabs is open, so a filter change on another tab costs nothing. The composable
 * handles the refetch on a param change, warming polls and permission/error state.
 */
const periodParams = ref<Record<string, unknown>>({})
watch(
	[usesPeriod, dateFilter],
	([open, range]) => {
		if (open && periodParams.value.date_filter !== range) periodParams.value = { date_filter: range }
	},
	{ immediate: true },
)
const {
	data: periodData,
	error: periodError,
	isPermissionError: periodPermissionError,
	reload: reloadPeriod,
	retry: retryPeriod,
} = useIntelligenceDashboard<PeriodFinanceData>({
	url: 'nakhoda.api.intelligence.strategic_finance.strategic_finance_period',
	params: periodParams,
	// The watch above fills the params before the composable exists, so it never sees a change:
	// a direct load of ?tab=working needs the first fetch here.
	auto: usesPeriod.value,
})

/** What the error / warming panel shows for the secondary feed the open tab reads. */
const feed = computed(() => {
	if (usesPeriod.value)
		return {
			permission: periodPermissionError.value,
			error: periodError.value,
			busy: !periodData.value && !periodError.value,
			retry: retryPeriod,
			errorTitle: 'Period figures could not be loaded',
			busyTitle: 'Preparing period figures',
			busyText: 'Working capital, ratios and cost structure are being computed for this period. They will appear here as soon as they are ready.',
		}
	if (usesStrategic.value)
		return {
			permission: strategicPermissionError.value,
			error: strategicError.value,
			busy: strategicWarming.value && !strategicData.value,
			retry: () => fetchStrategicData(true),
			errorTitle: 'Planning data could not be loaded',
			busyTitle: 'Preparing planning data',
			busyText: 'The planning engine is computing this in the background. It will appear here as soon as it is ready.',
		}
	return null
})

/**
 * Third feed: budget variance, owned here rather than inside
 * `BudgetVarianceTab`. The tab fetched for itself, which put it outside the
 * shell contract in two observable ways: the header's Refresh button could not
 * reach it, and its retry re-entered a fetch the shell knew nothing about.
 *
 * `auto: false` keeps the original lazy behaviour -- this is a separate ML
 * endpoint, and the tab is one of fourteen, so paying for it on every
 * Financial page load would be a regression. The watcher below fetches on
 * first visit, exactly as break-even already does.
 */
// Company is only known once the actuals payload lands. The composable
// refetches on any change to these params, so the first load of the budget tab
// sets them (which triggers the one fetch) instead of fetching twice.
const budgetParams = ref<Record<string, unknown>>({})
const {
	data: budgetData,
	loading: budgetLoading,
	error: budgetError,
	isPermissionError: budgetPermissionError,
	hasData: budgetHasData,
	reload: reloadBudget,
} = useIntelligenceDashboard<Record<string, unknown>>({
	url: '/api/method/nakhoda.api.intelligence.strategic_finance.get_budget_variance_overview',
	params: budgetParams,
	cache: 'budget-variance-overview',
	auto: false,
})

const refreshData = () => {
	reload()
	fetchStrategicData(true)
	// Lazy like the budget feed: only once a period tab has loaded it.
	if (periodData.value) reloadPeriod()
	// Only if each has been loaded at all; refreshing an unvisited tab would
	// defeat the lazy fetch.
	if (budgetData.value) reloadBudget()
	if (beData.value) fetchBreakEvenData()
}

/**
 * Boot the planning fetch once. The actuals composable auto-fetches on mount
 * (its `auto: true` default), so the primary no longer needs an `onMounted`.
 */
onMounted(() => {
	fetchStrategicData(false)
})
/** A warming poll outlives the view otherwise, refetching for a dashboard
 * nobody is looking at. */
onBeforeUnmount(() => {
	if (strategicPollTimer) {
		clearTimeout(strategicPollTimer)
		strategicPollTimer = null
	}
})

// The date filter reaches the actuals and period endpoints (reactive `params`);
// planning, budget and break-even use fixed windows and are not refetched.

// Break-even state — lazy-loaded on first visit to that tab, same as the
// pre-merge Strategic Finance dashboard.
const beData = ref<BreakevenSummary | null>(null)
const beLoading = ref(false)
const beError = ref<string | null>(null)
const bePermissionError = ref(false)

const beSummaryResource = createResource({
	url: 'nakhoda.api.intelligence.breakeven.breakeven_summary',
	auto: false,
	onSuccess(response: FrappeResponse) {
		if (response && response.status === 'success') {
			beData.value = (response['data'] as unknown as BreakevenSummary) || null
			beError.value = null
		} else {
			beError.value = response?.message || 'Failed to load break-even data'
		}
		beLoading.value = false
	},
	onError(err: unknown) {
		console.error('Break-even summary error:', err)
		const decoded = readFrappeError(err, 'An error occurred while loading break-even data')
		bePermissionError.value = decoded.permission
		beError.value = decoded.message
		beLoading.value = false
	},
})

const fetchBreakEvenData = () => {
	beLoading.value = true
	beError.value = null
	bePermissionError.value = false
	ignoreRejection(beSummaryResource.submit({}))
}

// Watches the id, not the index: the index is group-relative now, so
// `tabs[idx]` would resolve against the wrong tab once Planning is selected.
// `immediate`: a deep link (?tab=budget) starts on the tab, so the change watcher never fires.
watch(activeTab, (tabId) => {
	if (tabId?.startsWith('be') && !beData.value) {
		fetchBreakEvenData()
	}
}, { immediate: true })

// Same lazy-on-first-visit contract as break-even above. The company arrives with the
// actuals payload, so it is watched too: a deep link has the tab before it has the company.
watch([activeTab, () => financialData.value?.company], ([tabId, company]) => {
	if (tabId !== 'budget' || budgetData.value || !company) return
	if (budgetParams.value.company !== company) {
		// Param change refetches inside the composable.
		budgetParams.value = { company }
	} else {
		reloadBudget()
	}
}, { immediate: true })

</script>
