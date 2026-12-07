// A field as a person reads it when its label is not at hand (a DocType the person may not read,
// or meta not loaded yet): Desk's labels for the standard fields, else the name in words, as
// frappe.model.unscrub writes it. Never the fieldname itself (grammar N4, T4).

const ID = (s, a = []) => String(s).replace(/\{(\d+)\}/g, (_, i) => a[i] ?? "");
const KNOWN = {
	name: "ID",
	docstatus: "Document Status",
	creation: "Created On",
	modified: "Last Updated On",
	owner: "Created By",
	modified_by: "Last Updated By",
};

export function field_words(fieldname, __ = ID) {
	if (!fieldname) return "";
	if (KNOWN[fieldname]) return __(KNOWN[fieldname]);
	return __(
		String(fieldname)
			.replace(/[_.]+/g, " ")
			.trim()
			.replace(/\b\w/g, (c) => c.toUpperCase())
	);
}

// the names ERPNext gives a record's own date, the date it is counted by: a search for one finds
// the field of another ("posting date" finds Sales Order's Date, transaction_date; critic 6 #24)
export const RECORD_DATES = ["posting_date", "transaction_date"];

// a document's status and a Check, in the order they are stored (0, 1, 2): the order a person
// expects them in, so A to Z on them is this order, said in these words (critic 7 #32)
export const DOCSTATUS = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };
const CHECK = { 0: "No", 1: "Yes" };

const name_of = (field) => String(field?.fieldname ?? field?.name ?? field?.key ?? "");
// a linked record's status ("parent.docstatus") is a status too
export const is_docstatus = (field) => name_of(field).split(".").pop() === "docstatus";

/** The words a field's stored values read as, by value, or null when its values are their own
 * words: a document's status (Draft, Submitted, Cancelled) and a Check (No, Yes). A field, an
 * engine column or a list column; a metric is a number, never these words. */
export function stored_words(field) {
	if (!field || field.kind === "metric") return null;
	if (is_docstatus(field)) return DOCSTATUS;
	if (field.fieldtype === "Check") return CHECK;
	return null;
}

/** A value in words where its field says more than the stored value (a status's 1 is
 * "Submitted", a Check's 0 is "No"), else null: the caller writes it as it writes any other.
 * The one function every shape calls: the chart, its tooltip and legend, the Table chart type, the
 * result list, a filter's words (critic 6 #40, critic 7 #9). */
export function value_words(field, value, __ = ID) {
	// a Link to a Dataset row shows its title, where the Dataset has a title column (P01 reads
	// "Northwind"); the key stays the value a filter or a drill holds
	if (field?.titles && value != null && Object.hasOwn(field.titles, String(value)))
		return field.titles[String(value)];
	const words = stored_words(field);
	if (!words || value === null || value === undefined || value === "") return null;
	const n = typeof value === "boolean" ? Number(value) : Number(String(value).trim());
	return Object.hasOwn(words, n) ? __(words[n]) : null;
}

/** A field's own order said in its words ("Draft first", "Cancelled first"), for an Order that
 * would else say "A to Z" of values that do not read in A to Z (critic 7 #32); null otherwise. */
export function order_said(field, dir, __ = ID) {
	const words = stored_words(field);
	if (!words) return null;
	const all = Object.values(words);
	return __("{0} first", [__(dir === "desc" ? all[all.length - 1] : all[0])]);
}
