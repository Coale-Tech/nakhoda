<!--
  Footer for a capped table: "Show all N" until expanded. Pair with the page's
  `capRows(key, rows, limit)`; v-model is the expanded flag. Renders nothing when
  every row already fits.

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
  <div v-if="!modelValue && total > limit" class="flex justify-center border-t border-outline-gray-1 p-2">
    <Button size="sm" variant="ghost" @click="emit('update:modelValue', true)">Show all {{ fmtInt(total) }}</Button>
  </div>
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'
import { fmtInt } from '../utils/format'

withDefaults(defineProps<{ total: number; limit?: number; modelValue?: boolean }>(), { limit: 10, modelValue: false })
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()
</script>
