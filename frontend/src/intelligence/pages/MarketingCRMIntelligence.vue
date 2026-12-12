<!--
  Marketing & CRM Intelligence.

  Data source is ERPNext's BUILT-IN CRM: Lead, Opportunity and Quotation. The
  separate Frappe CRM app (`CRM Lead` / `CRM Deal`) is intentionally not read;
  on this site those tables are empty and ERPNext's CRM module holds the records.

  Built from operator questions, not from the metric list:
    is it healthy      -> alert strip + KPI row
    where's the bottleneck -> funnel + pipeline-by-status
    what changed       -> monthly lead trend
    what should I do   -> the alert strip, severity ranked

  Panels deliberately absent, because the data makes them vanity panels:
    * anything keyed on Opportunity.opportunity_amount, which is 0 for every row
    * campaign-level reporting, with a single Campaign record in existence
-->
<template>
  <div class="ink-fix flex min-h-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      :subtitle="subtitle"
      unit="All territories, owners and sources"
      :measure="`Leads in count, conversion in %, revenue in ${currency || 'company currency'}`"
      :period="data?.kpis?.period_label ? `${data.kpis.period_label} AC and prior period` : undefined"
      :updated-at="data?.generated_at ?? updatedAt"
      :loading="loading"
      :refreshing="refreshing"
      :error="error"
      :is-permission-error="isPermissionError"
      :warming="warming"
      :not-implemented="notImplemented"
      :not-implemented-message="notImplementedMessage"
      :has-data="hasData"
      :kpi-count="4"
      subject="CRM data"
      permission-hint="Ask an administrator for Lead read access."
      @retry="retry"
    >
      <template #actions>
        <IntelligenceDateFilter v-model="period" :options="FISCAL_PERIOD_RANGES" />
        <RefreshButton :loading="refreshing" @click="reload" />
      </template>
      <div class="flex min-w-0 flex-col gap-6 p-4 md:p-6">
        <div class="min-w-0 max-w-full overflow-x-auto"><Tabs v-model="tabIndex" :tabs="tabs" /></div>

        <OverviewTemplate
          v-show="tabIndex === 0"
          :brief="overviewBrief"
          :as-of="data?.data_freshness?.latest_activity ?? undefined"
          :kpis="overviewStrip"
          :currency="currency"
          chart-title="Leads by month"
          chart-hint="New leads per calendar month, AC beside PY; the narrow bar inside AC is the leads that converted. A month with no leads is zero."
          :exceptions="attentionItems"
          :empty="isEmpty"
          :sources="MARKETING_SOURCES"
          :footnote="marketingFootnote"
          :retrieved="data?.generated_at ?? updatedAt"
        >
          <template v-if="trend.length" #chart>
            <IntelligenceChart class="h-52 sm:h-64 lg:h-72" :config="trendConfig" />
          </template>

          <template #empty>
            <OverviewEmptyState
              title="No leads yet"
              text="Leads, quotations and orders from ERPNext CRM appear here once the first lead is created."
              :icon="Users"
              :steps="['Conversion funnel', 'Channel mix', 'Monthly lead intake']"
              :action="{ label: 'Create a lead', href: '/app/lead/new' }"
            />
          </template>

          <template #panels>
            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-5" :class="channelsEffective.length ? '' : 'lg:col-span-2'">
              <SectionHeader :title="`Lead funnel, ${data?.kpis?.period_label ?? 'selected period'}`" hint="Leads created in the period, by the stage they have reached today" variant="caption" :level="3" />

              <ul v-if="funnel.length" class="mt-4 space-y-2" aria-label="Conversion funnel stages">
                <li v-for="(stage, idx) in funnel" :key="stage.label" class="flex items-center gap-3">
                  <div class="w-28 shrink-0 text-right sm:w-36">
                    <button
                      class="text-sm text-ink-gray-8 hover:text-ink-gray-9 hover:underline"
                      @click="openFunnelDrill(idx, stage.label)"
                    >
                      {{ stage.label }}
                    </button>
                    <p v-if="stage.doc_count != null" class="tnum text-xs text-ink-gray-7">
                      {{ fmtInt(stage.doc_count) }} {{ idx === 3 ? 'ordered quotations' : 'quotations' }}{{ stage.value != null && idx !== 3 ? `, ${fmtMoney(stage.value, currency, { compact: true })}` : '' }}
                    </p>
                  </div>
                  <div class="h-8 min-w-0 flex-1">
                    <div
                      class="h-full rounded bg-accent"
                      :style="{ width: funnelBarWidth(stage.count) + '%', minWidth: stage.count > 0 ? '2px' : undefined }"
                      aria-hidden="true"
                    />
                  </div>
                  <div class="tnum w-24 shrink-0 text-right">
                    <p class="text-sm font-semibold text-ink-gray-9">{{ fmtInt(stage.count) }}</p>
                    <p class="text-xs text-ink-gray-7">
                      <template v-if="idx === 0">leads</template>
                      <template v-else-if="stage.conversion_from_prev != null">{{ fmtPct(stage.conversion_from_prev) }} from prev</template>
                    </p>
                  </div>
                </li>
              </ul>
              <p v-else class="mt-4 text-sm text-ink-gray-7">No funnel data.</p>

              <p v-if="funnel[2]?.doc_count != null" class="mt-3 text-sm text-ink-gray-7">
                Each stage counts unique leads created in {{ data?.kpis?.period_label }}, so quotation documents raised in the period
                can outnumber them. Click a stage to list its leads.
              </p>
            </section>

            <section v-if="channelsEffective.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-5">
              <SectionHeader variant="caption" title="Value per lead by channel" :hint="`${currency} per lead, ${data?.kpis?.period_label}. Conversion on fewer than ${MIN_RATE_LEADS} leads is grey.`" :level="3" />
              <ScrollX class="mt-3" label="Value per lead by channel">
              <List
                class="min-w-[22rem] text-sm"
                aria-label="Channel effectiveness by value per lead"
                :columns="['minmax(0,1fr)', '4rem', '5rem', '5rem']"
              >
                <ListHeader class="[&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Source</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Leads (n)</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Conversion</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Per lead</ListHeaderCell>
                </ListHeader>
                <ListRows :items="channelsEffective" row-key="source">
                  <template #default="{ item: row }">
                    <ListRow>
                      <ListCell class="py-1.5 text-ink-gray-8">
                        <span class="truncate" :title="row.source">{{ row.source }}</span>
                      </ListCell>
                      <ListCell class="tnum justify-end py-1.5 text-ink-gray-8">{{ fmtInt(row.leads) }}</ListCell>
                      <ListCell class="tnum justify-end py-1.5" :class="lowSample(row.leads) ? 'text-ink-gray-6' : 'text-ink-gray-8'">
                        {{ fmtPct(row.conversion_rate) }}
                      </ListCell>
                      <ListCell class="tnum justify-end py-1.5 font-medium text-ink-gray-9">
                        {{ fmtMoney(row.value_per_lead, currency, { compact: true }) }}
                      </ListCell>
                    </ListRow>
                  </template>
                </ListRows>
              </List>
              </ScrollX>
              <button
                class="mt-3 text-sm font-medium text-accent-strong underline underline-offset-2"
                @click="tabIndex = 1"
              >
                View full channel report
              </button>
            </section>
          </template>
        </OverviewTemplate>

        <!-- Channels: the money panel -->
        <section v-show="tabIndex === 1" class="space-y-6">
          <BriefBlock :brief="tabBriefs.channels" :as-of="data?.data_freshness?.latest_activity ?? undefined">
            <StatStrip :items="channelsStrip" :currency="currency" />
          </BriefBlock>
          <div v-if="wonBars.length" class="rounded-lg border border-outline-gray-1 bg-surface-white p-5">
            <SectionHeader variant="caption" title="Won revenue by channel" :hint="data?.kpis?.period_label" />
            <ul class="mt-3 space-y-3">
              <li v-for="row in wonBars" :key="row.source">
                <div class="flex items-baseline justify-between gap-3 text-sm">
                  <span class="truncate text-ink-gray-9">{{ row.source }}</span>
                  <span class="tnum font-medium text-ink-gray-9">{{ fmtMoney(row.won_value, currency, { compact: true }) }}</span>
                </div>
                <div
                  class="mt-1 h-3 w-full overflow-hidden rounded-full bg-surface-gray-2"
                  role="img"
                  :aria-label="`${row.source}: ${fmtMoney(row.won_value, currency)}`"
                >
                  <div class="h-full rounded-full bg-accent" :style="{ width: `${row.pct}%` }" />
                </div>
                <p class="tnum mt-1 text-sm text-ink-gray-7">
                  {{ fmtInt(row.leads) }} leads, {{ fmtPct(row.conversion_rate) }} converted, {{ fmtMoney(row.value_per_lead, currency) }} per lead
                </p>
              </li>
            </ul>
          </div>
          <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-5">
            <SectionHeader
              variant="caption"
              title="Channel performance"
              :hint="data?.kpis?.period_label"
            />
            <p class="mt-1 text-sm text-ink-gray-7">
              Volume and revenue are not the same channel. Compare won value against lead
              count before shifting spend. A dot marks a conversion rate under {{ LOW_CONVERSION_PCT }}%
              on at least {{ MIN_RATE_LEADS }} leads; rates on fewer leads are grey.
            </p>
            <ScrollX class="mt-4" label="Channel performance">
              <List
                class="min-w-[44rem] text-sm"
                aria-label="Lead source performance: volume, conversion and revenue"
                :columns="['minmax(0,1.4fr)', '4rem', '5rem', '5.5rem', '5rem', '6rem', '6rem', '6rem']"
              >
                <ListHeader class="[&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Source</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Leads (n)</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Share of leads</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Conversion</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Quotes</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Quoted value</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Won</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Won per lead</ListHeaderCell>
                </ListHeader>
                <ListRows :items="channels" row-key="source">
                  <template #default="{ item: row }">
                    <ListRow>
                      <ListCell class="py-2.5 text-ink-gray-9">
                        <span class="truncate" :title="row.source">{{ row.source }}</span>
                      </ListCell>
                      <ListCell class="tnum justify-end py-2.5 text-ink-gray-8">
                        {{ fmtInt(row.leads) }}
                      </ListCell>
                      <ListCell class="tnum justify-end py-2.5 text-ink-gray-7">
                        {{ kpis.new_leads ? fmtPct((row.leads / kpis.new_leads) * 100) : NO_VALUE }}
                      </ListCell>
                      <ListCell class="justify-end py-2.5">
                        <StatusDot v-if="isLowConversion(row.conversion_rate, row.leads)" severity="high" :label="fmtPct(row.conversion_rate)" class="tnum" />
                        <span v-else class="tnum" :class="lowSample(row.leads) ? 'text-ink-gray-6' : 'text-ink-gray-8'">{{ fmtPct(row.conversion_rate) }}</span>
                      </ListCell>
                      <ListCell class="tnum justify-end py-2.5 text-ink-gray-8">
                        {{ fmtInt(row.quotations) }}
                      </ListCell>
                      <ListCell class="tnum justify-end py-2.5 text-ink-gray-7">
                        {{ fmtMoney(row.quoted_value, currency, { compact: true }) }}
                      </ListCell>
                      <ListCell class="tnum justify-end py-2.5 font-medium text-ink-gray-9">
                        {{ fmtMoney(row.won_value, currency, { compact: true }) }}
                      </ListCell>
                      <ListCell class="tnum justify-end py-2.5 text-ink-gray-8">
                        {{ fmtMoney(row.value_per_lead, currency, { compact: true }) }}
                      </ListCell>
                    </ListRow>
                  </template>
                </ListRows>
              </List>
            </ScrollX>
          </div>
        </section>

        <section v-show="tabIndex === 2" class="space-y-6">
          <BriefBlock :brief="tabBriefs.trend" :as-of="data?.data_freshness?.latest_activity ?? undefined">
            <p class="mb-3 text-sm text-ink-gray-7">
              Months here are calendar months, whatever the period picker says, so the 12-month totals differ from this period's lead count on the Funnel tab.
            </p>
            <StatStrip :items="trendStrip" />
          </BriefBlock>
          <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-5">
            <SectionHeader title="Leads by month, AC and PY" hint="Calendar months of lead creation: the latest 12 beside the same months a year earlier. The narrow bar inside AC is the leads that converted." />
            <p class="mt-1 text-sm text-ink-gray-7">{{ trendTakeaway }}</p>
            <IntelligenceChart v-if="trend.length" class="mt-2 h-52 sm:h-64 lg:h-72" :config="trendConfig" />
            <p v-else class="mt-4 text-sm text-ink-gray-7">No lead activity in this window.</p>
            <!-- Canvas is invisible to assistive tech, so the same series is
                 available as a table. -->
            <List
              v-if="trend.length"
              class="sr-only"
              aria-label="Leads created and converted by month"
              :columns="['minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)']"
            >
              <ListHeader>
                <ListHeaderCell>Month</ListHeaderCell>
                <ListHeaderCell>Leads</ListHeaderCell>
                <ListHeaderCell>Converted</ListHeaderCell>
              </ListHeader>
              <ListRows :items="trend" row-key="month">
                <template #default="{ item: point }">
                  <ListRow>
                    <ListCell>{{ point.month }}</ListCell>
                    <ListCell>{{ fmtInt(point.leads) }}</ListCell>
                    <ListCell>{{ fmtInt(point.converted) }}</ListCell>
                  </ListRow>
                </template>
              </ListRows>
            </List>
            <template v-if="recentMonths.length">
              <SectionHeader class="mb-2 mt-4" variant="caption" title="Latest six months" hint="Calendar months" />
              <ScrollX label="Recent months">
              <List
                class="min-w-[26rem] list-row-px-4 text-sm"
                aria-label="Recent months"
                :columns="['minmax(0,1fr)', '4.5rem', '4.5rem', '5.5rem', '5.5rem']"
              >
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7">
                  <ListHeaderCell>Month</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Leads</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Change on prior month</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Converted</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Conversion</ListHeaderCell>
                </ListHeader>
                <ListRows :items="recentMonths" row-key="month">
                  <template #default="{ item: m }">
                    <ListRow>
                      <ListCell class="py-2 text-ink-gray-8">{{ m.month }}</ListCell>
                      <ListCell class="tnum justify-end py-2 text-ink-gray-8">{{ fmtInt(m.leads) }}</ListCell>
                      <ListCell class="tnum justify-end py-2" :class="deltaInk(m.mom)">
                        {{ m.mom === null ? NO_VALUE : fmtSigned(m.mom, { digits: 0 }) }}
                      </ListCell>
                      <ListCell class="tnum justify-end py-2 text-ink-gray-8">{{ fmtInt(m.converted) }}</ListCell>
                      <ListCell class="tnum justify-end py-2 text-ink-gray-7">{{ m.rate === null ? NO_VALUE : fmtPct(m.rate) }}</ListCell>
                    </ListRow>
                  </template>
                </ListRows>
              </List>
              </ScrollX>
            </template>
          </div>
        </section>

        <section v-show="tabIndex === 3" class="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <BriefBlock class="lg:col-span-2" :brief="tabBriefs.coverage" :as-of="data?.data_freshness?.latest_activity ?? undefined">
            <StatStrip :items="coverageStrip" />
          </BriefBlock>
          <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-surface-white p-5">
            <SectionHeader variant="caption" title="Conversion by territory" :hint="`${data?.kpis?.period_label}. Rates on fewer than ${MIN_RATE_LEADS} leads are grey.`" />
            <ScrollX class="mt-4" label="Territory conversion">
            <List
              class="min-w-[26rem] text-sm"
              aria-label="Leads and conversions by territory"
              :columns="['minmax(0,1fr)', '3.5rem', '4.5rem', '3.5rem', 'minmax(0,1fr)']"
            >
              <ListHeader class="[&>*]:text-ink-gray-7 [&>*]:font-medium">
                <ListHeaderCell>Territory</ListHeaderCell>
                <ListHeaderCell class="justify-end">Leads (n)</ListHeaderCell>
                <ListHeaderCell class="justify-end">Converted</ListHeaderCell>
                <ListHeaderCell class="justify-end">Conversion</ListHeaderCell>
                <ListHeaderCell class="pl-3">Rate</ListHeaderCell>
              </ListHeader>
              <ListRows :items="territories" row-key="territory">
                <template #default="{ item: row }">
                  <ListRow>
                    <ListCell class="py-2 text-ink-gray-8">
                      <span class="truncate" :title="row.territory">{{ row.territory }}</span>
                    </ListCell>
                    <ListCell class="tnum justify-end py-2 text-ink-gray-9">{{ fmtInt(row.leads) }}</ListCell>
                    <ListCell class="tnum justify-end py-2 text-ink-gray-7">
                      {{ fmtInt(row.converted) }}
                    </ListCell>
                    <ListCell class="tnum justify-end py-2" :class="lowSample(row.leads) ? 'text-ink-gray-6' : 'text-ink-gray-7'">
                      {{ row.leads > 0 ? fmtPct(territoryRate(row)) : NO_VALUE }}
                    </ListCell>
                    <ListCell class="py-2 pl-3">
                      <div class="h-1.5 w-full rounded-full bg-surface-gray-2">
                        <div
                          class="h-1.5 rounded-full"
                          :class="isLowConversion(territoryRate(row), row.leads) ? 'bg-neg-fill' : 'bg-accent'"
                          :style="{ width: `${maxTerritoryRate ? (territoryRate(row) / maxTerritoryRate) * 100 : 0}%` }"
                        />
                      </div>
                    </ListCell>
                  </ListRow>
                </template>
              </ListRows>
            </List>
            </ScrollX>
          </div>

          <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-surface-white p-5">
            <SectionHeader variant="caption" title="Conversion by lead owner" :hint="`${data?.kpis?.period_label}. Rates on fewer than ${MIN_RATE_LEADS} leads are grey and carry no gap to the team rate.`" />
            <ScrollX class="mt-4" label="Lead owner conversion">
            <List
              class="min-w-[22rem] text-sm"
              aria-label="Leads and conversion rate by owner"
              :columns="['minmax(0,1fr)', '4rem', '4.5rem', '5.5rem']"
            >
              <ListHeader class="[&>*]:text-ink-gray-7 [&>*]:font-medium">
                <ListHeaderCell>Owner</ListHeaderCell>
                <ListHeaderCell class="justify-end">Leads (n)</ListHeaderCell>
                <ListHeaderCell class="justify-end">Conversion</ListHeaderCell>
                <ListHeaderCell class="justify-end">Gap to team rate</ListHeaderCell>
              </ListHeader>
              <ListRows :items="owners" row-key="owner">
                <template #default="{ item: row }">
                  <ListRow>
                    <ListCell class="py-2 text-ink-gray-8">
                      <span class="truncate" :title="row.owner">{{ row.owner }}</span>
                    </ListCell>
                    <ListCell class="tnum justify-end py-2 text-ink-gray-9">{{ fmtInt(row.leads) }}</ListCell>
                    <ListCell class="tnum justify-end py-2" :class="ownerGapInk(row)">
                      {{ fmtPct(row.conversion_rate) }}
                    </ListCell>
                    <ListCell class="tnum justify-end py-2" :class="ownerGapInk(row)">
                      {{ ownerGap(row) == null ? NO_VALUE : fmtSigned(ownerGap(row), { unit: 'pp' }) }}
                    </ListCell>
                  </ListRow>
                </template>
              </ListRows>
            </List>
            </ScrollX>
          </div>
        </section>

        <!-- `v-if`, not `v-show` like its siblings: this tab owns a separate
             endpoint, so mounting it is what issues the request. No reason to
             score every open lead for someone who never opened the tab. -->
        <section v-if="tabIndex === 4">
          <LeadWinProbability />
        </section>

        <p v-if="tabIndex > 0 && tabIndex < 4 && data" class="text-xs text-ink-gray-7">{{ sourceNote }}</p>
        </div>
      </IntelligenceDashboardShell>
      <IntelligenceDrillDown
        v-model:show="drillDown.show.value"
        :loading="drillDown.loading.value"
        :error="drillDown.error.value"
        :is-permission-error="drillDown.isPermissionError.value"
        :title="drillDown.title.value"
        :columns="drillDown.columns.value"
        :rows="drillDown.rows.value"
        :total="drillDown.total.value"
        :page="drillDown.page.value"
        @retry="drillDown.retry"
        @next-page="drillDown.nextPage"
        @prev-page="drillDown.prevPage"
      />
  </div>
