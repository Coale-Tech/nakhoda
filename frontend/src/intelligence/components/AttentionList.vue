<!--
  The one exceptions list: a title, then one line per item with a severity
  dot, what is wrong and optionally what it costs, and one action at the end.

  A row is a single line (`truncate`; the full sentence is the tooltip and is
  what assistive tech reads). The action is an underlined text link, with no
  icon: the underline already says it is a link. The title is descriptive; the
  `hint` states the rule (threshold, unit) that put a row here.

  The dot is the only colour. `text` carries the meaning and `consequence` the
  stake ("₹4.2M at risk"), so the row is readable with the dot removed. `to`
  navigates inside the app, `href` leaves it and says so to assistive tech.

  An empty list says so. A section that quietly vanishes reads as "not loaded".

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
  <section class="flex min-w-0 flex-col gap-2">
    <SectionHeader :title="title" :hint="hint" variant="caption" :level="level" />
    <ul v-if="items.length" class="divide-y divide-outline-gray-1 overflow-hidden rounded-lg border border-outline-gray-1 bg-card">
      <li v-for="(item, i) in items" :key="i" class="flex min-w-0 items-center gap-3 px-3 py-2">
        <StatusDot :severity="item.severity" dot-only />
        <p class="min-w-0 flex-1 truncate text-base" :title="full(item)">
          <span class="font-medium text-ink-gray-9">{{ item.text }}</span>
          <span v-if="item.consequence" class="text-ink-gray-7"> · {{ item.consequence }}</span>
        </p>
        <RouterLink v-if="item.link?.to" :to="item.link.to" :class="LINK">{{ item.link.label }}</RouterLink>
        <a v-else-if="item.link?.href" :href="item.link.href" target="_blank" rel="noopener" :class="LINK">
          {{ item.link.label }}<span class="sr-only"> (opens in new tab)</span>
        </a>
        <button v-else-if="item.link?.onClick" type="button" :class="LINK" @click="item.link.onClick">{{ item.link.label }}</button>
      </li>
    </ul>
    <p v-else class="text-base text-ink-gray-7">{{ emptyText }}</p>
  </section>
</template>

<script lang="ts">
export interface AttentionItem {
  severity?: string | null
  /** What is wrong, in a sentence. */
  text: string
  /** What it costs or risks, e.g. "₹4.2M overdue". */
  consequence?: string
  /** Where to act: `to` is a router location, `href` an external URL, `onClick` an in-page action (a drill-down dialog). */
  link?: { label: string; to?: string; href?: string; onClick?: () => void }
}
</script>

<script setup lang="ts">
import SectionHeader from './SectionHeader.vue'
import StatusDot from './StatusDot.vue'

withDefaults(
  defineProps<{
    items: AttentionItem[]
    title?: string
    /** Document outline position of the title. */
    level?: 2 | 3 | 4
    /** The rule behind the list: threshold and unit. */
    hint?: string
    emptyText?: string
  }>(),
  { title: 'Exceptions', level: 3, emptyText: 'Nothing needs attention.' },
)

const LINK = 'inline-flex min-h-6 min-w-6 shrink-0 items-center justify-center text-sm font-medium text-accent-strong underline underline-offset-2'

const full = (item: AttentionItem) => (item.consequence ? `${item.text}. ${item.consequence}` : item.text)
</script>
