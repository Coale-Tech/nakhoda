<script setup lang="ts">
import { asNumber, fmtDays, fmtInt, fmtMoney, fmtPct, fmtSigned, formatCount, NO_VALUE } from '../utils/format'
import { Button, Spinner } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { apiCall } from '../helpers/api'
import { ArrowLeft } from 'lucide-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { createToast } from '../helpers/toasts'
import { useDrillDown } from '../composables/useDrillDown'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import KpiCard from '../components/KpiCard.vue'
import IntelligenceChart from '../components/IntelligenceChart.vue'
import SectionHeader from '../components/SectionHeader.vue'
import StatusDot from '../components/StatusDot.vue'
import TabBrief from '../components/TabBrief.vue'
import { creditUse, customerVerdict } from './customerLogic'
import {
  severityAria, scoreSeverity, deltaInk, normaliseSeverity, SEVERITY_ORDER, type Severity,
  HEALTH_SCORE_THRESHOLDS,
} from '../utils/status'
import {
  formatNumber,
  formatDate,
  actionLabel,
} from '../utils/customerUtils'

const route = useRoute()
const router = useRouter()

const customerId = computed(() => route.params.customerId as string)
const drillDown = useDrillDown()
const CUSTOMER_ENDPOINT = 'nakhoda.api.intelligence.customer.get_customer_detail'

// State
const isLoading = ref(true)
const isRefreshing = ref(false)
const error = ref<string | null>(null)
const customer = ref<Record<string, unknown> | null>(null)

/**
 * Money in the currency the server reported for this customer's company.
 *
 * `formatCurrency` used to default to KES with the en-KE locale, rendering KES
 * as "Ksh" on an INR company. The 360 payload now carries `base_currency`.
 */
const payloadCurrency = ref<string | null>(null)
const baseCurrency = computed<string | null>(() => payloadCurrency.value)
const revenueBasis = ref<string | null>(null)
function money(value: number | undefined | null): string {
  return fmtMoney(value, baseCurrency.value)
}
function moneyCompact(value: number | undefined | null): string {
  return fmtMoney(value, baseCurrency.value, { compact: true })
}
const purchaseHistory = ref<Record<string, unknown>[]>([])
const crossSellRecommendations = ref<Record<string, unknown>[]>([])
const purchasePatterns = ref<Record<string, unknown> | null>(null)

const hasData = computed(() => customer.value !== null && !isLoading.value)

// List column templates (frappe-ui/list)
const crossSellColumns = ['minmax(6rem,1.5fr)', 'minmax(8rem,2.5fr)', '6rem', 'minmax(6rem,2fr)']
const nextBestActionsColumns = ['6rem', 'minmax(7rem,1.8fr)', 'minmax(10rem,3fr)', 'minmax(8rem,2.4fr)']

// Sidebar navigation
const activeSection = ref('profile')
const sections = [
  { id: 'profile', label: 'Profile' },
  { id: 'purchases', label: 'Purchases' },
  { id: 'clv', label: 'CLV analysis' },
  { id: 'recommendations', label: 'Recommendations' },
  { id: 'risk', label: 'Risk assessment' },
]

async function loadCustomerData(refresh = false) {
  if (refresh) {
    isRefreshing.value = true
  } else {
    isLoading.value = true
  }
  error.value = null

  try {
    const result = await apiCall('nakhoda.api.intelligence.customer.customer_360_detail', {
      customer_id: customerId.value,
      include_purchases: true,
      include_recommendations: true,
    }) as Record<string, unknown>

    customer.value = result.customer as Record<string, unknown>
    // `base_currency` sits at the payload root, not inside `customer`, so it has
    // to be captured here. Missing it rendered every figure with no currency at all.
    payloadCurrency.value = (result.base_currency as string | undefined) ?? null
    revenueBasis.value = (result.revenue_basis as string | undefined) ?? null
    purchaseHistory.value = (result.purchase_history as Record<string, unknown>[]) || []
    crossSellRecommendations.value = (result.cross_sell as Record<string, unknown>[]) || []
    purchasePatterns.value = (result.purchase_patterns as Record<string, unknown>) || null
  } catch (e: unknown) {
    error.value = (e instanceof Error ? e.message : null) || 'Failed to load customer details'
  } finally {
    isLoading.value = false
    isRefreshing.value = false
  }
}

function goBack() {
  router.push('/revenue-customers-intelligence')
}

// Purchase rows open the customer's invoice drill-down (the same
// `customer_invoices` metric the KPI cards use).
function openInvoices() {
  drillDown.open(CUSTOMER_ENDPOINT, 'Invoices', { metric: 'customer_invoices', customer: customerId.value, bucket: 'all' })
}

