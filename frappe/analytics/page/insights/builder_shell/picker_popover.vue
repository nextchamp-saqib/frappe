<script setup>
// The step picker in frappe-ui's Popover. It opens under what opened it, start-aligned, 4px down,
// as Combobox and Dropdown open, and flips above only when a few rows do not fit below (grammar
// P2, choice 2 pick B; quiet screens rule 5). `anchor` is what it is placed against (a section's heading, so it sits on the items' left edge
// as wide as the items); `opener` is what takes the focus back when it closes (A3).
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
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
// a step asking a field for an editor is left by Escape back to it, not by closing (StepPicker)
const asking = ref(false);

// The side is chosen once, at open, from the room there is. Left to the popper, it flips back
// below as soon as a search shortens the list, and the search jumps under the pointer. Opened
// above, it stays above and is as tall as what it holds, as Combobox is: a search that leaves
// fewer rows shrinks it toward its opener, never leaving a blank band under the list.
// Where neither side has its full height, its list is as tall as the room on the side it opens:
// its search and its foot stay in the window.
const FULL = 440;
// the room a bar fixed at the window's foot takes (Desk's mobile nav at 390): no side counts it,
// and the popover keeps out of it, its buttons on the screen (critic 6 r2 #2)
function bar_height() {
	const nav = document.querySelector("frappe-mobile-nav");
	const r = nav?.getBoundingClientRect?.();
	return r && r.height && r.top < window.innerHeight ? window.innerHeight - r.top : 0;
}
const bar = bar_height();
const padding = { top: 10, right: 10, left: 10, bottom: 10 + bar };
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
// Every picker opens below its trigger (quiet screens, rule 5): a long list there is as tall as
// the room, and scrolls. Only where even a few rows do not fit below, and above has more room,
// does it open above.
const ROOM = 240;
function choose_side(full = props.full ?? needs(props.root)) {
	const r = props.anchor?.getBoundingClientRect?.();
	if (!r) return { side: "bottom", list: LIST };
	const below = window.innerHeight - bar - r.bottom - 14;
	const down = below >= Math.min(full, ROOM) || below >= r.top;
	if (full < FULL) return { side: down ? "bottom" : "top", list: LIST };
	const fit = (room) => Math.max(120, Math.min(LIST, room - (FULL - LIST)));
	if (down) return { side: "bottom", list: fit(below) };
	return { side: "top", list: fit(Math.min(FULL, r.top - 14)) };
}
const opened = choose_side();
const placed = ref(opened);
const side = computed(() => placed.value.side);
const list = computed(() => placed.value.list);
// a short step (a name, one or two fields) is as tall as it is, and opens under its item when it
// fits there; a list step keeps the side the picker opened on
function on_step(e) {
	placed.value = e.full ? choose_side(e.full) : opened;
}

function close() {
	emit("close");
	focus_back(props.opener || props.anchor, { root: page, fallback });
}

// A press outside closes the picker and does nothing else (A2): the click it ends in does not go
// on to what is under it, a row that opens its record and leaves the page (critic 8 FH3). frappe-ui's
// Dropdown takes that click the same way. A press inside any layer (this one, a Select it opened)
// is the picker's own.
function swallow(e) {
	e.preventDefault();
	e.stopPropagation();
	forget();
}
function forget() {
	window.removeEventListener("click", swallow, true);
	window.removeEventListener("pointerdown", forget, true);
}
function on_press(e) {
	if (asking.value || e.button) return;
	const inside = e
		.composedPath()
		.some((n) => n instanceof Element && n.hasAttribute("data-dismissable-layer"));
	if (inside) return;
	forget();
	window.addEventListener("click", swallow, true);
	// a press that ends in no click (a drag) leaves nothing behind: the next press forgets it
	setTimeout(() => window.addEventListener("pointerdown", forget, true));
}
onMounted(() => window.addEventListener("pointerdown", on_press, true));
onBeforeUnmount(() => window.removeEventListener("pointerdown", on_press, true));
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
		:collision-padding="padding"
		:dismissible="!asking"
		@update:open="(v) => v || close()"
	>
		<template #trigger><span class="hidden" /></template>
		<div
			class="flex flex-col"
			:style="{
				// every step is as wide as the first: an editor step wider than its item was pushed
				// off its item's edge by the window's and moved between steps (P8, critic 7 #24)
				width: px + 'px',
				// never taller than the room on its side: an editor's body scrolls, its foot stays
				maxHeight: 'var(--reka-popper-available-height)',
			}"
			data-picker-popover
			:data-side="side"
		>
			<StepPicker
				class="min-h-0 flex-1"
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
