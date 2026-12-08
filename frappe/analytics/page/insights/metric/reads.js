// How each month of a Metric reads (choice 36 A): the Metric page's "Each month" row, its own row
// under Date. The same four readings as before, in one word set: what happened in the month, the
// balance at its end, the latest level a row states for it, and what is open at its end (two
// dates). Pure, so it is tested with `node --test`.

export const READ_FLOW = "read:flow";
export const READ_LEVEL = "read:to_date";
export const READ_SNAPSHOT = "read:snapshot";
export const READ_OPEN = "read:open";

export const READ_ICONS = {
	[READ_FLOW]: "lucide-calendar-range",
	[READ_LEVEL]: "lucide-layers",
	[READ_SNAPSHOT]: "lucide-calendar-check",
	[READ_OPEN]: "lucide-calendar-clock",
};

/** The reading a Metric's fields say. */
export const reading_of = (doc) =>
	doc.end_date_field
		? READ_OPEN
		: doc.over_time === "to_date"
		? READ_LEVEL
		: doc.over_time === "snapshot"
		? READ_SNAPSHOT
		: READ_FLOW;

/** Each reading's name, as the row and its list say it. */
export const read_words = (__) => ({
	[READ_FLOW]: __("Month's total"),
	[READ_LEVEL]: __("Balance at month end"),
	[READ_SNAPSHOT]: __("Latest in month"),
	[READ_OPEN]: __("Open at month end"),
});

/** An everyday example of each, on hover of its row in the list (quiet screens, rule 2). */
export const read_examples = (__) => ({
	[READ_FLOW]: __("Like sales, or tickets opened: each month on its own"),
	[READ_LEVEL]: __("Like stock, or a bank account: each month carries on from the last"),
	[READ_SNAPSHOT]: __("Like monthly revenue: each row already says the month's level"),
	[READ_OPEN]: __("Like tickets open: what has started and not yet ended"),
});

/**
 * Sets `doc`'s fields for a picked reading: `item.key` one of the four, a period (`item.grain`) for
 * the latest level, or two dates (`item.start`, `item.end`) for what is open.
 */
export function set_reading(doc, item) {
	if (item.grain) {
		doc.end_date_field = null;
		doc.over_time = "snapshot";
		doc.grain = item.grain;
		return;
	}
	if (item.key !== READ_SNAPSHOT) doc.grain = null;
	if (item.start) {
		doc.date_field = item.start;
		doc.end_date_field = item.end;
		doc.over_time = "to_date";
	} else if (item.key === READ_FLOW) {
		doc.end_date_field = null;
		doc.over_time = null;
	} else if (item.key === READ_LEVEL) {
		doc.end_date_field = null;
		doc.over_time = "to_date";
	} else if (item.key === READ_SNAPSHOT) {
		doc.end_date_field = null;
		doc.over_time = "snapshot";
		doc.grain = doc.grain || "month";
	}
}

/** Sets `doc`'s date (`""`: no date, so no reading over time). */
export function set_date(doc, fieldname) {
	// as the Date list always did: a date picked clears a level's period, which then reads by month
	doc.grain = null;
	doc.date_field = fieldname || null;
	// no date reads no period: nothing is at a month's end
	if (!doc.date_field) doc.over_time = doc.end_date_field = null;
	// an end date the new start is: what is open needs two dates
	if (doc.end_date_field === doc.date_field) doc.end_date_field = null;
}
