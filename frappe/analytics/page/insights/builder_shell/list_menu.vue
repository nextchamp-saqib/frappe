<script setup>
// The body of every picker: search on top, a capped list, at most `cut` rows a group at
// rest and then "N more: type to search", search across every row and the extra rows the host
// gives for search only (a field one Link further, with its path). A row with `into` opens a
// deeper level: the host draws it, beside this menu, from the `into` event.
//
// frappe-ui's TextInput and ItemListRow (the row Dropdown and Combobox draw). Not frappe-ui's
// Combobox: it places its list against its own trigger only, and its rows pick and close, so a
// row cannot open a second menu beside it (a Link's fields, Related records).
// Keys: type to search, ↑ ↓ move, Enter picks (or opens a row that only opens), → opens a row's
// deeper level, Escape closes (the menu around it).
import { computed, ref, watch } from "vue";
import { ItemListRow, TextInput, Tooltip } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	// [{label?, items: [{key, label, description?, icon?, hint?, into?, pick?, disabled?, tooltip?,
	// info?}]}]; a search-only row with `group` is listed under that label when the search finds it
	groups: { type: Array, default: () => [] },
	// rows that show only when the search finds them (deeper levels, with their path)
	search_only: { type: Array, default: () => [] },
	// rows under a line at the foot, never cut (Related records)
	foot: { type: Array, default: () => [] },
	placeholder: { type: String, default: "" },
	searchable: { type: Boolean, default: true },
	cut: { type: Number, default: 5 },
	// the key of the row that is open one level deeper
	open_key: { type: String, default: null },
	loading: { type: Boolean, default: false },
	empty: { type: String, default: "" },
	// the label over the rows the search finds outside any `group` ("Fields"), and what it says
	// when it finds none there
	found_label: { type: String, default: "" },
	found_empty: { type: String, default: "" },
	// false: the host searches (a Link's records on the server); the rows are shown as given
	local: { type: Boolean, default: true },
});
const emit = defineEmits(["pick", "into", "search"]);

const search = ref("");
const q = computed(() => (props.local ? search.value.trim().toLowerCase() : ""));
watch(search, (v) => emit("search", v));

// a label or a word that starts with the text comes before one that only holds it
function rank(label) {
	const l = String(label).toLowerCase();
	if (l === q.value) return 0;
	if (l.startsWith(q.value)) return 1;
	const words = q.value.split(/\s+/);
	const parts = l.split(/[^\p{L}\p{N}]+/u);
	return words.every((w) => parts.some((p) => p.startsWith(w))) ? 2 : 3;
}
function hit(item) {
	const text = `${item.label} ${item.search || ""}`.toLowerCase();
	return q.value.split(/\s+/).every((w) => text.includes(w));
}

const shown = computed(() => {
	if (!q.value) {
		return props.groups
			.map((g) => {
				const items = g.items || [];
				const cut = items.length > props.cut + 1 ? items.slice(0, props.cut) : items;
				return { ...g, items: cut, more: items.length - cut.length };
			})
			.filter((g) => g.items.length || g.label);
	}
	const all = [...props.groups.flatMap((g) => g.items || []), ...props.search_only];
	const seen = new Set();
	const found = all
		.filter((i) => {
			if (seen.has(i.key) || !hit(i)) return false;
			seen.add(i.key);
			return true;
		})
		.sort((a, b) => rank(a.label) - rank(b.label));
	const grouped = [...new Set(found.map((i) => i.group).filter(Boolean))];
	if (!grouped.length)
		return [{ items: found.slice(0, 50), more: Math.max(0, found.length - 50) }];
	const plain = found.filter((i) => !i.group);
	return [
		{
			label: props.found_label,
			items: plain.slice(0, 20),
			more: Math.max(0, plain.length - 20),
			none: props.found_empty,
		},
		...grouped.map((label) => {
			const items = found.filter((i) => i.group === label);
			return { label, items: items.slice(0, 20), more: Math.max(0, items.length - 20) };
		}),
	];
});
const nothing = computed(() =>
	props.local
		? q.value && !shown.value.some((g) => g.items.length)
		: !shown.value.some((g) => g.items.length)
);

// the rows the keys walk, in order: the list's, then the foot's
const rows = computed(() =>
	[...shown.value.flatMap((g) => g.items), ...props.foot].filter((i) => !i.disabled)
);
const active = ref(null);
watch(rows, (r) => (active.value = r[0]?.key ?? null), { immediate: true });

const root = ref(null);
const el_of = (key) => root.value?.querySelector(`[data-menu-key="${CSS.escape(key)}"]`);

