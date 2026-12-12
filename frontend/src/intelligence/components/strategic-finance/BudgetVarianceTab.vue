<template>
  <div class="budget-variance-tab">

    <!-- Export button — heading removed; TabBrief above provides context -->
    <div v-if="hasData && data?.has_budget !== false" class="flex justify-end mb-6">
      <Button @click="exportReport" variant="subtle" theme="gray" size="sm" :disabled="!hasData || data?.has_budget === false || !!error || isPermissionError">
        <template #prefix><Download class="w-4 h-4" /></template>
        Export
      </Button>
    </div>

    <!-- Loading State: skeleton cards rather than page-blocking spinner -->
    <div v-if="loading && !hasData" class="space-y-6">
      <SkeletonBlock class="h-20 w-full rounded-lg" />
      <SkeletonBlock class="h-48 w-full rounded-lg" />
      <SkeletonBlock class="h-64 w-full rounded-lg" />
    </div>

    <div v-else-if="isPermissionError" class="text-center py-12">
      <Lock class="w-12 h-12 text-ink-gray-5 mx-auto mb-4" />
      <h2 class="text-lg font-medium text-ink-gray-9 mb-2">Access restricted</h2>
      <p class="text-ink-gray-7">You do not have permission to view budget variance data.</p>
    </div>

    <div v-else-if="error" class="text-center py-12">
      <AlertCircle class="w-12 h-12 text-ink-gray-5 mx-auto mb-4" />
      <h2 class="text-lg font-medium text-ink-gray-9 mb-2">Unable to load data</h2>
      <p class="text-ink-gray-7 mb-4">{{ error }}</p>
      <Button @click="retry" variant="outline" theme="gray">
        <template #prefix><RefreshCw class="w-4 h-4" /></template>
        Try again
      </Button>
    </div>

    <div v-else-if="!hasData" class="text-center py-12">
      <p class="text-ink-gray-7">No budget variance data available</p>
    </div>

    <!-- No submitted Budget for the company / fiscal year: zero-filled cards would read as "on budget".
         The brief above already names the gap and links to ERPNext. -->
    <p v-else-if="data?.has_budget === false" class="py-12 text-center text-sm text-ink-gray-7">
      Submit a Budget to see variance analysis.
    </p>

    <div v-else class="space-y-6">

      <!-- Sub-method failures are surfaced, not silently shown as empty sections -->
      <div
        v-if="budgetData?.errors?.length"
        class="p-4 rounded-lg border border-outline-gray-2 bg-surface-gray-1 text-sm text-ink-gray-8"
        role="alert"
      >
        <p class="font-medium">Some budget sections could not be computed:</p>
        <ul class="list-disc list-inside mt-1">
          <li v-for="(err, i) in budgetData.errors" :key="i">{{ err }}</li>
        </ul>
      </div>

      <!-- Alerts Section: Badge replaces border-l-4 accent -->
      <div
        v-if="budgetData?.alerts && budgetData.alerts.length > 0"
        class="p-4 rounded-lg border border-outline-gray-1 bg-surface-gray-1"
      >
        <div class="flex items-center gap-2 mb-3">
          <span class="text-sm font-medium text-ink-gray-9">Budget alerts</span>
          <Badge label="Attention" variant="subtle" theme="gray" size="sm" />
        </div>
        <div class="space-y-1">
          <div
            v-for="alert in (budgetData?.alerts || []).slice(0, showAllAlerts ? undefined : 3)"
            :key="alert.title"
            class="text-sm text-ink-gray-7"
          >
            <span class="font-medium">{{ alert.title }}:</span> {{ alert.description }}
          </div>
        </div>
        <Button
          v-if="budgetData?.alerts.length > 3"
          @click="showAllAlerts = !showAllAlerts"
          variant="ghost"
          theme="gray"
          size="sm"
          class="mt-2"
        >
          {{ showAllAlerts ? 'Show less' : `Show ${budgetData.alerts.length - 3} more alerts` }}
        </Button>
      </div>

      <StatStrip :items="statStrip" :currency="currency" />

      <div class="grid grid-cols-1 items-start gap-6" :class="{ 'lg:grid-cols-2': deptBars.length }">
        <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-5">
          <SectionHeader variant="caption" title="Actual against budget by month" :hint="`${currency}; AC actual, PL budget`" :level="2" class="mb-4" />
          <IntelligenceChart
            v-if="monthlyVarianceChart"
            class="h-48"
            :config="monthlyVarianceChart"
            :value-format="formatCurrency"
          />
          <div v-else class="h-48 flex items-center justify-center text-ink-gray-7">
            <div class="text-center">
              <p class="text-sm">No monthly variance recorded for this fiscal year yet</p>
              <p class="text-sm mt-1">Rows appear once budgets and actuals both post to a month.</p>
            </div>
          </div>
          <div v-if="monthlyDeltaChart" class="mt-4">
            <p class="mb-1 text-sm font-medium text-ink-gray-8">Actual less budget by month (ΔPL)</p>
            <IntelligenceChart class="h-40" hide-legend :config="monthlyDeltaChart" :value-format="formatCurrency" />
          </div>
        </div>

        <div v-if="deptBars.length" class="rounded-lg border border-outline-gray-1 bg-surface-white p-5">
          <SectionHeader variant="caption" title="Variance against budget by department" :hint="`ΔPL in % of budget on one scale; top ${deptBars.length} of ${deptTotal}`" :level="2" class="mb-4" />
          <div v-if="deptBars.length" class="space-y-3">
            <div
              v-for="dept in deptBars"
              :key="dept.department"
              class="flex items-center justify-between gap-3"
            >
              <div class="min-w-0 flex-1">
                <p class="truncate text-sm font-medium text-ink-gray-9">{{ dept.department }}</p>
                <p class="tnum text-sm text-ink-gray-7">{{ signedMoney(dept.variance) }}</p>
              </div>
              <div class="flex items-center space-x-2">
                <!-- Diverging bar around a zero line; one scale for every row; colour only from the favorable flag -->
                <div class="relative h-2 w-28 rounded-full bg-surface-gray-2" role="img" :aria-label="`${dept.department} ${formatPercentage(dept.variance_percentage)}`">
                  <div class="absolute inset-y-0 left-1/2 w-px bg-ink-gray-5"></div>
                  <div class="absolute inset-y-0 h-2" :class="dept.fill" :style="dept.style"></div>
                </div>
                <span class="tnum w-16 text-right text-sm font-medium" :class="varianceInk(dept.variance_percentage, dept.favorable)">
                  {{ formatPercentage(dept.variance_percentage) }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Detailed Analysis: frappe-ui Tabs replaces hand-rolled nav -->
      <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-5">
        <Tabs v-model="activeDetailTabIndex" :tabs="detailTabs" />

        <div class="mt-6">
          <div v-if="activeDetailTab === 'departments'" class="space-y-4">
            <div v-if="budgetData?.departmental_analysis && budgetData.departmental_analysis.length > 0">
              <div class="grid grid-cols-1 gap-4">
                <div
                  v-for="dept in budgetData.departmental_analysis"
                  :key="dept.department"
                  class="border border-outline-gray-1 rounded-lg p-4"
                >
                  <div class="flex items-center justify-between mb-3">
                    <h3 class="font-medium text-ink-gray-9">{{ dept.department }}</h3>
                    <Badge
                      v-bind="statusBadge(dept.status)"
                      :label="statusBadge(dept.status).label"
                      size="sm"
                    />
                  </div>
                  <div class="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                    <div>
                      <p class="text-ink-gray-7">Budget (PL)</p>
                      <p class="font-medium text-ink-gray-9">{{ formatCurrency(dept.budget) }}</p>
                    </div>
                    <div>
                      <p class="text-ink-gray-7">Actual (AC)</p>
                      <p class="font-medium text-ink-gray-9">{{ formatCurrency(dept.actual) }}</p>
                    </div>
                    <div>
                      <p class="text-ink-gray-7">ΔPL</p>
                      <p class="font-medium" :class="varianceInk(dept.variance_percentage, dept.favorable)">
                        {{ signedMoney(dept.variance) }}
                      </p>
                    </div>
                    <div>
                      <p class="text-ink-gray-7">Trend</p>
                      <p class="font-medium capitalize text-ink-gray-8">{{ dept.trend }}</p>
                    </div>
                  </div>
                  <div v-if="dept.key_accounts && dept.key_accounts.length > 0" class="mt-4">
                    <p class="text-sm font-medium text-ink-gray-7 mb-2">Key contributing accounts</p>
                    <div class="space-y-1">
                      <div
                        v-for="account in (dept.key_accounts || []).slice(0, 3)"
                        :key="account.account"
                        class="flex justify-between text-sm text-ink-gray-7"
                      >
                        <span>{{ account.account }}</span>
                        <span>{{ formatCurrency(account.actual_amount) }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <div v-else class="text-center py-8 text-ink-gray-7">
              <p>No department variance data available</p>
            </div>
          </div>

          <div v-if="activeDetailTab === 'accounts'" class="space-y-4">
            <div v-if="budgetData?.account_analysis && budgetData.account_analysis.length > 0">
              <div class="overflow-x-auto border border-outline-gray-1 rounded-lg">
                <List
                  :columns="['minmax(0,1.5fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', '7rem']"
                  class="list-row-px-3 w-full min-w-[48rem]"
                  aria-label="Budget variance by account"
                >
                  <ListHeader>
                    <ListHeaderCell>Account</ListHeaderCell>
                    <ListHeaderCell>Type</ListHeaderCell>
                    <ListHeaderCell class="justify-end">Budget (PL)</ListHeaderCell>
                    <ListHeaderCell class="justify-end">Actual (AC)</ListHeaderCell>
                    <ListHeaderCell class="justify-end">ΔPL</ListHeaderCell>
                    <ListHeaderCell class="justify-center">Status</ListHeaderCell>
                  </ListHeader>
                  <ListRows :items="(budgetData?.account_analysis || []).slice(0, 10)" row-key="account">
                    <template #default="{ item: account, value }">
                      <ListRow :value="value" class="min-h-14 py-2">
                        <ListCell class="text-sm font-medium text-ink-gray-9"><span class="truncate">{{ account.account }}</span></ListCell>
                        <ListCell class="text-sm text-ink-gray-7"><span class="truncate">{{ account.account_type }}</span></ListCell>
                        <ListCell class="justify-end text-sm tabular-nums text-ink-gray-9">{{ formatCurrency(account.budget) }}</ListCell>
                        <ListCell class="justify-end text-sm tabular-nums text-ink-gray-9">{{ formatCurrency(account.actual) }}</ListCell>
                        <ListCell
                          class="flex-col items-end justify-center text-sm font-medium tabular-nums"
                          :class="varianceInk(account.variance_percentage, account.favorable)"
                        >
                          {{ signedMoney(account.variance) }}
                          <span class="text-sm">{{ formatPercentage(account.variance_percentage) }}</span>
                        </ListCell>
                        <ListCell class="justify-center">
                          <Badge
                            v-bind="statusBadge(account.status)"
                            :label="statusBadge(account.status).label"
                            size="sm"
                          />
                        </ListCell>
                      </ListRow>
                    </template>
                  </ListRows>
                </List>
              </div>
              <p v-if="(budgetData?.account_analysis?.length ?? 0) > 10" class="mt-2 text-sm text-ink-gray-7">
                Showing 10 of {{ budgetData?.account_analysis?.length }} accounts.
              </p>
            </div>
            <div v-else class="text-center py-8 text-ink-gray-7">
              <p>No account variance data available</p>
            </div>
          </div>

          <div v-if="activeDetailTab === 'recommendations'" class="space-y-4">
            <div v-if="budgetData?.recommendations && budgetData.recommendations.length > 0">
              <div class="grid grid-cols-1 gap-4">
                <div
                  v-for="rec in budgetData.recommendations"
                  :key="rec.title"
                  class="border border-outline-gray-1 rounded-lg p-5"
                >
                  <div class="flex items-start justify-between">
                    <div class="flex-1">
                      <div class="flex items-center space-x-3 mb-2">
                        <h3 class="font-medium text-ink-gray-9">{{ rec.title }}</h3>
                        <Badge
                          v-bind="priorityBadge(rec.priority)"
                          :label="priorityBadge(rec.priority).label"
                          size="sm"
                        />
                        <Badge :label="rec.category" variant="subtle" theme="gray" size="sm" />
                      </div>
                      <p class="text-sm text-ink-gray-7 mb-3">{{ rec.description }}</p>
                      <div class="grid grid-cols-2 gap-4 mb-4 text-sm">
                        <div>
                          <span class="text-ink-gray-7">Impact:</span>
                          <span class="ml-2 font-medium text-ink-gray-8">{{ rec.impact }}</span>
                        </div>
                        <div>
                          <span class="text-ink-gray-7">Effort:</span>
                          <span class="ml-2 font-medium text-ink-gray-8">{{ rec.effort }}</span>
                        </div>
                      </div>
                      <div v-if="rec.actions && rec.actions.length > 0">
                        <p class="text-sm font-medium text-ink-gray-7 mb-2">Action items:</p>
                        <ul class="list-disc list-inside text-sm text-ink-gray-7 space-y-1">
                          <li v-for="action in rec.actions" :key="action">{{ action }}</li>
                        </ul>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <div v-else class="text-center py-8 text-ink-gray-7">
              <Lightbulb class="w-12 h-12 mx-auto mb-4 text-ink-gray-5" />
              <p>No recommendations available</p>
              <p class="text-sm mt-2">Budget performance appears to be optimal</p>
            </div>
          </div>

          <div v-if="activeDetailTab === 'performance'" class="space-y-6">
            <div v-if="budgetData?.performance_metrics" class="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-5">
                <h3 class="font-medium text-ink-gray-9 mb-4">Overall budget score</h3>
                <div class="text-center">
                  <div class="text-3xl font-bold text-ink-gray-9">
                    {{ Math.round(budgetData.performance_metrics.overall_score || 0) }}
                  </div>
                  <div class="text-sm text-ink-gray-7 mt-1">out of 100</div>
                  <div class="mt-4 bg-surface-gray-3 rounded-full h-3">
                    <div
                      class="bg-surface-gray-8 h-3 rounded-full"
                      :style="{ width: `${budgetData.performance_metrics.overall_score || 0}%` }"
                    ></div>
                  </div>
                </div>
              </div>

              <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-5">
                <h3 class="font-medium text-ink-gray-9 mb-4">Budget accuracy</h3>
                <div class="space-y-3">
                  <div class="flex justify-between">
                    <span class="text-sm text-ink-gray-7">Accuracy</span>
                    <span class="font-medium text-ink-gray-9">
                      {{ fmtPct(budgetData.performance_metrics.budget_accuracy?.accuracy_percentage ?? null) }}
                    </span>
                  </div>
                  <div class="flex justify-between">
                    <span class="text-sm text-ink-gray-7">Grade</span>
                    <span class="font-medium text-ink-gray-9">{{ budgetData.performance_metrics.budget_accuracy?.grade || 'N/A' }}</span>
                  </div>
                  <div class="flex justify-between">
                    <span class="text-sm text-ink-gray-7">vs benchmark</span>
                    <span class="font-medium text-ink-gray-8">
                      {{ budgetData.performance_metrics.budget_accuracy?.performance || 'unknown' }}
                    </span>
                  </div>
                </div>
              </div>

              <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-5">
                <h3 class="font-medium text-ink-gray-9 mb-4">Variance control</h3>
                <div class="space-y-3">
                  <div class="flex justify-between">
                    <span class="text-sm text-ink-gray-7">Control score</span>
                    <span class="font-medium text-ink-gray-9">{{ Math.round(budgetData.performance_metrics.variance_control?.control_score || 0) }}</span>
                  </div>
                  <div class="flex justify-between">
                    <span class="text-sm text-ink-gray-7">Avg variance</span>
                    <span class="font-medium text-ink-gray-9">{{ formatPercentage(budgetData.performance_metrics.variance_control?.average_variance || 0) }}</span>
                  </div>
                  <div class="flex justify-between">
                    <span class="text-sm text-ink-gray-7">Control level</span>
                    <span class="font-medium capitalize text-ink-gray-8">{{ budgetData.performance_metrics.variance_control?.control_level || 'unknown' }}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>

        </div>
      </div>

      <TabSource :sources="['Budget', 'ERPNext General Ledger']" :footnote="budgetBasis" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useCurrency } from '../../composables/useCurrency'
import { Button, Badge, Tabs } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { Download, AlertCircle, RefreshCw, Lightbulb, Lock } from 'lucide-vue-next'
import type { BadgeTheme, BadgeVariant } from '../../utils/status'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import SkeletonBlock from '../SkeletonBlock.vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import SectionHeader from '../SectionHeader.vue'
import TabSource from '../financial/TabSource.vue'
import { fmtPct, fmtSigned, formatMoney, NO_VALUE } from '../../utils/format'
import { formatPeriod } from '../financial/format'
import { computed as vueComputed } from 'vue'
import type { BudgetVarianceData, BudgetVarianceStatus } from './types'

/**
 * Server currency, same source the sibling planning tabs use. This tab used to
 * hardcode a currency code in its own formatter, which lied on any company reporting in
 * another currency.
 */
const currency = useCurrency('')

/**
 * Presentational: the parent shell owns this feed. It fetched for itself
 * before, which put it outside the one data-loading contract every other tab
 * body follows -- the dashboard header's Refresh button could not reach it,
 * and this tab carried a second Refresh button of its own to compensate.
 * That button is gone; the header's now refreshes this feed too.
 */
const props = defineProps<{
  data?: BudgetVarianceData | null
  loading?: boolean
  error?: string
  isPermissionError?: boolean
  hasData?: boolean
}>()
const emit = defineEmits<{ refresh: [] }>()

/** The error state's "Try Again" asks the owner to refetch. */
const retry = () => emit('refresh')

/** Kept under its original name so the 480-line template is untouched. */
const budgetData = computed(() => props.data)

/**
 * Budget vs Actual by month, or `null` when there is nothing to plot.
 *
 * Returns null rather than an empty config so the template can pick a real
 * empty state; an axis chart handed an empty series renders bare gridlines,
 * which reads as "loaded, and the answer is nothing".
 */
const monthlyRows = vueComputed(() => {
  const rows = budgetData.value?.variance_trends?.monthly_variances
  if (!Array.isArray(rows) || rows.length === 0) return null
  return rows.map((m) => ({
    month: formatPeriod(String(m.month ?? '')),
    budget: Number(m.budget) || 0,
    actual: Number(m.actual) || 0,
  }))
})

// AC actual as solid columns, PL budget as outline columns, one money scale from zero.
const widestGap = (rows: { month: string; budget: number; actual: number }[]) => {
  const w = rows.reduce((a, r) => (Math.abs(r.actual - r.budget) > Math.abs(a.actual - a.budget) ? r : a), rows[0])
  if (rows.length < 2 || w.actual === w.budget) return []
  return [{ x: w.month, series: 'Actual', text: `Widest gap to budget in ${w.month}: ${signedMoney(w.actual - w.budget)} (ΔPL)` }]
}

const monthlyVarianceChart = vueComputed(() => {
  const rows = monthlyRows.value
  if (!rows) return null
  return {
    title: '',
    data: rows.map((r) => ({ month: r.month, Actual: r.actual, Budget: r.budget })),
    xAxis: { key: 'month', type: 'category' as const },
    yAxis: { title: currency.value },
    series: [
      { name: 'Actual', type: 'bar' as const, scenario: 'AC' as const },
      { name: 'Budget', type: 'bar' as const, scenario: 'PL' as const },
    ],
    // The one finding a reader would otherwise have to hunt for in the delta panel below.
    annotations: widestGap(rows),
  }
})

// ΔPL per month, signed columns. Neutral: the direction that is good depends on income vs expense.
const monthlyDeltaChart = vueComputed(() => {
  const rows = monthlyRows.value
  if (!rows) return null
  return {
    title: '',
    data: rows.map((r) => ({ month: r.month, 'ΔPL': r.actual - r.budget })),
    xAxis: { key: 'month', type: 'category' as const },
    yAxis: { title: currency.value },
    series: [{ name: 'ΔPL', type: 'bar' as const, variance: 'neutral' as const }],
  }
})

// Department variance bars: one scale across the rows (no clipping at 100%), centred on zero.
const deptTotal = computed(() => budgetData.value?.departmental_analysis?.length ?? 0)
const deptBars = computed(() => {
  const top = (budgetData.value?.departmental_analysis ?? []).slice(0, 5)
  const max = Math.max(0, ...top.map((d) => Math.abs(d.variance_percentage ?? 0)))
  return top.map((d) => {
    const p = d.variance_percentage ?? 0
    const w = max > 0 ? (Math.abs(p) / max) * 50 : 0
    return { ...d, fill: deptBarFill(d.favorable), style: { width: `${w}%`, left: p >= 0 ? '50%' : `${50 - w}%` } }
  })
})

const budgetBasis = computed(() => {
  const p = budgetData.value?.period_info
  const note = 'ΔPL is actual less budget; actuals cover the budgeted account and cost-center pairs only.'
  return p ? `Budget basis: fiscal year ${p.fiscal_year}, ${p.start_date}..${p.end_date}, ${p.budget_period} granularity. ${note}` : note
})

const showAllAlerts = ref(false)

// Detail tabs: numeric index for Tabs, string key for v-if
const detailTabDefs = [
  { label: 'Departments', key: 'departments' },
  { label: 'Accounts', key: 'accounts' },
  { label: 'Recommendations', key: 'recommendations' },
  { label: 'Performance', key: 'performance' },
]
const detailTabs = detailTabDefs.map((t, value) => ({ label: t.label, value }))
// Open on the first tab that has rows: Departments is empty when budgets are not set per department.
const pickedDetailTab = ref<number | null>(null)
const activeDetailTabIndex = computed({
  get: () => pickedDetailTab.value ?? (deptTotal.value ? 0 : 1),
  set: (v: number) => { pickedDetailTab.value = v },
})
const activeDetailTab = computed(() => detailTabDefs[activeDetailTabIndex.value]?.key || 'departments')

const statStrip = computed<StatItem[]>(() => {
  const d = budgetData.value
  const summary = d?.summary
  const accuracy = d?.forecast_accuracy
  return [
    {
      label: 'Overall variance (ΔPL)',
      value: formatPercentage(summary?.variance_percentage ?? null),
      sublabel: `${signedMoney(summary?.total_variance)}, status ${statusBadge(summary?.status).label.toLowerCase()}`,
      tone: summary?.status === 'critical' ? 'neg' : undefined,
    },
    {
      label: 'Budget utilization (to date)',
      percent: summary?.budget_utilization || 0,
      sublabel: `${formatCurrency(summary?.total_actual || 0)} of ${formatCurrency(summary?.total_budget || 0)}`,
    },
    accuracy?.status === 'not_implemented'
      ? { label: 'Forecast accuracy', value: null, sublabel: 'Not tracked yet' }
      : {
          label: 'Forecast accuracy',
          percent: accuracy?.overall_accuracy || 0,
          sublabel: `Grade ${accuracy?.accuracy_grade || 'N/A'}, trend ${accuracy?.accuracy_trend || 'stable'}`,
        },
  ]
})

const exportReport = () => {
  const reportData = {
    timestamp: new Date().toISOString(),
    summary: budgetData.value?.summary,
    alerts: budgetData.value?.alerts,
    recommendations: budgetData.value?.recommendations,
  }
  const blob = new Blob([JSON.stringify(reportData, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `budget_variance_report_${new Date().toISOString().split('T')[0]}.json`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

// Formatting. Delegates to the shared formatter rather than re-deriving it: the
// previous local version hardcoded a currency code and tested `value >= 1_000_000`
// without `Math.abs`, so a negative variance (the common case when actuals come
// in under budget) matched no branch and printed raw and ungrouped. That is the
// exact defect `utils/format.ts` was created to remove.
const formatCurrency = (value?: number | null) => formatMoney(value, currency.value, { compact: true })

const formatPercentage = (value?: number | null) => fmtSigned(value ?? null)

const signedMoney = (value?: number | null) => {
  if (value == null) return NO_VALUE
  return `${value > 0 ? '+' : ''}${formatCurrency(value)}`
}

// Variance colour. The backend's `favorable` flag (income above budget / expense
// within budget) is authoritative; without it the variance stays neutral.
const varianceInk = (_percentage?: number | null, favorable?: boolean | null) => {
  if (favorable === true) return 'text-pos'
  if (favorable === false) return 'text-neg'
  return 'text-ink-gray-9'
}

// Bar fill: same verdict as the ink; neutral grey when there is no flag.
const deptBarFill = (favorable?: boolean | null) =>
  favorable === true ? 'bg-surface-green-3' : favorable === false ? 'bg-surface-red-5' : 'bg-surface-gray-5'

// Status badge: domain labels preserved, Espresso-safe themes/variants
const statusBadge = (status?: BudgetVarianceStatus | string) => {
  const map: Record<string, { theme: BadgeTheme; variant: BadgeVariant; label: string }> = {
    excellent: { theme: 'gray', variant: 'subtle', label: 'Excellent' },
    good: { theme: 'gray', variant: 'subtle', label: 'Good' },
    acceptable: { theme: 'gray', variant: 'outline', label: 'Acceptable' },
    poor: { theme: 'gray', variant: 'outline', label: 'Poor' },
    critical: { theme: 'red', variant: 'subtle', label: 'Critical' },
  }
  return map[status || ''] || { theme: 'gray' as const, variant: 'subtle' as const, label: (status || '').replace('_', ' ') || 'Unknown' }
}

const priorityBadge = (priority?: string): { theme: BadgeTheme; variant: BadgeVariant; label: string } => {
  switch (priority) {
    case 'high': return { theme: 'red', variant: 'subtle', label: 'High' }
    case 'medium': return { theme: 'gray', variant: 'outline', label: 'Medium' }
    case 'low': return { theme: 'gray', variant: 'subtle', label: 'Low' }
    default: return { theme: 'gray', variant: 'subtle', label: priority || 'Unknown' }
  }
}
</script>
