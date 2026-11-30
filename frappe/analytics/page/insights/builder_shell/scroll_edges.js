// What lies past each side of a box that scrolls, for a shade at that edge: a table wider than its
// box says it scrolls (ResultList, the Table chart), and one taller than it, below (a list card).
import { onBeforeUnmount, onMounted, ref } from "vue";

export function use_scroll_edges(box) {
	const left = ref(false);
	const right = ref(false);
	const bottom = ref(false);
	function update() {
		const el = box.value;
		if (!el) return;
		const start = Math.abs(el.scrollLeft);
		left.value = start > 1;
		right.value = start + el.clientWidth < el.scrollWidth - 1;
		bottom.value = el.scrollTop + el.clientHeight < el.scrollHeight - 1;
	}
	let resized = null;
	onMounted(() => {
		update();
		resized = new ResizeObserver(update);
		resized.observe(box.value);
		// a box's content grows without the box resizing: a page of rows arrives
		if (box.value.firstElementChild) resized.observe(box.value.firstElementChild);
	});
	onBeforeUnmount(() => resized?.disconnect());
	return { left, right, bottom, update };
}
