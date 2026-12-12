<template>
  <IntelligenceDashboardShell
    title="Board presentations"
    :unit="presentationData.metadata?.company"
    :measure="`${selectedDashboardLabel} board pack`"
    :period="presentationData.metadata?.period"
    :has-data="true"
    subject="board presentations"
  >
    <template #actions>
      <label class="flex items-center gap-2 text-sm font-medium text-ink-gray-7">
        Dashboard
        <Select
          v-model="selectedDashboardType"
          :options="dashboardTypeOptions"
        />
      </label>

      <label class="flex items-center gap-2 text-sm font-medium text-ink-gray-7">
        Type
        <Select
          v-model="presentationType"
          :options="presentationTypeOptions"
        />
      </label>

      <label v-if="!embedded" class="flex items-center gap-2 text-sm font-medium text-ink-gray-7">
        Period
        <IntelligenceDateFilter v-model="deckPeriod" :options="FISCAL_PERIOD_RANGES" />
      </label>

      <Button @click="generatePresentation" :loading="generating" variant="solid" theme="gray">
        <template #prefix><FileText class="w-4 h-4" /></template>
        Generate
      </Button>

      <template v-if="presentationEnabled">
        <Button @click="toggleFullscreen" variant="outline">
          <template #prefix><Maximize class="w-4 h-4" /></template>
          Fullscreen
        </Button>

        <Button @click="exportPresentation" variant="outline">
          <template #prefix><Download class="w-4 h-4" /></template>
          Export
        </Button>

        <Button @click="resetPresentation" variant="subtle">
          <template #prefix><X class="w-4 h-4" /></template>
          Reset
        </Button>
      </template>
    </template>

    <div v-if="generating" class="flex items-center justify-center" style="min-height: 60vh">
      <div class="text-center">
        <LoadingIndicator class="h-12 w-12 mx-auto mb-4 text-ink-gray-6" />
        <p class="text-ink-gray-8 font-medium">Generating board-ready presentation</p>
        <p class="text-sm text-ink-gray-7 mt-1">Reading {{ selectedDashboardLabel }} data</p>
      </div>
    </div>

    <div v-else-if="error" class="flex items-center justify-center" style="min-height: 60vh">
      <div class="text-center">
        <p class="mt-4 text-ink-gray-9 font-medium">Failed to generate presentation</p>
        <p class="text-ink-gray-6 mt-1">{{ error }}</p>
        <Button @click="generatePresentation" class="mt-4" variant="solid" theme="gray">
          Try again
        </Button>
      </div>
    </div>

    <div v-else-if="!presentationEnabled && !isFullscreen" class="flex items-center justify-center" style="min-height: 60vh">
      <div class="text-center max-w-md">
        <h2 class="text-xl font-semibold text-ink-gray-9 mb-2">No presentation generated</h2>
        <p class="text-ink-gray-7 mb-6">
          Select a dashboard and click <strong>Generate</strong> to build a board pack: the key message, the situation, the evidence and the decisions needed.
        </p>
        <Button @click="generatePresentation" variant="solid" theme="gray" size="lg">
          <template #prefix><FileText class="w-4 h-4" /></template>
          Generate presentation
        </Button>
      </div>
    </div>

    <div v-if="isFullscreen" class="fullscreen-presentation fixed inset-0 z-50 overflow-auto bg-surface-white">
      <div class="flex items-center justify-between gap-4 border-b border-outline-gray-1 px-8 py-3">
        <nav aria-label="Sections" class="flex flex-wrap items-center gap-x-4 text-sm">
          <span
            v-for="s in sections"
            :key="s"
            :class="s === currentSection ? 'font-semibold text-ink-gray-9' : 'text-ink-gray-7'"
            :aria-current="s === currentSection ? 'step' : undefined"
          >{{ s }}</span>
        </nav>
        <div class="flex items-center gap-2">
          <span class="tnum text-sm text-ink-gray-7">{{ currentSlide }} of {{ totalSlides }}</span>
          <Button @click="previousSlide" variant="ghost" :icon="ChevronLeft" label="Previous slide" />
          <Button @click="nextSlide" variant="ghost" :icon="ChevronRight" label="Next slide" />
          <Button @click="exitFullscreen" variant="ghost" :icon="X" label="Exit fullscreen" />
        </div>
      </div>

      <div class="mx-auto w-full max-w-6xl pb-16">
        <PresentationSlide v-if="currentSlideData" :slide="currentSlideData" :fullscreen="true" />
      </div>

      <div class="fixed bottom-4 left-1/2 -translate-x-1/2">
        <div class="flex space-x-2" role="tablist" aria-label="Slide navigation">
          <button
            v-for="n in totalSlides"
            :key="n"
            role="tab"
            :aria-selected="n === currentSlide"
            :aria-label="`Go to slide ${n}: ${slideTitle(n)}`"
            :title="slideTitle(n)"
            @click="goToSlide(n)"
            class="size-3 rounded-full"
            :class="n === currentSlide ? 'bg-surface-gray-7' : 'bg-surface-gray-3 hover:bg-surface-gray-4'"
          ></button>
        </div>
      </div>
    </div>

    <div v-else-if="presentationEnabled" class="presentation-view space-y-8">
      <PresentationSlide v-for="slide in presentationData.slides" :key="slide.id" :slide="slide" :fullscreen="false" />
    </div>

    <Dialog
      v-model="showExportModal"
      title="Export presentation"
      :actions="[
        { label: 'Cancel', variant: 'outline', onClick: () => { showExportModal = false } },
        { label: 'Export', variant: 'solid', loading: exporting, onClick: performExport }
      ]"
    >
      <template #default>
        <div class="space-y-6">
          <div>
            <label class="block text-sm font-medium text-ink-gray-7 mb-2">Export format</label>
            <div class="space-y-3">
              <label
                v-for="format in exportFormats"
                :key="format.value"
                class="flex items-center"
                :class="format.disabled ? 'opacity-60 cursor-not-allowed' : 'cursor-pointer'"
                :aria-disabled="format.disabled ? 'true' : undefined"
              >
                <input
                  type="radio"
                  v-model="exportFormat"
                  :value="format.value"
                  :disabled="format.disabled"
                  class="h-4 w-4 border-outline-gray-2 disabled:cursor-not-allowed"
                />
                <span class="ml-3">
                  <span class="font-medium" :class="format.disabled ? 'text-ink-gray-5' : 'text-ink-gray-8'">{{ format.label }}</span>
                  <span class="text-sm text-ink-gray-7 block">{{ format.description }}</span>
                </span>
              </label>
            </div>
          </div>

          <div>
            <label class="block text-sm font-medium text-ink-gray-7 mb-2">Export options</label>
            <div class="space-y-2">
              <label class="flex items-center">
                <input type="checkbox" v-model="exportOptions.includeCharts" class="rounded border-outline-gray-2" />
                <span class="ml-2 text-sm text-ink-gray-7">Include charts and visualizations</span>
              </label>
              <label class="flex items-center">
                <input type="checkbox" v-model="exportOptions.includeTables" class="rounded border-outline-gray-2" />
                <span class="ml-2 text-sm text-ink-gray-7">Include data tables</span>
              </label>
              <label class="flex items-center">
                <input type="checkbox" v-model="exportOptions.includeRecommendations" class="rounded border-outline-gray-2" />
                <span class="ml-2 text-sm text-ink-gray-7">Include recommendations</span>
              </label>
              <label class="flex items-center">
                <input type="checkbox" v-model="exportOptions.companyBranding" class="rounded border-outline-gray-2" />
                <span class="ml-2 text-sm text-ink-gray-7">Include company branding</span>
              </label>
            </div>
          </div>

          <p v-if="exportFormat !== 'json'" class="text-sm text-ink-gray-7">
            Options above are recorded with the export request but not yet applied to its content.
          </p>

          <div v-if="exportError" class="rounded-lg bg-surface-red-1 border border-outline-red-2 px-3 py-2">
            <p class="text-sm text-neg">{{ exportError }}</p>
          </div>
        </div>
      </template>
    </Dialog>
  </IntelligenceDashboardShell>
