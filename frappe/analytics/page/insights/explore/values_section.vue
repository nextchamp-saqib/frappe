<script setup>
// The panel's Values (grammar S1 to S3, I1, I2, A1 to A3, P1 to P5): the numbers the step shows,
// Count when it groups and none is picked. + opens the step picker: Count, "Sum of…" and the rest
// go on to their field, a saved metric, a formula over the other values (an editor step, choice
// 13). A click on a value
// opens its list with what can be done to it on top: Rename (a name of the person's, or the
// product's when left empty), Only where (a filter of its own, the Filters section's steps), Save
// as Metric, Duplicate, and the columns that go beside it; then the values it can change to, its
// own marked. The Count a grouping shows is the product's: the first value takes its place.
import { is_docstatus, value_words } from "../field_words.js";
import { computed, inject, nextTick, ref, watch } from "vue";
import { Button, call, Dialog, TextInput } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../builder_shell/editor_step.vue";
import FormulaEditor from "../builder_shell/formula_editor.vue";
import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import { hold_focus } from "../builder_shell/focus_back.js";
import Section from "../builder_shell/section.vue";
import {
	condition_level,
	fields_level,
	other_filter_level,
	raw_value,
	step_filters,
	values_level,
} from "../builder_shell/levels.js";
import {
	condition_kind,
	condition_said,
	condition_value,
	filter_kind,
	filter_of,
	UNDER,
} from "../builder_shell/conditions.js";
import { amount_unit } from "../builder_shell/amount_unit.js";
import { cell_text, value_formats } from "../builder_shell/result_format.js";
import { field_icon } from "../builder_shell/use_field_picker.js";
import { go, new_metric_href } from "../explore_link.js";
import { resting_on, spec_text } from "./formula.js";
import { against_of, back_words, before_token, token_before } from "./year_before.js";
import { is_related_pick, related_group, related_pick } from "./related_pick.js";
import { kind_of } from "./new_columns.js";
import { describe, describe_dataset } from "./links.js";
import { list_rows } from "./result_columns.js";
import KeepOnly from "./keep_only.vue";
import { number_span, set_span, span_most, span_words, spans_of } from "./number_span.js";
import {
	amount_filter,
	condition_sign,
	one_currency_of,
	keep_only,
	plain_condition,
	value_conditions,
} from "./value_conditions.js";
import {
	before_of,
	INTERVALS,
	number_keys,
	number_label,
	numbers_with,
	numbers_of,
	metric_unit,
	SPEC_AGGREGATES,
	shows_default_count,
	own_value_name,
	renamed,
	show_as_short,
	reads_own_rows,
	SPEC_UNITS,
	value_label,
	value_unit,
	reads_other,
	where_said,
	with_id,
} from "./state.js";

