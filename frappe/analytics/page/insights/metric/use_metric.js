// The metric page's state: one Metric document, edited in place, and what the
// page shows of it: the number at any time, the number by month, and the rows it counts. A saved
// metric with no change asks the engine by its name; a changed or new one asks with its fields
// inline, so the page shows what Save would store. A Metric stores the spec's metric: the page
// edits it as fields (`metric_spec.js` turns one into the other).
//
// Address: /desk/insights/metrics/<name>, or /desk/insights/metrics/new?spec=<json>&name=<name>
// (Explore's Save as Metric gives the spec of the value it was on, and a name for it).
import { computed, reactive, ref, shallowRef, watch } from "vue";

import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { save_as_read } from "../charts.js";
import { can_retry, error_text, is_permission_error } from "../errors.js";
import { field_words } from "../field_words.js";

import { load_meta, meta_now } from "../explore/meta.js";
import {
	condition_words,
	number_label,
	pick_date_field,
	starting_filters,
} from "../explore/state.js";
import { metric_fields, metric_inline, metric_spec } from "./metric_spec.js";

// the fields the page edits; the rest of the document stays as it is
export const EDITED = [
	"type",
	"document_type",
	"dataset",
	"parent_doctype",
	"aggregate",
	"field",
	"date_field",
	// how each period reads (in it, at its end, its last month's level), and the end of what is
	// open at its end
	"over_time",
	"grain",
	"end_date_field",
	"filters",
	"formula",
	"format",
	"currency",
	"convert_to",
	"convert_rates",
	"decimals",
	"good_direction",
	"certified",
	"description",
	// a variant or a share of a Metric, kept as Explore made it (`metric_spec.js` narrows)
	"narrowed",
];

const FORMULA_REF = /\{([^{}]+)\}/g;
const DRAFT = "insights-metric:";

function parse_filters(value) {
	if (Array.isArray(value)) return value;
	try {
		const out = JSON.parse(value || "[]");
		// a Desk filter names its DocType first: the page keeps [field, op, value]
		return Array.isArray(out) ? out.map((f) => (f.length === 4 ? f.slice(1) : f)) : [];
	} catch {
		return [];
	}
}

const plain_error = (e) => error_text(e, __);

// a Metric document as the page's fields: its spec's, and its own
function fields_of(d) {
	let spec = {};
	try {
		spec = JSON.parse(d.spec || "{}") || {};
	} catch {
		// a spec the page cannot read opens empty; the engine says why it is refused
	}
	return { ...metric_fields(spec), certified: d.certified, description: d.description };
}