</template>

<script setup lang="ts">
defineOptions({ name: 'BoardPresentationMode' })
import { ref, computed, onMounted, onUnmounted } from 'vue'
import {
  Button,
  Dialog,
  Select,
  LoadingIndicator,
} from 'frappe-ui'
import {
  FileText,
  Maximize,
  Download,
  ChevronLeft,
  ChevronRight,
  X,
} from 'lucide-vue-next'
import PresentationSlide from './PresentationSlide.vue'
import { apiCall, apiCallEnvelope } from '../helpers/api'
import { BOARD_DASHBOARD_OPTIONS, BOARD_PRESENTATION_SOURCES } from '../helpers/dashboards'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import IntelligenceDateFilter from '../components/IntelligenceDateFilter.vue'
import { FISCAL_PERIOD_RANGES, encodeCustomRange } from '../utils/dateRangePresets'

/** One slide from `_generate_*_slides` (`presentation_service.py`); shape varies by slide `type`, so only `id` is load-bearing here. */
interface PresentationSlideData {
  id?: string | number
  type?: string
  section?: string
  content?: { title?: string }
  [key: string]: unknown
}
/** Response of `generate_presentation_data` (`presentation_service.py`). */
interface PresentationData {
  metadata?: {
    dashboard_type?: string
    company?: string
    currency?: string
    period?: string
    retrieved_at?: string
    sources?: string[]
  }
  slides?: PresentationSlideData[]
  error?: string
}
/** `apiCall` unwraps the `{status, data, message}` envelope of
 * `export_presentation_powerpoint` / `export_presentation_pdf`, so this is its `data`. */
