<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      title="Executive reports"
      measure="Executive reports, latest 20"
      :has-data="true"
      :error="loadFailed ? 'You may not have permission to read Executive Reports. Ask an administrator for access, then try again.' : null"
      :refreshing="loadingStatus || loadingReports"
      subject="executive reports"
      @retry="refreshAll"
    >
      <template #actions>
        <RefreshButton :loading="loadingStatus || loadingReports" @click="refreshAll" />
        <Button variant="solid" theme="gray" @click="generateReportModal = true">
          <template #prefix><Plus class="h-4 w-4" /></template>
          Generate report
        </Button>
      </template>

      <div class="mx-auto flex w-full min-w-0 max-w-6xl flex-col gap-6 p-4 md:p-6">
        <section class="flex min-w-0 flex-col gap-2">
          <SectionHeader title="Report schedule" variant="caption" :level="2" />
          <div class="overflow-x-auto rounded-lg border border-outline-gray-1 bg-card">
            <table class="w-full min-w-[32rem] text-sm">
              <caption class="sr-only">Report schedule</caption>
              <thead>
                <tr class="border-b border-outline-gray-1 text-left text-ink-gray-7">
                  <th scope="col" class="px-4 py-2 font-medium">Report</th>
                  <th scope="col" class="px-4 py-2 font-medium">Schedule</th>
                  <th scope="col" class="px-4 py-2 text-right font-medium">Reports listed</th>
                  <th scope="col" class="px-4 py-2 text-right font-medium">Latest report date</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-outline-gray-1">
                <tr v-for="row in cadences" :key="row.key">
                  <th scope="row" class="px-4 py-3 text-left font-medium text-ink-gray-9">{{ row.label }}</th>
                  <td class="px-4 py-3 text-ink-gray-7">{{ row.schedule }}</td>
                  <td class="tnum px-4 py-3 text-right text-ink-gray-9">{{ row.count }}</td>
                  <td class="tnum px-4 py-3 text-right text-ink-gray-7">{{ row.last }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section class="flex min-w-0 flex-col gap-2">
          <SectionHeader title="Latest reports" variant="caption" :level="2" />
          <div class="rounded-lg border border-outline-gray-1 bg-card">
            <div v-if="loadingReports" class="py-8 text-center">
              <LoadingIndicator class="mx-auto mb-2 h-6 w-6" />
              <p class="text-sm text-ink-gray-7">Loading reports</p>
            </div>
            <div v-else-if="recentReports.length === 0" class="py-8 text-center">
              <p class="text-ink-gray-8">No reports generated yet</p>
              <p class="text-sm text-ink-gray-7">Generate your first executive report to get started.</p>
            </div>
            <div v-else class="overflow-x-auto">
              <List
                aria-label="Latest reports"
                class="list-row-px-4 min-w-[44rem]"
                :columns="['minmax(0,1.5fr)', 'minmax(0,1fr)', 'minmax(0,1.2fr)', '6rem', '8rem']"
              >
                <ListHeader class="h-10 bg-surface-gray-1 [&>*]:text-ink-gray-7">
                  <ListHeaderCell>Type</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Date</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Generated</ListHeaderCell>
                  <ListHeaderCell>Status</ListHeaderCell>
                  <ListHeaderCell><span class="sr-only">Actions</span></ListHeaderCell>
                </ListHeader>
                <ListRows :items="recentReports" row-key="id">
                  <template #default="{ item: report }">
                    <ListRow class="hover:bg-surface-gray-1">
                      <ListCell class="py-3">
                        <span class="truncate font-medium text-ink-gray-9">{{ REPORT_LABELS[report.report_type] ?? report.report_type }}</span>
                      </ListCell>
                      <ListCell class="tnum justify-end py-3 text-sm text-ink-gray-7">{{ formatDate(report.report_date) }}</ListCell>
                      <ListCell class="tnum justify-end py-3 text-sm text-ink-gray-7">{{ formatDateTime(report.created) }}</ListCell>
                      <ListCell class="py-3 text-sm text-ink-gray-8">
                        <StatusDot v-if="report.status === 'Failed'" severity="critical" label="Failed" />
                        <template v-else>{{ report.status || NO_VALUE }}</template>
                      </ListCell>
                      <ListCell class="py-3">
                        <div class="flex items-center space-x-2">
                          <Button
                            variant="ghost"
                            size="sm"
                            :icon="Eye"
                            label="Preview report"
                            :loading="loadingPreview === report.id"
                            @click="previewReport(report)"
                          />
                          <Button
                            variant="ghost"
                            size="sm"
                            :icon="Download"
                            label="Download report"
                            :loading="loadingDownload === report.id"
                            @click="downloadReport(report)"
                          />
                          <Button
                            variant="ghost"
                            size="sm"
                            :icon="Mail"
                            label="Send report by email"
                            :loading="loadingSend === report.id"
                            @click="sendReportEmail(report)"
                          />
                        </div>
                      </ListCell>
                    </ListRow>
                  </template>
                </ListRows>
              </List>
            </div>
          </div>
        </section>
      </div>
    </IntelligenceDashboardShell>

    <Dialog
      v-model="generateReportModal"
      title="Generate executive report"
      :actions="[
        { label: 'Cancel', variant: 'outline', onClick: () => { generateReportModal = false } },
        { label: generatingReport ? 'Generating' : 'Generate report', variant: 'solid', loading: generatingReport, disabled: generatingReport, onClick: generateReport }
      ]"
    >
      <template #default>
        <p class="mb-4 text-sm text-ink-gray-7">Each report is built from the live dashboards for the period shown in its name.</p>
        <div class="space-y-4">
          <div>
            <label class="mb-2 block text-sm font-medium text-ink-gray-7">Report type</label>
            <Select
              v-model="selectedReportType"
              :options="reportTypeOptions"
              class="w-full"
            />
          </div>

          <div class="flex items-center space-x-2">
            <input
              id="send-email"
              v-model="sendEmailAfterGeneration"
              type="checkbox"
              class="h-4 w-4 rounded border-outline-gray-2"
            >
            <label for="send-email" class="text-sm text-ink-gray-7">Send email after generation</label>
          </div>
        </div>
      </template>
    </Dialog>

    <Dialog
      v-model="previewModal"
      :title="previewTitle"
      size="xl"
      :actions="[
        { label: 'Close', variant: 'outline', onClick: () => { previewModal = false } }
      ]"
    >
      <template #default>
        <p v-if="previewData?.period_covered" class="tnum mb-4 text-sm text-ink-gray-7">{{ previewData.period_covered }}</p>
        <div v-if="previewData" class="max-h-96 space-y-4 overflow-y-auto">
          <div class="rounded-lg bg-surface-gray-1 p-4">
            <h4 class="mb-2 font-medium text-ink-gray-9">Executive summary</h4>
            <p class="max-w-[70ch] text-ink-gray-7">{{ previewData.executive_summary }}</p>
          </div>

          <div v-if="metricRows.length" class="rounded-lg bg-surface-gray-1 p-4">
            <h4 class="mb-3 font-medium text-ink-gray-9">Key metrics</h4>
            <table class="w-full text-sm">
              <caption class="sr-only">Key metrics</caption>
              <thead>
                <tr class="border-b border-outline-gray-2 text-ink-gray-7">
                  <th scope="col" class="py-1 pr-3 text-left font-medium">Metric</th>
                  <th scope="col" class="px-2 py-1 text-right font-medium">Actual</th>
                  <template v-if="hasTargets">
                    <th scope="col" class="px-2 py-1 text-right font-medium">Target</th>
                    <th scope="col" class="px-2 py-1 text-right font-medium">Change on target</th>
                  </template>
                  <template v-if="hasPriorYear">
                    <th scope="col" class="px-2 py-1 text-right font-medium">Prior year</th>
                    <th scope="col" class="py-1 pl-2 text-right font-medium">Change on prior year</th>
                  </template>
                </tr>
              </thead>
              <tbody class="divide-y divide-outline-gray-1">
                <tr v-for="row in metricRows" :key="row.key">
                  <th scope="row" class="py-1.5 pr-3 text-left font-normal text-ink-gray-7">{{ row.label }}</th>
                  <td class="tnum px-2 py-1.5 text-right font-semibold text-ink-gray-9">{{ row.value }}</td>
                  <template v-if="hasTargets">
                    <td class="tnum px-2 py-1.5 text-right text-ink-gray-9">{{ row.target }}</td>
                    <td class="tnum px-2 py-1.5 text-right text-ink-gray-9">{{ row.vsTarget }}</td>
                  </template>
                  <template v-if="hasPriorYear">
                    <td class="tnum px-2 py-1.5 text-right text-ink-gray-9">{{ row.py }}</td>
                    <td class="tnum py-1.5 pl-2 text-right text-ink-gray-9">{{ row.vsPy }}</td>
                  </template>
                </tr>
              </tbody>
            </table>
            <p v-if="hasTargets || hasPriorYear" class="mt-2 text-sm text-ink-gray-7">
              <template v-if="hasTargets">Target is the threshold or budget the app already holds for that metric. </template>
              <template v-if="hasPriorYear">Prior year is the same days one year earlier; a dash means it cannot be recomputed.</template>
            </p>
          </div>

          <div v-if="previewData.alerts && previewData.alerts.length > 0" class="rounded-lg bg-surface-gray-1 p-4">
            <h4 class="mb-3 font-medium text-ink-gray-9">Alerts and exceptions</h4>
            <div v-for="alert in previewData.alerts" :key="alert.type" class="mb-2 rounded bg-surface-gray-2 p-2">
              <p class="font-medium text-ink-gray-8">{{ alert.type }} ({{ alert.priority }})</p>
              <p class="text-sm text-ink-gray-7">{{ alert.message }}</p>
            </div>
          </div>

          <div v-if="previewData.modules_with_data?.length" class="rounded-lg bg-surface-gray-1 p-4">
            <h4 class="mb-2 font-medium text-ink-gray-9">Modules with data</h4>
            <p class="text-sm text-ink-gray-7">{{ previewData.modules_with_data.join(', ') }}</p>
          </div>
          <p class="text-sm text-ink-gray-7">
            Source: {{ previewData.modules_with_data?.join('; ') || NO_VALUE }}.<template v-if="previewData.generated_at"> Generated {{ formatDateTime(previewData.generated_at) }}.</template>
          </p>
        </div>
      </template>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import {
  Plus, Eye, Download, Mail
} from 'lucide-vue-next'
import { Button, Dialog, Select, LoadingIndicator } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { apiCall } from '../helpers/api'
import { createToast } from '../helpers/toasts'
import { formatMoney, formatPercent, formatCount, formatDate, formatDateTime, fmtSigned, NO_VALUE } from '../utils/format'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import RefreshButton from '../components/RefreshButton.vue'
import SectionHeader from '../components/SectionHeader.vue'
import StatusDot from '../components/StatusDot.vue'

