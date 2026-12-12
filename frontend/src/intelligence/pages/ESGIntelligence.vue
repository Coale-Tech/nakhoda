<script setup lang="ts">
defineOptions({ name: 'ESGIntelligence' })
import { ref, computed } from 'vue'
import { Tabs } from 'frappe-ui'
import { Leaf } from 'lucide-vue-next'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { useRoute } from 'vue-router'
import RefreshButton from '../components/RefreshButton.vue'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import { prioritySeverity, type Severity } from '../utils/status'
import { formatDate, formatPercent, formatCount, NO_VALUE } from '../utils/format'
import { dashboardTitle } from '../helpers/dashboards'
import { useDrillDown } from '../composables/useDrillDown'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import InsightBanner from '../components/InsightBanner.vue'
import AttentionList, { type AttentionItem } from '../components/AttentionList.vue'
import SectionHeader from '../components/SectionHeader.vue'
import StatusDot from '../components/StatusDot.vue'
import type { Brief } from '../components/TabBrief.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'

interface EsgScore {
  overall_score?: number
  environmental_score?: number
  social_score?: number
  governance_score?: number
  rating?: string
  rating_description?: string
}

interface GreenInitiativeRow {
  name: string
  status: string
  progress_pct?: number
  target_completion?: string
  expected_impact?: string
}

interface EnvironmentalMetrics {
  energy_consumption?: { renewable_energy_pct?: number }
  waste_management?: { recycled_waste_pct?: number }
  water_usage?: { water_recycled_pct?: number }
  green_initiatives?: GreenInitiativeRow[]
}

interface SocialMetrics {
  employee_wellbeing?: {
    employee_satisfaction_score?: number
    work_life_balance_score?: number
    wellness_program_enrollment?: number
  }
  diversity_inclusion?: {
    inclusion_index?: number
    diverse_hiring_pct?: number
    diversity_training_completion?: number
  }
  community_involvement?: {
    volunteer_participation_pct?: number
    local_supplier_spend_pct?: number
    community_partnerships?: number
  }
  health_safety?: {
    safety_culture_index?: number
    safety_training_completion_pct?: number
    workplace_inspection_score?: number
    lost_time_injury_rate?: number
  }
}

interface GovernanceScoreBlock {
  ethics_score?: number
  transparency_score?: number
  risk_score?: number
}

interface EsgRecommendationRow {
  recommendation?: string
  title?: string
  priority?: string
  category?: string
  impact?: string
  timeframe?: string
}

/** Top-level shape returned by nakhoda.api.intelligence.esg.get_esg_overview. */
interface EsgPayload {
  environmental_metrics?: EnvironmentalMetrics
  social_metrics?: SocialMetrics
  governance_metrics?: { governance_score?: GovernanceScoreBlock }
  esg_score?: EsgScore
  carbon_footprint?: { total_emissions_tco2?: number }
  recommendations?: EsgRecommendationRow[]
  generated_at?: string
  company?: string
  period_start?: string
  period_end?: string
}

const route = useRoute()
const ESG_ENDPOINT = 'nakhoda.api.intelligence.esg.get_esg_detail'
const drillDown = useDrillDown()

const {
  data,
  loading,
  refreshing,
  error,
  isPermissionError,
  warming,
  notImplemented,
  notImplementedMessage,
  hasData,
  reload,
  retry,
} = useIntelligenceDashboard<EsgPayload>({
  url: 'nakhoda.api.intelligence.esg.get_esg_overview',
  cache: 'esg-intelligence',
})

/** The empty-state verdict: the backend's own words, never a score. */
const unavailableBrief = computed<Brief>(() => ({
  severity: 'none',
  headline: 'ESG scoring is not connected to source records yet',
  details: [{ label: 'Status', text: notImplementedMessage.value || 'ESG intelligence is not yet backed by real data.' }],
}))

// ─── Available: scores, pillars and recommendations ───

const tabIndex = ref(0)
const tabs = [
  { label: 'Overview', value: 0 },
  { label: 'Environmental', value: 1 },
  { label: 'Social', value: 2 },
  { label: 'Governance', value: 3 },
  { label: 'Recommendations', value: 4 },
]

