// New columns (spec part 1) for the mockups: the five typed kinds, what each gives on a row,
// how its item reads, and the levels the step picker draws for Sales Order's fields.
import { translate as __ } from "@framework/ui/utils";

import { ORDER_ROWS, SALES_ORDER_FIELDS, SO } from "./sample_next.js";

export const KINDS = [
	{
		key: "if",
		label: __("A label by conditions"),
		hint: __("if … then"),
		icon: "lucide-split",
		title: __("A label by conditions"),
	},
	{
		key: "days",
		label: __("Days between two dates"),
		hint: __("a number"),
		icon: "lucide-calendar-range",
		title: __("Days between two dates"),
	},
	{
		key: "first",
		label: __("The first value that is set"),
		hint: __("or a default"),
		icon: "lucide-layers",
		title: __("The first value that is set"),
	},
	{
		key: "arith",
		label: __("Arithmetic on each row"),
		hint: "+ − × ÷",
		icon: "lucide-calculator",
		title: __("Arithmetic on each row"),
	},
	{
		key: "text",
		label: __("A word of a text"),
		hint: __("first word, case"),
		icon: "lucide-case-sensitive",
		title: __("A word of a text"),
	},
];
export const KIND = Object.fromEntries(KINDS.map((k) => [k.key, k]));

export const OPS = { "+": "+", "-": "−", "*": "×", "/": "÷" };
const NUMBER = ["Currency", "Float", "Int"];
const DATE = ["Date", "Datetime"];
const TEXT = ["Data", "Link", "Select"];
export const is_number = (fl) => fl && NUMBER.includes(fl.fieldtype);
export const is_date = (fl) => fl && DATE.includes(fl.fieldtype);
export const is_text = (fl) => fl && TEXT.includes(fl.fieldtype);

/** The field a new column gives, so pickers can list it with the source's own fields. */
export function as_field(col) {
	const gives_number =
		col.kind === "days" ||
		col.kind === "arith" ||
		(col.kind === "if" &&
			[...col.branches.map((b) => b.then), col.else].every((v) => v !== "" && !isNaN(v)));
	return {
		fieldname: col.key,
		label: col.label,
		fieldtype: gives_number ? (col.kind === "days" ? "Int" : "Float") : "Data",
		icon: KIND[col.kind].icon,
		column: col,
		choices: gives_number ? undefined : col.kind === "if" ? labels_of(col) : seen_values(col),
		currency: col.kind === "arith" ? arith_currency(col) : undefined,
	};
}
// a column of words lists the values it gives on the sample orders, for a filter's checklist (P6)
const seen_values = (col) =>
	[...new Set(ORDER_ROWS.map((r) => String(compute(col, r))).filter(Boolean))].sort();
export const labels_of = (col) => [...new Set([...col.branches.map((b) => b.then), col.else])];

const label = (path) => (path === "today" ? __("Today") : SO[path]?.label || path);
// the last part of a linked path; "(Company Currency)" stays, as two fields share the rest (N4)
const short = (path) => label(path).split(" › ").pop();
const fmt = (v) => Number(v).toLocaleString("en-IN");

/** What the column's item says it does now (grammar I2), short. */
export function summary(col) {
	if (col.kind === "if") return labels_of(col).join(__(" or "));
	if (col.kind === "days") return __("{0} to {1}", [short(col.from), short(col.to)]);
	if (col.kind === "first")
		return col.else
			? __("{0}, else {1}", [col.paths.map(short).join(", "), col.else])
			: col.paths.map(short).join(", ");
	if (col.kind === "arith")
		return col.terms
			.map((t, k) => (k ? OPS[t.op] + " " : "") + (t.path ? short(t.path) : fmt(t.number)))
			.join(" ");
	if (col.kind === "text")
		return (
			(col.take === "first_word"
				? __("First word of {0}", [short(col.path)])
				: short(col.path)) +
			(col.case === "lower" ? __(", lower") : col.case === "upper" ? __(", upper") : "")
		);
	return "";
}

/** A condition, as an if branch's item reads it: "Parent Territory is India". */
export function when_text(w) {
	if (!w?.path) return "";
	const f = short(w.path);
	const v = w.value;
	if (Array.isArray(v)) return v.length ? __("{0} is {1}", [f, v.join(", ")]) : f;
	if (v?.not) return __("{0} is not {1}", [f, v.values.join(", ")]);
	if (v && typeof v === "object")
		return `${f} ${
			{
				">": "more than",
				"<": "less than",
				">=": "at least",
				"<=": "at most",
				"=": "equals",
				"!=": "is not",
			}[v.op] || v.op
		} ${fmt(v.value)}`;
	return f;
}