/** `Executive Report` doctype row, per `get_recent_executive_reports`
 *  (`insights/api/ml/executive.py`). */
interface ReportRow {
  id: string
  report_type: string
  report_date: string
  status: string
  created: string
}

/** `get_executive_reports_status` -> `ExecutiveReports.schedule_automated_reports`
 *  (`insights/reports/executive_reports.py`). */
interface SchedulingStatus {
  daily_reports?: string
  weekly_reports?: string
  monthly_reports?: string
  error?: string
}

/** One alert entry from `_identify_daily_alerts` and its weekly/monthly
 *  counterparts (`insights/reports/executive_reports.py`). */
interface ReportAlert {
  priority: string
  type: string
  message: string
  action_required: string
}

/** `preview_executive_report_data` (`insights/api/ml/executive.py`). */
interface ReportPreviewData {
  report_id?: string
  report_type?: string
  report_date?: string
  generated_at?: string
  period_covered?: string
  executive_summary: string
  key_metrics: Record<string, number | null>
  /** Same keys as `key_metrics`; null where the app holds no target / the prior-year figure cannot be recomputed. Absent on reports saved before they existed. */
  key_metrics_target?: Record<string, number | null>
  key_metrics_py?: Record<string, number | null>
  key_metrics_meta?: Record<string, { label: string; format: 'score' | 'money' | 'percent' | 'count' }>
  alerts: ReportAlert[]
  modules_with_data: string[]
  currency: string
}

