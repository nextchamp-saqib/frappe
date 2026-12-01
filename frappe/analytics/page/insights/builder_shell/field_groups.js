// The fields a picker lists, in the order a person looks for them (grammar P3, P4): "Often used"
// (the date the step reads, the title, the status, the list view's and the standard filters'
// fields), then every other field in the form's order, then the record's own bookkeeping. Two
// fields that read alike are told apart by a hint ("company currency"). Kept apart from the
// components so it is tested.

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

// a tree's bookkeeping is nobody's field
const BOOKKEEPING = new Set(["lft", "rgt", "old_parent"]);
// the record's own: last, under their own heading
const RECORD = ["name", "owner", "creation", "modified", "modified_by", "docstatus", "idx"];
const NUMERIC = new Set(["Int", "Float", "Currency", "Percent", "Duration"]);
const COMPANY = / \(Company Currency\)$/;

const base = (f) => String(f.fieldname).split(".").pop();

/** A field's label without its currency, and the hint that tells it from its twin: "Grand
 * Total" in "Company Currency" or in the document's own ("Invoice Currency"). Twins are found by
 * label or by the `base_` field name, as ERPNext often labels both "Grand Total". */
export function currency_twins(fields, noun = "Document", __ = ID) {
	const labels = new Set(fields.map((f) => String(f.label)));
	const names = new Set(fields.map((f) => f.fieldname));
	// "items.base_amount" and "items.amount": the same path, the last part with base_ or without
	const twin_name = (name) =>
		name.replace(
			/(^|\.)(base_)?([^.]*)$/,
			(_, dot, b, last) => `${dot}${b ? "" : "base_"}${last}`
		);
	const out = new Map();
	const by_name = new Map(fields.map((f) => [f.fieldname, f]));
	for (const f of fields) {
		const label = String(f.label);
		const amount = f.fieldtype === "Currency";
		const paired = amount && names.has(twin_name(f.fieldname));
		if (COMPANY.test(label) || (paired && /^base_/.test(base(f)))) {
			// a base_ amount takes its twin's name ("Base Change Amount (Company Currency)" is
			// "Change Amount"), so the two read as one amount in two currencies (critic 4 F-24)
			const twin =
				paired && /^base_/.test(base(f)) ? by_name.get(twin_name(f.fieldname)) : null;
			out.set(f.fieldname, {
				label: twin ? String(twin.label) : label.replace(COMPANY, ""),
				hint: __("Company Currency"),
			});
		} else if ((amount && paired) || labels.has(`${label} (Company Currency)`)) {
			// any field with a "(Company Currency)" twin, "In Words" too (critic 5 C-23)
			out.set(f.fieldname, { label, hint: __("{0} Currency", [noun]) });
		}
	}
	return out;
}

/** Each amount in a document's currency and its twin in the company's: Map of the one's
 * fieldname to the other's ("grand_total" → "base_grand_total"), found as currency_twins finds
 * them, by the `base_` name or by the "(Company Currency)" label. */
export function currency_pairs(fields) {
	const by_name = new Map(fields.map((f) => [f.fieldname, f]));
	const by_label = new Map(fields.map((f) => [String(f.label), f]));
	const out = new Map();
	for (const f of fields) {
		const label = String(f.label);
		const name = base(f);
		let other = null;
		if (/^base_/.test(name) && f.fieldtype === "Currency")
			other = by_name.get(String(f.fieldname).replace(/(^|\.)base_([^.]*)$/, "$1$2"));
		if (!other && COMPANY.test(label)) other = by_label.get(label.replace(COMPANY, ""));
		if (other && other !== f && !out.has(other.fieldname))
			out.set(other.fieldname, f.fieldname);
	}
	return out;
}

/** The company-currency amount before its document-currency twin wherever amounts are listed
 * (grammar U1): each twin moved to just before the other when it comes after it. `key` reads an
 * item's fieldname. */
export function company_first(items, pairs, key = (f) => f.fieldname) {
	const out = [...items];
	for (let i = 0; i < out.length; i++) {
		const company = pairs.get(key(out[i]));
		if (!company) continue;
		const j = out.findIndex((x, k) => k > i && key(x) === company);
		if (j < 0) continue;
		out.splice(i, 0, ...out.splice(j, 1));
		i++;
	}
	return out;
}

/** The other names a company-currency twin is found by: its twin's fieldname in words, so a
 * search for "grand total" ranks Grand Total (Company Currency) as it ranks grand_total and keeps
 * it first (critic 6 #17). Map of fieldname to aliases. */
export function twin_aliases(pairs) {
	const words = (name) => String(name).split(".").pop().replaceAll("_", " ");
	return new Map([...pairs].map(([own, company]) => [company, [words(own)]]));
}

/** The noun a document's own currency is named by: "Invoice" of Sales Invoice, in the casing of
 * the field labels' "(Company Currency)". */
export function currency_noun(doctype) {
	const words = String(doctype || "")
		.trim()
		.split(/\s+/);
	return words[words.length - 1] || "Document";
}

/** A field named with its twin's mark once: "Grand Total (Company Currency)" for "Grand Total" or
 * for a label that carries the mark already, as the engine labels base_grand_total (critic 7 #19).
 * No hint: the label as it is. */
export function with_mark(label, hint) {
	return hint ? `${without_mark(label, hint)} (${hint})` : String(label);
}

