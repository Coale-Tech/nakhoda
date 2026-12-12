<!--
  The secondary-tab brief: one verdict banner, then one list of what to do.

  The server brief carries a headline, `details` that restate its figures, and
  `actions` that restate the details. Rendered as three blocks the same fact
  appeared three or four times (banner, facts, an "Actions" card with an index
  number and a floated amount). Here the headline is the banner; when actions
  exist they replace the details, each as one AttentionList row: the action as
  the sentence, the reason and the stake as its consequence. No actions: the
  details stay, because then nothing else says them.

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
  <div class="flex min-w-0 flex-col gap-4">
    <InsightBanner :brief="bannerBrief" :as-of="asOf" />
    <slot />
    <AttentionList v-if="items.length" :items="items" title="Recommended actions" :level="2" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AttentionList, { type AttentionItem } from './AttentionList.vue'
import InsightBanner from './InsightBanner.vue'
import type { Brief } from './TabBrief.vue'

const props = defineProps<{ brief?: Brief | null; asOf?: string }>()

const hasActions = computed(() => !!props.brief?.actions?.length)
const bannerBrief = computed<Brief | null>(() =>
  props.brief ? { ...props.brief, details: hasActions.value ? undefined : props.brief.details } : null,
)
const items = computed<AttentionItem[]>(() =>
  (props.brief?.actions ?? []).map((a) => ({
    severity: 'none',
    text: a.title,
    consequence: [a.text, a.impact ? `At stake: ${a.impact}.` : ''].filter(Boolean).join(' '),
  })),
)
</script>
