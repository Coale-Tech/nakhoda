<script setup>
import { Badge, Button, call, FormControl, LoadingIndicator, toast } from "frappe-ui";
import { computed, onMounted, ref } from "vue";
import SettingItem from "./SettingItem.vue";
import { useAgents } from "../composables/useAgents.js";
import { useSettings } from "../composables/useSettings.js";

/**
 * Which model the chat agents run on, and how many questions they may answer per window.
 *
 * Ask, the dashboard agents and the executive report run on Frappe Flow, so the model is a
 * `Flow Model` (added in the Flow desk, credentials included), not a provider configured here.
 * Choosing one sets it on every Nakhoda agent; the Agents tab overrides it per dashboard.
 */
const settings = useSettings();
const agents = useAgents();

const status = ref({ quota_used: 0, unlimited: false, last_answer: null });
const choice = ref("");
const applying = ref(false);

onMounted(async () => {
	await agents.load();
	choice.value = agents.data.value.model || agents.data.value.models[0]?.name || "";
	try {
		status.value = (await call("nakhoda.api.ai.status")) || status.value;
	} catch {
		// the usage strip is informational; the tab still works without it
	}
});

const models = computed(() => agents.data.value.models);
const modelOptions = computed(() =>
	models.value.map((m) => ({ value: m.name, label: `${m.title} (${m.model_id})` })),
);
const changed = computed(() => choice.value && choice.value !== agents.data.value.model);

const scheduleOptions = ["Disabled", "Daily", "Weekly", "Monthly"].map((v) => ({ value: v, label: v }));

const quotaPercent = computed(() => {
	const total = Number(settings.doc.daily_ai_quota) || 100;
	return Math.min(100, ((status.value.quota_used || 0) / total) * 100);
});
const quotaColor = computed(() => {
	if (quotaPercent.value >= 90) return "bg-surface-red-5";
	if (quotaPercent.value >= 70) return "bg-surface-amber-5";
	return "bg-surface-blue-5";
});

function formatDate(value) {
	const date = value ? new Date(value) : null;
	return date && !Number.isNaN(date.getTime()) ? date.toLocaleString() : "Never";
}

async function applyModel() {
	applying.value = true;
	try {
		await agents.setModel(choice.value);
		toast.success("Every agent now runs on this model.");
	} catch {
		toast.error("Could not change the model.");
	} finally {
		applying.value = false;
	}
}
</script>

<template>
	<div class="flex h-full flex-col gap-6 overflow-y-auto p-8">
		<div v-if="settings.loading.value || agents.loading.value" class="flex flex-1 items-center justify-center">
			<LoadingIndicator class="size-6" />
		</div>
		<div
			v-else-if="settings.error.value || agents.error.value"
			class="max-w-2xl rounded-sm border border-outline-red-2 bg-surface-red-1 p-4 text-sm text-ink-red-6"
		>
			Could not load settings.
		</div>

		<template v-else>
			<div class="flex items-center justify-between">
				<div>
					<h1 class="text-xl font-semibold text-ink-gray-9">AI Model</h1>
					<p class="mt-1 text-sm text-ink-gray-6">
						The model behind Ask, the dashboard agents and the executive report.
					</p>
				</div>
				<Badge v-if="models.length" variant="subtle" theme="green" size="md">Ready</Badge>
				<Badge v-else variant="subtle" theme="gray" size="md">No model</Badge>
			</div>

			<div v-if="!models.length" class="rounded-sm border border-outline-gray-2 bg-surface-gray-1 p-4 text-sm text-ink-gray-7">
				No model is enabled. Add one under
				<a href="/app/flow-model" target="_blank" class="underline">Flow Model</a>
				(a provider key, or a ChatGPT subscription login), then reload this page.
			</div>
			<SettingItem
				v-else
				label="Model"
				description="Applied to every Nakhoda agent. Pick a different one for a single dashboard under Agents."
			>
				<div class="flex w-full flex-col gap-2">
					<FormControl type="select" v-model="choice" :options="modelOptions" />
					<Button label="Use for all agents" :disabled="!changed" :loading="applying" @click="applyModel" />
				</div>
			</SettingItem>

			<div class="space-y-5 border-t border-outline-gray-2 pt-6">
				<h2 class="text-base font-medium text-ink-gray-8">Schedule & Limits</h2>
				<div class="grid grid-cols-2 gap-4">
					<div>
						<label class="mb-1.5 block text-sm font-medium text-ink-gray-6">Quota Reset</label>
						<FormControl type="select" v-model="settings.doc.quota_reset_schedule" :options="scheduleOptions" />
						<p class="mt-1 text-xs text-ink-gray-5">
							How often the quota below resets. Disabled: it never resets on its own.
						</p>
					</div>
					<div>
						<label class="mb-1.5 block text-sm font-medium text-ink-gray-6">Request Quota</label>
						<div class="flex items-center gap-2">
							<FormControl type="number" v-model="settings.doc.daily_ai_quota" :min="0" class="w-24" />
							<span class="text-sm text-ink-gray-5">questions per window (0 = no cap)</span>
						</div>
					</div>
				</div>
			</div>

			<div class="border-t border-outline-gray-2 pt-6">
				<h2 class="mb-3 text-base font-medium text-ink-gray-8">Usage</h2>
				<div class="grid grid-cols-2 gap-3">
					<div class="rounded-lg border border-outline-gray-1 bg-surface-gray-1 p-3.5">
						<p class="text-xs font-medium uppercase tracking-wide text-ink-gray-6">Quota This Window</p>
						<p class="mt-1 text-lg font-semibold text-ink-gray-9">
							{{ status.quota_used || 0 }}<span class="text-sm font-normal text-ink-gray-5">
								/ {{ status.unlimited ? "∞" : settings.doc.daily_ai_quota || 100 }}</span>
						</p>
						<div class="mt-2 h-1.5 w-full rounded-full bg-surface-gray-3">
							<div
								:class="[quotaColor, 'h-1.5 rounded-full transition-all motion-reduce:transition-none']"
								:style="`width: ${status.unlimited ? 0 : quotaPercent}%`"
							></div>
						</div>
					</div>
					<div class="rounded-lg border border-outline-gray-1 bg-surface-gray-1 p-3.5">
						<p class="text-xs font-medium uppercase tracking-wide text-ink-gray-6">Last Answer</p>
						<p class="mt-1 text-sm font-medium text-ink-gray-9">{{ formatDate(status.last_answer) }}</p>
					</div>
				</div>
			</div>

			<p class="text-xs text-ink-gray-5">
				The AI Insights page and the forecasting models still use their own provider, set in the Desk under
				<a href="/app/nakhoda-intelligence-settings" target="_blank" class="underline">Nakhoda Intelligence Settings</a>.
			</p>

			<div
				v-if="settings.saveError.value"
				class="rounded-sm border border-outline-red-2 bg-surface-red-1 p-3 text-sm text-ink-red-6"
			>
				Could not save settings.
			</div>
			<div class="flex justify-end border-t border-outline-gray-2 pt-4">
				<Button
					label="Save"
					variant="solid"
					theme="gray"
					:disabled="!settings.isDirty.value"
					:loading="settings.saving.value"
					@click="settings.save()"
				/>
			</div>
		</template>
	</div>
</template>
