<!--
  Customers by territory as a ranked horizontal bar chart. A shaded map encodes a count by
  area, so a large, thinly populated region outweighs a small, dense one; sorted bars
  compare the values directly. World view lists countries; India lists its states, with
  city territories counted under their parent state.
-->
<script setup lang="ts">
import { computed, ref } from "vue"
import IntelligenceChart from "./IntelligenceChart.vue"
import ShowAllToggle from "./ShowAllToggle.vue"
import { formatCount } from "../utils/format"

interface GeoDataPoint {
  name: string
  value: number
}

interface UnmappedEntry {
  territory: string
  value: number
}

const props = defineProps<{
  worldData: GeoDataPoint[]
  indiaData: GeoDataPoint[]
  unmapped?: UnmappedEntry[]
  metric: string
  initialView?: "world" | "india"
}>()

const currentView = ref(props.initialView || "world")
const expanded = ref(false)
const TOP_N = 10
const ROW_PX = 28

const ranked = computed(() =>
  [...(currentView.value === "india" ? props.indiaData : props.worldData)]
    .filter((d) => Number(d.value) > 0)
    .sort((a, b) => b.value - a.value)
)
const shown = computed(() => (expanded.value ? ranked.value : ranked.value.slice(0, TOP_N)))
const hasIndia = computed(() => props.worldData.some((d) => d.name === "India" && d.value > 0))

const config = computed(() => ({
  data: shown.value.map((d) => ({ region: d.name, [props.metric]: d.value })),
  title: "",
  xAxis: { key: "region", type: "category" as const },
  yAxis: { title: "", yMin: 0 },
  swapXY: true,
  series: [{ name: props.metric, type: "bar" as const, scenario: "AC" as const, showDataLabels: true }],
}))

const sortedUnmapped = computed(() =>
  [...(props.unmapped ?? [])].sort((a, b) => (Number(b.value) || 0) - (Number(a.value) || 0))
)
</script>

<template>
  <div class="flex flex-col">
    <div class="flex items-center justify-between gap-2 pb-3">
      <h3 class="text-sm font-medium text-ink-gray-8">
        {{ metric }} by {{ currentView === "india" ? "Indian state" : "country" }}, ranked<template v-if="!expanded && ranked.length > TOP_N">; top {{ TOP_N }} of {{ ranked.length }}</template>
      </h3>
      <button
        v-if="currentView === 'india'"
        type="button"
        class="rounded bg-surface-gray-2 px-2 py-1 text-sm font-medium text-ink-gray-7 hover:bg-surface-gray-3"
        @click="currentView = 'world'; expanded = false"
      >
        World view
      </button>
      <button
        v-else-if="hasIndia"
        type="button"
        class="rounded bg-surface-gray-2 px-2 py-1 text-sm font-medium text-ink-gray-7 hover:bg-surface-gray-3"
        @click="currentView = 'india'; expanded = false"
      >
        India by state
      </button>
    </div>
    <IntelligenceChart
      v-if="shown.length"
      :config="config"
      hide-legend
      :label="`${metric} by ${currentView === 'india' ? 'Indian state' : 'country'}, ranked`"
      :style="{ height: `${Math.max(300, shown.length * ROW_PX)}px` }"
    />
    <p v-else class="py-10 text-center text-sm text-ink-gray-6">No customer in this period has a territory, so there is nothing to rank.</p>
    <ShowAllToggle :total="ranked.length" :expanded="expanded" @toggle="expanded = !expanded" />
    <div v-if="sortedUnmapped.length" class="border-t border-outline-gray-1 pt-3">
      <p class="mb-1 text-sm font-medium text-ink-gray-7">
        Without a parent territory ({{ sortedUnmapped.length }})
      </p>
      <ul class="grid gap-x-6 gap-y-1 sm:grid-cols-2">
        <li
          v-for="item in sortedUnmapped.slice(0, expanded ? undefined : TOP_N)"
          :key="item.territory"
          class="flex items-center justify-between gap-2 text-sm text-ink-gray-7"
        >
          <span class="truncate">{{ item.territory }}</span>
          <span class="tnum shrink-0">{{ formatCount(item.value) }}</span>
        </li>
      </ul>
    </div>
  </div>
</template>
