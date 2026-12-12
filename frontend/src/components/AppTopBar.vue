<script setup>
import { Menu } from "lucide-vue-next";

/**
 * Phone-only top bar (hidden from 768px up): the hamburger that opens the
 * off-canvas sidebar, plus the product mark, so a 375px screen is not all
 * navigation. `open` only drives `aria-expanded`; `App.vue` owns the state.
 * `data-nav-toggle` is how the sidebar hands focus back here when it closes.
 */
defineProps({ open: { type: Boolean, default: false } });
defineEmits(["toggle"]);
</script>

<template>
	<header class="sticky top-0 z-30 flex h-12 shrink-0 items-center gap-1 border-b border-outline-gray-2 bg-surface-base px-1 md:hidden">
		<button
			type="button"
			data-nav-toggle
			class="grid size-11 place-items-center rounded text-ink-gray-8"
			aria-label="Open navigation"
			aria-controls="app-nav"
			:aria-expanded="open"
			@click="$emit('toggle')"
		>
			<Menu class="size-5" aria-hidden="true" />
		</button>
		<span class="text-base font-semibold text-ink-gray-9">Nakhoda</span>
	</header>
</template>