// Nullable figures stay undefined (rendered as NO_VALUE) -- never imputed to 0.
const num = (key: string) => asNumber(customer.value?.[key])
const pct0 = (v: number | undefined) => (v === undefined ? NO_VALUE : fmtPct(v, 0))
const num0 = (v: unknown) => { const n = asNumber(v); return n === undefined ? NO_VALUE : fmtInt(Math.round(n)) }
const trend1 = (v: unknown) => { const n = asNumber(v); return n === undefined ? NO_VALUE : fmtSigned(n, { digits: 1 }) }
const clvTier = computed(() => (customer.value?.clv_tier as string) || 'Unknown')
const healthScore = computed(() => num('health_score'))
const healthStatus = computed(() => (customer.value?.health_status as string) || 'Unknown')
const churnRisk = computed(() => (customer.value?.churn_risk as string) || 'Unknown')
const churnScore = computed(() => num('churn_score'))
// Segment/score are the server's real RFM result (same definition as the dashboard payload).
const rfmSegment = computed(() => (customer.value?.rfm_segment as string) || 'Unknown')
const rfmScore = computed(() => {
  const s = customer.value?.rfm_score
  return s === null || s === undefined || s === '' ? NO_VALUE : String(s)
})

const totalOrders = computed(() => num('order_count'))
const totalRevenue = computed(() => num('historical_clv'))
const avgOrderValue = computed(() => num('avg_order_value'))
const daysSincePurchase = computed(() => num('days_since_last_purchase'))
const predictedClv = computed(() => num('predicted_12m_clv'))

const nextBestActions = computed(() => (customer.value?.recommendations as Record<string, unknown>[]) || [])

// Health and churn severity computed from scores
const healthSeverity = computed(() =>
  scoreSeverity(healthScore.value, HEALTH_SCORE_THRESHOLDS),
)

// Credit limit: recommended exposure ceiling vs the current ERPNext limit
const recommendedCreditLimit = computed(() => (customer.value?.recommended_credit_limit as number) || 0)
const currentCreditLimit = computed(() => (customer.value?.current_credit_limit as number) || 0)
const creditHeadroom = computed(() => asNumber(customer.value?.credit_headroom))
const creditRunRate = computed(() => moneyCompact(customer.value?.credit_monthly_run_rate as number))
const DEFAULT_CREDIT_DAYS = 45
const creditDaysSet = computed(() => Boolean(customer.value?.credit_target_days))
const creditDays = computed(() => (customer.value?.credit_target_days as number) || DEFAULT_CREDIT_DAYS)
const creditMonths = computed(() => Number((creditDays.value / 30).toFixed(1)))
const creditFactor = computed(() => asNumber(customer.value?.credit_risk_factor))
// The reasons behind the repayment factor, in the words the credit team uses.
const creditFactorNote = computed(() => {
  const c = customer.value
  if (!c) return ''
  const od = (c.overdue_count as number) || 0
  return [
    c.payment_score == null ? 'unknown payment score' : `payment score ${Math.round(c.payment_score as number)}/100`,
    od ? `${od} overdue` : '',
    ['High', 'Critical'].includes(String(churnRisk.value)) ? `${churnRisk.value} churn risk` : '',
  ].filter(Boolean).join(', ')
})

const sourceNote = computed(() =>
  `Source: ERPNext Sales Invoice; Payment Entry. Net sales are net of tax${baseCurrency.value ? ` in ${baseCurrency.value}` : ''}.`)

// Monthly net sales from the invoices the payload carries (the most recent ones, not all history).
// Months inside that window with no invoice are real zeros.
const monthlySpend = computed(() => {
  const byMonth = new Map<string, number>()
  for (const r of purchaseHistory.value) {
    const k = String(r.posting_date ?? '').slice(0, 7)
    const v = asNumber(r.base_net_total)
    if (k.length === 7 && v !== undefined) byMonth.set(k, (byMonth.get(k) ?? 0) + v)
  }
  const keys = [...byMonth.keys()].sort()
  if (!keys.length) return []
  let [y, m] = keys[0].split('-').map(Number)
  const [ey, em] = keys[keys.length - 1].split('-').map(Number)
  const out: { month: string; 'Net sales': number }[] = []
  while (y < ey || (y === ey && m <= em)) {
    const k = `${y}-${String(m).padStart(2, '0')}`
    out.push({ month: k, 'Net sales': byMonth.get(k) ?? 0 })
    m += 1
    if (m > 12) { m = 1; y += 1 }
  }
  return out
})
const monthlySpendConfig = computed(() => monthlySpend.value.length > 1 ? {
  data: monthlySpend.value,
  title: '',
  xAxis: { key: 'month', type: 'category' as const },
  yAxis: { title: '', yMin: 0 },
  series: [{ name: 'Net sales', type: 'bar' as const, scenario: 'AC' as const, annotate: ['peak' as const, 'latest' as const] }],
} : null)
const spendNote = computed(() => {
  const dates = purchaseHistory.value.map(r => String(r.posting_date ?? '')).filter(Boolean).sort()
  return dates.length
    ? `Net sales per month from the last ${purchaseHistory.value.length} invoices (${dates[0]} to ${dates[dates.length - 1]}); a month with no invoice shows zero.`
    : ''
})

