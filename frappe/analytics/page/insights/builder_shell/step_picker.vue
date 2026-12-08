<script setup>
// The step picker (grammar P1, P5, P6, P8): one surface with steps inside. A search on top, the
// list under it, and a foot of keys. The search says only "Search": what it searches is plain
// from what opened it (quiet screens, rule 1); the level's `placeholder` names it for a screen
// reader. A step that follows (a
// filter's condition, "Sum of…" then its field, an editor's field) replaces the list in the
// same surface, under a header with Back and the step's name.
//
// A level is one of
//   a list       { title, placeholder, groups, search_only?, noun?, no_match?, empty?, hints?,
//                  create?(txt): the row that makes what was typed, offered last unless a row has
//                  that name ('Create "Q4 Review"'),
//                  search?(txt): asks the server as the search is typed and replaces groups,
//                  searched?: the groups a typed search ranks in place of `groups` (a list of
//                  DocTypes as one, option_list.js search_groups),
//                  current?: the key it holds now (or several keys it marks), where `current` cannot say it (one list for each
//                  of several rows above it), top_first?: opens at its top, not on its current }
//   a condition  { kind: "condition", title, field: { label, fieldtype, choices? }, value?: the
//                condition it holds now, where `value` cannot say it (one of a value's several) }
//   an editor    { kind: "editor", title, full?, component?, props?, made?, ... }: its `component`
//                with its `props`, else the `editor` slot draws it, with `pick_field` to open a list
//                as a step of its own and get the row picked, Back to the editor; `full` is the
//                height it needs, when it is short (one or two fields). `made(value)`: what it
//                made goes back to the list two steps up (a new column's kind, then its editor)
//                as that list's row, picked there, so the person goes on where they were
// A list may be { loading: true | "words" } or { error: "words", retry?: () => {} } while its
// options are not there.
// An item is { key, label, icon?, hint?, disabled?, next?: () => level, into?: () => level }.
//
// Drawn inside a popover (picker_popover.vue) or inline on a page (Explore's first landing).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import ConditionStep from "./condition_step.vue";
import ListState from "./list_state.vue";
import OptionList from "./option_list.vue";
import {
	first_pick,
	key_action,
	no_match,
	page,
	search_groups,
	step,
	typed_at,
} from "./option_list.js";

const props = defineProps({
	root: { type: Object, required: true },
	// the key the item holds now at each step: [source, field, …]
	current: { type: Array, default: () => [] },
	// a condition's value now, for the step that edits it
	value: { default: null },
	// open this many steps deep along `current`: a filter opens on its condition, Back is its field
	open_depth: { type: Number, default: 0 },
	max_height: { type: Number, default: 320 },
	hints: { type: Boolean, default: true },
	// inline: Escape empties the search instead of closing
	inline: { type: Boolean, default: false },
});
const emit = defineEmits(["pick", "close", "step", "asking"]);

const uid = `sp${Math.random().toString(36).slice(2, 8)}`;
const all_items = (level) => [
	...(level.groups || []).flatMap((g) => g.items || []),
	...(level.search_only || []),
];

function initial_stack() {
	const out = [{ level: props.root, crumbs: [] }];
	for (let d = 0; d < props.open_depth; d++) {
		const { level, crumbs } = out[out.length - 1];
		const it = all_items(level).find((i) => i.key === props.current[d]);
		if (!it?.next) break;
		out.push({ level: it.next(), crumbs: [...crumbs, it] });
	}
	return out;
}
const stack = ref(initial_stack());
// the first list says the item as it is now: a change made from a step under it shows on Back
watch(
	() => props.root,
	(root) => (stack.value[0] = { ...stack.value[0], level: root })
);
const top = computed(() => stack.value[stack.value.length - 1]);
const level = computed(() => top.value.level);
const depth = computed(() => stack.value.length - 1);
const kind = computed(() => level.value.kind || "list");
const editor_entry = computed(
	() => [...stack.value].reverse().find((e) => e.level.kind === "editor") || null
);
// every editor in the stack, by its place: one under another (a formula's, under a new column's
// it asked for) stays mounted, so its question is still there to answer
const editors = computed(() =>
	stack.value.map((e, at) => ({ e, at })).filter(({ e }) => e.level.kind === "editor")
);

// a current pick found only by a search (a linked record's field) opens searched for, so it shows, marked
function initial_query() {
	const d = stack.value.length - 1;
	const cur = props.current[d];
	const at = stack.value[d].level;
	if (!cur || (at.groups || []).some((g) => (g.items || []).some((i) => i.key === cur)))
		return "";
	return (at.search_only || []).find((i) => i.key === cur)?.label || "";
}
const query = ref(initial_query());
const highlight = ref(0);
const input = ref(null);
const list = ref(null);
const body = ref(null);