function click(item, el) {
	if (item.disabled) return;
	if (item.into && !item.pick) emit("into", item, el);
	else emit("pick", item, el);
}
function into(item, el) {
	emit("into", item, el);
}
function move(step) {
	const r = rows.value;
	if (!r.length) return;
	const k = r.findIndex((i) => i.key === active.value);
	active.value = r[(k + step + r.length) % r.length].key;
	el_of(active.value)?.scrollIntoView({ block: "nearest" });
}
function on_key(event) {
	const item = rows.value.find((i) => i.key === active.value);
	if (event.key === "ArrowDown") move(1);
	else if (event.key === "ArrowUp") move(-1);
	else if (event.key === "Enter" && item) click(item, el_of(item.key));
	else if (event.key === "ArrowRight" && item?.into && !event.target.value)
		into(item, el_of(item.key));
	else return;
	event.preventDefault();
}
defineExpose({ search });
</script>

<template>
	<div ref="root" class="flex min-h-0 flex-col" data-list-menu @keydown="on_key">
		<div v-if="searchable" class="shrink-0 p-0.5 pb-1">
			<TextInput
				v-model="search"
				size="sm"
				:placeholder="placeholder || __('Search')"
				data-menu="search"
			/>
		</div>
		<div class="min-h-0 flex-1 overflow-y-auto" role="listbox">
			<div v-if="loading" class="px-2 py-1.5 text-sm text-ink-gray-5">
				{{ __("Loading…") }}
			</div>
			<template v-else>
				<div
					v-for="(g, gi) in shown"
					:key="gi"
					class="flex flex-col"
					:class="gi ? 'mt-1 border-t border-outline-gray-1 pt-1' : ''"
				>
					<div
						v-if="g.label"
						class="px-2 pb-0.5 pt-1 text-xs font-medium text-ink-gray-5"
					>
						{{ g.label }}
					</div>
					<ItemListRow
						v-for="item in g.items"
						:key="item.key"
						as="button"
						type="button"
						tabindex="-1"
						role="option"
						:aria-selected="item.key === active"
						class="shrink-0 cursor-pointer text-left text-base"
						:active="item.key === active || item.key === open_key"
						:disabled="item.disabled"
						data-menu-row
						:data-menu-key="item.key"
						:title="item.tooltip || undefined"
						@mouseenter="!item.disabled && (active = item.key)"
						@click="click(item, $event.currentTarget)"
					>
						<template v-if="item.icon" #prefix>
							<span :class="item.icon" class="size-4 text-ink-gray-6" />
						</template>
						<span class="block truncate">{{ item.label }}</span>
						<span v-if="item.description" class="block text-sm text-ink-gray-5">
							{{ item.description }}
						</span>
						<template v-if="item.hint || item.into" #suffix>
							<span
								v-if="item.hint"
								class="max-w-[8rem] truncate text-sm text-ink-gray-5"
							>
								{{ item.hint }}
							</span>
							<span
								v-if="item.into"
								class="-mr-1 flex size-5 items-center justify-center rounded-3 text-ink-gray-5 hover:bg-surface-gray-4"
								:aria-label="item.into_label || __('Open')"
								:title="item.into_label || undefined"
								@click.stop="
									item.pick
										? into(
												item,
												$event.currentTarget.closest('[data-menu-row]')
										  )
										: click(
												item,
												$event.currentTarget.closest('[data-menu-row]')
										  )
								"
							>
								<span class="lucide-chevron-right size-4" />
							</span>
						</template>
					</ItemListRow>
					<div
						v-if="g.none && !g.items.length"
						class="px-2 py-1 text-sm text-ink-gray-5"
					>
						{{ g.none }}
					</div>
					<div v-if="g.more > 0" class="px-2 py-1 text-sm text-ink-gray-5">
						{{ __("{0} more: type to search", [g.more]) }}
					</div>
				</div>
				<div v-if="nothing" class="px-2 py-1.5 text-sm text-ink-gray-5">
					{{ empty || __("Nothing matches") }}
				</div>
			</template>
		</div>
		<div v-if="foot.length" class="mt-1 shrink-0 border-t border-outline-gray-1 pt-1">
			<ItemListRow
				v-for="item in foot"
				:key="item.key"
				as="button"
				type="button"
				tabindex="-1"
				class="cursor-pointer text-left text-base"
				:active="item.key === active || item.key === open_key"
				:disabled="item.disabled"
				data-menu-row
				:data-menu-key="item.key"
				:title="item.tooltip || undefined"
				@mouseenter="!item.disabled && (active = item.key)"
				@click="click(item, $event.currentTarget)"
			>
				<template v-if="item.icon" #prefix>
					<span :class="item.icon" class="size-4 text-ink-gray-6" />
				</template>
				<span class="block truncate">{{ item.label }}</span>
				<template v-if="item.info || item.hint || item.into" #suffix>
					<Tooltip v-if="item.info" :text="item.info">
						<span class="lucide-info size-3.5 text-ink-gray-4" />
					</Tooltip>
					<span v-if="item.hint" class="text-sm text-ink-gray-5">{{ item.hint }}</span>
					<span v-if="item.into" class="lucide-chevron-right size-4 text-ink-gray-5" />
				</template>
			</ItemListRow>
		</div>
	</div>
</template>
