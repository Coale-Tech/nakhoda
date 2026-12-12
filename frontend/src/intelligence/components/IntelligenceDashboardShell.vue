<!--
  The state machine every intelligence dashboard needs, in one place.

  Manufacturing, ESG and HR each carried their own copy: three byte-identical
  permission blocks, three structurally identical error blocks, and a first-load
  skeleton that was character-for-character the same in two of them.

  Consolidating on MarketingCRM's version rather than the majority one, because
  the majority was worse in three ways the user can see:

  - No icon on the permission state, so it read as body copy rather than a stop.
  - No next step. "You do not have permission" without naming the access to ask
    for leaves the reader with nothing to do; MarketingCRM named it.
  - The error icon used `text-ink-gray-5`, a neutral, for a failure. Semantic
    colour belongs on a failure, and greys it out of the reader's attention.

  Error outranks the skeleton here. `loading` is first-load only
  (`useIntelligenceDashboard.ts:110`) so the two are mutually exclusive in
  practice, but ordering the failure first means a future change to that
  definition cannot hide an error behind a spinner.

  The page header lives here too, so every dashboard has the same one: pass
  `title` (use `dashboardTitle(route)` from `helpers/dashboards` so the heading
  always equals the sidebar label), optionally `subtitle`, `updatedAt` and the
  IBCS descriptor (`unit` who, `measure` what in bold, `period` when), and put
  filters and buttons in the `actions` slot. It renders in every state, so a
  failed or restricted dashboard still says which dashboard it is. No `title`, no
  header: a page that still draws its own keeps working until it migrates.

  The content does not scroll inside this component. On the dashboards the
  document scrolls (App.vue), which is what lets a phone use browser chrome and
  momentum scrolling instead of a nested scroller. The bottom padding keeps the
  last row clear of the floating chat button. From 768px a 4rem right gutter keeps
  the button (fixed, right-2, 3rem wide) beside the content instead of over its
  right-hand column; on a phone there is no room for a gutter, so the button
  (2.5rem) floats over the bottom margin that the padding reserves.
-->
<template>
	<div class="flex min-h-0 flex-1 flex-col">
		<header
			v-if="title"
			class="flex flex-wrap items-start justify-between gap-x-4 gap-y-3 border-b border-outline-gray-1 bg-canvas px-4 py-4 md:px-8 md:py-5"
		>
			<!-- Basis is small and the block grows, so a long subtitle shortens
			     (truncate, full text in the title) instead of pushing the controls
			     onto a second row. On a phone it wraps: there is no row to protect. -->
			<div class="min-w-0 flex-1 basis-64">
				<h1 class="text-xl font-semibold leading-tight text-ink-gray-9">{{ title }}</h1>
				<p v-if="subtitle" class="mt-0.5 text-sm text-ink-gray-7 md:truncate" :title="subtitle">{{ subtitle }}</p>
				<p v-if="unit || measure || period" class="mt-0.5 flex flex-col text-sm text-ink-gray-7">
					<span v-if="unit">{{ unit }}</span>
					<span v-if="measure" class="font-semibold text-ink-gray-9">{{ measure }}</span>
					<span v-if="period" class="tnum">{{ period }}</span>
				</p>
			</div>
			<div v-if="updatedText || $slots.actions" class="flex min-w-0 max-w-full flex-wrap items-center gap-x-3 gap-y-2">
				<span v-if="updatedText" class="tnum text-sm text-ink-gray-7">Updated {{ updatedText }}</span>
				<slot name="actions" />
			</div>
		</header>

		<div v-if="isPermissionError" class="flex flex-1 items-center justify-center p-6">
			<div class="max-w-md rounded-lg border border-outline-gray-1 bg-surface-white p-8 text-center">
				<Lock class="mx-auto mb-3 h-8 w-8 text-ink-gray-5" aria-hidden="true" />
				<p class="font-medium text-ink-gray-8">Access restricted</p>
				<p class="mt-1 text-sm text-ink-gray-6">
					You do not have permission to view {{ subject }}.
				</p>
				<!-- Naming the permission is what turns this from a dead end into a
				     request the reader can actually make. -->
				<p v-if="permissionHint" class="mt-2 text-sm text-ink-gray-6">{{ permissionHint }}</p>
			</div>
		</div>

		<div v-else-if="error" class="flex flex-1 items-center justify-center p-6">
			<div role="alert" class="max-w-md rounded-lg border border-outline-gray-1 bg-surface-white p-8 text-center">
				<TriangleAlert class="mx-auto mb-3 h-8 w-8 text-neg" aria-hidden="true" />
				<p class="font-medium text-ink-gray-8">Could not load {{ subject }}</p>
				<p class="mt-1 text-sm text-ink-gray-6">{{ error }}</p>
				<Button variant="subtle" class="mt-4" :loading="refreshing" @click="$emit('retry')">
					Try again
				</Button>
			</div>
		</div>

		<div v-else-if="loading" class="flex-1 pb-16 md:pb-24 md:pr-16">
			<!-- Overridable: a dashboard whose first screen is not a KPI strip should
			     describe its own shape rather than flash the wrong one. -->
			<slot name="skeleton">
				<div class="grid grid-cols-2 gap-4 p-4 md:grid-cols-3 md:p-6 wide:grid-cols-6">
					<KpiCard v-for="n in kpiCount" :key="n" label="" value="" loading />
				</div>
				<div class="space-y-3 p-4 md:p-6">
					<SkeletonBlock class="h-8 w-48" />
					<SkeletonBlock class="h-64 w-full rounded-lg" />
				</div>
			</slot>
		</div>

		<!--
			A cold cache answers `{status: "warming"}` while a background job fits the
			models. Distinct from `loading` (first paint, a skeleton) and from the
			empty state (a successful response with no rows): the numbers are coming,
			so say so and offer a manual re-check rather than a spinner with no end or
			a dead "no data" page.
		-->
		<div v-else-if="warming && !hasData" class="flex flex-1 items-center justify-center p-6">
			<div role="status" class="max-w-md rounded-lg border border-outline-gray-1 bg-surface-white p-8 text-center">
				<Loader2 class="mx-auto mb-3 h-8 w-8 text-ink-gray-5 animate-spin motion-reduce:animate-none" aria-hidden="true" />
				<p class="font-medium text-ink-gray-8">Preparing {{ subject }}</p>
				<p class="mt-1 text-sm text-ink-gray-6">
					This dashboard is being computed in the background. It can take a few
					minutes the first time.
				</p>
				<Button variant="subtle" class="mt-4" :loading="refreshing" @click="$emit('retry')">
					Check again
				</Button>
			</div>
		</div>

		<!--
			A `{status: "not_implemented"}` payload is an honest backend admitting a
			capability isn't built yet (see TODOS.md — "Frontend has zero awareness
			of status: not_implemented"). Distinct from `error` (something broke) and
			the empty state below (a real query with no rows): retrying or changing
			filters cannot help either of those read as "try again" or "no data for
			this period", which both mislead here.
		-->
		<div v-else-if="notImplemented" class="flex flex-1 items-center justify-center p-6">
			<div class="max-w-md rounded-lg border border-outline-gray-1 bg-surface-white p-8 text-center">
				<Wrench class="mx-auto mb-3 h-8 w-8 text-ink-gray-5" aria-hidden="true" />
				<p class="font-medium text-ink-gray-8">Not yet available</p>
				<p class="mt-1 text-sm text-ink-gray-6">
					{{ notImplementedMessage || `${subject} is not yet available.` }}
				</p>
			</div>
		</div>

		<!--
			`hasData` requires a payload, not just the absence of an error, so this
			branch cannot render over empty refs during a retry.
		-->
		<div v-else-if="hasData" class="flex-1 pb-16 md:pb-24 md:pr-16">
			<!-- A new period still computing: the previous figures stay on screen
			     (see useIntelligenceDashboard) and this says so. -->
			<p
				v-if="warming"
				role="status"
				class="flex items-center gap-2 border-b border-outline-gray-1 bg-surface-gray-1 px-4 py-2 text-sm text-ink-gray-7 md:px-6"
			>
				<Loader2 class="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
				Updating: showing the previous figures until the new ones are ready.
			</p>
			<slot />
		</div>

		<div v-else class="flex flex-1 items-center justify-center p-6">
			<slot name="empty">
				<p class="text-sm text-ink-gray-6">No data available for this period.</p>
			</slot>
		</div>
	</div>
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'
import { Lock, TriangleAlert, Loader2, Wrench } from 'lucide-vue-next'
import { computed } from 'vue'
import { formatAsOf } from '../utils/format'
import KpiCard from './KpiCard.vue'
import SkeletonBlock from './SkeletonBlock.vue'