const recentReports = ref<ReportRow[]>([])
const schedulingStatus = ref<SchedulingStatus | null>(null)
const loadingReports = ref(false)
const loadingStatus = ref(false)
const loadFailed = ref(false)
const loadingPreview = ref<string | null>(null)
const loadingDownload = ref<string | null>(null)
const loadingSend = ref<string | null>(null)

const generateReportModal = ref(false)
const previewModal = ref(false)
const selectedReportType = ref('daily')
const sendEmailAfterGeneration = ref(true)
const generatingReport = ref(false)

const selectedReport = ref<ReportRow | null>(null)
const previewData = ref<ReportPreviewData | null>(null)

const REPORT_LABELS: Record<string, string> = { daily: 'Daily', weekly: 'Weekly', monthly: 'Monthly' }

const reportTypeOptions = [
  { label: 'Daily, month to date: key metrics, alerts and actions', value: 'daily' },
  { label: 'Weekly, quarter to date: performance, trends and recommendations', value: 'weekly' },
  { label: 'Monthly, year to date: finance, operations, risks and outlook', value: 'monthly' },
]

const fetchRecentReports = async () => {
  loadingReports.value = true
  try {
    const result = await apiCall<{ reports: ReportRow[]; count: number }>('nakhoda.api.intelligence.executive.get_recent_executive_reports', { limit: 20 })
    loadFailed.value = false
    recentReports.value = result?.reports || []
  } catch (error) {
    loadFailed.value = true
    console.error('Error fetching recent reports:', error)
  } finally {
    loadingReports.value = false
  }
}

