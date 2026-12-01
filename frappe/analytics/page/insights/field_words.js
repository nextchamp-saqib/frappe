// A field as a person reads it when its label is not at hand (a DocType the person may not read,
// or meta not loaded yet): Desk's labels for the standard fields, else the name in words, as
// frappe.model.unscrub writes it. Never the fieldname itself (grammar N4, T4).

const ID = (s) => s;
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