const props = withDefaults(
	defineProps<{
		/** Page heading. Use `dashboardTitle(route)` so it equals the sidebar label. */
		title?: string
		subtitle?: string
		/** ISO date or timestamp of the data shown; rendered as "Updated ...". */
		updatedAt?: string
		loading?: boolean
		refreshing?: boolean
		error?: string | null
		isPermissionError?: boolean
		hasData?: boolean
		/**
		 * A cold cache answers `{status: "warming"}` while a background job fits
		 * the models. Distinct from `loading` (first paint) and the empty state
		 * (a success with no rows), so it gets its own branch and copy.
		 */
		warming?: boolean
		/**
		 * True when the API returned `{status: "not_implemented"}` one level down
		 * — an honest stub, not a failure. Takes precedence over `hasData`: the
		 * composable also nulls `payload` for this case, so the two never race.
		 */
		notImplemented?: boolean
		/** The backend's explanation shown in place of the generic copy. */
		notImplementedMessage?: string | null
		/**
		 * Lower-case noun phrase completing "permission to view ..." and
		 * "Could not load ...", e.g. `manufacturing data`. One string rather than
		 * two messages, because the three copies this replaces had already drifted
		 * into different phrasings of the same sentence.
		 */
		subject: string
		/** e.g. "Ask an administrator for Work Order read access." */
		permissionHint?: string
		/** Skeleton KPI count. Match the real strip so the page does not resize. */
		kpiCount?: number
		/** Who: reporting unit or company, plus the filters in force. First line of the page descriptor. */
		unit?: string
		/** What: the measure and its unit, e.g. "Net sales in mKES". Second line, bold. */
		measure?: string
		/** When: period and scenarios, e.g. "2026-04..2026-11, AC and PY". Third line. */
		period?: string
	}>(),
	{
		title: '',
		subtitle: '',
		updatedAt: '',
		loading: false,
		refreshing: false,
		error: null,
		isPermissionError: false,
		hasData: false,
		warming: false,
		notImplemented: false,
		notImplementedMessage: null,
		permissionHint: '',
		kpiCount: 6,
		unit: '',
		measure: '',
		period: '',
	},
)

defineEmits<{ retry: [] }>()

const updatedText = computed(() => formatAsOf(props.updatedAt))
</script>
