<script setup>
// The picker as one surface with steps inside (ticket 79's idea for every place something is
// picked). A level is { title, placeholder, groups: [{ label, items }], search_only?, editor? }.
// An item is { key, label, icon?, hint?, next?: () => level, into?: () => level }: `next` is
// the step a pick goes on to (a filter's condition), `into` a deeper list the row opens by its
// chevron or → (a Link's own fields), while Enter picks the row itself. A level with `editor`
// draws the `editor` slot in place of the list (an operator and a value). An editor level may
// set its own `title` and `on_back` while it shows a step of its own, so Back closes that first.
//
// - search on top, its placeholder names the step; groups keep their headings while searching;
//   rows of a deeper level (a Link's fields) join the search under their own heading
// - the list scrolls inside a capped height; nothing is cut to "N more"
// - opens on the current choice: `current` is the key path, its row is marked and in view
// - ↑ ↓ move, Enter picks or opens, → opens, ← or Backspace in an empty search goes back,
//   Escape closes (the Popover around it)
// Built from frappe-ui's Button and ItemListRow, its search row and group labels as Combobox's (the row its Combobox and Dropdown
// draw), so it looks like them.
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { Button, ItemListRow } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	root: { type: Object, required: true },
	// [key at level 0, key at level 1, …]: the choice the item holds now
	current: { type: Array, default: () => [] },
	hints: { type: Boolean, default: true },
	max_height: { type: Number, default: 320 },
	// open this many levels deep along `current`: a filter opens on its condition, Back is its field
	open_depth: { type: Number, default: 0 },
});
const emit = defineEmits(["pick", "close"]);

function initial_stack() {
	const out = [{ level: props.root, crumbs: [] }];
	for (let d = 0; d < props.open_depth; d++) {
		const { level, crumbs } = out[out.length - 1];
		const all = [
			...(level.groups || []).flatMap((g) => g.items),
			...(level.search_only || []),
		];
		const it = all.find((i) => i.key === props.current[d]);
		if (!it?.next) break;
		out.push({ level: it.next(), crumbs: [...crumbs, it] });
	}
	return out;
}
const stack = ref(initial_stack());
const top = computed(() => stack.value[stack.value.length - 1]);
const level = computed(() => top.value.level);
const depth = computed(() => stack.value.length - 1);
const query = ref("");
const hl = ref(0);
const list = ref(null);

const q = computed(() => query.value.trim().toLowerCase());
const match = (it) => !q.value || String(it.label).toLowerCase().includes(q.value);
function rank(it) {
	const l = String(it.label).toLowerCase();
	if (l === q.value) return 0;
	if (l.startsWith(q.value)) return 1;
	if (l.split(/[^\p{L}\p{N}]+/u).some((w) => w.startsWith(q.value))) return 2;
	return 3;
}

const shown = computed(() => {
	const groups = (level.value.groups || [])
		.map((g) => ({
			...g,
			items: g.items.filter(match).sort((a, b) => (q.value ? rank(a) - rank(b) : 0)),
		}))
		.filter((g) => g.items.length);
	if (q.value && level.value.search_only?.length) {
		const extra = level.value.search_only.filter(match);
		if (extra.length)
			groups.push({ label: level.value.search_only_label || __("Further"), items: extra });
	}
	return groups;
});
const flat = computed(() => shown.value.flatMap((g) => g.items));

const current_key = computed(() => props.current[depth.value] ?? null);
const is_current = (it) => it.key === current_key.value;

function focus_current() {
	const k = flat.value.findIndex(is_current);
	hl.value = k >= 0 ? k : 0;
	nextTick(() => scroll_to(hl.value, "center"));
}
onMounted(() => {
	focus_current();
	nextTick(focus_input);
});
function focus_input() {
	// the page must not jump to a picker drawn inline (choice 3 on the picking page)
	list.value?.parentElement?.querySelector("input")?.focus({ preventScroll: true });
}
watch(q, () => (hl.value = 0));

function scroll_to(k, block = "nearest") {
	const el = list.value?.querySelector(`[data-k="${k}"]`);
	// scroll the list alone, never the page around it
	const box = list.value;
	if (!el || !box) return;
	const top = el.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop;
	if (block === "center") box.scrollTop = top - box.clientHeight / 2 + el.offsetHeight / 2;
	else if (top < box.scrollTop) box.scrollTop = top;
	else if (top + el.offsetHeight > box.scrollTop + box.clientHeight)
		box.scrollTop = top + el.offsetHeight - box.clientHeight;
}

function choose(it) {
	if (!it || it.disabled) return;
	if (it.next) return go(it);
	emit("pick", { item: it, path: [...top.value.crumbs, it] });
}
function go(it, into = false) {
	stack.value.push({ level: into ? it.into() : it.next(), crumbs: [...top.value.crumbs, it] });
	query.value = "";
	nextTick(() => {
		focus_current();
		focus_input();
	});
}
function back() {
	// an editor step that has a step of its own open (a field inside a new column) closes that first
	if (level.value.on_back?.()) return;
	if (stack.value.length < 2) return;
	stack.value.pop();
	query.value = "";
	nextTick(() => {
		focus_current();
		focus_input();
	});
}
// the editor step calls this with its value
function done(value) {
	emit("pick", {
		item: top.value.crumbs[top.value.crumbs.length - 1],
		value,
		path: top.value.crumbs,
	});
}

