<!--
  Cost Structure Benchmarks.

  Salary, fixed cost, and five named opex categories (Marketing, Training &
  Development, Incentives/Increment/Appraisal, Rent, Electricity) graded
  good/moderate/risky against the ideal/risky thresholds an admin sets in
  Insights Settings, each with a plain-English recommended action. Below
  that, a linear-trend forecast of total monthly expenses.

  A card whose `value` is `null` (e.g. Gross Profit ratios when no COGS
  accounts have posted this period) is named in one "No data" line instead
  of a card, never a fabricated figure: `cost_ratios.py:_build_card`
  guarantees the same.
-->
<template>
  <div class="space-y-6">
    <div v-if="!data" class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
      <KpiCard v-for="i in 5" :key="i" label="..." value="" :loading="true" />
    </div>

    <template v-else>
      <StatStrip :items="stripItems" :currency="currency" />

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader
          variant="caption"
          title="Cost ratios against ideal and risky thresholds"
          hint="Thresholds set in Insights Settings; one bar scale per unit"
          :level="2"
        >
          <template #actions>
            <button
              v-if="data.figures.fixed_cost != null"
              type="button"
              class="rounded text-sm font-medium text-accent-strong underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
              @click="drillDown.open(finEndpoint, 'Fixed costs', { metric: 'cost_structure_accounts' })"
            >View fixed cost accounts</button>
          </template>
        </SectionHeader>
        <div class="mt-4 grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
          <div v-for="card in gradedCards" :key="card.key" class="min-w-0">
            <div class="flex flex-wrap items-start justify-between gap-2">
              <p class="text-sm font-semibold text-ink-gray-9">{{ card.name }}</p>
              <StatusDot :severity="costStatusSeverity(card.status)" :label="statusLabel(card.status)" class="shrink-0 text-sm" />
            </div>
            <p class="tnum text-2xl font-semibold text-ink-gray-9 mt-1">{{ formatCardValue(card) }}</p>

            <!-- Actual bar and ideal marker on one scale per unit; the status is the word beside the card title, not the fill. -->
            <div
              class="mt-3 h-2 bg-surface-gray-2 overflow-hidden relative"
              :aria-label="`${card.name}: ${statusLabel(card.status)} (${formatCardValue(card)})`"
              role="img"
            >
              <div
                class="absolute top-0 bottom-0 w-0.5 bg-surface-gray-9 z-10"
                :style="{ left: `${idealMarkerPct(card)}%` }"
              />
              <div
                class="h-full bg-accent"
                :style="{ width: `${actualBarPct(card)}%` }"
              />
            </div>
            <p class="tnum mt-1 text-sm text-ink-gray-6">
              Ideal {{ formatThreshold(card, card.ideal) }}; risky {{ formatThreshold(card, card.risky) }}
            </p>

            <p class="text-sm text-ink-gray-7 mt-3">{{ card.recommendation }}</p>
          </div>
        </div>
        <!-- A card with no value is a caption, not a half-empty card repeated once per ratio. -->
        <p v-if="emptyCards.length" class="mt-4 text-sm text-ink-gray-7">
          No data this period for {{ emptyCards.map((c) => c.name.toLowerCase()).join(' and ') }}: nothing is posted against their accounts.
        </p>
      </div>

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader
          variant="caption"
          title="Monthly expenses, AC and FC"
          :hint="currency"
          :level="2"
        />
        <template v-if="forecast?.status === 'success'">
          <IntelligenceChart
            v-if="forecastChartConfig"
            class="mt-4 h-80"
            :config="forecastChartConfig"
            :value-format="(v) => formatMoney(v, currency, { compact: true })"
          />
          <dl v-if="forecast.forecast?.length" class="mt-4 flex flex-wrap gap-x-10 gap-y-3 text-sm">
            <div v-for="pt in forecast.forecast" :key="pt.month">
              <dt class="text-ink-gray-7">{{ formatPeriod(pt.month) }}</dt>
              <dd class="tnum text-base font-semibold text-ink-gray-9">{{ formatMoney(pt.projected_amount, currency, { compact: true }) }}</dd>
            </div>
          </dl>
          <p class="mt-3 text-sm text-ink-gray-7">
            {{ forecast.note }} Trend: <span class="font-medium">{{ forecast.trend_direction }}</span>,
            {{ formatMoney(forecast.monthly_change, currency) }}/month.
          </p>
        </template>
        <div v-else class="mt-4 text-center py-8 text-ink-gray-7">
          {{ forecast?.message || 'Not enough expense history yet to forecast.' }}
        </div>
      </div>

      <TabSource
        :sources="['ERPNext General Ledger (expense accounts)']"
        footnote="Ratios are for the selected period; thresholds come from Insights Settings."
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import StatusDot from '../StatusDot.vue'
import TabSource from '../financial/TabSource.vue'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import SectionHeader from '../SectionHeader.vue'
import KpiCard from '../KpiCard.vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import type { Severity } from '../../utils/status'
import { fmtPct, formatCount, formatMoney, NO_VALUE } from '../../utils/format'
import { formatPeriod } from '../financial/format'

