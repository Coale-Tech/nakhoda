<!--
  The empty state for an overview with nothing to show yet: a centred panel with
  one reason and one next step, instead of a paragraph pinned to the left of an
  empty page. The icon is a plain grey glyph, not a filled disc. `steps` lists
  what will appear once data exists, so the page still says what it is for.

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
  <section class="flex min-w-0 flex-col items-center gap-4 rounded-lg border border-dashed border-outline-gray-2 bg-card px-6 py-12 text-center">
    <component :is="icon" class="size-6 text-ink-gray-5" aria-hidden="true" />
    <div class="flex max-w-xl flex-col gap-1.5">
      <h3 class="text-lg font-semibold text-ink-gray-9">{{ title }}</h3>
      <p class="text-base text-ink-gray-7">{{ text }}</p>
    </div>
    <ul v-if="steps?.length" class="flex max-w-xl flex-wrap justify-center gap-2">
      <li v-for="s in steps" :key="s" class="rounded-full bg-surface-gray-2 px-3 py-1 text-sm text-ink-gray-8">{{ s }}</li>
    </ul>
    <RouterLink
      v-if="action?.to"
      :to="action.to"
      class="rounded-lg bg-accent px-4 py-2 text-base font-medium text-canvas hover:bg-accent-strong"
    >{{ action.label }}</RouterLink>
    <a
      v-else-if="action?.href"
      :href="action.href"
      target="_blank"
      rel="noopener"
      class="rounded-lg bg-accent px-4 py-2 text-base font-medium text-canvas hover:bg-accent-strong"
    >{{ action.label }}<span class="sr-only"> (opens in new tab)</span></a>
  </section>
</template>

<script setup lang="ts">
import { Inbox } from 'lucide-vue-next'
import type { Component } from 'vue'

withDefaults(
  defineProps<{
    title: string
    text: string
    icon?: Component
    /** What will appear here once there is data. */
    steps?: string[]
    action?: { label: string; to?: string; href?: string }
  }>(),
  { icon: () => Inbox },
)
</script>
