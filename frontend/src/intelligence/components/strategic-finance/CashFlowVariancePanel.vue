<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between">
      <SectionHeader variant="caption" title="Variance review" :hint="`ΔFC: actual less forecast, in ${currency}, compact; forecast accuracy below 75% is flagged`" :level="3" />
      <Button
        variant="ghost"
        label="Toggle variance panel"
        :aria-expanded="String(expanded)"
        @click="expanded = !expanded"
      >
        <template #icon>
          <ChevronDown
            :class="[
              'h-5 w-5 text-ink-gray-5 transition-transform motion-reduce:transition-none',
              expanded ? 'rotate-180' : '',
            ]"
          />
        </template>
      </Button>
    </div>

    <div v-if="expanded">
      <div v-if="!variance?.has_variance_data" class="py-6 text-center">
        <p class="text-sm text-ink-gray-7">No variance data available yet</p>
        <p class="text-sm text-ink-gray-7">Variance data will appear after weeks with actual vs forecast comparisons</p>
      </div>

      <template v-else>
        <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div class="min-w-0">
            <div class="flex items-center gap-2 mb-1">
              <span class="text-sm text-ink-gray-7">Inflow accuracy</span>
            </div>
            <p
              class="text-2xl font-semibold"
              :class="variance.summary?.inflow_forecast_accuracy != null && variance.summary.inflow_forecast_accuracy < 75 ? 'text-neg' : 'text-ink-gray-9'"
            >
              {{ variance.summary?.inflow_forecast_accuracy != null ? `${variance.summary.inflow_forecast_accuracy}%` : '-' }}
            </p>
          </div>

          <div class="min-w-0">
            <div class="flex items-center gap-2 mb-1">
              <span class="text-sm text-ink-gray-7">Outflow accuracy</span>
            </div>
            <p
              class="text-2xl font-semibold"
              :class="variance.summary?.outflow_forecast_accuracy != null && variance.summary.outflow_forecast_accuracy < 75 ? 'text-neg' : 'text-ink-gray-9'"
            >
              {{ variance.summary?.outflow_forecast_accuracy != null ? `${variance.summary.outflow_forecast_accuracy}%` : '-' }}
            </p>
          </div>

          <div class="min-w-0">
            <div class="flex items-center gap-2 mb-1">
              <span class="text-sm text-ink-gray-7">Net variance</span>
            </div>
            <p
              class="text-2xl font-semibold"
              :class="deltaInk(variance.summary?.total_net_variance)"
            >
              {{ variance.summary?.total_net_variance == null ? NO_VALUE : `${variance.summary.total_net_variance >= 0 ? '+' : ''}${fmtCompact(variance.summary.total_net_variance)}` }}
            </p>
          </div>

          <div class="min-w-0">
            <div class="flex items-center gap-2 mb-1">
              <span class="text-sm text-ink-gray-7">Weeks analyzed</span>
            </div>
            <p class="text-2xl font-semibold text-ink-gray-9">
              {{ variance.weeks_analyzed ?? NO_VALUE }}
            </p>
          </div>
        </div>

        <div v-if="variance.insights?.length" class="space-y-2">
          <h4 class="font-medium text-sm text-ink-gray-8 flex items-center gap-2">
            Key insights
          </h4>
          <div class="divide-y divide-outline-gray-1">
            <div
              v-for="(insight, idx) in variance.insights"
              :key="idx"
              class="py-3"
            >
              <div class="flex items-center gap-2 mb-1">
                <span class="font-medium text-sm text-ink-gray-9">{{ insight.title }}</span>
                <Badge
                  :label="insight.category"
                  theme="gray"
                  variant="subtle"
                  size="sm"
                />
              </div>
              <p class="text-sm text-ink-gray-7">{{ insight.description }}</p>
              <p class="text-sm text-ink-gray-7 mt-1 flex items-center gap-1">
                {{ insight.recommendation }}
              </p>
            </div>
          </div>
        </div>

        <div v-if="variance.weekly_details?.length" class="overflow-x-auto">
          <h4 class="font-medium text-sm text-ink-gray-8 mb-2 flex items-center gap-2">
            Weekly variance details
          </h4>
          <List
            :columns="['minmax(0,1fr)', 'minmax(0,1fr)', '4.5rem', 'minmax(0,1fr)', '4.5rem', 'minmax(0,1fr)']"
            class="list-row-px-3 w-full min-w-[36rem] text-sm"
            aria-label="Weekly variance details"
          >
            <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
              <ListHeaderCell>Week</ListHeaderCell>
              <ListHeaderCell class="justify-end">ΔFC inflows</ListHeaderCell>
              <ListHeaderCell class="justify-end">ΔFC %</ListHeaderCell>
              <ListHeaderCell class="justify-end">ΔFC outflows</ListHeaderCell>
              <ListHeaderCell class="justify-end">ΔFC %</ListHeaderCell>
              <ListHeaderCell class="justify-end">ΔFC net</ListHeaderCell>
            </ListHeader>
            <ListRows :items="variance.weekly_details" row-key="week_number">
              <template #default="{ item: week, value }">
                <ListRow :value="value" class="min-h-10 py-1.5">
                  <ListCell class="font-medium text-ink-gray-9">
                    {{ week.week_label }}
                  </ListCell>
                  <ListCell class="justify-end tabular-nums" :class="deltaInk(week.inflow_variance)">
                    {{ week.inflow_variance >= 0 ? '+' : '' }}{{ fmtCompact(week.inflow_variance) }}
                  </ListCell>
                  <ListCell class="justify-end text-sm tabular-nums" :class="deltaInk(week.inflow_variance_pct)">
                    {{ week.inflow_variance_pct >= 0 ? '+' : '' }}{{ week.inflow_variance_pct }}%
                  </ListCell>
                  <!-- outflow variance: negative actual variance is good (spent less than forecast) -->
                  <ListCell class="justify-end tabular-nums" :class="deltaInk(-week.outflow_variance)">
                    {{ week.outflow_variance >= 0 ? '+' : '' }}{{ fmtCompact(week.outflow_variance) }}
                  </ListCell>
                  <ListCell class="justify-end text-sm tabular-nums" :class="deltaInk(-week.outflow_variance_pct)">
                    {{ week.outflow_variance_pct >= 0 ? '+' : '' }}{{ week.outflow_variance_pct }}%
                  </ListCell>
                  <ListCell class="justify-end font-medium tabular-nums" :class="deltaInk(week.net_variance)">
                    {{ week.net_variance >= 0 ? '+' : '' }}{{ fmtCompact(week.net_variance) }}
                  </ListCell>
                </ListRow>
              </template>
            </ListRows>
            <ListRow class="min-h-10 bg-surface-gray-1 py-1.5 font-medium">
              <ListCell class="text-ink-gray-8">Total</ListCell>
              <ListCell class="justify-end tabular-nums" :class="deltaInk(variance.summary?.total_inflow_variance)">
                {{ variance.summary?.total_inflow_variance == null ? NO_VALUE : `${variance.summary.total_inflow_variance >= 0 ? '+' : ''}${fmtCompact(variance.summary.total_inflow_variance)}` }}
              </ListCell>
              <ListCell />
              <ListCell class="justify-end tabular-nums" :class="deltaInk(-(variance.summary?.total_outflow_variance || 0))">
                {{ variance.summary?.total_outflow_variance == null ? NO_VALUE : `${variance.summary.total_outflow_variance >= 0 ? '+' : ''}${fmtCompact(variance.summary.total_outflow_variance)}` }}
              </ListCell>
              <ListCell />
              <ListCell class="justify-end tabular-nums" :class="deltaInk(variance.summary?.total_net_variance)">
                {{ variance.summary?.total_net_variance == null ? NO_VALUE : `${variance.summary.total_net_variance >= 0 ? '+' : ''}${fmtCompact(variance.summary.total_net_variance)}` }}
              </ListCell>
            </ListRow>
          </List>
        </div>

        <div class="min-w-0">
          <h4 class="font-medium text-sm text-ink-gray-8 mb-3">Net variance by week (ΔFC)</h4>
          <IntelligenceChart class="h-48" hide-legend :config="trendConfig" :value-format="fmtCompact" />
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { fmtCompact, NO_VALUE } from '../../utils/format'
import { ref, computed } from 'vue'
import { Badge, Button } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { ChevronDown } from 'lucide-vue-next'
import IntelligenceChart from '../IntelligenceChart.vue'
import SectionHeader from '../SectionHeader.vue'
import { useCurrency } from '../../composables/useCurrency'
import { deltaInk } from '../../utils/status'

interface Props {
  variance: {
    has_variance_data: boolean
    weeks_analyzed: number
    summary?: {
      inflow_forecast_accuracy: number
      outflow_forecast_accuracy: number
      total_net_variance: number
      total_inflow_variance: number
      total_outflow_variance: number
    }
    insights?: Array<{
      type: string
      title: string
      category: string
      description: string
      recommendation: string
    }>
    weekly_details?: Array<{
      week_number: number
      week_label: string
      inflow_variance: number
      inflow_variance_pct: number
      outflow_variance: number
      outflow_variance_pct: number
      net_variance: number
    }>
  } | null | undefined
}

const props = defineProps<Props>()

const expanded = ref(false)

const currency = useCurrency('')

// Net variance per week as signed columns from a zero baseline, full week labels, value labels on the marks.
const trendConfig = computed(() => ({
  title: '',
  data: (props.variance?.weekly_details ?? []).map((w) => ({ week: w.week_label, 'Net variance': w.net_variance })),
  xAxis: { key: 'week', type: 'category' as const },
  yAxis: { title: currency.value },
  series: [{ name: 'Net variance', type: 'bar' as const, variance: 'up-good' as const }],
}))
</script>
