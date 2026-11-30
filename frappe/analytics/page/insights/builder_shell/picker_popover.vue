<script setup>
// The step picker in frappe-ui's Popover. It opens under what opened it, start-aligned, 4px down,
// as Combobox and Dropdown open, and flips above when there is no room below (grammar P2, choice
// 2 pick B). `anchor` is what it is placed against (a section's heading, so it sits on the items' left edge
// as wide as the items); `opener` is what takes the focus back when it closes (A3).
import { computed, ref } from "vue";
import { Popover } from "frappe-ui";

import StepPicker from "./step_picker.vue";
import { focus_back } from "./focus_back.js";

const props = defineProps({
	anchor: { type: Object, default: null },
	opener: { type: Object, default: null },
	// a number, or "anchor" to be as wide as what it is placed against
	width: { type: [Number, String], default: 272 },
	// as wide as the anchor, but no narrower than this: long names (the Source's DocTypes) stay whole
	min_width: { type: Number, default: 240 },
	root: { type: Object, required: true },
	current: { type: Array, default: () => [] },
	value: { default: null },
	open_depth: { type: Number, default: 0 },
	hints: { type: Boolean, default: true },
	// the height it needs: a short list or a one-field editor opens below when that much fits,
	// without the room a searched list keeps. Unset: a list's own rows say it (`needs`)
	full: { type: Number, default: null },
});
const emit = defineEmits(["pick", "close"]);

// the opener's page, kept while it is on it: a pick can redraw it, and focus_back finds it again
const page = (props.opener || props.anchor)?.getRootNode?.();
const fallback = props.opener?.closest?.("section")?.querySelector("[data-add]") || null;

const reference = computed(() => (props.anchor?.getBoundingClientRect ? props.anchor : undefined));
const px = computed(() => {
	if (props.width !== "anchor") return props.width;
	// an item's picker is as wide as the whole item, its × too, as a section's + opens it
	const row = props.anchor?.closest?.("[data-item]") || props.anchor;
	return Math.max(row?.getBoundingClientRect?.().width || 272, props.min_width);
});
// an editor step is 320px wide (P8)
const wide = ref(false);
// a step asking a field for an editor is left by Escape back to it, not by closing (StepPicker)
const asking = ref(false);

// The side is chosen once, at open, from the room there is. Left to the popper, it flips back
// below as soon as a search shortens the list, and the search jumps under the pointer. Opened
// above, it keeps its full height for every step, so its search stays where it was.
// Where neither side has its full height, its list is as tall as the room on the side it opens:
// its search and its foot stay in the window.
const FULL = 440;
const LIST = 320;
// a list of a few rows is as tall as its search, its rows and its foot; one the server searches,
// a long one, or one whose rows open a step of their own keeps the full height
const ROW = 28;
function needs(level) {
	if (level?.kind === "editor") return level.full || FULL;
	if (!level?.groups || level.search || level.loading) return FULL;
	const items = level.groups.flatMap((g) => g.items || []);
	if (items.some((i) => i.next || i.into)) return FULL;
	const heads = level.groups.filter((g) => g.label).length;
	return Math.min(FULL, 96 + (items.length + heads) * ROW);
}
function choose_side(full = props.full ?? needs(props.root)) {
	const r = props.anchor?.getBoundingClientRect?.();
	if (!r) return { side: "bottom", height: 0, list: LIST };
	const below = window.innerHeight - r.bottom - 14;
	if (full < FULL)
		return {
			side: below >= full || below >= r.top ? "bottom" : "top",
			height: 0,
			list: LIST,
		};
	const fit = (room) => Math.max(120, Math.min(LIST, room - (FULL - LIST)));
	if (below >= FULL || below >= r.top) return { side: "bottom", height: 0, list: fit(below) };
	const height = Math.min(FULL, r.top - 14);
	return { side: "top", height, list: fit(height) };
}
const opened = choose_side();
const placed = ref(opened);
const side = computed(() => placed.value.side);
const height = computed(() => placed.value.height);
const list = computed(() => placed.value.list);
// a short step (a name, one or two fields) is as tall as it is, and opens under its item when it
// fits there; a list step keeps the side the picker opened on
function on_step(e) {
	wide.value = e.kind === "editor";
	placed.value = e.full ? choose_side(e.full) : opened;
}

function close() {
	emit("close");
	focus_back(props.opener || props.anchor, { root: page, fallback });
}
function pick(e) {
	emit("pick", e);
	close();
}
</script>

<template>
	<Popover
		v-if="anchor"
		:open="true"
		trigger="manual"
		:reference="reference"
		:side="side"
		align="start"
		:offset="4"
		:dismissible="!asking"
		@update:open="(v) => v || close()"
	>
		<template #trigger><span class="hidden" /></template>
		<div
			class="flex flex-col"
			:style="{
				width: (wide ? Math.max(px, 320) : px) + 'px',
				minHeight: height ? height + 'px' : undefined,
			}"
			data-picker-popover
			:data-side="side"
		>
			<StepPicker
				class="flex-1"
				:root="root"
				:current="current"
				:value="value"
				:open_depth="open_depth"
				:hints="hints"
				:max_height="list"
				@pick="pick"
				@step="on_step"
				@asking="asking = $event"
			>
				<template v-if="$slots.editor" #editor="scope">
					<slot name="editor" v-bind="scope" />
				</template>
			</StepPicker>
		</div>
	</Popover>
</template>
