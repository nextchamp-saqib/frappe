// What the builder's levels (levels.js) read of a source beyond its own fields: a field's icon, a
// linked DocType's fields, the related records, and what can be brought from them.
import { describe_link, describe_related } from "../explore/links.js";
import { load_meta } from "../explore/meta.js";
import {
	SEP,
	is_numeric,
	linked_field,
	related_column,
	related_cut,
	related_names,
} from "../explore/state.js";
import { translate as __ } from "@framework/ui/utils";

export function field_icon(f) {
	if (f.related) return "lucide-git-branch";
	// a new column, made in Columns: its icon there, in every picker and on every item
	if (f.made || f.column) return "lucide-square-function";
	if (f.calculated) return "lucide-calculator";
	if (f.is_date || ["Date", "Datetime"].includes(f.fieldtype)) return "lucide-calendar";
	if (["Int", "Float", "Currency", "Percent", "Duration"].includes(f.fieldtype))
		return "lucide-hash";
	if (f.fieldtype === "Link" || f.fieldtype === "Dynamic Link") return "lucide-link";
	if (f.fieldtype === "Select") return "lucide-list";
	if (f.fieldtype === "Check") return "lucide-square-check";
	return "lucide-type";
}

export function source_icon(source) {
	if (source?.type === "Dataset" || source?.type === "Result") return "lucide-database";
	return "lucide-file-text";
}

/** A linked DocType's fields, as the step names them: "Customer › Territory", `customer.territory`.
 * `from`: the step's DocType source the Link `prefix` is followed from, whose `link.field` the
 * engine reads; none for a step's result. A Link to a Dataset (`link_to`) gives its columns. */
export async function linked_level(doctype, prefix, prefix_labels, from = null, link_to = null) {
	const dataset = link_to === "Dataset";
	// its meta, so its list view's fields come first
	if (!dataset) await load_meta(doctype);
	const out = dataset
		? await describe_link(doctype, null, null, link_to)
		: from
		? await describe_link(from.doctype, prefix, from.parent_doctype)
		: await describe_link(doctype);
	const named = (f) =>
		linked_field(prefix, prefix_labels, { ...f, label: String(f.label).replace(/: /, SEP) });
	return {
		own: out.fields.filter((f) => !f.via).map(named),
		deeper: out.fields.filter((f) => f.via).map(named),
	};
}

/** The related lists, as rows: the form's Connections first (Sales Invoice first for a
 * Customer), then its tables, then the rest in name order. */
export function related_rows(related = []) {
	const named = related_names(related);
	const cut = related_cut(related);
	const head = named.slice(0, cut);
	const ordered = [
		...head.filter((r) => r.kind !== "child"),
		...head.filter((r) => r.kind === "child"),
		...named.slice(cut),
	];
	return ordered.map((r, k) => ({
		key: `related:${k}`,
		label: r.name,
		hint: r.kind === "child" ? __("Table") : r.link_label || r.link_field,
		icon: "lucide-git-branch",
		entry: r,
		into: true,
	}));
}

// the date a related list is counted by when a person asks for its first or latest
const PREFERRED_DATES = ["posting_date", "transaction_date", "date", "creation"];

/** What can be brought from a related list: Count; the first and latest of its date; Sum of…,
 * Average of…; every date's Minimum and Maximum and every number's Sum and Average by search; and
 * any field of its first or last record by one of its `dates` (`pick(how, date)`). */
export async function related_values(entry, via = null, via_label = null) {
	const out = await describe_related(entry);
	const own = out.fields.filter((f) => !f.via);
	const dates = own.filter((f) => f.is_date || ["Date", "Datetime"].includes(f.fieldtype));
	const numbers = own.filter((f) => f.can_aggregate && is_numeric(f.fieldtype));
	const date =
		PREFERRED_DATES.map((n) => dates.find((f) => f.fieldname === n)).find(Boolean) || dates[0];
	// `which`: the related records it reads, { filters, where_words } ("Which of them?")
	const column = (how, f = null, which = {}) =>
		related_column({
			entry,
			via,
			via_label,
			how,
			field: f?.fieldname || null,
			field_label: f?.label || null,
			field_type: f?.fieldtype || null,
			...which,
		});
	const row = (key, label, icon, how, f) => ({
		key,
		label,
		icon,
		how,
		f,
		make: (which) => column(how, f, which),
	});
	const rows = [row("count", __("Count"), "lucide-hash", "Count")];
	if (date) {
		rows.push(
			row(
				`min:${date.fieldname}`,
				__("Minimum of {0}", [date.label]),
				"lucide-calendar",
				"First",
				date
			)
		);
		rows.push(
			row(
				`max:${date.fieldname}`,
				__("Maximum of {0}", [date.label]),
				"lucide-calendar",
				"Latest",
				date
			)
		);
	}
	const search = [];
	for (const d of dates) {
		search.push(
			row(
				`min:${d.fieldname}`,
				__("Minimum of {0}", [d.label]),
				"lucide-calendar",
				"First",
				d
			)
		);
		search.push(
			row(
				`max:${d.fieldname}`,
				__("Maximum of {0}", [d.label]),
				"lucide-calendar",
				"Latest",
				d
			)
		);
	}
	const sums = numbers.map((n) =>
		row(`sum:${n.fieldname}`, __("Sum of {0}", [n.label]), "lucide-hash", "Sum", n)
	);
	const averages = numbers.map((n) =>
		row(`avg:${n.fieldname}`, __("Average of {0}", [n.label]), "lucide-hash", "Average", n)
	);
	search.push(...sums, ...averages);
	const pick = (how, by = date) =>
		by
			? own
					.filter((f) => !f.each && f.fieldtype !== "Table")
					.map((f) => ({
						key: `${how}:${by.fieldname}:${f.fieldname}`,
						label: f.label,
						icon: field_icon(f),
						how,
						f,
						make: (which = {}) =>
							related_column({
								entry,
								via,
								via_label,
								how,
								field: f.fieldname,
								field_label: f.label,
								field_type: f.fieldtype,
								order_by: by.fieldname,
								order_label: by.label,
								...which,
							}),
					}))
			: [];
	return {
		rows,
		search,
		sums,
		averages,
		date,
		// the preferred date first: what "First record's…" orders by unless another is picked
		dates: date ? [date, ...dates.filter((d) => d !== date)] : [],
		pick,
		// the related record's own fields: "Which of them?" is a condition on one of them
		fields: own.filter((f) => !f.each && f.fieldtype !== "Table"),
	};
}

/** A related value as a field the step can group by or count: the new column comes with it. */
export function related_field(column) {
	return {
		fieldname: column.fieldname,
		label: column.label,
		fieldtype: column.fieldtype,
		is_date: ["Date", "Datetime"].includes(column.fieldtype),
		can_group: true,
		can_aggregate: is_numeric(column.fieldtype),
		calculated: true,
		related: column.related,
		new_column: column,
	};
}
