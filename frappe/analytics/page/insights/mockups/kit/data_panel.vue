<script setup>
// The Data tab of the builder as a working mockup: Source, Filters, Group By and Values, each
// item in the shape `shape`, each picker opened as `picker` says. Everything is in memory and
// starts from `start`; nothing is saved.
//   shape   line | stacked | sentence           (choice 1)
//   picker  steps-below | steps-beside | combobox (choice 2)
//   add     head | foot                          (where a section's add control sits)
import { computed, reactive, ref } from "vue";
import { Button, Combobox, Popover } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { filter_root, group_root, source_root, value_root } from "../levels.js";
import { SALES_INVOICE_FIELDS } from "../sample.js";
import Condition from "./condition.vue";
import ItemRow from "./item_row.vue";
import PickerPopover from "./picker_popover.vue";
import Section from "./section.vue";

const props = defineProps({
	shape: { type: String, default: "line" },
	picker: { type: String, default: "steps-below" },
	add: { type: String, default: "head" },
	start: { type: String, default: "grouped" }, // grouped | filters | empty
	sections: { type: Array, default: () => ["source", "filters", "group", "values"] },
});

const F = Object.fromEntries(SALES_INVOICE_FIELDS.map((f) => [f.fieldname, f]));
let next_id = 1;
const item = (kind, field, value) => ({ id: next_id++, kind, field, value });

const START = {
	grouped: {
		filters: [
			item("filter", F.posting_date, "This year"),
			item("filter", F.status, ["Unpaid", "Overdue"]),
			item("filter", F.grand_total, { op: ">", value: "300000" }),
		],
		group: [item("group", F.posting_date, "Month"), item("group", F.territory, null)],
		values: [
			item("value", null, { agg: "count" }),
			item("value", F.grand_total, { agg: "sum" }),
		],
	},
	filters: {
		filters: [
			item("filter", F.posting_date, "This year"),
			item("filter", F.customer, [
				"Agra Builders",
				"Konark Facility Services",
				"Sunrise Cables",
			]),
			item("filter", F.status, ["Unpaid"]),
			item("filter", F.grand_total, { op: "between", value: "100000", to: "500000" }),
		],
		group: [item("group", F.customer_group, null)],
		values: [item("value", null, { agg: "count" })],
	},
	empty: { filters: [], group: [], values: [] },
};
const state = reactive(JSON.parse(JSON.stringify(START[props.start])));

const AGG = {
	count: "Count",
	sum: "Sum of",
	avg: "Average of",
	min: "Minimum of",
	max: "Maximum of",
	distinct: "Unique count of",
};
// the operator in the same words as the condition step (grammar P6)
const OP = {
	"=": __("equals"),
	"!=": __("is not"),
	">": __("more than"),
	">=": __("at least"),
	"<": __("less than"),
	"<=": __("at most"),
};
const num = (v) => Number(v).toLocaleString("en-IN");

function value_text(it) {
	if (it.kind === "filter") {
		const v = it.value;
		if (Array.isArray(v)) {
			if (!v.length) return __("any");
			return v.length > 2 ? __("{0}, {1} +{2}", [v[0], v[1], v.length - 2]) : v.join(", ");
		}
		if (v?.not) {
			const l = v.values;
			return l.length > 2
				? __("not {0}, {1} +{2}", [l[0], l[1], l.length - 2])
				: __("not {0}", [l.join(", ")]);
		}
		if (v && typeof v === "object")
			return v.op === "between"
				? __("between {0} and {1}", [num(v.value), num(v.to)])
				: `${OP[v.op]} ${num(v.value)}`;
		return v;
	}
	if (it.kind === "group") return it.value || "";
	return "";
}
function label_text(it) {
	if (it.kind === "value")
		return it.value.agg === "count"
			? __("Count")
			: `${__(AGG[it.value.agg])} ${it.field.label}`;
	return it.field.label;
}
function words(it) {
	if (it.kind === "filter") {
		const v = it.value;
		if (v?.not)
			return [
				{ text: it.field.label, chip: true, part: "field" },
				{ text: v.values.length > 1 ? __("is not one of") : __("is not") },
				{ text: v.values.join(", "), chip: true, part: "value" },
			];
		const verb = Array.isArray(v)
			? v.length > 1
				? __("is one of")
				: __("is")
			: typeof v === "object"
			? ""
			: __("in");
		return [
			{ text: it.field.label, chip: true, part: "field" },
			{ text: verb },
			{ text: value_text(it), chip: true, part: "value" },
		];
	}
	if (it.kind === "group") {
		const w = [{ text: __("by") }, { text: it.field.label, chip: true, part: "field" }];
		if (it.value) w.push({ text: __("per") }, { text: it.value, chip: true, part: "value" });
		return w;
	}
	if (it.value.agg === "count")
		return [{ text: __("Count"), chip: true, part: "agg" }, { text: __("of invoices") }];
	return [
		{ text: __(AGG[it.value.agg]), chip: true, part: "agg" },
		{ text: it.field.label, chip: true, part: "field" },
	];
}
function stacked_label(it) {
	if (it.kind === "value") return it.value.agg === "count" ? __("Count") : __(AGG[it.value.agg]);
	return it.field.label;
}
function stacked_value(it) {
	if (it.kind === "value") return it.value.agg === "count" ? __("Invoices") : it.field.label;
	if (it.kind === "group") return it.value ? `${it.field.label} · ${it.value}` : it.field.label;
	return value_text(it);
}

