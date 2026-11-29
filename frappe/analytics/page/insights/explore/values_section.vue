<script setup>
// The panel's Values (grammar S1 to S3, I1, I2, A1 to A3, P1 to P5): the numbers the step shows,
// Count when it groups and none is picked. + opens the step picker: Count, "Sum of…" and the rest
// go on to their field, a saved metric, a formula over the other values (an editor step, choice
// 13). A click on a value
// opens it on its choice now, with what can be done to it: Save as Metric, Duplicate, and the
// columns that go beside it (% of total, % change, running total), and Rename: a name of the
// person's, or the product's when left empty.
import { computed, inject, ref, watch } from "vue";
import { Button, call, Dialog, TextInput } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../builder_shell/editor_step.vue";
import FormulaEditor from "../builder_shell/formula_editor.vue";
import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import Section from "../builder_shell/section.vue";
import { values_level } from "../builder_shell/levels.js";
import { go, new_metric_href } from "../explore_link.js";
import { resting_on } from "./formula.js";
import { list_rows } from "./result_columns.js";
import {
	number_keys,
	numbers_of,
	own_value_name,
	renamed,
	show_as_short,
	value_label,
	with_id,
} from "./state.js";

const ex = inject("explore");
const host = useHost();
const step = computed(() => ex.step.value);
const shown = computed(() => (step.value ? numbers_of(step.value) : []));
// a value the engine refused for adding amounts of several currencies: its value says "₹ and $",
// in the result's own words and tone: a choice to make there, not an error (U1)
const refused_keys = computed(() => new Set(ex.refused?.value?.metrics || []));
const mixed = computed(() => {
	const codes = ex.refused?.value?.currencies || [];
	const symbol = (code) => {
		try {
			return (
				new Intl.NumberFormat(host.locale || undefined, {
					style: "currency",
					currency: code,
					currencyDisplay: "narrowSymbol",
				})
					.formatToParts(0)
					.find((p) => p.type === "currency")?.value || code
			);
		} catch {
			return code;
		}
	};
	const symbols = codes.map(symbol);
	return symbols.length === 2
		? __("{0} and {1}", symbols)
		: symbols.length
		? symbols.join(", ")
		: __("several currencies");
});
function refused_at(k) {
	if (!refused_keys.value.size || !step.value) return "";
	const keys = number_keys(step.value, label_of, __);
	return refused_keys.value.has(keys[k]) ? mixed.value : "";
}
const names = computed(() => ex.values?.value || ex.labels.value);
const dated = computed(() => Boolean(step.value?.group.some((g) => g.interval)));
const field_of = (name) => ex.fields.value.find((f) => f.fieldname === name) || null;
const label_of = (name) => ex.label_of(ex.at.value, name);
const COMPANY = / \(Company Currency\)$/;

function icon(n) {
	if (n.show_as) return "lucide-percent";
	if (n.kind === "formula") return "lucide-square-function";
	if (n.kind === "saved") return "lucide-circle-check";
	if (n.aggregate && n.aggregate !== "Count") return "lucide-sigma";
	return "lucide-hash";
}
// the name keeps the field's; an amount says its currency at the right, as its twin would (I2)
function label(n, k) {
	return String(names.value[k] || "").replace(COMPANY, "");
}
function value(n) {
	if (n.show_as) return show_as_short(n.show_as, __);
	// a renamed value still says what it measures: "Net Sales" reads "Sum of Net Total"
	const other = other_doctype(n);
	if (own_name(n)) {
		const was = n.kind === "saved" ? n.name : product_name(n);
		return other ? __("{0} · {1}", [was, other]) : was;
	}
	if (other) return other;
	if (n.kind === "saved") return __("saved metric");
	if (n.kind === "formula") return __("formula");
	const f = n.field && n.aggregate !== "Count" ? field_of(n.field) : null;
	if (f?.fieldtype !== "Currency") return "";
	// in the field label's own casing, as the result's head says it: "(Company Currency)"
	if (COMPANY.test(f.label)) return __("Company Currency");
	const twin = ex.fields.value.some((x) => x.label === `${f.label} (Company Currency)`);
	return twin ? __("{0} Currency", [String(step.value.source.name).split(" ").pop()]) : "";
}

