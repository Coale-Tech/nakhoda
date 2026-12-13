<!--
  Capital Planning: Asset Schedule & Forecasts: no drill-down.

  Capital expenditure, depreciation, and asset-age forecasts are modelled and
  planned figures without direct GL transaction rows. A drill-down to account
  detail would not resolve the planning logic.
-->
<template>
  <div class="space-y-6">
    <StatStrip v-if="data" :items="stripItems" :currency="currency" />

    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader
        variant="caption"
        title="Net book value by asset category"
        :hint="`${currency}; registered assets only, largest first; share of total in %`"
        :level="2"
      />
      <div v-if="categories.length" class="space-y-4 mt-4">
        <div v-for="category in categories" :key="category.category">
          <div class="flex justify-between mb-1 gap-3">
            <span class="text-sm font-medium text-ink-gray-7">
              {{ category.category }}
              <span class="text-ink-gray-5 font-normal">({{ category.asset_count }})</span>
            </span>
            <span class="text-sm text-ink-gray-6 tnum">
              {{ formatMoney(category.net_value, currency, { compact: true }) }} ({{ fmtPct(category.share) }})
            </span>
          </div>
          <!-- One grey fill on a 0-100% track: the length is the share, the category is the label. -->
          <div
            class="h-3 bg-surface-gray-2 overflow-hidden"
            :aria-label="`${category.category}: ${fmtPct(category.share)} of net book value`"
            role="img"
          >
            <div class="h-full bg-accent" :style="{ width: `${category.share}%` }"></div>
          </div>
        </div>
      </div>
      <div v-else class="text-center py-8 text-ink-gray-6 mt-4">No asset data available</div>
    </div>

    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader variant="caption" title="Largest registered assets" :hint="`${currency}; gross and net value`" :level="2" />
      <div v-if="data?.top_assets?.length" class="overflow-x-auto mt-4">
        <List
          :columns="['minmax(0,1.5fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', '7rem']"
          class="list-row-px-3 w-full min-w-[40rem]"
          aria-label="Top assets"
        >
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Asset</ListHeaderCell>
            <ListHeaderCell>Category</ListHeaderCell>
            <ListHeaderCell class="justify-end">Gross value</ListHeaderCell>
            <ListHeaderCell class="justify-end">Net value</ListHeaderCell>
            <ListHeaderCell class="justify-center">Status</ListHeaderCell>
          </ListHeader>
          <ListRows :items="data.top_assets" row-key="name">
            <template #default="{ item: asset, value }">
              <ListRow :value="value" class="min-h-10 py-1.5">
                <ListCell class="text-sm font-medium text-ink-gray-9"><span class="truncate">{{ asset.asset_name || asset.name }}</span></ListCell>
                <ListCell class="text-sm text-ink-gray-6"><span class="truncate">{{ asset.category || NO_VALUE }}</span></ListCell>
                <ListCell class="justify-end text-sm text-ink-gray-6 tnum">{{ formatMoney(asset.gross_value, currency, { compact: true }) }}</ListCell>
                <ListCell class="justify-end text-sm text-ink-gray-6 tnum">{{ formatMoney(asset.net_value, currency, { compact: true }) }}</ListCell>
                <ListCell class="justify-center text-sm text-ink-gray-6">{{ asset.status || NO_VALUE }}</ListCell>
              </ListRow>
            </template>
          </ListRows>
          <ListRow v-if="ledgerOnlyGap !== null" class="min-h-10 bg-surface-gray-1 py-1.5">
            <ListCell class="col-span-2 text-sm font-medium text-ink-gray-9">Ledger-only assets (not in the Asset register)</ListCell>
            <ListCell class="justify-end text-sm font-medium text-ink-gray-9 tnum">{{ formatMoney(ledgerOnlyGap, currency, { compact: true }) }}</ListCell>
            <ListCell class="justify-end text-sm text-ink-gray-6">{{ NO_VALUE }}</ListCell>
            <ListCell class="justify-center text-sm text-ink-gray-6">Gap</ListCell>
          </ListRow>
        </List>
      </div>
      <div v-else class="text-center py-8 text-ink-gray-6 mt-4">No assets recorded</div>
    </div>

    <div v-if="data" class="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Scheduled depreciation by month, next 12 months" :hint="`${currency}; FC from the asset depreciation schedules`" :level="2" />
        <template v-if="data.upcoming_depreciation?.length">
          <IntelligenceChart class="mt-4 h-72" hide-legend :config="depreciationChartConfig" :value-format="(v) => formatMoney(v, currency, { compact: true })" />
          <table class="sr-only">
            <caption>Scheduled depreciation by month</caption>
            <tbody>
              <tr v-for="row in data.upcoming_depreciation" :key="row.period">
                <th scope="row">{{ row.period }}</th>
                <td>{{ formatMoney(row.amount, currency) }}</td>
              </tr>
            </tbody>
          </table>
        </template>
        <p v-else class="mt-3 text-sm text-ink-gray-7">No depreciation is scheduled for the next 12 months.</p>
      </div>
      <div v-if="data.ytd_capex != null" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Capex, year to date and prior year" :hint="`${currency}; AC and PY`" :level="2" />
        <IntelligenceChart class="mt-4 h-72" :config="capexChartConfig" :value-format="(v) => formatMoney(v, currency, { compact: true })" />
      </div>
    </div>

    <TabSource
      :sources="['Asset register', 'Depreciation Schedule', 'ERPNext General Ledger (Fixed Asset and Accumulated Depreciation accounts)']"
      footnote="Headline figures come from the ledger; categories and largest assets from the Asset register."
    />

  </div>
