// Explore's state and what it asks the server for, apart from how the screen draws it: the steps
// (state.js), the fields of each step's source, the result, opening from the address, unsaved work
// kept per source, and saving. The panel's sections and the page read it through
// `inject("explore")`.
//
// Address: /desk/insights/explore[/<DocType>]?filters=|metric=|chart=|spec=
import { not_on_site, unsaved } from "./open_states.js";
import { computed, reactive, ref, shallowRef, watch } from "vue";

import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { write_chart } from "../charts.js";
import { can_retry, error_text, stale_note } from "../errors.js";
import { today } from "../dates.js";
import {
	explore_href,
	explore_intent,
	go,
	run_over_chart,
	run_over_words,
	take_explore_intent,
} from "../explore_link.js";
import { load_meta, meta_now } from "./meta.js";
import {
	SEP,
	add_after as next_steps,
	as_formula,
	count_result as counted_steps,
	filter_result as filtered_steps,
	offers_next,
	over_parts,
	with_over,
	without_over,
	chart_type_at,
	date_field_of,
	reads_own_rows,
	offered_date_field,
	distinct_labels,
	is_empty_step,
	INTERVALS,
	is_numeric,
	keep_for_source,
	key_of,
	metric_unit,
	plural,
	filters_from_spec,
	list_filters,
	mode,
	new_step,
	number_keys,
	number_labels,
	title_values,
	numbers_of,
	later_gone,
	reconcile,
	result_name,
	rows_args,
	rows_of_result,
	in_engine,
	reads_groups,
	list_spec,
	rows_time,
	short_label,
	same_steps,
	spec_filters,
	with_id,
	show_as_short,
	source_of,
	steps_for,
	reopened_steps,
	steps_from_spec,
	with_rank,
	steps_from_rows,
	to_spec,
	period_grain,
	same_work,
	starting_filters,
	value_label,
	value_unit,
	reads_other,
} from "./state.js";
import { DRAFT, keep_aside, kept_source, newest_kept, take_kept } from "./kept_work.js";
import { column_words, missing_columns } from "./missing_columns.js";
import { currency_group_labels, group_key, keeps_currencies_apart } from "./result_columns.js";
import { as_field, column_key, kind_of, names_of, of_parent } from "./new_columns.js";
import { way_group_keys, without_way_groups } from "./way_groups.js";
import { use_named_fields } from "../builder_shell/use_named_fields.js";
import { WORDS, canonical } from "./saved_columns.js";

// the browser's storage for unsaved work, or null where it cannot be had
function browser_storage() {
	try {
		return window.localStorage;
	} catch {
		return null;
	}
}

// What a refusal or a failure says to a person (errors.js)
const plain_error = (e) => error_text(e, __);
// the most rows of a step's result a page asks for: the server's own page (`api.MAX_PAGE`)
const STEP_ROWS = 500;
// Explore's note on a card's chart opened with the dashboard's run: what that run added
const over_note = (what) =>
	what === "filters"
		? __("Shown with the dashboard's filters, which the chart does not have.")
		: what === "period"
		? __("Shown with the dashboard's period, which the chart does not have.")
		: __("Shown with the dashboard's filters and period, which the chart does not have.");