</template>

<script setup lang="ts">
import { Tabs } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Users } from 'lucide-vue-next'
import IntelligenceChart from '../components/IntelligenceChart.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import type { Brief } from '../components/TabBrief.vue'
import type { AttentionItem } from '../components/AttentionList.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import StatusDot from '../components/StatusDot.vue'
import { dashboardTitle } from '../helpers/dashboards'
import BriefBlock from '../components/BriefBlock.vue'
import RefreshButton from '../components/RefreshButton.vue'
import ScrollX from '../components/financial/ScrollX.vue'
import StatStrip, { type StatItem } from '../components/StatStrip.vue'
import LeadWinProbability from '../components/LeadWinProbability.vue'
import SectionHeader from '../components/SectionHeader.vue'
import { useDrillDown, type DrillDownParams } from '../composables/useDrillDown'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import { fmtMoney, fmtInt, fmtPct, fmtDays, fmtSigned, formatDate, NO_VALUE } from '../utils/format'
import { FISCAL_PERIOD_RANGES } from '../utils/dateRangePresets'
import IntelligenceDateFilter from '../components/IntelligenceDateFilter.vue'
import { deltaInk } from '../utils/status'
import { themeColor } from '../utils/chartTheme'

const route = useRoute()
const CRM_ENDPOINT = 'nakhoda.api.intelligence.marketing.get_crm_detail'

