<script setup>
// The list inside a picker (grammar P3, P4): every option, scrolled, never cut to "N more". Rows
// are drawn a window at a time, so a list of thousands scrolls as one of ten. Group headings
// stay on top while their rows scroll. The current choice has frappe-ui Combobox's checked
// fill and a check; the keyboard's highlight has its lighter fill, so the two never look alike.
// Two rows of one label show their hint; the hint gives way before the name, and a cut label
// shows whole on hover.
// The search and the keys are the step picker's; this draws `groups` and reports a pick.
import { computed, nextTick, ref, watch } from "vue";
import { Checkbox, ItemListRow, Tooltip } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { confusable, flatten, shows_hint } from "./option_list.js";

const props = defineProps({
	// what the search left: [{ label, items }]
	groups: { type: Array, required: true },
	// the level the groups come from, for the rows that need their hint
	level: { type: Object, default: () => ({}) },
	current: { default: null },
	// the keyboard's row, an index into the flat list of items
	highlight: { type: Number, default: 0 },
	max_height: { type: Number, default: 320 },
	empty_text: { type: String, default: "" },
	// a checklist draws a frappe-ui Checkbox in each row and leaves the checked fill off
	checked: { type: Object, default: null },
	id: { type: String, default: "" },
});
const emit = defineEmits(["pick", "into", "remove", "update:highlight"]);

const ROW = 28;
const PAD = 4;
const rows = computed(() => flatten(props.groups));
const items = computed(() => rows.value.filter((r) => r.kind === "item"));
const hinted = computed(() => confusable(props.level));
const show_hint = (r) => shows_hint(r, props.level, hinted.value);
// a row that cannot be picked says why, in view, where the hint goes (N3); a title alone is
// never seen by keys or touch
const why_not = (it) => (it.disabled && it.title) || "";
const is_current = (it) => props.current != null && it.key === props.current;
const is_checked = (it) => !!props.checked?.has(it.key);

const box = ref(null);
const scroll_top = ref(0);
const height = computed(() => Math.min(props.max_height, rows.value.length * ROW + 2 * PAD));
const first = computed(() => Math.max(0, Math.floor((scroll_top.value - PAD) / ROW) - 4));
const last = computed(() =>
	Math.min(rows.value.length, Math.ceil((scroll_top.value + height.value) / ROW) + 4)
);
const window_rows = computed(() => rows.value.slice(first.value, last.value));

// the heading of the group the top row belongs to, once its own heading has scrolled away
const stuck = computed(() => {
	const top = Math.floor(Math.max(0, scroll_top.value - PAD) / ROW);
	const row = rows.value[top];
	if (!row || scroll_top.value <= PAD) return null;
	const head = rows.value.findIndex((r) => r.kind === "group" && r.group === row.group);
	return head >= 0 && head < top + 1 && head * ROW + PAD < scroll_top.value
		? rows.value[head]
		: null;
});

function on_scroll(e) {
	scroll_top.value = e.target.scrollTop;
}

function row_of(index) {
	return rows.value.findIndex((r) => r.kind === "item" && r.index === index);
}
// bring a row into view inside the list alone, never the page around it
function scroll_to(index, block = "nearest") {
	const el = box.value;
	const k = row_of(index);
	if (!el || k < 0) return;
	const top = k * ROW + PAD;
	let to = el.scrollTop;
	if (block === "center") to = top - el.clientHeight / 2 + ROW / 2;
	else if (top - (stuck.value ? ROW : 0) < el.scrollTop) to = top - (k > 0 ? ROW : 0);
	else if (top + ROW > el.scrollTop + el.clientHeight) to = top + ROW - el.clientHeight;
	el.scrollTop = Math.max(0, to);
	scroll_top.value = el.scrollTop;
}
function scroll_to_current() {
	const k = items.value.findIndex((r) => is_current(r.item) || is_checked(r.item));
	if (k >= 0) nextTick(() => scroll_to(k, "center"));
	return k;
}
watch(
	() => props.groups,
	() => {
		if (box.value) box.value.scrollTop = 0;
		scroll_top.value = 0;
	}
);
defineExpose({ scroll_to, scroll_to_current, items });
</script>