// `embedded`: drawn inside another screen (a dashboard card in Edit): it keeps no unsaved work of
// its own in the browser and never leaves the page.
export function use_explore(props, { embedded = false } = {}) {
	const host = useHost();
	const steps = ref([]);
	const at = ref(0);
	// the step whose result is shown: a later step with nothing in it yet (just made by the
	// panel foot's +) shows the result before it
	const shown = computed(() =>
		at.value > 0 && steps.value[at.value] && is_empty_step(steps.value[at.value])
			? at.value - 1
			: at.value
	);
	const step = computed(() => steps.value[shown.value] || null);
	// {name, title, can_write, modified}: the saved chart Explore opened, and the `modified` its
	// Save sends back (charts.save_as_read)
	const chart_ref = ref(null);
	// a saved chart Explore cannot show as steps (its first step reads several DocTypes): drawn
	// from its stored spec, read only (fixed_chart.vue)
	const fixed = shallowRef(null);
	// the saved chart's steps as saved, to tell whether anything changed since
	const saved_steps = ref(null);
	let take_saved = false;
	// a card's chart opened from its dashboard: the dashboard's filters, period and grain over step
	// `at` ({at, parts}: state.js `over_parts`). They are shown, never the chart's own: Save leaves
	// them out, and only a change of the person's enables it (critic 5 #3)
	const over = shallowRef(null);
	const own_steps = computed(() =>
		over.value ? without_over(steps.value, over.value.at, over.value.parts) : steps.value
	);
	// a saved chart still loading has its steps as saved: nothing changed yet (critic 6 #30)
	const dirty = computed(() =>
		unsaved({
			chart: chart_ref.value,
			saved: saved_steps.value,
			own: own_steps.value,
			same: (a, b) => same_steps(a, b, ctx.value),
		})
	);
	// the steps as the screen opened, once its first result settled them (a default sort, a
	// date field): work the person did is what differs from them, and only that is kept or asked
	// about on the way out
	const baseline = ref(null);
	let take_baseline = false;
	const changed = computed(
		() =>
			!embedded &&
			baseline.value !== null &&
			steps.value.length > 0 &&
			JSON.stringify(steps.value) !== baseline.value
	);
	// a way out a save takes on purpose (Save as Metric): the work stays as a draft and comes
	// back, so leaving asks nothing (216's ux 1)
	const leaving_saved = ref(false);
	function leave_kept(go_there) {
		leaving_saved.value = true;
		try {
			go_there();
		} finally {
			setTimeout(() => (leaving_saved.value = false));
		}
	}
	const note = ref(null); // {text, action?}
	const load_error = ref(null);
	// what load_error is: "refused" (the person may not read it), "failed" (a Retry may mend it)
	const load_kind = ref(null);
	const error_retry = ref(false);
	// what the failed request rejected with, for words of a Data Source's failure (choice 29 A)
	const error_exc = shallowRef(null);
	// "refused": the step asks what cannot be answered as it stands, which the person changes
	const error_kind = ref(null);
	// the document whose value the engine would not add up over its rows: where to add it up
	const error_document = ref(null);
	// the items of the panel the reader may not read, by section, each `{label, remove}`: a result
	// refused for one offers to remove it (critic 8 #12)
	const refused_parts = reactive({});
	// the engine refused a number that would add amounts of several currencies and offered no way
	// to read them apart (each result is asked for apart, S1)
	const refused = shallowRef(null);
	function load_failed(e) {
		load_error.value = plain_error(e);
		load_kind.value =
			e?.exc_type === "PermissionError" ? "refused" : can_retry(e) ? "failed" : null;
	}
	// a DocType the address names that this site does not have (an app it lacks): said once for the
	// page, with a way out, never a blank panel and a live Save (grammar T5, T6; critic 6 #44)
	function say_not_on_site(name) {
		load_error.value = __("{0} is not on this site", [__(name)]);
		load_kind.value = "missing";
	}
	const opening = ref(false);
	const page_size = ref(20);

	// -- fields of each step's source (describe_source), by source

	const described = reactive({});
	const described_related = reactive({});
	function source_key(i) {
		const s = steps.value[i].source;
		if (s.type !== "Result") return `${s.type}:${s.name}`;
		return "result:" + JSON.stringify(steps_for(steps.value, i, ctx_for(i)));
	}
	function ctx_for(i) {
		return {
			fields: steps.value.map((_, j) => (j < i ? fields_of(j) : [])),
			label_of,
			label_of_step,
			__,
		};
	}
	function base_fields(i) {
		if (!steps.value[i]) return [];
		return described[source_key(i)] || [];
	}
	function fields_of(i) {
		const s = steps.value[i];
		if (!s) return [];
		// a new column of the engine's kinds takes the type of what it reads (a first set of dates
		// is a date), so every picker treats it as such a field (grammar S7)
		const of = (name) =>
			base_fields(i).find((f) => f.fieldname === name) ||
			s.calculated.find((c) => c.fieldname === name) ||
			null;
		// a saved column of the source this chart has one of its own of the same key, which wins
		// in it (R272), or of the same name: its own says so, "Net (this chart's)"
		const saved = new Set(
			base_fields(i)
				.filter((f) => f.saved_column)
				.flatMap((f) => [f.fieldname, `label:${(f.label || "").toLowerCase()}`])
		);
		const shadows = (c) =>
			saved.has(c.fieldname) || saved.has(`label:${(c.label || "").toLowerCase()}`);
		const own = s.calculated.map((c) => {
			// an If's words come as a Select's options: a filter on it lists them
			const made = c.column ? as_field(c.column, of) : null;
			const fieldtype = made ? made.fieldtype : c.fieldtype || "Data";
			return {
				fieldname: c.fieldname,
				label: shadows(c) ? __("{0} (this chart's)", [c.label]) : c.label,
				fieldtype,
				options: made?.options,
				can_group: true,
				can_aggregate: is_numeric(fieldtype),
				is_date: !c.related && ["Date", "Datetime"].includes(fieldtype),
				calculated: true,
				related: c.related || undefined,
				made: c.column ? true : undefined,
				// a column of the rows' document only: not added up over its rows (Links.of_parent)
				of_parent:
					c.column && s.source.parent_doctype && of_parent(c.column, of)
						? true
						: undefined,
				// a date by its grain is a list's column only: grouped, Group By takes the date itself
				list_only: c.column && kind_of(c.column) === "period" ? true : undefined,
			};
		});
		const names = new Set(own.map((f) => f.fieldname));
		// a linked record's field the step keeps from a pick: its rights are asked by name
		// (named_fields.js), as the pick may be one the reader cannot read (critic 7 #2)
		const linked = (s.linked || [])
			.filter((f) => !names.has(f.fieldname))
			.map((f) => ({ ...f, kept: true }));
		linked.forEach((f) => names.add(f.fieldname));
		// a link back to the same DocType (Amended From, Return Against) only repeats its fields
		const base = base_fields(i);
		const self = s.source.type === "DocType" ? s.source.name : null;
		const to_self = new Set(
			base
				.filter((f) => f.fieldtype === "Link" && f.options === self)
				.map((f) => f.fieldname)
		);
		const kept = base
			.filter((f) => !names.has(f.fieldname) && !to_self.has(f.via))
			.map((f) => (f.via ? { ...f, label: f.label.replace(/: /, SEP) } : f));
		return distinct_labels([...kept, ...linked, ...own]);
	}
	function label_of(i, fieldname) {
		if (fieldname === "docstatus") return __("Document Status");
		// a column gone with what made it keeps a name a person reads
		return (
			fields_of(i).find((f) => f.fieldname === fieldname)?.label || column_words(fieldname)
		);
	}
	function label_of_step(s) {
		const i = steps.value.indexOf(s);
		return __("by {0}", [s.group.map((g) => label_of(i, g.field)).join(", ")]);
	}
	// each saved Metric's unit, by its name, as its Format says (`metric_unit`): a formula's
	// unit follows its parts' (U5)
	const metric_units = ref({});
	// the saved Metrics that read periods before (a growth): no "N before" beside them
	const metric_before = ref({});
	// the date fields a level on the chart reads every row up to each period's end by, each with
	// the level's name: a filter on one is not offered (30 C)
	const level_dates = ref({});
	const ctx = computed(() => ({
		fields: steps.value.map((_, i) => fields_of(i)),
		metric_units: metric_units.value,
		metric_before: metric_before.value,
		label_of,
		label_of_step,
		__,
		today: today(host.timezone),
	}));
	const fields = computed(() => fields_of(shown.value));
	// a value's unit in step i, by the one rule the spec is written by (`value_unit`)
	const unit_in = (i) => {
		const fields = fields_of(i);
		const values = steps.value[i] ? numbers_of(steps.value[i]) : [];
		return (n) =>
			value_unit(n, {
				field_type: (f, x) =>
					reads_other(x) ? null : fields.find((y) => y.fieldname === f)?.fieldtype,
				metric_units: metric_units.value,
				values,
			});
	};
	// a saved Metric read at each month's end (values_section.vue learns which)
	const is_level = (n) =>
		n.kind === "saved" && Object.values(level_dates.value).includes(n.name);
	const type_at = (i) => chart_type_at(steps.value, i, unit_in, is_level);
	const related = computed(() =>
		["DocType", "Dataset"].includes(step.value?.source.type)
			? described_related[source_key(shown.value)] || []
			: []
	);

	// the sources whose fields could not be had: their panel says so, not a panel of no fields
	const fields_failed = reactive({});
	async function ensure_fields(i) {
		const key = source_key(i);
		if (described[key]) return;
		const earlier = steps_for(steps.value, i, ctx.value);
		let out;
		try {
			out = await call("frappe.analytics.page.insights.api.describe_source", {
				source: source_of(steps.value, i, ctx_for(i)),
				steps: Object.keys(earlier).length ? earlier : undefined,
			});
		} catch (e) {
			fields_failed[key] = true;
			throw e;
		}
		delete fields_failed[key];
		described[key] = out.fields;
		described_related[key] = out.related || [];
	}

	/** A field the picker gave: a linked record's field is remembered with its type, and a value
	 * from related records brings the new column that makes it. */
	function take(field, i = shown.value) {
		const s = steps.value[i];
		if (field.new_column) {
			const c = field.new_column;
			s.calculated = [...s.calculated.filter((x) => x.fieldname !== c.fieldname), c];
			return c.fieldname;
		}
		if (field.fieldname.includes(".")) {
			const known = base_fields(i).some((f) => f.fieldname === field.fieldname);
			if (!known) {
				const { calculated, new_column, kept, ...plain } = field;
				s.linked = [
					...(s.linked || []).filter((f) => f.fieldname !== field.fieldname),
					plain,
				];
			}
		}
		return field.fieldname;
	}

	// -- results

	const loading = ref(false);
	const result = shallowRef(null); // grouped or number: the engine's result
	const rows = shallowRef(null); // rows mode: {columns, rows, total}
	const error = ref(null);
	// a refresh that failed over a result kept on screen: { text, description, retry }
	const stale = ref(null);
	let request = 0;

	const current_mode = computed(() => (step.value ? mode(step.value) : "rows"));
	// a number without a group, with an interval, and a Number grouped by its date: its last
	// period against the one before, read whether or not it has rows, as a saved Number reads it
	// (grammar U10, critic 7 #4); another grouping beside the date keeps its currencies apart. A
	// Number with no group reads as a dashboard's card does: a rolling range against the span
	// before (210's review)
	const compares = (i) => {
		const s = steps.value[i];
		return (
			Boolean(s?.compare && !s.group.length) ||
			(type_at(i) === "Number" && s && (!s.group.length || s.group.some((g) => g.interval)))
		);
	};
	const spec = computed(() =>
		step.value && current_mode.value !== "rows"
			? to_spec(steps.value, shown.value, ctx.value)
			: null
	);

	function default_columns(i) {
		const s = steps.value[i];
		// a Dataset's rows: its declared columns, as its writer ordered them; a saved column is
		// shown when picked, so a list kept as it was reads as it did
		if (s.source.type === "Dataset")
			return base_fields(i)
				.filter((f) => !f.via && !f.saved_column)
				.map((f) => f.fieldname);
		if (s.source.type !== "DocType") return [];
		const have = new Set(base_fields(i).map((f) => f.fieldname));
		const meta = meta_now(s.source.name);
		const listed = (meta?.fields || [])
			.filter((f) => f.in_list_view && have.has(f.fieldname))
			.map((f) => f.fieldname);
		const title = meta?.title_field && have.has(meta.title_field) ? [meta.title_field] : [];
		const status = have.has("status") ? ["status"] : [];
		const first = s.source.parent_doctype && have.has("parent") ? "parent" : "name";
		// Desk's list: the title, the status, the list view's fields, and the ID last
		// Desk's list: the title, the status, the date the rows are read by, an amount, the ID
		const date = date_field_of(s, base_fields(i));
		const type = (n) => (meta?.fields || []).find((f) => f.fieldname === n)?.fieldtype;
		const amount = listed.find((n) => ["Currency", "Float", "Int"].includes(type(n)));
		const picked = [
			...title,
			...status,
			...(listed.includes(date) ? [date] : []),
			...(amount ? [amount] : []),
		];
		const cols = [...new Set([...picked, ...listed])].filter((f) => f !== first);
		return [...cols.slice(0, 4), first];
	}

	let shown_at = null;
	// the request that gave the result on screen, and when: a Refresh of the same that fails keeps
	// it, said to be old, with Retry (T5; critic 5 B-3)
	let shown_key = null;
	let shown_time = null;
	async function refresh({ more = false } = {}) {
		if (!step.value) return;
		const mine = ++request;
		const i = shown.value;
		let asked = null;
		const ask = async (method, args) => {
			const key = JSON.stringify([method, args]);
			asked = key;
			const out = await call(method, args);
			if (mine === request) {
				shown_key = key;
				shown_time = new Date();
			}
			return out;
		};
		loading.value = true;
		stale.value = null;
		error.value = null;
		error_retry.value = false;
		error_exc.value = null;
		error_kind.value = null;
		error_document.value = null;
		refused.value = null;
		if (!more) {
			if (i !== shown_at) result.value = rows.value = null;
			else if (mode(steps.value[i]) === "rows") result.value = null;
			else rows.value = null;
			shown_at = i;
		}
		try {
			// the columns of every step, the empty last one too: its pickers list them
			for (let j = 0; j <= at.value; j++) {
				try {
					await ensure_fields(j);
				} catch (e) {
					const source = steps.value[j]?.source;
					if (!not_on_site(e, source)) throw e;
					if (mine === request) say_not_on_site(source.name);
					return;
				}
			}
			if (mine !== request) return;
			const s = steps.value[i];
			if (s.source.type === "Result") {
				const label = (f) => label_of(i, f);
				const missing = missing_columns(s, fields_of(i), [
					...number_labels(s, label, __),
					...number_keys(s, label, __),
				]);
				if (missing.length) {
					error.value = __(
						"This step uses {0}, which the step before no longer gives. Remove it here or pick another.",
						[missing.map((m) => column_words(m)).join(", ")]
					);
					error_kind.value = "refused";
					return;
				}
			}
			if (s.source.type === "DocType") await load_meta(s.source.name);
			// a child table's document's, for Start over's filter on its status (critic 7 #3)
			if (s.source.parent_doctype) await load_meta(s.source.parent_doctype);
			if (mode(s) === "rows" && !s.sort && s.source.type === "DocType") {
				const meta = meta_now(s.source.name);
				s.sort = {
					by: meta?.sort_field || "creation",
					order: (meta?.sort_order || "desc").toLowerCase(),
				};
				return; // the watcher fetches again with it
			}
			if (in_engine(steps.value, i)) {
				// the first N of the groups the filters keep, and the rest (critic 4 F-1), or an
				// order a page of rows cannot take: the query the chart is saved as, in the grouped
				// step's Order
				const out = await ask("frappe.analytics.page.insights.api.query", {
					spec: to_spec(steps.value, i, ctx.value),
					apart: 1,
				});
				if (mine !== request) return;
				rows.value = rows_of_result(out);
				result.value = null;
				refused.value = out.refused || null;
				return;
			}
			if (
				mode(s) === "rows" &&
				!s.sort &&
				s.source.type === "Result" &&
				!reads_groups(steps.value, i)
			) {
				// a result's rows as the step before showed them: its first value, largest first
				const value = base_fields(i).find((f) => is_numeric(f.fieldtype));
				if (value) {
					s.sort = { by: value.fieldname, order: "desc" };
					return;
				}
			}
			if (mode(s) === "rows") {
				const args = rows_args(
					steps.value,
					i,
					s.columns ? null : default_columns(i),
					ctx.value
				);
				const start = more ? rows.value?.rows.length || 0 : 0;
				const out = await ask("frappe.analytics.page.insights.api.get_rows", {
					rows: args,
					start,
					// the chart draws the rows a step's filter keeps: all of them, up to a server's page
					limit: s.source.type === "Result" ? STEP_ROWS : page_size.value,
					...rows_time(steps.value, i, ctx.value),
				});
				if (mine !== request) return;
				rows.value = more ? { ...out, rows: [...rows.value.rows, ...out.rows] } : out;
				result.value = null;
				// the rows of a step refused for adding two currencies: its refusal and ways (critic 6 #1)
				refused.value = out.refused || null;
			} else {
				const out = await ask("frappe.analytics.page.insights.api.query", {
					spec: spec.value,
					compare_to_date: compares(i) ? 1 : 0,
					// a Number card reads a value with no currency once (critic 6 #15)
					number: type_at(i) === "Number" ? 1 : 0,
					// a Number's change against a year before, as its options say
					compare:
						(type_at(i) === "Number" && steps.value[i].options?.compare) || undefined,
					// a Table's total row: the spec run without its groups, right for an average too
					totals: type_at(i) === "Table" ? 1 : 0,
					// amounts of several currencies, one number per currency (S1)
					apart: 1,
				});
				if (mine !== request) return;
				result.value = out;
				rows.value = null;
				// amounts of several currencies are not added: the engine says so, with its ways
				refused.value = out.refused || null;
			}
		} catch (e) {
			if (mine !== request) return;
			// a source the user may not read: nothing on the screen can help, so it says only that.
			// Once its fields were read, the refusal is of a part (a field, a related DocType): the
			// panel stays, the part is marked there, and the result says what to remove (T6;
			// critic 7 #2)
			if (e?.exc_type === "PermissionError" && !described[source_key(i)]) load_failed(e);
			else if (e?.exc_type === "PermissionError") {
				error.value = __("{0}. Remove it to see the result.", [
					plain_error(e).replace(/\.$/, ""),
				]);
				error_kind.value = "refused";
			} else if (
				can_retry(e) &&
				(result.value || rows.value) &&
				(more || (asked && asked === shown_key))
			)
				stale.value = {
					...stale_note(e, shown_time, { __, host, more }),
					retry: () => refresh({ more }),
				};
			else {
				error.value = plain_error(e);
				error_exc.value = e;
				// a Data Source that failed, or a Dataset too slow, may answer on a second try
				error_retry.value =
					can_retry(e) || /^Source|^DatasetTooSlow$/.test(e?.exc_type || "");
				// the step's document, when the refused value can only be of it: a saved metric
				// may read another table's rows, and the refusal does not say which
				const reads_saved = (n) =>
					n.kind === "saved" || (n.parts || []).some((p) => p.kind === "saved");
				if (
					e?.exc_type === "ParentValueError" &&
					!(steps.value[i]?.numbers || []).some(reads_saved)
				)
					error_document.value = steps.value[i]?.source.parent_doctype || null;
			}
		} finally {
			if (mine === request) loading.value = false;
			// a chart opens as saved once its first result has set what the screen fills in
			if (take_saved && mine === request) {
				take_saved = false;
				saved_steps.value = JSON.stringify(own_steps.value);
			}
			if (take_baseline && mine === request) {
				take_baseline = false;
				baseline.value = JSON.stringify(steps.value);
			}
		}
	}

	let timer = null;
	// a saved chart's Source just changed: what it dropped, said with what the change removed after
	// it, in one note
	let moved_to = null;
	// a removal that asked first, naming what goes with it (`view(i).asked`)
	let asked = false;
	// the steps as the last change left them, made whole: what the next change is held against
	let settled = null;
	watch(
		[steps, at],
		() => {
			const now = JSON.stringify(steps.value);
			if (settled !== null && now !== settled) {
				// what the change before took with it is said until the next change (critic 4 F-2)
				if (note.value?.removed) note.value = null;
				const out = reconcile(JSON.parse(settled), steps.value, ctx.value);
				if (JSON.stringify(out.steps) !== now) {
					settled = JSON.stringify(out.steps);
					steps.value = out.steps;
					at.value = Math.min(at.value, out.steps.length - 1);
					if (moved_to) note.value = source_note(moved_to, out.gone);
					else if (out.gone.length && !asked)
						note.value = {
							text: __("Removed with it: {0}.", [out.gone.join(", ")]),
							removed: true,
						};
					moved_to = null;
					asked = false;
					return;
				}
			}
			asked = false;
			moved_to = null;
			settled = now;
			clearTimeout(timer);
			timer = setTimeout(() => refresh(), 200);
			save_draft();
		},
		{ deep: true }
	);
	watch(page_size, () => refresh());

	// -- the chart

	const chart_type = computed({
		get: () => (step.value ? type_at(shown.value) : "Bar"),
		set: (v) => (step.value.chart_type = v),
	});
	// a result drawn as a Table asks again for its totals
	watch(chart_type, (now) => {
		if (now === "Table" && result.value && !("totals" in result.value)) refresh();
	});
	const chart_options = computed({
		get: () => step.value?.options || {},
		set: (v) => (step.value.options = v),
	});
	const labels = computed(() =>
		step.value ? number_labels(step.value, (f) => label_of(shown.value, f), __) : []
	);
	// the date the panel offers for the period: the step's own, else the source's usual one
	const date_field = computed(() =>
		step.value ? offered_date_field(step.value, base_fields(shown.value)) : null
	);

	// the groups a way of a refusal added, by step: "step:field", read from the marks the steps
	// keep (way_groups.js), so a saved chart and a kept draft know them; Group By leaves them out
	// (S2)
	const by_way = computed(() => way_group_keys(steps.value));
	// a saved grouping's field the pickers do not list (two links deep), as Group By names it: the
	// same answers, asked once for the page (use_named_fields.js)
	const named_groups = use_named_fields(
		() => step.value?.source,
		() => (step.value?.group || []).map((g) => g.field),
		() => fields.value
	);
	// a field of a linked record reads as its path in a heading: "Customer › Territory"
	function heading(c) {
		// an added column is headed by its kind, "% change", when there is one value it can
		// belong to; beside two values, by the label that was sent ("Count: % change")
		if (c?.kind === "metric" && c.show_as) {
			const values = (result.value?.columns || []).filter(
				(x) => x.kind === "metric" && !x.show_as
			);
			if (values.length === 1 && show_as_short(c.show_as, __))
				return { ...c, label: show_as_short(c.show_as, __) };
			const sent = spec.value?.metrics.find((m) => (m.key || key_of(m.metric)) === c.name);
			return sent?.label ? { ...c, label: sent.label } : c;
		}
		// the period column is named by its date field: "Posting Date"
		if (c?.kind === "time") {
			const dated = step.value?.group.find((g) => g.interval);
			return dated ? { ...c, label: label_of(shown.value, dated.field) } : c;
		}
		if (!c?.name || c.kind === "metric") return c;
		if (c.name === "period" && !c.interval) {
			const grain = period_grain(steps.value, shown.value);
			if (grain) c = { ...c, interval: grain };
		}
		const f =
			fields.value.find((x) => x.fieldname === c.name) || named_groups.value?.get(c.name);
		if (!f) return c;
		// a linked field's head reads its whole path, as its item does: "Account › Partner › Tier"
		return { ...c, label: f.label };
	}
	const shown_result = computed(() =>
		result.value ? { ...result.value, columns: result.value.columns.map(heading) } : null
	);
	const shown_rows = computed(() =>
		rows.value ? { ...rows.value, columns: rows.value.columns.map(heading) } : null
	);
	// a later step that only filters shows the result's rows; the chart draws them as the step
	// before drew its own: its groups along the axis, its numbers as values
	const rows_chart = computed(() => {
		const r = shown_rows.value;
		if (!r || current_mode.value !== "rows" || step.value?.source.type !== "Result")
			return null;
		// the step's period keeps its grain: a time axis, as the step before drew it
		const columns = r.columns.map((c) => ({
			...c,
			kind: c.interval ? "time" : is_numeric(c.fieldtype) ? "metric" : "group",
		}));
		if (
			!columns.some((c) => c.kind === "metric") ||
			!columns.some((c) => c.kind === "group" || c.kind === "time")
		)
			return null;
		return {
			columns,
			rows: r.rows.map((row) => columns.map((c) => row[c.name])),
			chart_type: type_at(shown.value),
			// what the reader's permissions limit the rows to, said under the chart
			limited_by: r.limited_by || null,
		};
	});

	// -- the steps after the values (the panel foot's +), and one step seen alone

	// the step's section whose + opens once it is drawn: {index, kind}
	const opens = ref(null);
	function take_steps(out) {
		steps.value = out.steps;
		at.value = out.at;
		return out.at;
	}
	function add_after(kind) {
		opens.value = { index: take_steps(next_steps(steps.value, kind)), kind };
	}
	const filter_result = (filter) => take_steps(filtered_steps(steps.value, filter));
	const count_result = () => take_steps(counted_steps(steps.value));
	// a step and the steps after it, which read its result
	function remove_step(i) {
		if (i < 1) return;
		steps.value = steps.value.slice(0, i);
		at.value = steps.value.length - 1;
	}
	/** A field's lowest and highest values over step i's rows, as the engine reads them: `{ lo,
	 * hi }`, or null. Over amounts of several currencies the engine refuses one Min and offers it
	 * per currency; the ends are the lowest and highest of those, as a range compares each row in
	 * its own currency (critic 6 #20). */
	async function spread(i, field) {
		const copy = JSON.parse(JSON.stringify(steps.value.slice(0, i + 1)));
		Object.assign(copy[i], {
			group: [],
			sort: null,
			limit: null,
			compare: null,
			other: false,
		});
		copy[i].numbers = ["Min", "Max"].map((aggregate) => ({ kind: "field", aggregate, field }));
		const out = await call("frappe.analytics.page.insights.api.query", {
			spec: to_spec(copy, i, ctx.value),
			apart: 1,
		});
		const rows = (out?.rows || []).filter((r) => r.length >= 2);
		const ends = (k) => rows.map((r) => r[r.length - k]).filter((v) => typeof v === "number");
		const lo = ends(2);
		const hi = ends(1);
		return lo.length && hi.length ? { lo: Math.min(...lo), hi: Math.max(...hi) } : null;
	}
	/** The explore state as one step's sections read it: `step`, its fields, its labels. The
	 * panel draws every step's sections; the result shown is the last step's. */
	function view(i) {
		const s = computed(() => steps.value[i] || null);
		return {
			...api,
			at: computed(() => i),
			step: s,
			fields: computed(() => fields_of(i)),
			// its fields are not known: asked and not answered, or the ask failed (critic 7 #18). A
			// DocType's only: a later step's key changes with every edit before it, and a step just
			// made opens its picker at once (ticket 164 review)
			fields_state: computed(() =>
				!reads_own_rows(steps.value[i]?.source) || described[source_key(i)]
					? null
					: fields_failed[source_key(i)]
					? "failed"
					: "loading"
			),
			related: computed(() =>
				reads_own_rows(s.value?.source) ? described_related[source_key(i)] || [] : []
			),
			labels: computed(() =>
				s.value ? number_labels(s.value, (f) => label_of(i, f), __) : []
			),
			values: computed(() =>
				s.value
					? numbers_of(s.value).map((n) => value_label(n, (f) => label_of(i, f), __))
					: []
			),
			date_field: computed(() =>
				s.value ? offered_date_field(s.value, base_fields(i)) : null
			),
			// its pickers end with the way to a second step (grammar S5)
			offers_next: computed(() => offers_next(steps.value, i)),
			// the columns its values give the step after it, with their labels
			value_keys: computed(() =>
				s.value ? number_keys(s.value, (f) => label_of(i, f), __) : []
			),
			take: (field) => take(field, i),
			// what a change to this step takes from the steps after it, in words (A4)
			gone_with: (change) => later_gone(steps.value, i, change, ctx.value),
			// the change asked first: the note does not say again what went with it
			asked: () => (asked = true),
			// a new column made in its editor (choice 17 B): a field of the step from then on
			make_column: (column) => make_column(column, i),
			// "Save on <source>": a column of this chart saved on its DocType or Dataset
			saved_of: (key) => saved_of(key, i),
			save_column: saves_columns(i)
				? (fieldname, name, how) => save_column(fieldname, i, name, how)
				: null,
			// a field's lowest and highest values over this step's rows, for the ranges proposed
			spread: (field) => spread(i, field),
		};
	}

	/** "Save on Workspaces": step i's own column `fieldname` saved on its DocType or Dataset (an
	 * Analytics Column), with the step's own columns it reads, those first; from then on a field of
	 * the source for every chart, named by the same key, so the step drops its own. */
	async function save_column(fieldname, i = shown.value, name = null, { update = false } = {}) {
		const s = steps.value[i];
		// a column moved onto its source is no work left unsaved: with nothing else changed, the
		// way out asks nothing after it (216's ux 1)
		const was_changed = changed.value;
		// changing the saved column of that key (opened to change it): that one document
		const changing = update ? saved_of(fieldname, i) : null;
		// named on saving: keyed by its name, as every chart on the source will name it
		const before = s.calculated.find((c) => c.fieldname === fieldname);
		// a saved column being changed keeps its key: every chart names it by that
		if (name && before && !saved_of(fieldname, i)) {
			const taken = new Set([
				...fields_of(i).map((f) => f.fieldname),
				...s.calculated.map((c) => c.fieldname),
			]);
			taken.delete(fieldname);
			const key = column_key(name, taken);
			if (key !== fieldname) rekey(s, fieldname, key);
			const named = s.calculated.find((c) => c.fieldname === key);
			named.label = name;
			if (named.related) named.ui = { ...named.ui, named: true };
			if (named.column) named.column = { ...named.column, label: name };
			fieldname = key;
		}
		const own = (name) =>
			s.calculated.find((c) => c.fieldname === name && (c.column || c.related));
		const order = [];
		const visit = (name) => {
			const c = own(name);
			if (!c || order.includes(c)) return;
			if (c.column) names_of(c.column).forEach((n) => visit(n.split(".")[0]));
			order.push(c);
		};
		visit(fieldname);
		for (const c of order) {
			let column;
			if (c.related) column = { related: { ...c.related } };
			else {
				const { key, label, ...rest } = c.column;
				column = rest;
			}
			const target = changing && c.fieldname === fieldname;
			// one the source already has as it is: the chart uses that one. Another of the same
			// key is refused by the server, never written over (R272)
			if (!target && same_as_saved(c.fieldname, column, i)) {
				s.calculated = s.calculated.filter((x) => x !== c);
				continue;
			}
			await call("frappe.analytics.doctype.analytics_column.analytics_column.save_column", {
				source_type: s.source.type,
				source: s.source.name,
				label: c.label || c.fieldname,
				fieldname: c.fieldname,
				column,
				...(target ? { name: changing } : {}),
			});
			s.calculated = s.calculated.filter((x) => x !== c);
		}
		// its fields again: the saved ones are its fields now
		delete described[source_key(i)];
		await ensure_fields(i);
		if (!was_changed && baseline.value !== null) baseline.value = JSON.stringify(steps.value);
		return order.map((c) => c.label || c.fieldname);
	}
	/** Step s's own column `from` keyed `to`, wherever the step names it: a field, a path's head,
	 * a name in a formula. */
	function rekey(s, from, to) {
		// the step's own name, or a path's head: never a linked record's field of that name
		const word = new RegExp(`(^|[^A-Za-z0-9_.])${from}(?![A-Za-z0-9_])`, "g");
		const walk = (v) => {
			if (typeof v === "string") return v.replace(word, (m, lead) => lead + to);
			if (Array.isArray(v)) return v.map(walk);
			if (v && typeof v === "object")
				return Object.fromEntries(
					Object.entries(v).map(([k, x]) => [k, WORDS.has(k) ? x : walk(x)])
				);
			return v;
		};
		for (const part of [
			"calculated",
			"group",
			"filters",
			"numbers",
			"columns",
			"sort",
			"date_field",
		])
			if (s[part]) s[part] = walk(s[part]);
		// its labels are a person's words: kept as they were
	}
	/** Whether step i's source has a saved column `key` that does what `column` does. */
	function same_as_saved(key, column, i) {
		const f = base_fields(i).find((x) => x.saved_column && x.fieldname === key);
		return Boolean(f) && canonical(f.column) === canonical(column);
	}
	/** The saved column (Analytics Column) of step i's source keyed `key`, by its document's name. */
	const saved_of = (key, i = shown.value) =>
		base_fields(i).find((f) => f.saved_column && f.fieldname === key)?.saved_column || null;
	/** Whether step i reads a DocType's or a Dataset's own rows, where a column can be saved. */
	const saves_columns = (i) => ["DocType", "Dataset"].includes(steps.value[i]?.source?.type);

	/** A new column of the engine's kinds into step i, or in place of the one of the same key. */
	function make_column(column, i = shown.value) {
		const s = steps.value[i];
		const field = as_field(column);
		const at = s.calculated.findIndex((c) => c.fieldname === field.fieldname);
		if (at >= 0) {
			if (JSON.stringify(s.calculated[at]) !== JSON.stringify(field)) way_rests_on(i, field);
			s.calculated.splice(at, 1, field);
		} else s.calculated.push(field);
		return field.fieldname;
	}
	// A currency way's groups, kept on a chart before the screens read amounts apart themselves
	// (S1), rest on the amounts of the values it was taken for: a value changed, or a column one
	// reads, they go; the result reads the amounts apart again where they need it
	function way_rests_on(i, field) {
		const reads = (n) => [n, ...(n.parts || [])].some((p) => p.field === field.fieldname);
		if ((steps.value[i].numbers || []).some(reads)) drop_way_groups(i);
	}
	/** Step i's groups a way added go. */
	function drop_way_groups(i) {
		const s = steps.value[i];
		if (s.group.some((g) => g.way)) s.group = without_way_groups(s).group;
	}

	// -- saving

	// the name a person would give it: "Sales Invoices by Status", "Sum of Total by Month"
	const word = (i, field) => short_label(label_of(i, field)).split(" › ").pop();
	// what the shown result counts: a later step counts what the step before grouped by, its
	// customers, not the invoices
	const counted = computed(() => {
		if (!step.value) return "";
		const first = steps.value[0].source;
		const before = shown.value > 0 ? steps.value[shown.value - 1].group[0] : null;
		// a Dataset's name already names its rows ("Document Changes"): it is not made plural
		if (!before && first.type === "Dataset") return first.name;
		return plural(
			before ? word(shown.value - 1, before.field) : __(first.label || first.name)
		);
	});
	const save_title = computed(() => {
		if (!step.value) return "";
		// a title typed in the Chart tab is the chart's name: it has one
		if (step.value.options?.title) return step.value.options.title;
		const many = counted.value;
		const values = title_values(step.value, (f) => label_of(shown.value, f), __);
		const count = values.length === 1 && values[0] === __("Count");
		const and = (list) => list.reduce((a, b) => __("{0} and {1}", [a, b]));
		// a funnel's values are its stages: named by the first, not every stage joined by "and"
		if (chart_type.value === "Funnel" && values.length > 1 && !step.value.group.length)
			return __("{0} funnel", [values[0]]).slice(0, 120);
		const what = count || !values.length ? many : and(values);
		const by = step.value.group
			.filter((g) => !is_apart(g.field))
			.map((g) => {
				const grain = INTERVALS.find((i) => i.value === g.interval);
				return grain ? __(grain.label) : word(shown.value, g.field);
			});
		const title = by.length ? __("{0} by {1}", [what, and(by)]) : what;
		return title.slice(0, 120);
	});
	async function save({ title, chart }) {
		title = String(title || "").trim();
		if (!title) throw new Error(__("Give the chart a name"));
		// the name given here is the chart's one name: a title typed in the Chart tab was its draft,
		// dropped once the chart is saved (a failed save keeps it)
		const { title: typed, ...options } = step.value.options || {};
		const drop_typed = () => {
			if (typed !== undefined) step.value.options = options;
		};
		// a list of the first step's rows is saved as a List chart (grammar L1, spec part 8)
		const as_list = shown.value === 0 && current_mode.value === "rows";
		// the chart's own: a dashboard's filters and period shown over it are not kept (critic 5 #3)
		const mine = own_steps.value;
		const base = as_list
			? list_spec(mine, 0, step.value.columns ? null : default_columns(0), ctx.value)
			: to_spec(mine, shown.value, ctx.value);
		const saved = JSON.parse(JSON.stringify(mine));
		if (typed !== undefined) saved[shown.value].options = JSON.parse(JSON.stringify(options));
		const explore_state = { steps: saved, at: at.value };
		const { name, modified } = await write_chart(
			{
				title,
				chart_type: as_list
					? "List"
					: current_mode.value === "rows" && !rows_chart.value
					? "Table"
					: chart_type.value,
				spec: base,
				options: { ...options, explore: explore_state },
			},
			chart && chart_ref.value?.can_write
				? { name: chart, modified: chart_ref.value.modified }
				: null
		);
		drop_typed();
		chart_ref.value = { name, title, can_write: true, modified };
		saved_steps.value = JSON.stringify(own_steps.value);
		baseline.value = JSON.stringify(steps.value);
		clear_draft();
		return { charts: [name] };
	}

	// -- unsaved work: kept per DocType or chart, and offered back

	let draft_key = null;
	let draft_ready = false;
	function save_draft() {
		if (embedded || !draft_key || !draft_ready) return;
		// a draft holds only what the person changed: a screen as it opened keeps none
		if (!changed.value) {
			clear_draft();
			return;
		}
		try {
			localStorage.setItem(
				DRAFT + draft_key,
				JSON.stringify({
					steps: steps.value,
					at: at.value,
					chart: chart_ref.value,
					when: Date.now(),
				})
			);
		} catch {
			// private window: nothing kept
		}
	}
	function read_draft(key) {
		try {
			const draft = JSON.parse(localStorage.getItem(DRAFT + key) || "null");
			// a draft kept before formulas were chips holds a custom expression of two parts
			for (const st of draft?.steps || []) {
				st.numbers = (st.numbers || []).map((n) => with_id(as_formula(n)));
				st.joins ||= [];
				with_rank(st);
			}
			return draft;
		} catch {
			return null;
		}
	}
	function clear_draft() {
		try {
			// a card in a dashboard's Edit keeps no draft, and leaves Explore's own alone
			if (draft_key && !embedded) localStorage.removeItem(DRAFT + draft_key);
		} catch {
			// nothing kept
		}
	}

	// -- sources, for the Source picker

	const sources = ref(null);
	// the list could not be had: the picker says so and offers to ask again
	const sources_failed = ref(false);
	async function load_sources() {
		if (sources.value) return;
		sources_failed.value = false;
		try {
			// with the often explored, home's Explore tiles, so the two lists agree
			sources.value = await call("frappe.analytics.page.insights.api.get_sources");
		} catch (e) {
			sources_failed.value = true;
			throw e;
		}
	}
	// a child table's rows name the document they belong to: /explore/Sales Invoice Item?parent=Sales Invoice
	// a source picked starts fresh there (explore_link.js `explore_intent`); `how` asks for kept work
	function go_to_source(
		type,
		name,
		parent_doctype = null,
		how = { fresh: true },
		replace = false
	) {
		if (type === "Dataset") {
			if (props.query?.dataset === name && !props.route?.[0] && !how.kept) return;
			explore_intent(`Dataset:${name}`, how);
			return go(host, explore_href({ dataset: name }), { replace });
		}
		const parent = parent_doctype ? `?parent=${encodeURIComponent(parent_doctype)}` : "";
		// the source on screen picked again: nothing opens, so nothing is marked
		if (is_here(name, parent_doctype) && !how.kept) return;
		explore_intent(name, how);
		go(host, `/desk/insights/explore/${encodeURIComponent(name)}${parent}`, { replace });
	}
	// a saved chart's Source changed: the chart stays, with what the new source can hold, and the
	// panel says what it could not keep
	let moving = 0;
	async function change_source(source) {
		// two picks in a row: the last one wins, whichever answer comes first
		const mine = ++moving;
		const moved = [{ ...steps.value[0], source }];
		let out;
		try {
			out = await call("frappe.analytics.page.insights.api.describe_source", {
				source: source_of(moved, 0),
			});
		} catch (e) {
			if (mine !== moving) return;
			note.value = {
				text: __("The source was not changed"),
				description: plain_error(e),
			};
			return;
		}
		const key = `${source.type}:${source.name}`;
		described[key] = out.fields;
		described_related[key] = out.related || [];
		if (mine !== moving) return;
		const kept = keep_for_source(steps.value[0], source, fields_of(0), out.fields, __);
		moved_to = { name: source.name, dropped: kept.dropped, counts: kept.counts };
		note.value = source_note(moved_to);
		steps.value = [kept.step, ...steps.value.slice(1)];
	}
	function source_note({ name, dropped, counts }, gone = []) {
		if (!dropped.length && !gone.length)
			return { text: __("Now from {0}, with all it held", [__(name)]) };
		const words = [];
		if (dropped.length)
			words.push(
				__("Not kept, {0} has no field for it: {1}.", [__(name), dropped.join(", ")])
			);
		if (counts) words.push(__("It counts the rows of {0} now.", [__(name)]));
		if (gone.length) words.push(__("Removed with it: {0}.", [gone.join(", ")]));
		return { text: __("Now from {0}", [__(name)]), description: words.join(" ") };
	}
	function is_here(name, parent_doctype = null) {
		const here = props.route?.[0] || null;
		return here === name && (props.query?.parent || null) === (parent_doctype || null);
	}
	// kept work, opened on its source; on the source on screen, in place (the address is the same),
	// and the work on screen moves aside
	function open_kept({ key, draft }, replace = false) {
		const s = kept_source(draft);
		if (!s) return;
		if (is_here(s.name, s.parent_doctype)) {
			save_draft();
			explore_intent(s.name, { kept: key });
			open().catch(load_failed);
			return;
		}
		go_to_source(s.type, s.name, s.parent_doctype || null, { kept: key }, replace);
	}
	// "Your unsaved work is kept · On Sales Invoice": the newest, besides what is on screen
	function offer_kept(except) {
		const store = browser_storage();
		const kept = store && newest_kept(store, except);
		if (!kept) return null;
		const s = kept_source(kept.draft);
		return {
			text: __("Your unsaved work is kept"),
			description:
				kept.count > 1
					? __("On {0}, and {1} more", [
							kept.draft.chart?.title || __(s?.name || ""),
							kept.count - 1,
					  ])
					: __("On {0}", [kept.draft.chart?.title || __(s?.name || "")]),
			action: { label: __("Open it"), onClick: () => open_kept(kept) },
		};
	}

	// -- opening: from the address

	// what the card ran that its link cannot carry (a dashboard's filter on a record that the
	// chart reads by a different field on each source, or in a step), said over the numbers
	function left_out_words(q) {
		const left = parse(q.left_out);
		if (!Array.isArray(left) || !left.length) return "";
		return __("The card is also filtered by {0}, which this chart's filters cannot hold.", [
			left.join(", "),
		]);
	}

	function parse(value) {
		if (!value) return null;
		if (typeof value !== "string") return value;
		try {
			return JSON.parse(value);
		} catch {
			return null;
		}
	}
	// each saved Metric the user can compute: the one DocType it reads (none for a formula over
	// several) and its date field
	async function metric_info(names) {
		if (!names.length) return {};
		const found = await call("frappe.analytics.page.insights.api.search_metrics", { names });
		return Object.fromEntries((found || []).map((m) => [m.name, m]));
	}
	// the saved Metrics the steps' values read, themselves or as a formula's parts
	const saved_names = (list) => [
		...new Set(
			list.flatMap((step) =>
				(step.numbers || []).flatMap((n) =>
					n.kind === "saved"
						? [n.name]
						: (n.parts || []).filter((p) => p.kind === "saved").map((p) => p.name)
				)
			)
		),
	];
	/** Keeps the units of saved Metrics as `search_metrics` gives them. */
	function take_units(found) {
		const out = { ...metric_units.value };
		for (const m of found || []) out[m.name] = metric_unit(m);
		metric_units.value = out;
		const before = { ...metric_before.value };
		for (const m of found || []) before[m.name] = Boolean(m.reads_before);
		metric_before.value = before;
	}
	async function steps_for_spec(spec_value, chart_type = null) {
		// a list's rows, as a flow's link gives them
		if (spec_value.source && !spec_value.metrics) return steps_from_rows(spec_value);
		const specs = [spec_value, ...Object.values(spec_value.steps || {})];
		const names = specs.flatMap((s) =>
			(s.metrics || []).filter((m) => m.metric).map((m) => m.metric)
		);
		const known = await metric_info([...new Set(names)]);
		take_units(Object.values(known));
		return steps_from_spec(spec_value, (n) => known[n] || null, { chart_type });
	}

	async function open() {
		settled = null;
		opening.value = true;
		load_error.value = null;
		load_kind.value = null;
		note.value = null;
		draft_ready = false;
		chart_ref.value = null;
		fixed.value = null;
		saved_steps.value = null;
		take_saved = false;
		over.value = null;
		baseline.value = null;
		take_baseline = false;
		draft_key = null;
		const q = props.query || {};
		const doctype = props.route[0] || null;
		// the pick that opened this, taken at once, so a mark never outlives its opening
		const intent = embedded
			? null
			: take_explore_intent(q.dataset && !doctype ? `Dataset:${q.dataset}` : doctype);
		let next = null;
		let next_at = 0;
		try {
			if (q.chart) {
				const c = await call("frappe.analytics.page.insights.api.get_chart", {
					name: q.chart,
				});
				if (c.locked) {
					// the page keeps the chart's title over the refusal (critic 125 #29)
					chart_ref.value = {
						name: c.name,
						title: c.title || c.name,
						can_write: c.can_write,
						standard: c.standard,
						modified: c.modified,
					};
					load_error.value = c.locked;
					load_kind.value = "refused";
					return;
				}
				// a list opens as Explore's list of rows (grammar L1): as it was left, else from its rows
				if (c.chart_type === "List")
					next = c.options?.explore?.steps?.length
						? c.options.explore.steps
						: steps_from_rows(c.spec);
				else if (c.options?.explore?.steps?.length) {
					next = reopened_steps(c.options.explore.steps);
					next_at = c.options.explore.at ?? next.length - 1;
					// its saved Metrics' units, and which read periods before (a growth), before its
					// spec is made from the steps: else "N before" beside a growth comes back
					take_units(Object.values(await metric_info(saved_names(next))));
				} else {
					next = await steps_for_spec(c.spec, c.chart_type);
					if (next) {
						// a chart made by the API keeps its options (a Number's `compare`), as a saved one
						const { explore, ...options } = c.options || {};
						Object.assign(next[next.length - 1], {
							chart_type: c.chart_type,
							...(Object.keys(options).length ? { options } : {}),
						});
						next_at = next.length - 1;
					}
				}
				if (!next && embedded) {
					load_error.value = __(
						"This chart cannot be changed here. Open it from its own page."
					);
					return;
				}
				const title = c.title || c.name;
				chart_ref.value = {
					name: c.name,
					title,
					can_write: c.can_write,
					standard: c.standard,
					modified: c.modified,
				};
				if (!next) {
					steps.value = [];
					fixed.value = c;
					return;
				}
				// from a dashboard's card: the chart with the dashboard's filters and period over it;
				// its type, title and options stay the chart's
				const run = run_over_chart(c.spec, parse(q.spec));
				const left = left_out_words(q);
				// the dashboard's parts over the chart's own steps, held apart: the chart opens
				// unchanged, and Save keeps only what the person changes
				const parts = run && over_parts(c.spec, run);
				if (parts) {
					const i = Math.max(0, Math.min(next_at, next.length - 1));
					const on = i > 0 && is_empty_step(next[i]) ? i - 1 : i;
					over.value = { at: on, parts };
					next = with_over(next, on, parts);
					take_saved = take_baseline = true;
					note.value = {
						text: over_note(run_over_words(c.spec, run)),
						description: [__("Save keeps them out of the chart."), left]
							.filter(Boolean)
							.join(" "),
					};
				}
				// a run the screen cannot hold apart: shown as unsaved work over the chart
				const shown = run && !parts ? await steps_for_spec(run, c.chart_type) : null;
				if (shown) {
					const { explore, ...options } = c.options || {};
					Object.assign(shown[shown.length - 1], { chart_type: c.chart_type, options });
					saved_steps.value = JSON.stringify(next);
					take_baseline = true;
					steps.value = shown;
					at.value = shown.length - 1;
					note.value = {
						text: over_note(run_over_words(c.spec, run)),
						description: left || undefined,
					};
					load_sources().catch(() => null);
					return;
				}
				if (left && !parts)
					note.value = { text: __("Not filtered as the card is"), description: left };
				take_saved = take_baseline = true;
				// work over a dashboard's run is not kept: the chart's own address reopens it bare
				draft_key = parts ? null : `chart:${c.name}`;
				// changes left unsaved when the person went elsewhere come back, still to be saved
				const draft = embedded || !draft_key ? null : read_draft(draft_key);
				if (draft?.steps?.length && !same_steps(draft.steps, next)) {
					take_saved = take_baseline = false;
					saved_steps.value = baseline.value = JSON.stringify(next);
					// the changes were made on the chart as read then: a save over a newer one is refused
					if (draft.chart?.modified) chart_ref.value.modified = draft.chart.modified;
					next = draft.steps;
					next_at = draft.at || 0;
					note.value = {
						text: __("Your unsaved changes are back."),
						action: { label: __("Discard"), onClick: start_over },
					};
				}
			} else if (q.spec) {
				const spec_value = parse(q.spec) || {};
				const chart_type =
					spec_value.source && !spec_value.metrics ? "List" : q.chart_type;
				next = await steps_for_spec(spec_value, chart_type || null);
				if (!next) {
					// shown read only with the reason (fixed_chart.vue): what Explore cannot change is
					// this rule's alone, so a link to any spec opens (Flow's links, ticket 137)
					steps.value = [];
					fixed.value = { spec: spec_value, chart_type: chart_type || "Table" };
					return;
				}
				if (chart_type) next[next.length - 1].chart_type = chart_type;
				next_at = next.length - 1;
				take_baseline = true;
			} else if (q.dataset && !doctype && !q.metric) {
				// a Dataset opens as a DocType does, on its rows, with the work kept on it
				const source = { type: "Dataset", name: q.dataset };
				const own = intent;
				next = [new_step(source)];
				const filters = parse(q.filters);
				if (Array.isArray(filters)) {
					const shown = filters_from_spec(filters) || { filters: [], joins: [] };
					next[0].filters = shown.filters;
					next[0].joins = shown.joins;
				}
				draft_key = `${source.type}:${source.name}`;
				take_baseline = true;
				const plain = !embedded && !filters;
				const store = plain && own ? browser_storage() : null;
				if (own?.fresh && store) keep_aside(store, draft_key);
				if (own?.kept && store) take_kept(store, own.kept, draft_key);
				const draft = plain && !own?.fresh ? read_draft(draft_key) : null;
				if (plain && own?.fresh) note.value = offer_kept(draft_key);
				if (draft?.steps?.length && !same_work(draft.steps, next)) {
					take_baseline = false;
					baseline.value = JSON.stringify(next);
					next = draft.steps;
					next_at = draft.at || 0;
					chart_ref.value = draft.chart || null;
					note.value = {
						text: __("Your unsaved work here is back."),
						action: { label: __("Start over"), onClick: start_over },
					};
				}
			} else if (doctype || q.metric) {
				// a Metric on a Dataset opens on the Dataset, as one on a DocType opens on it
				let source = doctype
					? { type: "DocType", name: doctype }
					: q.dataset
					? { type: "Dataset", name: q.dataset }
					: null;
				if (source && q.parent) source.parent_doctype = q.parent;
				// a child table opened without its document (an address, a kept draft, a link) is
				// the Source picker's "Rows of …": read through its parent, which the address then
				// names, so it starts as that does, with the document's status (critic 7 #3)
				if (
					source?.type === "DocType" &&
					!q.parent &&
					(await load_meta(source.name))?.istable
				) {
					const out = await call("frappe.analytics.page.insights.api.describe_source", {
						source: { doctype: source.name },
					});
					const parent = out.source?.parent_doctype;
					const others = (out.parent_doctypes || []).filter((p) => p !== parent);
					if (others.length) took_parent = { name: source.name, parent, others };
					if (intent) explore_intent(source.name, intent);
					const query = new URLSearchParams({ ...q, parent });
					go(
						host,
						`/desk/insights/explore/${encodeURIComponent(source.name)}?${query}`,
						{
							replace: true,
						}
					);
					return;
				}
				// with a DocType given, the metric's date only picks the grouping: a failed lookup opens it ungrouped
				const info = q.metric ? metric_info([q.metric]) : null;
				const known = info
					? (await (source ? info.catch(() => ({})) : info))[q.metric]
					: null;
				if (!source && q.metric) {
					if (!known?.doctype && !known?.dataset)
						throw new Error(__("Metric {0} not found, or not one source", [q.metric]));
					source = known.dataset
						? { type: "Dataset", name: known.dataset }
						: { type: "DocType", name: known.doctype };
				}
				next = [new_step(source)];
				const filters = parse(q.filters);
				// a fresh start of a DocType that can be submitted leaves its cancelled ones out, and
				// a child table's rows those of its cancelled documents (U1, critic 7 #3)
				if (!filters && !q.metric)
					next[0].filters = starting_filters(
						await load_meta(source.name),
						await load_meta(source.parent_doctype)
					);
				if (Array.isArray(filters)) {
					// a Dataset has no child tables: its filters are its own columns'
					const given =
						source.type === "Dataset"
							? { filters, dropped: 0 }
							: list_filters(source.name, filters);
					const shown = filters_from_spec(given.filters) || { filters: [], joins: [] };
					next[0].filters = shown.filters;
					next[0].joins = shown.joins;
					if (given.dropped)
						note.value = {
							text:
								given.dropped === 1
									? __(
											"A filter on a child table was left out: Explore filters by the fields of {0} only.",
											[__(source.name)]
									  )
									: __(
											"{0} filters on child tables were left out: Explore filters by the fields of {1} only.",
											[given.dropped, __(source.name)]
									  ),
						};
				}
				if (q.metric) next[0].numbers = [with_id({ kind: "saved", name: q.metric })];
				// a metric opens as its page draws it: by month along its date
				const of_source =
					source.type === "Dataset"
						? known?.dataset === source.name
						: known?.doctype === source.name;
				if (known?.date_field && of_source) {
					next[0].group = [{ field: known.date_field, interval: "Monthly" }];
					// a level as a line, as its page draws it (30 C)
					next[0].chart_type = known.over_time === "to_date" ? "Line" : "Bar";
				}
				draft_key = `${source.type}:${source.name}`;
				const plain = !embedded && !filters && !q.metric;
				const store = plain && intent ? browser_storage() : null;
				// picked: a fresh start, with what was kept offered; asked for: the kept work
				if (intent?.fresh && store) keep_aside(store, draft_key);
				// the work on screen, if any, moves aside for the work asked for: the note says so
				const swapped =
					intent?.kept &&
					intent.kept !== draft_key &&
					read_draft(draft_key)?.steps?.length;
				if (intent?.kept && store) take_kept(store, intent.kept, draft_key);
				const draft = plain && !intent?.fresh ? read_draft(draft_key) : null;
				// work kept before the address named the parent reads through the same one
				const kept_first = draft?.steps?.[0]?.source;
				if (
					kept_first?.name === source.name &&
					source.parent_doctype &&
					!kept_first.parent_doctype
				)
					kept_first.parent_doctype = source.parent_doctype;
				take_baseline = true;
				if (plain && intent?.fresh) note.value = offer_kept(draft_key);
				// a table of several documents, opened without one: say whose rows these are
				if (
					took_parent?.name === source.name &&
					took_parent.parent === source.parent_doctype
				)
					note.value = {
						text: __("Rows of {0}", [__(took_parent.parent)]),
						description: __(
							"{0} is also a table of {1}: open one of those and pick its rows under Source.",
							[__(source.name), took_parent.others.map((d) => __(d)).join(", ")]
						),
					};
				took_parent = null;
				if (draft?.steps?.length && !same_work(draft.steps, next)) {
					take_baseline = false;
					baseline.value = JSON.stringify(next);
					next = draft.steps;
					next_at = draft.at || 0;
					chart_ref.value = draft.chart || null;
					note.value = {
						text: __("Your unsaved work here is back."),
						description: swapped
							? __("The work you had open is kept too.")
							: undefined,
						action: { label: __("Start over"), onClick: start_over },
					};
				}
			} else {
				// Explore with no source: the newest kept work comes back, on its source; asked for
				// the list of sources (Home's Explore), the list, with that work offered
				const store = embedded ? null : browser_storage();
				const kept = store && !intent?.fresh && newest_kept(store);
				if (kept) {
					open_kept(kept, true);
					return;
				}
				if (intent?.fresh) note.value = offer_kept(null);
				steps.value = [];
				await load_sources();
				return;
			}
			steps.value = next;
			at.value = Math.max(0, Math.min(next_at, next.length - 1));
			load_sources().catch(() => null);
		} finally {
			opening.value = false;
			setTimeout(() => (draft_ready = true), 0);
		}
	}

	function start_over() {
		settled = null;
		clear_draft();
		// a kept draft the page could not open is left from its refusal too (critic 7 #2)
		load_error.value = null;
		load_kind.value = null;
		// a saved chart goes back to what was saved
		if (draft_key?.startsWith("chart:")) {
			note.value = null;
			open().catch(load_failed);
			return;
		}
		const first = steps.value[0];
		baseline.value = null;
		take_baseline = true;
		const source =
			first.source.type === "Result"
				? { type: "DocType", name: first.source.name }
				: first.source;
		const fresh = new_step(source);
		// both metas were read when the source opened
		fresh.filters = starting_filters(meta_now(source.name), meta_now(source.parent_doctype));
		steps.value = [fresh];
		at.value = 0;
		note.value = null;
	}

	let opened = null;
	// the parent a child table opened without one was given, for the note of the next opening
	let took_parent = null;
	watch(
		() => JSON.stringify([props.route, props.query]),
		(key) => {
			if (key === opened) return;
			opened = key;
			open().catch(load_failed);
		},
		{ immediate: true }
	);

	// -- the address of what is on screen, for Copy Link

	function link() {
		const base = `${host.base_url || window.location.origin}/desk/insights/explore`;
		const s = steps.value[0];
		if (!s) return base;
		if (current_mode.value !== "rows")
			return `${base}?spec=${encodeURIComponent(JSON.stringify(spec.value))}`;
		const path = s.source.type === "DocType" ? `/${encodeURIComponent(s.source.name)}` : "";
		const q = new URLSearchParams();
		if (s.source.type === "Dataset") q.set("dataset", s.source.name);
		// a child table's rows name their document, or the link reopens on another (critic 7 #3)
		if (s.source.parent_doctype) q.set("parent", s.source.parent_doctype);
		if (step.value.filters.length)
			q.set("filters", JSON.stringify(spec_filters(step.value.filters, step.value.joins)));
		const qs = q.toString();
		return `${base}${path}${qs ? `?${qs}` : ""}`;
	}

	// the conditions the result compares in each row's own currency: `{filters, groups}` (A-2)
	const in_each_currency = computed(
		() => (current_mode.value === "rows" ? rows.value : result.value)?.in_each_currency || {}
	);
	// the first N are taken in each currency where the groups shown keep currencies apart, the
	// rows of a step that filters them too: one reading for Show and the line (critic 6 #5)
	// the groups that keep amounts of each currency apart, which the person may not have picked
	// (a currency way's): said as "Each currency apart", left out of a suggested title (critic 6 #15)
	// each grouping that keeps currencies apart, to its one name (`currency_group_label`), read
	// from the result shown: the rows of a later step name an earlier step's grouping too
	const shown_columns = computed(
		() => (current_mode.value === "rows" ? rows.value : result.value)?.columns || []
	);
	const apart_labels = computed(() => currency_group_labels(shown_columns.value, __));
	// said by what the spec keeps apart, the same for a reader whose rows hold one currency (critic 7
	// #7); ranked in each currency only where the rows hold several
	const apart_groups = computed(
		() =>
			new Set(
				shown_columns.value.filter(keeps_currencies_apart).map((c) => group_key(c.name))
			)
	);
	const is_apart = (field) => apart_groups.value.has(group_key(field));
	// a grouping the product keeps amounts apart by, which Group By does not show (S2): one a
	// currency way added, or one by an amount's own currency ("Currency of Net Sales"); the value
	// says "in each currency" instead
	const hides_group = (i, field) =>
		by_way.value.has(`${i}:${field}`) || apart_labels.value.has(group_key(field));
	// the values kept apart by currency: their items say "in each currency" (S2), also by a shown
	// per-company grouping
	const in_each_currency_keys = computed(() => {
		const by_record = [...apart_groups.value].some((k) => !apart_labels.value.has(k));
		const keys = shown_columns.value.filter(
			(c) =>
				c.kind === "metric" &&
				((c.currency_field && apart_labels.value.has(group_key(c.currency_field))) ||
					(by_record &&
						(c.currency_field || c.currency_by || c.fieldtype === "Currency")))
		);
		return new Set(keys.map((c) => c.name));
	});
	// a grouping as Group By, Order, Show and a step's header say it (critic 6 #15)
	const group_label = (i, field) =>
		apart_labels.value.get(group_key(field)) || label_of(i, field);
	const ranks_each_currency = computed(() => shown_columns.value.some((c) => c.currency_group));

	const api = {
		in_each_currency,
		ranks_each_currency,
		apart_groups,
		is_apart,
		hides_group,
		in_each_currency_keys,
		group_label,
		steps,
		at,
		shown,
		step,
		chart_ref,
		fixed,
		dirty,
		changed,
		leaving_saved,
		leave_kept,
		discard: clear_draft,
		note,
		load_error,
		load_kind,
		error_retry,
		error_exc,
		error_kind,
		error_document,
		refused_parts,
		refused,
		by_way,
		drop_way_groups,
		reopen: () => open().catch(load_failed),
		opening,
		page_size,
		metric_units,
		metric_before,
		level_dates,
		fields,
		related,
		base_fields,
		label_of,
		take,
		loading,
		result,
		rows,
		error,
		stale,
		refresh,
		current_mode,
		spec,
		chart_type,
		chart_options,
		labels,
		date_field,
		shown_result,
		shown_rows,
		default_columns,
		counted,
		save_title,
		save,
		sources,
		sources_failed,
		load_sources,
		go_to_source,
		change_source,
		start_over,
		// the kept work that came back, as its note offers to leave it: "Start over" or "Discard"
		kept_back: computed(() =>
			note.value?.action?.onClick === start_over ? note.value.action.label : null
		),
		link,
		result_name: (i) => result_name(steps.value, i, ctx.value),
		// Save as Dataset: the chart's own steps up to step `i`, as a chart of that step holds them
		step_spec: (i) => to_spec(own_steps.value, i, ctx.value),
		rows_chart,
		add_after,
		opens,
		filter_result,
		count_result,
		remove_step,
		view,
	};
	return api;
}
