<script setup lang="ts">
defineOptions({ name: 'MachineLearning' })
/**
 * The Machine Learning dashboard.
 *
 * Deliberately not a copy of the domain charts, and deliberately small. A model
 * belongs beside the thing it predicts: lead win probability is a tab on
 * Marketing & CRM, ledger anomalies a tab on Risk. What has nowhere else to
 * live is the state of the models themselves, and the runtime they depend on.
 *
 * The health table exists because every model in this app degrades silently.
 * The forecasters fell back to a moving average for months because statsmodels
 * was never installed, and nothing on any page said so. A model that reports
 * its actual method, the rows it used and its measured quality cannot fail that
 * way unnoticed.
 */
import { computed, ref } from 'vue'
import { Button } from 'frappe-ui'
import { useRoute } from 'vue-router'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { createToast } from '../helpers/toasts'
import { apiCall, readFrappeError } from '../helpers/api'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import { useDrillDown } from '../composables/useDrillDown'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import SectionHeader from '../components/SectionHeader.vue'
import StatusDot from '../components/StatusDot.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import type { AttentionItem } from '../components/AttentionList.vue'
import type { StatItem } from '../components/StatStrip.vue'
import type { Brief } from '../components/TabBrief.vue'
import RefreshButton from '../components/RefreshButton.vue'
import { dashboardTitle } from '../helpers/dashboards'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import { NO_VALUE, formatCount, formatDate, formatDateTime, formatRelative } from '../utils/format'


const route = useRoute()
const ML_ENDPOINT = 'nakhoda.api.intelligence.model_ops.get_ml_detail'
const drillDown = useDrillDown()

interface ModelRow {
  key: string
  label: string
  kind: string
  gate: string
  trained_at: string | null
  state: 'trained' | 'never_trained' | 'blocked_on_data' | 'error'
  method: string | null
  rows: number | null
  quality: string | null
  baseline: { model_smape: number | null; naive_smape: number; n: number | null; basis: string | null } | null
  detail: string | null
}

type DataRow = {
  doctype: string
  used_by: string
  rows: number | null
  state: 'populated' | 'empty' | 'absent'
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
} = useIntelligenceDashboard<{
  models: ModelRow[]
  trained: number
  total: number
  libraries: Record<string, string | null>
  libraries_missing: string[]
  data: DataRow[]
}>({
  url: 'nakhoda.api.intelligence.model_ops.model_health',
  cache: 'ml-model-health',
})

const models = computed<ModelRow[]>(() => data.value?.models ?? [])
const totalCount = computed(() => data.value?.total ?? 0)

/** The runtime the models actually got, rather than the one requirements-ml.txt
 * asks for. A version mismatch between two benches is what silently changes a
 * model's behaviour, so the version is the value worth showing, not a tick. */
const libraries = computed(() =>
  Object.entries(data.value?.libraries ?? {}).map(([name, version]) => ({
    name,
    version,
  })),
)
const librariesMissing = computed(() => data.value?.libraries_missing ?? [])

/** Row counts behind each module. An empty table and an uninstalled app look
 * the same on a chart of zeros and call for opposite responses, so `absent` is
 * kept distinct from `empty`. */
const dataRows = computed<DataRow[]>(() => data.value?.data ?? [])
/** Source tables ranked by rows, largest first, absent doctypes last. */
const rankedRows = computed<DataRow[]>(() =>
  [...dataRows.value].sort((a, b) => (a.state === 'absent' ? 1 : 0) - (b.state === 'absent' ? 1 : 0) || (b.rows ?? 0) - (a.rows ?? 0)),
)
const maxSourceRows = computed(() => Math.max(1, ...dataRows.value.map((r) => r.rows ?? 0)))
const maxModelRows = computed(() => Math.max(1, ...models.value.map((m) => m.rows ?? 0)))
/** Counts are compact on the page and exact in the tooltip. */
const compactCount = (n: number) => formatCount(n, { compact: true })
const barWidth = (n: number | null, max: number) => `${((n ?? 0) / max) * 100}%`
const mlSources = computed(() => dataRows.value.map((r) => r.doctype))
/** The payload carries no timestamp: the state is as of the latest training run, or today's date when nothing has trained. */
const retrievedOn = computed(() => {
  const latest = models.value.map((m) => m.trained_at).filter((t): t is string => !!t).sort().pop()
  return formatDate(latest ?? new Date().toISOString())
})

