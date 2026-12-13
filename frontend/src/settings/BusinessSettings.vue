<script setup>
import { Button, FormControl, LoadingIndicator, toast } from "frappe-ui";
import { onMounted } from "vue";
import { BENCHMARKS, KEYWORDS, useBusinessSettings } from "../composables/useBusinessSettings.js";

/**
 * Executive report recipients, finance parameters and cost benchmarks: the fields of
 * `Nakhoda Intelligence Settings` the dashboards and the emailed report read. One Save for the
 * whole tab, because the server checks them together (an ideal figure against its risky one, a
 * cost center against both lists) and stores all or nothing. Edits survive switching tabs; only
 * Save or Discard ends them.
 */
const settings = useBusinessSettings();
const { form } = settings;

// Opening the tab must not overwrite edits made before the dialog was closed.
onMounted(() => {
	if (!settings.isDirty.value) settings.load();
});

async function save() {
	if (await settings.save()) toast.success("Settings saved.");
}

const panel = "min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6";
const label = "mb-1.5 block text-sm font-medium text-ink-gray-6";
const hint = "mt-1 text-xs text-ink-gray-5";
</script>

<template>
	<div class="flex h-full flex-col gap-4 overflow-y-auto p-8" data-testid="business-settings">
		<div v-if="settings.loading.value && !settings.isDirty.value" class="flex flex-1 items-center justify-center">
			<LoadingIndicator class="size-6" />
		</div>
		<div
			v-else-if="settings.loadError.value"
			class="max-w-2xl rounded-sm border border-outline-red-2 bg-surface-red-1 p-4 text-sm text-ink-red-6"
		>
			Could not load these settings.
		</div>

		<template v-else>
			<div>
				<h1 class="text-xl font-semibold text-ink-gray-9">Finance and reports</h1>
				<p class="mt-1 text-sm text-ink-gray-6">
					Who receives the executive report, and the figures finance dashboards grade your business against.
				</p>
			</div>

			<section :class="panel" data-section="executive-reports">
				<h2 class="text-base font-medium text-ink-gray-8">Executive reports</h2>
				<div class="mt-3">
					<label :class="label" for="bs-recipients">Recipients</label>
					<FormControl
						id="bs-recipients"
						type="textarea"
						:rows="3"
						v-model="form.executive_report_recipients"
						placeholder="name@example.com"
					/>
					<p :class="hint">One address per line, or separated by commas. Nothing is emailed while this is empty.</p>
				</div>
			</section>

			<section :class="panel" data-section="finance-parameters">
				<h2 class="text-base font-medium text-ink-gray-8">Finance parameters</h2>
				<div class="mt-3 grid grid-cols-2 gap-4">
					<div>
						<label :class="label" for="bs-tax">Corporate tax rate (%)</label>
						<FormControl id="bs-tax" type="number" min="0" max="100" v-model="form.corporate_tax_rate" />
						<p :class="hint">Used for return on capital employed.</p>
					</div>
					<div>
						<label :class="label" for="bs-roce">ROCE target (%)</label>
						<FormControl id="bs-roce" type="number" min="0" max="100" v-model="form.roce_target" />
						<p :class="hint">The figure ROCE is graded against.</p>
					</div>
					<div>
						<label :class="label" for="bs-fixed">Fixed cost centers</label>
						<FormControl id="bs-fixed" type="textarea" :rows="4" v-model="form.fixed_cost_centers" />
						<p :class="hint">One cost center per line, exactly as named. Break-even needs at least one list.</p>
					</div>
					<div>
						<label :class="label" for="bs-variable">Variable cost centers</label>
						<FormControl id="bs-variable" type="textarea" :rows="4" v-model="form.variable_cost_centers" />
						<p :class="hint">A cost center cannot be on both lists.</p>
					</div>
				</div>
			</section>

			<section :class="panel" data-section="cost-benchmarks">
				<h2 class="text-base font-medium text-ink-gray-8">Cost benchmarks</h2>
				<p class="mt-1 text-sm text-ink-gray-6">
					Where a ratio counts as good or risky. Profit ratios are graded the higher the better, cost ratios the lower
					the better.
				</p>
				<div class="mt-3 grid grid-cols-[minmax(0,1fr)_7rem_7rem] items-center gap-x-4 gap-y-3">
					<span></span>
					<span class="text-sm font-medium text-ink-gray-6">Ideal</span>
					<span class="text-sm font-medium text-ink-gray-6">Risky</span>
					<template v-for="b in BENCHMARKS" :key="b.key">
						<div class="min-w-0">
							<span class="text-sm text-ink-gray-9">{{ b.label }}</span>
							<span class="block text-xs text-ink-gray-5">
								{{ b.higher ? "Ideal at least, risky below" : "Ideal at most, risky above" }}
							</span>
						</div>
						<FormControl
							type="number"
							min="0"
							:max="b.unit === '%' ? 100 : undefined"
							step="any"
							:aria-label="`${b.label}, ideal`"
							v-model="form[`${b.key}_ideal`]"
						/>
						<FormControl
							type="number"
							min="0"
							:max="b.unit === '%' ? 100 : undefined"
							step="any"
							:aria-label="`${b.label}, risky`"
							v-model="form[`${b.key}_risky`]"
						/>
					</template>
				</div>

				<h3 class="mt-6 text-sm font-medium text-ink-gray-8">Account keywords</h3>
				<p class="mt-1 text-sm text-ink-gray-6">
					An expense account whose name contains one of these words counts toward that cost. One word per line,
					case does not matter. Leave a list empty to use the built-in words.
				</p>
				<div class="mt-3 grid grid-cols-2 gap-4">
					<div v-for="k in KEYWORDS" :key="k.key">
						<label :class="label" :for="`bs-${k.key}`">{{ k.label }}</label>
						<FormControl :id="`bs-${k.key}`" type="textarea" :rows="3" v-model="form[k.key]" />
					</div>
				</div>
			</section>

			<div
				v-if="settings.problems.value.length"
				class="rounded-sm border border-outline-red-2 bg-surface-red-1 p-3 text-sm text-ink-red-6"
				role="alert"
				data-testid="business-settings-problems"
			>
				<p class="font-medium">Nothing was saved.</p>
				<ul class="mt-1 list-disc pl-5">
					<li v-for="p in settings.problems.value" :key="p">{{ p }}</li>
				</ul>
			</div>

			<div class="flex items-center justify-end gap-2 border-t border-outline-gray-2 pt-4">
				<span v-if="settings.isDirty.value" class="mr-auto text-xs text-ink-gray-5">Unsaved changes</span>
				<Button label="Discard" :disabled="!settings.isDirty.value" @click="settings.discard()" />
				<Button
					label="Save"
					variant="solid"
					theme="gray"
					:disabled="!settings.isDirty.value"
					:loading="settings.saving.value"
					@click="save"
				/>
			</div>
		</template>
	</div>
</template>
