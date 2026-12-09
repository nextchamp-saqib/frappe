// The step picker's levels for the builder's sections (grammar P1 to P6), made from a step's
// fields as use_explore describes them. A level is what step_picker.vue draws: groups of rows,
// rows that go on to a next step (`next`) or into a Link's own fields (`into`). A level that has to
// be asked for (a Link's fields, a Link's values, the saved metrics) is returned at once, loading,
// and filled when the answer comes.
//
// `v` is a step's view of the explore state: { step, fields, related, date_field, label_of, at }.
import { reactive } from "vue";
import { call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { error_text } from "../errors.js";

import {
	AGGREGATES,
	INTERVALS,
	is_numeric,
	other_source_value,
	pick_date_field,
	plural,
} from "../explore/state.js";
import { meta_now } from "../explore/meta.js";
import { condition_kind, DATE_FILTER_PERIODS, has_contains, has_set } from "./conditions.js";
import {
	currency_noun,
	currency_pairs,
	currency_twins,
	field_groups,
	is_rate,
	number_fields,
	twin_aliases,
	with_mark,
} from "./field_groups.js";
import { AFTER, AGO, BEFORE, BETWEEN, IS_SET, NOT_SET, period_groups } from "./periods.js";
import {
	field_icon,
	linked_level,
	related_field,
	related_rows,
	related_values,
} from "./use_field_picker.js";
import { describe, describe_dataset, followable } from "../explore/links.js";
import { KINDS } from "../explore/new_columns.js";
import { spec_filters } from "../explore/state.js";
import NewColumnEditor from "../explore/new_column_editor.vue";
import { doctype_words, often_doctypes, use_order } from "../doctype_groups.js";
import { level_hint, level_hint_whole, metric_icon, saved_metric_rows } from "./saved_metrics.js";
import { DOCSTATUS, is_docstatus } from "../field_words.js";

const is_date = (f) => f && (f.is_date || ["Date", "Datetime"].includes(f.fieldtype));
const holds_time = (f) =>
	f &&
	(f.fieldtype === "Datetime" ||
		["creation", "modified"].includes(String(f.fieldname).split(".").pop()));

function self_of(v) {
	const s = v.step.value?.source;
	return s?.type === "DocType" ? s.name : null;
}
// a new column is made on a DocType's rows in the site's database, on a Dataset's or a later step's
// in DuckDB, with the same kinds (`steps.StepFields`)
const makes_columns = (v) => Boolean(v.step.value?.source && v.make_column);
/** The step's filters as a spec holds them. */
export function step_filters(v) {
	const s = v.step.value;
	return s?.filters?.length ? spec_filters(s.filters, s.joins) : [];
}
function self_label(v) {
	const s = v.step.value?.source;
	if (!s) return "";
	if (s.type === "DocType" || s.type === "Dataset") return __(s.label || s.name);
	return __("The result before");
}

/** A level that comes later: loading now, its groups once `load` answers. */
function later(head, load) {
	const level = reactive({ ...head, loading: true, groups: [] });
	const run = () => {
		level.loading = true;
		level.error = null;
		load().then(
			(out) => {
				Object.assign(level, out, { loading: false });
			},
			(e) => {
				level.loading = false;
				// a refusal is said as one, with nothing to retry (T5, T6; critic 7 #2)
				if (e?.exc_type === "PermissionError") {
					level.error = error_text(e, __);
					level.retry = null;
					return;
				}
				level.error = __("Could not load this list. The site did not answer.");
				level.retry = run;
			}
		);
	};
	run();
	return level;
}

// -- a field's condition (P6)

// the rows a date filter keeps of the period list: Desk's timespans, one day or two, and whether
// it is set. "Last…" is the period's own: a filter has no rolling span of its own (Desk's
// timespans are the presets)
const DATE_FILTER_OWN = [BEFORE, AFTER, BETWEEN, AGO, IS_SET, NOT_SET, "Any time"];

/** The condition step of a filter on `field`. `period`: the step's own period, which takes the
 * whole list of periods; a date filter takes those Desk's lists read. `kind`: how the filter being
 * edited is matched, when its operator needs another than its field's (filter_kind). `doctype`: the
 * step's DocType, when the field is its own. `is_only`: a list is matched by "is" alone, and
 * several groups of a tree are taken (a dashboard filter holds values, no way of matching). */
export function condition_level(
	field,
	{ fiscal = false, period = false, kind = null, doctype = null, is_only = false } = {}
) {
	kind = kind || condition_kind(field);
	const head = { kind: "condition", title: field.label, or: false };
	const hours = holds_time(field);
	if (kind === "date") {
		// "At least … ago" on the step's own date too: a matured rule, a filter beside the period
		let periods = period_groups({ fiscal, hours, set: !period, ago: period }, __);
		if (!period)
			periods = periods
				.map((g) => ({
					...g,
					items: g.items.filter(
						(i) =>
							DATE_FILTER_PERIODS.includes(i.key) || DATE_FILTER_OWN.includes(i.key)
					),
				}))
				.filter((g) => g.items.length);
		return {
			...head,
			field: { label: field.label, fieldtype: "Date", kind, periods, hours },
		};
	}
	const set = !is_only && has_set(field);
	if (kind !== "list")
		return {
			...head,
			field: {
				label: field.label,
				fieldtype: field.fieldtype,
				kind,
				set,
				fieldname: field.fieldname,
			},
		};
	const f = reactive({
		label: field.label,
		fieldtype: field.fieldtype,
		kind,
		choices: [],
		tree: !is_only && !!field.tree,
		contains: !is_only && has_contains(field),
		set,
		is_only,
		// the search whose request failed ("" the first), until one is answered
		failed: null,
		// the search asked and not answered yet
		loading: null,
	});
	if (is_docstatus(field))
		f.choices = Object.entries(DOCSTATUS).map(([key, label]) => ({ key, label: __(label) }));
	else if (field.fieldtype === "Check")
		f.choices = [
			{ key: "1", label: __("Yes") },
			{ key: "0", label: __("No") },
		];
	else if (field.fieldtype === "Select")
		f.choices = String(field.options || "")
			.split("\n")
			.filter(Boolean)
			.map((o) => ({ key: o, label: __(o) }));
	else if (field.fieldtype === "Link" && field.options === "User" && doctype && !field.via) {
		// the users that occur in the rows, as Desk's sidebar counts them: a link search of User
		// hides the standard users (Administrator) from all but Administrator, though they made
		// records (User's permission query, STANDARD_USERS)
		let asked = 0;
		f.search = (txt = "") => {
			const mine = ++asked;
			f.loading = txt;
			return call("frappe.desk.listview.get_group_by_count", {
				doctype,
				current_filters: txt ? [[field.fieldname, "like", `%${txt}%`]] : [],
				field: field.fieldname,
			})
				.then((out) => {
					if (mine !== asked) return;
					f.failed = f.loading = null;
					f.choices = (out || [])
						.filter((r) => r.name)
						// a person by their name, the ID beside it (Desk's sidebar says the name)
						.map((r) => ({
							key: r.name,
							label: r.title || r.name,
							hint: r.title && r.title !== r.name ? r.name : "",
						}));
				})
				.catch(() => {
					if (mine !== asked) return;
					f.failed = txt;
					f.loading = null;
				});
		};
		f.search("");
	} else if ((field.fieldtype === "Link" && field.options) || field.key_of || field.values_of) {
		// the records a search names, asked of the server as it is typed: a DocType can hold more
		// than any one list (critic: a customer past the first page could not be found); a
		// Dataset's keys, of the rows the reader reads
		let asked = 0;
		f.search = (txt = "") => {
			const mine = ++asked;
			f.loading = txt;
			const asking = field.values_of
				? call("frappe.analytics.page.insights.api.search_dataset_keys", {
						dataset: field.values_of,
						column: field.values_column || field.fieldname,
						txt,
				  })
				: field.link_to === "Dataset" || field.key_of
				? call("frappe.analytics.page.insights.api.search_dataset_keys", {
						dataset: field.key_of || field.options,
						txt,
				  })
				: call("frappe.desk.search.search_link", {
						doctype: field.options,
						txt,
						page_length: 50,
				  });
			return asking
				.then((out) => {
					if (mine !== asked) return;
					f.failed = f.loading = null;
					// a Dataset row by its title, its key beside it (`title_column`)
					f.choices = (out || []).map((r) => ({
						key: r.value,
						label: r.label || r.value,
						hint: r.label ? r.value : r.description || "",
					}));
				})
				.catch(() => {
					if (mine !== asked) return;
					f.failed = txt;
					f.loading = null;
				});
		};
		f.search("");
	}
	return { ...head, field: f };
}

/** A list's value as the filter holds it: a Check's "1" is 1, a Document Status's "1" is 1, a number
 * picked from a list is a number. */
export function raw_value(field) {
	if (field.fieldtype === "Check" || is_docstatus(field)) return (v) => Number(v);
	if (["Int", "Float", "Currency", "Percent", "Duration"].includes(field.fieldtype))
		return (v) => Number(v);
	return (v) => v;
}

// -- the fields of a level

/**
 * The rows of a step's fields for one job:
 *   mode "filter": a pick goes on to its condition
 *   mode "group":  a date goes on to its grain; a number of an earlier result, to how it groups
 *   mode "column": a list's column: a date goes on to its grain, any other is the field
 *   mode "pick":   a pick is the field (a column, a value's field)
 * `accept` keeps the rows that can be picked; a Link that is not picked can still be followed.
 * A field the reader may only filter by (`filter_only`, as the engine answers) is a filter's alone.
 * The step's new columns come first, under "New columns" (grammar S7); `new_column` ends the list
 * with "Make a new column…", whose editor comes back to this list with the column picked (choice
 * 17 B), and offers words that name no field as a new column's name.
 */
export function fields_level(
	v,
	{
		mode = "pick",
		accept = () => true,
		title = "",
		placeholder,
		noun,
		fiscal = false,
		grains = true,
		new_column = true,
		// a new column made here is picked here; else it is a column of the step alone (Group By:
		// a column made from its list is a column, not a grouping; ticket 220, E3)
		pick_made = true,
	} = {}
) {
	const self = self_of(v);
	accept = may_use(mode, accept);
	// a step just made: its fields are on their way (the picker is drawn again when they come)
	if (!v.fields.value.length)
		return { title, placeholder: placeholder || __("Loading…"), loading: true, groups: [] };
	const own = v.fields.value.filter((f) => !f.via && !f.made && !f.saved_column);
	const made = v.fields.value.filter((f) => f.made && !f.list_only);
	// the columns saved on the source (Analytics Column): fields of it for every chart
	const saved = v.fields.value.filter((f) => f.saved_column);
	const deeper = v.fields.value.filter((f) => f.via);
	// a view with no date of its own (a metric's Filters: its date is a section of its own) still
	// leads with the record's date, so "invoice date" finds Posting Date there too (critic 7 #11)
	const date_field = v.date_field?.value || (self ? pick_date_field(own) : null);
	if (
		mode === "filter" &&
		self &&
		!own.some((f) => f.fieldname === "docstatus") &&
		meta_now(self)?.is_submittable
	)
		own.push({ fieldname: "docstatus", label: __("Document Status"), fieldtype: "Int" });
	const level = {
		title,
		placeholder: placeholder || __("Search the fields of {0}", [self_label(v)]),
		noun: noun || __("field"),
		groups: [
			made_group(made, { v, mode, fiscal, grains, accept }),
			saved_group(saved, self_label(v), { v, mode, fiscal, grains, accept }),
			...grouped(own, {
				v,
				self,
				mode,
				accept,
				lead: date_field ? [date_field] : [],
				fiscal,
				grains,
			}),
		].filter((g) => g.items.length),
		search_only: deeper
			.filter(accept)
			.map((f) => row_of({ ...f, label: f.label }, { v, mode, fiscal, grains })),
		no_match: no_field_named(v),
	};
	if (new_column && makes_columns(v))
		with_new_column(level, v, accept, (f) =>
			pick_made ? row_of(f, { v, mode, fiscal, grains }) : null
		);
	return level;
}

/** `accept` for a job: a field of a linked record the reader may only filter by (`api.linked_fields`,
 * the engine's own answer) is offered to a filter alone, never shown, grouped or counted (critic 7
 * #2). */
export function may_use(mode, accept = () => true) {
	return mode === "filter" ? accept : (f) => !f.filter_only && accept(f);
}

// a Link a picker goes into for this job: one the reader may only filter by leads a filter alone
const follows = (f, self, mode) => followable({ ...f, via: undefined }, self) && may_use(mode)(f);

// the step's new columns, first: a field of the source from then on (grammar S7)
function made_group(made, { v, mode, fiscal, grains, accept }) {
	return {
		label: __("This chart's columns"),
		items: made
			.filter(accept)
			.map((f) => row_of(f, { v, mode, fiscal, grains, hint: __("this chart's column") })),
	};
}

// the columns saved on the source, after the chart's own: "Columns of Workspaces"
function saved_group(saved, source, { v, mode, fiscal, grains, accept }) {
	return {
		label: __("Columns of {0}", [source]),
		items: saved
			.filter(accept)
			.map((f) => row_of(f, { v, mode, fiscal, grains, hint: __("saved column") })),
	};
}

/** A list ends with "Make a new column…", as 'Create "…"' ends Add to Dashboard's (ticket 128),
 * and offers typed words that name no row as a new column of that name. Made, the column is the
 * list's row as `row(field)` makes it: the person goes on where they were with it picked. */
export function with_new_column(level, v, accept, row) {
	const made = (column) => {
		// saved on the source instead: nothing to pick
		if (!column) return null;
		const key = v.make_column(column);
		const f = v.fields.value.find((x) => x.fieldname === key);
		return f ? row(f) : null;
	};
	const open = (name) => new_column_level({ name, accept, made });
	level.groups = [
		...level.groups,
		{
			label: "",
			items: [
				{
					key: "__new_column",
					label: __("Make a new column…"),
					icon: "lucide-square-function",
					next: () => open(""),
				},
			],
		},
	];
	level.create = (text) => ({
		key: "__new_column_named",
		label: __('Make a new column "{0}"…', [text]),
		icon: "lucide-square-function",
		next: () => open(text),
	});
	return level;
}

// what a column of each kind can be, to offer only the kinds whose column the list can take: a
// first set or an if is what its fields or values are (a first set of dates is a date)
const TEXT = { fieldtype: "Data", kind: "text", can_group: true };
const NUMBER = { fieldtype: "Float", kind: "number", can_aggregate: true, can_group: true };
const DATE = { fieldtype: "Date", kind: "date", is_date: true, can_group: true };
const GIVES = {
	arithmetic: [NUMBER],
	if: [TEXT, NUMBER],
	days_between: [{ ...NUMBER, fieldtype: "Int" }],
	first_set: [TEXT, NUMBER, DATE],
	text: [TEXT],
};

/** What a new column does: one of the engine's kinds, then its editor (grammar P8). `made(column)`
 * takes the column and gives the row to go on with; `column` reopens one as it is. */
export function new_column_level({ name = "", accept = () => true, made, column = null } = {}) {
	const editor = (kind) => ({
		kind: "editor",
		title: __(KINDS.find((k) => k.value === kind).label),
		component: NewColumnEditor,
		props: { kind, name, column, accept: column ? null : accept },
		made,
	});
	return {
		title: name ? __('New column "{0}"', [name]) : __("New column"),
		placeholder: __("What does the column do?"),
		noun: __("kind of column"),
		// words that name no kind are the column's name, as a list's + reads them: 'Make a new
		// column "Days doubled"…', then its kinds (critic 7 #35)
		...(name || column
			? {}
			: {
					create: (text) => ({
						key: "__new_column_named",
						label: __('Make a new column "{0}"…', [text]),
						icon: "lucide-square-function",
						next: () => new_column_level({ name: text, accept, made }),
					}),
			  }),
		// each kind says what it does: the names alone do not
		hints: "always",
		groups: [
			{
				label: "",
				items: KINDS.filter((k) =>
					GIVES[k.value].some((g) => accept({ fieldname: "", label: name, ...g }))
				).map((k) => ({
					key: k.value,
					label: __(k.label),
					hint: __(k.words),
					icon: "lucide-square-function",
					next: () => editor(k.value),
				})),
			},
		],
		editor,
	};
}

// "qty" on an invoice: its item lines are a source of their own (critic 87 #15)
function no_field_named(v) {
	const tables = (v.related?.value || []).filter((r) => r.kind === "child");
	// the first table names the rest: a list of all of them is a paragraph
	const first = tables[0] ? tables[0].label || tables[0].doctype : "";
	return (q) =>
		tables.length > 1
			? __(
					'No field of {0} named "{1}". Fields of {2} and its other tables are in Source.',
					[self_label(v), q, first]
			  )
			: tables.length
			? __('No field of {0} named "{1}". Fields of {2} are in Source.', [
					self_label(v),
					q,
					first,
			  ])
			: __('No field named "{0}"', [q]);
}

function grouped(fields, { v, self, mode, accept, lead, fiscal, linked = null, grains = true }) {
	const meta = self ? meta_now(self) : null;
	const keep = (f) => accept(f) || follows(f, self, mode);
	const groups = field_groups(fields.filter(keep), {
		meta,
		lead,
		self_label: linked?.label || self_label(v),
		all: fields,
		__,
	});
	return groups.map((g) => ({
		...g,
		items: g.items.map((it) =>
			row_of(it.field, {
				v,
				mode,
				fiscal,
				grains,
				label: it.label,
				hint: it.hint,
				hint_always: it.hint_always,
				aliases: it.aliases,
				pickable: accept(it.field),
				self,
			})
		),
	}));
}

function row_of(
	f,
	{
		v,
		mode,
		fiscal,
		grains = true,
		label = f.label,
		hint = "",
		hint_always = false,
		aliases = null,
		pickable = true,
		self = null,
	}
) {
	if (f.made) hint = hint || __("this chart's column");
	const row = {
		key: f.fieldname,
		label,
		hint,
		...(hint_always ? { hint_always } : {}),
		...(aliases ? { aliases } : {}),
		icon: field_icon(f),
		field: f,
		disabled: !pickable && !follows(f, self, mode),
	};
	if (pickable) {
		if (mode === "filter")
			row.next = () =>
				condition_level(f, { fiscal, period: false, doctype: f.via ? null : self });
		// one period at a time: with a date grouped by its grain, another date groups by its value
		// a list's column ("column") takes a date by its grain too, and a number as it is
		if ((mode === "group" || mode === "column") && is_date(f) && grains)
			row.next = () => grain_level(f);
		// a number by each value, in steps or in ranges; a Check by Yes and No (UR15, RP-B3)
		// a document's status is three words, not a number to step or range (critic 6 #40)
		if (
			mode === "group" &&
			(is_numeric(f.fieldtype) || f.fieldtype === "Check") &&
			!is_docstatus(f) &&
			// a new column of numbers is a number field: by each value, in steps or in ranges
			// (critic 7 #33), and so is a related count or sum (ticket 209); a grouping in ranges
			// is not
			(!f.calculated || f.made || f.related)
		)
			row.next = () => grouping_level(f);
	}
	if (follows(f, self, mode) && f.fieldtype === "Link" && f.options) {
		row.into = () => link_level(f, { v, mode, fiscal, grains });
	}
	if (!pickable && row.into) row.next = row.into;
	return row;
}

// what a Link of the step is followed from: its DocType source (the engine reads `link.field` of
// it), or none for a step's result, whose Link is read as the record's own
function from_of(v) {
	const s = v.step.value?.source;
	if (s?.type !== "DocType") return null;
	return { doctype: s.name, parent_doctype: s.parent_doctype || null };
}

// a Link's own fields, one step further: a pick there does what a pick at the top does
function link_level(link, { v, mode, fiscal, grains = true }) {
	const labels = String(link.label).split(" › ");
	return later(
		{
			title: __("Fields of {0}", [link.label]),
			placeholder: __("Search the fields of {0}", [labels[labels.length - 1]]),
			noun: __("field"),
		},
		async () => {
			const out = await linked_level(
				link.options,
				link.fieldname,
				labels,
				from_of(v),
				link.link_to
			);
			const accept = may_use(
				mode,
				mode === "group" ? (f) => f.can_group !== false || is_date(f) : (f) => !f.each
			);
			const rows = grouped(out.own, {
				v,
				self: link.options,
				mode,
				accept,
				lead: [],
				fiscal,
				grains,
				linked: { label: __(link.options) },
			});
			// a linked level's own field by its own name: the step's title says whose it is
			for (const g of rows)
				for (const r of g.items) r.label = String(r.label).split(" › ").pop();
			return {
				groups: rows,
				search_only: out.deeper
					.filter(accept)
					.map((f) => row_of(f, { v, mode, fiscal, grains })),
			};
		}
	);
}

/** A date grouped by a grain (Hour only of a field that holds a time). */
export function grain_level(field) {
	return {
		title: field.label,
		placeholder: __("Group {0} by…", [field.label]),
		noun: __("period"),
		groups: [
			{
				label: "",
				items: INTERVALS.filter((i) => !i.datetime || holds_time(field)).map((i) => ({
					key: i.value,
					label: __(i.label),
					icon: "lucide-calendar",
				})),
			},
		],
	};
}

/** A number: each value, in steps of a size, or in ranges the person sets (each an editor). A
 * Check: Yes and No, or the two named. */
function grouping_level(field) {
	const ranges = (title, given) => ({
		kind: "editor",
		editor: "ranges",
		title,
		field,
		ranges: given,
	});
	const items =
		field.fieldtype === "Check"
			? [
					{ key: "yes_no", label: __("Yes and No"), icon: "lucide-square-check" },
					{
						key: "ranges",
						label: __("Yes and No, named…"),
						icon: "lucide-pencil",
						next: () =>
							ranges(__("{0}: Yes and No", [field.label]), [
								[0, 0, __("No")],
								[1, 1, __("Yes")],
							]),
					},
			  ]
			: [
					{ key: "each", label: __("Each value"), icon: "lucide-hash" },
					{
						key: "steps",
						label: __("In steps of…"),
						icon: "lucide-bar-chart-3",
						next: () => ({
							kind: "editor",
							editor: "steps",
							title: __("{0} in steps", [field.label]),
							field,
						}),
					},
					{
						key: "ranges",
						label: __("In ranges…"),
						icon: "lucide-ruler",
						next: () => ranges(__("{0} in ranges", [field.label])),
					},
			  ];
	return {
		title: field.label,
		placeholder: __("Group {0} by…", [field.label]),
		groups: [{ label: "", items }],
	};
}

// -- related records, in Group By: a value of each record's related list, as a new column

export function related_level(v, accept) {
	const rows = related_rows(v.related.value);
	return {
		title: __("Related records"),
		placeholder: __("Search the records related to {0}", [self_label(v)]),
		noun: __("related list"),
		groups: [
			{
				label: "",
				items: rows.map((r) => ({
					...r,
					next: () =>
						later(
							{
								title: r.label,
								escape_back: true,
								placeholder: __("What of {0}?", [r.label]),
							},
							async () => {
								const out = await related_values(r.entry);
								// a summary goes on to which of the records it reads (ticket 211)
								const as_row = (x) => {
									const field = related_field(x.make());
									return {
										key: x.key,
										label: x.label,
										icon: x.icon,
										disabled: !accept(field),
										which_make: x.make,
										next: () =>
											which_level(
												`${r.label}: ${x.label}`,
												field,
												out.fields,
												r.entry
											),
									};
								};
								const fields_of = (title, how, by) => ({
									title: `${r.label}: ${title}`,
									placeholder: __("Which field of it?"),
									noun: __("field"),
									groups: [{ label: "", items: out.pick(how, by).map(as_row) }],
								});
								const record = (key, title, how) => ({
									key,
									label: title,
									hint:
										out.dates.length > 1 ? "" : __("by {0}", [out.date.label]),
									icon:
										key === "first"
											? "lucide-arrow-up-to-line"
											: "lucide-arrow-down-to-line",
									next: () =>
										out.dates.length > 1
											? {
													title: `${r.label}: ${title}`,
													placeholder: __("By which date?"),
													noun: __("date"),
													groups: [
														{
															label: "",
															items: out.dates.map((d) => ({
																key: `${key}-by:${d.fieldname}`,
																label: __("By {0}", [d.label]),
																icon: "lucide-calendar",
																next: () =>
																	fields_of(title, how, d),
															})),
														},
													],
											  }
											: fields_of(title, how, out.date),
								});
								const records = out.date
									? [
											record("first", __("First record's…"), "First of"),
											record("last", __("Last record's…"), "Last of"),
									  ]
									: [];
								return {
									groups: [
										{
											label: "",
											items: [
												...out.rows.slice(0, 1).map(as_row),
												...records,
												...out.rows.slice(1).map(as_row),
												...out.sums.map(as_row),
												...out.averages.map(as_row),
											],
										},
									],
									search_only: out.search.map(as_row),
								};
							}
						),
					into: undefined,
				})),
			},
		],
	};
}

/** "Which of them?": after a related value's summary, All of them, or the records whose own field
 * meets a condition (the Filters' condition step on the related record's fields). A pick of All
 * of them is the value as it is (`field`); a condition's pick carries `which_field` on its row. */
export function which_level(title, field, fields, entry) {
	return {
		title,
		escape_back: true,
		placeholder: __("Which of them?"),
		noun: __("field"),
		groups: [
			{
				label: "",
				items: [
					{
						key: "which:all",
						label: __("All of them"),
						icon: "lucide-list",
						field,
					},
				],
			},
			{
				label: __("Only where…"),
				items: which_fields(fields, entry),
			},
		],
	};
}

/** The related record's own fields, each on to its condition. */
export function which_fields(fields, entry) {
	return fields.map((f) => ({
		key: `which:${f.fieldname}`,
		label: f.label,
		icon: field_icon(f),
		which_field: f,
		next: () => condition_level(f, { doctype: entry?.doctype || null }),
	}));
}

// -- Values

const AGG_ICONS = {
	Sum: "lucide-sigma",
	Average: "lucide-divide",
	Min: "lucide-arrow-down-to-line",
	Max: "lucide-arrow-up-to-line",
	"Count Distinct": "lucide-fingerprint",
};

/** Each way of reading a value beside Count, with the fields it takes: [aggregate, fields]. */
function value_kinds(fields) {
	const numbers = number_fields(fields);
	const dates = fields.filter(is_date);
	const distinct = fields.filter((f) => f.can_group !== false && !f.each);
	const once = numbers.filter((f) => !f.of_parent);
	return [
		// a sum of rates is no amount (critic 4 F-24)
		["Sum", once.filter((f) => !is_rate(f))],
		["Average", once],
		["Min", [...numbers, ...dates]],
		["Max", [...numbers, ...dates]],
		["Count Distinct", distinct],
	].filter(([, list]) => list.length);
}

/** "Of another Dataset…" (choice 50 B): the other sources a value can read, each going on to
 * Count or a kind of its fields. A DocType's step lists the site's other DocTypes; a Dataset's the
 * other Datasets. Such a value counts by its own date and filters and meets the step on a group
 * both reach (ticket 238). */
export function other_source_level(v) {
	const s = v.step.value?.source;
	const dataset = s?.type === "Dataset";
	const head = dataset
		? {
				title: __("Datasets"),
				placeholder: __("Search Datasets"),
				noun: __("Dataset"),
		  }
		: { title: __("DocTypes"), placeholder: __("Search DocTypes"), noun: __("DocType") };
	return later(head, async () => {
		const sources = v.load_sources
			? (await v.load_sources(), v.sources.value)
			: await call("frappe.analytics.page.insights.api.get_sources");
		const onward = (it) => ({
			...it,
			next: () => other_value_level(it.source, it.label),
		});
		// only those that have each field the chart groups by (ticket 241): the engine meets the
		// two on those fields, and refuses a source that lacks one
		const { fields, by_date, missing } = grouped_by(v);
		const names = dataset
			? (sources?.datasets || []).map((d) => d.name)
			: (sources?.doctypes || []).map((d) => d.name);
		const asks = fields.length || (dataset && by_date);
		const meets = asks
			? new Set(
					await call("frappe.analytics.page.insights.api.sources_grouped_by", {
						kind: dataset ? "Dataset" : "DocType",
						names: JSON.stringify(names),
						fields: JSON.stringify(fields),
						by_date: by_date ? 1 : 0,
					})
			  )
			: null;
		const reaches = (name) => !meets || meets.has(name);
		const none = asks ? __("None has {0}", [missing]) : "";
		const unmet = asks
			? (q) => __('No {0} named "{1}" has {2}', [head.noun, q, missing])
			: undefined;
		if (dataset) {
			const items = (sources?.datasets || [])
				.filter((d) => d.name !== s.name && reaches(d.name))
				.map((d) =>
					onward({
						key: `Dataset:${d.name}`,
						label: d.label || d.name,
						terms: d.description || "",
						icon: "lucide-database",
						source: { type: "Dataset", name: d.name },
					})
				);
			return {
				groups: [{ label: "", items }],
				empty: none || __("No other Dataset yet"),
				no_match: unmet,
			};
		}
		// the site's DocTypes as Source lists them: the often explored, then by module
		const level = source_level(sources);
		const mine = (it) =>
			it.source?.type === "DocType" && it.source.name !== s?.name && reaches(it.source.name);
		const keep = (groups) =>
			groups
				.map((g) => ({ ...g, items: g.items.filter(mine).map(onward) }))
				.filter((g) => g.items.length);
		return {
			groups: keep(level.groups),
			searched: keep(level.searched),
			fixed: true,
			empty: none || undefined,
			no_match: unmet,
		};
	});
}

/** What a value of another source must meet the step on: the fields it groups by (a path through
 * a Link too), whether it groups by a period (the other source by its own date), and those fields'
 * names for a person. */
export function grouped_by(v) {
	const groups = (v.step.value?.group || []).filter((g) => g.field);
	const fields = [...new Set(groups.filter((g) => !g.interval).map((g) => g.field))];
	const label = (name) => v.fields.value.find((f) => f.fieldname === name)?.label || name;
	return {
		fields,
		by_date: groups.some((g) => g.interval),
		missing: fields.map(label).join(", ") || __("a date"),
	};
}

/** "Only where…" of a value of another source (ticket 241): that source's own fields, each to its
 * condition, as the step's are. `remember(fields)` keeps them, so a condition says its field's
 * name. A field row is marked `other`: it is the other source's, never taken into the step. */
export function other_filter_level(source, { title, placeholder, remember = () => {} } = {}) {
	return later({ title, placeholder: placeholder || title, noun: __("field") }, async () => {
		const out = await (source.type === "Dataset"
			? describe_dataset(source.name)
			: describe(source.name));
		const fields = (out.fields || []).filter((f) => !f.via && !f.calculated && !f.each);
		remember(fields);
		const doctype = source.type === "DocType" ? source.name : null;
		return {
			groups: [
				{
					label: "",
					items: fields.map((f) => ({
						key: f.fieldname,
						label: f.label,
						icon: field_icon(f),
						field: { ...f, other: true },
						next: () =>
							condition_level({ ...f, other: true }, { period: false, doctype }),
					})),
				},
			],
		};
	});
}

/** Count of another source's rows, or a kind of one of its fields, read by its own date. */
function other_value_level(source, name) {
	return later(
		{ title: name, placeholder: __("Search the number fields"), noun: __("value") },
		async () => {
			const out = await (source.type === "Dataset"
				? describe_dataset(source.name)
				: describe(source.name));
			const fields = (out.fields || []).filter((f) => !f.via && !f.calculated);
			const number = (agg, f) =>
				other_source_value(source, { aggregate: agg, field: f, fields, name }, __);
			// an amount in two currencies reads as Values' own list says it (U1): "Grand Total",
			// "Company Currency" beside it; its value names the currency once
			const twins = currency_twins(
				fields,
				currency_noun(String(name).replace(/\s*\([^)]*\)$/, "")),
				__
			);
			const named = (f) => {
				const t = twins.get(f.fieldname);
				return t ? { ...f, label: with_mark(t.label, t.hint) } : f;
			};
			const row = (agg) => (f) => ({
				key: `${agg}:${f.fieldname}`,
				label: twins.get(f.fieldname)?.label || f.label,
				hint: twins.get(f.fieldname)?.hint || "",
				icon: field_icon(f),
				field: f,
				number: number(agg, named(f)),
			});
			const kinds = value_kinds(fields);
			return {
				groups: [
					{
						label: "",
						items: [
							{
								key: "Count",
								label: __("Count of {0}", [
									source.type === "Dataset"
										? __("rows")
										: plural(__(source.name)),
								]),
								icon: "lucide-hash",
								number: number("Count"),
							},
							...kinds.map(([agg, list]) => ({
								key: agg,
								label: __(AGGREGATES.find((a) => a.value === agg).of, ["…"]),
								icon: AGG_ICONS[agg],
								next: () => ({
									title: __(AGGREGATES.find((a) => a.value === agg).of, ["…"]),
									placeholder: __("Search the number fields"),
									noun: __("number field"),
									groups: [{ label: "", items: list.map(row(agg)) }],
									hints: "always",
								}),
							})),
						],
					},
				],
			};
		}
	);
}

