<!-- frontend/src2/dashboard/RevenueCustomerIntelligence.vue -->
<!--
  Merged Sales + Customer Intelligence. Two management questions, one dashboard:
  "How is the business performing?" (Revenue) and "Who are our customers and
  which are at risk?" (Customers). The two previously separate dashboards shared
  territory data and forced users to navigate away to get the other half of the
  story. This shell holds the shared header, KPI strip, and tab-group selector.
  Revenue/Customer section components are lazy-loaded to avoid loading 3,000+
  lines eagerly.
-->
<script setup lang="ts">
defineOptions({ name: 'RevenueCustomerIntelligence' })
import { Button, Tabs, TabButtons } from 'frappe-ui'
import { computed, ref } from 'vue'
import { groupButtons, useGroupedTabs } from '../composables/useGroupedTabs'
import { useQueryParam } from '../composables/useQueryParam'
import { useRoute, useRouter } from 'vue-router'
import { AlertTriangle, Loader2 } from 'lucide-vue-next'
import IntelligenceDateFilter from '../components/IntelligenceDateFilter.vue'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import { useDrillDown } from '../composables/useDrillDown'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import StatStrip, { type StatItem } from '../components/StatStrip.vue'
import RefreshButton from '../components/RefreshButton.vue'
import RevenueSections from './RevenueSections.vue'
import CustomerSections from './CustomerSections.vue'
import { dashboardTitle } from '../helpers/dashboards'
import { fmtMoney, fmtInt, fmtSigned, asNumber, formatPeriodRange } from '../utils/format'
import { DEFAULT_DATE_RANGES, FISCAL_PERIOD_RANGES, decodeCustomRange } from '../utils/dateRangePresets'

// ── Router ───────────────────────────────────────────────────────────────
const route = useRoute()
const router = useRouter()
const drillDown = useDrillDown()

// ── Data ──────────────────────────────────────────────────────────────────
//
// Two independent feeds, one per group, both on the shared data-loading
// contract. This file hand-rolled that pair: two payload refs, two error refs,
// two warming refs, two poll timers, a `clearPollTimers`, two loader functions
// and an `allSettled` driver -- ~90 lines reproducing per-instance what
// `useIntelligenceDashboard` already provides, and still missing the 503
// backpressure retry it has.
const dateFilter = useQueryParam('range', '12m')
const dateParams = computed(() => ({ date_filter: dateFilter.value }))

const sales = useIntelligenceDashboard<Record<string, unknown>>({
  url: 'nakhoda.api.intelligence.sales.sales_intelligence',
  params: dateParams,
  cache: 'sales-intelligence',
})
const customers = useIntelligenceDashboard<Record<string, unknown>>({
  url: 'nakhoda.api.intelligence.customer.customer_intelligence',
  params: dateParams,
  cache: 'customer-intelligence',
})

// Per-group refs under their original names: one endpoint failing or warming
// must not blank the other's tabs, which is what the inline branches in each
// tab block below read.
const salesData = sales.data
const custData = customers.data
const salesError = sales.error
const custError = customers.error
const salesWarming = sales.warming
const custWarming = customers.warming

/** First paint only -- either half still on its first fetch. */
const isLoading = computed(() => sales.loading.value || customers.loading.value)
const isRefreshing = computed(() => sales.refreshing.value || customers.refreshing.value)

/**
 * Page-level failure only when BOTH halves failed. One bad half still renders
 * its sibling's tabs -- the reason this dashboard loaded the two endpoints
 * with `allSettled` rather than `all`.
 */
const error = computed(() => (salesError.value && custError.value ? salesError.value : null))
/** Same rule for "no access", which this page had no state for at all. */
const isPermissionError = computed(
  () => sales.isPermissionError.value && customers.isPermissionError.value,
)
const hasData = computed(() => sales.hasData.value || customers.hasData.value)

const loadSales = () => sales.reload()
const loadCustomer = () => customers.reload()
const loadData = () => {
  loadSales()
  loadCustomer()
}
const retryAll = () => {
  sales.retry()
  customers.retry()
}

// ── Tab-group architecture ────────────────────────────────────────────────
// Two groups ("Revenue" and "Customers") share the same tab strip. The strip
// is a flat list of all tab labels; an internal `group` field determines which
// section component renders. Tab-level loading (Cross-sell, Patterns, Sources)
// is handled inside the section components via watch.
type TabGroup = 'revenue' | 'customers'
interface TabDef { id: string; label: string; group: TabGroup }