// Index-aligned with the fixed 4-stage order `_build_marketing_funnel`
// (api/ml/marketing.py) always emits: Leads, Reached Opportunity, Quoted,
// Ordered. Keyed by position rather than `stage.label`, which passes through
// Frappe's `_()` translation and cannot be relied on to match literally.
// Verified against live data 2026-08-17: each drill-down `total` matches its
// funnel stage `count` exactly (2,607 / 4,036 / 548 on this site).
// All four stages now count distinct leads, so drill-downs use `metric:'leads'`
// throughout. Updated 2026-10-22 when the funnel fix made stage counts lead-based.
const FUNNEL_DRILL_PARAMS: DrillDownParams[] = [
  { metric: 'leads' },
  { metric: 'leads', status: ['Opportunity', 'Quotation', 'Converted', 'Lost Quotation'] },
  { metric: 'leads', status: ['Quotation', 'Converted', 'Lost Quotation'] },
  { metric: 'leads', status: 'Converted' },
]

interface FunnelStage {
  label: string
  count: number
  doc_count?: number | null   // quotation document count (can exceed lead count)
  value: number | null
  conversion_from_prev: number | null
}
interface SourceRow {
  source: string
  leads: number
  converted: number
  quotations: number
  quoted_value: number
  won_value: number
  conversion_rate: number
  value_per_lead: number
}
interface TrendPoint {
  month: string
  leads: number
  converted: number
}
interface AlertRow {
  key?: string
  severity: string
  title: string
  description: string
}
interface MarketingPayload {
  period?: string
  currency?: string
  generated_at?: string
  data_freshness?: { latest_activity: string | null; days_stale: number | null }
  kpis?: {
    total_leads?: number
    period_label?: string
    period_conversion_rate?: number | null
    new_leads?: number
    open_leads?: number
    converted_leads?: number
    lead_conversion_rate?: number
    open_quote_value?: number
    won_value?: number
    /** Period-scoped ordered quotation count — matches the won_value window. */
    period_won_count?: number
    expired_value?: number
    win_rate_by_value?: number
  }
  /** Signed change against the prior period of equal length: % for counts and money, percentage points for ratios (`kpi_delta_units`). Null when there is no prior figure. */
  kpi_deltas?: {
    new_leads: number | null
    conversion_rate: number | null
    won_value: number | null
    win_rate_by_value: number | null
  }
  kpi_delta_units?: Record<string, '%' | 'pp'>
  /** ISO date string of the period start; passed to the Won drill so the drill
   *  total matches kpis.won_value (audit fix 2026-10-26). */
  period_start?: string
  period_end?: string
  period_comparison?: {
    current: { leads: number; label: string }
    prior: { leads: number; label: string }
    change_pct: number | null
    takeaway: string
  }
  trend_summary?: { peak_month?: { leads: number; month: string } | null }
  funnel?: FunnelStage[]
  source_performance?: SourceRow[]
  lead_trend?: TrendPoint[]
  /** First month (YYYY-MM) of the window the alerts and the summary read; `lead_trend` reaches back further for the PY bars. */
  lead_trend_window_start?: string
  pipeline_by_status?: Array<{ status: string; count: number }>
  territory_performance?: Array<{ territory: string; leads: number; converted: number }>
  owner_performance?: Array<{ owner: string; leads: number; conversion_rate: number }>
  alerts?: AlertRow[]
  tab_briefs?: Record<string, Brief>
}