const emptySources = computed(() => dataRows.value.filter((row) => row.state === 'empty'))
const absentSources = computed(() => dataRows.value.filter((row) => row.state === 'absent'))

const retraining = ref<string | null>(null)

type RetrainOutcome = { variant: 'success' | 'warning' | 'error'; title: string; message: string }

/** Recompute one model against current data. The endpoint runs synchronously
 * and answers with the fresh payload -- there is no queue behind this. */
async function recompute(model: ModelRow): Promise<RetrainOutcome> {
  try {
    const result = (await apiCall('nakhoda.api.intelligence.model_ops.retrain', { model: model.key })) as
      | Record<string, unknown>
      | null
    const innerStatus = result?.status as string | undefined
    if (innerStatus === 'error') {
      return { variant: 'error', title: 'Recompute failed', message: (result?.message as string) || `${model.label}: recompute failed` }
    }
    if (innerStatus === 'insufficient_data') {
      return { variant: 'warning', title: 'Not enough data', message: (result?.message as string) || `${model.label}: not enough data yet` }
    }
    return { variant: 'success', title: 'Recomputed', message: `${model.label}: recomputed from current data` }
  } catch (e: unknown) {
    return { variant: 'error', title: 'Could not recompute', message: readFrappeError(e, 'Unknown error').message }
  }
}

async function retrain(model: ModelRow) {
  retraining.value = model.key
  const outcome = await recompute(model)
  retraining.value = null
  createToast(outcome)
  reload()
}

async function retrainAll() {
  retraining.value = 'all'
  let failed = 0
  for (const model of models.value) {
    if ((await recompute(model)).variant !== 'success') failed += 1
  }
  retraining.value = null
  createToast(
    failed
      ? { variant: 'warning', title: 'Recomputed with problems', message: `${failed} of ${models.value.length} models could not be recomputed` }
      : { variant: 'success', title: 'Recomputed', message: `All ${models.value.length} models recomputed from current data` },
  )
  reload()
}

/** The backend names the metric "sMAPE"; the page says what it measures. A note that only restates the method is not a quality. */
function plainQuality(quality: string | null, method: string | null): string {
  if (!quality || (method && quality.toLowerCase().includes(method.replace(/_/g, ' ').toLowerCase()))) return NO_VALUE
  return quality.replace(/\bsMAPE\b/g, 'Forecast error')
}

/** Error of the model beside the same-weekday-last-week baseline on the same days, one decimal. */
const baselinePct = (v: number | null) => (v === null ? NO_VALUE : `${v.toFixed(1)}%`)

/** A requirement of "None; ..." reads as an error; say what it means. */
function gateLabel(gate: string): string {
  return gate.replace(/^None;\s*/i, 'No extra data needed: ')
}

const STATE_SEVERITY: Record<ModelRow['state'], string> = {
  trained: 'low',
  never_trained: 'none',
  blocked_on_data: 'medium',
  error: 'critical',
}
const STATE_LABEL: Record<ModelRow['state'], string> = {
  trained: 'Trained',
  never_trained: 'Never trained',
  blocked_on_data: 'Not enough data',
  error: 'Failed',
}

const attentionModels = computed(() => models.value.filter((m) => m.state !== 'trained'))

const failedModels = computed(() => models.value.filter((m) => m.state === 'error'))

