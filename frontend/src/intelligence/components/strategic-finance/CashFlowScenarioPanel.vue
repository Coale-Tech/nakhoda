<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between">
      <SectionHeader variant="caption" title="What-if scenarios" :hint="`Balances in ${currency}, compact; ΔBase is the change from the base case`" :level="3" />
      <div class="flex items-center gap-2">
        <Select
          v-model="filterType"
          :options="filterOptions"
        />
        <Button
          variant="ghost"
          class="shrink-0"
          label="Toggle scenarios panel"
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
    </div>

    <div v-if="expanded" class="space-y-4">
      <div class="grid grid-cols-3 gap-3 divide-x divide-outline-gray-1">
        <div class="text-center">
          <p class="text-sm text-ink-gray-7">Base ending balance</p>
          <p class="text-lg font-semibold text-ink-gray-9">{{ fmtCompact(scenarios?.base_ending_balance ?? null) }}</p>
        </div>
        <div class="text-center">
          <p class="text-sm text-ink-gray-7">Base minimum balance</p>
          <p
            class="text-lg font-semibold"
            :class="isBelowThreshold(scenarios?.base_min_balance) ? 'text-neg' : 'text-ink-gray-9'"
          >
            {{ fmtCompact(scenarios?.base_min_balance ?? null) }}
          </p>
        </div>
        <div class="text-center">
          <p class="text-sm text-ink-gray-7">Minimum cash threshold</p>
          <p class="text-lg font-semibold text-ink-gray-9">{{ fmtCompact(scenarios?.threshold ?? null) }}</p>
        </div>
      </div>

      <div class="overflow-hidden">
        <ScrollX label="What-if scenarios">
        <List
          :columns="['minmax(14rem,1fr)', '5rem', '6rem', '6rem', '6rem', '5rem', '6rem']"
          class="list-row-px-3 w-full min-w-[56rem] text-sm"
          aria-label="What-if scenarios"
        >
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Scenario</ListHeaderCell>
            <ListHeaderCell class="justify-center">Type</ListHeaderCell>
            <ListHeaderCell class="justify-end">ΔBase</ListHeaderCell>
            <ListHeaderCell class="justify-end">Ending balance</ListHeaderCell>
            <ListHeaderCell class="justify-end">Minimum balance</ListHeaderCell>
            <ListHeaderCell class="justify-center">Risk</ListHeaderCell>
            <ListHeaderCell class="justify-center">Weeks below</ListHeaderCell>
          </ListHeader>
          <ListRows :items="filteredScenarios" row-key="id">
            <template #default="{ item: row, value }">
              <ListRow
                :value="value"
                class="min-h-14 py-2"
                :class="selectedScenario?.id === row.id ? 'bg-surface-gray-2 outline outline-2 outline-offset-[-2px] outline-outline-gray-3' : ''"
                :aria-selected="selectedScenario?.id === row.id"
                @click="selectRow(row)"
              >
                <ListCell>
                  <div class="flex min-w-0 items-center gap-2">
                    <div class="min-w-0">
                      <p class="font-medium text-ink-gray-9 text-sm truncate">{{ row.name }}</p>
                      <p class="text-sm text-ink-gray-7 truncate">{{ row.description }}</p>
                    </div>
                  </div>
                </ListCell>

                <ListCell class="justify-center">
                  <Badge :label="row.type" theme="gray" variant="subtle" size="sm" />
                </ListCell>

                <ListCell class="justify-end">
                  <span class="font-bold text-sm tabular-nums" :class="deltaInk(row.impact)">
                    {{ row.impact >= 0 ? '+' : '' }}{{ fmtCompact(row.impact) }}
                  </span>
                </ListCell>

                <ListCell class="justify-end">
                  <span class="font-medium text-ink-gray-9 text-sm tabular-nums">{{ fmtCompact(row.ending_balance) }}</span>
                </ListCell>

                <ListCell class="justify-end">
                  <span
                    class="font-medium text-sm tabular-nums"
                    :class="isBelowThreshold(row.min_balance) ? 'text-neg' : 'text-ink-gray-9'"
                  >
                    {{ fmtCompact(row.min_balance) }}
                  </span>
                </ListCell>

                <ListCell class="justify-center">
                  <Badge v-bind="severityBadge(riskToSeverity(row.risk_level))" size="sm" />
                </ListCell>

                <ListCell class="justify-center">
                  <span
                    class="text-sm tabular-nums"
                    :class="row.weeks_below_threshold > 0 ? 'text-neg' : 'text-ink-gray-7'"
                  >
                    {{ row.weeks_below_threshold ?? NO_VALUE }}
                  </span>
                </ListCell>
              </ListRow>
            </template>
          </ListRows>
        </List>
        </ScrollX>

        <div v-if="!filteredScenarios.length" class="p-8 text-center">
          <p class="text-sm text-ink-gray-7">No scenarios available</p>
        </div>
      </div>

      <div
        v-if="selectedScenario"
        class="border-t border-outline-gray-1 pt-4"
      >
        <div class="flex items-center justify-between mb-3">
          <h4 class="font-medium text-sm text-ink-gray-8">{{ selectedScenario.name }}</h4>
          <Button
            variant="ghost"
            :icon="X"
            label="Close scenario detail"
            @click="selectedScenario = null"
          />
        </div>

        <IntelligenceChart class="h-40" hide-legend :config="detailChartConfig(selectedScenario)" :value-format="fmtCompact" />

        <div class="mt-3 pt-3 border-t border-outline-gray-1 grid grid-cols-3 gap-4 text-center">
          <div>
            <p class="text-sm text-ink-gray-7">ΔBase</p>
            <p class="font-semibold" :class="deltaInk(selectedScenario.impact)">
              {{ selectedScenario.impact >= 0 ? '+' : '' }}{{ fmtCompact(selectedScenario.impact) }}
            </p>
          </div>
          <div>
            <p class="text-sm text-ink-gray-7">Minimum balance</p>
            <p
              class="font-semibold"
              :class="isBelowThreshold(selectedScenario.min_balance) ? 'text-neg' : 'text-ink-gray-9'"
            >
              {{ fmtCompact(selectedScenario.min_balance) }}
            </p>
          </div>
          <div>
            <p class="text-sm text-ink-gray-7">Weeks at risk</p>
            <p
              class="font-semibold"
              :class="selectedScenario.weeks_below_threshold > 0 ? 'text-neg' : 'text-ink-gray-9'"
            >
              {{ selectedScenario.weeks_below_threshold ?? NO_VALUE }}
            </p>
          </div>
        </div>
      </div>

      <div v-if="scenarios?.quick_actions?.length" class="space-y-2">
        <h4 class="font-medium text-sm text-ink-gray-8">Recommended actions</h4>
        <div class="divide-y divide-outline-gray-1">
          <div
            v-for="(action, idx) in scenarios.quick_actions"
            :key="idx"
            class="py-3"
          >
            <div class="flex items-center justify-between mb-1">
              <span class="font-medium text-sm text-ink-gray-9">{{ action.action }}</span>
              <Badge
                v-bind="severityBadge(riskToSeverity(action.priority))"
                size="sm"
              />
            </div>
            <p class="text-sm text-ink-gray-7">{{ action.description }}</p>
            <p class="text-sm text-ink-gray-7 mt-1">Potential impact: {{ fmtCompact(action.potential_impact) }}</p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { fmtCompact, NO_VALUE } from '../../utils/format'