const fetchReportsStatus = async () => {
  loadingStatus.value = true
  try {
    schedulingStatus.value = await apiCall<SchedulingStatus>('nakhoda.api.intelligence.executive.get_executive_reports_status')
  } catch (error) {
    loadFailed.value = true
    console.error('Error fetching reports status:', error)
  } finally {
    loadingStatus.value = false
  }
}

const refreshAll = () => {
  fetchRecentReports()
  fetchReportsStatus()
}

/** Counts and last dates come from the recent-reports window, not all time. */
const cadences = computed(() => {
  const schedule = schedulingStatus.value
  return (['daily', 'weekly', 'monthly'] as const).map((key) => {
    const reports = recentReports.value.filter((r) => r.report_type === key)
    const planned = schedule?.[`${key}_reports` as const]
    return {
      key,
      label: REPORT_LABELS[key],
      schedule: planned || (schedule ? 'Not scheduled' : NO_VALUE),
      count: reports.length,
      last: formatDate(reports[0]?.report_date),
    }
  })
})

const generateReport = async () => {
  generatingReport.value = true
  try {
    await apiCall('nakhoda.api.intelligence.executive.generate_executive_report', {
      report_type: selectedReportType.value
    })

    if (sendEmailAfterGeneration.value) {
      // Recipients live in Nakhoda Intelligence Settings; with none configured the send fails after the report exists.
      try {
        await apiCall('nakhoda.api.intelligence.executive.send_executive_report', {
          report_type: selectedReportType.value
        })
      } catch (error) {
        createToast({
          message: `Report generated, but not emailed: ${error instanceof Error ? error.message : 'send failed'}`,
          variant: 'warning',
        })
      }
    }

    await fetchRecentReports()
    generateReportModal.value = false

    createToast({
      message: `${REPORT_LABELS[selectedReportType.value]} executive report generated.`,
      variant: 'success',
    })
  } catch (error) {
    console.error('Error generating report:', error)
    createToast({
      message: error instanceof Error ? error.message : 'Error generating report. Please try again.',
      variant: 'error',
    })
  } finally {
    generatingReport.value = false
  }
}

