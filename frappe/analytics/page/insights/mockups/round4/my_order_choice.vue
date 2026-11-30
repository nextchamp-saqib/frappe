<script setup>
// Choice 22b (ticket 138): My order for a long list. Today it is frappe-ui's Tree, flat and
// draggable, Alt+↑ and Alt+↓ (explore/order_section.vue). For 24 customers:
//   A  the Tree with a grip, a search that narrows it, and the highlight that follows a move
//   B  a search, and 'To the top' on a found row
//   C  two parts: 'In my order', the values placed, and 'The rest, A to Z', as the spec keeps them
// The job: Jaipur Timber Works and Sunrise Cables first.
import { computed, nextTick, ref } from "vue";
import { Button, TextInput, Tree } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../../builder_shell/editor_step.vue";
import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import ListTable from "../../list_table.vue";
import { TOP_CUSTOMERS, inr } from "../sample.js";
import Frame4 from "./frame4.vue";

const props = defineProps({ idea: { type: String, required: true } });

const MORE = [
	"Gulf Fasteners LLC",
	"Sharma Hardware Mart",
	"Coastal Paints",
	"Delta Tools",
	"Lotus Interiors",
	"Prime Steel Traders",
	"Vista Glassworks",
	"Kiran Electricals",
	"Blue Ridge Logistics",
	"Anand Plumbing",
	"Bharat Tiles",
	"Cedar Office Supplies",
	"Deccan Pumps",
	"Everest Roofing",
];
const SALES = Object.fromEntries([
	...TOP_CUSTOMERS.map((c) => [c.customer, c.net_sales]),
	...MORE.map((c, k) => [c, (8.2 - k * 0.45) * 1e5]),
]);
const ALL = Object.keys(SALES).sort((a, b) => a.localeCompare(b));

// the order kept: A and B list every value; C lists only the values placed, the rest after, A to Z
const kept = ref(null);
const order_value = computed(() => {
	if (!kept.value) return __("Largest first");
	const [a, b] = kept.value;
	const rest = kept.value.length - 2;
	return rest > 0 && props.idea === "C"
		? __("My order: {0}, {1} +{2}", [a, b, rest])
		: __("My order: {0}, {1}…", [a, b]);
});
const rows = computed(() => {
	const names = kept.value
		? [...kept.value, ...ALL.filter((c) => !kept.value.includes(c))]
		: [...ALL].sort((a, b) => SALES[b] - SALES[a]);
	return names.map((c) => ({ name: c, customer: c, net: SALES[c] }));
});
const spec = computed(() =>
	kept.value
		? `"order_by": [{"by": "customer", "order": "asc", "values": [${kept.value
				.slice(0, 3)
				.map((v) => `"${v}"`)
				.join(", ")}${kept.value.length > 3 ? `, … ${kept.value.length - 3} more` : ""}]}]`
		: `"order_by": [{"by": "net_sales", "order": "desc"}]`
);