function matches(w, row, columns) {
	const v = value_of(w.path, row, columns);
	const c = w.value;
	if (Array.isArray(c)) return c.includes(v);
	if (c?.not) return !c.values.includes(v);
	if (c && typeof c === "object") {
		const n = Number(c.value);
		return { ">": v > n, "<": v < n, ">=": v >= n, "<=": v <= n, "=": v == n, "!=": v != n }[
			c.op
		];
	}
	return true;
}

const TODAY = "2026-11-29";
const days = (a, b) => Math.round((new Date(b) - new Date(a)) / 864e5);

/** A field's or a new column's value on a row (an earlier column may be named). */
export function value_of(path, row, columns = []) {
	if (path === "today") return TODAY;
	const col = columns.find((c) => c.key === path);
	if (!col) return row[path] ?? "";
	return compute(col, row, columns);
}

/** What the column gives on a row; "" is empty, as the engine's NULL. */
export function compute(col, row, columns = []) {
	const v = (p) => value_of(p, row, columns);
	if (col.kind === "if") {
		const hit = col.branches.find((b) => b.when?.path && matches(b.when, row, columns));
		return hit ? hit.then : col.else;
	}
	if (col.kind === "days") {
		const a = v(col.from);
		const b = v(col.to);
		return a && b ? days(a, b) : "";
	}
	if (col.kind === "first") {
		for (const p of col.paths) if (v(p) !== "" && v(p) != null) return v(p);
		return col.else ?? "";
	}
	if (col.kind === "arith") {
		// a term not picked yet gives nothing, as an empty field does
		if (col.terms.some((t) => (t.path !== undefined ? !t.path : t.number === ""))) return "";
		let out = null;
		for (const t of col.terms) {
			const x = t.path ? Number(v(t.path)) : Number(t.number);
			if (out === null) out = x;
			else if (t.op === "+") out += x;
			else if (t.op === "-") out -= x;
			else if (t.op === "*") out *= x;
			else if (t.op === "/") out = x ? out / x : "";
		}
		return out === "" || out === null ? "" : Math.round(out * 100) / 100;
	}
	if (col.kind === "text") {
		let s = String(v(col.path) ?? "");
		if (col.take === "first_word") s = s.split(/\s+/)[0];
		if (col.case === "lower") s = s.toLowerCase();
		if (col.case === "upper") s = s.toUpperCase();
		return s;
	}
	return "";
}

function arith_currency(col) {
	const cur = col.terms.map((t) => t.path && SO[t.path]?.currency).filter(Boolean);
	return cur[0];
}

/** Why the column cannot be made as it stands, in the person's words; "" when it can. */
export function problem(col) {
	if (!col.label?.trim()) return __("Give the column a name.");
	if (col.kind === "if") {
		if (col.branches.some((b) => !b.when?.path)) return __("Each branch needs a condition.");
		if (col.branches.some((b) => !String(b.then).trim()))
			return __("Each branch needs a label.");
		const vals = [...col.branches.map((b) => b.then), col.else].filter((x) => x !== "");
		const nums = vals.filter((x) => !isNaN(x));
		if (nums.length && nums.length < vals.length)
			return __("{0}: the branches give text and a number.", [col.label]);
	}
	if (col.kind === "days" && (!col.from || !col.to)) return __("Pick both dates.");
	if (col.kind === "first" && !col.paths.length) return __("Pick a field.");
	if (col.kind === "text" && !col.path) return __("Pick a field.");
	if (col.kind === "arith") {
		if (col.terms.some((t) => !t.path && (t.number === "" || isNaN(t.number))))
			return __("Each term needs a field or a number.");
		// standard 4: + and − of two currencies is a wrong number, whatever its label
		const plus = col.terms.filter((t, k) => t.path && (k === 0 || ["+", "-"].includes(t.op)));
		const cur = [...new Set(plus.map((t) => SO[t.path]?.currency).filter(Boolean))];
		if (cur.length > 1) {
			const doc = plus.find((t) => SO[t.path]?.currency === "document");
			const co = plus.find((t) => SO[t.path]?.currency === "company");
			return __(
				"{0} adds amounts of two currencies: {1} is in the order's, {2} in the company's.",
				[col.label, SO[doc.path].label, SO[co.path].label]
			);
		}
	}
	return "";
}

let next_key = 1;
export function blank(kind) {
	const key = "column_" + next_key++;
	const base = { key, kind, label: "" };
	if (kind === "if") return { ...base, branches: [{ when: null, then: "" }], else: "" };
	if (kind === "days") return { ...base, from: "transaction_date", to: "" };
	if (kind === "first") return { ...base, paths: [], else: "" };
	if (kind === "arith") return { ...base, terms: [{ path: "" }, { op: "-", path: "" }] };
	if (kind === "text") return { ...base, path: "", take: "first_word", case: "as_is" };
	return base;
}

