<script setup>
// A value's periods as one small line in a table cell (`options.trend`, chart_config.js
// `trend_columns`). It scales to its own row's least and most, so each row reads its own shape;
// a row of one point or none is a muted dash (quiet screens, rule 4). The running period is a
// light dot, not joined to the line: half a month joined on reads as a fall (ux-review). Hover
// names the period and its figure.
import { computed, ref } from "vue";
import { Tooltip } from "frappe-ui";

const props = defineProps({
	// each period's figure, null where the row has none
	values: { type: Array, default: () => [] },
	// [{label, partial}], one a period, as `values`
	points: { type: Array, default: () => [] },
	// (value) => its figure's text
	text: { type: Function, default: (v) => String(v) },
	// the total row's line: drawn heavier
	strong: { type: Boolean, default: false },
});

const W = 100;
const H = 24;
const PAD = 3;

const known = computed(() =>
	props.values.map((v, i) => [i, v]).filter(([, v]) => v != null && Number.isFinite(v))
);
const xy = computed(() => {
	const vs = known.value.map(([, v]) => v);
	const lo = Math.min(...vs);
	const hi = Math.max(...vs);
	const n = Math.max(props.values.length - 1, 1);
	return known.value.map(([i, v]) => ({
		i,
		x: (i / n) * W,
		// a flat row sits in the middle
		y: hi === lo ? H / 2 : PAD + (1 - (v - lo) / (hi - lo)) * (H - 2 * PAD),
	}));
});
const path = (ps) =>
	ps.map((p, k) => `${k ? "L" : "M"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join("");
// the line up to the last settled period; the running one a dot of its own
const running = computed(() => {
	const last = xy.value[xy.value.length - 1];
	return xy.value.length > 1 && props.points[last.i]?.partial ? last : null;
});
const settled = computed(() => path(running.value ? xy.value.slice(0, -1) : xy.value));
// a stroke of no length with a round cap: a circle that a stretched view box keeps round
const dot = computed(() => {
	const p = running.value;
	return p ? `M${p.x.toFixed(1)},${p.y.toFixed(1)}l0,0` : "";
});

const at = ref(null);
function hover(e) {
	const box = e.currentTarget.getBoundingClientRect();
	const x = ((e.clientX - box.left) / box.width) * W;
	let best = null;
	for (const p of xy.value) if (!best || Math.abs(p.x - x) < Math.abs(best.x - x)) best = p;
	at.value = best;
}
const tip = computed(() => {
	if (!at.value) return "";
	const i = at.value.i;
	return `${props.points[i]?.label ?? ""}: ${props.text(props.values[i])}`;
});
</script>

<template>
	<span v-if="known.length < 2" class="text-ink-gray-4" data-trend="none">—</span>
	<Tooltip v-else :text="tip" :hover-delay="0" side="top">
		<svg
			:viewBox="`-2 0 ${W + 4} ${H}`"
			preserveAspectRatio="none"
			class="block h-6 w-full overflow-visible"
			role="img"
			:aria-label="tip || undefined"
			data-trend
			@mousemove="hover"
			@mouseleave="at = null"
		>
			<path
				:d="settled"
				fill="none"
				stroke="var(--chart-categorical-1)"
				:stroke-width="strong ? 1.75 : 1.25"
				stroke-linejoin="round"
				stroke-linecap="round"
				vector-effect="non-scaling-stroke"
			/>
			<path
				v-if="dot"
				:d="dot"
				fill="none"
				stroke="var(--chart-categorical-1)"
				stroke-opacity="0.45"
				stroke-width="4"
				stroke-linecap="round"
				vector-effect="non-scaling-stroke"
				data-trend-running
			/>
			<line
				v-if="at"
				:x1="at.x"
				:x2="at.x"
				y1="0"
				:y2="H"
				stroke="var(--outline-gray-2, currentColor)"
				stroke-width="1"
				vector-effect="non-scaling-stroke"
			/>
		</svg>
	</Tooltip>
</template>