/** Count, "Sum of…" and the rest, a saved metric, a formula. */
// `saved`: every saved metric the reader can compute (search_metrics), certified first. The source's
// certified ones are the first group a person meets, and a search finds any by its name (grammar
// P4), as "A metric…" lists them (saved_metrics.js). `metrics: false` offers none: a
// Metric's own value is a field's (the metric page).
export function values_level(
	v,
	{ formula = true, saved = [], metrics = true, others = false } = {}
) {
	const self = self_of(v);
	const fields = v.fields.value.filter((f) => !f.via);
	const noun = currency_noun(self_label(v));
	const twins = currency_twins(fields, noun, __);
	// a company-currency twin is found by its twin's name too, so a search keeps it first (U1)
	const aliases = twin_aliases(currency_pairs(fields));
	const value_row = (agg) => (f) => ({
		key: `${agg}:${f.fieldname}`,
		label: twins.get(f.fieldname)?.label || f.label,
		hint: f.made ? __("this chart's column") : twins.get(f.fieldname)?.hint || "",
		...(aliases.has(f.fieldname) ? { aliases: aliases.get(f.fieldname) } : {}),
		icon: field_icon(f),
		field: f,
		number: { kind: "field", aggregate: agg, field: f.fieldname },
	});
	// a value of the rows' document (Sales Invoice's Grand Total, on its items) is the same on each
	// of its rows: the engine refuses a sum or an average of it over them, so the picker leaves it
	// out (S12); the refusal and its words stay for a saved chart, the API and Flow
	// the step's new columns first (S7); the list ends with "Make a new column…" (choice 17 B)
	const of = (agg, list) => () => {
		const row = value_row(agg);
		const level = {
			title: __(AGGREGATES.find((a) => a.value === agg).of, ["…"]),
			placeholder: __("Search the number fields"),
			noun: __("number field"),
			groups: [
				{
					label: __("This chart's columns"),
					items: list.filter((f) => f.made).map(row),
				},
				{
					label: __("Columns of {0}", [self_label(v)]),
					items: list.filter((f) => f.saved_column).map(row),
				},
				{ label: "", items: list.filter((f) => !f.made && !f.saved_column).map(row) },
			].filter((g) => g.items.length),
		};
		if (!makes_columns(v)) return level;
		const fits = new Set(list.map((f) => f.fieldtype));
		return with_new_column(
			level,
			v,
			(f) => fits.has(f.fieldtype) || (f.can_aggregate && is_numeric(f.fieldtype)),
			value_row(agg)
		);
	};
	const kinds = value_kinds(fields);
	// searched, a field is found by its name with each kind it takes ("Sum of Net Total",
	// "Average of Net Total"): no kind to pick first. Ranked by the list's one rule (P4).
	const by_field = new Map();
	for (const [agg, list] of kinds)
		for (const f of list) {
			if (!by_field.has(f.fieldname)) by_field.set(f.fieldname, []);
			by_field.get(f.fieldname).push([agg, f]);
		}
	// the step's new columns first, as in each kind's list (S7): "sum" lists "Sum of Still to pay"
	// before the amounts of the form (critic 7 #36)
	const found = [...by_field.values()].flat();
	const search_only = [
		...found.filter(([, f]) => f.made),
		...found.filter(([, f]) => !f.made),
	].map(([agg, f]) => ({
		key: `${agg}:${f.fieldname}`,
		label: __(AGGREGATES.find((a) => a.value === agg).of, [
			twins.get(f.fieldname)?.label || f.label,
		]),
		hint: f.made ? __("this chart's column") : twins.get(f.fieldname)?.hint || "",
		...(aliases.has(f.fieldname) ? { aliases: aliases.get(f.fieldname) } : {}),
		icon: AGG_ICONS[agg],
		field: f,
		number: { kind: "field", aggregate: agg, field: f.fieldname },
	}));
	const items = [
		{
			key: "Count",
			label: __("Count of {0}", [plural_noun(v)]),
			icon: "lucide-hash",
			number: { kind: "field", aggregate: "Count" },
		},
		...kinds.map(([agg, list]) => ({
			key: agg,
			label: __(AGGREGATES.find((a) => a.value === agg).of, ["…"]),
			icon: AGG_ICONS[agg],
			next: of(agg, list),
		})),
	];
	// a Dataset's step lists them as a DocType's does: its own first, then the others, which count by
	// their own date and filters and meet the step on a group both reach (ticket 238)
	const step_source = v.step.value?.source;
	const dataset = step_source?.type === "Dataset" ? step_source.name : null;
	if ((self || dataset) && metrics)
		items.push({
			key: "saved",
			label: __("A metric…"),
			icon: "lucide-circle-check",
			next: () =>
				later(
					{
						title: __("Metrics"),
						placeholder: __("Search the saved metrics"),
						noun: __("metric"),
					},
					async () => {
						// its own DocType's first; another's counts by its own date and filters
						// (grammar U3, choice 6)
						// two asks: the list of every DocType's stops at a page
						// only those the step's filters apply to: a value takes them too
						const filters = JSON.stringify(step_filters(v));
						const [mine, all] = await Promise.all([
							call("frappe.analytics.page.insights.api.search_metrics", {
								...(self ? { doctype: self } : { dataset }),
								filters,
							}),
							call("frappe.analytics.page.insights.api.search_metrics", { filters }),
						]);
						const item = (m, hint) => ({
							key: `saved:${m.name}`,
							label: m.metric_name || m.name,
							hint: level_hint(m, hint, __),
							hint_whole: level_hint_whole(m),
							icon: metric_icon(m),
							number: { kind: "saved", name: m.name },
						});
						const others = (all || []).filter((m) =>
							self ? m.doctype !== self : m.dataset !== dataset
						);
						// each group named, so a search that empties one never leaves the
						// step's title standing over the next group as if it were empty
						return {
							groups: [
								{
									label: __("Of {0}", [self ? __(self) : dataset]),
									items: (mine || []).map((m) => item(m, "")),
								},
								{
									label: self ? __("Of other DocTypes") : __("Of other sources"),
									items: others.map((m) =>
										item(
											m,
											m.doctype
												? __(m.doctype)
												: m.dataset
												? __("Dataset {0}", [m.dataset])
												: __("several DocTypes")
										)
									),
								},
							].filter((g) => g.items.length),
							empty: __("No saved metric yet"),
							hints: "always",
						};
					}
				),
		});
	// a Dataset's step offers its saved metrics too, its own those that read the Dataset
	const own = self || (dataset ? { dataset } : null);
	const { certified, search } = saved_metric_rows(own && metrics ? saved : [], own, __);
	search_only.unshift(...search);
	if (formula)
		items.push({
			key: "formula",
			label: __("A formula…"),
			hint: "+ − × ÷",
			icon: "lucide-square-function",
			next: () => ({ kind: "editor", editor: "formula", title: __("Formula") }),
		});
	// a value of another source at once, without saving a Metric first (choice 50 B): the list's last
	if ((self || dataset) && others)
		items.push({
			key: "other",
			label: dataset ? __("Of another Dataset…") : __("Of another DocType…"),
			icon: "lucide-database",
			next: () => other_source_level(v),
		});
	return {
		placeholder: __("Add a value…"),
		noun: __("value"),
		groups: [
			{ label: __("Certified metrics"), items: certified },
			{ label: "", items },
		].filter((g) => g.items.length),
		search_only,
		search_only_label: __("Of a field"),
		hints: "always",
	};
}