// the cases' columns: UR18, UR16, UR25, UR17 (tax on each order), a word of the customer
export const CASE_COLUMNS = {
	partner: {
		key: "partner_or_direct",
		kind: "first",
		label: __("Partner or Direct"),
		paths: ["sales_partner"],
		else: __("Direct"),
	},
	days: {
		key: "days_to_delivery",
		kind: "days",
		label: __("Days to delivery"),
		from: "transaction_date",
		to: "delivery_date",
	},
	domestic: {
		key: "domestic_or_export",
		kind: "if",
		label: __("Domestic or Export"),
		branches: [
			{
				when: { path: "customer.territory.parent_territory", value: ["India"] },
				then: __("Domestic"),
			},
		],
		else: __("Export"),
	},
	tax: {
		key: "tax",
		kind: "arith",
		label: __("Tax"),
		terms: [{ path: "base_grand_total" }, { op: "-", path: "base_net_total" }],
	},
};

// ---- levels for the step picker, over Sales Order's fields and the new columns

const row = (fl, extra = {}) => ({
	key: fl.fieldname,
	label: fl.label,
	icon: fl.icon,
	field: fl,
	...extra,
});
// Customer › Territory › Parent Territory, one chevron at a time (R8)
const LINKS = {
	customer: () => ({
		title: __("Fields of Customer"),
		placeholder: __("Search the fields of Customer"),
		groups: [{ label: "", items: [row(SO["customer.territory"], { into: LINKS.territory })] }],
	}),
	territory: () => ({
		title: __("Fields of Territory"),
		placeholder: __("Search the fields of Territory"),
		groups: [{ label: "", items: [row(SO["customer.territory.parent_territory"])] }],
	}),
};
const PARENT = { choices: ["India", "Rest Of The World"] };
SO["customer.territory.parent_territory"].choices = PARENT.choices;
SO["customer.territory"].choices = [
	"North India",
	"South India",
	"East India",
	"West India",
	"United States",
	"Rest Of The World",
];

/**
 * A field of Sales Order or a new column. `then(field)` gives the step a pick goes on to;
 * `accept(field)` keeps the fields that fit; `columns` are listed first, as "New columns".
 */
export function fields_level({
	title,
	placeholder,
	accept = () => true,
	then = null,
	columns = [],
	extra = [],
	make = false,
}) {
	const wrap = (fl, more = {}) => {
		const deeper = (fn) => {
			if (!fn) return undefined;
			return () => {
				const l = fn();
				for (const g of l.groups)
					g.items = g.items
						.filter((it) => accept(it.field) || it.into)
						.map((it) => ({
							...it,
							next:
								then && accept(it.field) && then(it.field)
									? () => then(it.field)
									: undefined,
							into: it.into ? deeper(it.into) : undefined,
						}));
				return l;
			};
		};
		return row(fl, {
			next: then && then(fl) ? () => then(fl) : undefined,
			into: deeper(LINKS[fl.fieldname]),
			...more,
		});
	};
	// a link that does not fit is listed only to go into, and only when something inside fits
	const reaches = (x) =>
		LINKS[x.fieldname] &&
		LINKS[x.fieldname]().groups.some((g) => g.items.some((it) => accept(it.field)));
	const cols = columns.map(as_field).filter(accept);
	const groups = [];
	if (extra.length) groups.push({ label: "", items: extra });
	if (cols.length)
		groups.push({
			label: __("New columns"),
			items: cols.map((c) => wrap(c, { hint: __("new column") })),
		});
	groups.push(
		{
			label: __("Often used"),
			items: SALES_ORDER_FIELDS.filter((x) => x.common && (accept(x) || reaches(x))).map(
				(x) => wrap(x)
			),
		},
		{
			label: __("All fields"),
			items: SALES_ORDER_FIELDS.filter((x) => !x.common && accept(x)).map((x) => wrap(x)),
		}
	);
	if (make)
		groups.push({
			label: __("Make one"),
			items: [
				{
					key: "make",
					label: __("New column…"),
					icon: "lucide-plus",
					next: make,
				},
			],
		});
	const linked = [SO["customer.territory"], SO["customer.territory.parent_territory"]].filter(
		accept
	);
	return {
		title,
		placeholder,
		groups,
		search_only: linked.map((x) => wrap(x)),
		search_only_label: __("Fields of linked records"),
	};
}

/** The + of New columns: what the column holds, then its editor. */
export function kinds_level(editor_of) {
	return {
		title: __("New column"),
		placeholder: __("What will the column hold?"),
		groups: [
			{
				label: "",
				items: KINDS.map((k) => ({
					key: k.key,
					label: k.label,
					icon: k.icon,
					hint: k.hint,
					next: () => editor_of(k.key),
				})),
			},
		],
	};
}