const TAB_DEFS: TabDef[] = [
  // Revenue group
  { id: 'rev-overview',    label: 'Revenue overview',     group: 'revenue' },
  { id: 'rev-payment',      label: 'Cash vs credit', group: 'revenue' },
  { id: 'rev-reps',        label: 'Sales reps',   group: 'revenue' },
  { id: 'rev-margins',     label: 'Margins',       group: 'revenue' },
  { id: 'rev-forecasts',   label: 'Forecasts',    group: 'revenue' },
  { id: 'rev-sources',     label: 'Attribution',  group: 'revenue' },
  // Customers group
  { id: 'cust-overview',   label: 'Customer overview',     group: 'customers' },
  { id: 'cust-list',       label: 'Customers',     group: 'customers' },
  { id: 'cust-geography',  label: 'Geography',     group: 'customers' },
  { id: 'cust-cohorts',    label: 'Cohorts',       group: 'customers' },
  { id: 'cust-patterns',   label: 'Patterns',     group: 'customers' },
  { id: 'cust-rankings',   label: 'Rankings',      group: 'customers' },
  { id: 'cust-actions',    label: 'Actions',       group: 'customers' },
] as const

/**
 * The group is the primary axis, not a caption.
 *
 * Every tab already declared a `group` and the content was already routed by it
 * into two different section components; only the strip stayed flat, so thirteen
 * peer tabs sat in one row while the label above them merely reported which
 * group the selection happened to fall in. Revenue and Customers are also two
 * separate fetches, so the boundary already existed in the data layer too.
 */
const TAB_GROUPS: readonly TabGroup[] = ['revenue', 'customers']
const GROUP_BUTTONS = groupButtons(TAB_GROUPS)

const { activeGroup, tabItems, activeTabIndex, activeTab } = useGroupedTabs(TAB_DEFS, TAB_GROUPS)

// ── Computed: summary from both payloads ──────────────────────────────────
const salesSummary = computed(() => (salesData.value?.summary ?? {}) as Record<string, number>)
const custSummary = computed(() => (custData.value?.summary ?? {}) as Record<string, unknown>)
// Each half reads the currency its own payload declares, falling back to the
// other only when its own is absent.
const salesCurrency = computed<string | null>(
  () => (salesData.value?.base_currency as string) ?? (custData.value?.base_currency as string) ?? null,
)
const custCurrency = computed<string | null>(
  () => (custData.value?.base_currency as string) ?? (salesData.value?.base_currency as string) ?? null,
)
/** Revenue and customer metrics in one strip so the cross-domain question
 * ("is revenue down because customers left?") is answered without leaving the tab. */
const atRiskCount = computed<number | null>(() => {
  const dist = custSummary.value.churn_risk_distribution as Record<string, number> | undefined
  return dist ? (dist.High ?? 0) + (dist.Critical ?? 0) : null
})
const trailing = computed(
  () => ((salesData.value?.summary as Record<string, unknown> | undefined)?.trailing_12m ?? null) as
    { growth_pct?: number | null; basis?: string } | null,
)
// The trailing-12-month figure is the page's one headline growth number. The
// month-level comparisons cover a part-month and sit, with their basis, in
// Revenue overview.
const growthValue = computed(() => {
  const v = asNumber(trailing.value?.growth_pct)
  return v === undefined ? null : fmtSigned(v, { unit: '%' })
})

const topStrip = computed<StatItem[]>(() => {
  const growth = asNumber(trailing.value?.growth_pct)
  return [
    {
      label: 'Net sales',
      amount: asNumber(salesSummary.value.total_revenue) ?? null,
      sublabel: salesData.value?.revenue_basis === 'net_of_tax' ? 'Net of tax' : undefined,
    },
    {
      label: 'Net sales growth, trailing 12 months',
      value: growthValue.value,
      sublabel: trailing.value?.basis,
      tone: growth !== undefined && growth < 0 ? 'neg' : undefined,
    },
    {
      label: 'Gross margin %',
      percent: asNumber(salesSummary.value.overall_margin) ?? null,
    },
    {
      label: 'Customers at risk',
      value: atRiskCount.value == null ? null : fmtInt(atRiskCount.value),
      sublabel: 'High or critical churn risk',
      tone: (atRiskCount.value ?? 0) > 0 ? 'neg' : undefined,
    },
  ]
})

/**
 * Full-page "Preparing" only when BOTH halves are warming. Per-group warming
 * is handled inline in each tab block, so one warm half still renders its
 * data while the other computes.
 */
const warming = computed(
  () => !error.value && !isLoading.value && salesWarming.value && custWarming.value,
)

function money(value: number | undefined | null): string {
  return fmtMoney(value, salesCurrency.value)
}

// IBCS page descriptor: who (company and filter), what (measures and unit), when (window).
const descriptorUnit = computed(() => {
  const company = (custData.value?.company ?? salesData.value?.company) as string | undefined
  return company ? `${company}, all territories and customer groups` : 'All territories and customer groups'
})
const descriptorMeasure = computed(() =>
  `Net sales, gross margin % and customer risk${salesCurrency.value ? ` in ${salesCurrency.value}` : ''}`)
const descriptorPeriod = computed(() => {
  const f = dateFilter.value
  const custom = decodeCustomRange(f)
  const label = custom
    ? formatPeriodRange(custom)
    : [...DEFAULT_DATE_RANGES, ...FISCAL_PERIOD_RANGES].find(r => r.value === f)?.label ?? f
  return `${label}, AC`
})