// -- a value of another DocType (grammar U3, choice 6): it says which, and counts by its own date
// and filters. A saved metric's DocType is the site's to say.
const metric_doctypes = ref({});
watch(
	() => shown.value.filter((n) => n.kind === "saved").map((n) => n.name),
	async (names) => {
		const asked = names.filter((m) => !(m in metric_doctypes.value));
		if (!asked.length) return;
		const found = await call("frappe.analytics.api.search_metrics", { names: asked }).catch(
			() => []
		);
		const out = { ...metric_doctypes.value };
		for (const m of found || []) out[m.name] = m.doctype;
		metric_doctypes.value = out;
	},
	{ immediate: true }
);
function other_doctype(n) {
	const self = step.value?.source.type === "DocType" ? step.value.source.name : null;
	if (n.kind === "field" && n.doctype) return __(n.doctype);
	if (n.kind !== "saved" || !(n.name in metric_doctypes.value)) return "";
	const d = metric_doctypes.value[n.name];
	if (!d) return __("several DocTypes");
	return d === self ? "" : __(d);
}
const reads_others = computed(() => shown.value.some((n) => other_doctype(n)));

// -- what can be done to a value, in its picker
const can_save_metric = ref(null);
async function check_metric_permission() {
	if (can_save_metric.value !== null) return;
	try {
		const out = await call("frappe.client.has_permission", {
			doctype: "Metric",
			docname: "",
			perm_type: "create",
		});
		can_save_metric.value = Boolean(out?.has_permission);
	} catch {
		can_save_metric.value = false;
	}
}
function blocked(n) {
	if (!n) return "";
	if (can_save_metric.value === false) return __("No permission");
	if (step.value?.source.type !== "DocType") return __("Only a value of a DocType's rows");
	if (n.kind === "formula") return __("A formula is saved with the chart");
	if (n.show_as) return __("An added column is saved with the chart");
	if (n.doctype) return "";
	const own = (name) =>
		name === "docstatus" || (!name.includes(".") && !field_of(name)?.calculated);
	if (n.field && !own(n.field)) return __("A field of another record is saved with the chart");
	const filters = [...step.value.filters, ...(n.where || [])];
	if (filters.some((f) => !own(f[0])))
		return __("A filter on another record is saved with the chart");
	// a Metric's filters all hold; its page has no "or" yet
	if (step.value.joins?.some((j, k) => k && k < step.value.filters.length && j === "or"))
		return __("A filter joined by or is saved with the chart");
	return "";
}
function actions(n) {
	const own = [];
	// a formula is named in its own editor, and an added column after its value
	if (n.kind !== "formula" && !n.show_as)
		own.push({
			key: "act:name",
			label: __("Rename…"),
			icon: "lucide-pencil",
			next: () => ({ kind: "editor", editor: "name", title: __("Rename"), full: 190 }),
		});
	if (n.kind !== "saved")
		own.push(
			{
				key: "act:save_metric",
				label: __("Save as Metric"),
				icon: "lucide-circle-check",
				disabled: Boolean(blocked(n)),
				title: blocked(n),
				action: "save_metric",
			},
			{
				key: "act:duplicate",
				label: __("Duplicate"),
				icon: "lucide-copy",
				action: "duplicate",
			}
		);
	const groups = own.length ? [{ label: __("This value"), items: own }] : [];
	if (!n.show_as)
		groups.push({
			label: __("Add a column beside it"),
			items: [
				{
					key: "act:share_of_total",
					label: __("% of total"),
					icon: "lucide-percent",
					action: "share_of_total",
				},
				{
					key: "act:percent_change",
					label: __("% change"),
					icon: "lucide-trending-up",
					action: "percent_change",
					disabled: !dated.value,
					title: dated.value ? "" : __("Needs a date in Group By"),
				},
				{
					key: "act:running_total",
					label: __("Running total"),
					icon: "lucide-sigma",
					action: "running_total",
				},
			],
		});
	return groups;
}

