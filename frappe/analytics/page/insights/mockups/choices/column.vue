<script setup>
// Choice 10: a new column (spec part 1), on Sales Order (UR18 "Partner or Direct", UR16 "Days to
// delivery"; UR25 and UR17's columns are one + away). The panel works: a new column can be made,
// reopened, changed, and used as a group, a filter or a value, and the result is worked out
// on eight sample orders.
//   A  a section of its own, New columns; each kind is a step of the picker
//   B  made where it is used: "New column…" at the foot of each picker; no section
//   C  a formula box, as Insights has: a dialog with an expression, a name and a type
import { computed, nextTick, reactive, ref } from "vue";
import { Button, Dialog, Select, TextInput, Textarea } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import {
	CASE_COLUMNS,
	KIND,
	as_field,
	blank,
	compute,
	fields_level,
	is_number,
	kinds_level,
	summary,
	value_of,
} from "../columns.js";
import { ORDER_ROWS, SO } from "../sample_next.js";
import Condition from "../kit/condition.vue";
import ColumnEditor from "../kit/column_editor.vue";
import Frame from "../kit/frame.vue";
import ItemRow from "../kit/item_row.vue";
import PickerPopover from "../kit/picker_popover.vue";
import ResultTable from "../kit/result_table.vue";
import Section from "../kit/section.vue";

const props = defineProps({ idea: { type: String, required: true } });

const copy = (x) => JSON.parse(JSON.stringify(x));
const state = reactive({
	columns: [copy(CASE_COLUMNS.partner), copy(CASE_COLUMNS.days)],
	filters: [],
	group: "partner_or_direct",
	values: [{ agg: "count" }, { agg: "avg", path: "days_to_delivery" }],
});
// C keeps each column's text as the person typed it
const EXPR = reactive({
	partner_or_direct: "coalesce(sales_partner, 'Direct')",
	days_to_delivery: "date_diff(delivery_date, transaction_date)",
});

const col_of = (key) => state.columns.find((c) => c.key === key);
function field_of(key) {
	const c = col_of(key);
	return c ? as_field(c) : SO[key];
}

// ---- the result, worked out on the sample orders
const AGG = { count: __("Count"), avg: __("Average of"), sum: __("Sum of") };
const value_label = (v) =>
	v.agg === "count" ? AGG.count : `${AGG[v.agg]} ${field_of(v.path)?.label}`;
const filtered = computed(() =>
	ORDER_ROWS.filter((r) =>
		state.filters.every((fl) => {
			const v = value_of(fl.path, r, state.columns);
			const c = fl.value;
			if (Array.isArray(c)) return !c.length || c.includes(v);
			if (c?.not) return !c.values.includes(v);
			if (c?.op) {
				const n = Number(c.value);
				return {
					">": v > n,
					"<": v < n,
					">=": v >= n,
					"<=": v <= n,
					"=": v == n,
					"!=": v != n,
				}[c.op];
			}
			return true;
		})
	)
);
const result = computed(() => {
	const rows = filtered.value;
	const fmt = (n) =>
		Number.isInteger(n)
			? n.toLocaleString("en-IN")
			: n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
	const values = (state.values.length ? state.values : [{ agg: "count" }]).map((v, k) => ({
		key: "v" + k,
		label: value_label(v),
		align: "right",
		v,
	}));
	const agg = (list, v) => {
		if (v.agg === "count") return list.length;
		const nums = list
			.map((r) => value_of(v.path, r, state.columns))
			.filter((x) => x !== "")
			.map(Number);
		if (!nums.length) return "";
		const s = nums.reduce((a, b) => a + b, 0);
		return v.agg === "sum" ? s : s / nums.length;
	};
	if (!state.group) {
		const cols = [
			{ key: "name", label: __("Sales Order") },
			{ key: "customer", label: __("Customer") },
			...state.columns.map((c) => ({
				key: c.key,
				label: c.label,
				icon: KIND[c.kind].icon,
				align:
					typeof compute(c, rows[0] || {}, state.columns) === "number"
						? "right"
						: undefined,
			})),
		];
		return {
			columns: cols,
			rows: rows.map((r) => ({
				...r,
				...Object.fromEntries(
					state.columns.map((c) => [c.key, compute(c, r, state.columns)])
				),
			})),
		};
	}
	const groups = new Map();
	for (const r of rows) {
		const g = value_of(state.group, r, state.columns);
		if (!groups.has(g)) groups.set(g, []);
		groups.get(g).push(r);
	}
	return {
		columns: [
			{
				key: "g",
				label: field_of(state.group)?.label,
				icon: col_of(state.group) ? KIND[col_of(state.group).kind].icon : undefined,
			},
			...values,
		],
		rows: [...groups.entries()]
			.map(([g, list]) => ({
				g,
				...Object.fromEntries(values.map((x) => [x.key, agg(list, x.v)])),
			}))
			.sort((a, b) => b.v0 - a.v0)
			.map((r) => ({
				...r,
				...Object.fromEntries(
					values.map((x) => [x.key, r[x.key] === "" ? "" : fmt(r[x.key])])
				),
			})),
	};
});

