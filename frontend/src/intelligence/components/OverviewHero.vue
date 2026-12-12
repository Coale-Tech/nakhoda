<!--
  The verdict hero at the top of an overview page.

  Severity is carried twice, so it survives colour blindness: a dot with its
  word ("Critical", "Medium") and, for critical only, a red wash on the surface.
  Every other severity stays on the plain card, so the wash is the one thing on
  the page that means "stop". The headline is the server's sentence, 20 to 24px,
  and is never derived here. An optional `figure` slot holds the one number that
  sums the page up
  (the health score on the executive page).

  Sub-tab banners keep using InsightBanner; this is the page-level verdict only.

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
  <section
    v-if="brief?.headline"
    class="flex min-w-0 flex-col gap-4 rounded-xl border border-outline-gray-1 p-4 sm:flex-row sm:items-center sm:justify-between sm:gap-6"
    :class="skin.surface"
  >
    <div class="flex min-w-0 flex-1 flex-col gap-2">
      <p v-if="severity !== 'none' || asOfText" class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-gray-7">
        <span v-if="severity !== 'none'" class="inline-flex items-center gap-2 font-medium text-ink-gray-9">
          <span class="size-2 rounded-full" :class="skin.dot" aria-hidden="true" />{{ chip.label }}
        </span>
        <span v-if="asOfText" class="tnum">As of {{ asOfText }}</span>
      </p>
      <h2 class="max-w-3xl text-balance text-lg font-semibold leading-tight text-ink-gray-9 sm:text-xl">{{ brief.headline }}</h2>
      <dl v-if="details.length" class="flex flex-col gap-1 text-base text-ink-gray-8">
        <div v-for="d in details" :key="d.label">
          <dt class="inline font-semibold text-ink-gray-9">{{ d.label }}: </dt>
          <dd class="inline">{{ d.text }}</dd>
        </div>
      </dl>
      <div v-if="$slots.default" class="text-base text-ink-gray-8"><slot /></div>
    </div>
    <div v-if="$slots.figure" class="shrink-0"><slot name="figure" /></div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { formatAsOf } from '../utils/format'
import { normaliseSeverity, severityBadge } from '../utils/status'
import type { Brief } from './TabBrief.vue'

const props = withDefaults(
  defineProps<{
    brief?: Brief | null
    asOf?: string
    maxDetails?: number
  }>(),
  { maxDetails: 1 },
)
const severity = computed(() => normaliseSeverity(props.brief?.severity))
const chip = computed(() => severityBadge(severity.value))
/** Only a critical verdict gets a wash; the dot and word carry every other severity. */
const SKIN = {
  critical: { surface: 'bg-neg-wash', dot: 'bg-neg-fill' },
  high: { surface: 'bg-card', dot: 'bg-neg-fill' },
  medium: { surface: 'bg-card', dot: 'bg-warn-fill' },
  low: { surface: 'bg-card', dot: 'bg-pos-fill' },
  none: { surface: 'bg-card', dot: 'bg-muted-fill' },
} as const
const skin = computed(() => SKIN[severity.value])
const asOfText = computed(() => formatAsOf(props.asOf))
const details = computed(() => (props.brief?.details ?? []).slice(0, props.maxDetails))
</script>
