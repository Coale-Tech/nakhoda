<!--
  Footer for a list that shows its first `limit` rows: "Show all N" / "Show first
  N". Renders nothing when the list already fits. The parent owns the expanded
  flag and slices its own rows.

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
  <button
    v-if="total > limit"
    type="button"
    class="w-full bg-surface-gray-1 px-4 py-3 text-center text-sm font-medium text-accent-strong hover:underline"
    :aria-expanded="expanded"
    @click="$emit('toggle')"
  >
    {{ expanded ? `Show first ${fmtInt(limit)}` : `Show all ${fmtInt(total)}` }}
  </button>
</template>

<script setup lang="ts">
import { fmtInt } from '../utils/format'

withDefaults(defineProps<{ total: number; expanded: boolean; limit?: number }>(), { limit: 10 })
defineEmits<{ toggle: [] }>()
</script>
