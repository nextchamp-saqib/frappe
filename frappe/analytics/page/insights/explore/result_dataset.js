// Save as Dataset: what a column of the result is, in the dialog's words. A column keeps its
// meaning in the Dataset: a Link its target, an amount its currency, a Metric's value its Metric.

const fill = (t, a = []) => String(t).replace(/\{(\d+)\}/g, (_, i) => a[i] ?? "");

const TYPES = {
	Data: "Text",
	Int: "Whole number",
	Float: "Number",
	Date: "Date",
	Datetime: "Date and time",
	Check: "Yes or No",
	Select: "One of a list",
};

/** `c` is a column as `describe_result` gives it: {fieldname, label, fieldtype, options, link_to,
 * metric, level_date}; `columns` the others, for the label of the one an amount's currency is in. */
export function column_meaning(c, __ = fill, columns = []) {
	const label_of = (f) => columns.find((x) => x.fieldname === f)?.label || f;
	let said;
	if (c.fieldtype === "Link")
		said =
			c.link_to === "Dataset"
				? __("Link to Dataset {0}", [c.options])
				: __("Link to {0}", [c.options]);
	else if (c.fieldtype === "Currency")
		said = /^[A-Z]{3}$/.test(c.options || "")
			? __("Amount in {0}", [c.options])
			: __("Amount, in each row's {0}", [label_of(c.options)]);
	else said = __(TYPES[c.fieldtype] || "Text");
	if (!c.metric) return said;
	return c.level_date
		? __("{0} · Metric {1}, a level for each {2}", [said, c.metric, label_of(c.level_date)])
		: __("{0} · Metric {1}", [said, c.metric]);
}
