<script setup lang="ts">
defineOptions({ name: 'LeadWinProbability' })
/**
 * Win probability for open leads, and historical win rate by source.
 *
 * Lives on Marketing & CRM rather than the Machine Learning page. A lead score
 * is only useful next to the pipeline it scores; the ML page keeps what has
 * nowhere else to live -- whether each model is trained, on what, and how well.
 *
 * Self-fetching, so the host only has to mount it. Mount it behind `v-if` on
 * the tab: the request should not go out for a tab nobody opened.
 */
import { computed } from 'vue'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import SectionHeader from './SectionHeader.vue'
import InsightBanner from './InsightBanner.vue'
import type { Brief } from './TabBrief.vue'
import TabActions from './TabActions.vue'
import StatStrip, { type StatItem } from './StatStrip.vue'
import { fmtDays, fmtInt, fmtPct } from '../utils/format'

interface ScoredLead {
  lead: string
  lead_name: string
  status: string
  source: string
  territory: string
  age_days: number
  win_probability: number
  band: 'High' | 'Medium' | 'Low'
}
interface SourceRate {
  source: string
  closed: number
  won: number
  win_rate: number
}

const leads = useIntelligenceDashboard<Record<string, unknown>>({
  url: 'nakhoda.api.intelligence.model_ops.lead_conversion',
  cache: 'ml-lead-conversion',
})

const brief = computed(() => leads.data.value?.brief as Brief | undefined)
const training = computed(() => (leads.data.value?.training ?? {}) as Record<string, number>)
const topLeads = computed<ScoredLead[]>(
  () => (leads.data.value?.top_open_leads ?? []) as ScoredLead[],
)
const bySource = computed<SourceRate[]>(() => (leads.data.value?.by_source ?? []) as SourceRate[])
/** Same floor as the Marketing channel table: a rate on fewer closed leads than this is shown grey. */
const MIN_CLOSED_LEADS = 50
const lowSample = (closed: number) => closed < MIN_CLOSED_LEADS
const strip = computed<StatItem[]>(() => [
  { label: 'Closed leads learned from', value: training.value.closed_total ?? null, sublabel: training.value.months_back ? `created in last ${training.value.months_back} months` : undefined },
  { label: 'Won', value: training.value.won ?? null },
  { label: 'Lost', value: training.value.lost ?? null },
  { label: 'Open leads scored', value: training.value.open_scored ?? null, sublabel: 'highest-ranked only' },
  { label: 'Overall win rate', percent: (leads.data.value?.conversion_rate as number | undefined) ?? null },
])
const asOf = computed(() => leads.data.value?.generated_at as string | undefined)
const state = computed(() => leads.data.value?.status as string | undefined)

</script>

<template>
  <section>
    <p v-if="leads.error.value" class="text-sm text-neg">{{ leads.error.value }}</p>
    <p v-else-if="state && state !== 'success'" class="text-sm text-ink-gray-7">
      {{ (leads.data.value?.message as string) || 'Not trained yet.' }}
    </p>

    <template v-else-if="leads.hasData.value">
      <div class="space-y-5">
        <InsightBanner :brief="brief" :as-of="asOf" />
        <StatStrip :items="strip" />
        <TabActions :actions="brief?.actions" />
      </div>

      <div class="grid grid-cols-1 xl:grid-cols-2 gap-6 mt-4">
        <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <SectionHeader title="Highest-probability open leads, forecast" variant="caption" :level="2" />
          <List aria-label="Highest-probability open leads" class="list-row-px-4 mt-4 text-sm" :columns="['minmax(0,1fr)', 'minmax(0,8rem)', 'minmax(7rem,1fr)']">
            <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
              <ListHeaderCell>Lead</ListHeaderCell>
              <ListHeaderCell>Source</ListHeaderCell>
              <ListHeaderCell>Win probability, forecast</ListHeaderCell>
            </ListHeader>
            <ListRows :items="topLeads.slice(0, 12)" row-key="lead">
              <template #default="{ item: lead }">
                <ListRow>
                  <ListCell class="py-2">
                    <div class="min-w-0">
                      <p class="truncate text-ink-gray-9">{{ lead.lead_name }}</p>
                      <p class="truncate text-sm text-ink-gray-7">
                        {{ lead.territory }} · {{ fmtDays(lead.age_days) }} old
                      </p>
                    </div>
                  </ListCell>
                  <ListCell class="py-2 text-ink-gray-7">
                    <span class="truncate">{{ lead.source || 'No source' }}</span>
                  </ListCell>
                  <ListCell class="tnum gap-2 py-2 font-medium text-ink-gray-9">
                    <span class="relative h-3 min-w-0 flex-1 bg-surface-gray-1"><span class="absolute inset-y-0 left-0 bg-accent" :style="{ width: `${Math.max(0, Math.min(100, lead.win_probability))}%` }" /></span>
                    <span class="w-10 shrink-0 text-right">{{ fmtPct(lead.win_probability, 0) }}</span>
                  </ListCell>
                </ListRow>
              </template>
            </ListRows>
          </List>
        </div>

        <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <SectionHeader title="Historical win rate by source, actual, % of closed leads" variant="caption" :level="2" />
          <List aria-label="Historical win rate by source" class="list-row-px-4 mt-4 text-sm" :columns="['minmax(0,1fr)', '5rem', '4rem', 'minmax(8rem,1.4fr)']">
            <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
              <ListHeaderCell>Source</ListHeaderCell>
              <ListHeaderCell class="justify-end">Closed (n)</ListHeaderCell>
              <ListHeaderCell class="justify-end">Won</ListHeaderCell>
              <ListHeaderCell>Win rate</ListHeaderCell>
            </ListHeader>
            <ListRows :items="bySource" row-key="source">
              <template #default="{ item: row }">
                <ListRow>
                  <ListCell class="py-2 text-ink-gray-9">
                    <span class="truncate">{{ row.source || 'No source' }}</span>
                  </ListCell>
                  <ListCell class="tnum justify-end py-2 text-ink-gray-7">
                    {{ fmtInt(row.closed) }}
                  </ListCell>
                  <ListCell class="tnum justify-end py-2 text-ink-gray-7">
                    {{ fmtInt(row.won) }}
                  </ListCell>
                  <ListCell class="tnum gap-2 py-2 font-medium" :class="lowSample(row.closed) ? 'text-ink-gray-7' : 'text-ink-gray-9'" :title="lowSample(row.closed) ? `n = ${row.closed}, below ${MIN_CLOSED_LEADS} closed leads: indicative` : undefined">
                    <span class="relative h-3 min-w-0 flex-1 bg-surface-gray-1"><span class="absolute inset-y-0 left-0" :class="lowSample(row.closed) ? 'bg-surface-gray-3' : 'bg-accent'" :style="{ width: `${Math.max(0, Math.min(100, row.win_rate))}%` }" /></span>
                    <span class="w-12 shrink-0 text-right">{{ fmtPct(row.win_rate, 1) }}</span>
                  </ListCell>
                </ListRow>
              </template>
            </ListRows>
          </List>
        </div>
      </div>
      <p class="mt-4 text-sm text-ink-gray-7">Source: ERPNext Lead (status and source). Win probability (forecast) is a model score for open leads; win rate (actual) is won over closed leads. Rates on fewer than {{ MIN_CLOSED_LEADS }} closed leads (n) are grey and indicative.</p>
    </template>
  </section>
</template>
