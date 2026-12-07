<script setup>
// A new column's editor step (grammar P8, U7 as picked: choice 17 B): one function over fields and
// earlier new columns, kept as exactly one of the engine's kinds (new_columns.js). Its name, then
// the kind's few parts; an arithmetic is the formula box of choice 13 (formula_box.vue) over the
// row's fields. Each field, a linked record's field by its path, and an if's condition are picked
// as steps of the same picker (`pick_field`), Back to this editor. Under it, what it gives on the
// first rows, as the server works it out; the foot says in words why it cannot be kept.
import { computed, inject, onMounted, ref, watch } from "vue";
import { Button, TabButtons, TextInput, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../builder_shell/editor_step.vue";
import FormulaBox from "../builder_shell/formula_box.vue";
import { condition_kind, condition_said, filter_of } from "../builder_shell/conditions.js";
import { fields_level, raw_value } from "../builder_shell/levels.js";
import { is_docstatus } from "../field_words.js";
import { said_names, unit_of, unknown_name } from "./formula.js";
import {
	company_first,
	currency_noun,
	currency_pairs,
	currency_twins,
} from "../builder_shell/field_groups.js";
import {
	KINDS,
	arithmetic_text,
	arithmetic_tokens,
	column_key,
	earlier_columns,
	column_fieldtype,
	field_kind,
	inner_function,
	spec_columns,
	typed_value,
	why_not as column_why_not,
} from "./new_columns.js";
import { is_numeric, related_of, source_of, spec_filters, steps_for } from "./state.js";
import { list_columns, list_rows } from "./result_columns.js";
import { change_words } from "./saved_columns.js";
import { cell_text, value_formats } from "../builder_shell/result_format.js";
import { left_out_note } from "../chart/chart_config.js";

const props = defineProps({
	// the kind it makes: one of KINDS
	kind: { type: String, required: true },
	// the column it opens on, or null for a new one
	column: { type: Object, default: null },
	// the name it starts with (the words a person typed in a field list)
	name: { type: String, default: "" },
	// what the list it was asked from can take (a value's Sum: a number); none from Columns
	accept: { type: Function, default: null },
	done: { type: Function, required: true },
	pick_field: { type: Function, required: true },
});

const ex = inject("explore");
const host = useHost();
const step = computed(() => ex.step.value);
const at = computed(() => ex.at.value);
const own_key = props.column?.key || null;
// what this column may read: the source's fields and the new columns made before it (no loop)
const earlier = computed(
	() => new Set(earlier_columns(step.value, own_key).map((c) => c.fieldname))
);
const later = computed(() => {
	const made = (step.value?.calculated || []).filter((c) => c.column).map((c) => c.fieldname);
	return new Set(own_key ? made.filter((k) => !earlier.value.has(k)) : []);
});
const field_of = (name) =>
	ex.fields.value.find((f) => f.fieldname === name) ||
	(step.value?.linked || []).find((f) => f.fieldname === name) ||
	null;
const label_of = (name) => ex.label_of(at.value, name);

const label = ref(props.column?.label || props.name || "");
const c = props.column || {};

// -- the parts of each kind
const tokens = ref(c.arithmetic ? arithmetic_tokens(c.arithmetic) : []);
const typed = ref("");
// a unit and a currency stored on the column still read and win; a new one's follow the formula
// (U5), with no control (S8)
const chosen_unit = c.format && c.format !== "number" ? c.format : "";
const currency = c.currency || "";
const days = ref(
	c.days_between
		? c.days_between.map((d) => (d && typeof d === "object" ? { today: true } : d))
		: [null, null]
);
const first = ref(c.first_set ? [...c.first_set] : []);
const otherwise = ref(c.else !== undefined && c.else !== null ? String(c.else) : "");
const text_field = ref(c.text || null);
const take = ref(c.take || "whole");
const text_case = ref(c.case || "as_is");
const cases = ref(
	c.if
		? c.if.map((b) => ({ when: b.when.map((f) => f), then: String(b.then) }))
		: [{ when: [], then: "" }]
);

// a field picked for a part: the step remembers a linked record's field, as every picker does
function own(row) {
	if (!row?.field) return null;
	return ex.take(row.field);
}
const may_read = (f) => f && !f.each && f.fieldname !== own_key && !later.value.has(f.fieldname);
function level_of(accept, title, placeholder, extra = null) {
	const takes = (f) => may_read(f) && accept(f);
	const level = fields_level(ex, {
		mode: "pick",
		accept: takes,
		title,
		placeholder,
		new_column: false,
	});
	// only the fields the part can take (U7, critic 5 C-17): a Link it cannot take is not listed
	// to be opened; a linked record's field is found by a search, by its path
	level.groups = (level.groups || [])
		.map((g) => ({ ...g, items: g.items.filter((it) => !it.field || takes(it.field)) }))
		.filter((g) => g.items.length);
	if (extra) level.groups = [extra, ...level.groups];
	return level;
}
async function pick(accept, title, placeholder, extra) {
	const row = await props.pick_field(level_of(accept, title, placeholder, extra));
	if (!row) return null;
	if (row.today) return { today: true };
	return own([...(row.path || [])].reverse().find((p) => p.field) || row);
}

// arithmetic: the box over number fields and number columns; a Check's 1 and 0 are no number
// to work with, nor Document Status's 0, 1 and 2: both are states (critic 5 C-17)
const number = (f) => field_kind(f) === "number" && f?.fieldtype !== "Check" && !is_docstatus(f);
// a field and its twin keep their twin label and hint once used too, on the chip as in the list
// (critic 6 #38)
const twins = computed(() =>
	currency_twins(
		ex.fields.value.filter((f) => !f.via && may_read(f) && number(f)),
		currency_noun(step.value?.source?.name),
		__
	)
);
const choices = computed(() => {
	const named = [...new Set(tokens.value.filter((t) => t.v).map((t) => t.v))];
	const made = (step.value?.calculated || [])
		.filter((x) => x.column && earlier.value.has(x.fieldname) && number(field_of(x.fieldname)))
		.map((x) => x.fieldname);
	return [...new Set([...named, ...made])].map((name) => ({
		key: name,
		label: twins.value.get(name)?.label || label_of(name),
		token: { v: name },
		icon: "lucide-hash",
		hint: earlier.value.has(name)
			? __("this chart's column")
			: twins.value.get(name)?.hint || "",
	}));
});
// what typing a name finds: every number field it may read, as the value formula's box finds
// every value (critic 5 C-7); a field and its twin told apart by their hint
const searchable = computed(() => {
	const fields = ex.fields.value.filter((f) => !f.via && may_read(f) && number(f));
	const have = new Set(choices.value.map((x) => x.key));
	// the company-currency amount before its twin (grammar U1)
	const rest = company_first(fields, currency_pairs(fields))
		.filter((f) => !have.has(f.fieldname))
		.map((f) => ({
			key: f.fieldname,
			label: twins.value.get(f.fieldname)?.label || f.label,
			token: { v: f.fieldname },
			icon: "lucide-hash",
			hint: f.made ? __("this chart's column") : twins.value.get(f.fieldname)?.hint || "",
		}));
	return [...choices.value, ...rest];
});
const box = ref(null);
async function add_number_field() {
	const name = await pick(number, __("A number field"), __("Search the number fields"));
	if (name) box.value?.push({ v: name });
}
const line = computed(() =>
	/^\d+(\.\d+)?$/.test(typed.value.trim())
		? [...tokens.value, { n: typed.value.trim() }]
		: tokens.value
);
const format_of = (t) =>
	field_of(t.v)?.fieldtype === "Currency"
		? "currency"
		: field_of(t.v)?.fieldtype === "Percent"
		? "percent"
		: "number";
const guessed = computed(() => unit_of(line.value, format_of));
const unit = computed(() => chosen_unit || guessed.value);

// days between: from and to, each a date field or today
const TODAY_GROUP = {
	label: "",
	items: [{ key: "__today", label: __("Today"), icon: "lucide-calendar-check", today: true }],
};
async function pick_day(k) {
	const out = await pick(
		(f) => field_kind(f) === "date",
		k ? __("To") : __("From"),
		__("Search the date fields"),
		TODAY_GROUP
	);
	if (out) days.value = days.value.map((d, j) => (j === k ? out : d));
}
const day_words = (d) => (!d ? __("Pick a date…") : d.today ? __("Today") : label_of(d));

// first set: one to five fields of one kind, else a value
async function add_first() {
	const kind = first.value.length ? field_kind(field_of(first.value[0])) : null;
	const name = await pick(
		(f) => !kind || field_kind(f) === kind,
		__("Then"),
		__("Search the fields")
	);
	if (name && !first.value.includes(name)) first.value = [...first.value, name];
}

// text: a text field, its first word, its case
async function pick_text() {
	const name = await pick(
		(f) => field_kind(f) === "text",
		__("A text field"),
		__("Search the text fields")
	);
	if (name) text_field.value = name;
}
const TAKES = [
	{ label: __("Whole"), value: "whole" },
	{ label: __("First word"), value: "first_word" },
];
const CASES = [
	{ label: __("As it is"), value: "as_is" },
	{ label: __("lower"), value: "lower" },
	{ label: __("UPPER"), value: "upper" },
];

// if: cases of conditions, each giving a word or a number, else one
async function add_condition(k) {
	const level = fields_level(ex, {
		mode: "filter",
		// a condition's field is read when the column shows (calculated.py): one the reader may
		// only filter by is not offered (critic 7 #2)
		accept: (f) => may_read(f) && !f.filter_only,
		title: __("When"),
		placeholder: __("When…"),
		new_column: false,
	});
	const out = await props.pick_field(level);
	if (!out?.value) return;
	const row = [...(out.path || [])].reverse().find((p) => p.field);
	if (!row) return;
	const name = own(row);
	const field = { ...row.field, fieldname: name };
	const filter = filter_of(name, condition_kind(field), out.value, raw_value(field), {
		tree: field.tree,
	});
	if (!filter) return;
	cases.value = cases.value.map((b, j) => (j === k ? { ...b, when: [...b.when, filter] } : b));
}
function condition_words(f) {
	const field = field_of(f[0]) || { fieldtype: "Data" };
	// the one way a condition is said (critic 5 A-4); an amount the rows hold in several
	// currencies is compared in each row's own, said so as a filter says it (U1, critic 7 #37)
	return condition_said(label_of(f[0]), f, condition_kind(field), {
		__,
		...value_formats(host),
		each_currency: (field.currencies?.length || 0) > 1,
	});
}

// -- the column as the spec keeps it
const made = computed(() => {
	const out = { key: own_key || "", label: label.value.trim() };
	switch (props.kind) {
		case "arithmetic":
			out.arithmetic = arithmetic_text(line.value);
			if (unit.value !== "number") out.format = unit.value;
			out.precision = c.precision ?? 2;
			if (unit.value === "currency" && currency) out.currency = currency;
			break;
		case "days_between":
			out.days_between = days.value;
			break;
		case "first_set":
			out.first_set = first.value;
			if (otherwise.value.trim() !== "") out.else = typed_value(otherwise.value);
			break;
		case "text":
			out.text = text_field.value;
			if (take.value === "first_word") out.take = "first_word";
			if (text_case.value !== "as_is") out.case = text_case.value;
			break;
		case "if":
			out.if = cases.value.map((b) => ({ when: b.when, then: typed_value(b.then) }));
			if (otherwise.value.trim() !== "") out.else = typed_value(otherwise.value);
			break;
	}
	return out;
});
const local_why = computed(() => column_why_not(made.value, field_of, __));

// -- what it gives on the first rows, as the server works it out; its refusal is the foot's
const preview = ref([]);
// why a row it gives no value has none, in the words a number over it says (ticket 149)
const preview_note = ref("");
const server_why = ref("");
let asked = 0;
let timer = null;
watch(
	() => (local_why.value ? null : JSON.stringify(made.value)),
	(now) => {
		clearTimeout(timer);
		server_why.value = "";
		preview.value = [];
		preview_note.value = "";
		if (!now) return;
		timer = setTimeout(() => ask(JSON.parse(now)), 300);
	},
	{ immediate: true }
);
async function ask(column) {
	const mine = ++asked;
	const s = step.value;
	const key = column.key || column_key(column.label, taken());
	try {
		const out = await call("frappe.analytics.page.insights.api.preview_column", {
			source: source_of(ex.steps.value, at.value, {}),
			// a later step's rows are the steps before it, run
			steps: at.value > 0 ? steps_for(ex.steps.value, at.value, {}) : undefined,
			column: { ...column, key },
			calculated: spec_columns({ calculated: earlier_columns(s, own_key) }),
			filters: s.filters.length ? spec_filters(s.filters, s.joins) : undefined,
			related: related_of(s).length ? related_of(s) : undefined,
			limit: 3,
		});
		if (mine !== asked) return;
		if (out.reason) return (server_why.value = out.reason);
		preview.value = shown_values(out, key);
		preview_note.value = left_out_note(out.left_out, { __, locale: host.locale });
	} catch {
		if (mine === asked) preview.value = [];
	}
}
// what the list it was asked from cannot take: "Sum of" a column of words
const GIVES_WORDS = {
	Date: "a date",
	Datetime: "a date",
	Int: "a number",
	Float: "a number",
	Currency: "an amount",
	Percent: "a number",
};
const unfit = computed(() => {
	if (!props.accept || local_why.value) return "";
	const fieldtype = column_fieldtype(made.value, field_of);
	const f = {
		fieldname: made.value.key,
		label: made.value.label,
		fieldtype,
		can_group: true,
		can_aggregate: is_numeric(fieldtype),
		is_date: ["Date", "Datetime"].includes(fieldtype),
		calculated: true,
		made: true,
	};
	if (props.accept(f)) return "";
	return __("It gives {0}, which this list does not take.", [
		__(GIVES_WORDS[fieldtype] || "words"),
	]);
});
// a name another column here holds (a field, a saved column, this chart's own) is refused, naming
// it: two "Set Up" in one list cannot be told apart (R311, ticket 221)
const name_taken = computed(() => {
	const said = made.value.label.toLowerCase();
	if (!said) return "";
	const other = ex.fields.value.find(
		(f) => f.fieldname !== own_key && (f.label || "").trim().toLowerCase() === said
	);
	if (!other) return "";
	const where = __(step.value?.source?.label || step.value?.source?.name || "");
	return other.calculated && !other.saved_column
		? __("This chart already has a column {0}: name this one differently.", [other.label])
		: __("{0} already has a column {1}: name this one differently.", [where, other.label]);
});
// a function typed in the box is refused first, with what to do
const why_not = computed(
	() =>
		name_taken.value ||
		(props.kind === "arithmetic" &&
			(inner_function(typed.value, __) ||
				unknown_name(
					typed.value,
					said_names(searchable.value),
					__("number field"),
					__
				))) ||
		local_why.value ||
		unfit.value ||
		server_why.value
);
// each row's value as the result's list writes it: an amount in its own row's currency (C-24)
function shown_values(out, key) {
	const columns = out.columns || [];
	const column = columns.find((c) => c.name === key);
	const shown = column && list_columns([column], { __ })[0];
	const day = (d) => (host.format ? host.format(d, { fieldtype: "Date" }) : d);
	return list_rows(columns, out.rows || [], { locale: host.locale, day, __ }).map((r) => {
		const v = r[key];
		if (v === null || v === undefined || v === "") return __("not set");
		if (typeof v !== "number" || !shown) return String(v);
		return cell_text(v, shown, r, host.locale, host.number_formats) ?? String(v);
	});
}
const kind_label = computed(() => __(KINDS.find((k) => k.value === props.kind)?.label || ""));

// a name nothing else of the step holds
function taken() {
	return new Set([...ex.fields.value.map((f) => f.fieldname), ...(ex.value_keys?.value || [])]);
}
// a saved column changed here: what uses it changes too, said before the save (R271)
const saved_name = own_key && ex.saved_of ? ex.saved_of(own_key) : null;
const users_words = ref("");
if (saved_name)
	change_words(
		call,
		saved_name,
		__(step.value?.source?.label || step.value?.source?.name || ""),
		__
	).then((w) => (users_words.value = w));
// "Save on Workspaces": a column of this chart, as it was applied, saved on its source for every
// chart; one being changed is applied first
const save_label = computed(() =>
	own_key && ex.save_column && !props.accept
		? saved_name
			? __("Save changes")
			: __("Save on {0}", [__(step.value?.source?.label || step.value?.source?.name || "")])
		: ""
);
const saving = ref(false);
// a failed save is said beside the buttons, which stay to try again (E2)
const save_failed = ref("");
watch(made, () => (save_failed.value = ""), { deep: true });
async function save_on_source() {
	if (why_not.value || saving.value) return;
	saving.value = true;
	save_failed.value = "";
	try {
		box.value?.flush_number();
		ex.make_column({ ...made.value, key: own_key });
		await ex.save_column(own_key, made.value.label, { update: Boolean(saved_name) });
		props.done(null);
	} catch (e) {
		save_failed.value = e?.messages?.[0] || e?.message || __("It could not be saved");
	} finally {
		saving.value = false;
	}
}
function apply() {
	if (why_not.value) return;
	box.value?.flush_number();
	const out = { ...made.value };
	if (!out.key) out.key = column_key(out.label, taken());
	props.done(out);
}

const root = ref(null);
onMounted(() =>
	setTimeout(() => root.value?.querySelector("input")?.focus({ preventScroll: true }))
);
</script>

<template>
	<div ref="root" class="flex min-w-0 flex-1 flex-col" data-new-column-editor>
		<EditorStep
			:preview="preview"
			:preview_label="__('First rows')"
			:preview_note="preview_note"
			:why_not="why_not"
			:failed="save_failed"
			:apply_label="column ? __('Apply') : __('Add column')"
			:secondary_label="save_label"
			:secondary_busy="saving"
			@apply="apply"
			@secondary="save_on_source"
		>
			<label class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Name") }}</span>
				<TextInput
					v-model="label"
					size="sm"
					:placeholder="__('Name the column')"
					data-column-name
				/>
			</label>

			<template v-if="kind === 'arithmetic'">
				<FormulaBox
					ref="box"
					v-model:tokens="tokens"
					v-model:typed="typed"
					:choices="choices"
					:search="searchable"
					:name="(t) => label_of(t.v)"
					:missing="(t) => !field_of(t.v)"
					:placeholder="__('Pick a field, type a sign, a number')"
					@apply="apply"
				>
					<template #add>
						<Button
							size="sm"
							variant="ghost"
							icon-left="lucide-plus"
							:label="__('Field…')"
							data-formula-field
							@click="add_number_field"
						/>
					</template>
				</FormulaBox>
			</template>

			<template v-else-if="kind === 'days_between'">
				<div v-for="k in [0, 1]" :key="k" class="flex flex-col gap-1.5">
					<span class="text-xs text-ink-gray-5">{{ k ? __("To") : __("From") }}</span>
					<Button
						size="sm"
						class="!justify-start"
						:icon-left="days[k] ? 'lucide-calendar' : 'lucide-plus'"
						:label="day_words(days[k])"
						:data-column-day="k ? 'to' : 'from'"
						@click="pick_day(k)"
					/>
				</div>
			</template>

			<template v-else-if="kind === 'first_set'">
				<div class="flex flex-col gap-1.5">
					<span class="text-xs text-ink-gray-5">{{
						__("The first of these that is set")
					}}</span>
					<div class="flex flex-wrap gap-1">
						<Button
							v-for="(name, k) in first"
							:key="name"
							size="sm"
							icon-right="lucide-x"
							:label="label_of(name)"
							:aria-label="__('Take {0} out', [label_of(name)])"
							@click="first = first.filter((_, j) => j !== k)"
						/>
						<Button
							v-if="first.length < 5"
							size="sm"
							variant="ghost"
							icon-left="lucide-plus"
							:label="__('Field…')"
							data-column-first
							@click="add_first"
						/>
					</div>
				</div>
				<label class="flex flex-col gap-1.5">
					<span class="text-xs text-ink-gray-5">{{ __("Else") }}</span>
					<TextInput
						v-model="otherwise"
						size="sm"
						:placeholder="__('Empty')"
						data-column-else
					/>
				</label>
			</template>

			<template v-else-if="kind === 'text'">
				<div class="flex flex-col gap-1.5">
					<span class="text-xs text-ink-gray-5">{{ __("Of") }}</span>
					<Button
						size="sm"
						class="!justify-start"
						:icon-left="text_field ? 'lucide-type' : 'lucide-plus'"
						:label="text_field ? label_of(text_field) : __('Pick a text field…')"
						data-column-text
						@click="pick_text"
					/>
				</div>
				<div class="flex flex-col gap-1.5">
					<span class="text-xs text-ink-gray-5">{{ __("Take") }}</span>
					<TabButtons v-model="take" :options="TAKES" fluid />
				</div>
				<div class="flex flex-col gap-1.5">
					<span class="text-xs text-ink-gray-5">{{ __("Case") }}</span>
					<TabButtons v-model="text_case" :options="CASES" fluid />
				</div>
			</template>

			<template v-else-if="kind === 'if'">
				<div
					v-for="(b, k) in cases"
					:key="k"
					class="flex flex-col gap-1.5"
					:data-column-case="k"
				>
					<span class="text-xs text-ink-gray-5">{{
						k ? __("Else, when") : __("When")
					}}</span>
					<div class="flex flex-wrap gap-1">
						<template v-for="(f, j) in b.when" :key="j">
							<span v-if="j" class="self-center px-0.5 text-sm text-ink-gray-5">{{
								__("and")
							}}</span>
							<!-- a long condition is cut with an ellipsis, whole on hover (I2) -->
							<Button
								class="max-w-full"
								size="sm"
								icon-right="lucide-x"
								:label="condition_words(f)"
								:title="condition_words(f)"
								:aria-label="__('Take {0} out', [condition_words(f)])"
								@click="b.when = b.when.filter((_, i) => i !== j)"
							/>
						</template>
						<Button
							size="sm"
							variant="ghost"
							icon-left="lucide-plus"
							:label="b.when.length ? __('And…') : __('Condition…')"
							data-column-condition
							@click="add_condition(k)"
						/>
					</div>
					<div class="flex items-center gap-1">
						<TextInput
							v-model="b.then"
							class="flex-1"
							size="sm"
							:placeholder="__('It gives…')"
							data-column-then
						/>
						<Button
							v-if="cases.length > 1"
							size="sm"
							variant="ghost"
							icon="lucide-x"
							:aria-label="__('Remove this case')"
							:tooltip="__('Remove this case')"
							@click="cases = cases.filter((_, j) => j !== k)"
						/>
					</div>
				</div>
				<Button
					class="self-start"
					size="sm"
					variant="ghost"
					icon-left="lucide-plus"
					:label="__('Another case')"
					data-column-another
					@click="cases = [...cases, { when: [], then: '' }]"
				/>
				<label class="flex flex-col gap-1.5">
					<span class="text-xs text-ink-gray-5">{{ __("Else") }}</span>
					<TextInput
						v-model="otherwise"
						size="sm"
						:placeholder="__('Empty')"
						data-column-else
					/>
				</label>
			</template>
			<p v-if="users_words" class="text-p-sm text-ink-gray-6" data-column-users>
				{{ users_words }}
			</p>
			<span class="sr-only">{{ kind_label }}</span>
		</EditorStep>
	</div>
</template>