const previewReport = async (report: ReportRow) => {
  loadingPreview.value = report.id
  try {
    const result = await apiCall<ReportPreviewData>('nakhoda.api.intelligence.executive.preview_executive_report_data', {
      report_type: report.report_type,
      report_id: report.id,
    })

    selectedReport.value = report
    previewData.value = result
    previewModal.value = true
  } catch (error) {
    console.error('Error previewing report:', error)
    createToast({
      message: error instanceof Error ? error.message : 'Could not load report preview.',
      variant: 'error',
    })
  } finally {
    loadingPreview.value = null
  }
}

const downloadReport = async (report: ReportRow) => {
  loadingDownload.value = report.id
  try {
    const result = await apiCall<{ download_url: string }>('nakhoda.api.intelligence.executive.download_executive_report', {
      report_id: report.id
    })

    window.open(result.download_url, '_blank')
  } catch (error) {
    console.error('Error downloading report:', error)
    createToast({
      message: error instanceof Error ? error.message : 'Could not download report.',
      variant: 'error',
    })
  } finally {
    loadingDownload.value = null
  }
}

const sendReportEmail = async (report: ReportRow) => {
  loadingSend.value = report.id
  try {
    await apiCall('nakhoda.api.intelligence.executive.send_executive_report', {
      report_type: report.report_type
    })

    createToast({ message: 'Report sent.', variant: 'success' })
  } catch (error) {
    console.error('Error sending report:', error)
    createToast({
      message: error instanceof Error ? error.message : 'Could not send report.',
      variant: 'error',
    })
  } finally {
    loadingSend.value = null
  }
}

/** Label and shape of each metric come from the server (`key_metrics_meta`), so a figure is never formatted by guessing from its name. */
const metricLabel = (key: string) => previewData.value?.key_metrics_meta?.[key]?.label ?? key.replace(/_/g, ' ')

const formatMetricValue = (value: number | null, key: string) => {
  if (value === null || value === undefined) return NO_VALUE
  switch (previewData.value?.key_metrics_meta?.[key]?.format) {
    case 'money': return formatMoney(value, previewData.value?.currency, { compact: true })
    case 'percent': return formatPercent(value)
    default: return formatCount(value)
  }
}

/** Change on a basis: points for percent metrics, percent of the basis otherwise; a dash when either side is missing or the basis is 0. */
const change = (value: number | null | undefined, basis: number | null | undefined, percent: boolean) => {
  if (value == null || basis == null) return NO_VALUE
  if (percent) return fmtSigned(value - basis, { unit: 'pp' })
  return basis ? fmtSigned(((value - basis) / Math.abs(basis)) * 100) : NO_VALUE
}

const metricRows = computed(() => {
  const d = previewData.value
  return Object.entries(d?.key_metrics ?? {}).map(([key, value]) => {
    const target = d?.key_metrics_target?.[key]
    const py = d?.key_metrics_py?.[key]
    const percent = d?.key_metrics_meta?.[key]?.format === 'percent'
    return {
      key,
      label: metricLabel(key),
      value: formatMetricValue(value, key),
      target: formatMetricValue(target ?? null, key),
      vsTarget: change(value, target, percent),
      py: formatMetricValue(py ?? null, key),
      vsPy: change(value, py, percent),
    }
  })
})
const hasTargets = computed(() => Object.values(previewData.value?.key_metrics_target ?? {}).some((v) => v != null))
const hasPriorYear = computed(() => Object.values(previewData.value?.key_metrics_py ?? {}).some((v) => v != null))

const previewTitle = computed(() => {
  const report = selectedReport.value
  if (!report) return 'Report preview'
  const date = previewData.value?.report_date ?? report.report_date
  return `${REPORT_LABELS[report.report_type] ?? report.report_type} report, ${formatDate(date)}`
})

onMounted(() => {
  fetchRecentReports()
  fetchReportsStatus()
})
</script>