// the open picker: { anchor, section, item?, root, current, value }
const open = ref(null);
const ROOTS = { filters: filter_root, group: group_root, values: value_root, source: source_root };

function current_path(it) {
	if (!it) return [];
	if (it.kind === "filter") return [it.field.fieldname];
	if (it.kind === "group") return [it.field.fieldname, it.value].filter(Boolean);
	return it.value.agg === "count" ? ["count"] : [it.value.agg, it.field.fieldname];
}
function open_item(section, it, anchor, part = null) {
	if (open.value?.item === it) return (open.value = null);
	// an existing filter opens on its condition; anything else on its field, marked
	// a sentence's field chip opens on the field
	const depth = section === "filters" && part !== "field" ? 1 : 0;
	open.value = {
		anchor,
		section,
		item: it,
		root: ROOTS[section](),
		current: current_path(it),
		value: it?.value,
		depth,
	};
}
function open_add(section, anchor) {
	if (open.value?.anchor === anchor) return (open.value = null);
	open.value = { anchor, section, item: null, root: ROOTS[section](), current: [], value: null };
}
// the Source opens on the DocType it reads, marked, as any other item (A1)
function open_source(anchor) {
	if (open.value?.anchor === anchor) return (open.value = null);
	const root = source_root();
	open.value = {
		anchor,
		section: "source",
		item: null,
		root,
		current: ["Sales Invoice"],
		value: null,
	};
}
function on_pick({ item: picked, value, path }) {
	const o = open.value;
	if (!o) return;
	const list = state[o.section];
	if (o.section === "source") return;
	const field_of = (p) => p.field || F[p.key];
	let next;
	if (o.section === "filters") next = { kind: "filter", field: field_of(path[0]), value };
	else if (o.section === "group")
		next = { kind: "group", field: field_of(path[0]), value: path[1]?.label || null };
	else {
		const agg = path[0].key;
		if (agg.startsWith("metric:"))
			next = { kind: "value", field: { label: path[0].label }, value: { agg: "metric" } };
		else
			next = {
				kind: "value",
				field: agg === "count" ? null : field_of(path[1]),
				value: { agg },
			};
	}
	if (o.item) Object.assign(o.item, next);
	else list.push({ id: next_id++, ...next });
}
function remove(section, it) {
	const list = state[section];
	list.splice(list.indexOf(it), 1);
}
function move(section, it, by) {
	const list = state[section];
	const k = list.indexOf(it);
	const j = k + by;
	if (j < 0 || j >= list.length) return;
	list.splice(k, 1);
	list.splice(j, 0, it);
}
AGG.metric = "";

const SECTION = {
	filters: { title: __("Filters"), add: __("Add a filter"), empty: __("All invoices") },
	group: {
		title: __("Group By"),
		add: __("Add a grouping"),
		empty: __("Not grouped: one row per invoice"),
	},
	values: { title: __("Values"), add: __("Add a value"), empty: __("Count of invoices") },
};
const shown_sections = computed(() => props.sections.filter((s) => s !== "source"));