const period = ref('TTM')

const tabs = [
  { label: 'Funnel', value: 0 },
  { label: 'Channels', value: 1 },
  { label: 'Trend', value: 2 },
  { label: 'Coverage', value: 3 },
  { label: 'Win Probability', value: 4 },
]
const tabIndex = ref(0)

const drillDown = useDrillDown()

function openFunnelDrill(idx: number, label: string) {
  const params = FUNNEL_DRILL_PARAMS[idx]
  // The funnel counts leads created in the selected period, so the drill uses the same dates.
  if (params) drillDown.open(CRM_ENDPOINT, label, { ...params, creation_from: data.value?.period_start, creation_to: data.value?.period_end })
}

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
} =
  useIntelligenceDashboard<MarketingPayload>({
    url: 'nakhoda.api.intelligence.marketing.get_marketing_overview',
    params: computed(() => ({ period: period.value })),
    cache: 'marketing-crm-intelligence',
  })

const kpis = computed(() => ({
  total_leads: data.value?.kpis?.total_leads ?? 0,
  new_leads: data.value?.kpis?.new_leads ?? 0,
  open_leads: data.value?.kpis?.open_leads ?? 0,
  converted_leads: data.value?.kpis?.converted_leads ?? 0,
  lead_conversion_rate: data.value?.kpis?.lead_conversion_rate ?? 0,
  open_quote_value: data.value?.kpis?.open_quote_value ?? 0,
  won_value: data.value?.kpis?.won_value ?? 0,
  period_won_count: data.value?.kpis?.period_won_count ?? 0,
  expired_value: data.value?.kpis?.expired_value ?? 0,
  win_rate_by_value: data.value?.kpis?.win_rate_by_value ?? 0,
}))

