<script setup>
// Choice 17 (ticket 100): one Columns section after Source, holding a list's shown columns and
// the new columns a formula makes, and the formula box (choice 10 and 12 as one, Saqib's pick).
// Sales Order's sample rows; the new columns are worked out from what is kept, as the engine's
// kinds (ticket 93) would give them.
//   A  one line, functions inside functions: kept as columns that feed each other
//   B  one function a column: a column inside another is a chip of its own
//   C  a formula for numbers, dates and words; an if is made of condition rows
import { computed, nextTick, ref } from "vue";
import { Button, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import ResultList from "../../builder_shell/result_list.vue";
import Section from "../../builder_shell/section.vue";
import { ORDER_ROWS } from "../sample_next.js";
import { SO, field_level } from "./fields3.js";
import RowFormulaBox from "./row_formula_box.vue";
import ShellFrame from "./shell_frame.vue";
import { summary, value_of } from "./row_formula.js";

const props = defineProps({ idea: { type: String, required: true } });

const FIELDS = Object.fromEntries(Object.entries(SO));
const columns = ref([
	{
		key: "partner_or_direct",
		label: "Partner or Direct",
		first_set: ["sales_partner"],
		else: "Direct",
		type: "text",
	},
	{
		key: "days_to_delivery",
		label: "Days to delivery",
		days_between: ["transaction_date", "delivery_date"],
		type: "number",
	},
]);
const col_of = (key) => columns.value.find((c) => c.key === key);
const shown_new = (c) => !c.part_of;
const as = ref("list");
const AS = [
	{ label: __("A list"), value: "list" },
	{ label: __("Grouped"), value: "grouped" },
];
const shown = ref([
	"name",
	"customer",
	"transaction_date",
	"partner_or_direct",
	"days_to_delivery",
	"base_grand_total",
]);
const group = ref("partner_or_direct");
const ctx = computed(() => ({ fields: FIELDS, columns: columns.value }));

// ---- the Columns section's items, per idea
const items = computed(() => {
	const made = columns.value.filter(shown_new);
	if (as.value === "grouped") return made.map((c) => ({ key: c.key, made: true }));
	if (props.idea === "B") {
		const fields = shown.value.filter((k) => !col_of(k)).map((key) => ({ key, made: false }));
		return [...fields, ...made.map((c) => ({ key: c.key, made: true, sub: true }))];
	}
	const listed = shown.value.map((key) => ({ key, made: !!col_of(key) }));
	// a new column not shown in the list still has its item, at the end (A, C)
	const rest = made
		.filter((c) => !shown.value.includes(c.key))
		.map((c) => ({ key: c.key, made: true, hidden: true }));
	return [...listed, ...rest];
});
const label_of = (key) =>
	col_of(key)?.label || SO[key]?.label || (key === "name" ? __("ID") : key);
const icon_of = (key) =>
	col_of(key) ? "lucide-square-function" : key === "name" ? "lucide-hash" : SO[key]?.icon;
function value_text(it) {
	if (!it.made) return "";
	const c = col_of(it.key);
	return it.hidden ? __("not shown") : summary(c, ctx.value, __);
}

// ---- the result
const TYPE = (key) => {
	const c = col_of(key);
	if (c) return c.type === "number" ? "number" : "text";
	if (key === "base_grand_total") return "currency";
	if (SO[key]?.fieldtype === "Date") return "date";
	return "text";
};
const list_columns = computed(() => {
	const keys =
		props.idea === "B"
			? [
					...shown.value.filter((k) => !col_of(k)),
					...columns.value.filter(shown_new).map((c) => c.key),
			  ]
			: shown.value;
	return keys.map((key) => ({
		key,
		label: label_of(key),
		type: TYPE(key),
		...(key === "base_grand_total" ? { currency: "INR" } : {}),
	}));
});
const worked = computed(() =>
	ORDER_ROWS.map((r) => {
		const out = { ...r };
		for (const c of columns.value) out[c.key] = value_of(c.key, r, columns.value, FIELDS);
		return out;
	})
);
const grouped_rows = computed(() => {
	const by = new Map();
	for (const r of worked.value) {
		const k = r[group.value] ?? __("Not set");
		const g = by.get(k) || { name: k, group: k, count: 0, days: 0, n: 0 };
		g.count++;
		const d = r.days_to_delivery;
		if (typeof d === "number") (g.days += d), g.n++;
		by.set(k, g);
	}
	return [...by.values()].map((g) => ({
		...g,
		avg: g.n ? Math.round((g.days / g.n) * 10) / 10 : null,
	}));
});
const grouped_columns = computed(() => [
	{ key: "group", label: label_of(group.value), type: "text" },
	{ key: "count", label: __("Count"), type: "count" },
	...(col_of("days_to_delivery")
		? [{ key: "avg", label: __("Average of Days to delivery"), type: "number" }]
		: []),
]);

// ---- the picker
const open = ref(null); // { anchor, opener, column, start, root }
const editor_level = (title) => ({ kind: "editor", title, editor: "formula" });
function add({ anchor, opener }) {
	if (as.value === "grouped")
		return (open.value = {
			anchor,
			opener,
			column: null,
			root: editor_level(__("New column")),
		});
	const not_shown = Object.keys(SO)
		.filter((k) => !k.includes(".") && !shown.value.includes(k))
		.map((k) => ({ key: k, path: k, label: SO[k].label, icon: SO[k].icon }));
	const hidden_made = columns.value
		.filter((c) => shown_new(c) && !shown.value.includes(c.key))
		.map((c) => ({
			key: c.key,
			path: c.key,
			label: c.label,
			icon: "lucide-square-function",
			hint: __("new column"),
		}));
	const groups = [
		{
			label: __("Make a column"),
			items: [
				{
					key: "__formula",
					label: __("New column from a formula…"),
					icon: "lucide-square-function",
					next: () => editor_level(__("New column")),
				},
			],
		},
	];
	if (props.idea !== "B" && hidden_made.length)
		groups.push({ label: __("New columns"), items: hidden_made });
	groups.push({ label: __("Show a field"), items: not_shown });
	open.value = {
		anchor,
		opener,
		column: null,
		root: { title: __("Columns"), placeholder: __("Add a column…"), groups },
	};
}
function edit(el, it) {
	const anchor = el.closest("section")?.querySelector("[data-section-head]") || el;
	if (!it.made) {
		// a field shown as it is opens on itself; another field picked takes its place
		const fields = Object.keys(SO)
			.filter((k) => !k.includes(".") && (k === it.key || !shown.value.includes(k)))
			.map((k) => ({ key: k, label: SO[k].label, icon: SO[k].icon }));
		if (it.key === "name")
			fields.unshift({ key: "name", label: __("ID"), icon: "lucide-hash" });
		open.value = {
			anchor,
			opener: el,
			column: null,
			swap: it.key,
			current: [it.key],
			root: {
				title: __("Column"),
				placeholder: __("Show instead…"),
				groups: [{ label: __("Fields of Sales Order"), items: fields }],
			},
		};
		return;
	}
	open.value = {
		anchor,
		opener: el,
		column: col_of(it.key),
		root: editor_level(col_of(it.key).label),
	};
}
function try_case(e, c) {
	const anchor = document_section(e.currentTarget);
	open.value = {
		anchor,
		opener: e.currentTarget,
		column: null,
		start: c,
		root: editor_level(__("New column")),
	};
}
const frame = ref(null);
function document_section() {
	return frame.value?.querySelector('[data-section="Columns"] [data-section-head]');
}
function picked({ item, value }) {
	if (value && value.columns) {
		const before = open.value?.column;
		// a column reopened is replaced with the columns that fed it; a new one adds to the rest
		const keep = before
			? columns.value.filter((c) => c.key !== before.key && c.part_of !== before.key)
			: columns.value;
		columns.value = [...keep, ...value.columns];
		if (!before && as.value === "list" && props.idea !== "B")
			shown.value = [...shown.value, value.key];
		return;
	}
	const key = item?.key;
	if (!key || key === "__formula") return;
	// a shown field opened from its item is swapped for the one picked, in its place
	const at = open.value?.swap ? shown.value.indexOf(open.value.swap) : -1;
	if (at >= 0) {
		const l = shown.value.filter((k) => k !== key || k === open.value.swap);
		l[l.indexOf(open.value.swap)] = key;
		shown.value = l;
	} else if (!shown.value.includes(key)) shown.value = [...shown.value, key];
}

// ---- remove: what rests on it is named first (A4)
const asking = ref(null);
const users_of = (key) => {
	const out = [];
	if (as.value === "grouped" && group.value === key) out.push(__("the grouping by it"));
	if (as.value === "grouped" && key === "days_to_delivery")
		out.push(__("Average of Days to delivery"));
	for (const c of columns.value)
		if (c.key !== key && c.part_of !== key && JSON.stringify(c).includes(`"${key}"`))
			out.push(c.label);
	return out;
};
function remove(it) {
	if (!it.made) return (shown.value = shown.value.filter((k) => k !== it.key));
	const users = users_of(it.key);
	if (users.length) return (asking.value = { key: it.key, users });
	drop(it.key);
}
function drop(key) {
	const users = columns.value.filter(
		(c) => c.key !== key && JSON.stringify(c).includes(`"${key}"`)
	);
	const gone = new Set([key, ...users.map((c) => c.key)]);
	columns.value = columns.value.filter((c) => !gone.has(c.key) && !gone.has(c.part_of));
	shown.value = shown.value.filter((k) => !gone.has(k));
	if (gone.has(group.value)) group.value = "status";
	asking.value = null;
}
function move(k, d) {
	if (as.value === "grouped") return;
	const keys = items.value.map((i) => i.key);
	const a = shown.value.indexOf(keys[k]);
	const b = shown.value.indexOf(keys[k + d]);
	if (a < 0 || b < 0) return;
	const l = [...shown.value];
	[l[a], l[b]] = [l[b], l[a]];
	shown.value = l;
}

// a case's formula, opened in the box as the person would write it
const f = (path) => ({ f: path });
const s = (v) => ({ s: v });
const CASES = [
	{
		id: "UR25",
		label: "Domestic or Export",
		tokens: [
			{ fn: "if" },
			{ p: "(" },
			f("customer.territory.parent_territory"),
			{ cmp: "=" },
			s("India"),
			{ p: "," },
			s("Domestic"),
			{ p: "," },
			s("Export"),
			{ p: ")" },
		],
	},
	{
		id: "UR17",
		label: "Tax",
		tokens: [f("base_grand_total"), { op: "-" }, f("base_net_total")],
	},
	{
		id: "UR19",
		label: "First word",
		tokens: [
			{ fn: "lower" },
			{ p: "(" },
			{ fn: "first_word" },
			{ p: "(" },
			f("customer"),
			{ p: ")" },
			{ p: ")" },
		],
	},
	{
		id: "nested",
		label: "Late or on time",
		words: __("a function inside a function"),
		tokens: [
			{ fn: "if" },
			{ p: "(" },
			{ fn: "days_between" },
			{ p: "(" },
			f("transaction_date"),
			{ p: "," },
			f("delivery_date"),
			{ p: ")" },
			{ cmp: ">" },
			{ n: "14" },
			{ p: "," },
			s("Late"),
			{ p: "," },
			s("On time"),
			{ p: ")" },
		],
	},
	{
		id: "two",
		label: "Difference",
		words: __("two currencies, refused"),
		tokens: [f("grand_total"), { op: "-" }, f("base_grand_total")],
	},
];
const row_label = (r) => r.name;
</script>

<template>
	<div ref="frame" class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-gray-6" data-try>
			<span>{{ __("Open the formula of:") }}</span>
			<Button
				v-for="c in CASES"
				:key="c.id"
				size="sm"
				variant="ghost"
				:label="c.words ? `${c.label} (${c.words})` : `${c.id} ${c.label}`"
				@click="(e) => try_case(e, c)"
			/>
		</div>
		<ShellFrame :height="600">
			<template #result>
				<div class="flex items-center gap-2 border-b border-outline-gray-1 px-3 py-2">
					<TabButtons v-model="as" :options="AS" />
					<span class="text-sm text-ink-gray-5">{{
						as === "list"
							? __("Not grouped: one row per order")
							: __("Grouped by {0}", [label_of(group)])
					}}</span>
				</div>
				<ResultList
					v-if="as === 'list'"
					class="min-h-0 flex-1"
					:columns="list_columns"
					:rows="worked"
					locale="en-IN"
				/>
				<ResultList
					v-else
					class="min-h-0 flex-1"
					:columns="grouped_columns"
					:rows="grouped_rows"
					row_key="group"
					locale="en-IN"
				/>
			</template>

			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item
					icon="lucide-file-text"
					:label="__('Sales Order')"
					:value="__('8 rows')"
					:removable="false"
				/>
			</Section>
			<Section
				:title="__('Columns')"
				@add="add"
				:add_label="as === 'list' ? __('Add a column') : __('Add a new column')"
				:adding="!!open && !open.column && !open.swap"
				:count="items.length"
				:empty="
					as === 'grouped'
						? __('No new columns: Group By and Values pick what shows')
						: __('Every field, as Report View shows it')
				"
			>
				<template v-for="(it, k) in items" :key="it.key">
					<span
						v-if="it.sub && !items[k - 1]?.sub"
						class="pt-1 text-xs text-ink-gray-5"
						data-sub
						>{{ __("New columns") }}</span
					>
					<Item
						:icon="icon_of(it.key)"
						:label="label_of(it.key)"
						:value="value_text(it)"
						:active="open?.column?.key === it.key"
						:data-row="`column:${it.key}`"
						@open="(el) => edit(el, it)"
						@remove="remove(it)"
						@move="(d) => move(k, d)"
					/>
				</template>
				<p v-if="as === 'grouped' && items.length" class="text-sm text-ink-gray-5">
					{{
						__(
							"A new column is a field from here on: Group By and Values list it first."
						)
					}}
				</p>
			</Section>
			<div
				v-if="asking"
				class="-mt-1 mb-2 flex flex-col gap-1.5 rounded-4 bg-surface-gray-1 p-2 text-sm text-ink-gray-7"
				role="alert"
			>
				<span>{{
					__("Remove {0} and {1}?", [label_of(asking.key), asking.users.join(", ")])
				}}</span>
				<div class="flex gap-1">
					<Button
						size="sm"
						variant="solid"
						theme="red"
						:label="__('Remove')"
						@click="drop(asking.key)"
					/>
					<Button size="sm" :label="__('Keep')" @click="asking = null" />
				</div>
			</div>
			<Section :title="__('Filters')" :count="0" :empty="__('All orders')" />
			<Section
				:title="__('Group By')"
				:count="as === 'grouped' ? 1 : 0"
				:empty="__('Not grouped: one row per order')"
			>
				<Item
					v-if="as === 'grouped'"
					:icon="col_of(group) ? 'lucide-square-function' : 'lucide-list'"
					:label="label_of(group)"
					:removable="false"
				/>
			</Section>
			<Section
				v-if="as === 'grouped'"
				:title="__('Values')"
				:count="col_of('days_to_delivery') ? 2 : 1"
			>
				<Item icon="lucide-sigma" :label="__('Count')" :removable="false" />
				<Item
					v-if="col_of('days_to_delivery')"
					icon="lucide-square-function"
					:label="__('Average of Days to delivery')"
					:removable="false"
				/>
			</Section>

			<template #chart_tab>
				<p class="py-3 text-sm text-ink-gray-5">{{ __("The chart's own settings.") }}</p>
			</template>
		</ShellFrame>

		<PickerPopover
			v-if="open"
			:key="(open.column?.key || '') + (open.start?.id || '')"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="open.current || []"
			@pick="picked"
			@close="open = null"
		>
			<template #editor="{ done, pick_field }">
				<RowFormulaBox
					:column="open.column"
					:start="open.start"
					:columns="columns"
					:fields="FIELDS"
					:rows="ORDER_ROWS"
					:row_label="row_label"
					:nest="idea === 'A'"
					:conditions="idea === 'C'"
					:pick_field="pick_field"
					:done="done"
				/>
			</template>
		</PickerPopover>
	</div>
</template>
