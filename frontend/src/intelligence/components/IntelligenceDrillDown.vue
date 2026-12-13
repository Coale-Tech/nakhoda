<script setup lang="ts">
import type { DrillDownColumn } from '../composables/useDrillDown'
import { fmtInt, fmtMoney, fmtPct, formatCount, formatDate, NO_VALUE } from '../utils/format'
import { Lock, Inbox, ChevronLeft, ChevronRight } from 'lucide-vue-next'
import { Button, Dialog, LoadingText } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { computed } from 'vue'

const props = defineProps<{
  show: boolean
  title: string
  columns: DrillDownColumn[]
  rows: Record<string, unknown>[]
  loading: boolean
  error: string | null
  isPermissionError: boolean
  total: number
  page: number
  /** Company currency for money columns whose rows carry none. */
  currency?: string | null
}>()

const emit = defineEmits<{
  'update:show': [value: boolean]
  'next-page': []
  'prev-page': []
  'close': []
  'retry': []
}>()

// Dialog (reka-ui) restores focus to the opener on close, so no manual restore here.

const pageSize = 50

function rangeStart() { return (props.page - 1) * pageSize + 1 }
function rangeEnd() { return Math.min(props.page * pageSize, props.total) }
// One equal track per column; the list scrolls sideways past the dialog width.
const COLUMN_REM = 6
const gridColumns = computed(() => visibleColumns.value.map(() => `minmax(${COLUMN_REM}rem, 1fr)`))
const gridMinWidth = computed(() => `${visibleColumns.value.length * COLUMN_REM}rem`)

function isPrevDisabled() { return props.page === 1 }
function isNextDisabled() { return props.page * pageSize >= props.total }

// frappe-ui's Dialog (reka) sets role="dialog" and hides the rest of the page, but
// no `aria-modal`, which some screen readers need to confine their cursor to it.
// The slot cannot reach the content element's attrs, so set it from inside.
function markModal(el: unknown) {
  if (el instanceof HTMLElement) el.closest('[role="dialog"]')?.setAttribute('aria-modal', 'true')
}

const NUMERIC_TYPES = ['Currency', 'Int', 'Float', 'Percent']
/** Numbers right-align so digits and decimals line up down the column. */
const isNumeric = (col: DrillDownColumn) => NUMERIC_TYPES.includes(col.fieldtype)

/**
 * A Link column shows the record's name when the row carries one, not its ID
 * (`CUST-00042`): the row's `<fieldname>_name` (customer -> customer_name) or the
 * linked DocType's `<doctype>_name` (Employee -> employee_name). The ID stays in
 * the link target and the tooltip.
 */
function linkName(col: DrillDownColumn, row: Record<string, unknown>): string | null {
  if (col.fieldtype !== 'Link') return null
  const doctype = (col.options ?? '').trim().toLowerCase().replace(/\s+/g, '_')
  for (const key of [`${col.fieldname}_name`, `${doctype}_name`]) {
    const name = row[key]
    if (typeof name === 'string' && name.trim()) return name
  }
  return null
}

/**
 * Columns to draw. A separate `<link>_name` Data column ("Customer" then "Name")
 * is dropped once the Link column itself shows the name, so one entity is not
 * printed twice.
 */
const visibleColumns = computed(() =>
  props.columns.filter(
    (c) => !(c.fieldtype === 'Data' && props.columns.some((l) => l.fieldtype === 'Link' && c.fieldname === `${l.fieldname}_name`)),
  ),
)

function linkTitle(col: DrillDownColumn, row: Record<string, unknown>): string | undefined {
  return linkName(col, row) ? String(row[col.fieldname]) : undefined
}

/** The column's currency: the page's company currency, else the first row that carries one. */
function columnCurrency(col: DrillDownColumn): string | null {
  if (col.fieldtype !== 'Currency') return null
  if (props.currency) return props.currency
  const row = props.rows.find((r) => typeof r.currency === 'string' && r.currency)
  return row ? (row.currency as string) : null
}

function columnLabel(col: DrillDownColumn): string {
  const code = columnCurrency(col)
  return code ? `${col.label}, ${code}` : col.label
}

function cellValue(row: Record<string, unknown>, col: DrillDownColumn): string {
  const val = row[col.fieldname]
  if (val === null || val === undefined) return NO_VALUE
  // Always the shared vocabulary, never the browser locale (which printed lakh
  // grouping beside the dashboards' millions).
  // Money is a plain grouped number: the currency sits once in the column header
  // (`Amount, KES`), not on every cell. A row in another currency keeps its code.
  if (col.fieldtype === 'Currency') {
    const own = typeof row.currency === 'string' ? row.currency : null
    return own && own !== columnCurrency(col) ? fmtMoney(Number(val), own) : fmtInt(Number(val))
  }
  if (col.fieldtype === 'Percent') return fmtPct(Number(val))
  if (col.fieldtype === 'Int') return fmtInt(Number(val))
  if (col.fieldtype === 'Float') return formatCount(Number(val), { decimals: 2 })
  // Rows carry arbitrary DocType columns, so the value is genuinely unknown
  // here; formatDate wants a string.
  if (col.fieldtype === 'Date') return formatDate(String(val))
  return linkName(col, row) ?? String(val)
}

