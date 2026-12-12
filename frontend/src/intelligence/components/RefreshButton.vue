<!--
  The one Refresh button for every dashboard header: subtle variant, refresh icon,
  "Refresh" label. It exists so the control is identical everywhere (it was a
  plain subtle text button on some pages, an icon button on others, and had no
  loading announcement on any).

  Emits `click`. While `loading`, frappe-ui's Button shows its spinner and
  disables itself; `aria-busy` tells assistive tech why.

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
  <Button variant="subtle" :loading="loading" :aria-busy="loading" @click="$emit('click')">
    <template #prefix><RefreshCw class="size-4" aria-hidden="true" /></template>
    {{ label }}
  </Button>
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'
import { RefreshCw } from 'lucide-vue-next'

withDefaults(defineProps<{ loading?: boolean; label?: string }>(), { loading: false, label: 'Refresh' })
defineEmits<{ click: [] }>()
</script>