// a level that searches on the server (a Link's records, level.search(txt)) is shown as the
// server answered, as condition_step shows a Link's values
const shown = computed(() => {
	if (kind.value !== "list") return [];
	if (level.value.search) return (level.value.groups || []).filter((g) => g.items?.length);
	return search_groups(level.value, query.value, __("Fields of linked records"));
});
const flat = computed(() => shown.value.flatMap((g) => g.items));
const current_key = computed(
	() => top.value.current ?? level.value.current ?? props.current[depth.value] ?? null
);
const empty_text = computed(() => no_match(level.value, query.value, __));
// a search that left only the row that makes what was typed says first that nothing matched (P4),
// as Combobox says "No results"
const none_found = computed(
	() => !!query.value.trim() && shown.value.length === 1 && shown.value[0].create
);

function land() {
	// open on the current choice, marked and in the middle of the list (A1); a list that leads
	// with what can be done to its item (a value's) opens at its top, its current choice marked
	// a level may mark several (a date and how it is read): it opens on the first
	const keys = [].concat(current_key.value);
	const k = flat.value.findIndex((i) => keys.includes(i.key));
	const top_first = level.value.top_first && !query.value;
	highlight.value = k >= 0 && !top_first ? k : Math.max(first_pick(flat.value), 0);
	nextTick(() => {
		if (k >= 0 && !top_first) list.value?.scroll_to(k, "center");
		focus_step();
	});
}
// the step's first control takes the focus; an inline picker must not scroll the page to it
function focus_step() {
	const el =
		input.value ||
		body.value?.querySelector("[data-step-focus]") ||
		body.value?.querySelector("input, button:not([data-back])");
	el?.focus({ preventScroll: true });
}
onMounted(() => {
	emit("step", { depth: depth.value, kind: kind.value, full: level.value.full });
	land();
});
let typed = null;
watch(query, (q) => {
	// on the name as typed: Enter picks it, wherever its group sits (option_list.js typed_at)
	highlight.value = Math.max(typed_at(flat.value, q), 0);
	if (highlight.value > 0) nextTick(() => list.value?.scroll_to(highlight.value, "center"));
	if (!level.value.search) return;
	clearTimeout(typed);
	typed = setTimeout(() => level.value.search?.(q.trim()), 250);
});
onBeforeUnmount(() => clearTimeout(typed));
// a list that loads after it opens (the saved metrics) lands on the current choice once it is there
watch(
	() => level.value.loading,
	(now, before) => {
		if (before && !now && !query.value) nextTick(land);
	}
);
// the server's answer comes after the typing: the highlight goes to its first row
watch(
	() => level.value.search && level.value.groups,
	() => {
		if (level.value.search) highlight.value = Math.max(first_pick(flat.value), 0);
	}
);