interface PresentationExportResult {
  download_ready?: boolean
  [key: string]: unknown
}

// Props (optional - component works standalone or embedded)
const props = withDefaults(
  defineProps<{
    dashboardType?: string
    dashboardData?: Record<string, unknown>
  }>(),
  { dashboardType: '', dashboardData: () => ({}) },
)

// From `helpers/dashboards`. The previous six-entry list both under- and
// over-shot: seven domains could not be presented at all, while `operations`
// named a dashboard that has never existed and `budget` named one that
// dissolved into Finance, so selecting either sent the server a dead identity.
const dashboardTypeOptions = BOARD_DASHBOARD_OPTIONS
const selectedDashboardLabel = computed(
  () => dashboardTypeOptions.find((o) => o.value === selectedDashboardType.value)?.label ?? selectedDashboardType.value,
)

const presentationTypeOptions = [
  { value: 'executive', label: 'Executive summary' },
  { value: 'detailed', label: 'Detailed analysis' },
  { value: 'comparison', label: 'Comparison to target' },
]

const selectedDashboardType = ref(props.dashboardType || 'executive')
const deckPeriod = ref('YTD')
/** Embedded callers hand over data for their own period, so the selector has nothing to drive. */
const embedded = computed(() => Object.keys(props.dashboardData).length > 0)
const presentationEnabled = ref(false)
const presentationType = ref('executive')
const isFullscreen = ref(false)
const generating = ref(false)
const error = ref<string | null>(null)
const exporting = ref(false)
const exportError = ref<string | null>(null)
const showExportModal = ref(false)
const currentSlide = ref(1)
const presentationData = ref<PresentationData>({})

const exportFormat = ref('json')
const exportOptions = ref({
  includeCharts: true,
  includeTables: true,
  includeRecommendations: true,
  companyBranding: true
})

const exportFormats = [
  {
    value: 'powerpoint',
    label: 'PowerPoint (.pptx)',
    description: 'Coming soon',
    disabled: true,
  },
  {
    value: 'pdf',
    label: 'PDF Document (.pdf)',
    description: 'Coming soon',
    disabled: true,
  },
  {
    value: 'html',
    label: 'Web Page (.html)',
    description: 'Coming soon',
    disabled: true,
  },
  {
    value: 'json',
    label: 'JSON Data (.json)',
    description: 'Structured data for custom processing',
    disabled: false,
  },
]

const totalSlides = computed(() => {
  return presentationData.value.slides?.length || 0
})

const currentSlideData = computed(() => {
  if (!presentationData.value.slides || currentSlide.value < 1 || currentSlide.value > totalSlides.value) {
    return null
  }
  return presentationData.value.slides[currentSlide.value - 1]
})

/** Sections in deck order, so the fullscreen header can show where the talk is. */
const sections = computed(() => [
  ...new Set((presentationData.value.slides ?? []).map((s) => s.section).filter((s): s is string => !!s)),
])
const currentSection = computed(() => currentSlideData.value?.section)
const slideTitle = (n: number) => presentationData.value.slides?.[n - 1]?.content?.title ?? `Slide ${n}`

const activeDashboardData = computed(() => {
  return Object.keys(props.dashboardData).length > 0 ? props.dashboardData : fetchedDashboardData.value
})