const esgScore = computed((): EsgScore => data.value?.esg_score ?? {})
const emissions = computed(() => data.value?.carbon_footprint?.total_emissions_tco2)
const env = computed((): EnvironmentalMetrics => data.value?.environmental_metrics ?? {})
const social = computed((): SocialMetrics => data.value?.social_metrics ?? {})
const governanceScore = computed((): GovernanceScoreBlock => data.value?.governance_metrics?.governance_score ?? {})
const greenInitiatives = computed(() => env.value.green_initiatives ?? [])
const recommendations = computed((): (EsgRecommendationRow & { key: string })[] =>
  (data.value?.recommendations ?? []).map((rec, index) => ({ ...rec, key: `r${index}` })))

/** A bar on a 0-100 scale; `target` is the threshold the page states, drawn as a tick instead of a status colour. */
interface BarRow { label: string; value: number | undefined; text: string; target?: number }
const bar = (label: string, value: number | undefined, target: number, text?: string): BarRow =>
  ({ label, value, target, text: text ?? formatCount(value) })

/** A score on its own scale, printed with that scale: 4.4 of 5, never rounded to 4/5. */
const onScale = (value: number | undefined, max: number) =>
  value == null ? NO_VALUE : `${formatCount(value, { decimals: 1 })} of ${max}`

const pillarBars = computed<BarRow[]>(() => [
  bar('Environmental', esgScore.value.environmental_score, 85),
  bar('Social', esgScore.value.social_score, 85),
  bar('Governance', esgScore.value.governance_score, 85),
])

const resourceBars = computed<BarRow[]>(() => {
  const e = env.value
  const pct = (label: string, v: number | undefined, target: number) => bar(label, v, target, formatPercent(v))
  return [
    pct('Renewable energy', e.energy_consumption?.renewable_energy_pct, 80),
    pct('Water recycled', e.water_usage?.water_recycled_pct, 70),
    pct('Waste recycled', e.waste_management?.recycled_waste_pct, 70),
  ]
})

const governanceBars = computed<BarRow[]>(() => {
  const g = governanceScore.value
  return [
    bar('Ethics and compliance', g.ethics_score, 85, onScale(g.ethics_score, 100)),
    bar('Risk-management maturity', g.risk_score, 85, onScale(g.risk_score, 100)),
    bar('Transparency', g.transparency_score, 85, onScale(g.transparency_score, 100)),
  ]
})

const shellPeriod = computed(() =>
  data.value?.period_start && data.value?.period_end ? `${data.value.period_start}..${data.value.period_end} AC` : 'Current state, no period series',
)
const sourceNote = computed(
  () => `Source: ERPNext source doctypes; the ESG scoring engine is not connected. Retrieved ${formatDate(data.value?.generated_at)}.`,
)

interface FactRow { label: string; value: string; severity?: Severity }
interface FactCard {
  title: string
  drill: { title: string; metric: string; action: string }
  groups: { title: string; rows: FactRow[] }[]
}
const socialCards = computed<FactCard[]>(() => {
  const s = social.value
  const w = s.employee_wellbeing
  const d = s.diversity_inclusion
  const c = s.community_involvement
  const h = s.health_safety
  const injuries = h?.lost_time_injury_rate
  return [
    {
      title: 'People',
      drill: { title: 'Employee and diversity', metric: 'employees_diversity', action: 'See employees' },
      groups: [
        {
          title: 'Employee wellbeing',
          rows: [
            { label: 'Satisfaction score', value: onScale(w?.employee_satisfaction_score, 5) },
            { label: 'Work-life balance', value: onScale(w?.work_life_balance_score, 5) },
            { label: 'Wellness program enrollment', value: formatPercent(w?.wellness_program_enrollment) },
          ],
        },
        {
          title: 'Diversity and inclusion',
          rows: [
            { label: 'Inclusion index', value: onScale(d?.inclusion_index, 10) },
            { label: 'Diverse hiring', value: formatPercent(d?.diverse_hiring_pct) },
            { label: 'Diversity training completion', value: formatPercent(d?.diversity_training_completion) },
          ],
        },
      ],
    },
    {
      title: 'Community and safety',
      drill: { title: 'Supplier count', metric: 'supplier_count', action: 'See suppliers' },
      groups: [
        {
          title: 'Community impact',
          rows: [
            { label: 'Volunteer participation', value: formatPercent(c?.volunteer_participation_pct) },
            { label: 'Local supplier spend', value: formatPercent(c?.local_supplier_spend_pct) },
            { label: 'Community partnerships', value: formatCount(c?.community_partnerships) },
          ],
        },
        {
          title: 'Health and safety',
          rows: [
            { label: 'Safety culture index', value: onScale(h?.safety_culture_index, 10) },
            { label: 'Safety training completion', value: formatPercent(h?.safety_training_completion_pct) },
            { label: 'Workplace inspection score', value: onScale(h?.workplace_inspection_score, 10) },
            {
              label: 'Lost-time injury rate per 200,000 hours',
              value: injuries == null ? NO_VALUE : formatCount(injuries, { decimals: 2 }),
              // The dot follows the printed value: a rate that prints as 0.00 is not flagged.
              severity: injuries == null ? undefined : Math.round(injuries * 100) === 0 ? 'low' : 'critical',
            },
          ],
        },
      ],
    },
  ]
})