function choose(it) {
	if (!it || it.disabled) return;
	if (top.value.resolve) {
		// a row that goes on ("Sum of…") takes the editor's question with it
		if (it.next) {
			const { resolve, return_focus, pops = 1 } = top.value;
			top.value.resolve = null;
			return push(it.next(), it, { resolve, return_focus, pops: pops + 1 });
		}
		// a field picked inside an editor goes back to the editor, with the rows it went through
		const { resolve, pops = 1, crumbs } = top.value;
		for (let k = 1; k < pops; k++) stack.value.pop();
		pop();
		return resolve({ ...it, path: [...crumbs.slice(-(pops - 1) || crumbs.length), it] });
	}
	if (it.next) return push(it.next(), it);
	emit("pick", { item: it, path: [...top.value.crumbs, it] });
}
// a row that can go (a value's condition): its level, as it is without it; none left goes Back
function remove(it) {
	const next = it.remove();
	if (!next) return back();
	stack.value[stack.value.length - 1] = { ...top.value, level: next };
	land();
}
// into a Link's fields: an editor's question goes along, as with a row that goes on
function into(it) {
	if (!top.value.resolve) return push(it.into(), it);
	const { resolve, return_focus, pops = 1 } = top.value;
	top.value.resolve = null;
	push(it.into(), it, { resolve, return_focus, pops: pops + 1 });
}
function push(next, it, extra = {}) {
	stack.value.push({
		level: next,
		crumbs: it ? [...top.value.crumbs, it] : top.value.crumbs,
		...extra,
	});
	query.value = "";
	emit("step", { depth: depth.value, kind: kind.value, full: level.value.full });
	land();
}
function pop() {
	const gone = stack.value.pop();
	query.value = "";
	emit("step", { depth: depth.value, kind: kind.value, full: level.value.full });
	land();
	// back in an editor, the part that asked for a field takes the focus again
	if (gone.return_focus?.isConnected !== false)
		nextTick(() => nextTick(() => gone.return_focus?.focus?.({ preventScroll: true })));
}
function back() {
	if (stack.value.length < 2) return;
	const { resolve, return_focus, pops = 1 } = top.value;
	pop();
	// back from a row an editor's question went through: the question stays open a step up
	if (resolve && pops > 1) Object.assign(top.value, { resolve, return_focus, pops: pops - 1 });
	else resolve?.(null);
}
// an editor asks for a field: the list is a step of its own, and the row picked comes back
function pick_field(field_level, current = null) {
	const return_focus = body.value?.getRootNode?.().activeElement || null;
	return new Promise((resolve) => push(field_level, null, { resolve, current, return_focus }));
}
// an editor or a condition step ends with its value; a condition an editor asked for answers it.
// `extra` goes with the pick: `or`, a condition's "Or…" (S3)
function done(value, extra = {}) {
	// a new column made from a field list: back to that list (past the kinds), picked there; an
	// editor's question that came along goes back to the list too
	const made = top.value.level.made;
	// the list the column was asked from: below the editor and its kinds, one or two (a name typed
	// in the kinds is a kinds step of its own, critic 7 #35)
	let at = stack.value.length - 2;
	while (at >= 0 && typeof stack.value[at].level.editor === "function") at--;
	if (made && at >= 0) {
		const row = made(value);
		if (row) {
			const { resolve, return_focus, pops = 1 } = top.value;
			stack.value.length = at + 2;
			pop();
			if (resolve)
				Object.assign(top.value, { resolve, return_focus, pops: Math.max(1, pops - 2) });
			return choose(row);
		}
	}
	if (top.value.resolve) {
		const { resolve, pops = 1, crumbs } = top.value;
		for (let k = 1; k < pops; k++) stack.value.pop();
		pop();
		const path = pops > 1 ? crumbs.slice(-(pops - 1)) : [];
		return resolve({ ...path[path.length - 1], value, path });
	}
	emit("pick", {
		item: top.value.crumbs[top.value.crumbs.length - 1],
		value,
		path: top.value.crumbs,
		...extra,
	});
}

// while a step asks for a field for an editor, Escape goes back to the editor: what it holds
// stays (the popover is not dismissed meanwhile)
// a related value half made ("Which of them?" and on) is left by Escape a step at a time, back
// to its list, never dropped at once without a word (ticket 221)
const backs_on_escape = computed(
	() => stack.value.length > 1 && stack.value.some((entry) => entry.level?.escape_back)
);
watch(
	() => Boolean(top.value?.resolve) || backs_on_escape.value,
	(v) => emit("asking", v)
);
function keys(e) {
	if (e.key === "Escape" && (top.value?.resolve || backs_on_escape.value)) {
		e.preventDefault();
		e.stopPropagation();
		return back();
	}
	if (e.key === "Escape" && props.inline) {
		if (query.value) {
			e.preventDefault();
			query.value = "";
		}
		return;
	}
	const it = flat.value[highlight.value];
	if (it?.remove && (e.key === "Delete" || (e.key === "Backspace" && !query.value))) {
		e.preventDefault();
		return remove(it);
	}
	const at_end =
		e.target?.selectionStart != null && e.target.selectionStart === query.value.length;
	const action = key_action(e, { query: query.value, depth: depth.value, item: it, at_end });
	if (!action) return;
	e.preventDefault();
	if (action === "down" || action === "up") {
		const to = step(flat.value, highlight.value, action === "down" ? 1 : -1);
		if (to >= 0) highlight.value = to;
		list.value?.scroll_to(highlight.value);
	} else if (action === "first" || action === "last") {
		highlight.value = action === "first" ? step(flat.value, -1, 1) : step(flat.value, 0, -1);
		list.value?.scroll_to(highlight.value);
	} else if (action === "page_down" || action === "page_up") {
		highlight.value = page(flat.value, highlight.value, action === "page_down" ? 1 : -1);
		list.value?.scroll_to(highlight.value);
	} else if (action === "pick") choose(it);
	else if (action === "into") into(it);
	else if (action === "back") back();
}
defineExpose({ back, done, depth });
</script>

