<script setup>
import { computed, nextTick, ref } from "vue";
import { Breadcrumbs, Button, ScrollArea } from "frappe-ui";
import AskComposer from "../components/AskComposer.vue";
import Turn from "../components/Turn.vue";
import ErrorTurn from "../components/ErrorTurn.vue";
import Inspector from "../components/Inspector.vue";
import { useAsk } from "../agent.js";
import { useAskStore } from "../stores/ask.js";

// Live conversation state - no demo data. `nakhoda.api.agent.ask` is called
// per question (`src/agent.js`, which polls `get_answer` while Flow runs it); the thread
// only ever holds what those endpoints actually returned.
//
// The thread lives in `stores/ask.js` under this route's own scope rather than
// in a local ref, so leaving the page does not discard the conversation.
const thread = useAskStore().thread("ask");
const turns = computed(() => thread.turns);
const { ask, pending } = useAsk();

// The scroll area owns the turns list; the composer sits below it as a real
// footer rather than a sticky overlay. ScrollArea exposes the actual scrolling
// element, which is what has to move.
const scrollArea = ref(null);

async function submit() {
	const text = thread.question.trim();
	if (!text || pending.value) return;
	thread.question = "";
	thread.turns.push(await ask(text));
	await nextTick();
	const el = scrollArea.value?.viewportElement;
	if (el) el.scrollTop = el.scrollHeight;
}

// Single reused inspector (`14-frontend-design.md` §2) - one <aside> whose
// section content swaps per turn rather than one instance per answer card.
// Keyed by turn so switching turns starts the panel's local edit state fresh.
const inspectingId = ref(null);
const inspected = computed(() => turns.value.find((t) => t.id === inspectingId.value));

function onRerun({ edits }) {
	// The inspector's "Edit & re-run" is UI-only: it recompiles nothing
	// against the real engine (`src/agent.js` marks every real operation row
	// `editable: false` for exactly this reason - editing here would silently
	// do nothing to the answer above it).
	console.info("nakhoda: pipeline re-run requested", edits);
}
</script>

<template>
	<header
		class="flex h-12 shrink-0 items-center justify-between border-b border-outline-gray-2 py-2.5 pl-5 pr-2"
	>
		<Breadcrumbs :items="[{ label: 'Ask', route: { name: 'Ask' } }]" />
	</header>

	<div class="flex min-h-0 flex-1">
		<div class="flex min-w-0 flex-1 flex-col">
			<ScrollArea ref="scrollArea" class="min-h-0 flex-1">
				<div class="mx-auto w-full max-w-3xl px-5 pt-7 pb-10">
					<!-- Empty state, not a blank screen: nothing has been asked yet. -->
					<div v-if="!turns.length" class="flex flex-col items-center py-20 text-center">
						<div class="flex size-10 items-center justify-center rounded-full bg-surface-gray-2">
							<span class="lucide-sparkles size-5 text-ink-gray-5" aria-hidden="true" />
						</div>
						<p class="text-lg-semibold mt-3 text-ink-gray-8">Ask a question</p>
						<p class="text-p-base mt-1 max-w-sm text-ink-gray-6">
							Every answer arrives with the operations it ran and what your permissions removed.
						</p>
					</div>

					<template v-for="t in turns" :key="t.id">
						<ErrorTurn v-if="t.error" :turn="t" />
						<Turn v-else :turn="t">
							<template #receipt-actions>
								<Button
									v-if="t.answer.inspector"
									variant="ghost"
									size="sm"
									icon-left="lucide-list-tree"
									:label="`Inspect ${t.answer.stepCount} steps`"
									@click="inspectingId = t.id"
								/>
							</template>
						</Turn>
					</template>
				</div>
			</ScrollArea>

			<div class="border-t border-outline-gray-2 bg-surface-base px-5 py-4">
				<div class="mx-auto w-full max-w-3xl">
					<AskComposer v-model="thread.question" :pending="pending" @submit="submit" />
				</div>
			</div>
		</div>

		<Inspector
			v-if="inspected?.answer?.inspector"
			:key="inspected.id"
			:open="true"
			title="Inspect answer"
			:pipeline="inspected.answer.inspector.pipeline"
			:sql="inspected.answer.inspector.sql"
			:sql-note="inspected.answer.inspector.sqlNote"
			:scope="inspected.answer.inspector.scope"
			@close="inspectingId = null"
			@rerun="onRerun"
		/>
	</div>
</template>