/**
 * Build ERPNext form URL for Link fieldtype columns.
 * Multi-word DocType names (e.g. "Sales Invoice") to "sales-invoice".
 */
function erpnextLink(col: DrillDownColumn, row: Record<string, unknown>): string | null {
  if (col.fieldtype !== 'Link' || !col.options) return null
  const val = row[col.fieldname]
  if (!val) return null
  const routePart = col.options
    .trim()
    .toLowerCase()
    .replace(/\s+/g, '-')
  return `/app/${routePart}/${encodeURIComponent(String(val))}`
}
</script>

<template>
  <Dialog
    :model-value="show"
    :title="title"
    size="5xl"
    @update:model-value="emit('update:show', $event)"
  >
    <div :ref="markModal" class="flex h-[32rem] w-full flex-col overflow-hidden">

      <!-- 1. LOADING — checked first -->
      <div v-if="loading" class="flex flex-1 items-center justify-center text-ink-gray-6">
        <LoadingText text="Loading records…" />
      </div>

      <!-- 2. NO PERMISSION — checked before generic error -->
      <div v-else-if="isPermissionError" class="flex flex-1 items-center justify-center">
        <div class="text-center">
          <Lock class="w-8 h-8 text-ink-gray-5 mx-auto mb-3" />
          <p class="text-sm font-medium text-ink-gray-7">You don't have permission to view these records.</p>
        </div>
      </div>

      <!-- 3. ERROR (non-permission) -->
      <div v-else-if="error" class="flex flex-1 flex-col items-center justify-center gap-4 p-6">
        <div class="w-full rounded-4 border border-outline-gray-2 bg-surface-gray-2 p-3 text-sm text-ink-gray-8">
          {{ error }}
        </div>
        <Button variant="subtle" @click="emit('retry')">Try again</Button>
      </div>

      <!-- 4. EMPTY -->
      <div v-else-if="rows.length === 0" class="flex flex-1 items-center justify-center">
        <div class="text-center text-ink-gray-6">
          <Inbox class="w-8 h-8 text-ink-gray-5 mx-auto mb-3" />
          <p class="text-sm">No records found for this metric.</p>
        </div>
      </div>

      <!-- 5. SUCCESS -->
      <template v-else>
        <div class="flex-1 overflow-auto">
          <List :aria-label="title" :columns="gridColumns" :row-height="40" :style="{ minWidth: gridMinWidth }">
            <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
              <ListHeaderCell
                v-for="col in visibleColumns"
                :key="col.fieldname"
                :class="isNumeric(col) ? 'justify-end text-right' : ''"
              >{{ columnLabel(col) }}</ListHeaderCell>
            </ListHeader>
            <ListRows :items="rows" :row-key="(_row, idx) => idx" v-slot="{ item: row }">
              <ListRow>
                <ListCell
                  v-for="col in visibleColumns"
                  :key="col.fieldname"
                  class="text-ink-gray-7"
                  :class="isNumeric(col) ? 'tnum justify-end text-right' : ''"
                >
                  <a
                    v-if="erpnextLink(col, row)"
                    :href="erpnextLink(col, row)!"
                    target="_blank"
                    rel="noopener"
                    class="inline-flex min-w-0 items-center text-ink-gray-8 underline underline-offset-2"
                    :title="linkTitle(col, row)"
                  >
                    <span class="truncate">{{ cellValue(row, col) }}</span>
                    <span class="sr-only">(opens in new tab)</span>
                  </a>
                  <span v-else class="truncate" :title="cellValue(row, col)">{{ cellValue(row, col) }}</span>
                </ListCell>
              </ListRow>
            </ListRows>
          </List>
        </div>
        <p class="flex-shrink-0 border-t py-1 text-center text-sm text-ink-gray-6 sm:hidden">
          Swipe sideways for all {{ visibleColumns.length }} columns
        </p>

        <div class="flex flex-shrink-0 items-center justify-between border-t pt-2 text-sm text-ink-gray-6">
          <Button variant="subtle" size="sm" label="Prev" :disabled="isPrevDisabled()" @click="emit('prev-page')"><template #prefix><ChevronLeft class="h-4 w-4" aria-hidden="true" /></template></Button>
          <span>Showing {{ fmtInt(rangeStart()) }}–{{ fmtInt(rangeEnd()) }} of {{ fmtInt(total) }} records</span>
          <Button variant="subtle" size="sm" label="Next" :disabled="isNextDisabled()" @click="emit('next-page')"><template #suffix><ChevronRight class="h-4 w-4" aria-hidden="true" /></template></Button>
        </div>
      </template>

    </div>
  </Dialog>
</template>