const SEVERITY_RANK: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3 }

/** One action per alert: the rows behind it, or the tab that explains it. The stale-data alert has none. */
function alertLink(key?: string): AttentionItem['link'] {
  switch (key) {
    case 'intake':
      return { label: 'View open leads', onClick: () => drillDown.open(CRM_ENDPOINT, 'Unqualified leads', { metric: 'leads', status: OPEN_LEAD_STATUSES }) }
    case 'expiry':
      return { label: 'View expired quotations', onClick: () => drillDown.open(CRM_ENDPOINT, 'Expired quotations', { metric: 'quotations', status: 'Expired', creation_from: data.value?.period_start }) }
    case 'volume':
      return { label: 'See monthly trend', onClick: () => { tabIndex.value = 2 } }
    case 'concentration':
      return { label: 'See channels', onClick: () => { tabIndex.value = 1 } }
    default:
      return undefined
  }
}

const alerts = computed(() => data.value?.alerts ?? [])
const attentionItems = computed<AttentionItem[]>(() =>
  [...alerts.value]
    .sort((a, b) => (SEVERITY_RANK[a.severity] ?? 4) - (SEVERITY_RANK[b.severity] ?? 4))
    .map((a) => ({ severity: a.severity, text: a.title, consequence: a.description, link: alertLink(a.key) })),
)

