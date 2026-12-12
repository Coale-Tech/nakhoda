<script setup>
import { computed } from "vue";
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from "frappe-ui/list";
import { fmtInt, formatCount } from "../intelligence/utils/format";

/**
 * The result table. Built on frappe-ui's list family in table mode (a
 * `ListHeader` is what flips it into `role="table"` semantics) rather than a
 * hand-rolled `<table>`: row height, dividers, hover surface and the grid
 * track geometry then come from the library, and the column tracks stay a
 * declared contract instead of browser table layout.
 *
 * `columns[].align === 'num'` right-aligns and tabular-numbers that column;
 * `muted` per cell dims a derived value (e.g. a share-of-total column that
 * is computed, not measured).
 *
 * Header cells override the family's default `text-ink-gray-5` (4.17:1 on
 * white - below AA) with `text-ink-gray-6` (7.36:1). Setting it on the cell
 * rather than the header root makes the override deterministic: the child
 * simply doesn't inherit, so it does not depend on which utility Tailwind
 * emits last.
 */
const props = defineProps({
	columns: { type: Array, required: true }, // [{ label, align? }]
	rows: { type: Array, required: true }, // [{ cells: [{ text, muted? }] }]
	// Rows the result had, when the caller rendered only a slice of them
	// (`agent.js:PREVIEW_ROWS`). Omitted means `rows` is the whole result.
	total: { type: Number, default: undefined },
});

// Stated rather than silent: a table that shows 100 of 3,730 rows without
// saying so is a wrong answer, not a shortened one.
const hiddenCount = computed(() => (props.total ?? props.rows.length) - props.rows.length);

// Equal, shrinkable tracks: column count is whatever the query returned, so
// there is no per-column width to declare honestly.
const tracks = computed(() => props.columns.map(() => "minmax(0,1fr)"));

const PLAIN_NUMBER = /^-?\d+(\.\d+)?$/;
// Years and identifiers are digits but not quantities: "2,026" is wrong.
const NOT_A_QUANTITY = /\b(year|id)\b/i;

// The cell text arrives as the raw `String(value)` (`agent.js`); a numeric
// column is grouped (`1,234,567`) with at most two decimals, like every
// dashboard figure, instead of a bare digit run.
function cellText(cell, column) {
	if (column.align !== "num" || !PLAIN_NUMBER.test(cell.text) || NOT_A_QUANTITY.test(column.label)) {
		return cell.text;
	}
	const decimals = Math.min((cell.text.split(".")[1] ?? "").length, 2);
	return formatCount(Number(cell.text), { decimals });
}
</script>

<template>
	<div class="table-wrap overflow-hidden rounded border border-outline-gray-2">
		<List class="list-row-px-3 w-full" :columns="tracks" :row-height="36">
			<ListHeader>
				<ListHeaderCell
					v-for="(c, i) in columns"
					:key="i"
					:class="c.align === 'num' ? 'justify-end text-ink-gray-6' : 'text-ink-gray-6'"
				>
					{{ c.label }}
				</ListHeaderCell>
			</ListHeader>
			<ListRows :items="rows" :row-key="(_, index) => index">
				<template #default="{ item, value }">
					<ListRow :value="value">
						<ListCell
							v-for="(cell, ci) in item.cells"
							:key="ci"
							:class="[
								columns[ci].align === 'num' ? 'justify-end tabular-nums' : '',
								cell.muted ? 'text-ink-gray-6' : 'text-ink-gray-8',
							]"
						>
							<span class="truncate text-xs">{{ cellText(cell, columns[ci]) }}</span>
						</ListCell>
					</ListRow>
				</template>
			</ListRows>
		</List>
		<p
			v-if="hiddenCount > 0"
			class="border-t border-outline-gray-2 bg-surface-gray-1 px-3 py-1.5 text-xs text-ink-gray-6"
		>
			Showing the first {{ fmtInt(rows.length) }} of {{ fmtInt(total) }} rows.
		</p>
	</div>
</template>
