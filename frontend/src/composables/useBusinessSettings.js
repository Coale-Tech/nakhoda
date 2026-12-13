import { call } from "frappe-ui";
import { computed, reactive, ref } from "vue";

/**
 * The business half of `Nakhoda Intelligence Settings` (`nakhoda.api.business_settings`): report
 * recipients, the finance parameters and the cost benchmarks, for the Finance and reports tab.
 *
 * Module-level singleton like `useSettings`: the tab is unmounted when another tab is picked, and
 * unsaved edits must be there when it comes back. Numbers are held as what the person typed, a
 * blank stays blank and is sent as `null`, so the server says "needs a number" instead of storing
 * an invented 0.
 */

/** One row per benchmark: `higher` means a bigger value is better (ideal is "at least"). */
export const BENCHMARKS = [
	{ key: "gp_salary", label: "Gross profit / salary", unit: "x", higher: true },
	{ key: "np_salary", label: "Net profit / salary", unit: "x", higher: true },
	{ key: "fixed_cost_np", label: "Fixed cost / net profit", unit: "x", higher: false },
	{ key: "fixed_cost_gp", label: "Fixed cost / gross profit", unit: "x", higher: false },
	{ key: "marketing_pct", label: "Marketing cost, % of revenue", unit: "%", higher: false },
	{ key: "training_pct", label: "Training and development, % of revenue", unit: "%", higher: false },
	{ key: "incentive_pct", label: "Incentives and appraisals, % of revenue", unit: "%", higher: false },
	{ key: "rent_pct", label: "Rent, % of revenue", unit: "%", higher: false },
	{ key: "electricity_pct", label: "Electricity, % of revenue", unit: "%", higher: false },
];

export const KEYWORDS = [
	{ key: "salary_cost_keywords", label: "Salary and payroll accounts" },
	{ key: "marketing_cost_keywords", label: "Marketing accounts" },
	{ key: "training_cost_keywords", label: "Training and development accounts" },
	{ key: "incentive_cost_keywords", label: "Incentive and appraisal accounts" },
	{ key: "rent_cost_keywords", label: "Rent accounts" },
	{ key: "electricity_cost_keywords", label: "Electricity and utilities accounts" },
];

const NUMBERS = [
	"corporate_tax_rate",
	"roce_target",
	...BENCHMARKS.flatMap((b) => [`${b.key}_ideal`, `${b.key}_risky`]),
];
const TEXTS = ["executive_report_recipients", "fixed_cost_centers", "variable_cost_centers", ...KEYWORDS.map((k) => k.key)];
const FIELDS = [...NUMBERS, ...TEXTS];

/** The form's text for a stored value: blank for nothing, never "0" for a missing number. */
const shown = (value) => (value === null || value === undefined ? "" : String(value));

function makeBusinessSettings() {
	const form = reactive(Object.fromEntries(FIELDS.map((f) => [f, ""])));
	const saved = ref(null);
	const loading = ref(false);
	const loadError = ref(false);
	const saving = ref(false);
	/** What the server said was wrong with the last save, one entry per problem. */
	const problems = ref([]);

	function apply(data) {
		for (const f of FIELDS) form[f] = shown(data[f]);
		saved.value = { ...form };
	}

	async function load() {
		loading.value = true;
		loadError.value = false;
		try {
			apply(await call("nakhoda.api.business_settings.get_settings"));
		} catch {
			loadError.value = true;
		} finally {
			loading.value = false;
		}
	}

	const isDirty = computed(() => {
		const current = { ...form };
		return !!saved.value && FIELDS.some((f) => current[f] !== saved.value[f]);
	});

	async function save() {
		saving.value = true;
		problems.value = [];
		const values = Object.fromEntries(
			FIELDS.map((f) => [f, NUMBERS.includes(f) ? (String(form[f]).trim() === "" ? null : Number(form[f])) : form[f]]),
		);
		try {
			apply(await call("nakhoda.api.business_settings.save_settings", { values }));
			return true;
		} catch (e) {
			// the form keeps what was typed; only the server's reasons are shown
			// the server lists each problem, then ends with a one-line summary the heading already says
			const messages = e?.messages ?? [];
			problems.value = messages.length > 1 ? messages.slice(0, -1) : messages.length ? messages : ["Could not save these settings."];
			return false;
		} finally {
			saving.value = false;
		}
	}

	/** Put back what the server last returned. */
	function discard() {
		if (saved.value) Object.assign(form, saved.value);
		problems.value = [];
	}

	return { form, loading, loadError, saving, problems, isDirty, load, save, discard };
}

let instance = null;

export function useBusinessSettings() {
	if (!instance) instance = makeBusinessSettings();
	return instance;
}