// -- the picker
const open = ref(null); // {anchor, opener, index, current, depth}
const root = computed(() => {
	if (!open.value) return null;
	const n = open.value.index >= 0 ? shown.value[open.value.index] : null;
	// a value's actions: read when can_save_metric is known, so a refused Save says so
	void can_save_metric.value;
	const level = values_level(ex, { actions: n ? actions(n) : null });
	return n ? { ...level, placeholder: __("Change the value…") } : level;
});
function current_of(n) {
	if (n.kind === "formula") return { current: ["formula"], depth: 1 };
	if (n.kind === "saved") return { current: ["saved", `saved:${n.name}`], depth: 1 };
	// a value of another DocType is none of this source's
	if (n.doctype) return { current: [], depth: 0 };
	const agg = n.aggregate || "Count";
	if (agg === "Count") return { current: ["Count"], depth: 0 };
	return { current: [agg, `${agg}:${n.field}`], depth: 1 };
}
function add({ anchor, opener }) {
	open.value = { anchor, opener, index: -1, current: [], depth: 0 };
}
function edit(el, k) {
	check_metric_permission();
	open.value = { anchor: el, opener: el, index: k, ...current_of(shown.value[k]) };
}
const editing = computed(() => (open.value?.index >= 0 ? shown.value[open.value.index] : null));
// the name being written in the value's Name step: its own, or empty for the product's
const naming = ref("");
watch(editing, (n) => (naming.value = own_name(n)), { immediate: true });

// each value has an id, so a formula names it by that and a rename follows
function set_numbers(numbers) {
	step.value.numbers = numbers.map(with_id);
}
function picked({ item, value, path }) {
	const k = open.value.index;
	const numbers = [...shown.value];
	const last = path[path.length - 1] || item;
	if (last?.action) return act(last.action, k);
	if (value && "rename" in value) return rename(k, value.rename);
	let n = value && typeof value === "object" && value.kind ? value : last?.number;
	if (!n) return;
	const old = k >= 0 ? numbers[k] : null;
	// an added column keeps what it shows when its value changes
	if (old?.show_as) n = { ...n, show_as: old.show_as };
	// a changed value is the same value: what names it follows the change, a name the person
	// wrote stays theirs
	if (old) {
		const named = own_name(old);
		numbers[k] = { ...n, id: old.id, ...(named ? { label: named, key: old.key } : {}) };
		if (!numbers[k].key) delete numbers[k].key;
	} else numbers.push(n);
	set_numbers(numbers);
}

// -- a value's name (grammar I2, U5): the person's, or the product's ("Sum of Net Total") when
// none
function product_name(n) {
	return value_label({ ...n, label: undefined }, label_of, __);
}
function own_name(n) {
	return own_value_name(n, label_of, __);
}
function rename(k, text) {
	set_numbers(renamed(step.value, k, text, label_of, __));
}
function act(action, k) {
	const n = shown.value[k];
	const numbers = [...shown.value];
	const { id, key, ...copy } = n;
	if (action === "duplicate") return set_numbers(numbers.toSpliced(k + 1, 0, copy));
	// the metric's page, new, with this value's fields: it is named and saved there
	if (action === "save_metric") return go(host, new_metric_href(metric_doc(n)));
	const added = { ...copy, show_as: action };
	if (n.label) added.label = `${n.label}: ${show_as_short(action, __)}`;
	set_numbers(numbers.toSpliced(k + 1, 0, added));
}
function remove(k) {
	// the Count a grouped result shows when no value is picked is not removed: it would come back
	if (!step.value.numbers.length) {
		ex.note.value = {
			text: __(
				"A grouped result shows Count until another value takes its place. Add a value, then remove Count."
			),
		};
		return;
	}
	const gone = shown.value[k];
	// a formula that names it, or names one that does, goes with it, asked first (A4)
	const resting = gone.id ? resting_on(shown.value, [gone.id]) : [];
	if (resting.length) return (asking.value = { k, resting });
	set_numbers(shown.value.filter((_, i) => i !== k));
}
const asking = ref(null);
function remove_with_formulas() {
	const { k, resting } = asking.value;
	asking.value = null;
	set_numbers(shown.value.filter((x, i) => i !== k && !resting.includes(x)));
}
const asking_words = computed(() => {
	if (!asking.value) return "";
	const { k, resting } = asking.value;
	const names = resting.map((x) => label(x, shown.value.indexOf(x)));
	return names.length === 1
		? __("Remove {0} and the formula {1}?", [label(shown.value[k], k), names[0]])
		: __("Remove {0} and the formulas {1}?", [label(shown.value[k], k), names.join(", ")]);
});