// One sentence a reader can act on, from figures already on this page.
const keyMessage = computed(() => {
  if (!hasData.value) return ''
  const parts = [`${customer.value?.customer_name || customerId.value}: ${money(totalRevenue.value)} lifetime net sales over ${num0(totalOrders.value)} orders`]
  if (daysSincePurchase.value !== undefined) parts.push(`last invoice ${fmtDays(daysSincePurchase.value)} ago`)
  if (churnRisk.value !== 'Unknown') parts.push(`${churnRisk.value} churn risk`)
  return `${parts.join('; ')}.`
})

// The headline above the page: churn, health, overdue and credit use in the page's own labels.
const verdictText = computed(() => {
  if (!hasData.value) return ''
  const churn = churnScore.value
  const outstanding = num('outstanding_amount')
  return customerVerdict({
    churnScorePct: churn === undefined ? undefined : Math.round(churn),
    churnRisk: churnRisk.value,
    healthScore: healthScore.value,
    healthStatus: healthStatus.value,
    overdueCount: num('overdue_count'),
    outstandingText: outstanding === undefined ? undefined : money(outstanding),
    creditUsedPct: recommendedCreditLimit.value > 0 ? creditUsedPct.value : undefined,
  })
})
// The worst of the page's own severities: churn label, health, credit use, and overdue invoices (red where the page already paints them red).
const verdictBrief = computed(() => {
  if (!verdictText.value) return null
  const seen: Severity[] = [normaliseSeverity(churnRisk.value), healthSeverity.value]
  if (recommendedCreditLimit.value > 0) seen.push(creditSeverity.value)
  if ((num('overdue_count') ?? 0) > 0) seen.push('high')
  return { severity: SEVERITY_ORDER.find((s) => seen.includes(s)) ?? 'none', headline: verdictText.value }
})

// Share of the recommended limit already used; 100% or more is over the suggested exposure.
const credit = computed(() => creditUse(num('outstanding_amount') as number | null | undefined, recommendedCreditLimit.value))
const creditUsedPct = computed(() => credit.value.usedPct)
const creditSeverity = computed(() => credit.value.severity)
const CREDIT_FILL = { high: 'bg-neg-fill', medium: 'bg-warn-fill', low: 'bg-accent' } as const
// CLV component scores run 0 to 100; they are scores, not percentages.
const CLV_COMPONENTS = [
  ['Revenue score', 'revenue_score'],
  ['Engagement score', 'engagement_score'],
  ['Longevity score', 'longevity_score'],
  ['Growth score', 'growth_score'],
] as const

onMounted(() => {
  loadCustomerData()
})

watch(customerId, () => {
  loadCustomerData()
})
</script>

