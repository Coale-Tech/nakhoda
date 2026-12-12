<!--
  A horizontally scrolling wrapper that fades whichever edge has more content, so
  a table wider than its card says so instead of clipping its last column.

  The fade is a `mask-image` on the scroller itself: the content dissolves into
  the card behind it. That replaced two overlay divs painted with a dark
  gradient, which sat over the cells as a grey smear and needed an opaque layer
  of their own to read at all.

  Focusable so a keyboard user can scroll it. The mask clips anything outside the
  box, so the focus ring is drawn inside it (see the style block).

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
	<div
		ref="scroller"
		class="scroll-x overflow-x-auto"
		:style="{ maskImage: fade }"
		tabindex="0"
		role="region"
		:aria-label="label"
		@scroll.passive="update"
	>
		<slot />
	</div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'

defineProps<{ label: string }>()

const scroller = ref<HTMLElement>()
const more = reactive({ left: false, right: false })
let observer: ResizeObserver | undefined

// Opaque in the middle, transparent at an edge only where more content waits.
const fade = computed(() =>
	more.left || more.right
		? `linear-gradient(to right, ${more.left ? 'transparent' : '#000'}, #000 1.5rem, #000 calc(100% - 1.5rem), ${more.right ? 'transparent' : '#000'})` // taste-skill-ignore: mask fading the scroller edge, not a fill
		: undefined,
)

function update() {
	const el = scroller.value
	if (!el) return
	more.left = el.scrollLeft > 1
	more.right = el.scrollLeft + el.clientWidth < el.scrollWidth - 1
}

onMounted(() => {
	update()
	observer = new ResizeObserver(update)
	if (scroller.value) {
		observer.observe(scroller.value)
		// The table is the first child; its width is what makes the scroller overflow.
		if (scroller.value.firstElementChild) observer.observe(scroller.value.firstElementChild)
	}
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<style scoped>
.scroll-x:focus-visible {
	outline-offset: -2px;
}
</style>