export function use_metric(props) {
	const host = useHost();
	const name = computed(() => {
		const n = props.route[0] || "new";
		return n === "new" ? null : n;
	});

	const doc = reactive({}); // the fields of EDITED, as the page has them
	const saved = ref(null); // the same fields as stored, as JSON: tells a change
	let stored_spec = null; // the spec as stored: a formula's parts keep their keys on a save
	// why the saved metric cannot be computed by this reader (`get_metric_lock`), as a chart's lock
	// is: the page asks for none of its numbers, rows or fields (critic 4 #19)
	const lock = ref(null);
	let stored_modified = null; // and the `modified` they were read at
	// {name, metric_name, owner, creation, modified}: `modified` as read, which Save sends back
	const info = ref(null);
	const can_write = ref(false);
	const load_error = ref(null);
	// the open failed in a way a second try may mend: offered with a Retry (T5)
	const load_retry = ref(false);
	// the number failed in a way a second try may mend, not a refusal of what it asks
	const error_retry = ref(true);
	const ready = ref(false);
	// unsaved changes to a saved metric come back after the person went elsewhere inside Desk,
	// which an island cannot stop
	const restored = ref(false);
	const draft_key = () => DRAFT + name.value;
	// `{fields, modified}`: the changes, and the metric as read when they were made; a draft kept
	// before it held `modified` is the fields alone
	function read_draft() {
		try {
			const kept = JSON.parse(localStorage.getItem(draft_key()) || "null");
			return kept && !kept.fields ? { fields: kept, modified: null } : kept;
		} catch {
			return null;
		}
	}
	function write_draft() {
		if (!name.value || !ready.value || !can_write.value) return;
		try {
			const kept = { fields: pick(doc), modified: info.value?.modified };
			if (dirty.value) localStorage.setItem(draft_key(), JSON.stringify(kept));
			else localStorage.removeItem(draft_key());
		} catch {
			// private window: nothing kept
		}
	}
	function discard() {
		try {
			localStorage.removeItem(draft_key());
		} catch {
			// nothing kept
		}
		Object.assign(doc, JSON.parse(saved.value));
		if (info.value) info.value.modified = stored_modified;
		restored.value = false;
	}

	const is_new = computed(() => !name.value);
	const given_name = ref(null);
	const counted = () =>
		JSON.stringify(
			["document_type", "dataset", "aggregate", "field", "filters", "formula"].map(
				(f) => pick(doc)[f]
			)
		);
	const is_formula = computed(() => doc.type === "Formula" || doc.type === "Variant");
	// a variant or a share of another Metric: said in words, changed in Explore
	const is_narrowed = computed(() => Boolean(doc.narrowed));
	const narrowed_words = ref("");
	watch(
		() => JSON.stringify(doc.narrowed || null),
		async (text) => {
			narrowed_words.value = "";
			if (!doc.narrowed) return;
			// locked, it opens without its filters' values: their fields only (`without_values`)
			if (lock.value) {
				const path = (f) =>
					String(f)
						.split(".")
						.map((x) => field_words(x, __))
						.join(" › ");
				const s = doc.narrowed;
				const filters = [
					...(s.parts || []).flatMap((p) => p.filters || []),
					...(s.filters || []),
				];
				const fields = [...new Set(filters.map((f) => path(f[0])))];
				const base = s.metric ?? (s.parts || []).find((p) => p.metric)?.metric ?? "";
				const what = s.metric !== undefined ? base : __("Share of {0}", [base]);
				narrowed_words.value = fields.length
					? __("{0}, narrowed by {1}", [what, fields.join(", ")])
					: what;
				return;
			}
			const spec = JSON.stringify(metric_spec(pick(doc)));
			const words = await call("frappe.analytics.page.insights.api.metric_words", {
				spec,
				name: name.value || null,
			}).catch(() => "");
			if (text === JSON.stringify(doc.narrowed || null)) narrowed_words.value = words || "";
		}
	);
	// a metric not read yet, or that failed to open, is still the one its address names (critic 5 B-6)
	const title = computed(
		() => info.value?.metric_name || info.value?.name || name.value || __("New Metric")
	);
	const dirty = computed(
		() => ready.value && (is_new.value || JSON.stringify(pick(doc)) !== saved.value)
	);
	// a new metric as it opened (blank, or as Save as Metric filled it): left untouched, leaving
	// it loses nothing, so nothing is asked (ticket 221)
	const opened_as = ref(null);
	const touched = computed(
		() => ready.value && is_new.value && JSON.stringify(pick(doc)) !== opened_as.value
	);

	function pick(d) {
		const out = {};
		for (const f of EDITED) out[f] = f === "filters" ? parse_filters(d.filters) : d[f] ?? null;
		out.certified = out.certified ? 1 : 0;
		return out;
	}

	async function open() {
		ready.value = false;
		lock.value = null;
		load_error.value = null;
		load_retry.value = false;
		info.value = null;
		try {
			if (name.value) {
				given_name.value = null;
				const [d, write, locked] = await Promise.all([
					call("frappe.client.get", { doctype: "Metric", name: name.value }),
					call("frappe.client.has_permission", {
						doctype: "Metric",
						docname: name.value,
						perm_type: "write",
					}).catch(() => null),
					call("frappe.analytics.page.insights.api.get_metric_lock", {
						name: name.value,
					}).catch(() => null),
				]);
				lock.value = locked || null;
				Object.assign(doc, pick(fields_of(d)));
				saved.value = JSON.stringify(pick(fields_of(d)));
				stored_spec = JSON.parse(d.spec || "null");
				info.value = {
					name: d.name,
					metric_name: d.metric_name,
					owner: d.owner,
					creation: d.creation,
					modified: d.modified,
				};
				stored_modified = d.modified;
				// a standard one changes only in developer mode, also for Administrator, whom
				// permissions do not stop (`standard.is_locked`)
				can_write.value =
					Boolean(write?.has_permission) && !(d.is_standard && !host.developer_mode);
				const draft = can_write.value ? read_draft() : null;
				restored.value = Boolean(draft) && JSON.stringify(draft.fields) !== saved.value;
				if (restored.value) {
					Object.assign(doc, draft.fields);
					// made on the metric as read then: a save over a newer one is refused
					if (draft.modified) info.value.modified = draft.modified;
				}
			} else {
				let given = null;
				try {
					given = JSON.parse(props.query?.spec || "null");
				} catch {
					given = null;
				}
				Object.assign(
					doc,
					pick(
						given
							? metric_fields(given)
							: { type: "Aggregate", aggregate: "Count", format: "Number" }
					)
				);
				given_name.value = props.query?.name
					? { name: props.query.name, what: counted() }
					: null;
				saved.value = null;
				opened_as.value = JSON.stringify(pick(doc));
				stored_spec = null;
				const create = await call("frappe.client.has_permission", {
					doctype: "Metric",
					docname: "",
					perm_type: "create",
				}).catch(() => null);
				can_write.value = Boolean(create?.has_permission);
			}
			ready.value = true;
		} catch (e) {
			load_error.value = plain_error(e);
			load_retry.value = can_retry(e);
		}
	}

	// -- the source: a DocType, or a Dataset, whose rows it counts

	const source_name = () => doc.dataset || doc.document_type || null;
	const has_source = computed(() => Boolean(doc.dataset || doc.document_type));
	// the source as the step sections and the engine name it
	const source = computed(() =>
		doc.dataset
			? { type: "Dataset", name: doc.dataset }
			: doc.document_type
			? {
					type: "DocType",
					name: doc.document_type,
					...(doc.parent_doctype ? { parent_doctype: doc.parent_doctype } : {}),
			  }
			: null
	);
	const source_arg = () =>
		doc.dataset
			? { dataset: doc.dataset }
			: {
					doctype: doc.document_type,
					...(doc.parent_doctype ? { parent_doctype: doc.parent_doctype } : {}),
			  };

	// -- the source's fields: the DocType's own (a Metric's fields and filters are its own)

	const fields = shallowRef([]);
	// false while a source's fields load: the panel waits to name them, never shows a fieldname
	const fields_ready = ref(true);
	const fields_error = ref("");
	async function load_fields() {
		fields.value = [];
		fields_error.value = "";
		if (is_formula.value || !has_source.value) return;
		const source = source_name();
		if (locked_now()) {
			fields.value = named_fields();
			// their labels and types, so a filter reads "Published is Yes", not its stored "1"
			call("frappe.analytics.page.insights.api.get_metric_named_fields", {
				name: name.value,
			})
				.then((found) => {
					if (!locked_now() || source !== source_name() || !found?.length) return;
					const known = new Map(found.map((f) => [f.fieldname, f]));
					fields.value = fields.value.map((f) => ({ ...f, ...known.get(f.fieldname) }));
				})
				.catch(() => {});
			return;
		}
		fields_ready.value = false;
		try {
			const [out] = await Promise.all([
				call("frappe.analytics.page.insights.api.describe_source", {
					source: source_arg(),
				}),
				doc.dataset ? null : load_meta(source),
			]);
			if (source !== source_name()) return;
			fields.value = (out.fields || []).filter(
				(f) => !f.fieldname.includes(".") && !f.calculated
			);
		} catch (e) {
			if (source !== source_name()) return;
			// anything but a refusal: the pickers say the fields did not load, never "no number"
			if (!is_permission_error(e)) {
				fields.value = [];
				fields_error.value = plain_error(e);
				return;
			}
			fields.value = named_fields();
		} finally {
			if (source === source_name()) fields_ready.value = true;
		}
	}
	// a source the person may not read: the fields the metric names, in words, so its filters are
	// not called missing (they are there; the rows are what is refused)
	function named_fields() {
		const named = [doc.field, doc.date_field, ...parse_filters(doc.filters).map((f) => f[0])];
		return [...new Set(named.filter((n) => n && n !== "docstatus"))].map((n) => ({
			fieldname: n,
			label: field_words(n, __),
			is_date: n === doc.date_field,
		}));
	}
	// the lock holds while the page shows the metric as saved
	const locked_now = () =>
		lock.value && JSON.stringify(pick(doc)) === saved.value ? lock.value : "";
	function label_of(fieldname) {
		return (
			fields.value.find((f) => f.fieldname === fieldname)?.label ||
			field_words(fieldname, __)
		);
	}
	const date_fields = computed(() => fields.value.filter((f) => f.is_date));
	// a formula is named by what it was made from (Explore's column), never by an aggregate it lacks
	const value_label = computed(() =>
		is_formula.value
			? given_name.value?.name || __("Formula")
			: number_label(
					{ kind: "field", aggregate: doc.aggregate, field: doc.field },
					label_of,
					__
			  )
	);
	// a formula's parts: the metrics it names
	const parts = computed(() =>
		is_formula.value
			? [...new Set([...(doc.formula || "").matchAll(FORMULA_REF)].map((m) => m[1]))]
			: []
	);

	// a part that is no Metric the user can read: refused where it is typed, as Save refuses it.
	// One the user may see but not compute (it reads a source they cannot) says so (R277)
	const known_parts = reactive({}); // name -> true, false (none), or "locked"
	watch(
		parts,
		async (names) => {
			const asked = names.filter((n) => !(n in known_parts));
			if (!asked.length) return;
			try {
				const found = await call("frappe.analytics.page.insights.api.search_metrics", {
					names: asked,
				});
				const have = new Set((found || []).map((x) => x.name));
				const other = asked.filter((n) => !have.has(n));
				const locked = new Set(
					other.length
						? await call("frappe.analytics.page.insights.api.locked_metrics", {
								names: other,
						  })
						: []
				);
				for (const n of asked)
					known_parts[n] = have.has(n) ? true : locked.has(n) ? "locked" : false;
			} catch {
				// not known either way: the query says what it cannot read
			}
		},
		{ immediate: true }
	);
	// the one source a saved formula, variant or share reads, as Explore opens it by its name
	// (`?metric=`): `{doctype}` or `{dataset}`; null for none or several (ticket 221)
	const home = ref(null);
	watch(
		() => (is_formula.value && !is_new.value ? name.value : null),
		async (n) => {
			home.value = null;
			if (!n) return;
			try {
				const [found] = await call("frappe.analytics.page.insights.api.search_metrics", {
					names: [n],
				});
				if (found?.dataset) home.value = { dataset: found.dataset };
				else if (found?.doctype) home.value = { doctype: found.doctype };
			} catch {
				// no Explore for it: the page still draws it
			}
		},
		{ immediate: true }
	);
	const missing_parts = computed(() => parts.value.filter((n) => known_parts[n] === false));
	const locked_parts = computed(() => parts.value.filter((n) => known_parts[n] === "locked"));
	const invalid = computed(() =>
		missing_parts.value.length
			? __("No metric named {0}", [missing_parts.value.join(", ")])
			: ""
	);
	watch(invalid, () => refresh());

	// -- what the page shows

	// the metric as the spec reads it: by name while unchanged, else as the page's fields say. A new
	// one is named by what it counts, as Save offers it, never "New Metric" ("Sum of Grand Total
	// adds amounts…", critic 5 #24)
	const own_label = () => (is_new.value ? suggested_name() : title.value);
	function definition(label = own_label()) {
		if (!dirty.value && name.value) return { metric: name.value };
		return inline(label);
	}
	function inline(label = own_label()) {
		return metric_inline(pick(doc), label);
	}
	const spec_of = (metric, more = {}) => ({ version: 1, metrics: [metric], ...more });

	const number = shallowRef(null); // the engine's result at any time
	const by_month = shallowRef(null); // the engine's result by month
	const rows = shallowRef(null); // {columns, rows, total}
	const error = ref(null);
	// the error is a refusal: the person may not read the source (T6)
	const refused = ref(false);
	const loading = ref(false);
	const sort = ref(null);
	const page_size = ref(20);
	// a formula reads over time when its parts do; an aggregate when it has a date
	const has_chart = computed(() => is_formula.value || Boolean(doc.date_field));
	// a part read N periods before has no value at any time: the number is its last month's (a
	// year before has one, as the engine's total does)
	const reads_before = computed(
		() =>
			is_formula.value &&
			(metric_spec(pick(doc)).parts || []).some(
				(p) => p.offset === "previous" || Number.isInteger(p.offset?.periods)
			)
	);

	function columns_of() {
		if (doc.dataset) {
			// a Dataset's rows have no name: its date, its value, then its first columns
			const own = fields.value.filter((f) => !f.via).map((f) => f.fieldname);
			const first = [doc.date_field, doc.aggregate !== "Count" ? doc.field : null];
			return [...new Set([...first.filter((f) => f && own.includes(f)), ...own])].slice(
				0,
				5
			);
		}
		const meta = meta_now(doc.document_type);
		const have = new Set(fields.value.map((f) => f.fieldname));
		const title_field =
			meta?.title_field && have.has(meta.title_field) ? [meta.title_field] : [];
		const status = have.has("status") ? ["status"] : [];
		const date = doc.date_field && have.has(doc.date_field) ? [doc.date_field] : [];
		const value =
			doc.aggregate !== "Count" && doc.field && have.has(doc.field) ? [doc.field] : [];
		return [...new Set([...title_field, ...status, ...date, ...value])]
			.slice(0, 4)
			.concat("name");
	}

	// the engine's answer for `spec`: amounts of several currencies, one number per currency (S1)
	const ask = (spec) => call("frappe.analytics.page.insights.api.query", { spec, apart: 1 });

	let request = 0;
	async function refresh({ more = false } = {}) {
		if (!ready.value) return;
		const mine = ++request;
		loading.value = true;
		error.value = null;
		error_retry.value = true;
		refused.value = false;
		try {
			if (is_formula.value ? !doc.formula : !has_source.value) {
				number.value = by_month.value = rows.value = null;
				return;
			}
			// the lock first: a part it may not read is also missing from the reader's Metrics
			if (locked_now()) {
				number.value = by_month.value = rows.value = null;
				error.value = locked_now();
				refused.value = true;
				return;
			}
			if (invalid.value) {
				number.value = by_month.value = rows.value = null;
				error.value = invalid.value;
				return;
			}
			const metric = definition();
			const asks = [];
			if (!more) {
				if (!reads_before.value)
					asks.push(
						ask(spec_of(metric)).then((r) => mine === request && (number.value = r))
					);
				asks.push(
					has_chart.value
						? ask(spec_of(metric, { time: { interval: "month" } })).then((r) => {
								if (mine !== request) return;
								by_month.value = r;
								if (reads_before.value) number.value = r;
						  })
						: Promise.resolve((by_month.value = null))
				);
			}
			if (!is_formula.value) {
				if (!fields.value.length) await load_fields();
				if (!sort.value && !(doc.dataset && !doc.date_field)) {
					sort.value = {
						by:
							doc.date_field ||
							meta_now(doc.document_type)?.sort_field ||
							"creation",
						order: "desc",
					};
				}
				const start = more ? rows.value?.rows.length || 0 : 0;
				asks.push(
					call("frappe.analytics.page.insights.api.get_rows", {
						rows: {
							version: doc.dataset ? 2 : 1,
							source: source_arg(),
							columns: columns_of(),
							filters: parse_filters(doc.filters),
							order_by: sort.value ? [sort.value] : [],
						},
						start,
						limit: page_size.value,
					}).then((answer) => {
						if (mine !== request) return;
						rows.value = more
							? { ...answer, rows: [...rows.value.rows, ...answer.rows] }
							: answer;
					})
				);
			} else rows.value = null;
			await Promise.all(asks);
		} catch (e) {
			if (mine !== request) return;
			// an answer to the fields as they were is not shown beside an error about these
			if (!more) number.value = by_month.value = rows.value = null;
			error.value = plain_error(e);
			error_retry.value = can_retry(e);
			refused.value = is_permission_error(e);
		} finally {
			if (mine === request) loading.value = false;
		}
	}

	let timer = null;
	watch(
		() => JSON.stringify(pick(doc)),
		() => {
			write_draft();
			clearTimeout(timer);
			timer = setTimeout(() => refresh(), 250);
		}
	);
	// a new source: none of the old one's fields, its own date
	async function set_source({ type, name: picked }) {
		if (type === source.value?.type && picked === source_name()) return;
		const meta = type === "DocType" ? await load_meta(picked) : null;
		doc.document_type = type === "DocType" ? picked : null;
		doc.dataset = type === "Dataset" ? picked : null;
		doc.parent_doctype = null;
		doc.currency = null;
		doc.convert_to = doc.convert_rates = null;
		// a DocType that can be submitted starts without its cancelled documents, as Explore does (U1)
		doc.filters = starting_filters(meta);
		doc.field = null;
		if (doc.aggregate !== "Count") doc.aggregate = "Count";
		sort.value = null;
		await load_fields();
		doc.date_field = pick_date_field(fields.value);
	}
	watch([sort, page_size], () => refresh(), { deep: true });

	// -- saving

	// the page's fields over the metric as it was read: one changed since is refused
	async function save() {
		const d = pick(doc);
		const out = await save_as_read(
			"Metric",
			name.value,
			{
				spec: JSON.stringify(metric_spec(d, stored_spec)),
				description: d.description,
				certified: d.certified,
			},
			info.value.modified
		);
		stored_modified = out.modified;
		info.value = { ...info.value, modified: out.modified };
		saved.value = JSON.stringify(pick(fields_of(out)));
		stored_spec = JSON.parse(out.spec || "null");
		restored.value = false;
		write_draft();
		return out;
	}
	// a new metric's name, offered: the one it was given (Explore's value) while it still counts
	// what it was given for, else what it counts with its filters, never a bare "Count" for a
	// filtered count (grammar N5)
	function suggested_name() {
		// saved as a new one: a name of its own, never the stored one's
		if (!is_new.value && info.value?.metric_name)
			return __("{0} (copy)", [info.value.metric_name]);
		if (given_name.value?.what === counted()) return given_name.value.name;
		const filters = parse_filters(doc.filters);
		if (!filters.length) return value_label.value;
		const words = filters.map((f) => condition_words(f, label_of)).join(__(" and "));
		return __("{0} where {1}", [value_label.value, words]);
	}
	// the fields a new Metric is inserted with; save_metric_dialog offers its name, selected
	function new_doc() {
		const d = pick(doc);
		return {
			metric_name: suggested_name(),
			spec: JSON.stringify(metric_spec(d)),
			description: d.description,
			certified: d.certified,
		};
	}
	// before and after: the stored metric and the page's, at any time
	async function before_after() {
		const [before, after] = await Promise.all([
			call("frappe.analytics.page.insights.api.query", {
				spec: spec_of({ metric: name.value }),
			}),
			call("frappe.analytics.page.insights.api.query", { spec: spec_of(inline()) }),
		]);
		return { before, after };
	}
	function where_used() {
		return call("frappe.analytics.page.insights.api.where_used", { metric: name.value });
	}

	let opened = null;
	watch(
		() => JSON.stringify([props.route, props.query]),
		async (key) => {
			if (key === opened) return;
			opened = key;
			sort.value = null;
			await reopen();
		},
		{ immediate: true }
	);
	// the address's metric read again: the first open, and Retry when it failed
	async function reopen() {
		await open();
		if (load_error.value) return;
		await load_fields();
		if (is_new.value && !doc.date_field && !is_formula.value)
			doc.date_field = pick_date_field(fields.value);
		refresh();
	}
	// the metric as stored now, the page's changes and their draft gone
	async function reload() {
		discard();
		await open();
		await load_fields();
		refresh();
	}

	return {
		name,
		doc,
		info,
		can_write,
		load_error,
		load_retry,
		error_retry,
		reopen,
		restored,
		discard,
		reload,
		ready,
		is_new,
		is_formula,
		is_narrowed,
		narrowed_words,
		title,
		dirty,
		fields,
		fields_ready,
		fields_error,
		load_fields,
		date_fields,
		label_of,
		value_label,
		parts,
		missing_parts,
		locked_parts,
		invalid,
		number,
		by_month,
		reads_before,
		home,
		touched,
		rows,
		error,
		refused,
		loading,
		sort,
		page_size,
		has_chart,
		refresh,
		source,
		has_source,
		set_source,
		save,
		new_doc,
		before_after,
		where_used,
		inline,
		parse_filters,
	};
}
