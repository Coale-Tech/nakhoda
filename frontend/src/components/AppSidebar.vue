<script setup>
import { computed, nextTick, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { useStorage } from "@vueuse/core";
import { X } from "lucide-vue-next";
import { call, Sidebar, SidebarCollapseToggle, SidebarHeader, SidebarItem, SidebarSection } from "frappe-ui";
import Settings from "../settings/Settings.vue";
import { useBreakpoint } from "../intelligence/composables/useBreakpoint";
import { DOMAIN_DASHBOARDS, INTELLIGENCE_DASHBOARDS } from "../intelligence/helpers/dashboards";

/**
 * Persistent left navigation for the workbench, built from frappe-ui's
 * `Sidebar` family (`Sidebar`, `SidebarHeader`, `SidebarSection`,
 * `SidebarItem`, `SidebarCollapseToggle`) rather than hand-rolled markup, so it
 * inherits the library's 48px header, row height, tooltips on the collapsed
 * rail, `aria-current`, focus ring and the `<nav aria-label="Main">` landmark.
 * The collapsed preference persists across sessions, keyed per-app.
 *
 * Below 768px it is an off-canvas drawer instead: `open` (v-model, owned by
 * App.vue, opened from AppTopBar's hamburger) slides it in over a backdrop.
 * While open, focus is trapped in it, Esc / the backdrop / the close button /
 * any link click / a route change close it, and focus goes back to the
 * hamburger. While closed it is `inert`, so its ~19 links are not tab stops
 * behind the page. The collapsed rail has no meaning on a phone and is ignored.
 *
 * Navigation covers what Nakhoda owns (Ask), the Coale intelligence
 * dashboards (built from the one registry in `intelligence/helpers/dashboards.ts`,
 * so a new domain is one registry row) plus one link out to
 * the stock Frappe Insights app, which owns workbooks, queries and data sources.
 */
const props = defineProps({ open: { type: Boolean, default: false } });
const emit = defineEmits(["update:open"]);
const route = useRoute();
const { isPhone } = useBreakpoint();
const isCollapsed = useStorage("nakhoda:sidebarCollapsed", false);
const navEl = ref(null);
// Collapsing means nothing on a phone: the drawer is always the full list.
const collapsed = computed({
	get: () => isCollapsed.value && !isPhone.value,
	set: (v) => { isCollapsed.value = !!v; },
});

const close = () => emit("update:open", false);
// Closed drawer: unreachable by keyboard and hidden from assistive tech.
const drawerClosed = () => isPhone.value && !props.open;
const focusables = () => [...navEl.value.querySelectorAll("a[href], button:not([disabled])")];

// Modified clicks open a new tab without navigating, so they must not highlight.
// Set on click, not on the route: dashboards are lazy chunks, so the first visit
// would otherwise leave the old row lit until the chunk arrives (CRM does this too).
const pendingRoute = ref(null);
function selectItem(e, link) {
	if (link.route && !(e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button)) pendingRoute.value = link.route;
}
const isActive = (link) => (pendingRoute.value ? pendingRoute.value === link.route : undefined);

watch(() => route.fullPath, () => {
	pendingRoute.value = null;
	close();
});
watch(
	() => props.open,
	async (open) => {
		if (!isPhone.value) return;
		await nextTick();
		if (open) focusables()[0]?.focus();
		else document.querySelector("[data-nav-toggle]")?.focus();
	},
);

function onKeydown(e) {
	if (!isPhone.value || !props.open) return;
	if (e.key === "Escape") return close();
	if (e.key !== "Tab") return;
	const items = focusables();
	const edge = e.shiftKey ? items[0] : items.at(-1);
	if (document.activeElement === edge) {
		e.preventDefault();
		(e.shiftKey ? items.at(-1) : items[0]).focus();
	}
}

// Picking anything in the drawer (even the page you are already on, which fires
// no route change) dismisses it.
function onNavClick(e) {
	// Rows and the close button only: the header's user-menu trigger must not dismiss the drawer.
	if (isPhone.value && e.target.closest("a, [data-slot=sidebar-item] button, [data-close]")) close();
}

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
// `SidebarItem` takes a `lucide-*` class or a component as `icon`; the registry
// holds lucide-vue-next components.
const fromRegistry = (d) => ({ label: d.label, icon: d.icon, route: d.route });

const navGroups = [
	{
		label: "Workbench",
		links: [
			{ label: "Ask", icon: "lucide-message-circle", route: "Ask" },
		],
	},
	{ label: "Executive", links: [fromRegistry(executive)] },
	{ label: "Intelligence", links: DOMAIN_DASHBOARDS.map(fromRegistry) },
	{ label: "Explore", links: [{ label: "Search", icon: "lucide-search", route: "CrossDashboardSearch" }] },
	{
		label: "Insights",
		links: [{ label: "Open Insights", icon: "lucide-external-link", href: "/insights" }],
	},
];

// Not a route: mirrors Insights' `AppSidebar.vue`, which opens Settings as
// a dialog (`showSettingsDialog`) rather than navigating - see
// `settings/Settings.vue`'s header for why every other link here is a
// route and this one deliberately isn't.
const showSettingsDialog = ref(false);

// Identity comes from the page boot payload (`www/_nakhoda.py`).
const user = window.boot?.user;
const userMenu = [
	...(window.boot?.has_desk_access
		? [{ label: "Open in Desk", icon: "lucide-layout-grid", onClick: () => window.open("/app", "_blank") }]
		: []),
	{
		label: "Log out",
		icon: "lucide-log-out",
		onClick: () => call("logout").finally(() => (window.location.href = "/login")),
	},
];
</script>

<template>
	<!-- Sticky on desktop so the rail stays put while the document scrolls. On a
	     phone the drawer below is fixed, so this wrapper takes no space. -->
	<div class="shrink-0 md:sticky md:top-0 md:h-screen md:self-start">
		<div v-if="isPhone && open" class="fixed inset-0 z-40 bg-black/40" aria-hidden="true" @click="close" />
		<!-- The drawer shell: the dialog on a phone, a plain wrapper from 768px up.
		     The `Sidebar` inside is the `<nav aria-label="Main">` landmark. -->
		<div
			id="app-nav"
			ref="navEl"
			:role="isPhone && open ? 'dialog' : undefined"
			:aria-modal="isPhone && open ? 'true' : undefined"
			:aria-label="isPhone && open ? 'Navigation' : undefined"
			class="h-full bg-canvas max-md:fixed max-md:inset-y-0 max-md:left-0 max-md:z-50 max-md:w-72 max-md:shadow-xl max-md:transition-transform max-md:duration-300 max-md:ease-in-out motion-reduce:transition-none"
			:class="drawerClosed() ? 'max-md:-translate-x-full' : ''"
			:inert="drawerClosed() ? '' : undefined"
			@keydown="onKeydown"
			@click="onNavClick"
		>
			<Sidebar
				v-model:collapsed="collapsed"
				:collapsible="!isPhone"
				:width="isPhone ? '18rem' : undefined"
				class="border-r border-outline-gray-2"
			>
				<div class="flex items-center">
					<div class="min-w-0 flex-1">
						<SidebarHeader title="Nakhoda" :subtitle="user?.full_name" :logo="logoUrl" :menu-items="userMenu" />
					</div>
					<button
						v-if="isPhone"
						type="button"
						data-close
						class="mr-1 grid size-10 shrink-0 place-items-center rounded text-ink-gray-7 focus-visible:focus-ring"
						aria-label="Close navigation"
					>
						<X class="size-5" aria-hidden="true" />
					</button>
				</div>

				<div class="flex-1 overflow-y-auto px-1 pb-2">
					<h2 class="sr-only">Navigation</h2>
					<SidebarSection v-for="group in navGroups" :key="group.label" :label="group.label">
						<SidebarItem
							v-for="link in group.links"
							:key="link.label"
							class="max-md:!h-10"
							:label="link.label"
							:icon="link.icon"
							:route="link.route ? { name: link.route } : undefined"
							:href="link.href"
							:active="isActive(link)"
							@click="selectItem($event, link)"
						/>
					</SidebarSection>
				</div>

				<div class="border-t border-outline-gray-2 px-1 py-2">
					<SidebarItem label="Settings" icon="lucide-settings" class="max-md:!h-10" @click="showSettingsDialog = true" />
					<SidebarCollapseToggle v-if="!isPhone" />
				</div>
			</Sidebar>
		</div>
	</div>

	<Settings v-model="showSettingsDialog" />
</template>
