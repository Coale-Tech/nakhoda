<!--
  Loading placeholder shaped like the content it replaces. Caller sets the
  dimensions:

    <SkeletonBlock class="h-7 w-28" />

  `skeleton-block` is kept as a stable hook for specs and callers. frappe-ui's
  Skeleton pulses unconditionally, so the pulse is dropped under
  prefers-reduced-motion here; the placeholder itself stays.
-->
<template>
  <Skeleton class="skeleton-block rounded-4 motion-reduce:animate-none" />
</template>

<script setup lang="ts">
import { Skeleton } from 'frappe-ui'
</script>
