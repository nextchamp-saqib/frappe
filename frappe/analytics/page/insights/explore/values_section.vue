<script setup>
// The panel's Values: the numbers the step shows, Count when it groups and none is picked. + and
// a click open the value picker; its foot's Custom Expression and a click on an expression open
// the expression's dialog. A value's ⋯: Save as Metric, Duplicate, Remove, Add Column.
import { computed, inject, ref, watch } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import CustomExpression from "../builder_shell/custom_expression.vue";
import PanelRow from "../builder_shell/panel_row.vue";
import PanelSection from "../builder_shell/panel_section.vue";
import ValueMenu from "../builder_shell/value_menu.vue";
import ValuePicker from "../builder_shell/value_picker.vue";
import { split_level } from "../builder_shell/use_field_picker.js";
import { go, new_metric_href } from "../explore_link.js";
import { numbers_of, show_as_short } from "./state.js";

const ex = inject("explore");
const host = useHost();
const step = computed(() => ex.step.value);
const shown = computed(() => (step.value ? numbers_of(step.value) : []));
const levels = computed(() => split_level(ex.fields.value));
// a row names the value; an added column says what it shows at the right
const names = computed(() => ex.values?.value || ex.labels.value);
const dated = computed(() => Boolean(step.value?.group.some((g) => g.interval)));
const label_of = (f) => ex.label_of(ex.at.value, f);
function icon(n) {
	if (n.show_as) return "lucide-percent";
	if (n.divide_by) return "lucide-divide";
	if (n.kind === "saved") return "lucide-circle-check";
	return "lucide-hash";
}

function set_numbers(numbers) {
	step.value.numbers = numbers;
}

// {anchor, index}: index -1 adds
const open = ref(null);
function picked(n) {
	const numbers = [...numbers_of(step.value)];
	const old = open.value.index >= 0 ? numbers[open.value.index] : null;
	// an added column keeps what it shows when its value changes
	if (old?.show_as && n.kind !== "saved") n = { ...n, show_as: old.show_as };
	if (old) numbers[open.value.index] = n;
	else numbers.push(n);
	set_numbers(numbers);
	open.value = null;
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
	set_numbers(numbers_of(step.value).filter((_, i) => i !== k));
}
function row_open(el, k) {
	const n = shown.value[k];
	if (n.divide_by && !n.show_as) expression.value = { index: k, number: n };
	else open.value = { anchor: el, index: k };
}

// -- Custom Expression: {index, number}; index -1 adds
const expression = ref(null);
function to_expression() {
	expression.value = { index: open.value?.index ?? -1, number: null };
	open.value = null;
}
function expression_saved(n) {
	const numbers = [...numbers_of(step.value)];
	if (expression.value.index >= 0) numbers[expression.value.index] = n;
	else numbers.push(n);
	set_numbers(numbers);
}

// -- a value's ⋯: {anchor, index}
const menu = ref(null);
const menu_number = computed(() => (menu.value ? shown.value[menu.value.index] : null));
function act(key) {
	const k = menu.value.index;
	const n = shown.value[k];
	const numbers = [...shown.value];
	menu.value = null;
	if (key === "remove") return remove(k);
	if (key === "duplicate") return set_numbers(numbers.toSpliced(k + 1, 0, { ...n }));
	// the metric's page, new, with this value's fields: it is named and saved there
	if (key === "save_metric") return go(host, new_metric_href(metric_doc(n)));
	// Add Column: the value stays, the new one goes beside it
	const added = { ...n, show_as: key };
	if (n.label) added.label = `${n.label}: ${show_as_short(key, __)}`;
	set_numbers(numbers.toSpliced(k + 1, 0, added));
}

// -- Save as Metric: a plain value of a DocType's rows, with the step's filters but its dates (a
// Metric is read over any period), opened on the metric's page to be named and saved.
// a Metric is made by those who may create one (System Manager by default)
const can_save_metric = ref(null);
watch(menu, async (m) => {
	if (!m || can_save_metric.value !== null) return;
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
});
function blocked(n) {
	if (!n) return "";
	if (can_save_metric.value === false) return __("You may not create a Metric");
	if (step.value?.source.type !== "DocType") return __("Only a value of a DocType's rows");
	if (n.kind === "saved") return __("This is a Metric already");
	if (n.divide_by) return __("A Custom Expression is saved with the Chart");
	if (n.show_as) return __("An added column is saved with the Chart");
	const own = (name) =>
		name === "docstatus" ||
		(!name.includes(".") && !ex.fields.value.find((f) => f.fieldname === name)?.calculated);
	if (n.field && !own(n.field)) return __("A field of another record is saved with the Chart");
	// a Metric's filters are on its DocType's own fields
	const filters = [...step.value.filters, ...(n.where || [])];
	if (filters.some((f) => !own(f[0])))
		return __("A filter on another record is saved with the Chart");
	return "";
}
function metric_doc(n) {
	const s = step.value;
	const date_field = ex.date_field.value;
	const filters = [
		...s.filters.filter(
			(f) => !(f[0] === date_field && ["timespan", "between"].includes(f[1]))
		),
		...(n.where || []),
	];
	const field = ex.fields.value.find((f) => f.fieldname === n.field);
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
	const own_date = date_field && ex.fields.value.find((f) => f.fieldname === date_field);
	if (own_date && !own_date.calculated && !date_field.includes(".")) doc.date_field = date_field;
	return doc;
}
</script>

<template>
	<PanelSection
		:title="__('Values')"
		can_add
		:adding="open?.index === -1"
		data_section="values"
		@add="(el) => (open = { anchor: el, index: -1 })"
	>
		<template v-if="shown.length">
			<PanelRow
				v-for="(n, k) in shown"
				:key="k"
				:icon="icon(n)"
				:name="names[k]"
				:value="n.show_as ? show_as_short(n.show_as, __) : ''"
				removable
				has_menu
				:active="open?.index === k || menu?.index === k"
				:data_row="`value:${k}`"
				@open="(el) => row_open(el, k)"
				@menu="(el) => (menu = { anchor: el.closest('[data-panel-row]') || el, index: k })"
				@remove="remove(k)"
			/>
		</template>
	</PanelSection>
	<ValuePicker
		v-if="open"
		:anchor="open.anchor"
		:own="levels.own"
		:self="step?.source.type === 'DocType' ? step.source.name : null"
		@pick="picked"
		@expression="to_expression"
		@close="open = null"
	/>
	<ValueMenu
		v-if="menu"
		:anchor="menu.anchor"
		:save_blocked="blocked(menu_number)"
		:dated="dated"
		:added="Boolean(menu_number?.show_as)"
		:saved="menu_number?.kind === 'saved'"
		@action="act"
		@close="menu = null"
	/>
	<CustomExpression
		:open="Boolean(expression)"
		:number="expression?.number || null"
		:own="levels.own"
		:self="step?.source.type === 'DocType' ? step.source.name : null"
		:label_of="label_of"
		@save="expression_saved"
		@update:open="(v) => !v && (expression = null)"
	/>
</template>