<template>
	<div
		ref="box"
		class="relative overflow-y-auto"
		:style="{ height: rows.length ? height + 'px' : undefined }"
		role="listbox"
		:id="id || undefined"
		:aria-multiselectable="checked ? 'true' : undefined"
		data-option-list
		@scroll="on_scroll"
	>
		<div
			v-if="rows.length"
			class="relative"
			:style="{ height: rows.length * ROW + 2 * PAD + 'px' }"
		>
			<div
				v-for="(r, k) in window_rows"
				:key="r.kind === 'group' ? 'g' + r.group : 'i' + r.item.key"
				class="absolute inset-x-1"
				:style="{ top: (first + k) * ROW + PAD + 'px', height: ROW + 'px' }"
			>
				<div
					v-if="r.kind === 'group'"
					class="flex h-7 items-center px-2 text-sm-medium leading-tighter text-ink-gray-4"
					role="presentation"
				>
					<!-- a heading cut by the width is read whole on hover -->
					<span class="truncate" :title="r.label">{{ r.label }}</span>
				</div>
				<div
					v-else
					:id="id ? `${id}-${r.index}` : undefined"
					role="option"
					:aria-selected="checked ? is_checked(r.item) : is_current(r.item)"
					:aria-disabled="r.item.disabled || undefined"
					:aria-description="why_not(r.item) || undefined"
					:title="why_not(r.item) || undefined"
					:data-k="r.index"
					:data-depth="r.item.depth || undefined"
					:style="
						r.item.depth ? { paddingInlineStart: `${r.item.depth * 16}px` } : undefined
					"
					:data-state="is_current(r.item) ? 'checked' : undefined"
					:data-highlighted="r.index === highlight ? '' : undefined"
					class="h-7 select-none rounded-4 text-base text-ink-gray-9 transition-colors duration-100 ease-out"
					:class="[
						r.item.disabled ? 'cursor-not-allowed' : 'cursor-pointer',
						is_current(r.item) && !checked
							? r.index === highlight
								? 'bg-surface-gray-4'
								: 'bg-surface-gray-3'
							: r.index === highlight
							? 'bg-surface-alpha-gray-2'
							: '',
					]"
					@mousemove="
						(!r.item.disabled || why_not(r.item)) && emit('update:highlight', r.index)
					"
					@click="
						r.item.disabled
							? why_not(r.item) && emit('update:highlight', r.index)
							: emit('pick', r.item)
					"
				>
					<ItemListRow
						class="!bg-transparent"
						:selected="is_current(r.item) || is_checked(r.item)"
						:disabled="r.item.disabled"
						:title="
							r.item.title ||
							(show_hint(r) ? `${r.item.label} (${r.item.hint})` : r.item.label)
						"
					>
						<template v-if="checked || r.item.icon" #prefix>
							<!-- the row takes the click and the keys; the box only shows the state -->
							<Checkbox
								v-if="checked"
								class="pointer-events-none"
								:model-value="is_checked(r.item)"
								tabindex="-1"
								aria-hidden="true"
							/>
							<span v-else :class="r.item.icon" class="size-4 text-ink-gray-5" />
						</template>
						<!-- a checklist's rows take ItemListRow's ink, gray-7 and a ticked one gray-8, as
						     MultiSelect's do (critic 6 #25, measured: 0.22 and 0.09) -->
						<!-- a row that says why it cannot be picked keeps its name whole: the reason gives way -->
						<!-- a reason cut by the row's width is read whole in frappe-ui's Tooltip, over the
						     whole row, and in the picker's foot while the row is highlighted (N3, critic 6 #26) -->
						<Tooltip v-if="why_not(r.item)" :text="why_not(r.item)">
							<span class="flex min-w-0 items-center gap-2">
								<span class="shrink-0 leading-tighter">{{ r.item.label }}</span>
								<span class="ml-auto min-w-0 truncate text-sm text-ink-gray-5">{{
									why_not(r.item)
								}}</span>
							</span>
						</Tooltip>
						<!-- a hint gives way to the name: "Sales Taxes and Charges" stays whole -->
						<span v-else-if="show_hint(r)" class="flex min-w-0 items-center gap-2">
							<span class="max-w-full shrink-0 truncate leading-tighter">{{
								r.item.label
							}}</span>
							<span
								class="ml-auto min-w-0 truncate text-sm text-ink-gray-5"
								:title="r.item.hint"
								>{{ r.item.hint }}</span
							>
						</span>
						<span v-else class="block truncate leading-tighter">{{
							r.item.label
						}}</span>
						<template
							v-if="is_current(r.item) || r.item.into || r.item.remove"
							#suffix
						>
							<span class="flex items-center gap-1.5">
								<span
									v-if="is_current(r.item) && !checked"
									class="lucide-check ml-1 size-4 text-ink-gray-6"
								/>
								<button
									v-if="r.item.into"
									type="button"
									tabindex="-1"
									class="-my-1 -mr-1 grid size-5 place-items-center rounded-3 text-ink-gray-5 hover:bg-surface-gray-4 hover:text-ink-gray-8"
									:aria-label="__('Fields of {0}', [r.item.label])"
									:title="__('Fields of {0}', [r.item.label])"
									@click.stop="emit('into', r.item)"
								>
									<span class="lucide-chevron-right size-4" />
								</button>
								<button
									v-if="r.item.remove"
									type="button"
									tabindex="-1"
									class="-my-1 -mr-1 grid size-5 place-items-center rounded-3 text-ink-gray-5 hover:bg-surface-gray-4 hover:text-ink-gray-8"
									:aria-label="__('Remove {0}', [r.item.label])"
									:title="__('Remove')"
									data-row-remove
									@click.stop="emit('remove', r.item)"
								>
									<span class="lucide-x size-4" />
								</button>
							</span>
						</template>
					</ItemListRow>
				</div>
			</div>
			<div
				v-if="stuck"
				class="sticky left-0 top-0 z-[1] -mb-7 flex h-7 items-center bg-surface-elevation-2 px-3 text-sm-medium leading-tighter text-ink-gray-4"
				role="presentation"
				data-stuck-heading
			>
				<span class="truncate" :title="stuck.label">{{ stuck.label }}</span>
			</div>
		</div>
		<div v-else class="px-2 py-1.5 text-base text-ink-gray-5" data-slot="empty" role="status">
			{{ empty_text || __("Nothing to pick here") }}
		</div>
	</div>
</template>
