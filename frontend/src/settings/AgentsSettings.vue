<script setup>
import { Badge, Button, FormControl, LoadingIndicator, toast } from "frappe-ui";
import { computed, onMounted, reactive } from "vue";
import Toggle from "../components/Toggle.vue";
import { useAgents } from "../composables/useAgents.js";

/**
 * One chat agent per intelligence dashboard. Each carries the playbooks (skills) shipped for its
 * dashboard and any guidance written here. Skills are code, so they are listed, not edited; the
 * model and the on/off switch are Flow's, and guidance is the one thing an administrator teaches.
 */
const agents = useAgents();
const drafts = reactive({});
const saving = reactive({});

onMounted(async () => {
	await agents.load();
	for (const a of agents.data.value.agents) drafts[a.dashboard_type] = a.guidance;
});

const rows = computed(() => agents.data.value.agents);
const modelOptions = computed(() => agents.data.value.models.map((m) => ({ value: m.name, label: m.title })));

async function change(agent, changes, done) {
	saving[agent.dashboard_type] = true;
	try {
		await agents.update(agent.dashboard_type, changes);
		toast.success(done);
	} catch {
		toast.error("Could not update this agent.");
	} finally {
		saving[agent.dashboard_type] = false;
	}
}
</script>

<template>
	<div class="flex h-full flex-col gap-4 overflow-y-auto p-8">
		<div v-if="agents.loading.value && !rows.length" class="flex flex-1 items-center justify-center">
			<LoadingIndicator class="size-6" />
		</div>
		<div
			v-else-if="agents.error.value"
			class="max-w-2xl rounded-sm border border-outline-red-2 bg-surface-red-1 p-4 text-sm text-ink-red-6"
		>
			Could not load agents.
		</div>
		<template v-else>
			<div>
				<h1 class="text-xl font-semibold text-ink-gray-9">Agents</h1>
				<p class="mt-1 text-sm text-ink-gray-6">
					Each intelligence dashboard has its own agent. Open one from the sidebar Chat button. They answer from
					your data as the person asking, and advise using their skills and your guidance.
				</p>
			</div>

			<div
				v-for="agent in rows"
				:key="agent.dashboard_type"
				class="rounded-lg border border-outline-gray-2 p-4"
				:data-agent="agent.dashboard_type"
			>
				<div class="flex items-center justify-between gap-4">
					<div class="min-w-0">
						<div class="flex items-center gap-2">
							<span class="text-base font-medium text-ink-gray-9">{{ agent.title }}</span>
							<Badge v-if="!agent.synced" variant="subtle" theme="orange">Not set up</Badge>
							<Badge v-else-if="!agent.enabled" variant="subtle" theme="gray">Off</Badge>
						</div>
						<p class="text-xs text-ink-gray-5">
							{{ agent.skills.length }} skill{{ agent.skills.length === 1 ? "" : "s" }}
						</p>
					</div>
					<Toggle
						v-if="agent.synced"
						:model-value="agent.enabled"
						@update:model-value="change(agent, { enabled: $event ? 1 : 0 }, $event ? 'Agent on.' : 'Agent off.')"
					/>
				</div>

				<template v-if="agent.synced">
					<div class="mt-3 grid grid-cols-2 items-start gap-4">
						<div>
							<label class="mb-1.5 block text-sm font-medium text-ink-gray-6">Model</label>
							<FormControl
								type="select"
								:model-value="agent.model"
								:options="modelOptions"
								@update:model-value="change(agent, { model: $event }, 'Model changed.')"
							/>
						</div>
						<div v-if="agent.skills.length">
							<label class="mb-1.5 block text-sm font-medium text-ink-gray-6">Skills</label>
							<div class="flex flex-wrap gap-1.5">
								<Badge
									v-for="s in agent.skills"
									:key="s.name"
									variant="subtle"
									:title="s.description"
								>
									{{ s.name.split("/").pop() }}
								</Badge>
							</div>
						</div>
					</div>

					<div class="mt-3">
						<label class="mb-1.5 block text-sm font-medium text-ink-gray-6">Guidance</label>
						<FormControl
							type="textarea"
							:rows="3"
							v-model="drafts[agent.dashboard_type]"
							placeholder="House rules, terms, targets, what this agent should recommend."
						/>
						<div class="mt-2 flex justify-end">
							<Button
								label="Save guidance"
								:disabled="drafts[agent.dashboard_type] === agent.guidance"
								:loading="saving[agent.dashboard_type]"
								@click="change(agent, { guidance: drafts[agent.dashboard_type] }, 'Guidance saved.')"
							/>
						</div>
					</div>
				</template>
			</div>
		</template>
	</div>
</template>