// Root defect (audit t_8036df14): this component had no data source of its
// own -- normal (non-embedded) visits are the only reachable path (no
// caller anywhere passes `dashboardData`, see router.ts), so every real
// visit sent the backend an empty `{}` and every slide fell through to
// generic boilerplate. Fetch the same live endpoint(s) the selected
// dashboard's own page calls (BOARD_PRESENTATION_SOURCES) so the board pack
// is built from the same audited numbers, not a separate/stale computation.
const fetchedDashboardData = ref<Record<string, unknown>>({})

/**
 * How each source takes the period. `preset`: it reads MTD/QTD/YTD/TTM (or a custom range) as `period`.
 * `range`: it reads its own vocabulary, so it gets the resolved window as a custom range under `param`.
 * Sources not listed (price, machine learning, risk, ESG) take no period; the deck says so on the title slide.
 */
const SOURCE_PERIOD: Record<string, { param: 'period' | 'date_filter'; as: 'preset' | 'range' }> = {
  'nakhoda.api.intelligence.executive.get_executive_summary': { param: 'period', as: 'preset' },
  'nakhoda.api.intelligence.manufacturing.get_manufacturing_overview': { param: 'period', as: 'preset' },
  'nakhoda.api.intelligence.marketing.get_marketing_overview': { param: 'period', as: 'preset' },
  'nakhoda.api.intelligence.hr.get_hr_overview': { param: 'period', as: 'preset' },
  'nakhoda.api.intelligence.tax.tax_intelligence': { param: 'period', as: 'range' },
  'nakhoda.api.intelligence.sales.sales_intelligence': { param: 'date_filter', as: 'range' },
  'nakhoda.api.intelligence.customer.customer_intelligence': { param: 'date_filter', as: 'range' },
  'nakhoda.api.intelligence.financial.financial_intelligence': { param: 'date_filter', as: 'range' },
  'nakhoda.api.intelligence.procurement.procurement_intelligence': { param: 'date_filter', as: 'range' },
  'nakhoda.api.intelligence.inventory.inventory_intelligence': { param: 'date_filter', as: 'range' },
}

interface DeckWindow {
  period_start: string
  period_end: string
}

async function fetchLiveDashboardData(dashboardType: string, period: string): Promise<Record<string, unknown>> {
  const urls: string[] = BOARD_PRESENTATION_SOURCES[dashboardType] || []
  const resolved = await apiCall<DeckWindow>('nakhoda.api.intelligence.executive.get_deck_period', { period })
  const range = encodeCustomRange({ start: resolved.period_start, end: resolved.period_end })
  // A cold cache answers `warming` (null data) while it computes; generating
  // from that produced an empty board pack. Poll each source until it lands.
  const fetchSource = async (url: string): Promise<Record<string, unknown> | null> => {
    const how = SOURCE_PERIOD[url]
    const params = how ? { [how.param]: how.as === 'preset' ? period : range } : undefined
    for (let attempt = 0; attempt < 30; attempt++) {
      const { data, warming } = await apiCallEnvelope<Record<string, unknown>>(url, params)
      if (!warming) return data
      await new Promise((resolve) => setTimeout(resolve, 3000))
    }
    return null
  }
  const results = await Promise.all(urls.map(fetchSource))
  const loaded = results.filter((r): r is Record<string, unknown> => r !== null)
  // `requested_period` is what the title slide states when a payload carries no window of its own.
  return Object.assign({ dashboard_type: dashboardType, requested_period: { start: resolved.period_start, end: resolved.period_end } }, ...loaded)
}

const generatePresentation = async () => {
  generating.value = true
  error.value = null

  try {
    if (Object.keys(props.dashboardData).length === 0) {
      fetchedDashboardData.value = await fetchLiveDashboardData(selectedDashboardType.value, deckPeriod.value)
    }

    const result = await apiCall<PresentationData>('nakhoda.api.intelligence.general.generate_presentation_data', {
      dashboard_type: selectedDashboardType.value,
      dashboard_data: activeDashboardData.value,
      presentation_type: presentationType.value
    })

    if (result && !result.error) {
      presentationData.value = result
      presentationEnabled.value = true
      currentSlide.value = 1
    } else {
      throw new Error(result?.error || 'Failed to generate presentation')
    }
  } catch (err) {
    console.error('Error generating presentation:', err)
    error.value = err instanceof Error ? err.message : 'Failed to generate presentation'
  } finally {
    generating.value = false
  }
}