<template>
	<div ref="body" class="flex w-full min-w-0 flex-col" data-step-picker :data-depth="depth">
		<!-- an editor opened first (Show, a series) has the head too, without Back: its name on top
		     is what a list's search placeholder is to a list -->
		<div
			v-if="depth || (kind === 'editor' && level.title)"
			class="flex h-8 shrink-0 items-center gap-1 border-b border-outline-gray-1 px-1"
			:class="depth ? '' : 'pl-3'"
			data-step-head
		>
			<Button
				v-if="depth"
				variant="ghost"
				size="sm"
				icon="lucide-chevron-left"
				:aria-label="__('Back')"
				:tooltip="__('Back')"
				data-back
				@click="back"
			/>
			<span class="min-w-0 truncate text-sm font-medium text-ink-gray-8">{{
				level.title
			}}</span>
		</div>

		<ConditionStep
			v-if="kind === 'condition'"
			:key="'c' + depth"
			class="min-h-0"
			:field="level.field"
			:value="level.value !== undefined ? level.value : value"
			:or="!!level.or"
			:back="depth > 0"
			@done="done"
			@or="(v) => done(v, { or: true })"
			@back="back"
		/>

		<!-- an editor stays mounted while a field it asked for is picked, so its parts are kept -->
		<div
			v-for="{ e, at } in editors"
			v-show="kind === 'editor' && e === editor_entry"
			:key="at"
			class="contents [&>*]:min-h-0"
		>
			<!-- each editor shrinks to the popover's room, its own body scrolling (critic 6 r2 #2) -->
			<component
				:is="e.level.component"
				v-if="e.level.component"
				v-bind="e.level.props"
				:done="done"
				:pick_field="pick_field"
			/>
			<slot
				v-else
				name="editor"
				:level="e.level"
				:crumbs="e.crumbs"
				:done="done"
				:back="back"
				:pick_field="pick_field"
			/>
		</div>

		<template v-if="kind === 'list'">
			<!-- the search row as frappe-ui's Combobox draws it in button mode -->
			<div
				class="flex items-center gap-2 border-b border-outline-gray-1 px-3"
				data-slot="search"
			>
				<span class="lucide-search size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
				<input
					ref="input"
					v-model="query"
					type="text"
					role="combobox"
					aria-autocomplete="list"
					aria-expanded="true"
					:aria-controls="uid"
					:aria-activedescendant="flat.length ? `${uid}-${highlight}` : undefined"
					class="min-w-0 flex-1 border-0 bg-transparent px-0 py-2 text-base text-ink-gray-8 outline-none placeholder:text-ink-gray-4 focus:ring-0"
					:placeholder="__('Search')"
					:aria-label="level.placeholder || __('Search')"
					autocomplete="off"
					spellcheck="false"
					@keydown="keys"
				/>
			</div>
			<ListState :loading="level.loading" :error="level.error" :retry="level.retry" />
			<div
				v-if="!level.loading && !level.error && none_found"
				class="px-3 pt-2 text-base text-ink-gray-5"
				role="status"
				data-slot="empty"
			>
				{{ empty_text }}
			</div>
			<OptionList
				v-if="!level.loading && !level.error"
				:id="uid"
				ref="list"
				v-model:highlight="highlight"
				class="p-0"
				:groups="shown"
				:level="level"
				:current="current_key"
				:max_height="max_height"
				:empty_text="empty_text"
				@pick="choose"
				@into="into"
				@remove="remove"
			/>
			<!-- a row that cannot be picked, highlighted by the pointer, a tap or the keys: the foot says
			     why, whole, the one place it is said (N3, critic 7 #26) -->
			<p
				v-if="flat[highlight]?.disabled && flat[highlight]?.title"
				class="mt-auto shrink-0 border-t border-outline-gray-1 px-3 py-1.5 text-xs text-ink-gray-6"
				role="status"
				data-step-why
			>
				{{ flat[highlight].title }}
			</p>
			<div
				v-else-if="hints"
				class="mt-auto flex min-h-7 shrink-0 flex-wrap items-center gap-x-3 gap-y-0.5 border-t border-outline-gray-1 px-3 py-1 text-xs text-ink-gray-5"
				data-step-keys
			>
				<!-- a narrow foot wraps between hints, never inside one; with four, Esc goes: every
				     popover closes by it (critic 7 #27) -->
				<!-- no Enter when there is nothing to pick: an empty, loading or failed list -->
				<span
					v-if="flat.length && !level.loading && !level.error"
					class="whitespace-nowrap"
					><kbd class="font-sans">Enter</kbd>
					{{ flat[highlight]?.next ? __("Next") : __("Pick") }}</span
				>
				<span v-if="flat.some((i) => i.into)" class="whitespace-nowrap"
					><kbd class="font-sans">→</kbd> {{ __("Its fields") }}</span
				>
				<span v-if="depth && backs_on_escape" class="whitespace-nowrap"
					><kbd class="font-sans">Esc</kbd> {{ __("Back") }}</span
				>
				<span v-else-if="depth" class="whitespace-nowrap"
					><kbd class="font-sans">←</kbd> {{ __("Back") }}</span
				>
				<span
					v-if="!inline && !backs_on_escape && !(depth && flat.some((i) => i.into))"
					class="whitespace-nowrap"
					><kbd class="font-sans">Esc</kbd> {{ __("Close") }}</span
				>
			</div>
		</template>
	</div>
</template>