/** The verdict names the problem; the strip counts it and the exception rows name each case. */
const brief = computed<Brief>(() => {
  if (librariesMissing.value.length) return { severity: 'high', headline: 'Missing libraries are stopping models from training' }
  if (failedModels.value.length) return { severity: 'high', headline: 'A model failed its last training run' }
  if (attentionModels.value.length) return { severity: 'medium', headline: 'Some models are not trained yet' }
  if (emptySources.value.length || absentSources.value.length) {
    return { severity: 'medium', headline: 'Every model is trained, but some source tables have no data' }
  }
  return { severity: 'none', headline: 'All models are trained on populated data' }
})

/** Each figure is judged against the total it could reach, which the payload carries. */
const kpis = computed<StatItem[]>(() => {
  const trained = data.value?.trained ?? 0
  const populated = dataRows.value.filter((r) => r.state === 'populated').length
  const present = libraries.value.filter((l) => l.version).length
  return [
    { label: 'Models trained', value: trained, target: totalCount.value, sublabel: `${trained} of ${totalCount.value}` },
    { label: 'Source tables with data', value: populated, target: dataRows.value.length, sublabel: `${populated} of ${dataRows.value.length}` },
    { label: 'ML libraries present', value: present, target: libraries.value.length, sublabel: `${present} of ${libraries.value.length}` },
  ]
})

/** Binary: a model is either trained or it is not; the label beside the dot says which not. */
const stateDot = (state: ModelRow['state']) => (state === 'trained' ? 'low' : 'high')

const exceptions = computed<AttentionItem[]>(() => {
  const items: AttentionItem[] = []
  if (librariesMissing.value.length) {
    items.push({ severity: 'high', text: `${librariesMissing.value.join(', ')} missing on this host`, consequence: 'Models that need them cannot train' })
  }
  for (const m of [...failedModels.value, ...attentionModels.value.filter((x) => x.state !== 'error')]) {
    items.push({
      severity: STATE_SEVERITY[m.state],
      text: `${m.label}: ${STATE_LABEL[m.state].toLowerCase()}`,
      consequence: m.detail ?? undefined,
      link: m.state === 'blocked_on_data' ? undefined : { label: 'Retrain', onClick: () => retrain(m) },
    })
  }
  const empty = emptySources.value.length
  if (empty) {
    items.push({ severity: 'medium', text: `${empty} source ${empty === 1 ? 'table is' : 'tables are'} empty`, consequence: 'Dashboards over them report zeros, not findings' })
  }
  const absent = absentSources.value.length
  if (absent) {
    items.push({ severity: 'medium', text: `${absent} source ${absent === 1 ? 'doctype is' : 'doctypes are'} not installed`, consequence: 'Dashboards over them cannot run' })
  }
  return items
})

