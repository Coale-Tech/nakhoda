<template>
  <section
    class="presentation-slide flex flex-col bg-card text-ink-gray-9"
    :class="fullscreen ? 'min-h-screen p-8' : 'min-h-[25rem] rounded-lg border border-outline-gray-1 p-6'"
  >
    <header :class="slide.type === 'title' ? 'pt-12' : ''">
      <p v-if="slide.key_message" class="max-w-4xl text-xl font-medium leading-snug text-ink-gray-9">
        {{ slide.key_message }}
      </p>
      <h1 v-if="slide.type === 'title'" class="mt-4 text-4xl font-semibold text-ink-gray-9">
        {{ slide.content.title }}
      </h1>
      <h2 v-else class="mt-3 text-2xl font-semibold text-ink-gray-9">
        {{ slide.content.title || slide.type }}
      </h2>
      <p v-if="slide.type !== 'title' && slide.byline" class="tnum mt-1 text-sm text-ink-gray-7">{{ slide.byline }}</p>
    </header>

    <div class="mt-6 flex-1">
      <div v-if="slide.type === 'title'" class="space-y-1 text-lg text-ink-gray-8">
        <p>{{ slide.content.subtitle }}</p>
        <p>{{ slide.content.company }}</p>
        <p class="tnum">{{ slide.content.period }}</p>
      </div>

      <ol v-else-if="slide.type === 'agenda'" class="space-y-2 text-lg text-ink-gray-9">
        <li v-for="item in slide.content.items" :key="item.number" class="flex gap-3">
          <span class="tnum w-8 text-ink-gray-7">{{ item.number }}</span>
          <span>{{ item.title }}</span>
        </li>
      </ol>

      <dl v-else-if="slide.type === 'situation'" class="max-w-4xl space-y-4">
        <div v-for="row in slide.content.rows" :key="row.label" class="grid grid-cols-[7rem_1fr] gap-4">
          <dt class="font-medium text-ink-gray-9">{{ row.label }}</dt>
          <dd class="text-ink-gray-8">{{ row.text }}</dd>
        </div>
      </dl>

      <div
        v-else-if="slide.type === 'overview' && slide.content.layout === 'metrics_grid'"
        class="grid grid-cols-2 gap-6 lg:grid-cols-3"
      >
        <div v-for="metric in slide.content.metrics" :key="metric.key || metric.label" class="space-y-1 border-t border-outline-gray-2 pt-3">
          <p class="text-sm text-ink-gray-7">{{ metric.label }}</p>
          <p class="tnum text-2xl font-semibold text-ink-gray-9">{{ metric.formatted_value }}</p>
          <template v-if="metric.formatted_target">
            <p class="tnum text-sm text-ink-gray-7">Target {{ metric.formatted_target }}, ΔPL {{ metric.formatted_variance }}</p>
            <StatusDot :severity="ragSeverity(metric.rag)" readiness class="text-sm" />
          </template>
        </div>
      </div>

      <IntelligenceChart v-else-if="slide.type === 'chart' && chartConfig" kind="axis" :config="chartConfig" :class="fullscreen ? 'h-[26rem]' : 'h-72'" />
      <p v-else-if="slide.type === 'chart'" class="text-sm text-ink-gray-7">No figures for this period.</p>

      <div v-else-if="slide.type === 'table' && slide.content.table_data" class="overflow-hidden rounded-lg border border-outline-gray-1">
        <List :aria-label="slide.content.title || 'Table'" class="list-row-px-6" :columns="tableColumns">
          <ListHeader class="h-12 bg-surface-gray-1 text-sm font-medium">
            <ListHeaderCell
              v-for="(header, i) in slide.content.table_data.headers"
              :key="header"
              class="text-ink-gray-9"
              :class="alignClass(i)"
            >
              {{ header }}
            </ListHeaderCell>
          </ListHeader>
          <ListRows :items="slide.content.table_data.rows" :row-key="(_row: unknown, index: number) => index">
            <template #default="{ item: row }">
              <ListRow>
                <ListCell
                  v-for="(cell, cellIndex) in row"
                  :key="cellIndex"
                  class="tnum py-3 text-sm text-ink-gray-9"
                  :class="alignClass(cellIndex)"
                >
                  <span class="truncate">{{ cell }}</span>
                </ListCell>
              </ListRow>
            </template>
          </ListRows>
        </List>
      </div>

      <div v-else-if="slide.type === 'decisions'">
        <p v-if="!slide.content.decisions?.length" class="text-ink-gray-8">{{ slide.content.empty_text }}</p>
        <List v-else :aria-label="slide.content.title || 'Decisions'" class="list-row-px-6" :columns="decisionColumns">
          <ListHeader class="h-12 bg-surface-gray-1 text-sm font-medium">
            <ListHeaderCell v-for="header in decisionHeaders" :key="header" class="text-ink-gray-9">{{ header }}</ListHeaderCell>
          </ListHeader>
          <ListRows :items="slide.content.decisions" :row-key="(_row: unknown, index: number) => index">
            <template #default="{ item: row }">
              <ListRow>
                <ListCell class="py-3 text-sm text-ink-gray-9"><span class="whitespace-normal">{{ row.what }}</span></ListCell>
                <ListCell class="py-3 text-sm text-ink-gray-8"><span class="whitespace-normal">{{ row.basis }}</span></ListCell>
                <ListCell class="py-3 text-sm text-ink-gray-8"><span class="whitespace-normal">{{ row.owner }}</span></ListCell>
                <ListCell class="tnum py-3 text-sm text-ink-gray-8"><span class="whitespace-normal">{{ row.due }}</span></ListCell>
              </ListRow>
            </template>
          </ListRows>
        </List>
      </div>
    </div>

    <footer class="slide-footer mt-8 space-y-1 text-sm text-ink-gray-7">
      <p v-if="slide.content.footnote">{{ slide.content.footnote }}</p>
      <p v-if="slide.sources?.length" class="tnum">
        Source: {{ slide.sources.join('; ') }}.<template v-if="slide.retrieved"> Retrieved {{ formatDateTime(slide.retrieved) }}.</template>
      </p>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import StatusDot from '../components/StatusDot.vue'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { ragSeverity } from '../utils/status'
