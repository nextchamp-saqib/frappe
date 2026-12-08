<script setup>
// Choice 37 (ticket 229): ordering a chart's rows, by one column or by two. Today the Order
// picker lists every column twice ("Largest first", "Smallest first") and keeps one order only.
//   A  pick the column; the item carries its direction as a button that flips it; + again adds a
//      second column, used where the first ties
//   B  one list: each column once, with its two directions as small arrows at the row's end; an
//      arrow picks; a second column's arrow adds it after the first
//   C  a sort panel as spreadsheets have: a row per order, a column and a direction each, and
//      "Then by"
// The direction says itself in the column's kind: high to low, A to Z, newest first.
import { computed, ref, watch } from "vue";
import { Button, Dropdown, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import Builder8 from "./builder8.vue";
import Panel8 from "./panel8.vue";
import Table8 from "./table8.vue";
import { order_rows } from "./run8.js";
import { GROUPED, GROUPED_TABS } from "./sample8.js";

const props = defineProps({ idea: { type: String, required: true } });

const site = ref("shop");
const G = computed(() => GROUPED[site.value]);
const orders = ref([]);
const start = () => (orders.value = [{ key: G.value.value, desc: true }]);
watch(site, start, { immediate: true });

const col = (key) => G.value.columns.find((c) => c.key === key);
const dir_word = (key, desc) =>
	col(key)?.kind === "number"
		? desc
			? __("High to low")
			: __("Low to high")
		: desc
		? __("Z to A")
		: __("A to Z");
const dir_icon = (desc) =>
	desc ? "lucide-arrow-down-wide-narrow" : "lucide-arrow-up-narrow-wide";
const rows = computed(() => order_rows(G.value.rows, orders.value));
const marks = computed(() =>
	Object.fromEntries(
		orders.value.map((o) => [o.key, o.desc ? "lucide-arrow-down" : "lucide-arrow-up"])
	)
);
const unused = computed(() =>
	G.value.columns.filter((c) => !orders.value.some((o) => o.key === c.key))
);
// a new order starts the way most people want it: numbers high to low, words A to Z
const add = (key) => orders.value.push({ key, desc: col(key).kind === "number" });
const remove = (i) => orders.value.splice(i, 1);
const flip = (i) => (orders.value[i].desc = !orders.value[i].desc);
const col_icon = (key) => (col(key)?.kind === "number" ? "lucide-hash" : "lucide-type");

// -- A: the column list, under the section's + or under an item to change its column
const open = ref(null);
function open_columns(el, at = null) {
	const list = at === null ? unused.value : [col(orders.value[at].key), ...unused.value];
	open.value = {
		at,
		anchor:
			el?.closest?.("[data-item],[data-order-item]") ||
			el?.closest?.("[data-section-head]") ||
			el,
		opener: el,
		root: {
			title: at === null && orders.value.length ? __("Then by") : __("Order by"),
			placeholder: __("Search"),
			groups: [
				{
					label: "",
					items: list.map((c) => ({
						key: c.key,
						label: c.label,
						icon: col_icon(c.key),
					})),
				},
			],
		},
		current: at === null ? [] : [orders.value[at].key],
	};
}
function picked({ item }) {
	const at = open.value?.at;
	if (at === null || at === undefined) add(item.key);
	else if (orders.value[at].key !== item.key)
		orders.value[at] = { key: item.key, desc: col(item.key).kind === "number" };
}

// -- B and C: one panel under the Order item
const panel = ref(null);
const toggle = (el) => (panel.value = panel.value ? null : el);
// B: an arrow sets that column's direction; a column not yet ordered joins after the others
function arrow(key, desc) {
	const i = orders.value.findIndex((o) => o.key === key);
	if (i < 0) orders.value.push({ key, desc });
	else if (orders.value[i].desc === desc) remove(i);
	else orders.value[i].desc = desc;
}
const place = (key) => orders.value.findIndex((o) => o.key === key) + 1;
// C: a row's column and direction menus
const column_menu = (i) =>
	[col(orders.value[i].key), ...unused.value].map((c) => ({
		label: c.label,
		icon: col_icon(c.key),
		onClick: () => (orders.value[i] = { key: c.key, desc: c.kind === "number" }),
	}));
const dir_menu = (i) =>
	[true, false].map((desc) => ({
		label: dir_word(orders.value[i].key, desc),
		icon: dir_icon(desc),
		onClick: () => (orders.value[i].desc = desc),
	}));
// one order says its direction; two say only their columns, in the row's name
const summary = computed(() =>
	orders.value.length === 1 ? dir_word(orders.value[0].key, orders.value[0].desc) : ""
);
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="site" :options="GROUPED_TABS" data-cases />
			</div>
			<Button
				variant="ghost"
				icon-left="lucide-rotate-ccw"
				:label="__('Start again')"
				data-reset
				@click="start"
			/>
		</div>
		<Builder8
			:title="__('{0} by {1}', [col(G.value).label, col(G.groups[0]).label])"
			:height="600"
		>
			<template #result>
				<Table8 :columns="G.columns" :rows="rows" :marks="marks" />
			</template>

			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item :icon="G.source[1]" :label="G.source[0]" :removable="false" />
			</Section>
			<Section :title="__('Group By')" :count="2">
				<Item v-for="g in G.groups" :key="g" :icon="col_icon(g)" :label="col(g).label" />
			</Section>
			<Section :title="__('Values')" :count="2">
				<Item
					v-for="c in G.columns.filter((x) => x.kind === 'number')"
					:key="c.key"
					icon="lucide-sigma"
					:label="__('Sum of {0}', [c.label])"
				/>
			</Section>

			<!-- A: the column, then its direction on the item -->
			<Section
				v-if="idea === 'A'"
				:title="__('Order')"
				:count="orders.length"
				:add_label="orders.length ? __('Then by') : __('Order by')"
				:adding="open?.at === null"
				:divider="false"
				@add="({ opener }) => open_columns(opener)"
			>
				<div
					v-for="(o, i) in orders"
					:key="o.key"
					class="flex h-7 min-w-0 items-stretch rounded-4 bg-surface-gray-2 text-base"
					data-order-item
				>
					<button
						type="button"
						class="flex min-w-0 flex-1 items-center gap-2 rounded-l-4 pl-2 pr-1.5 text-left text-ink-gray-8 hover:bg-surface-gray-3"
						@click="open_columns($event.currentTarget, i)"
					>
						<span
							v-if="orders.length > 1"
							class="w-3 shrink-0 text-sm text-ink-gray-5"
							>{{ i + 1 }}</span
						>
						<span
							:class="col_icon(o.key)"
							class="size-4 shrink-0 text-ink-gray-5"
							aria-hidden="true"
						/>
						<span class="truncate">{{ col(o.key).label }}</span>
					</button>
					<button
						type="button"
						class="flex shrink-0 items-center gap-1 border-l border-outline-gray-1 px-2 text-sm text-ink-gray-6 hover:bg-surface-gray-3"
						:aria-label="__('Flip: now {0}', [dir_word(o.key, o.desc)])"
						data-flip
						@click="flip(i)"
					>
						<span :class="dir_icon(o.desc)" class="size-3.5" aria-hidden="true" />
						{{ dir_word(o.key, o.desc) }}
					</button>
					<button
						type="button"
						class="flex w-7 shrink-0 items-center justify-center rounded-r-4 border-l border-outline-gray-1 text-ink-gray-5 hover:bg-surface-gray-3"
						:aria-label="__('Remove')"
						@click="remove(i)"
					>
						<span class="lucide-x size-3.5" aria-hidden="true" />
					</button>
				</div>
			</Section>

			<!-- B and C: one panel under the Order heading -->
			<div v-else class="relative">
				<Section :title="__('Order')" :can_add="false" :count="1" :divider="false">
					<Item
						icon="lucide-arrow-down-up"
						:label="
							orders.length
								? orders.map((o) => col(o.key).label).join(', ')
								: __('As grouped')
						"
						:value="summary"
						:removable="false"
						:active="Boolean(panel)"
						data-order-open
						@open="toggle"
					/>
				</Section>
				<Panel8
					v-if="panel"
					:anchor="panel"
					:width="idea === 'C' ? 360 : 300"
					keep="[data-order-open]"
					data-order-panel
					@close="panel = null"
				>
					<!-- B: each column once, its two arrows at the end -->
					<template v-if="idea === 'B'">
						<div
							v-for="c in G.columns"
							:key="c.key"
							class="flex h-7 items-center gap-2 rounded-3 px-1.5 text-base hover:bg-surface-gray-2"
							:data-order-row="c.key"
						>
							<span class="w-3 shrink-0 text-sm text-ink-gray-5">{{
								place(c.key) || ""
							}}</span>
							<span
								:class="col_icon(c.key)"
								class="size-4 shrink-0 text-ink-gray-5"
								aria-hidden="true"
							/>
							<span class="min-w-0 flex-1 truncate text-ink-gray-8">{{
								c.label
							}}</span>
							<button
								v-for="desc in [true, false]"
								:key="String(desc)"
								type="button"
								class="grid size-6 place-items-center rounded-3 hover:bg-surface-gray-3"
								:class="
									orders.some((o) => o.key === c.key && o.desc === desc)
										? 'bg-surface-gray-4 text-ink-gray-9'
										: 'text-ink-gray-4'
								"
								:title="dir_word(c.key, desc)"
								:aria-label="dir_word(c.key, desc)"
								:data-arrow="desc ? 'down' : 'up'"
								@click="arrow(c.key, desc)"
							>
								<span
									:class="dir_icon(desc)"
									class="size-3.5"
									aria-hidden="true"
								/>
							</button>
						</div>
					</template>
					<!-- C: a row per order, and Then by -->
					<template v-else>
						<div
							v-for="(o, i) in orders"
							:key="o.key"
							class="flex items-center gap-1"
							data-order-row
						>
							<span class="w-10 shrink-0 px-1 text-sm text-ink-gray-5">{{
								i ? __("then") : __("by")
							}}</span>
							<Dropdown :options="column_menu(i)">
								<Button
									class="w-32 justify-between"
									icon-right="lucide-chevron-down"
									:label="col(o.key).label"
									data-order-column
								/>
							</Dropdown>
							<Dropdown :options="dir_menu(i)">
								<Button
									class="w-32 justify-between"
									icon-right="lucide-chevron-down"
									:label="dir_word(o.key, o.desc)"
									data-order-dir
								/>
							</Dropdown>
							<Button
								variant="ghost"
								icon="lucide-x"
								:aria-label="__('Remove')"
								@click="remove(i)"
							/>
						</div>
						<Dropdown
							v-if="unused.length"
							:options="
								unused.map((c) => ({
									label: c.label,
									icon: col_icon(c.key),
									onClick: () => add(c.key),
								}))
							"
						>
							<Button
								class="self-start"
								variant="ghost"
								icon-left="lucide-plus"
								:label="orders.length ? __('Then by') : __('Order by')"
								data-then-by
							/>
						</Dropdown>
					</template>
				</Panel8>
			</div>
		</Builder8>
		<PickerPopover
			v-if="open"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="open.current"
			@pick="picked"
			@close="open = null"
		/>
	</div>
</template>