function keys(e) {
	const n = flat.value.length;
	if (e.key === "ArrowDown") {
		e.preventDefault();
		hl.value = (hl.value + 1) % Math.max(n, 1);
		scroll_to(hl.value);
	} else if (e.key === "ArrowUp") {
		e.preventDefault();
		hl.value = (hl.value - 1 + n) % Math.max(n, 1);
		scroll_to(hl.value);
	} else if (e.key === "Enter") {
		e.preventDefault();
		choose(flat.value[hl.value]);
	} else if (e.key === "ArrowRight" && flat.value[hl.value]?.into) {
		e.preventDefault();
		go(flat.value[hl.value], true);
	} else if ((e.key === "ArrowLeft" || e.key === "Backspace") && !query.value && depth.value) {
		e.preventDefault();
		back();
	}
}
defineExpose({ back, done });
</script>

<template>
	<div class="flex w-full flex-col" data-step-picker>
		<div
			v-if="depth"
			class="flex h-8 items-center gap-1 border-b border-outline-gray-1 px-1.5"
			data-step-head
		>
			<Button
				variant="ghost"
				size="sm"
				icon="lucide-chevron-left"
				:aria-label="__('Back')"
				:tooltip="__('Back')"
				@click="back"
			/>
			<span class="min-w-0 truncate text-sm font-medium text-ink-gray-8">{{
				level.title
			}}</span>
		</div>
		<template v-if="level.editor">
			<slot name="editor" :level="level" :crumbs="top.crumbs" :done="done" :back="back" />
		</template>
		<template v-else>
			<!-- the search row as frappe-ui's Combobox draws it in button mode -->
			<div class="flex items-center gap-2 border-b border-outline-gray-1 px-3">
				<span class="lucide-search size-4 shrink-0 text-ink-gray-5" />
				<input
					v-model="query"
					type="text"
					class="min-w-0 flex-1 border-0 bg-transparent px-0 py-2 text-base text-ink-gray-8 outline-none placeholder:text-ink-gray-4 focus:ring-0"
					:placeholder="level.placeholder || __('Search')"
					:aria-label="level.placeholder || __('Search')"
					@keydown="keys"
				/>
			</div>
			<div
				ref="list"
				class="overflow-y-auto p-1"
				:style="{ maxHeight: max_height + 'px' }"
				role="listbox"
			>
				<template v-for="(g, gk) in shown" :key="gk">
					<div
						v-if="g.label"
						class="sticky top-0 z-[1] flex h-7 items-center bg-surface-elevation-2 px-2 text-sm-medium text-ink-gray-4"
					>
						{{ g.label }}
					</div>
					<ItemListRow
						v-for="it in g.items"
						:key="it.key"
						as="div"
						role="option"
						:aria-selected="is_current(it)"
						:data-k="flat.indexOf(it)"
						:active="flat.indexOf(it) === hl"
						:disabled="it.disabled"
						class="cursor-pointer"
						@mousemove="hl = flat.indexOf(it)"
						@click="choose(it)"
					>
						<template v-if="it.icon" #prefix>
							<span :class="it.icon" class="size-4 text-ink-gray-5" />
						</template>
						<span
							class="block truncate"
							:class="is_current(it) ? 'font-medium text-ink-gray-9' : ''"
							>{{ it.label }}</span
						>
						<template #suffix>
							<span class="flex items-center gap-1.5">
								<span
									v-if="it.hint"
									class="max-w-[8rem] truncate text-sm text-ink-gray-5"
									>{{ it.hint }}</span
								>
								<span
									v-if="is_current(it)"
									class="lucide-check size-4 text-ink-gray-6"
								/>
								<button
									v-if="it.into"
									type="button"
									tabindex="-1"
									class="-my-1 -mr-1 grid size-5 place-items-center rounded-3 text-ink-gray-5 hover:bg-surface-gray-4 hover:text-ink-gray-8"
									:aria-label="__('Fields of {0}', [it.label])"
									@click.stop="go(it, true)"
								>
									<span class="lucide-chevron-right size-4" />
								</button>
							</span>
						</template>
					</ItemListRow>
				</template>
				<div v-if="!flat.length" class="px-2 py-6 text-center text-base text-ink-gray-5">
					{{
						q ? __('No field named "{0}"', [query.trim()]) : __("Nothing to pick here")
					}}
				</div>
			</div>
			<div
				v-if="hints"
				class="flex items-center gap-3 border-t border-outline-gray-1 px-3 py-1.5 text-xs text-ink-gray-5"
			>
				<span><kbd class="font-sans">Enter</kbd> {{ __("Pick") }}</span>
				<span v-if="flat.some((i) => i.into)"
					><kbd class="font-sans">→</kbd> {{ __("Its fields") }}</span
				>
				<span v-if="depth"><kbd class="font-sans">←</kbd> {{ __("Back") }}</span>
				<span><kbd class="font-sans">Esc</kbd> {{ __("Close") }}</span>
			</div>
		</template>
	</div>
</template>