import { formatDateTime } from '../utils/format'
import { presentationChartConfig } from '../utils/presentationChart'
import type { AxisChartConfig, SeriesConfig } from '../utils/chartConfig'
import IntelligenceChart from '../components/IntelligenceChart.vue'

interface ChartDataset {
  label?: string
  scenario?: SeriesConfig['scenario']
  variance?: SeriesConfig['variance']
}

const props = defineProps({
  slide: {
    type: Object,
    required: true
  },
  fullscreen: {
    type: Boolean,
    default: false
  }
})

const decisionHeaders = ['Decision', 'Basis', 'Owner', 'Date']
const decisionColumns = ['minmax(0,2fr)', 'minmax(0,2fr)', 'minmax(0,1fr)', 'minmax(0,1fr)']

/** One equal, shrinkable track per header; the slide's column count is data-driven. */
const tableColumns = computed(() =>
  (props.slide?.content?.table_data?.headers ?? []).map(() => 'minmax(0,1fr)'),
)

/** Numeric columns are right-aligned so digits line up. The server names them in `table_data.align`. */
function alignClass(i: number): string {
  return props.slide?.content?.table_data?.align?.[i] === 'right' ? 'justify-end text-right' : ''
}

/**
 * Transposition lives in `presentationChart.ts`, where it is unit-tested. The scenario
 * (plan, actual) and variance flags the server puts on a dataset are re-attached here by
 * series name, with the reference line, so the chart follows the IBCS notation.
 */
const chartConfig = computed<AxisChartConfig | null>(() => {
  const content = props.slide?.content
  const base = presentationChartConfig(content?.chart_data, content?.chart_type)
  if (!base) return null
  const datasets: ChartDataset[] = content?.chart_data?.datasets ?? []
  const byName = new Map(datasets.map((d) => [String(d.label), d]))
  return {
    ...base,
    series: base.series.map((s) => {
      const d = byName.get(s.name)
      return {
        ...s,
        ...(d?.scenario ? { scenario: d.scenario } : {}),
        ...(d?.variance ? { variance: d.variance } : {}),
        ...(content?.annotate ? { annotate: content.annotate } : {}),
      }
    }),
    ...(content?.reference ? { reference: content.reference } : {}),
  }
})
</script>

<style scoped>
@media print {
  .presentation-slide {
    page-break-inside: avoid;
    margin-bottom: 2rem;
  }
}
</style>