</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <!--
      One state machine, in the shell: first-load skeleton, error, warming,
      not-implemented and empty, plus the page's single header.
    -->
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      subtitle="Net sales, margin and customer risk across the selected period"
      :unit="descriptorUnit"
      :measure="descriptorMeasure"
      :period="descriptorPeriod"
      :loading="isLoading"
      :refreshing="isRefreshing"
      :error="error ?? undefined"
      :is-permission-error="isPermissionError"
      :warming="warming"
      :has-data="hasData"
      subject="revenue and customer data"
      permission-hint="Ask an administrator for Sales Invoice and Customer read access."
      :kpi-count="4"
      @retry="retryAll"
    >
      <template #actions>
        <IntelligenceDateFilter v-model="dateFilter" />
        <RefreshButton :loading="isRefreshing" @click="loadData()" />
      </template>

      <div class="flex min-w-0 flex-col gap-6 p-4 md:p-6">
        <!-- The Revenue overview carries its own KPI strip inside its tab; this one is the Customer overview's. -->
        <StatStrip v-if="activeTab.id === 'cust-overview'" :items="topStrip" :currency="salesCurrency" />

        <!-- Filled segmented control for the group, underlined tabs for the views
             inside it: two levels, two visual weights. -->
        <div class="flex flex-col gap-2">
          <TabButtons v-model="activeGroup" :options="GROUP_BUTTONS" class="self-start" />
          <div class="min-w-0 max-w-full overflow-x-auto"><Tabs v-model="activeTabIndex" :tabs="tabItems" /></div>
        </div>

        <!-- Revenue group -->
        <div v-if="activeGroup === 'revenue'">
          <RevenueSections
            v-if="salesData && !salesWarming"
            :data="salesData"
            :active-tab="activeTab.id"
            :date-filter="dateFilter"
            :currency="salesCurrency"
            :drill-down-endpoint="'nakhoda.api.intelligence.sales.get_sales_detail'"
            @drill-down="drillDown.open"
            @refresh="loadSales"
          />
          <!-- Warming: the cache is cold and a background job is computing.
               Distinct from error: the data is coming, not broken. -->
          <div v-else-if="salesWarming" class="flex h-64 flex-col items-center justify-center gap-3 text-center">
            <Loader2 class="h-8 w-8 animate-spin text-ink-gray-5 motion-reduce:animate-none" aria-hidden="true" />
            <p class="font-medium text-ink-gray-8">Computing revenue intelligence</p>
            <p class="text-sm text-ink-gray-7">This takes a few minutes the first time. Check back shortly.</p>
            <Button variant="subtle" @click="loadSales()">Refresh</Button>
          </div>
          <div v-else-if="salesError" class="flex h-64 flex-col items-center justify-center gap-3 text-center">
            <AlertTriangle class="h-8 w-8 text-neg" aria-hidden="true" />
            <p class="text-sm text-ink-gray-7">{{ salesError }}</p>
            <Button variant="subtle" @click="retryAll()">Try again</Button>
          </div>
          <div v-else class="flex h-64 items-center justify-center">
            <SkeletonBlock class="h-24 w-96 max-w-full rounded-lg" />
          </div>
        </div>

        <!-- Customer group -->
        <div v-if="activeGroup === 'customers'">
          <CustomerSections
            v-if="custData && !custWarming"
            :data="custData"
            :active-tab="activeTab.id"
            :date-filter="dateFilter"
            :currency="custCurrency"
            :drill-down-endpoint="'nakhoda.api.intelligence.customer.get_customer_detail'"
            @drill-down="drillDown.open"
            @view-customer="(id: string) => router.push(`/customer/${id}`)"
          />
          <div v-else-if="custWarming" class="flex h-64 flex-col items-center justify-center gap-3 text-center">
            <Loader2 class="h-8 w-8 animate-spin text-ink-gray-5 motion-reduce:animate-none" aria-hidden="true" />
            <p class="font-medium text-ink-gray-8">Computing customer intelligence</p>
            <p class="text-sm text-ink-gray-7">This takes a few minutes the first time. Check back shortly.</p>
            <Button variant="subtle" @click="loadCustomer()">Refresh</Button>
          </div>
          <div v-else-if="custError" class="flex h-64 flex-col items-center justify-center gap-3 text-center">
            <AlertTriangle class="h-8 w-8 text-neg" aria-hidden="true" />
            <p class="text-sm text-ink-gray-7">{{ custError }}</p>
            <Button variant="subtle" @click="retryAll()">Try again</Button>
          </div>
          <div v-else class="flex h-64 items-center justify-center">
            <SkeletonBlock class="h-24 w-96 max-w-full rounded-lg" />
          </div>
        </div>
      </div>
    </IntelligenceDashboardShell>

    <!-- Drill-down modal -->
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
