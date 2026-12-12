<script setup>
import { Button, call, FormControl, toast } from "frappe-ui";
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import SettingItem from "./SettingItem.vue";
import { fmtInt, formatDateTime } from "../intelligence/utils/format";

/**
 * Which database the intelligence dashboards read. MariaDB is live. DuckDB reads a copy of the
 * data rebuilt nightly, faster but up to `max_age_hours` old; the dashboards fall back to
 * MariaDB whenever the copy is missing, too old, or built from older dashboard code.
 * Saved on its own (`nakhoda.api.warehouse`), not with the Limits fields above it.
 */
const engines = ["MariaDB", "DuckDB"].map((v) => ({ value: v, label: v }));

const status = ref(null);
const engine = ref("MariaDB");
const maxAge = ref(26);
const saving = ref(false);
const rebuilding = ref(false);
let timer = null;

const dirty = computed(
	() =>
		status.value &&
		(engine.value !== status.value.engine || Number(maxAge.value) !== status.value.max_age_hours),
);
const hoursValid = computed(() => Number.isInteger(Number(maxAge.value)) && Number(maxAge.value) >= 1);

const REASONS = {
	no_copy: "No copy has been built yet.",
	too_old: "The copy is older than the maximum age.",
	code_changed: "The dashboards changed since the copy was built.",
};

const summary = computed(() => {
	const s = status.value;
	if (!s) return "";
	const reading = `Dashboards are reading ${s.active}.`;
	if (s.engine === "MariaDB") return reading;
	const copy =
		s.synced_at && s.age_hours != null
			? `Copy built ${formatDateTime(s.synced_at)}, ${s.age_hours < 1 ? "under an hour" : `${fmtInt(s.age_hours)} hours`} ago.`
			: "";
	const why = s.reason ? ` ${REASONS[s.reason]} They read MariaDB until the next rebuild.` : "";
	return `${reading} ${copy}${why}${s.building ? " Rebuilding now." : ""}`.replace(/\s+/g, " ").trim();
});

function apply(next) {
	status.value = next;
	engine.value = next.engine;
	maxAge.value = next.max_age_hours;
	clearTimeout(timer);
	if (next.building) timer = setTimeout(refresh, 5000);
}

async function refresh() {
	try {
		apply(await call("nakhoda.api.warehouse.status"));
	} catch {
		// informational; the controls stay usable
	}
}

async function save() {
	saving.value = true;
	try {
		apply(
			await call("nakhoda.api.warehouse.save", {
				query_engine: engine.value,
				max_age_hours: Number(maxAge.value),
			}),
		);
		toast.success("Query engine saved.");
	} catch {
		toast.error("Could not save the query engine.");
	} finally {
		saving.value = false;
	}
}

async function rebuild() {
	rebuilding.value = true;
	try {
		apply(await call("nakhoda.api.warehouse.rebuild"));
		toast.success("Rebuild started.");
	} catch {
		toast.error("Could not start the rebuild.");
	} finally {
		rebuilding.value = false;
	}
}

onMounted(refresh);
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
	<div v-if="status" class="flex flex-col gap-6" data-testid="query-engine">
		<SettingItem
			label="Query engine"
			description="MariaDB reads live data. DuckDB reads a faster copy rebuilt every night, so figures can be older. MariaDB is always the fallback."
		>
			<FormControl type="select" class="w-28" :options="engines" v-model="engine" />
		</SettingItem>

		<SettingItem
			label="Maximum copy age (hours)"
			description="A DuckDB copy older than this is not used until the next rebuild."
		>
			<FormControl type="number" class="w-28" min="1" v-model="maxAge" />
		</SettingItem>

		<div class="flex items-center justify-between gap-4">
			<p class="text-p-sm text-ink-gray-6" data-testid="query-engine-status">{{ summary }}</p>
			<div class="flex shrink-0 gap-2">
				<Button
					label="Rebuild now"
					:disabled="status.engine !== 'DuckDB' || status.building || dirty"
					:loading="rebuilding"
					@click="rebuild"
				/>
				<Button
					label="Apply"
					variant="solid"
					theme="gray"
					:disabled="!dirty || !hoursValid"
					:loading="saving"
					@click="save"
				/>
			</div>
		</div>
	</div>
</template>
