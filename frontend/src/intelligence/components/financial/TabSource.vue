<!--
  Source line at the foot of a finance tab: where the figures come from, any
  definition worth stating once, and when they were retrieved. The page provides
  `financeRetrieved` (the generated_at of the feed the open tab reads); a tab
  whose feed carries its own stamp passes `retrieved`.

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
	<p class="text-sm text-ink-gray-6">
		Source: {{ sources.join('; ') }}.{{ footnote ? ` ${footnote}` : '' }}{{ when ? ` Retrieved ${formatDate(when)}.` : '' }}
	</p>
</template>

<script setup lang="ts">
import { computed, inject, type Ref } from 'vue'
import { formatDate } from '../../utils/format'

const props = defineProps<{
	sources: string[]
	footnote?: string
	retrieved?: string | null
}>()

const injected = inject<Ref<string | undefined> | undefined>('financeRetrieved', undefined)
const when = computed(() => props.retrieved ?? injected?.value)
</script>
