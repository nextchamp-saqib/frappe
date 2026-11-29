<script setup>
// A filter's editor, beside the panel: what fits the field. A date: the presets ("This Year").
// A Link: its records, searched. A Select, a Check, Document Status: their values. Anything else:
// an operator and a value. Picks a condition [field, operator, value].
import { computed, onMounted, ref, watch } from "vue";
import { Button, call, DatePicker, Select, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "./list_menu.vue";
import SideMenu from "./side_menu.vue";

const props = defineProps({
	anchor: { type: Object, default: null },
	// {fieldname, label, fieldtype, options}
	field: { type: Object, required: true },
	// the condition now, or null
	condition: { type: Array, default: null },
	// a date filter offers presets; "Any time" removes it
	date: { type: Boolean, default: false },
	// the step's period, a time range: it also offers what only a range says (a fiscal year)
	period: { type: Boolean, default: false },
});
const emit = defineEmits(["apply", "remove", "close"]);

const PRESETS = [
	"Today",
	"This Week",
	"This Month",
	"This Quarter",
	"This Year",
	"Last Week",
	"Last Month",
	"Last Quarter",
	"Last 6 months",
	"Last Year",
];
// what only a period says, each after the line it is next to; the hours only of a Datetime
const PERIOD_PRESETS = {
	Today: ["Last 24 hours"],
	"This Year": ["This Fiscal Year"],
	"Last 6 months": ["Last 6 months to date"],
	"Last Year": ["Last Fiscal Year"],
};
const presets = computed(() => {
	if (!props.period) return PRESETS;
	const hours = props.field.fieldtype === "Datetime";
	return PRESETS.flatMap((p) => [
		p,
		...(PERIOD_PRESETS[p] || []).filter((q) => hours || !q.endsWith("hours")),
	]);
});
const name = props.field.fieldname;
const type = props.field.fieldtype;
const kind = computed(() => {
	if (props.date) return "date";
	if (name === "docstatus") return "docstatus";
	if (type === "Check") return "check";
	if (type === "Select") return "select";
	if (type === "Link") return "link";
	return "plain";
});
const current = computed(() => props.condition?.[2] ?? null);

function choose(value, op = "=") {
	emit("apply", [name, op, value]);
}

// -- a list of values: dates, Document Status, Check, Select
const value_rows = computed(() => {
	if (kind.value === "date" && !between.value)
		return [
			{ key: "", label: __("Any time") },
			...presets.value.map((p) => ({ key: p.toLowerCase(), label: __(p) })),
			{ key: "__between", label: __("Between"), icon: "lucide-calendar-range", into: true },
		];
	if (kind.value === "docstatus")
		return [
			{ key: "0", label: __("Draft") },
			{ key: "1", label: __("Submitted") },
			{ key: "2", label: __("Cancelled") },
		];
	if (kind.value === "check")
		return [
			{ key: "1", label: __("Yes") },
			{ key: "0", label: __("No") },
		];
	if (kind.value === "select")
		return String(props.field.options || "")
			.split("\n")
			.filter(Boolean)
			.map((o) => ({ key: o, label: __(o) }));
	return [];
});
// a range of dates: two days, both in
const between = ref(false);
const range = ref(
	props.condition?.[1] === "between" && Array.isArray(props.condition[2])
		? [...props.condition[2]]
		: ["", ""]
);
function apply_between() {
	const [from, to] = range.value;
	if (from && to) choose(from <= to ? [from, to] : [to, from], "between");
}
function pick_value(row) {
	if (row.key === "__between") {
		between.value = true;
		return;
	}
	if (kind.value === "date") {
		if (!row.key) emit("remove");
		else choose(row.key, "timespan");
		return;
	}
	choose(row.key);
}
const open_key = computed(() =>
	kind.value === "date" ? String(current.value || "") : String(current.value ?? "")
);

// -- a Link: its records, searched on the server
const results = ref([]);
const loading = ref(false);
const text = ref("");
let asked = 0;
async function search_link() {
	const mine = ++asked;
	loading.value = true;
	try {
		const out = await call("frappe.desk.search.search_link", {
			doctype: props.field.options,
			txt: text.value,
			page_length: 20,
		});
		if (mine === asked) results.value = out || [];
	} catch {
		if (mine === asked) results.value = [];
	} finally {
		if (mine === asked) loading.value = false;
	}
}
let timer = null;
watch(text, () => {
	clearTimeout(timer);
	timer = setTimeout(search_link, 200);
});
onMounted(() => kind.value === "link" && search_link());
const link_rows = computed(() =>
	results.value.map((r) => ({
		key: r.value,
		label: r.label || r.value,
		hint: r.description && r.description !== r.value ? r.description : "",
	}))
);

// -- anything else: an operator and a value
const OPS = [
	{ value: "=", label: __("Equals") },
	{ value: "!=", label: __("Not Equals") },
	{ value: "like", label: __("Like") },
	{ value: ">", label: ">" },
	{ value: "<", label: "<" },
	{ value: ">=", label: ">=" },
	{ value: "<=", label: "<=" },
	{ value: "is", label: __("Is") },
];
const op = ref(
	props.condition?.[1] && props.condition[1] !== "timespan" ? props.condition[1] : "="
);
const value = ref(
	props.condition && props.condition[1] !== "is" ? String(props.condition[2] ?? "") : ""
);
const is_value = ref(props.condition?.[1] === "is" ? props.condition[2] : "set");
function apply_plain() {
	if (op.value === "is") return choose(is_value.value, "is");
	const v = op.value === "like" && !value.value.includes("%") ? `%${value.value}%` : value.value;
	choose(v, op.value);
}
const IS = [
	{ value: "set", label: __("Set") },
	{ value: "not set", label: __("Not Set") },
];
</script>

<template>
	<SideMenu :anchor="anchor" :width="kind === 'plain' ? 260 : 240" @close="emit('close')">
		<form
			v-if="between"
			class="flex flex-col gap-2 p-1.5"
			data-filter-menu="between"
			@submit.prevent="apply_between"
		>
			<DatePicker
				v-model="range[0]"
				:label="__('From')"
				:placeholder="__('From')"
				data-filter="from"
			/>
			<DatePicker
				v-model="range[1]"
				:label="__('To')"
				:placeholder="__('To')"
				data-filter="to"
			/>
			<div class="flex justify-end gap-2">
				<Button :label="__('Back')" @click="between = false" />
				<Button
					type="submit"
					variant="solid"
					:label="__('Apply')"
					:disabled="!range[0] || !range[1]"
				/>
			</div>
		</form>
		<ListMenu
			v-else-if="value_rows.length"
			:groups="[{ items: value_rows }]"
			:searchable="value_rows.length > 12"
			:cut="value_rows.length"
			:open_key="open_key"
			data-filter-menu
			@pick="pick_value"
			@into="pick_value"
		/>
		<ListMenu
			v-else-if="kind === 'link'"
			:groups="[{ items: link_rows }]"
			:local="false"
			:cut="20"
			:placeholder="__('Search {0}', [field.options])"
			:loading="loading && !link_rows.length"
			:open_key="open_key"
			:empty="__('Nothing matches')"
			data-filter-menu
			@search="(v) => (text = v)"
			@pick="(r) => choose(r.key)"
		/>
		<form
			v-else
			class="flex flex-col gap-2 p-1.5"
			data-filter-menu
			@submit.prevent="apply_plain"
		>
			<div class="px-0.5 text-sm font-medium text-ink-gray-7">{{ field.label }}</div>
			<Select v-model="op" :options="OPS" data-filter="operator" />
			<Select v-if="op === 'is'" v-model="is_value" :options="IS" />
			<TextInput v-else v-model="value" data-filter="value" />
			<div class="flex justify-end gap-2">
				<Button v-if="condition" :label="__('Remove')" @click="emit('remove')" />
				<Button type="submit" variant="solid" :label="__('Apply')" data-filter="apply" />
			</div>
		</form>
	</SideMenu>
</template>
