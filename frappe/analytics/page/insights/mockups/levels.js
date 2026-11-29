// The picker's levels for the mockups, built from the fixed sample (sample.js). A level is
// what kit/step_picker.vue draws: { title, placeholder, groups, search_only?, editor? }.
import { translate as __ } from "@framework/ui/utils";

import { LINKED_FIELDS, RELATED, SALES_INVOICE_FIELDS, SOURCES } from "./sample.js";

const row = (fl, extra = {}) => ({
	key: fl.fieldname,
	label: fl.label,
	icon: fl.icon,
	field: fl,
	...extra,
});

/** A field, then (for a filter) how it is matched: `then` makes the next level of a field. */
export function field_level({
	title,
	placeholder,
	then = null,
	accept = () => true,
	related = false,
}) {
	const fields = SALES_INVOICE_FIELDS.filter(accept);
	const linked = (fl) => {
		const sub = LINKED_FIELDS[fl.options];
		if (!sub) return null;
		return () => ({
			title: __("Fields of {0}", [fl.label]),
			placeholder: __("Search the fields of {0}", [fl.label]),
			groups: [
				{
					label: "",
					items: sub.filter(accept).map((s) => {
						// once picked, the field keeps its path: "Customer › Territory"
						const pf = { ...s, label: `${fl.label} › ${s.label}` };
						return row(s, {
							field: pf,
							next: then && then(pf) ? () => then(pf) : undefined,
						});
					}),
				},
			],
		});
	};
	const as_row = (fl) => {
		// a Link's row picks the Link itself; its chevron (or →) opens its record's fields
		return row(fl, { next: then && then(fl) ? () => then(fl) : undefined, into: linked(fl) });
	};
	const groups = [
		{ label: __("Often used"), items: fields.filter((x) => x.common).map(as_row) },
		{ label: __("All fields"), items: fields.filter((x) => !x.common).map(as_row) },
	];
	if (related)
		groups.push({
			label: __("Related records"),
			items: RELATED.map((r) => ({
				key: "rel:" + r.label,
				label: r.label,
				icon: r.icon,
				hint: r.kind === "child" ? __("table") : "",
			})),
		});
	const search_only = Object.entries(LINKED_FIELDS).flatMap(([dt, subs]) =>
		subs.filter(accept).map((s) => {
			const pf = { ...s, label: `${dt} › ${s.label}` };
			return row(pf, { next: then && then(pf) ? () => then(pf) : undefined });
		})
	);
	return {
		title,
		placeholder,
		groups,
		search_only,
		search_only_label: __("Fields of linked records"),
	};
}

export function condition_level(fl) {
	return { title: fl.label, editor: "condition", field: fl };
}

export function filter_root() {
	return field_level({
		title: __("Filter by"),
		placeholder: __("Filter by…"),
		then: condition_level,
	});
}

export function group_root() {
	return field_level({
		title: __("Group by"),
		placeholder: __("Group by…"),
		accept: (x) => !["Currency", "Float", "Int"].includes(x.fieldtype),
		related: true,
		then: (fl) => (["Date", "Datetime"].includes(fl.fieldtype) ? grain_level(fl) : null),
	});
}

export const GRAINS = ["Day", "Week", "Month", "Quarter", "Year", "Fiscal Year"];
export function grain_level(fl) {
	return {
		title: __("{0} by", [fl.label]),
		placeholder: __("Group {0} by…", [fl.label]),
		groups: [
			{
				label: "",
				items: GRAINS.map((g) => ({ key: g, label: __(g), icon: "lucide-calendar" })),
			},
		],
	};
}

const AGGREGATES = [
	{ key: "count", label: __("Count"), icon: "lucide-hash" },
	{ key: "sum", label: __("Sum of…"), icon: "lucide-sigma" },
	{ key: "avg", label: __("Average of…"), icon: "lucide-divide" },
	{ key: "min", label: __("Minimum of…"), icon: "lucide-arrow-down-to-line" },
	{ key: "max", label: __("Maximum of…"), icon: "lucide-arrow-up-to-line" },
	{ key: "distinct", label: __("Unique count of…"), icon: "lucide-fingerprint" },
];

export function value_root() {
	const num = (x) => ["Currency", "Float", "Int"].includes(x.fieldtype);
	const of = (agg) => () => {
		const lvl = field_level({
			title: agg.label.replace("…", ""),
			placeholder: __("Search number fields"),
			accept: agg.key === "distinct" ? () => true : num,
		});
		// "Grand Total" names two fields: say which currency each is in
		for (const g of lvl.groups)
			for (const it of g.items)
				if (it.field?.currency)
					it.hint =
						it.field.currency === "company"
							? __("company currency")
							: __("invoice currency");
		return lvl;
	};
	return {
		title: __("Values"),
		placeholder: __("Count, sum, average, or a saved metric…"),
		groups: [
			{
				label: __("Of Sales Invoice"),
				items: AGGREGATES.map((a) => ({
					...a,
					next: a.key === "count" ? undefined : of(a),
				})),
			},
			{
				label: __("Saved metrics"),
				items: SOURCES.metrics.map((m) => ({
					key: "metric:" + m.label,
					label: m.label,
					icon: m.certified ? "lucide-badge-check" : "lucide-gauge",
					hint: m.hint,
				})),
			},
		],
	};
}

export function source_root() {
	const dt = (name) => ({ key: name, label: name, icon: "lucide-file-text" });
	return {
		title: __("Source"),
		placeholder: __("Search a DocType or a metric"),
		groups: [
			{ label: __("Often explored"), items: SOURCES.often.map(dt) },
			{
				label: __("Saved metrics"),
				items: SOURCES.metrics.map((m) => ({
					key: "metric:" + m.label,
					label: m.label,
					icon: m.certified ? "lucide-badge-check" : "lucide-gauge",
					hint: m.hint,
				})),
			},
			...Object.entries(SOURCES.modules).map(([mod, list]) => ({
				label: mod,
				items: list.filter((n) => !SOURCES.often.includes(n)).map(dt),
			})),
		],
	};
}