const resetPresentation = () => {
  presentationEnabled.value = false
  isFullscreen.value = false
  presentationData.value = {}
  fetchedDashboardData.value = {}
  currentSlide.value = 1
  error.value = null
}

const toggleFullscreen = () => {
  isFullscreen.value = !isFullscreen.value
}

const exitFullscreen = () => {
  isFullscreen.value = false
}

const nextSlide = () => {
  if (currentSlide.value < totalSlides.value) {
    currentSlide.value++
  }
}

const previousSlide = () => {
  if (currentSlide.value > 1) {
    currentSlide.value--
  }
}

const goToSlide = (slideNumber: number) => {
  if (slideNumber >= 1 && slideNumber <= totalSlides.value) {
    currentSlide.value = slideNumber
  }
}

const exportPresentation = () => {
  exportError.value = null
  showExportModal.value = true
}

const performExport = async () => {
  exporting.value = true
  exportError.value = null

  try {
    if (exportFormat.value === 'json') {
      // The full presentation payload is already in memory -- no backend
      // round-trip needed, and no fabrication risk (it's the real data).
      downloadJson(presentationData.value)
      showExportModal.value = false
      return
    }

    if (exportFormat.value === 'html') {
      // No HTML document renderer exists yet -- be honest instead of
      // downloading the JSON payload mislabeled as an .html file.
      exportError.value = 'HTML export is not available yet. Use JSON to get the underlying presentation data.'
      return
    }

    const endpoint = exportFormat.value === 'powerpoint'
      ? 'nakhoda.api.intelligence.general.export_presentation_powerpoint'
      : 'nakhoda.api.intelligence.general.export_presentation_pdf'

    const result = await apiCall<PresentationExportResult>(endpoint, {
      presentation_data: presentationData.value,
      export_options: exportOptions.value
    })

    if (!result) throw new Error('Export failed')

    if (result.download_ready === false) {
      // Backend is honest: this format has no real document generator yet.
      exportError.value = 'This export format is not yet available as a downloadable file. Use JSON to get the underlying presentation data.'
      return
    }

    downloadExportedFile(result, exportFormat.value)
    showExportModal.value = false
  } catch (err) {
    console.error('Error exporting presentation:', err)
    exportError.value = 'Failed to export: ' + (err instanceof Error ? err.message : 'Unknown error')
  } finally {
    exporting.value = false
  }
}

const downloadJson = (data: unknown) => {
  const timestamp = new Date().getTime()
  const filename = `presentation_${selectedDashboardType.value}_${timestamp}.json`
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

const downloadExportedFile = (exportData: unknown, format: string) => {
  // Reachable only once a backend export genuinely sets
  // `download_ready: true` for `format` (currently never, for both
  // powerpoint and pdf -- see presentation_service.py). Kept as the
  // landing pad for when real binary generation is implemented.
  const timestamp = new Date().getTime()
  const ext = format === 'powerpoint' ? 'pptx' : format
  const filename = `presentation_${selectedDashboardType.value}_${timestamp}.${ext}`
  const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: 'application/octet-stream' })

  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

// Keyboard navigation — leave the addEventListener/onUnmounted pair intact
const handleKeyNavigation = (event: KeyboardEvent) => {
  if (!isFullscreen.value) return

  switch (event.code) {
    case 'ArrowLeft':
    case 'ArrowUp':
      event.preventDefault()
      previousSlide()
      break
    case 'ArrowRight':
    case 'ArrowDown':
    case 'Space':
      event.preventDefault()
      nextSlide()
      break
    case 'Escape':
      event.preventDefault()
      exitFullscreen()
      break
    case 'Home':
      event.preventDefault()
      goToSlide(1)
      break
    case 'End':
      event.preventDefault()
      goToSlide(totalSlides.value)
      break
  }
}

onMounted(() => {
  document.addEventListener('keydown', handleKeyNavigation)
})

onUnmounted(() => {
  document.removeEventListener('keydown', handleKeyNavigation)
})
</script>

<style scoped>
.presentation-view {
  padding: 2rem;
}


/* Print styles for PDF export */
@media print {
  .presentation-view {
    padding: 0;
    background: white !important;
  }

  .bg-surface-gray-1 {
    background: white !important;
  }
}
</style>
