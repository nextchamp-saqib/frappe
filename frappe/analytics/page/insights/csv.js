// A result as a CSV file's lines: Explore's Export and a dashboard card's Download write one file.
// A grouping's value is written as the chart and its table say it (a status "Submitted", a Check
// "No", critic 7 #9), and a grouping that keeps currencies apart by its one name ("Currency of Net
// Sales"); an amount stays a plain number, for a sheet to add up.
import { value_words } from "./field_words.js";
import { currency_group_label } from "./explore/result_columns.js";

const ID = (s, a = []) => String(s).replace(/\{(\d+)\}/g, (_, i) => a[i] ?? "");

function cell(v) {
	const s = v === null || v === undefined ? "" : String(v);
	return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/** The engine's columns and rows (arrays, or objects by column name) as CSV lines. */
export function csv_lines(columns = [], rows = [], __ = ID) {
	const head = columns.map((c) =>
		cell(currency_group_label(c, columns, __) || c.label || c.name)
	);
	const lines = [head.join(",")];
	for (const r of rows)
		lines.push(
			columns
				.map((c, k) => {
					const v = Array.isArray(r) ? r[k] : r[c.name];
					return cell(value_words(c, v, __) ?? v);
				})
				.join(",")
		);
	return lines;
}
