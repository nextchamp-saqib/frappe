// A value as the host prints it, as plain text: for the result table, the rows panel and the
// Dataset preview. The host's `format` is Desk's in Desk; without one a value prints as it is.
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { cell_text } from "../builder_shell/result_format.js";
import { value_words } from "../field_words.js";

const FORMATTED = ["Currency", "Float", "Int", "Percent", "Date", "Datetime"];

export function format_value(value, column, host = {}, row = null) {
	if (value === null || value === undefined || value === "") return "";
	const fieldtype = column?.fieldtype;
	// a document's status and a Check in words (critic 7 #9)
	const words = value_words(column, value, __);
	if (words !== null) return words;
	// a metric's column says its format (Percent, Currency) and its currency
	const kind =
		column?.format === "Percent"
			? "Percent"
			: column?.format === "Currency"
			? "Currency"
			: fieldtype;
	if (host.format && FORMATTED.includes(kind)) {
		// Desk prints an Int with no separators ("1474"); a count reads as every other number here
		const count = kind === "Int" && column?.kind === "metric";
		const df = {
			fieldtype: count ? "Float" : kind,
			options: kind === "Currency" && column?.currency ? "currency" : undefined,
			precision: count ? 0 : column?.precision ?? (kind === "Float" ? 2 : undefined),
		};
		// a record's amount is in its own currency field's currency, which the rows name (`currency_field`),
		// or in that of the record a row is grouped by (`currency_by`)
		const by = column?.currency_by;
		const own =
			(column?.currency_field && row?.[column.currency_field]) ||
			(by && by.currencies[row?.[by.field]]);
		const currency = own || column?.currency;
		if (own) df.options = "currency";
		const doc = currency ? { currency } : undefined;
		if (kind === "Percent") return percent_text(host, value, df.precision);
		return String(host.format(value, df, doc));
	}
	return String(value);
}

/** A percent written with its column's decimals, then "%": every cell of a column has the same
 * decimals ("20.00%" beside "18.54%"). Desk's Percent, and its Float for a whole number, drop
 * a value's trailing zeros (ticket 220, L5): the site's number format writes them. */
export function percent_text(host, value, precision = 2) {
	const digits = Number.isInteger(precision) ? precision : 2;
	return `${cell_text(
		value,
		{ type: "number", precision: digits },
		{},
		host.locale,
		host.number_formats
	)}%`;
}

/** format_value bound to this island's host; call it in a component's setup. */
export function use_format() {
	const host = useHost();
	return (value, column, row) => format_value(value, column, host, row);
}