import { ref, computed } from 'vue'
import { Badge, Button, Select } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import ScrollX from '../financial/ScrollX.vue'
import { ChevronDown, X } from 'lucide-vue-next'
import IntelligenceChart from '../IntelligenceChart.vue'
import SectionHeader from '../SectionHeader.vue'
import { useCurrency } from '../../composables/useCurrency'
import { deltaInk, severityBadge, type Severity } from '../../utils/status'

interface ScenarioRow {
  id: string
  name: string
  description: string
  type: string
  icon: string
  impact: number
  ending_balance: number
  min_balance: number
  risk_level: string
  weeks_below_threshold: number
}

interface QuickAction {
  action: string
  description: string
  priority: string
  potential_impact: number
}

interface Props {
  scenarios: {
    base_ending_balance: number
    base_min_balance: number
    threshold: number
    scenarios: ScenarioRow[]
    quick_actions: QuickAction[]
  } | null | undefined
}

const props = defineProps<Props>()

const expanded = ref(false)
const selectedScenario = ref<ScenarioRow | null>(null)
const filterType = ref('all')

const filterOptions = [
  { label: 'All types', value: 'all' },
  { label: 'Risks', value: 'risk' },
  { label: 'Opportunities', value: 'opportunity' },
  { label: 'Decisions', value: 'decision' },
]

const filteredScenarios = computed<ScenarioRow[]>(() => {
  const scenarios = props.scenarios?.scenarios || []
  if (filterType.value === 'all') return scenarios
  return scenarios.filter((s) => s.type === filterType.value)
})

const selectRow = (row: ScenarioRow) => {
  selectedScenario.value = selectedScenario.value?.id === row.id ? null : row
}

const currency = useCurrency('')

// Base and the selected scenario as FC columns on one zero-based scale; negatives extend below zero.
const detailChartConfig = (row: ScenarioRow) => ({
  title: '',
  data: [
    { case: 'Base', 'Ending balance': props.scenarios?.base_ending_balance ?? null },
    { case: row.name, 'Ending balance': row.ending_balance },
  ],
  xAxis: { key: 'case', type: 'category' as const },
  yAxis: { title: `Ending balance, ${currency.value}` },
  series: [{ name: 'Ending balance', type: 'bar' as const, scenario: 'FC' as const }],
})

/** Map a risk level string to a Severity for Badge rendering. */
const riskToSeverity = (level: string | undefined): Severity => {
  switch (level) {
    case 'critical': return 'critical'
    case 'high': return 'high'
    case 'medium': return 'medium'
    case 'low': return 'low'
    default: return 'none'
  }
}

// No threshold set means nothing to be below: never colour a balance against an implied 0.
const isBelowThreshold = (balance: number | null | undefined): boolean => {
  const limit = props.scenarios?.threshold
  return limit != null && balance != null && balance < limit
}
</script>
