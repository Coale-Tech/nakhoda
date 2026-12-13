<script setup>
import { Dialog } from "frappe-ui";
import { shallowRef } from "vue";
import TabbedSidebarLayout from "../components/TabbedSidebarLayout.vue";
import AgentsSettings from "./AgentsSettings.vue";
import AISettings from "./AISettings.vue";
import BusinessSettings from "./BusinessSettings.vue";
import GeneralSettings from "./GeneralSettings.vue";
import PermissionsSettings from "./PermissionsSettings.vue";
import SemanticSettings from "./SemanticSettings.vue";

/**
 * Ported from Insights' `src2/settings/Settings.vue`: a `Dialog` holding a
 * `TabbedSidebarLayout` of grouped tabs, opened from `AppSidebar.vue`
 * instead of routed - every other surface in this SPA is a route, but
 * Settings specifically is not, to match Insights' actual UX (a modal, not
 * a page with its own URL). Two adaptations for this installed frappe-ui
 * version, not Insights' bespoke `TabbedSidebarLayout`:
 *
 * - `size="4xl"` + `bare` as flat props, not `:options="{ size: '4xl' }"`
 *   + `#body` - this frappe-ui version (`1.0.0-beta.29`) deprecated the
 *   `options`/`#body` pair in favour of flat props + `#default`, and using
 *   the deprecated spelling would just emit a console warning on every
 *   open for no behavioural difference.
 * - Icons are `lucide-*` CSS classes (`TabbedSidebarLayout`'s existing
 *   contract, see that file), not imported `lucide-vue-next` components.
 *
 * Insights ships Profile / General / AI Analytics / Users / Permissions /
 * Data Store across an Account group and an Organization group. General /
 * AI Model / Permissions carry over into the Organization group here -
 * Profile/Users have no in-SPA user management to back them (Frappe's own
 * desk user list and the `Nakhoda Admin` role cover it). Data Store is
 * Insights' own tab now and is not duplicated here.
 *
 * AI Model (`AISettings.vue`) picks the Flow Model every Nakhoda agent runs on; Agents
 * (`AgentsSettings.vue`) manages the per-dashboard chat agents. Both talk to `nakhoda.api.agents`.
 *
 * Finance and reports (`BusinessSettings.vue`) edits the finance and executive-report fields of
 * `Nakhoda Intelligence Settings` through `nakhoda.api.business_settings`.
 *
 * A fourth candidate, MCP/plugin config (`Nakhoda MCP Server`,
 * `12-build-plan.md` Phase 6), stays out: it's a `Link` field pointing at
 * `Nakhoda Space` (per-space plugin registration), not a global setting,
 * and no Space-scoped page exists yet in this frontend to host it - adding
 * it here would model per-space plugin config as an app-wide toggle, which
 * the schema doesn't support.
 */
const showDialog = defineModel({ required: true, default: false });

const tabGroups = [
	{
		groupLabel: "Organization",
		tabs: [
			{ label: "General", icon: "lucide-settings", component: GeneralSettings },
			{ label: "AI Model", icon: "lucide-brain", component: AISettings },
			{ label: "Agents", icon: "lucide-bot", component: AgentsSettings },
			{ label: "Finance and reports", icon: "lucide-calculator", component: BusinessSettings },
			{ label: "Semantic Model", icon: "lucide-book-open", component: SemanticSettings },
			{ label: "Permissions", icon: "lucide-key-round", component: PermissionsSettings },
		],
	},
];
const activeTab = shallowRef(tabGroups[0].tabs[0]);
</script>

<template>
	<Dialog v-model="showDialog" size="4xl" bare>
		<div class="relative flex text-base" :style="{ height: 'calc(100vh - 12rem)' }">
			<TabbedSidebarLayout title="Settings" :tabs="tabGroups" v-model:activeTab="activeTab" />
		</div>
	</Dialog>
</template>