const recColumns = [
  { label: 'Priority', key: 'priority', width: 0.9 },
  { label: 'Category', key: 'category', width: 1.2, getLabel: ({ row }: { row: EsgRecommendationRow }) => row.category ?? NO_VALUE },
  {
    label: 'Recommendation',
    key: 'recommendation',
    width: 2.8,
    // The payload uses either key depending on the detector that raised it.
    getLabel: ({ row }: { row: EsgRecommendationRow }) => row.recommendation ?? row.title ?? NO_VALUE,
  },
  { label: 'Impact', key: 'impact', width: 2.2, getLabel: ({ row }: { row: EsgRecommendationRow }) => row.impact ?? NO_VALUE },
  { label: 'Timeline', key: 'timeframe', width: 1.2, getLabel: ({ row }: { row: EsgRecommendationRow }) => row.timeframe ?? NO_VALUE },
]
const recTracks = recColumns.map((c) => `minmax(0,${c.width}fr)`)

/** The three most urgent recommendations, surfaced above the tabs instead of behind the last one. */
const PRIORITY_RANK: Record<Severity, number> = { critical: 0, high: 1, medium: 2, low: 3, none: 4 }
const attentionItems = computed<AttentionItem[]>(() => {
  const top = [...recommendations.value]
    .sort((a, b) => PRIORITY_RANK[prioritySeverity(a.priority)] - PRIORITY_RANK[prioritySeverity(b.priority)])
    .slice(0, 3)
  return top.map((r, i) => ({
    severity: prioritySeverity(r.priority),
    text: r.recommendation ?? r.title ?? NO_VALUE,
    consequence: r.category,
    link: i === 0 && recommendations.value.length > top.length
      ? { label: `All ${recommendations.value.length} recommendations`, onClick: () => { tabIndex.value = 4 } }
      : undefined,
  }))
})

/** Overall rating plus the weakest pillar: the one sentence a reader needs. */
const esgBrief = computed<Brief | null>(() => {
  const s = esgScore.value
  if (s.overall_score == null) return null
  const pillars = pillarBars.value.filter((p): p is BarRow & { value: number } => p.value != null)
  const weakest = pillars.reduce<(BarRow & { value: number }) | null>((min, p) => (!min || p.value < min.value ? p : min), null)
  return {
    severity: 'none',
    headline: `ESG score ${formatCount(s.overall_score)}${s.rating ? `, rated ${s.rating}` : ''}.`
      + (weakest ? ` Weakest pillar: ${weakest.label.toLowerCase()} at ${formatCount(weakest.value)}.` : ''),
    details: s.rating_description ? [{ label: 'Rating', text: s.rating_description }] : undefined,
  }
})