// ---- the open picker: { anchor, section, item?, root, current, depth, value }
const open = ref(null);
const editor_of = (kind) => ({ title: KIND[kind].title, editor: "column", kind });
const make = props.idea === "B" ? () => kinds_level(editor_of) : null;

function roots(section) {
	const columns = state.columns;
	if (section === "columns") return kinds_level(editor_of);
	if (section === "group")
		return fields_level({
			title: __("Group by"),
			placeholder: __("Group by…"),
			accept: (f) => f && !is_number(f),
			columns,
			make,
		});
	if (section === "filters")
		return fields_level({
			title: __("Filter by"),
			placeholder: __("Filter by…"),
			accept: (f) => !!f,
			columns,
			make,
			then: (f) => ({ title: f.label, editor: "condition", field: f }),
		});
	// values: an aggregate, then a number field or a number column
	const of = (agg) => () =>
		fields_level({
			title: AGG[agg],
			placeholder: __("Search number fields"),
			accept: is_number,
			columns,
			make,
		});
	return {
		title: __("Values"),
		placeholder: __("Count, sum or average…"),
		groups: [
			{
				label: __("Of Sales Order"),
				items: [
					{ key: "count", label: __("Count"), icon: "lucide-hash" },
					{ key: "sum", label: __("Sum of…"), icon: "lucide-sigma", next: of("sum") },
					{
						key: "avg",
						label: __("Average of…"),
						icon: "lucide-divide",
						next: of("avg"),
					},
				],
			},
		],
	};
}
function show(section, anchor, item = null, extra = {}) {
	if (open.value?.anchor === anchor && !extra.force) return (open.value = null);
	open.value = {
		anchor,
		section,
		item,
		root: roots(section),
		current: [],
		depth: 0,
		value: null,
		...extra,
	};
}
// a click on an existing item opens it as it is now (A1)
function open_column(c, anchor) {
	if (props.idea === "C") return open_dialog(c);
	show("columns", anchor, c, { current: [c.kind], depth: 1 });
}
function open_group(anchor) {
	const c = col_of(state.group);
	// B: the group is the column; it opens on the column's own editor, Back to the kinds
	if (props.idea === "B" && c)
		return show("columns", anchor, c, { current: [c.kind], depth: 1, then: "group" });
	show("group", anchor, "group", { current: [state.group] });
}
function open_value(v, anchor) {
	const c = col_of(v.path);
	if (props.idea === "B" && c)
		return show("columns", anchor, c, { current: [c.kind], depth: 1 });
	show("values", anchor, v, {
		current: v.agg === "count" ? ["count"] : [v.agg, v.path],
		depth: 0,
	});
}
function open_filter(fl, anchor) {
	show("filters", anchor, fl, { current: [fl.path], depth: 1, value: fl.value });
}