// frappe-ui's Combobox as it is (choice 2, idea A): a field, then the condition under it
const combo_options = computed(() => [
	{
		group: __("Often used"),
		options: SALES_INVOICE_FIELDS.filter((f) => f.common).map((f) => ({
			label: f.label,
			value: f.fieldname,
			icon: f.icon,
		})),
	},
	{
		group: __("All fields"),
		options: SALES_INVOICE_FIELDS.filter((f) => !f.common).map((f) => ({
			label: f.label,
			value: f.fieldname,
			icon: f.icon,
		})),
	},
]);
const combo_field = ref(null);
function combo_open(section, it, anchor) {
	if (open.value?.anchor === anchor) return (open.value = null);
	combo_field.value = it?.field?.fieldname || null;
	open.value = { anchor, section, item: it, value: it?.value };
}
function combo_done(value) {
	const o = open.value;
	const f = F[combo_field.value];
	if (!f) return;
	const next =
		o.section === "filters"
			? { kind: "filter", field: f, value }
			: o.section === "group"
			? { kind: "group", field: f, value: null }
			: { kind: "value", field: f, value: { agg: "sum" } };
	if (o.item) Object.assign(o.item, next);
	else state[o.section].push({ id: next_id++, ...next });
	open.value = null;
}
function on_open(section, it, anchor, part) {
	if (props.picker === "combobox") return combo_open(section, it, anchor);
	open_item(section, it, anchor, part);
}
function on_add(section, anchor) {
	if (props.picker === "combobox") return combo_open(section, null, anchor);
	open_add(section, anchor);
}
</script>

<template>
	<div class="flex flex-col">
		<Section v-if="sections.includes('source')" :title="__('Source')" add="none">
			<ItemRow
				:shape="shape === 'sentence' ? 'line' : shape"
				icon="lucide-file-text"
				:label="shape === 'stacked' ? __('DocType') : __('Sales Invoice')"
				:value="shape === 'stacked' ? __('Sales Invoice') : __('1,688 rows')"
				:removable="false"
				:active="open?.section === 'source'"
				@open="(el) => (picker === 'combobox' ? null : open_source(el))"
			/>
		</Section>
		<Section
			v-for="s in shown_sections"
			:key="s"
			:title="SECTION[s].title"
			:add="add"
			:add_label="SECTION[s].add"
			:adding="open && !open.item && open.section === s"
			@add="(el) => on_add(s, el)"
		>
			<template v-if="state[s].length">
				<ItemRow
					v-for="it in state[s]"
					:key="it.id"
					:shape="shape"
					:icon="
						it.kind === 'value'
							? it.value.agg === 'metric'
								? 'lucide-badge-check'
								: 'lucide-sigma'
							: it.field.icon
					"
					:label="shape === 'stacked' ? stacked_label(it) : label_text(it)"
					:value="shape === 'stacked' ? stacked_value(it) : value_text(it)"
					:words="words(it)"
					:active="open?.item === it"
					@open="(el, part) => on_open(s, it, el, part)"
					@remove="remove(s, it)"
					@move="(by) => move(s, it, by)"
				/>
			</template>
			<p v-else class="text-sm text-ink-gray-5">{{ SECTION[s].empty }}</p>
		</Section>

		<PickerPopover
			v-if="open && picker !== 'combobox'"
			:key="open.anchor && open.section + (open.item?.id || 'new')"
			:anchor="open.anchor"
			:placement="picker === 'steps-beside' ? 'beside' : 'below'"
			:root="open.root"
			:current="open.current"
			:value="open.value"
			:open_depth="open.depth || 0"
			@pick="on_pick"
			@close="open = null"
		/>

		<Popover
			v-if="open && picker === 'combobox'"
			:open="true"
			trigger="manual"
			:reference="open.anchor"
			side="bottom"
			align="start"
			@update:open="(v) => !v && (open = null)"
		>
			<template #trigger><span class="hidden" /></template>
			<div class="flex w-[272px] flex-col gap-2 p-2">
				<Combobox
					v-model="combo_field"
					:label="__('Field')"
					:options="combo_options"
					:placeholder="__('Pick a field')"
					open-on-focus
				/>
				<template v-if="open.section === 'filters' && combo_field">
					<div class="text-xs text-ink-gray-5">{{ __("Condition") }}</div>
					<div class="-mx-2 border-t border-outline-gray-1">
						<Condition
							:key="combo_field"
							:field="F[combo_field]"
							:value="open.value"
							@done="combo_done"
						/>
					</div>
				</template>
				<div v-else class="flex justify-end">
					<Button
						size="sm"
						variant="solid"
						:label="__('Done')"
						:disabled="!combo_field"
						@click="combo_done(null)"
					/>
				</div>
			</div>
		</Popover>
	</div>
</template>