<template>
  <div class="ink-fix flex flex-col h-full bg-canvas">
    <!-- Header -->
    <header class="sticky top-0 z-10 flex flex-col items-start gap-3 sm:flex-row sm:items-center sm:justify-between px-6 py-4 bg-card border-b border-outline-gray-1">
      <div class="flex items-center gap-4">
        <Button
          variant="ghost"
          theme="gray"
          :icon="ArrowLeft"
          label="Back to customer intelligence"
          @click="goBack"
        />
        <div>
          <div class="flex items-center gap-3">
            <h1 class="text-xl font-semibold text-ink-gray-9">
              {{ customer?.customer_name || customerId }}
            </h1>
            <span v-if="clvTier !== 'Unknown'" class="text-sm text-ink-gray-7">{{ clvTier }} tier</span>
          </div>
          <p class="text-sm text-ink-gray-6">Customer ID: {{ customerId }}</p>
          <p v-if="revenueBasis === 'net_of_tax'" class="text-sm text-ink-gray-7">
            Lifetime revenue shown net of tax{{ baseCurrency ? ` in ${baseCurrency}` : '' }}
          </p>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-3">
        <Button
          variant="subtle"
          theme="gray"
          :loading="isRefreshing"
          @click="loadCustomerData(true)"
        >
          Refresh
        </Button>
      </div>
    </header>

    <!-- Main Content -->
    <div class="flex flex-1 overflow-hidden">
      <!-- Sidebar Navigation -->
      <aside class="w-64 bg-card border-r border-outline-gray-1 overflow-y-auto">
        <nav class="p-4 space-y-1" aria-label="Customer sections">
          <button
            v-for="section in sections"
            :key="section.id"
            type="button"
            class="flex w-full items-center gap-3 rounded px-3 py-1.5 text-left text-sm transition-colors hover:bg-surface-gray-2"
            :class="activeSection === section.id ? 'bg-surface-gray-2 text-ink-gray-9 font-medium' : 'text-ink-gray-6'"
            :aria-pressed="activeSection === section.id"
            @click="activeSection = section.id"
          >
            <span>{{ section.label }}</span>
          </button>
        </nav>

        <!-- Quick Stats in Sidebar -->
        <div class="p-4 border-t border-outline-gray-1">
          <h2 class="subhead mb-3">Quick stats</h2>
          <div class="space-y-3">
            <div class="flex items-center justify-between">
              <span class="text-sm text-ink-gray-6">Health</span>
              <StatusDot :severity="healthSeverity" :label="`${healthStatus} (${num0(healthScore)})`" />
            </div>
            <div class="flex items-center justify-between">
              <span class="text-sm text-ink-gray-6">Churn risk</span>
              <StatusDot :severity="churnRisk" :label="`${churnRisk} (${pct0(churnScore)})`" />
            </div>
            <div class="flex items-center justify-between">
              <span class="text-sm text-ink-gray-6">RFM segment</span>
              <span class="max-w-[110px] truncate text-sm font-medium text-ink-gray-8" :title="rfmSegment">{{ rfmSegment }}</span>
            </div>
          </div>
        </div>
      </aside>

      <!-- Content Area -->
      <main class="flex-1 overflow-y-auto p-6">
        <!-- Loading State -->
        <div v-if="isLoading" class="flex items-center justify-center h-64">
          <div class="text-center">
            <Spinner class="mx-auto" />
            <p class="mt-4 text-ink-gray-6">Loading customer data...</p>
          </div>
        </div>

        <!-- Error State -->
        <div v-else-if="error" class="flex items-center justify-center h-64">
          <div class="text-center">
            <p class="mt-4 text-ink-gray-9 font-medium">Failed to load customer</p>
            <p class="text-sm text-ink-gray-6 mt-1">{{ error }}</p>
            <Button variant="solid" theme="gray" class="mt-4" @click="loadCustomerData(true)">
              Try again
            </Button>
          </div>
        </div>

        <!-- Content Sections -->
        <div v-else>
          <TabBrief class="mb-6" :brief="verdictBrief" />
          <!-- Profile Section -->
          <div v-if="activeSection === 'profile'" class="space-y-6">
            <p v-if="keyMessage" class="text-base font-medium text-ink-gray-9">{{ keyMessage }}</p>
            <!-- Key Metrics Cards -->
            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              <KpiCard
                label="Lifetime net sales"
                :value="money(totalRevenue)"
                sublabel="Lifetime"
                :loading="!hasData"
                :clickable="true"
                @click="drillDown.open(CUSTOMER_ENDPOINT, 'Invoices', { metric: 'customer_invoices', customer: customerId, bucket: 'all' })"
              />
              <KpiCard
                label="Orders"
                :value="formatNumber(totalOrders)"
                :sublabel="`AOV: ${money(avgOrderValue)}`"
                :loading="!hasData"
                :clickable="true"
                @click="drillDown.open(CUSTOMER_ENDPOINT, 'Invoices', { metric: 'customer_invoices', customer: customerId, bucket: 'all' })"
              />
              <KpiCard
                label="Predicted CLV (12m)"
                :value="money(predictedClv)"
                sublabel="Next 12 months"
                :loading="!hasData"
              />
              <KpiCard
                label="Last purchase"
                :value="fmtDays(daysSincePurchase)"
                sublabel="since last invoice"
                :severity="scoreSeverity(daysSincePurchase, { good: 30, warn: 90, higherIsBetter: false })"
                :loading="!hasData"
              />
            </div>

            <!-- Customer Details -->
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Customer information" :level="2" />
                <div class="space-y-4 mt-4">
                  <div class="flex justify-between items-center py-2 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">Customer group</span>
                    <span class="text-sm font-medium text-ink-gray-8">{{ customer?.customer_group || NO_VALUE }}</span>
                  </div>
                  <div class="flex justify-between items-center py-2 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">Territory</span>
                    <span class="text-sm font-medium text-ink-gray-8">{{ customer?.territory || NO_VALUE }}</span>
                  </div>
                  <div class="flex justify-between items-center py-2 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">Account manager</span>
                    <span class="text-sm font-medium text-ink-gray-8">{{ customer?.account_manager || NO_VALUE }}</span>
                  </div>
                  <div class="flex justify-between items-center py-2 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">Customer since</span>
                    <span class="text-sm font-medium text-ink-gray-8">{{ formatDate(customer?.customer_since as string) }}</span>
                  </div>
                  <div class="flex justify-between items-center py-2">
                    <span class="text-sm text-ink-gray-6">Tenure</span>
                    <span class="text-sm font-medium text-ink-gray-8">{{ fmtDays(num('tenure_days')) }}</span>
                  </div>
                </div>
              </div>

              <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Segmentation" :level="2" />
                <div class="space-y-4 mt-4">
                  <div class="flex justify-between items-center py-2 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">CLV tier</span>
                    <span class="text-sm font-medium text-ink-gray-8">{{ clvTier }}</span>
                  </div>
                  <div class="flex justify-between items-center py-2 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">RFM segment</span>
                    <span class="text-sm font-medium text-ink-gray-8">{{ rfmSegment }}</span>
                  </div>
                  <div class="flex justify-between items-center py-2 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">RFM score</span>
                    <span class="text-sm font-medium text-ink-gray-8">{{ rfmScore }}</span>
                  </div>
                  <div class="flex justify-between items-center py-2 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">Health status</span>
                    <StatusDot :severity="healthSeverity" :label="healthStatus" />
                  </div>
                  <div class="flex justify-between items-center py-2">
                    <span class="text-sm text-ink-gray-6">Churn risk</span>
                    <StatusDot :severity="churnRisk" :label="`${churnRisk} (${pct0(churnScore)})`" />
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Purchases Section -->
          <div v-if="activeSection === 'purchases'" class="space-y-6">
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Monthly net sales and recent invoices" :level="2" />
              <IntelligenceChart v-if="monthlySpendConfig" class="mt-4" :config="monthlySpendConfig" :value-format="moneyCompact" hide-legend label="Net sales per month from recent invoices" />
              <p v-if="spendNote" class="mt-1 text-sm text-ink-gray-7">{{ spendNote }}</p>

              <div v-if="purchaseHistory.length > 0" class="mt-4 overflow-x-auto">
                <List class="list-row-px-3 min-w-[40rem] text-sm" :columns="['minmax(8rem,1.5fr)', '7rem', '8rem', '9rem', '6rem']" aria-label="Purchase history">
                  <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                    <ListHeaderCell>Invoice</ListHeaderCell>
                    <ListHeaderCell>Date</ListHeaderCell>
                    <ListHeaderCell class="justify-end">Invoice total incl. tax</ListHeaderCell>
                    <ListHeaderCell class="justify-end">Outstanding</ListHeaderCell>
                    <ListHeaderCell class="justify-center">Status</ListHeaderCell>
                  </ListHeader>
                  <ListRows :items="purchaseHistory.slice(0, 20)" row-key="invoice_id" v-slot="{ item: purchase }">
                    <ListRow class="cursor-pointer py-3 border-b border-outline-gray-1" role="link" tabindex="0" @click="openInvoices()" @keydown.enter="openInvoices()">
                      <ListCell class="font-medium text-ink-gray-8"><span class="truncate">{{ purchase.invoice_id }}</span></ListCell>
                      <ListCell class="text-ink-gray-6">{{ formatDate(purchase.posting_date as string) }}</ListCell>
                      <ListCell class="justify-end font-medium text-ink-gray-8 tnum">{{ money(purchase.grand_total as number) }}</ListCell>
                      <ListCell class="justify-end tnum">
                        <span :class="(purchase.outstanding_amount as number) > 0 ? 'text-neg font-medium' : 'text-ink-gray-8'">
                          {{ money(purchase.outstanding_amount as number) }}
                        </span>
                      </ListCell>
                      <ListCell class="justify-center">
                        <StatusDot
                          :severity="purchase.payment_status === 'Paid' ? 'low' : purchase.payment_status === 'Overdue' ? 'high' : 'medium'"
                          :label="purchase.payment_status as string"
                        />
                      </ListCell>
                    </ListRow>
                  </ListRows>
                </List>
              </div>

              <div v-else class="mt-4 text-center py-12 text-ink-gray-6">
                <p class="mt-4">No purchase history available: this customer has no submitted invoices.</p>
              </div>
            </div>

            <!-- Purchase Patterns -->
            <div v-if="purchasePatterns" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Purchase patterns" :level="2" />
              <div class="mt-4 grid grid-cols-1 md:grid-cols-3 gap-4">
                <KpiCard
                  label="Average order frequency"
                  :value="purchasePatterns.avg_frequency as string | number | undefined"
                  sublabel="days between orders"
                />
                <KpiCard
                  label="Preferred day"
                  :value="purchasePatterns.preferred_day as string | number | undefined"
                  sublabel="most common purchase day"
                />
                <KpiCard
                  label="Peak month"
                  :value="purchasePatterns.peak_month as string | number | undefined"
                  sublabel="highest spending month"
                />
              </div>
            </div>
          </div>

          <!-- CLV Analysis Section -->
          <div v-if="activeSection === 'clv'" class="space-y-6">
            <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="CLV breakdown" :level="2" />
                <div class="space-y-4 mt-4">
                  <div class="flex justify-between items-center py-3 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">Historical CLV</span>
                    <span class="tnum text-base font-semibold text-ink-gray-9">{{ money(totalRevenue) }}</span>
                  </div>
                  <div class="flex justify-between items-center py-3 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">Predicted 12m CLV</span>
                    <span class="tnum text-base font-semibold text-ink-gray-9">{{ money(predictedClv) }}</span>
                  </div>
                  <div class="flex justify-between items-center py-3 border-b border-outline-gray-1">
                    <span class="text-sm text-ink-gray-6">CLV score</span>
                    <span class="tnum text-base font-semibold text-ink-gray-9">{{ num0(customer?.clv_score) }}</span>
                  </div>
                  <div class="flex justify-between items-center py-3">
                    <span class="text-sm text-ink-gray-6">CLV tier</span>
                    <span class="text-base font-semibold text-ink-gray-9">{{ clvTier }}</span>
                  </div>
                </div>
              </div>

              <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="CLV components, score 0 to 100" :level="2" />
                <div class="space-y-4 mt-4">
                  <div v-for="[label, key] in CLV_COMPONENTS" :key="key">
                    <div class="flex justify-between text-sm mb-1">
                      <span class="text-ink-gray-7">{{ label }}</span>
                      <span class="tnum font-medium text-ink-gray-9">{{ num0(customer?.[key]) }}</span>
                    </div>
                    <div v-if="num(key) !== undefined" class="w-full bg-surface-gray-2 rounded-full h-2">
                      <div
                        class="bg-accent rounded-full h-2"
                        :style="{ width: `${Math.min(100, Math.max(0, num(key) ?? 0))}%` }"
                        :aria-label="`${label}: ${num0(customer?.[key])} out of 100`"
                        role="img"
                      />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Recommendations Section -->
          <div v-if="activeSection === 'recommendations'" class="space-y-6">
            <!-- Next Best Actions -->
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Next best actions" :level="2" />
              <div v-if="nextBestActions.length > 0">
                <List class="list-row-px-3 mt-4 text-sm" :columns="nextBestActionsColumns" aria-label="Next best actions">
                  <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                    <ListHeaderCell>Priority</ListHeaderCell>
                    <ListHeaderCell>Action</ListHeaderCell>
                    <ListHeaderCell>Why</ListHeaderCell>
                    <ListHeaderCell>Suggestion</ListHeaderCell>
                  </ListHeader>
                  <ListRows :items="nextBestActions" row-key="action" v-slot="{ item: row }">
                    <ListRow class="items-start py-3 border-b border-outline-gray-1">
                      <ListCell>
                        <StatusDot
                          v-if="row.priority"
                          :severity="String(row.priority).toLowerCase()"
                          :label="String(row.priority)"
                        />
                      </ListCell>
                      <ListCell class="font-medium text-ink-gray-8"><span>{{ actionLabel(row.action as string) }}</span></ListCell>
                      <ListCell class="text-ink-gray-7"><span class="whitespace-normal">{{ (row.description as string) || NO_VALUE }}</span></ListCell>
                      <ListCell class="text-ink-gray-9"><span class="whitespace-normal">{{ (row.suggestion as string) || NO_VALUE }}</span></ListCell>
                    </ListRow>
                  </ListRows>
                </List>
              </div>
              <div v-else class="mt-4 text-center py-12 text-ink-gray-6">
                <p class="mt-4">No actions recommended at this time: no rule flagged this customer.</p>
              </div>
            </div>

            <!-- Cross-sell Recommendations -->
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Cross-sell recommendations" :level="2" />
              <div class="mt-4">
                <List v-if="crossSellRecommendations.length > 0" class="list-row-px-3 text-sm" :columns="crossSellColumns" aria-label="Cross-sell recommendations">
                  <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                    <ListHeaderCell>Item code</ListHeaderCell>
                    <ListHeaderCell>Item name</ListHeaderCell>
                    <ListHeaderCell class="justify-end">Confidence</ListHeaderCell>
                    <ListHeaderCell>Reason</ListHeaderCell>
                  </ListHeader>
                  <ListRows :items="crossSellRecommendations" row-key="item_code" v-slot="{ item: rec }">
                    <ListRow class="py-2 border-b border-outline-gray-1">
                      <ListCell class="text-ink-gray-8"><span class="truncate">{{ rec.item_code }}</span></ListCell>
                      <ListCell class="text-ink-gray-8"><span class="truncate">{{ rec.item_name }}</span></ListCell>
                      <ListCell class="justify-end text-ink-gray-7 tnum">{{ fmtPct(asNumber(rec.confidence) === undefined ? undefined : (rec.confidence as number) * 100, 0) }}</ListCell>
                      <ListCell class="text-ink-gray-7"><span class="truncate">{{ (rec.reason as string) || 'Purchase history' }}</span></ListCell>
                    </ListRow>
                  </ListRows>
                </List>
                <div v-else class="text-center py-12 text-ink-gray-6">
                  <p class="mt-4">No cross-sell recommendations available: no item pairing was returned for this customer.</p>
                </div>
              </div>
            </div>
          </div>

          <!-- Risk Assessment Section -->
          <div v-if="activeSection === 'risk'" class="space-y-6">
            <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
              <!-- Churn Risk -->
              <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Churn risk assessment" :level="2" />
                <div class="text-center py-6">
                  <div
                    :class="['inline-flex items-center justify-center w-24 h-24 rounded-full bg-surface-gray-2 text-2xl font-semibold text-ink-gray-9']"
                    :aria-label="severityAria('Churn Risk', churnRisk, pct0(churnScore))"
                    role="img"
                  >
                    {{ pct0(churnScore) }}
                  </div>
                  <div class="mt-4 flex justify-center text-lg font-semibold">
                    <StatusDot :severity="churnRisk" :label="`${churnRisk} risk`" />
                  </div>
                </div>
                <div class="mt-4 space-y-3">
                  <div class="flex justify-between items-center text-sm">
                    <span class="text-ink-gray-6">Frequency trend</span>
                    <span :class="['font-medium', deltaInk(customer?.frequency_trend as number)]">
                      {{ trend1(customer?.frequency_trend) }}
                    </span>
                  </div>
                  <div class="flex justify-between items-center text-sm">
                    <span class="text-ink-gray-6">Value trend</span>
                    <span :class="['font-medium', deltaInk(customer?.value_trend as number)]">
                      {{ trend1(customer?.value_trend) }}
                    </span>
                  </div>
                </div>
              </div>

              <!-- Health Score -->
              <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Health score" :level="2" />
                <div class="text-center py-6">
                  <div
                    :class="['inline-flex items-center justify-center w-24 h-24 rounded-full bg-surface-gray-2 text-2xl font-semibold text-ink-gray-9']"
                    :aria-label="severityAria('Health score', healthSeverity, num0(healthScore))"
                    role="img"
                  >
                    {{ num0(healthScore) }}
                  </div>
                  <div class="mt-4 flex justify-center text-lg font-semibold">
                    <StatusDot :severity="healthSeverity" :label="healthStatus" />
                  </div>
                </div>
                <div class="mt-4">
                  <div class="flex justify-between text-sm text-ink-gray-6 mb-2">
                    <span>Health components</span>
                    <span>Score</span>
                  </div>
                  <div class="space-y-2">
                    <div v-for="(comp, label) in {
                      Revenue: customer?.revenue_score,
                      Engagement: customer?.engagement_score,
                      Payment: customer?.payment_score,
                      Longevity: customer?.longevity_score,
                      Growth: customer?.growth_score,
                    }" :key="label" class="flex justify-between items-center">
                      <span class="text-sm text-ink-gray-7">{{ label }}</span>
                      <div class="flex items-center gap-2">
                        <div class="w-20 bg-surface-gray-2 rounded-full h-1.5">
                          <div v-if="asNumber(comp) !== undefined"
                            class="bg-surface-gray-5 rounded-full h-1.5"
                            :style="{ width: `${Math.min(100, Math.max(0, asNumber(comp) ?? 0))}%` }"
                            :aria-label="`${label}: ${num0(comp)}`"
                            role="img"
                          />
                        </div>
                        <span class="tnum w-8 text-right text-sm font-medium text-ink-gray-7">
                          {{ num0(comp) }}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- Payment Behavior -->
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Payment behavior" :level="2" />
              <div class="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-4">
                <KpiCard
                  label="Average days to pay"
                  :value="fmtDays(asNumber(customer?.avg_days_to_pay))"
                  :severity="scoreSeverity(customer?.avg_days_to_pay as number, { good: 30, warn: 60, higherIsBetter: false })"
                />
                <KpiCard
                  label="Outstanding amount"
                  :value="money(customer?.outstanding_amount as number)"
                  :severity="(customer?.outstanding_amount as number) > 0 ? 'high' : undefined"
                  :clickable="true"
                  @click="drillDown.open(CUSTOMER_ENDPOINT, 'Outstanding invoices', { metric: 'customer_invoices', customer: customerId, bucket: 'outstanding' })"
                />
                <KpiCard
                  label="Payment score"
                  :percent="customer?.payment_score == null ? null : Math.round(customer?.payment_score as number)"
                  :severity="scoreSeverity(customer?.payment_score as number, { good: 75, warn: 50 })"
                />
                <KpiCard
                  label="Overdue invoices"
                  :value="asNumber(customer?.overdue_count)"
                  :severity="(customer?.overdue_count as number) > 0 ? 'high' : undefined"
                  :clickable="true"
                  @click="drillDown.open(CUSTOMER_ENDPOINT, 'Overdue invoices', { metric: 'customer_invoices', customer: customerId, bucket: 'overdue' })"
                />
              </div>

              <!-- Recommended Credit Limit -->
              <div v-if="recommendedCreditLimit > 0" class="mt-6 pt-6 border-t border-outline-gray-1">
                <SectionHeader variant="caption" title="Recommended credit limit"
                  hint="Suggested exposure ceiling from demand and repayment risk" :level="3" />
                <dl class="mt-4 divide-y divide-outline-gray-1">
                  <div class="grid gap-x-4 gap-y-1 py-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,2fr)] sm:items-baseline">
                    <dt class="text-sm font-medium text-ink-gray-7">Outstanding</dt>
                    <dd class="tnum text-lg font-semibold text-ink-gray-9">{{ money(num('outstanding_amount')) }}</dd>
                    <dd class="text-sm"><StatusDot :severity="creditSeverity" :label="`${creditUsedPct}% of the limit used`" /></dd>
                  </div>
                  <div class="grid gap-x-4 gap-y-1 py-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,2fr)] sm:items-baseline">
                    <dt class="text-sm font-medium text-ink-gray-7">Recommended limit</dt>
                    <dd class="tnum text-lg font-semibold text-ink-gray-9">{{ money(recommendedCreditLimit) }}</dd>
                    <dd class="text-sm text-ink-gray-6">{{ currentCreditLimit > 0 ? `ERPNext limit ${money(currentCreditLimit)}` : 'No limit set in ERPNext' }}</dd>
                  </div>
                  <div class="grid gap-x-4 gap-y-1 py-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,2fr)] sm:items-baseline">
                    <dt class="text-sm font-medium text-ink-gray-7">{{ creditHeadroom !== undefined && creditHeadroom < 0 ? 'Over the limit by' : 'Headroom' }}</dt>
                    <dd class="tnum text-lg font-semibold" :class="creditHeadroom !== undefined && creditHeadroom < 0 ? 'text-neg' : 'text-ink-gray-9'">{{ creditHeadroom === undefined ? NO_VALUE : money(Math.abs(creditHeadroom)) }}</dd>
                    <dd class="text-sm text-ink-gray-6">Limit minus outstanding</dd>
                  </div>
                </dl>
                <div class="mt-4">
                  <div class="relative h-3 rounded-full bg-surface-gray-2" role="img" :aria-label="`${creditUsedPct}% of the recommended limit used`">
                    <div class="h-full rounded-full" :class="CREDIT_FILL[creditSeverity]" :style="{ width: `${Math.min(100, creditUsedPct)}%` }" />
                    <span class="absolute inset-y-0 left-[80%] w-px bg-surface-gray-5" aria-hidden="true" />
                  </div>
                  <div class="relative mt-1 h-5 text-sm text-ink-gray-6" aria-hidden="true">
                    <span class="absolute left-0">0</span>
                    <span class="absolute left-[80%] -translate-x-1/2">80% watch</span>
                    <span class="absolute right-0">100% limit</span>
                  </div>
                </div>
                <div class="mt-4 border-t border-outline-gray-1 pt-4">
                  <p class="text-sm font-medium text-ink-gray-8">How the limit is worked out</p>
                  <dl class="mt-3 divide-y divide-outline-gray-1 text-sm">
                    <div class="flex items-baseline justify-between gap-4 py-2">
                      <dt class="text-ink-gray-6">Expected monthly sales</dt>
                      <dd class="tnum font-semibold text-ink-gray-9">~{{ creditRunRate }}</dd>
                    </div>
                    <div class="flex items-baseline justify-between gap-4 py-2">
                      <dt class="text-ink-gray-6">Times credit terms, {{ creditDays }} days{{ creditDaysSet ? '' : ' (default, none set)' }}</dt>
                      <dd class="tnum font-semibold text-ink-gray-9">{{ creditMonths }} months</dd>
                    </div>
                    <div class="flex items-baseline justify-between gap-4 py-2">
                      <dt class="text-ink-gray-6">Times repayment factor</dt>
                      <dd class="tnum font-semibold text-ink-gray-9">{{ creditFactor ?? NO_VALUE }}</dd>
                    </div>
                    <div class="flex items-baseline justify-between gap-4 py-2">
                      <dt class="text-ink-gray-6">Recommended limit, rounded</dt>
                      <dd class="tnum font-semibold text-ink-gray-9">{{ money(recommendedCreditLimit) }}</dd>
                    </div>
                  </dl>
                  <p class="mt-3 text-sm text-ink-gray-6">
                    The factor falls with {{ creditFactorNote }}. A suggestion for the credit team, not applied to ERPNext.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
        <p v-if="hasData" class="mt-6 text-sm text-ink-gray-7">{{ sourceNote }}</p>
      </main>
    </div>

    <!-- AI Chat Button -->
    <!--
      "Customer", not "Customer 360": the server has no agent registered under
      the latter, so `get_agent_for_dashboard` threw "No agent available" and the
      chat was dead here. Verified against the live endpoint. "Customer" is the
      exact match for a per-customer profile and returns real quick actions.
    -->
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