/** Methods arrive as code names (`linear_trend`); the page says them in words. */
function methodLabel(method: string | null): string {
  if (!method) return NO_VALUE
  const words = method.replace(/_/g, ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}
</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      subtitle="Every model the app trains, and the runtime it depends on"
      unit="Models and source tables on this site"
      measure="Model state, row counts and library versions"
      :period="`Current state, retrieved ${retrievedOn}`"
      :loading="loading"
      :refreshing="refreshing"
      :error="error"
      :is-permission-error="isPermissionError"
      :warming="warming"
      :not-implemented="notImplemented"
      :not-implemented-message="notImplementedMessage"
      :has-data="hasData"
      subject="model health"
      permission-hint="Ask an administrator for model health read access."
      :kpi-count="3"
      @retry="retry"
    >
      <template #actions>
        <Button variant="subtle" :loading="retraining === 'all'" @click="retrainAll()">Retrain all</Button>
        <RefreshButton :loading="refreshing" @click="reload()" />
      </template>
    <OverviewTemplate
      class="p-4 md:p-6"
      :brief="brief"
      :kpis="kpis"
      :exceptions="exceptions"
      :sources="mlSources"
      footnote="Counts are current, not a period. The count of models trained is shown against the number the app defines."
      :retrieved="retrievedOn"
    >
      <template #panels>
      <!-- ── Model health ─────────────────────────────────────────────── -->
      <section class="min-w-0 lg:col-span-2">
        <SectionHeader
          title="Models"
          :level="2"
        />


        <div
          class="mt-3 bg-surface-white border border-outline-gray-1 rounded-lg overflow-x-auto"
        >
          <List
            class="list-row-px-4 min-w-[56rem] text-sm"
            :columns="['minmax(0,1.6fr)', 'minmax(0,1.3fr)', 'minmax(0,1fr)', '7rem', 'minmax(0,1fr)', '9rem', '6rem']"
          >
            <ListHeader class="h-11 [&>*]:text-ink-gray-6">
              <ListHeaderCell>Model</ListHeaderCell>
              <ListHeaderCell>State</ListHeaderCell>
              <ListHeaderCell>Method in use</ListHeaderCell>
              <ListHeaderCell class="justify-end">Rows</ListHeaderCell>
              <ListHeaderCell>Quality</ListHeaderCell>
              <ListHeaderCell>Last trained</ListHeaderCell>
              <ListHeaderCell><span class="sr-only">Actions</span></ListHeaderCell>
            </ListHeader>
            <ListRows :items="models" row-key="key">
              <template #default="{ item: model }">
                <ListRow>
                  <ListCell class="self-start py-3">
                    <div class="min-w-0">
                      <p class="font-medium text-ink-gray-9">{{ model.label }}</p>
                      <p class="text-xs text-ink-gray-6 mt-0.5">{{ model.kind }}</p>
                      <p class="text-xs text-ink-gray-6 mt-1">{{ gateLabel(model.gate) }}</p>
                    </div>
                  </ListCell>
                  <ListCell class="self-start py-3">
                    <div class="min-w-0">
                      <StatusDot :severity="stateDot(model.state)" :label="STATE_LABEL[model.state]" />
                      <p v-if="model.detail" class="text-xs text-ink-gray-6 mt-1 max-w-xs">
                        {{ model.detail }}
                      </p>
                    </div>
                  </ListCell>
                  <ListCell class="self-start py-3 text-ink-gray-8">{{ methodLabel(model.method) }}</ListCell>
                  <ListCell class="self-start justify-end py-3 text-ink-gray-8 tnum">
                    <div v-if="model.rows !== null" class="w-full text-right">
                      <span :title="formatCount(model.rows)">{{ compactCount(model.rows) }}</span>
                      <div class="mt-1 h-2 w-full bg-surface-gray-1" aria-hidden="true">
                        <div class="h-2 bg-accent" :style="{ width: barWidth(model.rows, maxModelRows) }"></div>
                      </div>
                    </div>
                    <template v-else>{{ NO_VALUE }}</template>
                  </ListCell>
                  <ListCell class="self-start py-3 text-ink-gray-8">
                    {{ plainQuality(model.quality, model.method) }}
                    <p v-if="model.baseline" class="mt-1 text-xs text-ink-gray-7" :title="model.baseline.basis ?? undefined">
                      On {{ model.baseline.n }} days: model {{ baselinePct(model.baseline.model_smape) }}, naive {{ baselinePct(model.baseline.naive_smape) }}
                      <template v-if="model.baseline.model_smape !== null">({{ model.baseline.model_smape <= model.baseline.naive_smape ? 'model is closer' : 'naive is closer' }})</template>
                    </p>
                  </ListCell>
                  <ListCell class="self-start whitespace-nowrap py-3 text-ink-gray-7">
                    <span :title="model.trained_at ? formatRelative(model.trained_at) : undefined">{{ model.trained_at ? formatDateTime(model.trained_at) : 'Never' }}</span>
                  </ListCell>
                  <ListCell class="self-start justify-end py-3">
                    <Button
                      variant="ghost"
                      icon="lucide-refresh-cw"
                      :aria-label="`Retrain ${model.label}`"
                      :title="`Retrain ${model.label}`"
                      :loading="retraining === model.key || retraining === 'all'"
                      @click="retrain(model)"
                    />
                  </ListCell>
                </ListRow>
              </template>
            </ListRows>
          </List>
        </div>
      </section>

          <!-- Libraries -->
          <div class="bg-surface-white border border-outline-gray-1 rounded-lg p-4">
            <SectionHeader title="ML libraries" variant="caption" :level="3" />
            <div v-if="librariesMissing.length" class="text-sm text-neg mt-2">
              <p>
                Not importable on this host: {{ librariesMissing.join(', ') }}. Models needing
                them cannot train.
              </p>
              <!-- Deliberately not a button. Installing packages is a deploy-time
                   action: it writes to the bench virtualenv, takes minutes, and
                   on an image-based host like Frappe Cloud a runtime install is
                   discarded on the next container start. The page reports; the
                   operator deploys. -->
              <p class="mt-1 text-ink-gray-6">
                Managed host (Frappe Cloud): redeploy the bench group; the image build
                installs them. Self-hosted:
                <code>bench setup requirements</code>, then restart.
              </p>
            </div>
            <p v-else class="text-sm text-ink-gray-6 mt-2">
              All five present. Versions are what the models actually ran against.
            </p>
            <dl class="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5">
              <template v-for="lib in libraries" :key="lib.name">
                <dt class="text-sm text-ink-gray-7">{{ lib.name }}</dt>
                <dd
                  class="text-sm text-right tnum"
                  :class="lib.version ? 'text-ink-gray-9' : 'text-neg font-medium'"
                >
                  {{ lib.version ?? 'missing' }}
                </dd>
              </template>
            </dl>
          </div>

          <!-- Source data -->
          <div class="bg-surface-white border border-outline-gray-1 rounded-lg p-4">
            <SectionHeader title="Row counts by source doctype" variant="caption" :level="3" />
            <p class="text-sm mt-2 text-ink-gray-6">
              <template v-if="emptySources.length">
                {{ emptySources.length }} of {{ dataRows.length }} tables have nothing to
                analyse. Dashboards over them report zeros, not findings.
              </template>
              <template v-if="absentSources.length">
                {{ absentSources.length }} of {{ dataRows.length }} have no doctype on this site.
              </template>
              <template v-if="!emptySources.length && !absentSources.length">Every module has data behind it.</template>
            </p>
            <ul class="mt-3 space-y-2">
              <li
                v-for="row in rankedRows"
                :key="row.doctype"
                class="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_4rem] items-center gap-3 text-sm"
              >
                <span class="truncate text-ink-gray-7" :title="row.used_by">{{ row.doctype }}</span>
                <div class="h-2 w-full bg-surface-gray-1" aria-hidden="true">
                  <div class="h-2 bg-accent" :style="{ width: barWidth(row.state === 'absent' ? 0 : row.rows, maxSourceRows) }"></div>
                </div>
                <span
                  class="text-right tnum"
                  :class="row.state === 'populated' ? 'cursor-pointer text-ink-gray-9 hover:underline' : 'text-ink-gray-7'"
                  :title="row.state === 'absent' ? undefined : formatCount(row.rows ?? 0)"
                  :role="row.state === 'populated' ? 'button' : undefined"
                  :tabindex="row.state === 'populated' ? 0 : undefined"
                  @click="row.state === 'populated' && drillDown.open(ML_ENDPOINT, row.doctype, { metric: 'data_volume', doctype: row.doctype })"
                  @keydown.enter.prevent="row.state === 'populated' && drillDown.open(ML_ENDPOINT, row.doctype, { metric: 'data_volume', doctype: row.doctype })"
                  @keydown.space.prevent="row.state === 'populated' && drillDown.open(ML_ENDPOINT, row.doctype, { metric: 'data_volume', doctype: row.doctype })"
                >{{ row.state === 'absent' ? 'no doctype' : compactCount(row.rows ?? 0) }}</span>
              </li>
            </ul>
          </div>
      </template>
    </OverviewTemplate>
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
