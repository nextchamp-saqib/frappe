// What the field picker lists, apart from how it draws: a source's fields in the order a person
// looks for them, the Links it can follow, the fields one Link further (for search, by their
// path), the related records, and what can be brought from them. Moved out of
// explore/field_picker.vue so every picker of the builder shell lists the same things.
import { describe, followable } from "../explore/links.js";
import { load_meta, meta_now } from "../explore/meta.js";
import {
	SEP,
	is_numeric,
	linked_field,
	path_label,
	related_column,
	related_cut,
	related_names,
} from "../explore/state.js";
import { translate as __ } from "@framework/ui/utils";

// a tree's bookkeeping is nobody's field
const BOOKKEEPING = new Set(["lft", "rgt", "old_parent"]);
// the record's own bookkeeping comes last; who made it and when stay with the rest
const STANDARD = new Set(["name", "modified_by", "docstatus", "idx"]);

export function field_icon(f) {
	if (f.related) return "lucide-git-branch";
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

/** The fields of one level, in the order a person looks for them: the list view's and the
 * standard filters' first, in the form's order, then the rest, then the record's own bookkeeping. */
export function ordered(fields, doctype, lead = []) {
	const meta = doctype ? meta_now(doctype) : null;
	const first = new Set();
	if (meta) {
		if (meta.title_field) first.add(meta.title_field);
		for (const df of meta.fields || []) {
			if (df.in_list_view || df.in_standard_filter) first.add(df.fieldname);
		}
		if (meta.fields?.some((df) => df.fieldname === "status")) first.add("status");
	}
	const rank = (f) => {
		if (lead.includes(f.fieldname)) return -1;
		const name = String(f.fieldname).split(".").pop();
		if (first.has(name)) return 0;
		if (STANDARD.has(name)) return 2;
		return 1;
	};
	return fields
		.map((f, k) => ({ f, k }))
		.sort((a, b) => rank(a.f) - rank(b.f) || a.k - b.k)
		.map(({ f }) => f);
}

/** A level's own fields and the fields one Link further: the root's from the step, split on
 * `via`. */
export function split_level(fields) {
	return { own: fields.filter((f) => !f.via), deeper: fields.filter((f) => f.via) };
}

/** The rows of one level: its own fields, and the fields one Link further for search only. */
export function level_rows({
	own,
	deeper = [],
	self,
	accept = () => true,
	links = true,
	lead = [],
}) {
	const kept = (f) => !BOOKKEEPING.has(String(f.fieldname).split(".").pop());
	const field_rows = ordered(own.filter(kept), self, lead)
		.filter((f) => accept(f) || (links && followable_here(f, self)))
		.map((f) => ({
			key: f.fieldname,
			// a linked level's own field by its own name: the menu says whose it is
			label:
				f.via && !f.fieldname.slice(f.via.length + 1).includes(".")
					? String(f.label).split(SEP).pop()
					: f.label,
			icon: field_icon(f),
			field: f,
			pick: accept(f),
			into: links && followable_here(f, self),
			into_label: __("Fields of {0}", [f.label]),
		}));
	const search_rows = deeper
		.filter((f) => kept(f) && accept(f))
		.map((f) => {
			const label = String(f.label).replace(/: /, SEP);
			return {
				key: f.fieldname,
				label,
				icon: field_icon(f),
				field: { ...f, label },
				pick: true,
			};
		});
	return { field_rows, search_rows };
}

// a Link of a deeper level carries the path in its `via`; the check is on the field itself
function followable_here(f, self) {
	return followable({ ...f, via: undefined }, self);
}

/** A linked DocType's fields, as the step names them: "Customer › Territory", `customer.territory`. */
export async function linked_level(doctype, prefix, prefix_labels) {
	// its meta, so its list view's fields come first
	await load_meta(doctype);
	const out = await describe(doctype);
	const named = (f) =>
		linked_field(prefix, prefix_labels, { ...f, label: String(f.label).replace(/: /, SEP) });
	return {
		related: out.related || [],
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
 * Average of…; every date's Minimum and Maximum and every number's Sum and Average by search. */
export async function related_values(entry, via = null, via_label = null) {
	const out = await describe(entry.doctype);
	const own = out.fields.filter((f) => !f.via);
	const dates = own.filter((f) => f.is_date || ["Date", "Datetime"].includes(f.fieldtype));
	const numbers = own.filter((f) => f.can_aggregate && is_numeric(f.fieldtype));
	const date =
		PREFERRED_DATES.map((n) => dates.find((f) => f.fieldname === n)).find(Boolean) || dates[0];
	const column = (how, f = null) =>
		related_column({
			entry,
			via,
			via_label,
			how,
			field: f?.fieldname || null,
			field_label: f?.label || null,
			field_type: f?.fieldtype || null,
		});
	const row = (key, label, icon, how, f) => ({
		key,
		label,
		icon,
		how,
		f,
		make: () => column(how, f),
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
	return { rows, search, sums, averages };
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

export { path_label };
