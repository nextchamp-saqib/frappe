<script setup>
// Choice 16 (ticket 100), choice 5 again. Saqib: "in A, the group by item need to open the group
// by editor, it opening order picker is weird". So in every idea a click on a group opens the
// group's own editor (its field), and the ideas differ in where the order and the top N live:
//   A  a part of that same editor, under the field
//   B  the result's column head, a small menu
//   C  an Order section of its own, under Values
// Two cases on fixed sample data: SQ01 (orders by status in the process's order) and a top 10 of
// customers with the rest as Other. The card's description and its period switch (his answer
// to choice 8) are on the Chart tab.
import { computed, reactive, ref } from "vue";
import { Button, Switch, TabButtons, TextInput, Textarea } from "frappe-ui";
import { BarChart, ChartCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../../builder_shell/editor_step.vue";
import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import { ORDER_STATUSES, TOP_CUSTOMERS, inr } from "../sample.js";
import OrderParts from "./order_parts.vue";
import ShellFrame from "./shell_frame.vue";

const props = defineProps({ idea: { type: String, required: true } });

// twenty customers of the sample: the top ten of sample.js and ten smaller
const MORE = [
	["Gulf Fasteners LLC", 8.2],
	["Sharma Hardware Mart", 7.4],
	["Coastal Paints", 6.9],
	["Delta Tools", 6.1],
	["Lotus Interiors", 5.5],
	["Prime Steel Traders", 4.8],
	["Vista Glassworks", 4.2],
	["Kiran Electricals", 3.6],
	["Blue Ridge Logistics", 2.9],
	["Anand Plumbing", 2.1],
].map(([customer, lakh]) => ({ customer, net_sales: lakh * 1e5 }));
const CUSTOMERS = [...TOP_CUSTOMERS, ...MORE];

const CASES = {
	status: {
		tab: __("SQ01 Orders by status"),
		source: __("Sales Order"),
		rows: __("1,067 rows"),
		field: "status",
		field_label: __("Status"),
		field_icon: "lucide-list",
		value: __("Count"),
		x: "status",
		y: "count",
		data: ORDER_STATUSES,
		title: __("Sales Orders by Status"),
		period: __("Any time"),
		fmt: (v) => v.toLocaleString("en-IN"),
	},
	customer: {
		tab: __("Top 10 customers"),
		source: __("Sales Invoice"),
		rows: __("1,688 rows"),
		field: "customer",
		field_label: __("Customer"),
		field_icon: "lucide-link",
		value: __("Sum of Net Total"),
		value_hint: __("company currency"),
		x: "customer",
		y: "net_sales",
		data: CUSTOMERS,
		title: __("Net Sales by Customer"),
		period: __("This year"),
		fmt: (v) => inr(v),
	},
};
const which = ref("status");
const c = computed(() => CASES[which.value]);
const TABS = Object.entries(CASES).map(([value, x]) => ({ value, label: x.tab }));

const orders = reactive({
	status: { order: "mine", values: ORDER_STATUSES.map((s) => s.status), limit: 0, other: true },
	customer: { order: "desc", values: CUSTOMERS.map((x) => x.customer), limit: 10, other: true },
});
const o = computed(() => orders[which.value]);

const data = computed(() => {
	const { x, y } = c.value;
	const rows = [...c.value.data];
	const by = {
		desc: (a, b) => b[y] - a[y],
		asc: (a, b) => a[y] - b[y],
		az: (a, b) => a[x].localeCompare(b[x]),
		za: (a, b) => b[x].localeCompare(a[x]),
		mine: (a, b) => o.value.values.indexOf(a[x]) - o.value.values.indexOf(b[x]),
	}[o.value.order];
	rows.sort(by);
	const n = Number(o.value.limit);
	if (!n || n >= rows.length) return rows;
	const rest = rows.slice(n).reduce((t, r) => t + r[y], 0);
	return [...rows.slice(0, n), ...(o.value.other ? [{ [x]: __("Other"), [y]: rest }] : [])];
});

const ORDER_WORDS = {
	desc: __("largest first"),
	asc: __("smallest first"),
	az: __("A to Z"),
	za: __("Z to A"),
	mine: __("my order"),
};
const limit_words = computed(() =>
	o.value.limit
		? (o.value.order === "desc"
				? __("top {0}", [o.value.limit])
				: __("first {0}", [o.value.limit])) + (o.value.other ? __(", Other") : "")
		: __("all")
);
// what the group's item says now (I2): its order, and its top N when it has one
const group_value = computed(() => {
	if (props.idea === "C") return "";
	return o.value.limit
		? `${ORDER_WORDS[o.value.order]} · ${limit_words.value}`
		: ORDER_WORDS[o.value.order];
});

// ---- the pickers
const open = ref(null); // { anchor, opener, root, current, what }
const FIELDS = computed(() => ({
	title: __("Group by"),
	placeholder: __("Group by…"),
	groups: [
		{
			label: __("Often used"),
			items: [
				// each case's source has its own sample: the other case's field is not on it
				...[
					{ key: "status", label: __("Status"), icon: "lucide-list" },
					{ key: "customer", label: __("Customer"), icon: "lucide-link" },
				].map((f) =>
					f.key === which.value
						? f
						: { ...f, disabled: true, hint: __("not in this mockup") }
				),
				{
					key: "territory",
					label: __("Territory"),
					icon: "lucide-link",
					disabled: true,
					hint: __("not in this mockup"),
				},
				{
					key: "sales_partner",
					label: __("Sales Partner"),
					icon: "lucide-link",
					disabled: true,
					hint: __("not in this mockup"),
				},
			],
		},
	],
}));
function order_level() {
	const items = Object.entries(ORDER_WORDS).map(([key, label]) => ({
		key,
		label: key === "mine" ? __("My order…") : label[0].toUpperCase() + label.slice(1),
		icon: {
			desc: "lucide-arrow-down-wide-narrow",
			asc: "lucide-arrow-up-narrow-wide",
			az: "lucide-arrow-down-a-z",
			za: "lucide-arrow-down-z-a",
			mine: "lucide-grip-vertical",
		}[key],
		...(key === "mine"
			? { next: () => ({ kind: "editor", title: __("My order"), editor: "mine" }) }
			: {}),
	}));
	return { label: __("Order"), items };
}
function show_level() {
	const items = [0, 5, 10, 20].map((n) => ({
		key: "limit:" + n,
		label: n ? __("The first {0}, the rest as Other", [n]) : __("All"),
		icon: "lucide-list-filter",
	}));
	items.push({
		key: "limit:other",
		label: __("Another number…"),
		icon: "lucide-pencil",
		next: () => ({ kind: "editor", title: __("How many show"), editor: "limit" }),
	});
	return { label: __("Show"), items };
}
const current_limit = computed(() =>
	[0, 5, 10, 20].includes(Number(o.value.limit)) && (o.value.other || !o.value.limit)
		? "limit:" + Number(o.value.limit)
		: "limit:other"
);
function open_group(el) {
	const anchor = el.closest("section")?.querySelector("[data-section-head]") || el;
	open.value = {
		anchor,
		opener: el,
		root: { kind: "editor", title: c.value.field_label, editor: "group" },
		what: "group",
	};
}
// B: a click on a column's head; C: a click on an item of the Order section
function open_menu(el, what) {
	const groups =
		what === "order"
			? [order_level()]
			: what === "limit"
			? [show_level()]
			: [order_level(), show_level()];
	const anchor =
		what === "head" ? el : el.closest("section")?.querySelector("[data-section-head]") || el;
	open.value = {
		anchor,
		opener: el,
		what,
		root: { title: __("Order and how many"), placeholder: __("Order by…"), groups },
		current: [what === "limit" ? current_limit.value : o.value.order],
	};
}
// the editor's parts, as a draft: Apply writes them, Escape leaves them as they were (A2)
const draft = ref(null);
function begin(level) {
	if (!draft.value || draft.value._for !== level)
		draft.value = {
			...o.value,
			values: [...o.value.values],
			...(level === "mine" ? { order: "mine" } : {}),
			_for: level,
		};
	return draft.value;
}
function picked({ item, value }) {
	if (value?.order) {
		const { _for, ...rest } = value;
		if (value.field && value.field !== which.value) which.value = value.field;
		else Object.assign(orders[which.value], rest);
	} else if (value?.field) {
		which.value = value.field;
	} else if (item?.key?.startsWith("limit:")) {
		const n = Number(item.key.slice(6));
		Object.assign(orders[which.value], { limit: n, other: true, some: n > 0 });
	} else if (item?.key && ORDER_WORDS[item.key]) {
		orders[which.value].order = item.key;
	}
	draft.value = null;
}
// how many show is a whole number from 1, said before Apply (Std 4)
function limit_problem(d) {
	if (!d?.some) return "";
	const n = Number(d.limit);
	if (d.limit === "" || !Number.isInteger(n) || n < 1)
		return __("Type how many show: a whole number from 1");
	return "";
}
async function change_field(pick_field, d) {
	const row = await pick_field(FIELDS.value, which.value);
	if (row) d.field = row.key;
}

// ---- the card (choice 8's answer): a description the person writes, a switch for the period
const title = ref("");
const description = ref("");
const say_period = ref(true);
const subtitle = computed(() =>
	[description.value.trim(), say_period.value ? c.value.period : ""].filter(Boolean).join(" · ")
);
const tab = ref("Data");
</script>

<template>
	<div class="flex flex-col gap-2">
		<TabButtons v-model="which" class="self-start" :options="TABS" data-case />
		<ShellFrame v-model:tab="tab" :height="600">
			<template #result>
				<div class="flex h-full flex-col gap-3 p-3">
					<ChartCard class="min-h-0 flex-1 analytics-mock-chart">
						<BarChart
							:key="which + o.order + o.limit + o.other + o.values.join()"
							class="h-full"
							:title="title || c.title"
							:subtitle="subtitle"
							:data="data"
							horizontal
							:x="c.x"
							:y="c.y"
							:series-config="{ [c.y]: { label: c.value } }"
						/>
					</ChartCard>
					<!-- B: the result's heads, each a menu of order and how many -->
					<div
						v-if="idea === 'B'"
						class="max-h-[210px] shrink-0 overflow-auto rounded-4 border border-outline-gray-2"
						data-heads
					>
						<div
							class="sticky top-0 flex h-8 items-center gap-2 border-b border-outline-gray-1 bg-surface-gray-1 px-1 text-sm text-ink-gray-6"
						>
							<Button
								size="sm"
								variant="ghost"
								class="flex-1 !justify-start"
								icon-right="lucide-chevron-down"
								:label="c.field_label"
								:tooltip="__('Order and how many')"
								data-head="field"
								@click="(e) => open_menu(e.currentTarget, 'head')"
							/>
							<Button
								size="sm"
								variant="ghost"
								icon-right="lucide-chevron-down"
								:label="c.value"
								:tooltip="__('Order and how many')"
								data-head="value"
								@click="(e) => open_menu(e.currentTarget, 'head')"
							/>
						</div>
						<div
							v-for="d in data"
							:key="d[c.x]"
							class="flex h-7 items-center gap-2 border-b border-outline-gray-1 px-3 text-base text-ink-gray-8 last:border-b-0"
						>
							<span class="min-w-0 flex-1 truncate">{{ d[c.x] }}</span>
							<span class="tabular-nums">{{ c.fmt(d[c.y]) }}</span>
						</div>
					</div>
				</div>
			</template>

			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item
					icon="lucide-file-text"
					:label="c.source"
					:value="c.rows"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Filters')" :count="1" :can_add="false">
				<!-- the period is the first filter, always (S6) -->
				<Item
					icon="lucide-calendar"
					:label="which === 'customer' ? __('Posting Date') : __('Date')"
					:value="c.period"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Group By')" :count="1" :can_add="false">
				<Item
					:removable="false"
					:icon="c.field_icon"
					:label="c.field_label"
					:value="group_value"
					:active="open?.what === 'group'"
					data-row="group"
					@open="open_group"
				/>
			</Section>
			<Section :title="__('Values')" :count="1" :can_add="false">
				<Item
					icon="lucide-sigma"
					:label="c.value"
					:value="c.value_hint || ''"
					:removable="false"
				/>
			</Section>
			<Section v-if="idea === 'C'" :title="__('Order')" :can_add="false" :count="2">
				<Item
					icon="lucide-arrow-down-wide-narrow"
					:label="c.field_label"
					:value="ORDER_WORDS[o.order]"
					:removable="false"
					:active="open?.what === 'order'"
					data-row="order"
					@open="(el) => open_menu(el, 'order')"
				/>
				<Item
					icon="lucide-list-filter"
					:label="__('Show')"
					:value="limit_words"
					:removable="false"
					:active="open?.what === 'limit'"
					data-row="limit"
					@open="(el) => open_menu(el, 'limit')"
				/>
			</Section>

			<template #chart_tab>
				<Section :title="__('Card')" :can_add="false" :count="1">
					<label class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Title") }}</span>
						<TextInput v-model="title" size="sm" :placeholder="c.title" />
					</label>
					<label class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Description") }}</span>
						<Textarea
							v-model="description"
							size="sm"
							:rows="2"
							:placeholder="__('What it answers, in your words')"
						/>
					</label>
					<div class="flex items-center justify-between gap-2">
						<span class="text-base text-ink-gray-8">{{
							__("Say the period under the title")
						}}</span>
						<Switch
							v-model="say_period"
							size="sm"
							:aria-label="__('Say the period under the title')"
						/>
					</div>
					<p class="text-sm text-ink-gray-5">
						{{
							say_period
								? __("The card reads: {0}", [subtitle || c.period])
								: __(
										"Off: the period is not said. A filter of its own is still said."
								  )
						}}
					</p>
				</Section>
			</template>
		</ShellFrame>

		<PickerPopover
			v-if="open"
			:key="open.what + which"
			:anchor="open.anchor"
			:opener="open.opener"
			:width="open.what === 'head' ? 272 : 'anchor'"
			:root="open.root"
			:current="open.current || []"
			@pick="picked"
			@close="(open = null), (draft = null)"
		>
			<template #editor="{ level, done, pick_field }">
				<!-- the group's own editor: its field, and in A its order and how many -->
				<EditorStep
					v-if="level.editor === 'group'"
					:apply_label="__('Apply')"
					:why_not="idea === 'A' ? limit_problem(draft) : ''"
					@apply="done({ ...begin('group') })"
				>
					<div class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Field") }}</span>
						<Button
							size="sm"
							class="!justify-start"
							:icon-left="CASES[begin('group').field || which].field_icon"
							icon-right="lucide-chevron-right"
							:label="CASES[begin('group').field || which].field_label"
							data-step-focus
							@click="change_field(pick_field, begin('group'))"
						/>
					</div>
					<OrderParts v-if="idea === 'A'" v-model="draft" :parts="['order', 'limit']" />
					<p v-else-if="idea !== 'A'" class="text-sm text-ink-gray-5">
						{{
							idea === "B"
								? __("Its order and how many show: on the result's column head.")
								: __("Its order and how many show: in the Order section.")
						}}
					</p>
				</EditorStep>
				<EditorStep
					v-else
					:apply_label="__('Apply')"
					:why_not="limit_problem(draft)"
					@apply="
						done({
							...begin(level.editor),
							...(level.editor === 'mine' ? { order: 'mine' } : {}),
						})
					"
				>
					<OrderParts
						:model-value="begin(level.editor)"
						:parts="level.editor === 'mine' ? ['mine'] : ['limit']"
						@update:model-value="(v) => (draft = v)"
					/>
				</EditorStep>
			</template>
		</PickerPopover>
	</div>
</template>
