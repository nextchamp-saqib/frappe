// A result as a CSV file's lines: Explore's Export and a dashboard card's Download write one file.
// A grouping's value is written as the chart and its table say it (a status "Submitted", a Check
// "No", critic 7 #9), and a grouping that keeps currencies apart by its one name ("Currency of Net
// Sales"); an amount stays a plain number, for a sheet to add up.
import { chart_config } from "./chart/chart_config.js";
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

/** A drawn table's lines (chart_config.js `table`), as it is shown: a table read across is
 * exported read across, its groupings in words, its amounts plain numbers beside the currency
 * that tells its rows apart. */
export function table_lines(table) {
	// the groupings it does not draw (an amount's currency) after the ones it does, before the amounts
	const at = table.columns.findIndex((c) => c.kind === "metric");
	const kept = (table.kept || []).map((k) => ({ ...k, kind: "kept" }));
	const columns =
		at < 0
			? [...table.columns, ...kept]
			: [...table.columns.slice(0, at), ...kept, ...table.columns.slice(at)];
	const text = (c, r) =>
		c.kind === "metric" || c.kind === "kept" ? r[c.name] : c.format(r[c.name], r);
	const lines = [columns.map((c) => cell(c.label || c.name)).join(",")];
	for (const r of table.rows) lines.push(columns.map((c) => cell(text(c, r))).join(","));
	return lines;
}

/** What Export and Download write for a chart: a Table read across as it is drawn, else the
 * result's rows. `env` as chart_config takes it ({ locale, __ }), and `not_filtered`
 * (about_lines.js): a value a filter did not reach says so in its heading, "Net Sales (every
 * status)", as the chart says it beside the figure (ticket 239). */
export function export_lines(chart_type, options, columns = [], rows = [], env = {}) {
	const t = env.__ || ID;
	const missed = new Map((env.not_filtered || []).map((n) => [n.metric, n.filters]));
	if (missed.size)
		columns = columns.map((c) =>
			missed.has(c.name)
				? {
						...c,
						label: t("{0} (every {1})", [
							c.label || c.name,
							missed
								.get(c.name)
								.join(` ${t("and")} `)
								.toLowerCase(),
						]),
				  }
				: c
		);
	if (chart_type === "Table" && options?.across) {
		// every value across: the display's cap is not the file's
		const { table } = chart_config("Table", columns, rows, options, {
			...env,
			all_across: true,
		});
		if (table?.across) return table_lines(table);
	}
	return csv_lines(columns, rows, env.__ || ID);
}
