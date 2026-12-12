<script setup>
import { computed } from "vue";
import { fmtInt, formatCount } from "../intelligence/utils/format";

/**
 * The headline number + delta + caption. `delta` is signed text like
 * `"-13.7%"`. The sign stays on the text (`+5.2%`, `-13.7%`; a bare `5.2%` is
 * read as a rise) and the colour answers a different question - was the move
 * desirable? - so a fall in cost reads green, not as a warning. `higherIsBetter`
 * says which direction is desirable; a zero or unreadable delta is neutral grey.
 *
 * Desirable / undesirable use the status inks `text-pos` / `text-neg` (>= 4.5:1
 * on the card in both themes), the same pair `deltaInk` gives every other
 * variance on the app. The arrow repeats the direction without colour.
 */
const props = defineProps({
	value: { type: String, required: true },
	delta: { type: String, default: "" },
	caption: { type: String, default: "" },
	higherIsBetter: { type: Boolean, default: true },
});

// A bare number ("1234567") is grouped like every other figure; text such as "KES 1.2M", "12%" or a
// zero-padded code is shown as sent.
const shown = computed(() => {
	const v = props.value.trim();
	if (!/^-?(0|[1-9]\d*)(\.\d+)?$/.test(v)) return props.value;
	const n = Number(v);
	return Number.isInteger(n) ? fmtInt(n) : formatCount(n, { decimals: 2 });
});

const text = computed(() => {
	const d = props.delta.trim();
	return /^\d/.test(d) && parseFloat(d) !== 0 ? `+${d}` : d;
});
// 1 up, -1 down, 0 flat or not a number.
const direction = computed(() => {
	const n = parseFloat(text.value.replace("\u2212", "-"));
	return Number.isFinite(n) ? Math.sign(n) : 0;
});
const ink = computed(() => {
	if (direction.value === 0) return "text-ink-gray-6";
	return (direction.value > 0) === props.higherIsBetter ? "text-pos" : "text-neg";
});
</script>

<template>
	<div class="metric">
		<div class="flex items-baseline gap-2.5">
			<div class="text-7xl-semibold tabular-nums text-ink-gray-9">{{ shown }}</div>
			<div v-if="delta" class="text-sm-medium inline-flex items-center gap-1" :class="ink">
				<span
					v-if="direction !== 0"
					:class="direction < 0 ? 'lucide-trending-down' : 'lucide-trending-up'"
					class="size-3.5"
					aria-hidden="true"
				/>
				{{ text }}
			</div>
		</div>
		<div v-if="caption" class="text-p-xs mt-1.5 text-ink-gray-6">{{ caption }}</div>
	</div>
</template>
