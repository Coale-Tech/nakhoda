<script setup>
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { FrappeUIProvider } from "frappe-ui";
import AppSidebar from "./components/AppSidebar.vue";
import AppTopBar from "./components/AppTopBar.vue";
import ChatButton from "./components/ChatButton.vue";
import { DASHBOARD_ROUTE_NAMES, EXTRA_CACHED_VIEWS } from "./intelligence/helpers/dashboards";
import { useBreakpoint } from "./intelligence/composables/useBreakpoint";

// Derived from the registry, not hand-listed: a dashboard missing here silently
// loses its tab and filter state on every navigation.
const cachedViews = [...DASHBOARD_ROUTE_NAMES, ...EXTRA_CACHED_VIEWS];

const route = useRoute();
const navOpen = ref(false);
const { isPhone } = useBreakpoint();
// A drawer left open across a resize to desktop would keep `main` inert.
watch(isPhone, (phone) => { if (!phone) navOpen.value = false; });

// The dashboards scroll the document; the other routes (Ask, Dashboards,
// BoardPresentationMode) keep the fixed-viewport shell with an inner scroller.
const docScroll = computed(() => DASHBOARD_ROUTE_NAMES.includes(route.name));

// keep-alive retains each page's DOM, and window scroll is shared by all of
// them, so a new page would otherwise open at the previous one's scroll offset.
watch(() => route.path, () => window.scrollTo(0, 0), { flush: "post" });

const focusMain = () => document.getElementById("main-content")?.focus();

/**
 * Workbench shell: a persistent left sidebar (240px, frappe-ui's default; an off-canvas drawer
 * under 768px, opened from `AppTopBar`) and the main area. `FrappeUIProvider`
 * keeps the imperative `dialog.*` / `toast.*` portals mounted. The shell tokens
 * flip with `[data-theme="dark"]`.
 *
 * On the dashboards the document itself scrolls (root `min-h-screen`, sidebar
 * sticky): on a phone that keeps the browser's own scrolling and address-bar
 * behaviour instead of nesting a scroller in a fixed viewport. A page root that
 * asks for `h-full` is grown to the remaining height by `.app-main-doc`
 * (style.css), so full-height layouts still fill the screen.
 *
 * The shell deliberately renders no title bar. Dashboards draw one header
 * through `IntelligenceDashboardShell` (`title`, `updatedAt`, `#actions`);
 * drill-down pages render their own `Breadcrumbs`.
 */
</script>

<template>
	<FrappeUIProvider>
		<div
			class="flex w-full bg-canvas text-ink-gray-8"
			:class="docScroll ? 'min-h-screen' : 'h-screen overflow-hidden'"
		>
			<a
				href="#main-content"
				class="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[60] focus:rounded focus:bg-surface-white focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:text-ink-gray-9 focus:shadow-lg"
				@click.prevent="focusMain"
			>Skip to content</a>
			<AppSidebar v-model:open="navOpen" />

			<main
				id="main-content"
				tabindex="-1"
				class="flex min-w-0 flex-1 flex-col max-md:pb-16"
				:class="docScroll ? 'app-main-doc min-h-screen' : 'h-full min-h-0 overflow-auto'"
				:inert="navOpen ? '' : undefined"
			>
				<AppTopBar :open="navOpen" @toggle="navOpen = !navOpen" />
				<router-view v-slot="{ Component }">
					<keep-alive :include="cachedViews">
						<component :is="Component" />
					</keep-alive>
				</router-view>
			</main>
			<ChatButton />
		</div>
	</FrappeUIProvider>
</template>
