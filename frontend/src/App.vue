<script setup>
import { FrappeUIProvider } from "frappe-ui";
import AppSidebar from "./components/AppSidebar.vue";
import ChatButton from "./components/ChatButton.vue";
import { DASHBOARD_ROUTE_NAMES, EXTRA_CACHED_VIEWS } from "./intelligence/helpers/dashboards";

// Derived from the registry, not hand-listed: a dashboard missing here silently
// loses its tab and filter state on every navigation.
const cachedViews = [...DASHBOARD_ROUTE_NAMES, ...EXTRA_CACHED_VIEWS];

/**
 * Workbench shell: a persistent left sidebar (236px) and a scrollable main
 * area. `FrappeUIProvider` keeps the imperative `dialog.*` / `toast.*`
 * portals mounted. The shell tokens flip with `[data-theme="dark"]`.
 *
 * The shell deliberately renders no title bar. It used to carry a `PageHeader`
 * echoing `route.meta.label`, which meant every page showed its own name
 * twice - once from the shell, once from the page's own `<h2>` - and left the
 * drill-down pages rendering breadcrumbs *underneath* a bar that already
 * named where you were. Each route now owns one `h-12` header with
 * `Breadcrumbs` on the left and its actions on the right, which is Insights'
 * arrangement and the only one that can express a hierarchy.
 */
</script>

<template>
	<FrappeUIProvider>
		<div class="flex h-screen w-screen overflow-hidden bg-surface-base text-ink-gray-8">
			<AppSidebar />

			<main class="flex h-full min-h-0 min-w-0 flex-1 flex-col overflow-auto">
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
