<script setup>
import { ref } from "vue";
import { useRoute } from "vue-router";
import { useStorage } from "@vueuse/core";
import SidebarLink from "./SidebarLink.vue";
import Settings from "../settings/Settings.vue";
import { DOMAIN_DASHBOARDS, INTELLIGENCE_DASHBOARDS } from "../intelligence/helpers/dashboards";

/**
 * Persistent left navigation for the workbench, styled after Insights'
 * `AppSidebar.vue`: a collapsible rail (48px icons-only / 224px full) with
 * grouped links, an uppercase group label per section, and a collapse toggle
 * pinned to the bottom. The collapsed preference persists across sessions
 * the same way Insights does it, keyed per-app so the two don't collide.
 *
 * Navigation covers what Nakhoda owns (Ask), the Coale intelligence
 * dashboards (built from the one registry in `intelligence/helpers/dashboards.ts`,
 * so a new domain is one registry row) plus one link out to
 * the stock Frappe Insights app, which owns workbooks, queries and data sources.
 */
const route = useRoute();
const isCollapsed = useStorage("nakhoda:sidebarCollapsed", false);

/**
 * Served by Frappe's asset pipeline (`nakhoda/public/nakhoda-logo.png`,
 * symlinked to `sites/assets/nakhoda/...` on `bench build`) - not a file
 * inside this Vite project. Bound via `:src` rather than a static template
 * attribute so `@vitejs/plugin-vue`'s asset-url transform leaves it as a
 * plain runtime string instead of trying to resolve/bundle it.
 */
const logoUrl = "/assets/nakhoda/nakhoda-logo.png";

/**
 * Workbooks, queries and data sources are stock Frappe Insights' job now, so
 * the one entry for them is a plain `<a>` (`href`, not `to`) to the Insights
 * SPA - a full page load, since Insights is a separate app, not a route here.
 */
const executive = INTELLIGENCE_DASHBOARDS.find((d) => d.id === "executive");
// Registry icons are lucide-vue-next components, not `lucide-*` classes, so they
// travel as `iconComponent` and render through SidebarLink's `icon` slot.
const fromRegistry = (d) => ({ label: d.label, iconComponent: d.icon, to: d.route });

const navGroups = [
	{
		label: "Workbench",
		links: [
			{ label: "Ask", icon: "lucide-message-circle", to: "Ask" },
		],
	},
	{ label: "Executive", links: [fromRegistry(executive)] },
	{ label: "Intelligence", links: DOMAIN_DASHBOARDS.map(fromRegistry) },
	{ label: "Explore", links: [{ label: "Search", icon: "lucide-search", to: "CrossDashboardSearch" }] },
	{
		label: "Insights",
		links: [{ label: "Open Insights", icon: "lucide-external-link", href: "/insights" }],
	},
];

function isGroupLinkActive(link) {
	return route.name === link.to;
}

// Not a route: mirrors Insights' `AppSidebar.vue`, which opens Settings as
// a dialog (`showSettingsDialog`) rather than navigating - see
// `settings/Settings.vue`'s header for why every other link here is a
// route and this one deliberately isn't.
const showSettingsDialog = ref(false);
</script>

<template>
	<nav
		aria-label="Main"
		class="flex h-full flex-col justify-between border-r border-outline-gray-2 bg-surface-gray-1 transition-all duration-300 ease-in-out motion-reduce:transition-none"
		:class="isCollapsed ? 'w-12' : 'w-56'"
	>
		<div class="flex min-h-0 flex-col overflow-hidden">
			<div class="flex h-12 items-center gap-2 overflow-hidden px-3">
				<img :src="logoUrl" alt="" class="h-6 w-6 flex-shrink-0 rounded" />
				<span
					class="text-base-semibold text-ink-gray-9 duration-300 ease-in-out motion-reduce:transition-none"
					:class="isCollapsed ? 'w-0 overflow-hidden opacity-0' : 'w-auto truncate opacity-100'"
				>
					Nakhoda
				</span>
			</div>
			<div class="flex flex-col overflow-y-auto px-2 pb-2">
				<template v-for="group in navGroups" :key="group.label">
					<div
						v-if="!isCollapsed"
						class="px-2 pb-1 pt-3 text-xs font-medium uppercase tracking-wide text-ink-gray-5"
					>
						{{ group.label }}
					</div>
					<SidebarLink
						v-for="link in group.links"
						:key="link.label"
						class="my-0.5"
						:icon="link.icon"
						:label="link.label"
						:to="link.to"
						:href="link.href"
						:is-active="isGroupLinkActive(link)"
						:is-collapsed="isCollapsed"
					>
						<template v-if="link.iconComponent" #icon>
							<span class="grid h-5 w-6 flex-shrink-0 place-items-center">
								<component
									:is="link.iconComponent"
									class="size-4 text-ink-gray-6"
									aria-hidden="true"
								/>
							</span>
						</template>
					</SidebarLink>
				</template>
			</div>
		</div>
		<div class="border-t border-outline-gray-2 px-2 py-2">
			<SidebarLink
				label="Settings"
				icon="lucide-settings"
				:is-collapsed="isCollapsed"
				class="my-0.5"
				@click="showSettingsDialog = true"
			/>
			<SidebarLink
				:label="isCollapsed ? 'Expand' : 'Collapse'"
				:icon="isCollapsed ? 'lucide-panel-left-open' : 'lucide-panel-left-close'"
				:is-collapsed="isCollapsed"
				class="my-0.5"
				@click="isCollapsed = !isCollapsed"
			/>
		</div>
	</nav>

	<Settings v-model="showSettingsDialog" />
</template>