function plural_noun(v) {
	return nouns(v.step.value?.source).many;
}

/** What one row of a source is called, and many: "invoice", "invoices"; a result's "rows". */
export function nouns(source) {
	if (source?.type !== "DocType") return { one: __("row"), many: __("rows") };
	const word = String(__(source.name)).split(" ").pop().toLowerCase();
	return { one: word, many: plural(word) };
}

// -- Source

/** The DocTypes Explore can open: the often explored (doctype_groups.js `often_doctypes`, the one
 * rule every list of DocTypes uses), then the rows of the current source's tables, then
 * every other by its module, A to Z once (critic 5 C-26). A search lists the DocTypes as one, in
 * home's order, and the metrics after them (critic 6 #13). */
// `metrics`: Explore's first landing offers the certified Metrics after the often explored
// DocTypes (grammar T1); the Source item of a step does not, a metric being a value of it
export function source_level(
	sources,
	{ current = null, tables = [], failed = false, retry, metrics = false, datasets = false } = {}
) {
	if (!sources && failed)
		return {
			placeholder: __("Search DocTypes"),
			groups: [],
			error: __("Could not load this list. The site did not answer."),
			retry,
		};
	if (!sources) return { loading: true, placeholder: __("Search DocTypes"), groups: [] };
	const doctypes = sources.doctypes || [];
	const used = use_order(sources);
	const row = (d) => ({
		key: `DocType:${d.name}`,
		label: d.label || d.name,
		hint: d.module ? __(d.module) : "",
		hint_searched: false,
		...doctype_words(d),
		used: used.get(d.name),
		icon: "lucide-file-text",
		source: { type: "DocType", name: d.name },
	});
	const visited = often_doctypes(doctypes, sources.often);
	const shown = new Set(visited.map((d) => d.name));
	const modules = new Map();
	for (const d of doctypes) {
		if (shown.has(d.name)) continue;
		if (!modules.has(d.module)) modules.set(d.module, []);
		modules.get(d.module).push(d);
	}
	const order = [...modules.keys()].sort((a, b) => String(__(a)).localeCompare(String(__(b))));
	const groups = [];
	const table_rows = tables.map((t) => ({
		key: `Table:${t.doctype}`,
		// the group's heading names the record they are rows of
		label: __(t.label || t.doctype),
		hint: t.label && t.label !== t.doctype ? __(t.doctype) : "",
		terms: __(current),
		icon: "lucide-table-2",
		source: { type: "DocType", name: t.doctype, parent_doctype: current },
	}));
	// the often explored first, in home's order; the current source's tables after them, not
	// above Sales Invoice (critic 7 #23)
	if (visited.length) groups.push({ label: __("Often explored"), items: visited.map(row) });
	if (current && tables.length)
		groups.push({ label: __("Rows of {0}", [__(current)]), items: table_rows });
	const saved = metrics ? sources.metrics || [] : [];
	const metric_group = {
		label: __("Metrics"),
		items: saved.map((m) => ({
			key: `Metric:${m.name}`,
			label: m.label,
			hint: __(m.document_type),
			hint_searched: false,
			icon: metric_icon(m),
			metric: m,
		})),
	};
	// the Datasets the person may read, a group of their own, as Metrics are (choice 25 A): a row
	// says which DocTypes it reads to its writer, else what it is
	const dataset_group = {
		label: __("Datasets"),
		items: (datasets ? sources.datasets || [] : []).map((d) => ({
			key: `Dataset:${d.name}`,
			label: d.label || d.name,
			hint: d.reads?.length ? d.reads.map((r) => __(r)).join(", ") : __("Dataset"),
			hint_searched: false,
			terms: [d.description || "", ...(d.reads || [])].join(" "),
			icon: "lucide-database",
			source: { type: "Dataset", name: d.name },
		})),
	};
	if (dataset_group.items.length) groups.push(dataset_group);
	if (saved.length) groups.push(metric_group);
	for (const m of order)
		groups.push({ label: __(m || "Other"), items: modules.get(m).map(row) });
	// searched, the DocTypes are one list in home's order (option_list.js `by_use`), each row
	// saying where it sits, and the metrics after them as on home: under the headings, "invoices"
	// listed eleven tables of Sales Invoice above it (critic 6 #13)
	const searched = [
		// the few Datasets lead the many DocTypes when both hold the name: groups go by their
		// closest match first, so one found only by its description stays under a DocType's name
		dataset_group,
		{
			label: __("DocTypes"),
			by_use: true,
			items: [
				...(current
					? table_rows.map((t) => ({
							...t,
							// searched, a table is a DocType among DocTypes: named as one, "Sales
							// Invoice Item", and found by its field's name too, "Items" (ticket 164)
							label: __(t.source.name),
							aliases: [t.label],
							hint: __("Rows of {0}", [__(current)]),
							hint_searched: false,
							terms: [t.label, __(current)].join(" · "),
					  }))
					: []),
				...doctypes.map(row),
			],
		},
		metric_group,
	];
	return {
		placeholder:
			saved.length && dataset_group.items.length
				? __("Search DocTypes, Datasets and metrics")
				: saved.length
				? __("Search DocTypes and metrics")
				: dataset_group.items.length
				? __("Search DocTypes and Datasets")
				: __("Search DocTypes"),
		noun: saved.length ? __("DocType or metric") : __("DocType"),
		hints: "always",
		fixed: true,
		groups,
		searched,
	};
}
