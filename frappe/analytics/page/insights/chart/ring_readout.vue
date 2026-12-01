<script setup>
// What a ring says in its hole: frappe-ui's own readout (DonutChart's `center` slot, the same
// classes), with the figure whole while it fits the hole and in the one short form only where it
// does not, measured (critic 7 #14): a ring 330px across has room for "₹ 29,22,19,214.60".
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { Tooltip } from "frappe-ui";

const props = defineProps({
	label: { type: String, default: "" },
	value: { type: Number, default: null },
	percent: { type: Number, default: undefined },
	// (value) => the whole figure; (value) => the short one
	whole: { type: Function, required: true },
	short: { type: Function, required: true },
});
// a hovered slice's share as frappe-ui writes it (charts/format.ts formatPercent, which its index
// does not export)
const share = computed(() => {
	const p = props.percent;
	if (!p) return "0%";
	return p < 1 ? "<1%" : `${Math.round(p)}%`;
});

const box = ref(null);
const fits = ref(true);
const whole_text = computed(() => (props.value == null ? "" : props.whole(props.value)));
const text = computed(() =>
	fits.value || props.value == null ? whole_text.value : props.short(props.value)
);
async function measure() {
	fits.value = true;
	await nextTick();
	const el = box.value;
	if (el) fits.value = el.scrollWidth <= el.clientWidth + 0.5;
}
const observer = new ResizeObserver(() => measure());
watch(box, (now, before) => {
	if (before) observer.unobserve(before);
	if (now) observer.observe(now);
});
watch(whole_text, measure);
document.fonts?.ready.then(() => measure());
onBeforeUnmount(() => observer.disconnect());
</script>

<template>
	<Tooltip :text="whole_text" :disabled="fits">
		<div
			ref="box"
			class="truncate text-center text-xl font-semibold tabular-nums text-ink-gray-8"
			data-ring-figure
			:data-fit="fits ? 'whole' : 'short'"
		>
			{{ text }}
		</div>
	</Tooltip>
	<div class="flex items-baseline justify-center gap-1 text-xs text-ink-gray-5">
		<span class="min-w-0 truncate">{{ label }}</span>
		<span v-if="percent !== undefined" class="shrink-0">{{ share }}</span>
	</div>
</template>