// Same statuses the server counts as unqualified (`_LEAD_OPEN_STATUSES`).
const OPEN_LEAD_STATUSES = ['Lead', 'Open', 'Inquiry', 'Interested']
const funnel = computed(() => data.value?.funnel ?? [])
const trend = computed(() => data.value?.lead_trend ?? [])
/** Last 6 months with month-over-month lead change; arithmetic on lead_trend only. */
const recentMonths = computed(() =>
  trend.value.slice(-7).map((p, i, a) => {
    const prev = i > 0 ? a[i - 1].leads : 0
    return {
      month: p.month,
      leads: p.leads,
      converted: p.converted,
      mom: prev > 0 ? ((p.leads - prev) / prev) * 100 : null,
      rate: p.leads > 0 ? (p.converted / p.leads) * 100 : null,
    }
  }).slice(-6),
)

const territories = computed(() => data.value?.territory_performance ?? [])
const owners = computed(() => data.value?.owner_performance ?? [])

/** Revenue-ordered for the Channels tab; ₹/lead-ordered for the Funnel rail. */
const channels = computed(() =>
  [...(data.value?.source_performance ?? [])].sort((a, b) => b.won_value - a.won_value),
)

/** Top 5 channels with revenue won, bar width relative to the largest. */
const wonBars = computed(() => {
  const rows = channels.value.filter((r) => r.won_value > 0).slice(0, 5)
  const max = rows[0]?.won_value ?? 0
  return rows.map((r) => ({ ...r, pct: max ? (r.won_value / max) * 100 : 0 }))
})

/** Top 7 channels by value-per-lead for the Funnel tab attention rail. */
const channelsEffective = computed(() =>
  [...(data.value?.source_performance ?? [])]
    .filter((r) => r.value_per_lead > 0)
    .sort((a, b) => b.value_per_lead - a.value_per_lead)
    .slice(0, 7),
)

const currency = computed(() => data.value?.currency || '')

const tabBriefs = computed(() => data.value?.tab_briefs ?? {})
/** Rates on fewer leads than this are grey, show their base as `n =` and carry no verdict (same floor as the server brief). */
const MIN_RATE_LEADS = 50
/** One conversion threshold for the channel dot and the territory bar. */
const LOW_CONVERSION_PCT = 3
/** Win rate by value below this is flagged in the strip's sublabel. */
const LOW_WIN_RATE_PCT = 20
/** An owner's gap to the team rate smaller than this many points is noise and is not coloured. */
const OWNER_GAP_PP = 2
const MARKETING_SOURCES = ['Lead', 'Quotation']
const lowSample = (leads: number) => leads < MIN_RATE_LEADS
const isLowConversion = (rate: number, leads: number) => !lowSample(leads) && rate < LOW_CONVERSION_PCT