// ---- the editor's draft
const mine = ref([]); // A, B: every value; C: the values placed
const search = ref("");
const moved = ref(""); // the value moved last: the highlight follows it
const box = ref(null);
function begin() {
	mine.value = kept.value
		? props.idea === "C"
			? [...kept.value]
			: [...kept.value, ...ALL.filter((c) => !kept.value.includes(c))]
		: props.idea === "C"
		? []
		: rows.value.map((r) => r.customer);
	search.value = "";
	moved.value = "";
}
const shown = computed(() => {
	const q = search.value.trim().toLowerCase();
	return q && props.idea !== "C"
		? mine.value.filter((v) => v.toLowerCase().includes(q))
		: mine.value;
});
const nodes = computed(() => shown.value.map((v) => ({ key: v, label: v })));
const rest = computed(() => {
	const q = search.value.trim().toLowerCase();
	return ALL.filter((c) => !mine.value.includes(c) && (!q || c.toLowerCase().includes(q)));
});
const place = (v) => mine.value.indexOf(v) + 1;
function focus_moved() {
	nextTick(() => {
		const el = box.value?.querySelector(`[data-value="${CSS.escape(moved.value)}"]`);
		const row = el?.closest("[role=treeitem]") || el;
		row?.focus?.({ preventScroll: true });
		row?.scrollIntoView?.({ block: "nearest" });
	});
}
// a move among the rows shown: with a search, the next shown row is the neighbour
function move_by(v, by) {
	const seen = shown.value;
	const k = seen.indexOf(v);
	const to = seen[k + by];
	if (k < 0 || !to) return;
	const l = [...mine.value];
	l.splice(l.indexOf(v), 1);
	l.splice(l.indexOf(to) + (by > 0 ? 1 : 0), 0, v);
	mine.value = l;
	moved.value = v;
	focus_moved();
}
function keys(e) {
	if (!e.altKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
	const v = e.target.closest("[role=treeitem]")?.querySelector("[data-value]")?.dataset.value;
	if (!v) return;
	e.preventDefault();
	e.stopPropagation();
	move_by(v, e.key === "ArrowUp" ? -1 : 1);
}
function dragged(info) {
	if (!info) return;
	const from = shown.value[info.oldIndex];
	const to = shown.value[info.newIndex];
	const l = [...mine.value];
	l.splice(l.indexOf(from), 1);
	l.splice(l.indexOf(to) + (info.newIndex > info.oldIndex ? 1 : 0), 0, from);
	mine.value = l;
	moved.value = from;
	focus_moved();
}
// B: to the top
function to_top(v) {
	mine.value = [v, ...mine.value.filter((x) => x !== v)];
	moved.value = v;
	search.value = "";
	focus_moved();
}
// C: placed, and given back
function add(v) {
	mine.value = [...mine.value, v];
	moved.value = v;
	search.value = "";
	focus_moved();
}
function give_back(v) {
	mine.value = mine.value.filter((x) => x !== v);
}
function search_enter(e) {
	e.preventDefault();
	e.stopPropagation();
	if (props.idea === "B" && shown.value.length) to_top(shown.value[0]);
	if (props.idea === "C" && rest.value.length) add(rest.value[0]);
}

const open = ref(null);
const tab = ref("Data");
function open_order(el) {
	begin();
	open.value = {
		anchor: el.closest("section")?.querySelector("[data-section-head]") || el,
		opener: el,
		root: {
			title: __("Order"),
			hints: "always",
			placeholder: __("Order by…"),
			groups: [
				{
					label: __("By Sum of Net Total"),
					items: [
						{
							key: "desc",
							label: __("Largest first"),
							icon: "lucide-arrow-down-wide-narrow",
						},
						{
							key: "asc",
							label: __("Smallest first"),
							icon: "lucide-arrow-up-narrow-wide",
							disabled: true,
							hint: __("not in this mockup"),
						},
					],
				},
				{
					label: __("By Customer"),
					items: [
						{
							key: "mine",
							label: __("My order…"),
							icon: "lucide-grip-vertical",
							next: () => ({
								kind: "editor",
								title: __("My order"),
								editor: "mine",
							}),
						},
					],
				},
			],
		},
		current: [kept.value ? "mine" : "desc"],
	};
}
function picked({ item, value }) {
	if (value) kept.value = value.length ? value : null;
	else if (item?.key === "desc") kept.value = null;
}
</script>

<template>
	<div class="flex flex-col gap-2">
		<Frame4 v-model:tab="tab" :height="520" :tabs="['Data']">
			<template #result>
				<div class="flex h-full min-h-0 flex-col gap-2 p-3">
					<span class="text-base font-medium text-ink-gray-8">{{
						__("Net Sales by Customer")
					}}</span>
					<ListTable
						class="min-h-0 flex-1"
						scroll
						:columns="[
							{ key: 'customer', label: __('Customer'), width: 'minmax(10rem,2fr)' },
							{
								key: 'net',
								label: __('Sum of Net Total'),
								width: '8rem',
								align: 'end',
								format: (v) => inr(v),
							},
						]"
						:rows="rows"
					/>
				</div>
			</template>
			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item
					icon="lucide-file-text"
					:label="__('Sales Invoice')"
					:value="__('1,688 rows')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Group By')" :can_add="false" :count="1">
				<Item icon="lucide-link" :label="__('Customer')" :removable="false" />
			</Section>
			<Section :title="__('Values')" :can_add="false" :count="1">
				<Item
					icon="lucide-sigma"
					:label="__('Sum of Net Total')"
					:value="__('company currency')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Order')" :can_add="false" :count="1">
				<Item
					icon="lucide-arrow-down-wide-narrow"
					:label="__('Order')"
					:value="order_value"
					:removable="false"
					:active="!!open"
					data-row="order"
					@open="open_order"
				/>
			</Section>
		</Frame4>
		<p class="text-sm text-ink-gray-5">
			{{ __("Kept in the spec as") }}
			<code class="font-mono text-ink-gray-7">{{ spec }}</code>
		</p>

		<PickerPopover
			v-if="open"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="open.current"
			:open_depth="kept ? 1 : 0"
			@pick="picked"
			@close="open = null"
		>
			<template #editor="{ done }">
				<EditorStep
					:apply_label="__('Apply')"
					:why_not="
						idea === 'C' && !mine.length ? __('Add a value to place it first') : ''
					"
					@apply="done([...mine])"
				>
					<TextInput
						v-model="search"
						size="sm"
						type="search"
						:placeholder="
							idea === 'C'
								? __('Add a customer…')
								: idea === 'B'
								? __('Find one to put first…')
								: __('Find a customer…')
						"
						data-step-focus
						data-mine-search
						@keydown.enter="search_enter"
					>
						<template #prefix
							><span class="lucide-search size-4 text-ink-gray-5"
						/></template>
					</TextInput>

					<span v-if="idea === 'C'" class="text-xs text-ink-gray-5">{{
						__("In my order")
					}}</span>
					<div
						ref="box"
						class="max-h-56 overflow-y-auto"
						:aria-label="__('My order')"
						data-mine
						@keydown.capture="keys"
					>
						<Tree
							:nodes="nodes"
							node-key="key"
							:draggable="!search.trim() || idea === 'A'"
							guides="none"
							:move="(c) => c.position !== 'inside'"
							@drag-end="dragged"
						>
							<template #item-prefix="{ node }">
								<span
									class="lucide-grip-vertical size-4 shrink-0 cursor-grab text-ink-gray-4"
									aria-hidden="true"
								/>
								<span
									class="w-5 shrink-0 text-right text-sm tabular-nums text-ink-gray-5"
									>{{ place(node.key) }}</span
								>
							</template>
							<template #item-label="{ node }">
								<span
									class="min-w-0 flex-1 truncate"
									:class="
										node.key === moved ? 'font-medium text-ink-gray-9' : ''
									"
									:data-value="node.key"
									>{{ node.label }}</span
								>
							</template>
							<template v-if="idea !== 'A'" #item-suffix="{ node }">
								<Button
									v-if="idea === 'B' && place(node.key) > 1"
									size="sm"
									variant="ghost"
									icon="lucide-arrow-up-to-line"
									:tooltip="__('To the top')"
									:aria-label="__('{0} to the top', [node.label])"
									@click.stop="to_top(node.key)"
								/>
								<Button
									v-if="idea === 'C'"
									size="sm"
									variant="ghost"
									icon="lucide-x"
									:tooltip="__('Back to the rest')"
									:aria-label="__('{0} back to the rest', [node.label])"
									@click.stop="give_back(node.key)"
								/>
							</template>
							<template #empty>
								<span class="block px-2 py-1.5 text-sm text-ink-gray-5">{{
									idea === "C"
										? __("None placed: every customer A to Z.")
										: __("No customer named “{0}”", [search])
								}}</span>
							</template>
						</Tree>
					</div>

					<template v-if="idea === 'C'">
						<span class="text-xs text-ink-gray-5">{{ __("The rest, A to Z") }}</span>
						<div class="flex max-h-32 flex-col overflow-y-auto" data-rest>
							<button
								v-for="c in rest"
								:key="c"
								type="button"
								class="flex h-7 shrink-0 items-center gap-1.5 rounded px-2 text-left text-base text-ink-gray-7 hover:bg-surface-gray-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
								@click="add(c)"
							>
								<span
									class="lucide-plus size-4 shrink-0 text-ink-gray-5"
									aria-hidden="true"
								/>
								<span class="min-w-0 truncate">{{ c }}</span>
							</button>
						</div>
					</template>
					<p class="text-sm text-ink-gray-5">
						{{
							idea === "A"
								? __(
										"Drag by the grip, or Alt+↑ and Alt+↓. With a search, a move passes the rows shown."
								  )
								: idea === "B"
								? __(
										"Enter puts the first found at the top: place the last one first. Drag or Alt+↑ and Alt+↓ for the rest."
								  )
								: __(
										"Enter adds the first found. Drag or Alt+↑ and Alt+↓ among yours; × gives one back."
								  )
						}}
					</p>
				</EditorStep>
			</template>
		</PickerPopover>
	</div>
</template>