const ex = inject("explore");
const host = useHost();
const step = computed(() => ex.step.value);
const shown = computed(() => (step.value ? numbers_of(step.value) : []));
// a value the engine refused for adding amounts of several currencies: its value says "₹ and $",
// in the result's own words and tone: a choice to make there, not an error (U1)
function symbol(code) {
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
}
const refused_keys = computed(() => new Set(ex.refused?.value?.metrics || []));
const mixed = computed(() => {
	const codes = ex.refused?.value?.currencies || [];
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
// a value read in each currency apart: said on it, as its grouping may not be shown (S2)
function each_currency_at(k) {
	const apart = ex.in_each_currency_keys?.value;
	if (!apart?.size || !step.value) return false;
	return apart.has(number_keys(step.value, label_of, __)[k]);
}
// in place of the item's other words: beside them it pushed the value's name out of a narrow panel
function with_each_currency(value, k) {
	if (!each_currency_at(k)) return value;
	// a level says so in each currency too
	const each =
		value === __("at month end")
			? __("at month end, in each currency")
			: __("in each currency");
	return value && typeof value === "object" ? { ...value, text: each } : each;
}
const names = computed(() => ex.values?.value || ex.labels.value);

// -- a condition on a value (choice 41 B): "Keep only…" in its list, said on its row ("> 1,00,000").
// Held as a filter on its column in the step after, which only filters the result (the spec's).
const keys = computed(() => (step.value ? number_keys(step.value, label_of, __) : []));
const conditions = computed(() =>
	ex.steps ? value_conditions(ex.steps.value, ex.at.value, keys.value) : new Map()
);
const conditions_at = (k) => conditions.value.get(keys.value[k]) || [];
// a new one is made only where a step after may filter this one's result
const keeps = computed(() => Boolean(ex.offers_next?.value) && Boolean(ex.filter_result));
// the value's currency mark, when its column in the result has one currency: "> ₹ 75,000". A
// value in each currency compares each row in its own, so it has none ("> 75,000")
function money_of(key) {
	// a step that only filters the result shows its rows: they are the result then
	const code = one_currency_of(ex.result?.value || ex.rows?.value, key);
	return code ? symbol(code) : "";
}
function sign(f) {
	const { fmt } = value_formats(host);
	return condition_sign(f, { fmt, __, money: money_of(f[0]) });
}
const said_at = (k) =>
	conditions_at(k)
		.map(({ f }) => sign(f))
		.join(__(" and "));
// the row says its condition alone, as the mockup draws it; what it said before is on hover
function with_condition(value, k) {
	return said_at(k) || value;
}
function about_at(n, k) {
	const own = about(n);
	if (!said_at(k)) return own;
	const was = item_value(n);
	const text = typeof was === "string" ? was : was?.text;
	return [text, own].filter(Boolean).join(". ");
}
function keep_rows(n, k) {
	const key = keys.value[k];
	// a Number that needs a period is one figure: there are no groups to keep
	if (!key || n.show_as || refused_at(k) || span.value) return [];
	const field = { fieldname: key, label: label(n, k), fieldtype: "Float" };
	const editor = (f) =>
		!f || plain_condition(f)
			? {
					kind: "editor",
					title: __("Keep only"),
					full: 150,
					component: KeepOnly,
					props: {
						value: f ? { op: f[1] === "<" ? "below" : "above", value: f[2] } : null,
						money: money_of(key),
					},
			  }
			: // a saved condition the editor does not hold (at least, between) opens as Filters do
			  {
					...condition_level(field, { kind: "number" }),
					value: condition_value(f, "number"),
			  };
	const held = conditions_at(k);
	const rows = held.map(({ f }, j) => ({
		key: `keep:${j}`,
		label: __("Keep only {0}", [sign(f)]),
		icon: "lucide-list-filter",
		next: () => editor(f),
	}));
	if (!held.length && keeps.value)
		rows.push({
			key: "keep:new",
			label: __("Keep only…"),
			icon: "lucide-list-filter",
			next: () => editor(null),
		});
	if (held.length) rows.push({ key: "keep:all", label: __("Keep all"), icon: "lucide-x" });
	return rows;
}
// the condition picked, changed or taken away; the step that held only it goes with it
function keep(k, j, value) {
	const key = keys.value[k];
	const filter =
		value == null
			? null
			: value.op === "above" || value.op === "below"
			? amount_filter(key, value)
			: filter_of(key, "number", value);
	if (j < 0) return filter && ex.filter_result(filter);
	const at = conditions_at(k)[j]?.k;
	if (at === undefined) return;
	const out = keep_only(ex.steps.value, ex.at.value, at, filter);
	if (out.steps.length < ex.steps.value.length) ex.remove_step(ex.at.value + 1);
}
function keep_all(k) {
	const held = conditions_at(k);
	for (let j = held.length - 1; j >= 0; j--) keep(k, j, null);
}
// a head of the result's table asks to filter by a value: its Keep only…, under the value's row.
// The ask names this step (Filters passes it on), or the step after it that only filters its
// result, which is not drawn when it holds only conditions on values
const ask = inject("panel_ask", null);
const section_el = ref(null);
watch(
	() => ask?.value,
	(q) => {
		if (!q || !keys.value.includes(q.key)) return;
		const at = ex.at.value;
		const mine =
			(q.kind === "keep" && q.step === at) ||
			(q.kind === "filter" && q.step === at + 1 && conditions.value.size > 0);
		if (!mine) return;
		ask.value = null;
		const k = keys.value.indexOf(q.key);
		// after the head's menu has closed and given the focus back, or the picker closes at once
		setTimeout(() => {
			// the page is an island in its own shadow root: found under the section
			const el = section_el.value?.$el?.querySelector?.(
				`[data-focus-key="value:${at}:${k}"]`
			);
			if (!el) return;
			check_metric_permission();
			const held = conditions_at(k);
			open.value = {
				anchor: el,
				opener: el,
				index: k,
				current: [held.length ? "keep:0" : "keep:new"],
				depth: 1,
			};
		}, 100);
	}
);

// -- a Number that needs a period (choice 42 A): its formula says how far back it reads, "over 3
// months", and its list changes it
const span = computed(() =>
	ex.steps?.value.length === 1 ? number_span(step.value, ex.chart_type?.value) : null
);
const spans = (n) => Boolean(span.value?.ids.includes(n.id)) && !n.show_as;
function span_rows() {
	const { grain } = span.value;
	const most = span_most(step.value, grain);
	return spans_of(span.value).map((x) => {
		const words = span_words({ n: x, grain }, __).replace(/^over /, "");
		return {
			key: `span:${x}`,
			label: words,
			icon: "lucide-calendar-range",
			// the period holds no value that far before its last: the figure would be a dash
			...(most && x >= most
				? {
						disabled: true,
						title: __("The period holds no value {0} before its last", [words]),
				  }
				: {}),
		};
	});
}
const dated = computed(() => Boolean(step.value?.group.some((g) => g.interval)));
const field_of = (name) => ex.fields.value.find((f) => f.fieldname === name) || null;
const label_of = (name) => ex.label_of(ex.at.value, name);
const COMPANY = / \(Company Currency\)$/;

// a column beside a value has the icon of the row that added it
const SHOW_AS_ICON = {
	percent_change: "lucide-trending-up",
	change: "lucide-move-vertical",
	share_of_total: "lucide-percent",
	running_total: "lucide-sigma",
};
function icon(n) {
	if (n.show_as) return SHOW_AS_ICON[n.show_as] || "lucide-percent";
	if (n.kind === "formula") return "lucide-square-function";
	if (n.kind === "saved") return "lucide-circle-check";
	if (n.aggregate && n.aggregate !== "Count") return "lucide-sigma";
	return "lucide-hash";
}
// the name keeps the field's; an amount says its currency at the right, as its twin would (I2)
function label(n, k) {
	return String(names.value[k] || "").replace(COMPANY, "");
}
// the item names a value of its own filter by what it counts, its filter at the right: "Count ·
// where Status is Paid"
function item_label(n, k) {
	// a saved Metric narrowed here says so in its name: "Trial Signups · Country is India"
	if (n.kind === "saved" && n.where?.length && !n.show_as && !own_name(n))
		return __("{0} · {1}", [n.name, where_words(n.where)]);
	if (n.kind !== "field" || !n.where?.length || n.show_as || own_name(n)) return label(n, k);
	return product_name({ ...n, where: [] }).replace(COMPANY, "");
}
// the product's Count, until the person makes it theirs (grammar U8): greyed, with no word (S11)
const default_count = computed(() => shows_default_count(step.value));
function item_value(n) {
	const was = value(n);
	// an amount's currency has a short form, so the field's name keeps its room (critic 4 F-3)
	const unit = currency_short(n, was);
	// another source's name gives way to the value's own: it is said on hover (`about`, R449)
	if (other_doctype(n) && was && !n.where?.length) return { text: was, short: "", more: 0 };
	if (n.kind !== "field" || !n.where?.length || n.show_as || own_name(n))
		return unit ? { text: was, short: unit, more: 0 } : was;
	const where = __("where {0}", [where_words(n.where)]);
	if (!was) return where;
	const text = __("{0} · {1}", [where, was]);
	return unit ? { text, short: __("{0} · {1}", [where, unit]), more: 0 } : text;
}
// "Company Currency" → "Company", "Invoice Currency" → "Invoice": the word that tells the two apart
function currency_short(n, was) {
	if (!was || n.show_as || own_name(n) || other_doctype(n) || n.kind !== "field") return "";
	const word = __("Currency");
	return was.endsWith(` ${word}`) ? was.slice(0, -word.length - 1) : "";
}
function value(n) {
	if (n.show_as) return show_as_short(n.show_as, __);
	// a renamed value still says what it measures: "Net Sales" reads "Sum of Net Total"
	const other = other_doctype(n);
	// a value of another source picked by its fields names itself ("Sum of Grand Total"): its hint
	// is the source, unless its name already says it ("Count of Tickets (Desk)", choice 50 B)
	if (other && n.kind === "field" && reads_other(n) && n.label)
		return n.label.includes(other) ? "" : other;
	if (own_name(n)) {
		const was = n.kind === "saved" ? n.name : product_name(n);
		return other ? __("{0} · {1}", [was, other]) : was;
	}
	// a saved level says so: its value at a period is every row up to the period's end
	const balance = n.kind === "saved" && metric_balances.value.has(n.name);
	if (other) return balance ? __("{0} · at month end", [other]) : other;
	if (balance) return __("at month end");
	if (n.kind === "saved") return n.where?.length ? __("narrowed") : __("metric");
	if (spans(n)) return span_words(span.value, __);
	if (n.kind === "formula") return share_base(n) ? __("share") : __("formula");
	if (!n.field || n.aggregate === "Count") return "";
	// the currency that tells an amount from its twin, by the one rule (amount_unit.js, critic 7
	// #17); an amount with none says nothing here
	const unit = amount_unit(ex.fields.value, step.value.source.name, n.field, __);
	return typeof unit === "object" ? unit.text : "";
}

// -- a value of another DocType (grammar U3, choice 6): it says which, and counts by its own date
// and filters. A saved metric's DocType is the site's to say.
const metric_doctypes = ref({});
const metric_balances = ref(new Set());
// the saved Metrics that count rows: a stage of a funnel can be one of them, narrowed ("Then where…")
const metric_counts = ref(new Set());
// each saved Metric's own filters in words, shown greyed under its value (decision 3 A)
const metric_filters = ref({});
async function learn_metrics(names) {
	const asked = names.filter((m) => !(m in metric_doctypes.value));
	if (!asked.length) return;
	const found = await call("frappe.analytics.page.insights.api.search_metrics", {
		names: asked,
	}).catch(() => []);
	const out = { ...metric_doctypes.value };
	// a Metric on a Dataset is keyed apart: a DocType of the same name is another source
	for (const m of found || []) out[m.name] = m.dataset ? `Dataset:${m.dataset}` : m.doctype;
	metric_doctypes.value = out;
	metric_filters.value = {
		...metric_filters.value,
		...Object.fromEntries((found || []).map((m) => [m.name, m.filter_words || []])),
	};
	const balances = new Set(metric_balances.value);
	for (const m of found || []) if (m.over_time === "to_date") balances.add(m.name);
	metric_balances.value = balances;
	const counts = new Set(metric_counts.value);
	for (const m of found || [])
		if (["count", "count_distinct"].includes(m.spec?.aggregate)) counts.add(m.name);
	metric_counts.value = counts;
	if (ex.level_dates) {
		const dates = { ...ex.level_dates.value };
		for (const m of found || [])
			if (m.over_time === "to_date")
				for (const d of [m.date_field, m.end_date_field].filter(Boolean))
					dates[d] = m.metric_name || m.name;
		ex.level_dates.value = dates;
	}
	// and its unit, which a formula over it follows (U5)
	ex.metric_units.value = {
		...ex.metric_units.value,
		...Object.fromEntries((found || []).map((m) => [m.name, metric_unit(m)])),
	};
	// a growth reads periods before already: "N before" adds nothing beside it
	if (ex.metric_before)
		ex.metric_before.value = {
			...ex.metric_before.value,
			...Object.fromEntries((found || []).map((m) => [m.name, Boolean(m.reads_before)])),
		};
}
// a saved metric shown, or one a formula takes as its own part ("Net Sales ÷ 2")
watch(
	() =>
		shown.value.flatMap((n) =>
			n.kind === "saved"
				? [n.name]
				: (n.parts || []).filter((p) => p.kind === "saved").map((p) => p.name)
		),
	learn_metrics,
	{ immediate: true }
);
// the saved metrics, for the value picker's first group (the source's certified) and its search,
// which finds one of any DocType as "A metric…" does (grammar P4, critic 5 #6)
// Only those the step's filters apply to: a value takes them too.
const own_metrics = ref([]);
watch(
	() =>
		["DocType", "Dataset"].includes(step.value?.source.type)
			? [step.value.source.name, JSON.stringify(step_filters(ex)), step.value.source.type]
			: [null, ""],
	async ([doctype, filters, type]) => {
		own_metrics.value = [];
		if (!doctype) return;
		// two asks, as "A metric…" makes: the list of every DocType's stops at a page
		const own = type === "Dataset" ? { dataset: doctype } : { doctype };
		const [mine, all] = await Promise.all(
			[{ ...own, filters }, { filters }].map((args) =>
				call("frappe.analytics.page.insights.api.search_metrics", args).catch(() => [])
			)
		);
		const seen = new Set((mine || []).map((m) => m.name));
		const found = [...(mine || []), ...(all || []).filter((m) => !seen.has(m.name))];
		if (step.value?.source.name === doctype) own_metrics.value = found;
	},
	{ immediate: true }
);
function other_doctype(n) {
	const s = step.value?.source;
	const self =
		s?.type === "DocType" ? s.name : s?.type === "Dataset" ? `Dataset:${s.name}` : null;
	if (n.kind === "field" && n.doctype) return __(n.doctype);
	// a Dataset's name says what it is: "Sales Invoice (ERP)", no "Dataset" before it (rule 1)
	if (n.kind === "field" && n.dataset && n.dataset !== s?.name) return n.dataset;
	if (n.kind !== "saved" || !(n.name in metric_doctypes.value)) return "";
	const d = metric_doctypes.value[n.name];
	if (!d) return __("several DocTypes");
	if (d === self) return "";
	return d.startsWith("Dataset:") ? d.slice(8) : __(d);
}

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
function value_filters(n) {
	return [
		...step.value.filters,
		...(n.where || []),
		...(n.parts || []).flatMap((p) => p.where || []),
	];
}
// the chart's own columns a value names, by their label: "Save as Metric" saves them on the source
// first, where every chart can use them (decision 1 A)
function own_columns(n) {
	const names = [n.field, ...value_filters(n).map((f) => f[0])].filter(Boolean);
	return [...new Set(names.map((name) => String(name).split(".")[0]).filter(saveable))];
}
// a column of the engine's kinds or a value of related records, on a DocType's or a Dataset's rows:
// one that can be saved on the source (a number in ranges or a date by its grain cannot)
function saveable(name) {
	const c = (step.value?.calculated || []).find((x) => x.fieldname === name);
	if (!ex.save_column || !c) return false;
	return Boolean(c.related || (c.column && kind_of(c.column) !== "period"));
}
function blocked(n) {
	if (!n) return "";
	// whose and for what, as every refusal for a role says it (critic 6 r2 #4)
	if (can_save_metric.value === false) return __("You cannot create metrics");
	if (!reads_own_rows(step.value?.source))
		return __("Only a value of a DocType's or a Dataset's rows");
	if (n.show_as) return __("An added column is saved with the chart");
	// a share of a saved Metric is one Metric; any other formula is one when it names saved
	// Metrics only (ticket 220, C2)
	if (n.kind === "formula" && !share_base(n) && saved_formula(n).unsaved)
		return __("Save {0} as a Metric first: a formula Metric names saved Metrics", [
			saved_formula(n).unsaved,
		]);
	if (n.kind === "formula" && share_base(n) && share_base(n).kind !== "saved")
		return __("Save {0} as a Metric first: a share names a saved Metric", [
			product_name(share_base(n)),
		]);
	if (n.kind === "saved" && !n.aggregate && !n.where?.length && !step.value.filters.length)
		return __("It is saved: narrow it with Only where… to save a variant");
	if (reads_other(n)) return "";
	// a Metric stores the spec's metric, paths and a child table's parent with it; a column the
	// step makes is no field it can name, unless it is saved on the source first (decision 1 A)
	const own = (name) => !field_of(name)?.calculated || saveable(name);
	if (n.field && !own(n.field)) return __("This chart's column is saved with the chart");
	if (value_filters(n).some((f) => !own(f[0])))
		return __("A filter on this chart's column is saved with the chart");
	// a Metric's filters all hold; its page has no "or" yet
	if (step.value.joins?.some((j, k) => k && k < step.value.filters.length && j === "or"))
		return __("A filter joined by or is saved with the chart");
	return "";
}
function actions(n) {
	const own = [];
	// a formula opens in its editor, which names it too; its list is a Back away (A1b, critic 5
	// C-2): the row its current choice is, so the picker opens one step into it
	if (n.kind === "formula" && !n.show_as)
		own.push({
			key: "formula",
			label: __("Change the formula…"),
			icon: "lucide-square-function",
			next: () => ({ kind: "editor", editor: "formula", title: __("Formula") }),
		});
	// a formula is named in its own editor, and an added column after its value
	if (n.kind !== "formula" && !n.show_as)
		own.push({
			key: "act:name",
			label: __("Rename…"),
			icon: "lucide-pencil",
			next: () => ({ kind: "editor", editor: "name", title: __("Rename"), full: 190 }),
		});
	if (n.kind !== "saved" || n.aggregate || n.where?.length || step.value.filters.length)
		own.push(
			{
				key: "act:save_metric",
				label: __("Save as Metric"),
				icon: "lucide-circle-check",
				// not offered before the permission is known: taking it leaves Explore
				disabled: can_save_metric.value !== true || Boolean(blocked(n)),
				title: blocked(n),
				...(own_columns(n).length && !blocked(n)
					? {
							hint: __("also saves {0} on {1}", [
								own_columns(n)
									.map((k) => label_of(k))
									.join(", "),
								__(step.value.source.label || step.value.source.name),
							]),
							hint_always: true,
					  }
					: {}),
				action: "save_metric",
			},
			{
				key: "act:duplicate",
				label: __("Duplicate"),
				icon: "lucide-copy",
				action: "duplicate",
			}
		);
	// a filter of its own, on the step's fields: a value of another DocType has its own; a saved
	// Metric narrowed is a variant of it; a share's narrows both its sides; another formula's are
	// its parts'
	const narrows = !n.show_as && (n.kind === "field" || n.kind === "saved" || share_base(n));
	if (narrows)
		own.splice(1, 0, {
			key: "act:where",
			label: __("Only where…"),
			hint: n.where?.length ? where_words(n.where, n) : "",
			icon: "lucide-filter",
			next: () => where_level(n),
		});
	// a rate of it: the share of its rows where a condition holds (decision 2 A)
	if (!n.show_as && (n.kind === "saved" || (n.kind === "field" && !reads_other(n))))
		own.splice(narrows ? 2 : 1, 0, {
			key: "act:share",
			label: __("Share where…"),
			icon: "lucide-percent",
			next: () => ({
				...filter_fields(),
				title: __("Share where…"),
				placeholder: __("Share where…"),
			}),
		});
	// the next stage of a funnel: the same count with one more condition, below it (ticket 224)
	if (counts_rows(n))
		own.splice(own.findIndex((x) => x.key === "act:share") + 1, 0, {
			key: "act:then",
			label: __("Then where…"),
			icon: "lucide-funnel-plus",
			next: () =>
				stage_conditions({
					...filter_fields(),
					title: __("Then where…"),
					placeholder: __("Then where…"),
				}),
		});
	own.push(...keep_rows(n, shown.value.indexOf(n)));
	const groups = own.length ? [{ label: __("This value"), items: own }] : [];
	if (spans(n)) groups.unshift({ label: __("Over"), items: span_rows() });
	// a column beside a value is one of each kind; a column's own list changes its kind
	const base = n.show_as ? base_of(n) : n;
	const level = base?.kind === "saved" && metric_balances.value.has(base.name);
	const rows = column_rows(n.show_as ? "as:" : "act:").map((row) => {
		// a level already counts everything before: a running total of it is refused (30 C)
		if (level && row.show_as === "running_total")
			return {
				...row,
				disabled: true,
				title: __("{0} is read at month end: it already counts everything before.", [
					base.label || base.name,
				]),
			};
		if (row.show_as === n.show_as) return row;
		if (!base || !beside(base, row.show_as)) return row;
		return { ...row, disabled: true, hint: __("beside it"), title: __("Already beside it") };
	});
	groups.push({
		label: n.show_as ? __("Show it as") : __("Add a column beside it"),
		items: rows,
	});
	return groups;
}
function column_rows(prefix) {
	const row = (action, words) => {
		const r = change_row(action, words, SHOW_AS_ICON[action]);
		return { ...r, key: `${prefix}${action}`, action: `${prefix}${action}`, show_as: action };
	};
	return [
		row("percent_change", __("% change")),
		row("change", __("Change")),
		{ ...row("share_of_total", __("% of total")), hint: "", disabled: false, title: "" },
		{ ...row("running_total", __("Running total")), hint: "", disabled: false, title: "" },
	];
}
// what a column beside a value is made of, but for how it shows and what names it
const plain = ({ id, key, label, show_as, ...x }) => JSON.stringify(x);
function base_of(col) {
	return shown.value.find((m) => !m.show_as && plain(m) === plain(col)) || null;
}
function beside(n, kind) {
	return shown.value.find((m) => m.show_as === kind && plain(m) === plain(n)) || null;
}
// a change from the period before needs a date in Group By: the row says which it adds, by month
const date_label = computed(() => {
	const d = ex.date_field.value;
	return d ? field_of(d)?.label || label_of(d) : "";
});
function change_row(action, words, icon) {
	const row = { key: `act:${action}`, label: words, icon, action };
	if (dated.value) return row;
	if (!date_label.value)
		return { ...row, disabled: true, title: __("Needs a date field to group by") };
	return {
		...row,
		hint: __("adds {0}", [date_label.value]),
		title: __("Groups by {0}, by month, to compare each month with the one before", [
			date_label.value,
		]),
	};
}

// -- a value's own filter (ticket 113): the Filters section's steps, a field then its condition,
// several joined by "and"
// a value of another source's own fields, by its source (`other_filter_level`): what its
// conditions name
const other_fields = ref({});
const other_source = (n) =>
	n?.doctype ? { type: "DocType", name: n.doctype } : { type: "Dataset", name: n?.dataset };
const other_key = (n) => `${other_source(n).type}:${other_source(n).name}`;
function remember_other(n) {
	return (fields) => (other_fields.value = { ...other_fields.value, [other_key(n)]: fields });
}
// a chart opened with a narrowed value of another source: its fields are read once, to name them
function other_field(n, name) {
	const key = other_key(n);
	if (!(key in other_fields.value)) {
		other_fields.value = { ...other_fields.value, [key]: null };
		const s = other_source(n);
		(s.type === "Dataset" ? describe_dataset(s.name) : describe(s.name))
			.then((out) => remember_other(n)(out.fields || []))
			.catch(() => {});
	}
	return (other_fields.value[key] || []).find((f) => f.fieldname === name) || null;
}
function cond_field(name, n = null) {
	if (name === "docstatus")
		return { fieldname: "docstatus", label: __("Document Status"), fieldtype: "Select" };
	const field = n && reads_other(n) ? other_field(n, name) : field_of(name);
	// a child row's document's status, matched as the three words too
	return field && is_docstatus(field) ? { ...field, fieldtype: "Select" } : field;
}
const cond_label = (name, n = null) =>
	cond_field(name, n)?.label || (n && reads_other(n) ? name : label_of(name));
// a condition in the one way a condition is said (`condition_said`, critic 5 A-4): "Status is
// Paid, Overdue", "Grand Total more than 1,000", "Document Status is Submitted"
function where_one(f, n = null) {
	const field = cond_field(f[0], n);
	const kind = filter_kind(field || { fieldtype: "Data" }, f);
	const label = (v) => {
		// a document's status and a Check in words (field_words.js, critic 7 #9)
		return value_words(field || { fieldname: f[0] }, v, __) ?? __(String(v));
	};
	// a whole number reads "30", as the panel's filters say it (ticket 215)
	const { fmt, day } = value_formats(host);
	const each_currency = (ex.in_each_currency?.value?.filters || []).includes(f[0]);
	return condition_said(cond_label(f[0], n), f, kind, { label, fmt, day, __, each_currency });
}
function where_words(where, n = null) {
	return where.map((f) => where_one(f, n)).join(__(" and "));
}
// a stage's condition on a number opens on "at least 1": a stage is those who did it once or more
function stage_conditions(level) {
	const start = (item) =>
		item?.next
			? {
					...item,
					next: (...a) => {
						const l = item.next(...a);
						return l?.kind === "condition" && l.field?.kind === "number"
							? { ...l, field: { ...l.field, start: { op: ">=", value: 1 } } }
							: l;
					},
			  }
			: item;
	return {
		...level,
		groups: level.groups.map((g) => ({ ...g, items: g.items.map(start) })),
		search_only: (level.search_only || []).map(start),
	};
}
const filter_fields = () => {
	const level = fields_level(ex, {
		mode: "filter",
		accept: (f) => !f.each,
		title: __("Only where…"),
		placeholder: __("Only where…"),
	});
	// a value of related records as the condition, its column made on the way (ticket 215)
	const related = related_group(ex, (f) => !f.each);
	return related ? { ...level, groups: [...level.groups, related] } : level;
};
// a value of another source is narrowed by that source's own fields (ticket 241)
const where_fields = (n) =>
	n && reads_other(n)
		? other_filter_level(other_source(n), {
				title: __("Only where…"),
				remember: remember_other(n),
		  })
		: filter_fields();
function where_level(n) {
	if (!n.where?.length) return where_fields(n);
	return {
		title: __("Only where…"),
		placeholder: __("Search the conditions"),
		noun: __("condition"),
		hints: "always",
		groups: [
			{
				label: "",
				items: [
					...n.where.map((f, i) => {
						const other = reads_other(n);
						const field = cond_field(f[0], n) || { fieldname: f[0], label: f[0] };
						const kind = filter_kind(field, f);
						return {
							key: `where:${i}`,
							label: where_one(f, n),
							// × on the row, or Delete: the condition goes, the list stays open
							remove: () => {
								const k = open.value.index;
								write_where(k, shown.value[k].where.toSpliced(i, 1));
								const now = shown.value[k];
								return now.where?.length ? where_level(now) : null;
							},
							icon: field_icon(field),
							field: other ? { ...field, other: true } : field,
							next: () => ({
								...condition_level(field, {
									kind,
									fiscal: Boolean(ex.sources?.value?.fiscal_year),
									doctype: other
										? n.doctype || null
										: field.via || step.value?.source?.type !== "DocType"
										? null
										: step.value.source.name,
								}),
								value: condition_value(f, kind),
							}),
						};
					}),
					{
						key: "where:add",
						label: __("And where…"),
						icon: "lucide-plus",
						next: () => where_fields(n),
					},
				],
			},
		],
	};
}
// A formula's text and parts as a Metric holds them (ticket 220, C2): each value it names, its own
// part or another value of the chart, is a saved Metric (narrowed or not), read in its own period
// or N periods before. `unsaved` names the first that is not one, or is shown another way.
function saved_formula(n) {
	const parts = [];
	let unsaved = "";
	const part_of = (x, offset) => {
		if (!x || x.kind !== "saved" || x.show_as) {
			unsaved ||= x ? product_name(x) : __("a value");
			return "x";
		}
		const filters = x.where?.length ? x.where.map((f) => [...f]) : null;
		// read as another value of its rows (C4): "Recurring Revenue: Sum of Credits" is its own part
		const other = x.aggregate
			? { aggregate: x.aggregate, ...(x.field ? { field: x.field } : {}) }
			: null;
		const same = parts.find(
			(p) =>
				p.metric === x.name &&
				JSON.stringify(p.filters || null) === JSON.stringify(filters) &&
				JSON.stringify(p.offset || null) === JSON.stringify(offset || null) &&
				(p.aggregate || null) === (other?.aggregate || null) &&
				(p.field || null) === (other?.field || null)
		);
		if (same) return same.key;
		const key = `p${parts.length + 1}`;
		parts.push({
			metric: x.name,
			key,
			...(other || {}),
			...(filters ? { filters } : {}),
			...(offset ? { offset } : {}),
		});
		return key;
	};
	const formula = spec_text(n.tokens || [], (t) => {
		if (t.part !== undefined) return part_of(n.parts?.[t.part]);
		const x = shown.value.find((v) => v.id === before_of(t.v));
		const before = token_before(t.v);
		if (!before) return part_of(x);
		const back = before.back === undefined ? step.value.year_back || null : before.back;
		return part_of(x, against_of(back));
	});
	return { formula, parts, unsaved };
}
// -- a share (decision 2 A): the value's rows where a condition holds, over all its rows, as one
// formula whose two parts count the same rows. "Only where…" on it narrows both.
function share_base(n) {
	if (n?.kind !== "formula" || n.parts?.length !== 2) return null;
	const t = n.tokens || [];
	if (t.length !== 3 || t[0].part !== 0 || t[1].op !== "/" || t[2].part !== 1) return null;
	const [{ where: some = [], ...part }, { where: all = [], ...whole }] = n.parts;
	if (JSON.stringify(part) !== JSON.stringify(whole) || some.length <= all.length) return null;
	if (JSON.stringify(some.slice(0, all.length)) !== JSON.stringify(all)) return null;
	return n.parts[1];
}
// a count of the step's rows, or a saved Metric that counts them, as it is: a funnel's stage
function counts_rows(n) {
	if (!n || n.show_as) return false;
	if (n.kind === "field")
		return !reads_other(n) && ["Count", "Count Distinct"].includes(n.aggregate || "Count");
	return n.kind === "saved" && !n.aggregate && metric_counts.value.has(n.name);
}
// the next stage: the value with one more condition, below it and the columns beside it, named by
// its condition ("Set Up at least 1"), so a Funnel reads each stage within the one before
function add_stage(k, value, path) {
	const n = shown.value[k];
	const cond = condition_from(path, value);
	if (!cond) return;
	const { id, key, label: _named, show_as, ...base } = n;
	const numbers = [...shown.value];
	let at = k + 1;
	while (at < numbers.length && numbers[at].show_as) at++;
	// the stages below it that are within it go within the new one too: a funnel stays a chain
	const within = (x) =>
		!x.show_as &&
		x.kind === n.kind &&
		x.name === n.name &&
		x.field === n.field &&
		(x.aggregate || null) === (n.aggregate || null) &&
		JSON.stringify((x.where || []).slice(0, (n.where || []).length)) ===
			JSON.stringify(n.where || []);
	for (let j = at; j < numbers.length; j++) {
		const x = numbers[j];
		if (!within(x)) continue;
		const where = (x.where || []).toSpliced((n.where || []).length, 0, cond);
		numbers[j] = { ...narrowed_label(x, where), where };
	}
	const page = open.value?.opener?.getRootNode?.();
	set_numbers(numbers.toSpliced(at, 0, { ...base, where: [...(base.where || []), cond] }));
	rename(at, where_one(cond));
	// the focus goes to the new stage, so Then where… chains on from it
	const new_stage = `value:${ex.at.value}:${at}`;
	hold_focus(() => page?.querySelector?.(`[data-focus-key="${new_stage}"]`));
}
function add_share(k, value, path) {
	const n = shown.value[k];
	const cond = condition_from(path, value);
	if (!cond) return;
	const { id, key, label: _named, show_as, ...base } = n;
	const share = with_id({
		kind: "formula",
		tokens: [{ part: 0 }, { op: "/" }, { part: 1 }],
		parts: [{ ...base, where: [...(base.where || []), cond] }, base],
		format: "percent",
	});
	share.label = share_words(share, []);
	const numbers = [...shown.value];
	let at = k + 1;
	while (at < numbers.length && numbers[at].show_as) at++;
	set_numbers(numbers.toSpliced(at, 0, share));
}
// a share's name, which follows what narrows it: "Share of Trial Signups where Days to First Paid
// at most 30, counting only those where Signed Up at least 30 days ago", as its Metric page says
function share_words(n, where) {
	const base = share_base(n);
	const cond = n.parts[0].where.slice((base.where || []).length);
	const words = __("Share of {0} where {1}", [part_label(base), where_words(cond)]);
	return where?.length
		? __("{0}, counting only those where {1}", [words, where_words(where)])
		: words;
}
// the product's name of a saved Metric narrowed here or of a share, for `where`: a name the
// person gave stays, one the product gave follows the filters, also when reopened from a spec
function narrowed_label(n, where) {
	if (n.show_as || !n.label) return n;
	// a share named before its name followed "Only where…" says only its condition
	if (share_base(n))
		return [share_words(n, n.where), share_words(n, [])].includes(n.label)
			? { ...n, label: share_words(n, where) }
			: n;
	if (n.kind !== "saved") return n;
	const was = n.where?.length ? __("{0} · {1}", [n.name, where_words(n.where)]) : n.name;
	if (n.label !== was) return n;
	const { label: _was, ...rest } = n;
	return rest;
}
// what is said greyed under a value: a saved Metric's own filters, a share's "only where"
function under(n) {
	if (n.show_as) return "";
	// what narrows it here, then its own filters: the line is cut at its end, and a funnel's
	// stages differ by what was added here (224's review)
	if (n.kind === "saved")
		return [
			...(n.where?.length ? [where_words(n.where)] : []),
			...(metric_filters.value[n.name] || []),
		].join(__(" and "));
	if (share_base(n) && n.where?.length)
		return __("counting only those where {0}", [where_words(n.where)]);
	if (n.kind === "field" && reads_other(n) && n.where?.length) return where_words(n.where, n);
	return "";
}

// what a value holds beyond its name, on hover: what narrows it, and that a value of another
// DocType counts by its own date and filters (quiet screens, rule 2: never a line under it)
function about(n) {
	const own = under(n);
	const other = other_doctype(n);
	if (!other) return own;
	const why = __("Of {0}. Counts by its own date, with its own filters and the chart's", [
		other,
	]);
	return own ? `${own}. ${why}` : why;
}

// the filter a condition step made: on the row's field, kept as it was matched when it was opened
function condition_from(path, value, old = null) {
	const row = [...path].reverse().find((p) => p.field);
	if (!row) return undefined;
	// another source's field is that source's own: never taken into the step
	const name =
		row.field.fieldname === "docstatus" || row.field.other
			? row.field.fieldname
			: ex.take(row.field);
	const field = { ...row.field, fieldname: name };
	const same = old && old[0] === name;
	const kind = same ? filter_kind(field, old) : condition_kind(field);
	const tree = field.tree || (same && old[1] === UNDER);
	return filter_of(name, kind, value, raw_value(field), { tree });
}
function set_where(k, value, path) {
	const n = shown.value[k];
	const at = path.find((p) => /^where:\d+$/.test(p.key));
	const i = at ? Number(at.key.slice("where:".length)) : -1;
	const where = [...(n.where || [])];
	const filter = condition_from(path, value, i >= 0 ? where[i] : null);
	if (filter === undefined) return;
	if (i >= 0 && filter) where[i] = filter;
	else if (i >= 0) where.splice(i, 1);
	else if (filter) where.push(filter);
	else return;
	write_where(k, where);
}
function write_where(k, where) {
	const n = shown.value[k];
	// the columns beside it are copies of it, and count the same rows
	const numbers = [...shown.value];
	numbers[k] = { ...narrowed_label(n, where), where };
	for (let j = k + 1; j < numbers.length && numbers[j].show_as; j++) {
		if (plain(numbers[j]) !== plain(n)) break;
		numbers[j] = { ...numbers[j], where };
	}
	set_numbers(numbers);
}

// -- the picker
const open = ref(null); // {anchor, opener, index, current, depth}
const root = computed(() => {
	if (!open.value) return null;
	const n = open.value.index >= 0 ? shown.value[open.value.index] : null;
	// a value's actions: read when can_save_metric is known, so a refused Save says so
	void can_save_metric.value;
	const level = values_level(ex, { saved: own_metrics.value, others: true });
	// a value of related records, summed or averaged as it is: no grouping first (ticket 215)
	const related = !n && related_group(ex, (f) => f.can_aggregate);
	if (related) level.groups.push(related);
	// the way to a second step (grammar S5): the grouped result's rows counted, not grouped again
	if (!n && ex.offers_next?.value)
		level.groups.push({
			label: __("The result"),
			items: [
				{
					key: "__count_result",
					label: __("Count of the result's rows"),
					icon: "lucide-corner-down-right",
					count_result: true,
				},
			],
		});
	if (!n) return level;
	// what can be done to it first, then what it can change to, its own marked with its field
	const current = open.value.current;
	const field = current.length > 1 && n.kind === "field" ? field_of(n.field) : null;
	// every kind (Count, Sum of…, Average of…, a saved metric, a formula), then the certified
	// metrics: the first group alone was the certified metrics whenever any exist (critic 6 #42)
	const kinds = level.groups.find((g) => !g.label)?.items || [];
	const items = kinds.map((it) =>
		it.key === current[0] && field ? { ...it, hint: field.label } : it
	);
	const certified = level.groups.filter((g) => g.label && g.items !== kinds);
	return {
		...level,
		placeholder: __("Change the value…"),
		top_first: true,
		// a column beside a value follows its value: its own list is what it shows
		groups: n.show_as
			? actions(n)
			: [...actions(n), { label: __("Change it to"), items }, ...certified],
		search_only: n.show_as ? [] : level.search_only,
	};
});
function current_of(n) {
	if (n.show_as) return [`as:${n.show_as}`];
	if (n.kind === "formula") return ["formula"];
	if (n.kind === "saved") return ["saved", `saved:${n.name}`];
	// a value of another DocType is none of this source's
	if (reads_other(n)) return [];
	const agg = n.aggregate || "Count";
	if (agg === "Count") return ["Count"];
	return [agg, `${agg}:${n.field}`];
}
function add({ anchor, opener }) {
	open.value = { anchor, opener, index: -1, current: [], depth: 0 };
}
function edit(el, k) {
	check_metric_permission();
	// opened at its top, so what can be done to it is one step away (ticket 113)
	open.value = {
		anchor: el,
		opener: el,
		index: k,
		current: spans(shown.value[k]) ? [`span:${span.value.n}`] : current_of(shown.value[k]),
		// a formula opens in its editor, its list a Back away; a share opens on what can be done
		// to it (Only where…, Save as Metric), its formula one step on (ticket 220, L1)
		depth:
			shown.value[k].kind === "formula" &&
			!shown.value[k].show_as &&
			!share_base(shown.value[k]) &&
			!spans(shown.value[k])
				? 1
				: 0,
	};
}
const editing = computed(() => (open.value?.index >= 0 ? shown.value[open.value.index] : null));
// a formula of the step saves as a Metric from its editor too: Save as Metric is not a Back away
// behind the editor (ticket 221)
const formula_saveable = computed(
	() =>
		editing.value?.kind === "formula" &&
		!editing.value.show_as &&
		can_save_metric.value === true &&
		!blocked(editing.value)
);
function save_formula(done, out) {
	const k = open.value.index;
	done(out);
	nextTick(() => act("save_metric", k));
}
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
	if (is_related_pick(path)) return take_related(k, path, value);
	if (path[0]?.key === "act:where") return set_where(k, value, path);
	// a span or a condition of the value's own (choices 42 A, 41 B)
	const own = String((path[0] || item)?.key || "");
	if (own.startsWith("span:")) return set_span(step.value, Number(own.slice(5)));
	if (own === "keep:all") return keep_all(k);
	if (own.startsWith("keep:"))
		return keep(k, own === "keep:new" ? -1 : Number(own.slice(5)), value);
	if (path[0]?.key === "act:share") return add_share(k, value, path);
	if (path[0]?.key === "act:then") return add_stage(k, value, path);
	if (path[0]?.count_result) return ex.count_result();
	if (last?.action) return act(last.action, k);
	if (value && "rename" in value) return rename(k, value.rename);
	let n = value && typeof value === "object" && value.kind ? value : last?.number;
	if (!n) return;
	const old = k >= 0 ? numbers[k] : null;
	// its own row picked again changes nothing
	if (old?.kind === "field" && n.kind === "field" && !reads_other(n) && !reads_other(old)) {
		if ((n.aggregate || "Count") === (old.aggregate || "Count") && n.field === old.field)
			return;
		// a value changed keeps its own filter
		if (old.where?.length) n = { ...n, where: old.where };
		// and the currency it says of its field, while it is still an amount of that field
		if (old.currency && n.field === old.field && !/^Count/.test(n.aggregate || "Count"))
			n = { ...n, currency: old.currency };
	}
	// a saved Metric's value changed to another of its rows' fields: the same rows, its filters and
	// currency, another value (ticket 220, C4). Another Metric, a formula or a count of another
	// DocType is a value of its own
	if (old?.kind === "saved" && n.kind === "field" && !reads_other(n) && !old.show_as) {
		n = {
			kind: "saved",
			name: old.name,
			aggregate: n.aggregate || "Count",
			...(n.field && n.aggregate !== "Count" ? { field: n.field } : {}),
			...(old.where?.length ? { where: old.where } : {}),
		};
	}
	// an added column keeps what it shows when its value changes
	if (old?.show_as) n = { ...n, show_as: old.show_as };
	// a changed value is the same value: what names it follows the change, a name the person
	// wrote stays theirs
	if (old) {
		const named = own_name(old);
		numbers[k] = { ...n, id: old.id, ...(named ? { label: named, key: old.key } : {}) };
		if (!numbers[k].key) delete numbers[k].key;
		// what a later step rests on it (a filter on its column) goes with the change: asked
		// first, naming it, never silently (A4, N6, critic 5 C-10)
		const later = ex.gone_with((s) => (s.numbers = numbers));
		if (later.length) return (asking.value = { k, resting: [], later, change: numbers });
		// the groups a currency way added for the value as it was go (critic 7 #8, S1)
		ex.drop_way_groups(ex.at.value);
		return set_numbers(numbers);
	}
	set_numbers(
		numbers_with(ex.steps.value, ex.at.value, with_id(n), { label_of: ex.label_of, __ })
	);
}

// a related value picked: its column is made, and the picker opens again on it, as a condition of
// the value's "Only where…" or as "Sum of" it
function take_related(k, path, value) {
	const field = related_pick(path, value, step.value.calculated);
	if (!field) return;
	const name = ex.take(field);
	if (!["act:where", "act:share", "act:then"].includes(path[0]?.key))
		// the value is added at once as the sum of its column over the rows (a count of plan moves
		// each, summed); its item changes the aggregate (ticket 215)
		return picked({
			item: null,
			value: { kind: "field", aggregate: "Sum", field: name },
			path: [],
		});
	// a value's own filter: the condition on the column
	const n = k >= 0 ? shown.value[k] : null;
	const current = ["act:share", "act:then"].includes(path[0]?.key)
		? [path[0].key, name]
		: [...(n?.where?.length ? ["act:where", "where:add"] : ["act:where"]), name];
	const { anchor, opener } = open.value;
	nextTick(() => {
		open.value = { anchor, opener, index: k, current, depth: current.length };
	});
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
// its own columns saved on the source first, under the same keys: the Metric names them as fields
async function save_metric(n) {
	try {
		for (const key of own_columns(n)) await ex.save_column(key);
	} catch (e) {
		saving_error.value = e?.messages?.[0] || e?.message || __("It could not be saved");
		return;
	}
	ex.leave_kept(() => go(host, new_metric_href(metric_doc(n))));
}
const saving_error = ref("");
function act(action, k) {
	const n = shown.value[k];
	const numbers = [...shown.value];
	const { id, key, ...copy } = n;
	if (action === "duplicate") {
		// a name of its own, "Trial Signups (2)": two columns of one name cannot be told apart
		// a copy of a copy is the next of the same name, "Count (3)", never "Count (2) (2)"; each
		// goes after the last of its name, so they read in order
		const labels = shown.value.map((x) => number_label(x, label_of, __));
		const base = labels[k].replace(/ \(\d+\)$/, "");
		const taken = new Set(labels);
		let i = 2;
		while (taken.has(`${base} (${i})`)) i += 1;
		const same = (l) =>
			l === base || (l.startsWith(base) && /^ \(\d+\)$/.test(l.slice(base.length)));
		const last = labels.findLastIndex(same);
		return set_numbers(
			numbers.toSpliced(Math.max(last, k) + 1, 0, { ...copy, label: `${base} (${i})` })
		);
	}
	// the metric's page, new, with this value's fields: it is named and saved there
	if (action === "save_metric") return save_metric(n);
	if (action.startsWith("as:")) return show_as(k, action.slice("as:".length));
	if (action.startsWith("act:")) action = action.slice("act:".length);
	if (beside(n, action)) return;
	const added = { ...copy, show_as: action };
	if (n.label) added.label = `${n.label}: ${show_as_short(action, __)}`;
	// a change from the period before groups by the date the numbers read, by month
	if (["change", "percent_change"].includes(action)) add_month();
	// after the columns already beside it, in the order they were added
	let at = k + 1;
	while (at < numbers.length && numbers[at].show_as) at++;
	set_numbers(numbers.toSpliced(at, 0, added));
}
// the month a change added to Group By goes with the last change column, as it came
let month_added = null;
function add_month() {
	if (dated.value) return;
	const month = INTERVALS.find((i) => i.label === "Month").value;
	month_added = { field: ex.date_field.value, interval: month };
	step.value.group = [...step.value.group, month_added];
}
function drop_month() {
	if (!month_added) return;
	if (shown.value.some((m) => ["change", "percent_change"].includes(m.show_as))) return;
	const { field, interval } = month_added;
	month_added = null;
	step.value.group = step.value.group.filter(
		(g) => !(g.field === field && g.interval === interval)
	);
}
// a column beside a value changes what it shows; a name the person gave it says the new kind
function show_as(k, kind) {
	const n = shown.value[k];
	if (kind === n.show_as) return;
	if (["change", "percent_change"].includes(kind)) add_month();
	const was = `: ${show_as_short(n.show_as, __)}`;
	const label = n.label?.endsWith(was)
		? `${n.label.slice(0, -was.length)}: ${show_as_short(kind, __)}`
		: n.label;
	const numbers = [...shown.value];
	numbers[k] = { ...n, show_as: kind, ...(label ? { label } : {}) };
	set_numbers(numbers);
	drop_month();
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
	// and what a later step rests on it (a filter on its column), named the same way (critic 4 F-2)
	const later = ex.gone_with((s) => {
		s.numbers = shown.value.filter((x, i) => i !== k && !resting.includes(x));
	});
	if (resting.length || later.length) return (asking.value = { k, resting, later });
	set_numbers(shown.value.filter((_, i) => i !== k));
	drop_month();
	drop_way_group();
}
// the groups a currency way added go with the last amount they kept apart (S2: Group By does not
// show them, so none may stay unseen)
function drop_way_group() {
	const amount = (n) => n.kind === "field" && field_of(n.field)?.fieldtype === "Currency";
	if (!shown.value.some(amount)) ex.drop_way_groups(ex.at.value);
}
const asking = ref(null);
function remove_with_formulas() {
	const { k, resting, later, change } = asking.value;
	asking.value = null;
	if (later.length) ex.asked();
	if (change) {
		ex.drop_way_groups(ex.at.value);
		return set_numbers(change);
	}
	set_numbers(shown.value.filter((x, i) => i !== k && !resting.includes(x)));
	drop_month();
	drop_way_group();
}
const asking_words = computed(() => {
	if (!asking.value) return "";
	const { k, resting, later, change } = asking.value;
	if (change)
		return __("Change {0} to {1}, and remove {2}?", [
			label(shown.value[k], k),
			own_name(change[k]) || product_name(change[k]),
			later.join(", "),
		]);
	const names = resting.map((x) => label(x, shown.value.indexOf(x)));
	const parts = [...later];
	if (names.length === 1) parts.unshift(__("the formula {0}", [names[0]]));
	else if (names.length) parts.unshift(__("the formulas {0}", [names.join(", ")]));
	return __("Remove {0} and {1}?", [label(shown.value[k], k), parts.join(", ")]);
});

// -- a formula's editor: the other values, each by its id, and the result's last row. A formula
// that rests on the one being edited is not offered: the two would name each other.
const others = computed(() => {
	const loops = editing.value?.id ? resting_on(shown.value, [editing.value.id]) : [];
	const values = shown.value
		.map((n, k) => ({ n, k }))
		.filter(({ n }) => n !== editing.value && !loops.includes(n));
	// a value N periods before, beside it ("Months before, beside it…"): a formula reads it too,
	// as compound growth does
	const s = step.value;
	const grain = SPEC_UNITS[s?.group.find((g) => g.interval)?.interval];
	const before_value = (n, k, back) => ({
		id: before_token(n.id, back),
		label: __("{0}, {1}", [chip_label(n, k), back_words(back, grain, __).toLowerCase()]),
		format: format_of(n),
	});
	const before =
		s?.year_before === "beside" && grain
			? values
					.filter(({ n }) => n.kind !== "formula" && !n.show_as)
					.map(({ n, k }) => before_value(n, k, s.year_back || null))
			: [];
	// the values some periods before the formula already names keep their own N, whatever the
	// step's "beside it" says now
	for (const t of editing.value?.tokens || []) {
		const b = token_before(t.v);
		const at = b && values.find(({ n }) => n.id === b.id);
		if (!at || before.some((x) => x.id === t.v)) continue;
		before.push({ ...before_value(at.n, at.k, b.back ?? s?.year_back ?? null), id: t.v });
	}
	return [
		...values.map(({ n, k }) => ({ id: n.id, label: chip_label(n, k), format: format_of(n) })),
		...before,
	];
});
// a column beside a value says what it shows, so its chip is not its value's twin
function chip_label(n, k) {
	return n.show_as ? `${label(n, k)}: ${show_as_short(n.show_as, __)}` : label(n, k);
}
// a value's unit by the one rule the spec is written by (`value_unit`, critic 6 #7)
function format_of(n) {
	return value_unit(n, {
		field_type: (f, x) => (reads_other(x) ? null : field_of(f)?.fieldtype),
		metric_units: ex.metric_units.value,
		values: shown.value,
	});
}
// a saved Metric narrowed in the formula says so, as its item does: the two sides of a share differ
const part_label = (p) =>
	!p
		? ""
		: p.kind === "saved" && p.where?.length && !p.show_as
		? __("{0} · {1}", [p.name, where_words(p.where)])
		: value_label(p, label_of, __);
// a value of the formula's own, picked as a step of the same picker, named by what it is. "Only
// where…" first gives it a filter of its own, as a value's own list does
async function pick_own_part(pick_field) {
	const where = [];
	for (;;) {
		const got = await pick_field(own_part_level(where), null);
		if (!got) return null;
		if (got.path?.[0]?.key !== "own:where") {
			// a saved metric's unit, which the formula's Show as follows, before it is shown
			if (got.number?.kind === "saved") await learn_metrics([got.number.name]);
			return got.number ? (where.length ? { ...got.number, where } : got.number) : null;
		}
		const filter = condition_from(got.path, got.value);
		if (filter) where.push(filter);
	}
}
function own_part_level(where) {
	const level = values_level(ex, { formula: false, saved: own_metrics.value });
	const row = {
		key: "own:where",
		label: where.length ? __("And where…") : __("Only where…"),
		icon: "lucide-filter",
		next: filter_fields,
	};
	return {
		...level,
		title: where.length
			? __("Value of its own, where {0}", [where_words(where)])
			: __("Value of its own"),
		groups: [{ label: "", items: [row] }, ...level.groups],
	};
}
// what a formula gives on the result's last row; where a group keeps currencies apart, on each
// row of the last period, one per currency or company, each in its own currency (U5, critic 5 C-3)
const sample = computed(() => {
	const r = ex.result?.value;
	const last = r?.rows?.[r.rows.length - 1];
	if (!last || !step.value || ex.at.value !== ex.steps.value.indexOf(step.value)) return null;
	const keys = number_keys(step.value, label_of, __);
	const at = (name) => r.columns.findIndex((c) => c.name === name);
	const cell = (row, name) => (Array.isArray(row) ? row[at(name)] : row[name]);
	const time = r.columns.find((c) => c.kind === "time");
	const apart = r.columns.filter((c) => c.currency_group);
	const rows =
		apart.length && r.rows.length > 1
			? r.rows.filter((row) => !time || cell(row, time.name) === cell(last, time.name))
			: [last];
	// the currency of each row, as the amount the formula reads says it
	const amount = r.columns.find((c) => c.currency_field || c.currency_by);
	const currency_of = (row) =>
		amount?.currency_field
			? cell(row, amount.currency_field)
			: amount?.currency_by
			? amount.currency_by.currencies[cell(row, amount.currency_by.field)]
			: one_currency(r.columns);
	const head = apart[0] || r.columns.find((c) => c.kind !== "metric");
	return rows.map((row) => {
		// the row's name as the result writes it: "Nov 2026", "USD"
		const shown_head =
			head &&
			list_rows([head], [{ [head.name]: cell(row, head.name) }], {
				locale: host.locale,
				__,
			})[0];
		return {
			label: head ? String(shown_head[head.name] ?? "") : __("Now"),
			currency: currency_of(row),
			value_of: (t) => {
				const k = shown.value.findIndex((x) => x.id === t.v);
				return k >= 0 && at(keys[k]) >= 0 ? cell(row, keys[k]) : null;
			},
		};
	});
});
// the one currency of the result's amounts, said by a column or by its one currency read (a
// reader of one company: Kaveri's ₹, critic 6 #7)
function one_currency(columns) {
	const amounts = columns.filter((c) => c.kind === "metric" && c.format === "Currency");
	const found = new Set(
		amounts.flatMap((c) => (c.currency ? [c.currency] : c.currencies || []))
	);
	return found.size === 1 ? [...found][0] : null;
}
// as the result's table writes a number, in the formula's unit (C-24: one way to write it)
function format_value(x, unit, currency) {
	const type =
		unit === "currency" && currency ? "currency" : unit === "percent" ? "percent" : "number";
	return cell_text(x, { type, currency }, {}, host.locale, host.number_formats) ?? String(x);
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

// Save as Metric: the value as the Metric it would store (`metric/metric_spec.js`'s shape) and
// the name offered for it
function metric_doc(n) {
	const s = step.value;
	const date_field = ex.date_field.value;
	const filters = [
		...s.filters.filter(
			(f) => !(f[0] === date_field && ["timespan", "between"].includes(f[1]))
		),
		...(n.where || []),
	];
	// a saved Metric narrowed: a variant of it, which follows it (decision 3 A)
	if (n.kind === "saved") {
		const spec = { version: 3, metric: n.name };
		if (filters.length) spec.filters = filters.map((f) => [...f]);
		// the same rows, another value (ticket 220, C4)
		if (n.aggregate) spec.aggregate = SPEC_AGGREGATES[n.aggregate] || "count";
		if (n.aggregate && spec.aggregate !== "count" && n.field) spec.field = n.field;
		const named = n.aggregate ? product_name(n) : n.name;
		return {
			name:
				own_name(n) ||
				(filters.length ? __("{0} · {1}", [named, where_words(filters)]) : named),
			spec,
		};
	}
	// a share of a saved Metric: one Metric, its "only where" and the chart's filters on both sides
	const base = share_base(n);
	if (base) {
		const only = [...filters, ...(base.where || [])];
		const spec = {
			version: 3,
			formula: "{part} / {whole}",
			parts: [
				{
					metric: base.name,
					key: "part",
					filters: n.parts[0].where.slice((base.where || []).length).map((f) => [...f]),
				},
				{ metric: base.name, key: "whole" },
			],
			format: "percent",
		};
		if (only.length) spec.filters = only.map((f) => [...f]);
		return { name: n.label || product_name(n), spec };
	}
	// a formula of saved Metrics: one Metric whose parts name them, each at its own period
	if (n.kind === "formula") {
		const { formula, parts } = saved_formula(n);
		const spec = { version: 3, formula, parts, format: format_of(n) };
		if (filters.length) spec.filters = filters.map((f) => [...f]);
		return { name: n.label || product_name(n), spec };
	}
	const field = field_of(n.field);
	const aggregate = SPEC_AGGREGATES[n.aggregate || "Count"] || "count";
	const of_value = (spec) => {
		if (aggregate !== "count" && n.field) spec.field = n.field;
		if (n.currency) Object.assign(spec, { format: "currency", currency: n.currency });
		return spec;
	};
	// a value of another DocType is a Metric of that DocType, by its own date and filters: the
	// step's are on its own DocType's fields
	if (reads_other(n)) {
		const spec = of_value(
			n.dataset
				? { version: 2, dataset: n.dataset, aggregate }
				: { version: 1, doctype: n.doctype, aggregate }
		);
		if (n.parent_doctype) spec.parent_doctype = n.parent_doctype;
		if (n.where?.length) spec.filters = n.where.map((f) => [...f]);
		if (n.date_field) spec.date_field = n.date_field;
		return { name: own_name(n) || product_name(n), spec };
	}
	const spec =
		s.source.type === "Dataset"
			? { version: 2, dataset: s.source.name }
			: { version: 1, doctype: s.source.name };
	if (s.source.parent_doctype) spec.parent_doctype = s.source.parent_doctype;
	spec.aggregate = aggregate;
	if (filters.length) spec.filters = filters.map((f) => [...f]);
	if (field?.fieldtype === "Currency" && aggregate !== "count_distinct")
		spec.format = "currency";
	of_value(spec);
	// a date the step makes (a new column) is no field of the DocType: the Metric has no date
	const own_date = date_field && field_of(date_field);
	if (own_date && !own_date.calculated) spec.date_field = date_field;
	// its name is what the value says: the person's, else the product's with its filters, never
	// a bare "Count" for a filtered count (grammar N5)
	const name =
		own_name(n) ||
		(filters.length
			? __("{0} where {1}", [product_name({ ...n, where: [] }), where_words(filters)])
			: product_name(n));
	return { name, spec };
}
</script>

<template>
	<Section
		ref="section_el"
		:title="__('Values')"
		:add_label="__('Add a value')"
		:adding="open?.index === -1"
		:count="shown.length"
		data-section-values
		@add="add"
	>
		<template v-for="(n, k) in shown" :key="k">
			<Item
				:icon="icon(n)"
				:label="default_count ? '' : item_label(n, k)"
				:placeholder="default_count ? item_label(n, k) : ''"
				:value="
					default_count
						? ''
						: refused_at(k) || with_condition(with_each_currency(item_value(n), k), k)
				"
				:removable="Boolean(step.numbers.length)"
				:active="open?.index === k"
				:focus_key="`value:${ex.at.value}:${k}`"
				:data-row="`value:${k}`"
				:data-keeps="conditions_at(k).length ? `${ex.at.value + 1}:${keys[k]}` : null"
				@open="(el) => edit(el, k)"
				@remove="remove(k)"
				:about="about_at(n, k)"
				@move="(d) => move(k, d)"
			/>
		</template>
		<p v-if="saving_error" class="text-p-sm text-ink-red-4" data-values-save-error>
			{{ saving_error }}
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
				:narrowed_by="editing?.where?.length ? where_words(editing.where) : ''"
				:sample="sample"
				:format_value="format_value"
				:done="done"
				:secondary_label="__('Save as Metric')"
				:secondary="formula_saveable ? (out) => save_formula(done, out) : null"
			/>
		</template>
	</PickerPopover>
	<Dialog
		size="md"
		:open="Boolean(asking)"
		:title="asking?.change ? __('Change a value in use') : __('Remove a value a formula uses')"
		@update:open="(v) => v || (asking = null)"
	>
		<p class="text-p-base text-ink-gray-7" data-ask-remove>{{ asking_words }}</p>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button variant="outline" :label="__('Cancel')" @click="asking = null" />
				<Button
					variant="solid"
					theme="red"
					:label="asking?.change ? __('Change') : __('Remove')"
					data-confirm-remove
					@click="remove_with_formulas"
				/>
			</div>
		</template>
	</Dialog>
</template>