/** A label without its twin's mark, for where the mark is drawn beside it. */
export function without_mark(label, hint) {
	const l = String(label);
	const mark = ` (${hint})`;
	return hint && l.endsWith(mark) ? l.slice(0, -mark.length) : l;
}

/** The names a record's own date is found by: "date", and the record's name or any word of it
 * before "date": "invoice date", "sales invoice date", "payment date" for Payment Entry's. */
export function record_date_names(doctype) {
	const name = String(doctype || "")
		.trim()
		.toLowerCase();
	if (!name) return ["date"];
	return ["date", `${name} date`, ...name.split(/\s+/).map((w) => `${w} date`)];
}

/** [{ label, items: [{ key, label, hint, field }] }]: the fields of one level, grouped. `meta` is
 * the DocType's (its list view, standard filters, title); `lead` the fieldnames that go first. */
export function field_groups(
	fields,
	{ meta = null, lead = [], self_label = "", all = null, __ = ID } = {}
) {
	const kept = fields.filter((f) => !BOOKKEEPING.has(base(f)));
	const often = new Set(lead);
	if (meta?.title_field) often.add(meta.title_field);
	for (const df of meta?.fields || [])
		if (df.in_list_view || df.in_standard_filter) often.add(df.fieldname);
	if (kept.some((f) => f.fieldname === "status")) often.add("status");
	// an amount used often brings its company-currency twin with it, first (grammar U1)
	const pairs = currency_pairs(all ? all.filter((f) => !BOOKKEEPING.has(base(f))) : kept);
	const aliases = twin_aliases(pairs);
	// the date the step reads is the record's own: found by its name and "date" (critic 7 #11)
	const own_date = fields.find(
		(f) => f.fieldname === lead[0] && ["Date", "Datetime"].includes(f.fieldtype)
	);
	if (own_date)
		aliases.set(own_date.fieldname, [
			...(aliases.get(own_date.fieldname) || []),
			...record_date_names(self_label),
		]);
	for (const [own, company] of pairs)
		if (often.has(own) && kept.some((f) => f.fieldname === company)) often.add(company);
	// twins are read from every field of the level (`all`): one of them may be left out of this
	// list, being on the panel already, and the other still says its currency (critic 5 C-23)
	const twins = currency_twins(
		all ? all.filter((f) => !BOOKKEEPING.has(base(f))) : kept,
		currency_noun(self_label),
		__
	);
	const row = (f) => {
		const twin = twins.get(f.fieldname);
		return {
			key: f.fieldname,
			label: twin?.label || f.label,
			hint: twin?.hint || "",
			// a twin says its currency whether or not the other is in the list: the other may
			// be on the panel already (critic 5 C-23)
			...(twin ? { hint_always: true } : {}),
			...(aliases.has(f.fieldname) ? { aliases: aliases.get(f.fieldname) } : {}),
			field: f,
		};
	};
	const is_record = (f) => RECORD.includes(f.fieldname);
	const first = company_first(
		kept
			.filter((f) => often.has(f.fieldname) && !is_record(f))
			.sort((a, b) => rank(lead, a) - rank(lead, b)),
		pairs
	);
	const rest = company_first(
		kept.filter((f) => !often.has(f.fieldname) && !is_record(f)),
		pairs
	);
	const record = RECORD.map((n) => kept.find((f) => f.fieldname === n)).filter(Boolean);
	return [
		{ label: __("Often used"), items: first.map(row) },
		{ label: self_label, items: rest.map(row) },
		{ label: __("Record"), items: record.map(row) },
	].filter((g) => g.items.length);
}
// the lead fields first, in their order; the rest keep the form's
function rank(lead, f) {
	const k = lead.indexOf(f.fieldname);
	return k < 0 ? lead.length : k;
}

/** Whether a sum of the field means nothing: a rate or a percentage of each record ("Exchange
 * Rate", "Commission Rate", "Discount Percentage"). Its average, least and most still do. */
export function is_rate(f) {
	// "Base Rate (Company Currency)" is a rate too: its currency is said after it
	const label = String(f.label || "").replace(/\s*\(.*\)\s*$/, "");
	return f.fieldtype === "Percent" || /\b(rate|percent|percentage)$/i.test(label);
}

/** The fields a sum or an average reads, the ones a person means first: amounts (the company's
 * currency before the document's), then other numbers, and rates and percentages last, since a
 * sum of an exchange rate means nothing (critic 87 #18). */
export function number_fields(fields) {
	// a twin labelled as its other ("Grand Total" both, as the engine describes base_grand_total)
	// is the company's by its base_ name (critic 6 #17)
	const company = new Set(currency_pairs(fields).values());
	const weight = (f) => {
		const label = String(f.label);
		if (/rate|percent|discount|exchange|conversion/i.test(label) || f.fieldtype === "Percent")
			return 3;
		if (f.fieldtype === "Currency")
			return COMPANY.test(label) || company.has(f.fieldname) ? 0 : 1;
		return 2;
	};
	return fields
		.filter(
			(f) =>
				f.can_aggregate !== false && NUMERIC.has(f.fieldtype) && !BOOKKEEPING.has(base(f))
		)
		.map((f, k) => ({ f, k }))
		.sort((a, b) => weight(a.f) - weight(b.f) || a.k - b.k)
		.map(({ f }) => f);
}
