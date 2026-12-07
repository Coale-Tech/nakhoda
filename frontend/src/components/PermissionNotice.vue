<script setup>
/**
 * "Results are narrowed by your permissions." - `14-frontend-design.md` §3, the
 * answer to issue #919. Every other BI tool silently truncates to what your
 * permissions allow and shows a number that looks complete; this states the
 * gap instead. Only rendered when the engine reports the result was narrowed
 * (`notice: {narrowed: true}`) - the caller must not mount it otherwise.
 *
 * No count and no reason: Insights applies the permission filter itself, so the
 * engine can say *that* rows were removed but not how many or why. Printing a
 * number here would be invented.
 *
 * `ink-blue-9` on `surface-blue-1` measures 6.25:1 light / 10.02 dark; the
 * `blue-link` token the eye reaches for first is 3.36 and would fail the
 * contrast gate at this text size.
 */
</script>

<template>
	<div
		class="perm-note flex items-center gap-2 border-t border-outline-blue-1 bg-surface-blue-1 px-4 py-2 text-xs text-ink-blue-9"
	>
		<span class="lucide-lock size-3.5 flex-none" aria-hidden="true" />
		<span>Results are narrowed by your permissions.</span>
	</div>
</template>