/** The variance a KPI carries: against PY when the period is a trailing year, else against the prior period; % for counts and money, pp for ratios. */
function deltaOf(key: 'new_leads' | 'conversion_rate' | 'won_value' | 'win_rate_by_value') {
  return {
    delta: data.value?.kpi_deltas?.[key],
    deltaUnit: data.value?.kpi_delta_units?.[key] ?? '%',
    deltaBasis: period.value === 'TTM' ? ('PY' as const) : undefined,
    deltaLabel: VS_PRIOR,
  }
}

const marketingFootnote = computed(
  () => `Funnel and KPIs cover leads created ${data.value?.kpis?.period_label ?? 'in the selected period'}. Conversion under ${LOW_CONVERSION_PCT}% and win rate under ${LOW_WIN_RATE_PCT}% are flagged; rates on fewer than ${MIN_RATE_LEADS} leads are grey.`,
)
const sourceNote = computed(() => `Source: ${MARKETING_SOURCES.join('; ')}. Retrieved ${formatDate(data.value?.generated_at ?? updatedAt.value)}.`)

const channelsStrip = computed<StatItem[]>(() => {
  const k = data.value?.kpis
  return [
    { label: 'New leads', value: fmtInt(k?.new_leads), sublabel: k?.period_label, ...deltaOf('new_leads') },
    { label: 'Conversion rate', percent: k?.period_conversion_rate ?? null, sublabel: 'of leads created in the period', ...deltaOf('conversion_rate') },
    { label: 'Won revenue', amount: k?.won_value ?? null, sublabel: 'ordered quotations in the period', ...deltaOf('won_value') },
    { label: 'Expired quotation value', amount: k?.expired_value ?? null, sublabel: 'quoted, never ordered' },
  ]
})

const VS_PRIOR = 'vs prior period'

/** Headline row for the Funnel tab. Every figure is period-scoped and compared with the period before it. */
const overviewStrip = computed<StatItem[]>(() => {
  const k = data.value?.kpis
  const win = k?.win_rate_by_value
  return [
    { label: 'New leads', value: fmtInt(k?.new_leads), sublabel: k?.period_label, ...deltaOf('new_leads') },
    { label: 'Conversion rate', percent: k?.period_conversion_rate ?? null, sublabel: 'of leads created in the period', ...deltaOf('conversion_rate') },
    {
      label: 'Won revenue',
      amount: k?.won_value ?? null,
      sublabel: k?.period_won_count ? `${fmtInt(k.period_won_count)} ordered quotations` : 'ordered quotations',
      ...deltaOf('won_value'),
    },
    {
      label: 'Win rate by value',
      percent: win ? win : null,
      sublabel: win ? `of decided quote value; flagged below ${LOW_WIN_RATE_PCT}%` : undefined,
      ...deltaOf('win_rate_by_value'),
    },
  ]
})

const overviewBrief = computed<Brief | null>(() => tabBriefs.value.overview ?? null)
const isEmpty = computed(() => !!data.value && !data.value.kpis?.total_leads)

const sumLeads = (rows: TrendPoint[]) => rows.reduce((s, r) => s + r.leads, 0)

const periodComparison = computed(() => data.value?.period_comparison)
const trendYoy = computed(() => periodComparison.value?.change_pct ?? null)
const trendTakeaway = computed(() => periodComparison.value?.takeaway ?? 'Lead intake by month')

const trendStrip = computed<StatItem[]>(() => {
  const t = trend.value
  const peak = t.reduce<TrendPoint | null>((m, p) => (!m || p.leads > m.leads ? p : m), null)
  const serverPeak = data.value?.trend_summary?.peak_month
  const last3 = t.slice(-3)
  const pc = periodComparison.value
  return [
    { label: 'Peak month', value: fmtInt(serverPeak?.leads ?? peak?.leads), sublabel: serverPeak?.month ?? peak?.month },
    { label: 'Last 3 months average', value: last3.length === 3 ? fmtInt(Math.round(sumLeads(last3) / 3)) : null, sublabel: 'leads per month' },
    {
      label: pc ? `Leads ${pc.current.label}` : 'Leads in the period',
      value: pc ? fmtInt(pc.current.leads) : null,
      delta: trendYoy.value,
      deltaBasis: period.value === 'TTM' ? 'PY' : undefined,
      deltaLabel: VS_PRIOR,
    },
    { label: pc ? `Leads ${pc.prior.label}` : 'Leads in the prior period', value: pc ? fmtInt(pc.prior.leads) : null },
  ]
})

const coverageStrip = computed<StatItem[]>(() => {
  const unassigned = territories.value.find((t) => t.territory === 'Unassigned')
  const top = owners.value
    .filter((o) => !lowSample(o.leads))
    .reduce<(typeof owners.value)[number] | null>((m, o) => (!m || o.conversion_rate > m.conversion_rate ? o : m), null)
  return [
    { label: 'Territories', value: fmtInt(territories.value.filter((t) => t !== unassigned).length || null), sublabel: unassigned ? 'plus Unassigned' : undefined },
    { label: 'Team conversion rate', percent: data.value?.kpis?.period_conversion_rate ?? null, sublabel: 'of leads created in the period' },
    {
      label: 'Best owner conversion rate',
      percent: top?.conversion_rate ?? null,
      sublabel: top ? `${top.owner}, n = ${fmtInt(top.leads)}` : `No owner has ${MIN_RATE_LEADS} leads yet`,
    },
    { label: 'Unassigned leads', value: fmtInt(unassigned?.leads) },
  ]
})