</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      subtitle="Environmental, social and governance analytics"
      :unit="data?.company ? `${data.company}, all sites` : 'All sites'"
      measure="Scores on their stated scales, shares in %, emissions in tCO2e"
      :period="shellPeriod"
      :updated-at="data?.generated_at"
      :loading="loading"
      :refreshing="refreshing"
      :error="error"
      :is-permission-error="isPermissionError"
      :warming="warming"
      :has-data="hasData"
      subject="ESG data"
      permission-hint="Ask an administrator for Sustainability read access."
      :kpi-count="0"
      @retry="retry"
    >
      <template #actions>
        <RefreshButton :loading="refreshing" @click="reload()" />
      </template>

      <div class="flex min-w-0 flex-col gap-6 p-4 md:p-6">
        <InsightBanner :brief="esgBrief" />

        <AttentionList
          v-if="attentionItems.length"
          title="Needs attention first"
          :level="2"
          :items="attentionItems"
        />

        <Tabs v-model="tabIndex" :tabs="tabs" />

        <div v-show="tabIndex === 0">
          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
            <SectionHeader variant="caption" title="Pillar score" hint="Score out of 100. The tick marks the 85-point threshold for a strong score." :level="2" />
            <ul class="mt-4 space-y-4">
              <li v-for="row in pillarBars" :key="row.label">
                <div class="mb-1 flex justify-between text-sm font-medium">
                  <span class="text-ink-gray-7">{{ row.label }}</span>
                  <span class="tnum text-ink-gray-9">{{ row.text }}</span>
                </div>
                <div class="relative h-1.5 w-full rounded-full bg-surface-gray-2" role="img" :aria-label="`${row.label}: ${row.text}`">
                  <div class="h-1.5 rounded-full bg-accent" :style="{ width: Math.min(row.value || 0, 100) + '%' }"></div>
                  <div v-if="row.target != null" class="absolute -top-0.5 h-2.5 w-px bg-surface-gray-9" :style="{ left: row.target + '%' }"></div>
                </div>
              </li>
            </ul>
          </section>
        </div>

        <div v-show="tabIndex === 1" class="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
            <SectionHeader variant="caption" title="Share of energy and materials, %" hint="The tick marks the threshold: 80% renewable energy, 70% water and waste recycled." :level="2" />
            <ul class="mt-4 space-y-4">
              <li v-for="row in resourceBars" :key="row.label">
                <div class="mb-1 flex justify-between text-sm font-medium">
                  <span class="text-ink-gray-7">{{ row.label }}</span>
                  <span class="tnum text-ink-gray-9">{{ row.text }}</span>
                </div>
                <div class="relative h-1.5 w-full rounded-full bg-surface-gray-2" role="img" :aria-label="`${row.label}: ${row.text}`">
                  <div class="h-1.5 rounded-full bg-accent" :style="{ width: Math.min(row.value || 0, 100) + '%' }"></div>
                  <div v-if="row.target != null" class="absolute -top-0.5 h-2.5 w-px bg-surface-gray-9" :style="{ left: row.target + '%' }"></div>
                </div>
              </li>
            </ul>
            <p class="mt-6 text-sm text-ink-gray-7">Total carbon footprint</p>
            <p class="tnum text-3xl font-semibold text-ink-gray-9">{{ formatCount(emissions) }} <span class="text-sm font-normal text-ink-gray-7">tCO2 equivalent</span></p>
          </section>

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
            <SectionHeader variant="caption" title="Green initiatives by progress" hint="Progress to completion, %" :level="2" />
            <ul v-if="greenInitiatives.length" class="mt-4 max-h-[30rem] space-y-3 overflow-y-auto">
              <li v-for="initiative in greenInitiatives" :key="initiative.name" class="rounded-lg border border-outline-gray-1 p-3">
                <div class="mb-2 flex items-center justify-between gap-3">
                  <h3 class="text-sm font-medium text-ink-gray-9">{{ initiative.name }}</h3>
                  <span class="text-sm text-ink-gray-7">{{ initiative.status }}</span>
                </div>
                <div class="tnum mb-1 flex justify-between text-sm text-ink-gray-7">
                  <span>Progress</span>
                  <span class="font-medium text-ink-gray-9">{{ formatPercent(initiative.progress_pct) }}</span>
                </div>
                <div class="h-1.5 w-full rounded-full bg-surface-gray-2" role="img" :aria-label="`${initiative.name}: ${formatPercent(initiative.progress_pct)}`">
                  <div class="h-1.5 rounded-full bg-accent" :style="{ width: Math.min(initiative.progress_pct || 0, 100) + '%' }"></div>
                </div>
                <p v-if="initiative.expected_impact" class="mt-2 text-sm text-ink-gray-7">{{ initiative.expected_impact }}</p>
                <p v-if="initiative.target_completion" class="tnum mt-1 text-sm text-ink-gray-7">Target: {{ formatDate(initiative.target_completion) }}</p>
              </li>
            </ul>
            <p v-else class="mt-4 text-sm text-ink-gray-7">No green initiatives are tracked.</p>
          </section>
        </div>

        <div v-show="tabIndex === 2" class="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
          <section v-for="card in socialCards" :key="card.title" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
            <SectionHeader variant="caption" :title="card.title" :level="2">
              <template #actions>
                <button
                  type="button"
                  class="text-sm font-medium text-accent-strong underline underline-offset-2"
                  @click="drillDown.open(ESG_ENDPOINT, card.drill.title, { metric: card.drill.metric })"
                >{{ card.drill.action }}</button>
              </template>
            </SectionHeader>
            <div v-for="group in card.groups" :key="group.title" class="mt-4">
              <h3 class="text-sm font-medium text-ink-gray-8">{{ group.title }}</h3>
              <dl class="mt-1 divide-y divide-outline-gray-1">
                <div v-for="row in group.rows" :key="row.label" class="flex items-center justify-between gap-4 py-2 text-sm">
                  <dt class="text-ink-gray-7">{{ row.label }}</dt>
                  <dd class="tnum font-semibold text-ink-gray-9">
                    <StatusDot v-if="row.severity" :severity="row.severity" :label="row.value" />
                    <template v-else>{{ row.value }}</template>
                  </dd>
                </div>
              </dl>
            </div>
          </section>
        </div>

        <div v-show="tabIndex === 3">
          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
            <SectionHeader variant="caption" title="Governance scores" hint="Score out of 100, higher is better. The tick marks the 85-point threshold." :level="2" />
            <ul class="mt-4 space-y-4">
              <li v-for="row in governanceBars" :key="row.label">
                <div class="mb-1 flex justify-between text-sm font-medium">
                  <span class="text-ink-gray-7">{{ row.label }}</span>
                  <span class="tnum text-ink-gray-9">{{ row.text }}</span>
                </div>
                <div class="relative h-1.5 w-full rounded-full bg-surface-gray-2" role="img" :aria-label="`${row.label}: ${row.text}`">
                  <div class="h-1.5 rounded-full bg-accent" :style="{ width: Math.min(row.value || 0, 100) + '%' }"></div>
                  <div v-if="row.target != null" class="absolute -top-0.5 h-2.5 w-px bg-surface-gray-9" :style="{ left: row.target + '%' }"></div>
                </div>
              </li>
            </ul>
          </section>
        </div>

        <div v-show="tabIndex === 4">
          <div v-if="recommendations.length" class="overflow-x-auto">
            <List
              class="list-row-px-3 min-w-[48rem] rounded-lg border border-outline-gray-1 bg-card text-sm"
              :columns="recTracks"
            >
              <ListHeader class="[&>*]:text-ink-gray-7">
                <ListHeaderCell v-for="column in recColumns" :key="column.key">{{ column.label }}</ListHeaderCell>
              </ListHeader>
              <ListRows :items="recommendations" row-key="key">
                <template #default="{ item: row }">
                  <ListRow class="h-10">
                    <ListCell v-for="column in recColumns" :key="column.key" class="text-ink-gray-8">
                      <StatusDot
                        v-if="column.key === 'priority' && row.priority"
                        :severity="prioritySeverity(row.priority)"
                        :label="row.priority"
                      />
                      <span
                        v-else
                        class="truncate"
                        :title="column.getLabel ? column.getLabel({ row }) : String(row[column.key as keyof typeof row] ?? '')"
                      >{{ column.getLabel ? column.getLabel({ row }) : row[column.key as keyof typeof row] }}</span>
                    </ListCell>
                  </ListRow>
                </template>
              </ListRows>
            </List>
          </div>
          <p v-else class="text-sm text-ink-gray-7">No recommendations yet. Refresh to generate them.</p>
        </div>

        <p v-if="data" class="text-xs text-ink-gray-7">{{ sourceNote }}</p>
      </div>

      <template #empty>
        <div v-if="notImplemented" class="w-full min-w-0 self-start pb-16 md:pb-24 md:pr-16">
          <OverviewTemplate :brief="unavailableBrief" empty>
            <template #empty>
              <OverviewEmptyState
                :icon="Leaf"
                title="No ESG score to show yet"
                text="A score would have to be invented, so none is shown. The page stays empty until the scoring engine reads real records from this site."
                :steps="[
                  'Carbon, energy and waste',
                  'Workforce safety and diversity',
                  'Ethics and audit coverage',
                ]"
                :action="{ label: 'See supplier spend on Procurement', to: '/procurement-intelligence' }"
              />
            </template>
          </OverviewTemplate>
        </div>
        <p v-else class="text-sm text-ink-gray-7">No data available.</p>
      </template>
    </IntelligenceDashboardShell>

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
