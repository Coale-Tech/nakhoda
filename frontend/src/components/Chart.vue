<script setup>
import { computed } from "vue";
import { fmtInt, formatCount } from "../intelligence/utils/format";

/**
 * The bar chart `14-frontend-design.md` §4 measured two real defects in:
 *
 * - `display:flex` bars resolved `height:N%` against the column *including*
 *   the value label, so the tallest bar was shrunk to fit label + gap and
 *   the whole series silently rescaled (11.4% error). Fixed by `.bar-col`
 *   being `grid-rows-[auto_1fr]` - the label takes the `auto` row, the bar
 *   owns the `1fr` plot track (`row-start-2`), and `height:N%` resolves
 *   against that track alone.
 * - `flex:1` axis labels against fixed-width compact bars put the last
 *   label 99px from the bar it named. Fixed by the axis using the exact
 *   same track geometry as the bars - `flex-1` here, `flex-none w-11`
 *   there.
 *
 * `height` is computed here from `series[].value`, not hand-authored per
 * bar, so `chart-geometry.spec.js` is asserting this component's own
 * arithmetic against its own rendered DOM.
 *
 * The class names (`chart`, `bars`, `bar-col`, `bar`, `axis`) carry no
 * styling now that geometry is expressed in utilities; they are kept as the
 * structural hooks that spec addresses.
 *
 * Scale: one value scale that always includes zero. It spans the data
 * (`min(0, ...)` to `max(0, ...)`), not a floor of 1, so a chart of ratios
 * below 1 fills its plot, and a negative value draws below the baseline
 * instead of vanishing.
 *
 * Scenario (IBCS UN 3.2): `scenario` is `AC` actual (solid dark), `PY` prior
 * year (solid light), `PL` plan (empty frame) or `FC` forecast (frame with a
 * diagonal hatch). The older `muted` flag means PY and `forecast` means FC. A
 * one-line key names the scenarios whenever the series holds more than one.
 *
 * `horizontal` draws category names left and values right, the right shape
 * when the categories are names (customer, item) rather than time. It is
 * opt-in: the columns layout is what `chart-geometry.spec.js` measures.
 */
const props = defineProps({
	series: { type: Array, required: true }, // [{ label?, value, scenario?, muted?, forecast? }]
	showValues: { type: Boolean, default: true },
	showAxis: { type: Boolean, default: true },
	compact: { type: Boolean, default: false },
	horizontal: { type: Boolean, default: false },
	height: { type: Number, default: 132 },
});

const SCENARIO_NAMES = { AC: "Actual", PY: "Prior year", PL: "Plan", FC: "Forecast" };
const HATCH = "repeating-linear-gradient(135deg, var(--ink-gray-9) 0 1px, transparent 1px 4px)";

const values = computed(() => props.series.map((s) => s.value));
const lo = computed(() => Math.min(0, ...values.value));
const span = computed(() => Math.max(0, ...values.value) - lo.value || 1);

function scenarioOf(s) {
	return s.scenario ?? (s.forecast ? "FC" : s.muted ? "PY" : "AC");
}

const scenarios = computed(() => [...new Set(props.series.map(scenarioOf))]);

/** First, last, the extremes, or every bar when there are few enough to read (SI 5.3). */
function labelled(i) {
	if (!props.showValues) return false;
	const v = values.value;
	return v.length <= 7 || i === 0 || i === v.length - 1 || v[i] === Math.max(...v) || v[i] === Math.min(...v);
}

function fmt(value) {
	return Number.isInteger(value) ? fmtInt(value) : formatCount(value, { decimals: 1 });
}

function fillClass(s) {
	const sc = scenarioOf(s);
	if (sc === "PL" || sc === "FC") return "border border-ink-gray-8";
	return sc === "PY" ? "bg-surface-gray-4" : "bg-surface-gray-7";
}

function hatch(s) {
	return scenarioOf(s) === "FC" ? { backgroundImage: HATCH } : {};
}

/** Column geometry: height from the baseline, lifted by the depth of the negative side. */
function columnStyle(s) {
	const v = s.value;
	const style = { height: `${(Math.abs(v) / span.value) * 100}%`, ...hatch(s) };
	if (lo.value < 0) {
		style.position = "relative";
		style.bottom = `${((Math.min(v, 0) - lo.value) / span.value) * 100}%`;
	}
	return style;
}

/** Row geometry: left edge and width on the same zero-inclusive scale. */
function rowStyle(s) {
	const v = s.value;
	return {
		left: `${((Math.min(v, 0) - lo.value) / span.value) * 100}%`,
		width: `${(Math.abs(v) / span.value) * 100}%`,
		...hatch(s),
	};
}

const zeroAt = computed(() => (lo.value < 0 ? (-lo.value / span.value) * 100 : null));
</script>

<template>
	<div class="chart mt-4 mb-1">
		<template v-if="horizontal">
			<div
				v-for="(s, i) in series"
				:key="i"
				class="bar-col mb-1.5 grid grid-cols-[minmax(0,9rem)_minmax(0,1fr)_auto] items-center gap-2"
			>
				<span class="truncate text-xs text-ink-gray-7" :title="s.label">{{ s.label }}</span>
				<div class="relative h-4">
					<div
						class="bar absolute inset-y-0"
						:class="fillClass(s)"
						:style="rowStyle(s)"
						:data-value="s.value"
					/>
					<div v-if="zeroAt !== null" class="absolute inset-y-0 w-px bg-ink-gray-9" :style="{ left: `${zeroAt}%` }" />
				</div>
				<span class="min-w-8 text-right text-xs tabular-nums text-ink-gray-6">{{ labelled(i) ? fmt(s.value) : "" }}</span>
			</div>
		</template>
		<template v-else>
			<div
				class="bars flex items-end"
				:class="compact ? 'justify-start gap-3' : 'gap-2.5'"
				:style="{ height: `${height}px` }"
			>
				<div
					v-for="(s, i) in series"
					:key="i"
					class="bar-col grid h-full grid-rows-[auto_1fr] items-end justify-items-center"
					:class="compact ? 'w-11 min-w-0 flex-none' : 'flex-1'"
				>
					<span v-if="showValues" class="mb-1.5 text-xs tabular-nums text-ink-gray-6">{{ labelled(i) ? fmt(s.value) : "\u00a0" }}</span>
					<div
						class="bar row-start-2 w-full max-w-11"
						:class="[fillClass(s), s.value < 0 ? 'rounded-b-sm' : 'rounded-t-sm']"
						:style="columnStyle(s)"
						:data-value="s.value"
					/>
				</div>
			</div>
			<div
				v-if="showAxis"
				class="axis mt-2 flex border-t border-outline-gray-2 pt-2"
				:class="compact ? 'justify-start gap-3' : 'gap-2.5'"
			>
				<div
					v-for="(s, i) in series"
					:key="i"
					class="min-w-0 text-center text-2xs text-ink-gray-6"
					:class="compact ? 'w-11 flex-none' : 'flex-1'"
				>
					{{ s.label }}
				</div>
			</div>
		</template>
		<ul v-if="scenarios.length > 1" class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-2xs text-ink-gray-6">
			<li v-for="sc in scenarios" :key="sc" class="flex items-center gap-1.5">
				<span
					class="inline-block h-2.5 w-4"
					:class="fillClass({ scenario: sc })"
					:style="hatch({ scenario: sc })"
					aria-hidden="true"
				/>
				{{ sc }} {{ SCENARIO_NAMES[sc].toLowerCase() }}
			</li>
		</ul>
	</div>
</template>
