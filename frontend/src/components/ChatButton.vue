<script setup>
import { computed } from "vue";
import { useRoute } from "vue-router";
import { openChat } from "../composables/useChat.js";
import { chatAgent, INTELLIGENCE_DASHBOARDS } from "../intelligence/helpers/dashboards";

/**
 * Floating chat on every intelligence dashboard, wearing Flow's own mark (the `flow-duotone` icon
 * from Frappe's `module-icons.svg`, which Flow's sidebar header uses; copied here because the
 * SPA does not load Frappe's icon sprite): opens Flow's panel on that dashboard's agent
 * (its persona, skills and the administrator's guidance). Other pages have no button; Ask is
 * their question box.
 */
const route = useRoute();
const onDashboard = computed(() => INTELLIGENCE_DASHBOARDS.some((d) => d.route === route.name));
const agent = computed(() => chatAgent(route.name));
</script>

<template>
	<button
		v-if="onDashboard"
		type="button"
		class="fixed bottom-6 right-6 z-40 grid size-12 place-items-center rounded-full border border-outline-gray-2 bg-surface-white shadow-lg transition-transform hover:scale-105 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4 motion-reduce:transition-none"
		:aria-label="agent.label"
		:title="agent.label"
		@click="openChat(agent.name)"
	>
		<svg viewBox="0 0 24 24" class="size-7" aria-hidden="true">
			<path
				d="M3.2 5.35H14.4A4 4 0 0 1 18.4 9.35V13.35A4 4 0 0 1 14.4 17.35H9.6A4 4 0 0 1 5.6 13.35V8.45H3.2Z"
				style="fill: var(--ink-gray-3)"
			/>
			<g style="fill: var(--ink-gray-6)">
				<path
					d="M3.2 2.95H14.4A6.4 6.4 0 0 1 20.8 9.35V13.35A6.4 6.4 0 0 1 14.4 19.75H9.6A6.4 6.4 0 0 1 3.2 13.35V8.45H5.6V13.35A4 4 0 0 0 9.6 17.35H14.4A4 4 0 0 0 18.4 13.35V9.35A4 4 0 0 0 14.4 5.35H3.2Z"
				/>
				<circle cx="9.1" cy="10.8" r="1.65" />
				<circle cx="14.5" cy="10.8" r="1.65" />
			</g>
		</svg>
	</button>
</template>