function save_column(col) {
	const k = state.columns.findIndex((c) => c.key === col.key);
	if (k >= 0) state.columns.splice(k, 1, col);
	else state.columns.push(col);
	return col;
}
function on_pick({ value, path }) {
	const o = open.value;
	if (!o) return;
	const last = path[path.length - 1];
	// a column made or changed in the editor step
	if (value && value.kind && value.key) {
		const col = save_column(value);
		if (o.section === "group" || o.then === "group") state.group = col.key;
		else if (o.section === "values") {
			const v = { agg: path[0]?.key === "sum" ? "sum" : "avg", path: col.key };
			if (o.item && o.item !== "group" && !o.item.path) Object.assign(o.item, v);
			else if (!o.item) state.values.push(v);
		} else if (o.section === "filters") {
			// B: a column made from Filters goes on to its condition
			const anchor = o.anchor;
			nextTick(() =>
				show("filters", anchor, null, { current: [col.key], depth: 1, force: true })
			);
		}
		return;
	}
	if (o.section === "group") state.group = last.key;
	else if (o.section === "values") {
		const v =
			path[0].key === "count" ? { agg: "count" } : { agg: path[0].key, path: last.key };
		if (o.item) Object.assign(o.item, v);
		else state.values.push(v);
	} else if (o.section === "filters") {
		const fl = { path: path[0].key === "make" ? last.key : last.key, value };
		if (o.item) Object.assign(o.item, fl);
		else state.filters.push(fl);
	}
}

// ---- removing a column something rests on asks first (A4)
const asking = ref(null);
function uses(key) {
	const out = [];
	if (state.group === key) out.push(__("the grouping"));
	if (state.values.some((v) => v.path === key)) out.push(__("a value"));
	if (state.filters.some((f) => f.path === key)) out.push(__("a filter"));
	if (state.columns.some((c) => c.key !== key && JSON.stringify(c).includes('"' + key + '"')))
		out.push(__("another column"));
	return out;
}
function remove_column(c) {
	if (uses(c.key).length) return (asking.value = c);
	state.columns.splice(state.columns.indexOf(c), 1);
}
function confirm_remove() {
	const key = asking.value.key;
	state.columns = state.columns.filter((c) => c.key !== key);
	if (state.group === key) state.group = null;
	state.values = state.values.filter((v) => v.path !== key);
	state.filters = state.filters.filter((f) => f.path !== key);
	asking.value = null;
}

const OPW = {
	">": __("more than"),
	"<": __("less than"),
	">=": __("at least"),
	"<=": __("at most"),
	"=": __("equals"),
	"!=": __("is not"),
};
function filter_text(fl) {
	const v = fl.value;
	if (Array.isArray(v))
		return v.length > 2 ? __("{0}, {1} +{2}", [v[0], v[1], v.length - 2]) : v.join(", ");
	if (v?.not) return __("not {0}", [v.values.join(", ")]);
	if (v?.op) return `${OPW[v.op] || v.op} ${Number(v.value).toLocaleString("en-IN")}`;
	return "";
}

