<!--
  The one-sentence verdict at the top of a dashboard or tab: a neutral card, a
  single status dot and word, the server's sentence in bold, and optional facts.

  Same input as TabBrief (`brief`, `asOf`, default slot), so a page swaps one tag
  for the other. The difference is the surface: TabBrief tinted the whole panel
  by severity, which put an oxblood, amber or navy slab above every tab. Here the
  surface is always the neutral card; severity is one dot and one word, so the
  banner reads the same on every page and a critical one is the only thing on
  screen with colour in it. Never a side stripe, never a gradient.

  The sentence is built on the server and rendered verbatim; this component
  never derives text from numbers. No brief, no banner.

  Keep this comment outside <template>: a comment before the root element makes
  the component multi-root, which silently drops inherited class and attrs.
-->
<template>
  <section
    v-if="brief?.headline"
    class="flex min-w-0 flex-col gap-2 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6"
  >
    <StatusDot v-if="severity !== 'none'" :severity="severity" class="text-sm font-medium" />
    <h2 class="max-w-3xl text-balance text-xl font-semibold leading-snug text-ink-gray-9">{{ brief.headline }}</h2>
    <dl v-if="details.length" class="grid gap-x-8 gap-y-2 text-sm text-ink-gray-7 md:grid-cols-2">
      <div v-for="d in details" :key="d.label">
        <dt class="inline font-semibold text-ink-gray-9">{{ d.label }}: </dt>
        <dd class="inline">{{ d.text }}</dd>
      </div>
    </dl>
    <div v-if="$slots.default" class="text-sm text-ink-gray-7"><slot /></div>
    <p v-if="asOfText" class="tnum text-sm text-ink-gray-7">As of {{ asOfText }}</p>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { formatAsOf } from '../utils/format'
import { normaliseSeverity } from '../utils/status'
import StatusDot from './StatusDot.vue'
import type { Brief } from './TabBrief.vue'

const props = withDefaults(
  defineProps<{
    brief?: Brief | null
    asOf?: string
    /** Facts shown under the headline. The strip or table below carries the rest. */
    maxDetails?: number
  }>(),
  { maxDetails: 1 },
)
const asOfText = computed(() => formatAsOf(props.asOf))
const severity = computed(() => normaliseSeverity(props.brief?.severity))
const details = computed(() => (props.brief?.details ?? []).slice(0, props.maxDetails))
</script>