import type { useDrillDown } from '../../composables/useDrillDown'
import type { CostStructureData, CostRatioCard, CostRatioStatus, ExpenseForecastData } from './types'
const props = defineProps<{
  data: CostStructureData | null | undefined
  forecast?: ExpenseForecastData | null
  currency: string
  finEndpoint: string
  drillDown: ReturnType<typeof useDrillDown>
}>()

const gradedCards = computed(() => (props.data?.ratio_cards ?? []).filter((c) => c.value !== null))
const emptyCards = computed(() => (props.data?.ratio_cards ?? []).filter((c) => c.value === null))

function costStatusSeverity(status: CostRatioStatus): Severity {
  if (status === 'good') return 'low'
  if (status === 'moderate') return 'medium'
  if (status === 'risky') return 'high'
  return 'none'
}

function statusLabel(status: CostRatioStatus): string {
  if (status === 'good') return 'Good'
  if (status === 'moderate') return 'Moderate'
  if (status === 'risky') return 'Risky'
  return 'No data'
}

/** Revenue, gross profit and net profit carry the two steps between them as sublabels. */
const stripItems = computed<StatItem[]>(() => {
  const f = props.data?.figures
  if (!f) return []
  const rev = Number(f.revenue)
  const gp = f.gross_profit == null ? null : Number(f.gross_profit)
  const np = Number(f.net_profit)
  return [
    { label: 'Revenue', amount: f.revenue, sublabel: 'Income in the general ledger' },
    {
      label: 'Gross profit',
      amount: f.gross_profit ?? undefined,
      sublabel: gp !== null && rev ? `Cost of sales ${formatMoney(rev - gp, props.currency)}` : undefined,
      tone: gp !== null && gp < 0 ? 'neg' : undefined,
    },
    {
      label: 'Net profit',
      amount: f.net_profit,
      sublabel: gp !== null ? `After expenses of ${formatMoney(gp - np, props.currency)}` : undefined,
      tone: np < 0 ? 'neg' : undefined,
    },
    { label: 'Salary cost', amount: f.salary_cost },
    { label: 'Fixed cost', amount: f.fixed_cost },
  ]
})

function formatCardValue(card: CostRatioCard): string {
  if (card.value === null) return NO_VALUE
  return card.unit === '%' ? fmtPct(card.value) : `${formatCount(card.value, { decimals: 2 })}x`
}

function formatThreshold(card: CostRatioCard, v: number): string {
  return card.unit === '%' ? fmtPct(v) : `${formatCount(v, { decimals: 2 })}x`
}

/** One scale per unit family (percent or multiple), so a bar compares across the cards of its family. */
const familyMax = computed(() => {
  const max: Record<string, number> = {}
  for (const c of props.data?.ratio_cards ?? []) {
    max[c.unit] = Math.max(max[c.unit] ?? 0, Math.abs(c.value ?? 0), c.ideal, c.risky)
  }
  return max
})

function barMax(card: CostRatioCard): number {
  return (familyMax.value[card.unit] || 1) * 1.1
}

function actualBarPct(card: CostRatioCard): number {
  if (card.value === null) return 0
  return (Math.abs(card.value) / barMax(card)) * 100
}

function idealMarkerPct(card: CostRatioCard): number {
  return (card.ideal / barMax(card)) * 100
}

/** Monthly expenses are absolute amounts: AC columns for history, FC hatched columns for the projection, one axis. */
const forecastChartConfig = computed(() => {
  if (!props.forecast || props.forecast.status !== 'success') return null
  const history = props.forecast.history || []
  const forecast = props.forecast.forecast || []

  const rows: { period: string; AC?: number; FC?: number }[] = history.map((h) => ({
    period: formatPeriod(h.month),
    AC: h.amount,
  }))
  forecast.forEach((f) => {
    rows.push({ period: formatPeriod(f.month), FC: f.projected_amount })
  })

  return {
    title: '',
    data: rows,
    xAxis: { key: 'period', type: 'category' as const },
    yAxis: { title: props.currency },
    stacked: true,
    series: [
      { name: 'AC', type: 'bar' as const, scenario: 'AC' as const, stackName: 'expenses' },
      { name: 'FC', type: 'bar' as const, scenario: 'FC' as const, stackName: 'expenses' },
    ],
  }
})
</script>