// ---- C: the formula box
const dialog = ref(null); // { key?, text, label, type }
function open_dialog(c = null) {
	dialog.value = c
		? {
				key: c.key,
				text: EXPR[c.key] || "",
				label: c.label,
				type: as_field(c).fieldtype === "Data" ? "Text" : "Number",
		  }
		: { key: null, text: "", label: "", type: "Text" };
	// the dialog's own focus lands on Close; typing starts in the formula
	setTimeout(
		() =>
			document
				.querySelector("[data-formula-dialog] textarea")
				?.focus({ preventScroll: true }),
		50
	);
}
const TYPES = [
	{ label: __("Text"), value: "Text" },
	{ label: __("Number"), value: "Number" },
	{ label: __("Date"), value: "Date" },
];
// the formula's few shapes, read back into a column; anything else is not understood
const FIELD_NAMES = Object.keys(SO);
function parse(text) {
	const t = text.trim();
	if (!t) return { error: "" };
	const known = (n) => FIELD_NAMES.includes(n) || state.columns.some((c) => c.key === n);
	const names = [...t.replace(/'[^']*'/g, "").matchAll(/[a-z_][a-z_.]*(?=\s*[^a-z_.(]|$)/g)].map(
		(m) => m[0]
	);
	const unknown = names.find((n) => !known(n) && !["and", "or"].includes(n));
	if (unknown) return { error: __("Unknown field: {0}", [unknown]) };
	let m;
	if ((m = t.match(/^coalesce\((.+?),\s*'([^']*)'\)$/)))
		return { col: { kind: "first", paths: m[1].split(",").map((x) => x.trim()), else: m[2] } };
	if ((m = t.match(/^date_diff\(\s*([a-z_.]+)\s*,\s*([a-z_.]+)\s*\)$/)))
		return { col: { kind: "days", from: m[2], to: m[1] } };
	if ((m = t.match(/^if\(\s*([a-z_.]+)\s*==\s*'([^']*)'\s*,\s*'([^']*)'\s*,\s*'([^']*)'\s*\)$/)))
		return {
			col: {
				kind: "if",
				branches: [{ when: { path: m[1], value: [m[2]] }, then: m[3] }],
				else: m[4],
			},
		};
	if ((m = t.match(/^([a-z_.]+)((\s*[-+*/]\s*[a-z_.0-9]+)+)$/))) {
		const terms = [{ path: m[1] }];
		for (const x of m[2].matchAll(/([-+*/])\s*([a-z_.0-9]+)/g))
			terms.push(isNaN(x[2]) ? { op: x[1], path: x[2] } : { op: x[1], number: x[2] });
		return { col: { kind: "arith", terms } };
	}
	if ((m = t.match(/^(lower|upper)\(\s*([a-z_.]+)\s*\)$/)))
		return { col: { kind: "text", path: m[2], take: "whole", case: m[1] } };
	const fn = t.match(/^([a-z_]+)\(/);
	if (fn && !["coalesce", "date_diff", "if", "lower", "upper"].includes(fn[1]))
		return { error: __("Unknown function: {0}", [fn[1]]) };
	return { error: __("Cannot read this formula. Check the brackets and the quotes.") };
}
const parsed = computed(() => (dialog.value ? parse(dialog.value.text) : {}));
const dialog_preview = computed(() => {
	const c = parsed.value.col;
	if (!c) return [];
	return ORDER_ROWS.slice(0, 4).map((r) => ({
		name: r.name.replace("SAL-ORD-2026-", "SO-"),
		value: compute(c, r, state.columns),
	}));
});
const FUNCTIONS = [
	["coalesce(a, 'x')", __("first set")],
	["date_diff(b, a)", __("days")],
	["if(a == 'x', 'y', 'z')", __("a label")],
	["lower(a)", __("letters")],
	["a - b * 2", __("arithmetic")],
];
const textarea = ref(null);
function insert(name) {
	dialog.value.text =
		(dialog.value.text ? dialog.value.text.replace(/\s*$/, "") + " " : "") + name;
}
function save_dialog() {
	const d = dialog.value;
	const c = parsed.value.col;
	if (!c || !d.label.trim()) return;
	const key =
		d.key ||
		d.label
			.trim()
			.toLowerCase()
			.replace(/[^a-z0-9]+/g, "_");
	save_column({ key, label: d.label.trim(), ...c });
	EXPR[key] = d.text.trim();
	dialog.value = null;
}
const expr_fields = computed(() => [
	...state.columns.map((c) => ({ name: c.key, label: c.label })),
	...[
		"sales_partner",
		"transaction_date",
		"delivery_date",
		"customer",
		"customer.territory.parent_territory",
		"base_grand_total",
		"base_net_total",
		"status",
	].map((n) => ({ name: n, label: SO[n].label })),
]);
</script>

<template>
	<Frame :height="600" :result_width="440">
		<template #result>
			<div class="flex h-full flex-col p-3">
				<ResultTable
					class="min-h-0 flex-1 rounded-4 border border-outline-gray-1"
					:caption="
						state.group
							? __('Sales Orders by {0} · a sample of 8', [
									field_of(state.group)?.label,
							  ])
							: __('Sales Orders · a sample of 8, with the new columns')
					"
					:columns="result.columns"
					:rows="result.rows"
				/>
			</div>
		</template>

		<Section :title="__('Source')" add="none">
			<ItemRow
				icon="lucide-file-text"
				:label="__('Sales Order')"
				:value="__('1,495 rows')"
				:removable="false"
			/>
		</Section>

		<!-- A and C: the new columns have a section of their own -->
		<Section
			v-if="idea !== 'B'"
			:title="__('New columns')"
			:add_label="__('Add a new column')"
			:adding="open?.section === 'columns' && !open.item"
			@add="(el) => (idea === 'C' ? open_dialog() : show('columns', el))"
		>
			<template v-if="state.columns.length">
				<template v-for="c in state.columns" :key="c.key">
					<ItemRow
						:icon="KIND[c.kind].icon"
						:label="c.label"
						:value="summary(c)"
						:active="open?.item === c || dialog?.key === c.key"
						@open="(el) => open_column(c, el)"
						@remove="remove_column(c)"
					/>
					<div
						v-if="asking === c"
						class="flex flex-col gap-2 rounded-4 border border-outline-gray-2 p-2 text-sm"
						data-asking
					>
						<span class="text-ink-gray-8">{{
							__("Remove {0}? It is used by {1}, which goes with it.", [
								c.label,
								uses(c.key).join(__(" and ")),
							])
						}}</span>
						<div class="flex justify-end gap-2">
							<Button size="sm" :label="__('Keep')" @click="asking = null" />
							<Button
								size="sm"
								variant="solid"
								theme="red"
								:label="__('Remove')"
								@click="confirm_remove"
							/>
						</div>
					</div>
				</template>
			</template>
			<p v-else class="text-sm text-ink-gray-5">
				{{ __("None: only Sales Order's own fields") }}
			</p>
		</Section>

		<Section
			:title="__('Filters')"
			:adding="open?.section === 'filters' && !open.item"
			@add="(el) => show('filters', el)"
		>
			<template v-if="state.filters.length">
				<ItemRow
					v-for="(fl, k) in state.filters"
					:key="k"
					:icon="field_of(fl.path)?.icon"
					:label="field_of(fl.path)?.label"
					:value="filter_text(fl)"
					:active="open?.item === fl"
					@open="(el) => open_filter(fl, el)"
					@remove="state.filters.splice(k, 1)"
				/>
			</template>
			<p v-else class="text-sm text-ink-gray-5">{{ __("All sales orders") }}</p>
		</Section>

		<Section
			:title="__('Group By')"
			:adding="open?.section === 'group' && !open.item"
			@add="(el) => show('group', el)"
		>
			<ItemRow
				v-if="state.group"
				:icon="field_of(state.group)?.icon"
				:label="field_of(state.group)?.label"
				:value="idea === 'B' && col_of(state.group) ? summary(col_of(state.group)) : ''"
				:active="open?.item === 'group' || open?.then === 'group'"
				@open="open_group"
				@remove="state.group = null"
			/>
			<p v-else class="text-sm text-ink-gray-5">
				{{ __("Not grouped: one row per order") }}
			</p>
		</Section>

		<Section
			:title="__('Values')"
			:adding="open?.section === 'values' && !open.item"
			@add="(el) => show('values', el)"
		>
			<p v-if="!state.values.length" class="text-sm text-ink-gray-5">
				{{ __("Count of orders") }}
			</p>
			<ItemRow
				v-for="(v, k) in state.values"
				:key="k"
				:icon="v.agg === 'count' ? 'lucide-hash' : 'lucide-sigma'"
				:label="value_label(v)"
				:value="idea === 'B' && col_of(v.path) ? summary(col_of(v.path)) : ''"
				:active="open?.item === v"
				@open="(el) => open_value(v, el)"
				@remove="state.values.splice(k, 1)"
			/>
		</Section>
		<p v-if="idea === 'B'" class="pb-3 text-sm text-ink-gray-5">
			{{
				__(
					"A new column is made from any picker: New column… at its foot. It is listed with the fields from then on."
				)
			}}
		</p>

		<PickerPopover
			v-if="open"
			:key="
				open.section +
				(open.item?.key || open.item?.path || open.item || 'new') +
				open.depth +
				(open.current || []).join()
			"
			:anchor="open.anchor"
			:width="
				open.section === 'columns' ||
				open.root.groups?.some((g) => g.items.some((i) => i.key === 'make'))
					? 320
					: 272
			"
			:root="open.root"
			:current="open.current"
			:value="open.value"
			:open_depth="open.depth"
			@pick="on_pick"
			@close="open = null"
		>
			<template #editor="{ level, done }">
				<Condition
					v-if="level.editor === 'condition'"
					:field="level.field"
					:value="open.value"
					@done="done"
				/>
				<ColumnEditor
					v-else
					:level="level"
					:column="
						open.item?.kind === level.kind
							? open.item
							: {
									...blank(level.kind),
									...(open.item?.key
										? { key: open.item.key, label: open.item.label }
										: {}),
							  }
					"
					:columns="state.columns"
					:is_new="!open.item?.key"
					:note="
						open.item?.key && uses(open.item.key).length
							? __('Used by {0}', [uses(open.item.key).join(__(' and '))])
							: ''
					"
					@done="done"
				/>
			</template>
		</PickerPopover>

		<!-- C: Insights' way, a dialog with a formula -->
		<Dialog
			v-if="idea === 'C'"
			:open="!!dialog"
			:title="dialog?.key ? __('Edit column') : __('New column')"
			size="2xl"
			@update:open="(v) => !v && (dialog = null)"
		>
			<div v-if="dialog" class="flex flex-col gap-3" data-formula-dialog>
				<div class="grid grid-cols-[1fr_16rem] gap-3">
					<div class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Formula") }}</span>
						<Textarea
							ref="textarea"
							v-model="dialog.text"
							:rows="6"
							class="font-mono"
							:placeholder="__('e.g. coalesce(sales_partner, \'Direct\')')"
						/>
						<span
							class="min-h-5 text-sm"
							:class="parsed.error ? 'text-ink-red-7' : 'text-ink-gray-5'"
						>
							{{
								parsed.error ||
								(parsed.col
									? __("Reads as: {0}", [KIND[parsed.col.kind].label])
									: __("Type a formula, or click a field to add it."))
							}}
						</span>
					</div>
					<div class="flex min-h-0 flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Fields") }}</span>
						<div
							class="flex max-h-36 flex-col overflow-y-auto rounded-4 border border-outline-gray-1 p-1"
						>
							<button
								v-for="x in expr_fields"
								:key="x.name"
								type="button"
								class="flex h-6 items-center justify-between gap-2 rounded-3 px-1.5 text-left text-sm hover:bg-surface-gray-2"
								@click="insert(x.name)"
							>
								<span class="truncate font-mono text-ink-gray-8">{{
									x.name
								}}</span>
							</button>
						</div>
						<span class="text-xs text-ink-gray-5">{{ __("Functions") }}</span>
						<div class="flex flex-col gap-0.5 text-sm">
							<div
								v-for="[f, w] in FUNCTIONS"
								:key="f"
								class="flex justify-between gap-2"
							>
								<span class="truncate font-mono text-ink-gray-7">{{ f }}</span>
								<span class="shrink-0 text-ink-gray-5">{{ w }}</span>
							</div>
						</div>
					</div>
				</div>
				<div class="grid grid-cols-2 gap-3">
					<label class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Column name") }}</span>
						<TextInput v-model="dialog.label" :placeholder="__('Name the column')" />
					</label>
					<label class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Column type") }}</span>
						<Select v-model="dialog.type" :options="TYPES" />
					</label>
				</div>
				<div
					v-if="dialog_preview.length"
					class="flex flex-col gap-1 rounded-4 bg-surface-gray-1 px-2 py-1.5"
				>
					<span class="text-xs text-ink-gray-5">{{ __("On four orders") }}</span>
					<div
						v-for="p in dialog_preview"
						:key="p.name"
						class="flex h-5 items-center justify-between text-sm"
					>
						<span class="text-ink-gray-5">{{ p.name }}</span>
						<span
							:class="p.value === '' ? 'italic text-ink-gray-4' : 'text-ink-gray-8'"
							>{{ p.value === "" ? __("empty") : p.value }}</span
						>
					</div>
				</div>
			</div>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button :label="__('Cancel')" @click="dialog = null" />
					<Button
						variant="solid"
						:label="dialog?.key ? __('Apply') : __('Add column')"
						:disabled="!parsed.col || !dialog?.label.trim()"
						@click="save_dialog"
					/>
				</div>
			</template>
		</Dialog>
	</Frame>
</template>