// -- a formula's editor: the other values, each by its id, and the result's last row. A formula
// that rests on the one being edited is not offered: the two would name each other.
const others = computed(() => {
	const loops = editing.value?.id ? resting_on(shown.value, [editing.value.id]) : [];
	return shown.value
		.map((n, k) => ({ n, k }))
		.filter(({ n }) => n !== editing.value && !loops.includes(n))
		.map(({ n, k }) => ({ id: n.id, label: chip_label(n, k), format: format_of(n) }));
});
// a column beside a value says what it shows, so its chip is not its value's twin
function chip_label(n, k) {
	return n.show_as ? `${label(n, k)}: ${show_as_short(n.show_as, __)}` : label(n, k);
}
function format_of(n) {
	if (n.kind === "formula") return n.format || "number";
	if (n.doctype) return "number";
	const f =
		n.field && !["Count", "Count Distinct"].includes(n.aggregate) ? field_of(n.field) : null;
	return f?.fieldtype === "Currency" ? "currency" : "number";
}
const part_label = (p) => (p ? value_label(p, label_of, __) : "");
// a value of the formula's own, picked as a step of the same picker, named by what it is
async function pick_own_part(pick_field) {
	const level = { ...values_level(ex, { formula: false }), title: __("Value of its own") };
	return (await pick_field(level, null))?.number || null;
}
const sample = computed(() => {
	const r = ex.result?.value;
	const row = r?.rows?.[r.rows.length - 1];
	if (!row || !step.value || ex.at.value !== ex.steps.value.indexOf(step.value)) return null;
	const keys = number_keys(step.value, label_of, __);
	const at = (name) => r.columns.findIndex((c) => c.name === name);
	const cell = (name) => (Array.isArray(row) ? row[at(name)] : row[name]);
	const head = r.columns.find((c) => c.kind !== "metric");
	// the row's name as the result writes it: "Nov 2026"
	const shown_head =
		head &&
		list_rows([head], [{ [head.name]: cell(head.name) }], { locale: host.locale, __ })[0];
	return {
		label: head ? String(shown_head[head.name] ?? "") : __("Now"),
		value_of: (t) => {
			const k = shown.value.findIndex((x) => x.id === t.v);
			return k >= 0 && at(keys[k]) >= 0 ? cell(keys[k]) : null;
		},
	};
});
function format_value(x, unit) {
	const n = x.toLocaleString(host.locale || undefined, { maximumFractionDigits: 2 });
	return unit === "percent" ? `${n}%` : n;
}
function move(k, delta) {
	if (!step.value.numbers.length) return;
	const numbers = [...shown.value];
	const to = k + delta;
	if (to < 0 || to >= numbers.length) return;
	[numbers[k], numbers[to]] = [numbers[to], numbers[k]];
	set_numbers(numbers);
}
watch(open, (o) => o && check_metric_permission());

