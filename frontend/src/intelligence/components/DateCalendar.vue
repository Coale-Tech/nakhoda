<!--
  A dated obligation list: what falls due, when, who owns it, and where it
  stands.

  The date is the full ISO `YYYY-MM-DD`, in a fixed-width tabular column. The
  old month-over-day tile dropped the year, so a return due in September 2026
  and one due in September 2027 looked the same, and it fixed the day by
  rendering it at three times the size of the title it dates.

  An unparseable date renders verbatim rather than as a dash. Everywhere else
  in the shared vocabulary an unparseable value is absent, but a due date is
  the one field where the raw server string is more useful than its absence:
  a row that says `2026-13-01` is a data bug someone can act on, whereas a
  row that says `-` next to a live legal deadline hides one.

  The status is a dot plus its word (StatusDot), not a filled chip repeated
  down the list. A row with no status chip shows nothing, which is different
  from a row whose status is "Not due": pass `status` with `severity: 'none'`
  for the second.

  Empty input renders `emptyText`. An empty bordered box is indistinguishable
  from a panel that failed to load.
-->
<template>
  <ul v-if="rows.length" class="divide-y divide-outline-gray-1">
    <li
      v-for="(row, i) in rows"
      :key="`${row.date}-${i}`"
      class="flex min-w-0 items-center gap-3 py-2.5 first:pt-0 last:pb-0"
    >
      <time class="tnum w-24 shrink-0 text-sm text-ink-gray-8" :datetime="row.date">
        {{ dateText(row.date) }}
      </time>

      <div class="min-w-0 flex-1">
        <p class="truncate text-sm font-medium text-ink-gray-8">{{ row.title }}</p>
        <p v-if="row.meta" class="truncate text-xs text-ink-gray-5">{{ row.meta }}</p>
      </div>

      <StatusDot v-if="row.status" :severity="row.severity" :label="row.status" class="shrink-0 text-sm" />
    </li>
  </ul>
  <p v-else class="text-sm text-ink-gray-5">{{ emptyText }}</p>
</template>

<script setup lang="ts">
defineOptions({ name: 'DateCalendar' })

import { formatDate, NO_VALUE } from '../utils/format'
import type { Severity } from '../utils/status'
import StatusDot from './StatusDot.vue'

interface CalendarRow {
  /** ISO `YYYY-MM-DD`. */
  date: string
  title: string
  meta?: string
  /** Status word. Omitted means no status shown, which is different from "Not due". */
  status?: string
  severity?: Severity
}

withDefaults(
  defineProps<{
    rows: CalendarRow[]
    emptyText?: string
  }>(),
  { emptyText: 'Nothing scheduled' },
)

/** The formatted date, or the raw string when it does not parse (see the note above). */
function dateText(value: string): string {
  const text = formatDate(value)
  return text === NO_VALUE ? (value ?? '') : text
}
</script>