</template>

<script setup lang="ts">
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { computed } from 'vue'
import { useCurrency } from '../../composables/useCurrency'
import { fmtPct, formatMoney, NO_VALUE } from '../../utils/format'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import SectionHeader from '../SectionHeader.vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import TabSource from '../financial/TabSource.vue'
import type { CapitalPlanningData } from './types'

const props = defineProps<{ data?: CapitalPlanningData }>()

const currency = useCurrency('')

// The server reports 0 (not null) when there is no prior-year base, so a delta
// is only meaningful when prior-year CAPEX is positive.
const capexDelta = computed(() =>
  (props.data?.prior_year_capex ?? 0) > 0 ? (props.data?.capex_change_pct ?? null) : null,
)

const stripItems = computed<StatItem[]>(() => {
  const d = props.data
  const delta = capexDelta.value
  return [
    {
      label: 'Net book value',
      amount: d?.total_net_assets,
      sublabel: d?.asset_count != null ? `${d.asset_count} registered assets` : undefined,
    },
    { label: 'Gross asset value', amount: d?.total_gross_assets },
    { label: 'Accumulated depreciation', amount: d?.total_accumulated_depreciation },
    {
      label: 'Year to date capex',
      amount: d?.ytd_capex,
      delta,
      deltaBasis: 'PY',
      neutral: true,
    },
  ]
})

// Share of total net book value, for the category bars, largest first.
const categories = computed(() => {
  const rows = props.data?.category_summary ?? []
  const total = rows.reduce((sum, r) => sum + (r.net_value || 0), 0)
  return rows
    .map((r) => ({ ...r, share: total > 0 ? ((r.net_value || 0) / total) * 100 : 0 }))
    .sort((a, b) => b.net_value - a.net_value)
})

// Scheduled depreciation is forward-looking: FC columns, time on the horizontal axis.
const depreciationChartConfig = computed(() => ({
  title: '',
  data: (props.data?.upcoming_depreciation ?? []).map((r) => ({ month: r.period, Depreciation: r.amount })),
  xAxis: { key: 'month', type: 'category' as const },
  yAxis: { title: currency.value },
  series: [{ name: 'Depreciation', type: 'bar' as const, scenario: 'FC' as const }],
}))

const capexChartConfig = computed(() => ({
  title: '',
  data: [{ measure: 'Capex', AC: props.data?.ytd_capex ?? undefined, PY: props.data?.prior_year_capex ?? undefined }],
  xAxis: { key: 'measure', type: 'category' as const },
  yAxis: { title: currency.value },
  series: [
    { name: 'AC', type: 'bar' as const, scenario: 'AC' as const },
    { name: 'PY', type: 'bar' as const, scenario: 'PY' as const },
  ],
}))

/** Gross assets on the ledger that have no Asset record, or null when the register covers them. */
const ledgerOnlyGap = computed(() => {
  const gap = (props.data?.total_gross_assets ?? 0) - (props.data?.register_gross_assets ?? 0)
  return gap > 1 ? gap : null
})


</script>
