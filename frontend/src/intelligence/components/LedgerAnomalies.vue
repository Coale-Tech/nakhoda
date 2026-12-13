<script setup lang="ts">
defineOptions({ name: 'LedgerAnomalies' })
/**
 * GL entries ranked by how unlike the rest of the ledger they are.
 *
 * Lives on Risk rather than the Machine Learning page: these are review
 * candidates, which is a risk workflow. The ML page keeps only what has
 * nowhere else to live -- the state of the models themselves.
 *
 * Self-fetching, so the host only has to mount it. Mount it behind `v-if` on
 * the tab: the scan should not be requested for a tab nobody opened.
 *
 * One term throughout: "anomaly score", the signed number of standard
 * deviations an entry sits from the norm of its account. Each row draws it as
 * a bar against the outlier threshold the server sends (`z_threshold`), so
 * "is this an outlier" is read off the tick rather than remembered.
 */
import { computed } from 'vue'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import { fmtSigned, formatCount, formatDate, formatMoney } from '../utils/format'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'

interface AnomalyRow {
  gl_entry: string
  posting_date: string
  account: string
  voucher_type: string
  voucher_no: string
  net_amount: number
  score: number
}

const SHOWN = 10
/** Used only when a payload predates `z_threshold`. */
const FALLBACK_THRESHOLD = 3

const anomalies = useIntelligenceDashboard<Record<string, unknown>>({
  url: 'nakhoda.api.intelligence.model_ops.gl_anomalies',
  cache: 'ml-gl-anomalies',
})

/** GL amounts are in company currency; the scan reports which. */
const ledgerCurrency = computed(() => (anomalies.data.value?.base_currency as string) || null)
const rows = computed<AnomalyRow[]>(() => ((anomalies.data.value?.entries ?? []) as AnomalyRow[]).slice(0, SHOWN))
const scanned = computed(() => anomalies.data.value?.scanned as number | undefined)
const months = computed(() => (anomalies.data.value?.months_back as number | undefined) ?? 12)
const state = computed(() => anomalies.data.value?.status as string | undefined)
const retrieved = computed(() => ((anomalies.data.value?.generated_at as string | undefined) ?? '').slice(0, 10))
const threshold = computed(() => (anomalies.data.value?.z_threshold as number | undefined) ?? FALLBACK_THRESHOLD)

/** Bar scale: the largest score on the list, never less than 1.5x the threshold. */
const scoreScale = computed(() => Math.max(threshold.value * 1.5, ...rows.value.map((r) => Math.abs(r.score))))
const pct = (value: number) => `${Math.min(100, (Math.abs(value) / scoreScale.value) * 100)}%`
const isOutlier = (row: AnomalyRow) => Math.abs(row.score) >= threshold.value

/** Grid tracks shared by header and rows; `minmax(0, …)` lets cells truncate. */
const COLUMNS = ['8rem', 'minmax(0,2fr)', 'minmax(0,1.5fr)', 'minmax(0,1fr)', 'minmax(0,1.5fr)']
</script>

<template>
  <section>
    <p v-if="anomalies.error.value" class="text-sm text-neg">
      {{ anomalies.error.value }}
    </p>
    <p v-else-if="state && state !== 'success'" class="text-sm text-ink-gray-7">
      {{ (anomalies.data.value?.message as string) || 'Not scanned yet.' }}
    </p>

    <template v-else-if="anomalies.hasData.value">
      <p class="text-sm text-ink-gray-7">
        Top {{ formatCount(rows.length) }} of {{ formatCount(scanned) }} ledger entries from the last
        {{ months }} months by anomaly score. Unusual is not the same as wrong: a year-end adjustment
        is unusual by design.
      </p>
      <div class="mt-3 overflow-x-auto">
        <List
          class="min-w-[640px] list-row-px-4 text-sm tabular-nums"
          aria-label="Ledger entries ranked by anomaly score"
          :columns="COLUMNS"
          :row-height="48"
        >
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Date</ListHeaderCell>
            <ListHeaderCell>Account</ListHeaderCell>
            <ListHeaderCell>Voucher</ListHeaderCell>
            <ListHeaderCell class="justify-end">
              Net amount{{ ledgerCurrency ? `, ${ledgerCurrency}` : '' }}
            </ListHeaderCell>
            <ListHeaderCell class="justify-end">Anomaly score (outlier from {{ threshold }})</ListHeaderCell>
          </ListHeader>
          <ListRows :items="rows" row-key="gl_entry" v-slot="{ item: row }">
            <ListRow>
              <ListCell class="whitespace-nowrap text-ink-gray-7">{{ formatDate(row.posting_date) }}</ListCell>
              <ListCell class="text-ink-gray-9"><span class="truncate" :title="row.account">{{ row.account }}</span></ListCell>
              <ListCell class="text-ink-gray-7">
                <div class="min-w-0">
                  <div class="truncate">{{ row.voucher_type }}</div>
                  <div class="truncate text-sm text-ink-gray-7">{{ row.voucher_no }}</div>
                </div>
              </ListCell>
              <ListCell class="justify-end text-ink-gray-8">
                {{ formatMoney(row.net_amount, ledgerCurrency) }}
              </ListCell>
              <ListCell class="justify-end gap-2">
                <!-- Thin bar: the score is a relative measure. The tick is the outlier threshold. -->
                <span class="relative h-1 w-20 shrink-0 bg-surface-gray-2" aria-hidden="true">
                  <span
                    class="absolute inset-y-0 left-0"
                    :class="isOutlier(row) ? 'bg-neg-fill' : 'bg-muted-fill'"
                    :style="{ width: pct(row.score) }"
                  />
                  <span
                    class="absolute -inset-y-0.5 w-px bg-ink-gray-8"
                    :style="{ left: pct(threshold) }"
                  />
                </span>
                <span class="w-12 text-right text-ink-gray-9" :class="isOutlier(row) ? 'font-semibold' : ''">
                  {{ fmtSigned(row.score, { digits: 1 }) }}
                </span>
              </ListCell>
            </ListRow>
          </ListRows>
        </List>
      </div>
      <p class="mt-2 text-sm text-ink-gray-7">
        Source: ERPNext General Ledger (GL Entry), last {{ months }} months, cancelled entries and
        period closing vouchers excluded.{{ retrieved ? ` Retrieved ${retrieved}.` : '' }}
      </p>
    </template>
  </section>
</template>