function metric_doc(n) {
	const s = step.value;
	const date_field = ex.date_field.value;
	const filters = [
		...s.filters.filter(
			(f) => !(f[0] === date_field && ["timespan", "between"].includes(f[1]))
		),
		...(n.where || []),
	];
	const field = field_of(n.field);
	// a value of another DocType is a Metric of that DocType, by its own date and filters: the
	// step's are on its own DocType's fields
	if (n.doctype)
		return {
			type: "Aggregate",
			document_type: n.doctype,
			aggregate: n.aggregate || "Count",
			filters: JSON.stringify(n.where || []),
			format: "Number",
			...(n.field && n.aggregate !== "Count" ? { field: n.field } : {}),
			...(n.date_field ? { date_field: n.date_field } : {}),
		};
	const doc = {
		type: "Aggregate",
		document_type: s.source.name,
		aggregate: n.aggregate || "Count",
		filters: JSON.stringify(filters),
		format:
			field?.fieldtype === "Currency" && n.aggregate !== "Count Distinct"
				? "Currency"
				: "Number",
	};
	if (n.field && doc.aggregate !== "Count") doc.field = n.field;
	// a date of another record or a step's column is not the DocType's: the Metric has no date
	const own_date = date_field && field_of(date_field);
	if (own_date && !own_date.calculated && !date_field.includes(".")) doc.date_field = date_field;
	return doc;
}
</script>

<template>
	<Section
		:title="__('Values')"
		:add_label="__('Add a value')"
		:adding="open?.index === -1"
		:count="shown.length"
		:empty="__('Rows, not counted: add a value or a group')"
		data-section-values
		@add="add"
	>
		<Item
			v-for="(n, k) in shown"
			:key="k"
			:icon="icon(n)"
			:label="label(n, k)"
			:value="refused_at(k) || value(n)"
			:removable="Boolean(step.numbers.length)"
			:active="open?.index === k"
			:focus_key="`value:${ex.at.value}:${k}`"
			:data-row="`value:${k}`"
			@open="(el) => edit(el, k)"
			@remove="remove(k)"
			@move="(d) => move(k, d)"
		/>
		<p
			v-if="ex.refused?.value?.ways?.length"
			class="text-sm text-ink-gray-5"
			data-values-refused
		>
			{{ __("These amounts are in {0}: choose how to show them in the result.", [mixed]) }}
		</p>
		<p v-if="reads_others" class="text-sm text-ink-gray-5" data-values-note>
			{{
				__(
					"A value of another DocType counts by its own date, with its own filters and the chart's."
				)
			}}
		</p>
	</Section>
	<PickerPopover
		v-if="open && root"
		:key="ex.fields.value.length ? 'ready' : 'loading'"
		:anchor="open.anchor"
		:opener="open.opener"
		width="anchor"
		:root="root"
		:current="open.current"
		:open_depth="open.depth"
		@pick="picked"
		@close="open = null"
	>
		<template #editor="{ level, done, pick_field }">
			<EditorStep
				v-if="level.editor === 'name'"
				:why_not="''"
				@apply="done({ rename: naming })"
			>
				<label class="flex flex-col gap-1.5">
					<span class="text-xs text-ink-gray-5">{{ __("Name") }}</span>
					<TextInput
						v-model="naming"
						size="sm"
						:placeholder="product_name(editing)"
						data-step-focus
						data-value-name
					/>
				</label>
				<p class="text-sm text-ink-gray-5">
					{{ __("Left empty, it is named {0}.", [product_name(editing)]) }}
				</p>
			</EditorStep>
			<FormulaEditor
				v-else-if="level.editor === 'formula'"
				:number="editing?.kind === 'formula' ? editing : null"
				:values="others"
				:part_label="part_label"
				:part_format="format_of"
				:pick_part="() => pick_own_part(pick_field)"
				:sample="sample"
				:format_value="format_value"
				:done="done"
			/>
		</template>
	</PickerPopover>
	<Dialog
		:open="Boolean(asking)"
		:title="__('Remove a value a formula uses')"
		@update:open="(v) => v || (asking = null)"
	>
		<p class="text-p-base text-ink-gray-7" data-ask-remove>{{ asking_words }}</p>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button :label="__('Cancel')" @click="asking = null" />
				<Button
					variant="solid"
					theme="red"
					:label="__('Remove')"
					data-confirm-remove
					@click="remove_with_formulas"
				/>
			</div>
		</template>
	</Dialog>
</template>