/** An owner's conversion rate minus the team rate, in percentage points: the one baseline for both the figure's colour and the gap printed beside it. */
function ownerGap(row: { leads: number; conversion_rate: number }): number | null {
  const team = data.value?.kpis?.period_conversion_rate
  return team == null || lowSample(row.leads) ? null : row.conversion_rate - team
}

/** Painted only above the leads floor and the noise limit; otherwise the neutral ink. */
function ownerGapInk(row: { leads: number; conversion_rate: number }): string {
  const gap = ownerGap(row)
  if (lowSample(row.leads)) return 'text-ink-gray-6'
  return gap != null && Math.abs(gap) >= OWNER_GAP_PP ? deltaInk(gap) : 'text-ink-gray-8'
}

// The payload carries no timestamp, so stamp the moment the data last arrived.
const updatedAt = ref<string>()
watch(data, (d) => { if (d) updatedAt.value = new Date().toISOString() }, { immediate: true })

const subtitle = computed(() => {
  const stale = data.value?.data_freshness?.days_stale
  if (stale === null || stale === undefined) return 'ERPNext CRM'
  return `ERPNext CRM, ${stale <= 1 ? 'up to date' : `last activity ${fmtDays(stale)} ago`}`
})

/** Proportional bar width for the funnel hero (stage count / total leads × 100). */
function funnelBarWidth(count: number): number {
  const max = funnel.value[0]?.count || 1
  return Math.round((count / max) * 100 * 10) / 10
}



/** The latest 12 calendar months with data, each beside the same month a year earlier. A month with no leads is absent from the payload, so the sequence is rebuilt and the gap is zero. */
const monthSeries = computed(() => {
  const rows = trend.value
  if (!rows.length) return []
  const byMonth = new Map(rows.map((r) => [r.month, r]))
  const shift = (m: string, n: number) => {
    const [y, mo] = m.split('-').map(Number)
    const t = y * 12 + (mo - 1) + n
    return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, '0')}`
  }
  const first = rows[0].month
  const last = rows[rows.length - 1].month
  const start = shift(last, -11) > first ? shift(last, -11) : first
  const out: { month: string; leads: number; converted: number; py: number | null }[] = []
  for (let m = start; m <= last; m = shift(m, 1)) {
    const py = shift(m, -12)
    out.push({
      month: m,
      leads: byMonth.get(m)?.leads ?? 0,
      converted: byMonth.get(m)?.converted ?? 0,
      py: py >= first ? (byMonth.get(py)?.leads ?? 0) : null,
    })
  }
  return out
})

/** The month still in progress (the latest month is the current calendar month) is incomplete, so its bar is not a drop. */
const monthInProgress = computed(() => {
  const last = monthSeries.value[monthSeries.value.length - 1]
  return last && last.month === new Date().toISOString().slice(0, 7) ? last.month : null
})
/** Numbered notes under the chart: where leads peaked and how many of that month's leads converted, and the incomplete month. */
const trendAnnotations = computed(() => {
  const rows = monthSeries.value
  const notes: { x: string; text: string; series: string }[] = []
  const peak = rows.reduce<(typeof rows)[number] | null>((m, r) => (!m || r.leads > m.leads ? r : m), null)
  if (peak && peak.leads > 0) {
    notes.push({
      x: peak.month,
      text: `Peak month: ${fmtInt(peak.leads)} leads, ${fmtInt(peak.converted)} converted (${fmtPct((peak.converted / peak.leads) * 100)})`,
      series: 'Leads AC',
    })
  }
  if (monthInProgress.value) {
    notes.push({ x: monthInProgress.value, text: `${monthInProgress.value} is still in progress, so its bars are incomplete`, series: 'Leads AC' })
  }
  return notes
})

const trendConfig = computed(() => ({
  data: monthSeries.value.map((r) => ({ month: r.month, 'Leads PY': r.py, 'Leads AC': r.leads, 'Converted AC': r.converted })),
  title: '',
  xAxis: { key: 'month', type: 'category' as const },
  yAxis: { title: '', yMin: 0 },
  annotations: trendAnnotations.value,
  series: [
    ...(monthSeries.value.some((r) => r.py !== null) ? [{ name: 'Leads PY', type: 'bar' as const, scenario: 'PY' as const }] : []),
    { name: 'Leads AC', type: 'bar' as const, scenario: 'AC' as const, annotate: ['latest'] as 'latest'[] },
    { name: 'Converted AC', type: 'bar' as const, overlay: true, color: themeColor('--app-accent') },
  ],
}))


const maxTerritoryRate = computed(() =>
  Math.max(0, ...territories.value.map((t) => (t.leads > 0 ? (t.converted / t.leads) * 100 : 0))),
)

function territoryRate(row: { leads: number; converted: number }): number {
  return row.leads > 0 ? (row.converted / row.leads) * 100 : 0
}


</script>
