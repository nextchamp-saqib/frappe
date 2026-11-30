// How the result table writes a cell: counts and amounts with separators, an amount with its
// own currency's sign, a number at the right under a header at the right, an empty cell said.
// A column is { key, label, type: "text" | "count" | "number" | "currency" | "date",
// currency?: code, or currency_key: the row's field that holds it, blank?: what an empty cell says }.
//
// Given the site's formats ({ number_format, currencies: { code: number_format } }), a cell is
// written as Desk writes it: an amount in its currency's own grouping when the site takes the
// number format from the currency ("$ 88,015,761.94" on an Indian site), else the site's. With
// none, it falls back to the browser's locale.
import {
	formatCurrency,
	formatNumber,
} from "../../../../../ui/src/components/FormLayout/formatNumber.ts";

const NUMERIC = new Set(["count", "number", "currency", "percent"]);

export const is_numeric = (column) => NUMERIC.has(column.type);

// the grid's track per column: text takes the room, numbers a fixed width
export function track(column) {
	if (column.width) return column.width;
	if (column.type === "count") return "7rem";
	if (is_numeric(column)) return "10rem";
	if (column.type === "date") return "8rem";
	return "minmax(8rem, 1fr)";
}

// a number is never cut: a numeric column is as wide as its longest value, at least its usual
// width. Tabular figures take about 0.55rem at the table's size; 2.5rem holds the cell's padding.
// Its head is cut only where the table has no room: the column grows up to the head's width
// (about 0.5rem a letter, and the sort arrow) before a text column takes what is left.
export function fit_numbers(columns, rows, text) {
	return columns.map((c) => {
		if (c.width || !is_numeric(c)) return c;
		const longest = Math.max(0, ...rows.map((r) => String(text(r, c) ?? "").length));
		const need = Math.ceil(longest * 0.55 + 2.5);
		const usual = Number(/^(\d+(?:\.\d+)?)rem$/.exec(track(c))[1]);
		const least = Math.max(need, usual);
		const head = Math.ceil(String(c.label || "").length * 0.5 + 3.5);
		if (head > least) return { ...c, width: `minmax(${least}rem, ${head}rem)` };
		return need > usual ? { ...c, width: `${need}rem` } : c;
	});
}

// a text column whose values are all short (a status, a code) is as wide as the longest of them
// or its head, so the names beside it keep the room it does not need
export function fit_texts(columns, rows, text) {
	return columns.map((c) => {
		if (c.width || c.type !== "text" || !rows.length) return c;
		const longest = Math.max(0, ...rows.map((r) => String(text(r, c) ?? "").length));
		if (longest > 14) return c;
		const head = String(c.label || "").length * 0.5 + 3.5;
		return { ...c, width: `${Math.ceil(Math.max(longest * 0.55 + 2.5, head, 6))}rem` };
	});
}

// the narrowest the table can be before it scrolls sideways instead of crushing its columns
export function min_width(columns) {
	const rem = columns.reduce((sum, c) => {
		const t = track(c);
		const m = /^(?:minmax\()?(\d+(?:\.\d+)?)rem/.exec(t);
		return sum + (m ? Number(m[1]) : 8);
	}, 0);
	return `${rem + 1.5}rem`;
}

const formats = new Map();
function nf(locale, options) {
	const key = locale + JSON.stringify(options);
	if (!formats.has(key)) formats.set(key, new Intl.NumberFormat(locale, options));
	return formats.get(key);
}

// null when the cell holds nothing: the table says "empty" in grey
export function cell_text(value, column, row = {}, locale = "en-US", formats = null) {
	if (value === null || value === undefined || value === "") return null;
	const currency =
		column.type === "currency" ? column.currency || row[column.currency_key] : null;
	const site = formats && (formats.currencies?.[currency] || formats.number_format);
	if (site && column.type === "count")
		return formatNumber(value, { numberFormat: site, precision: 0 });
	if (site && column.type === "number") return formatNumber(value, { numberFormat: site });
	if (site && column.type === "currency")
		return formatCurrency(value, { numberFormat: site, currency, precision: 2 });
	if (column.type === "count") return nf(locale, { maximumFractionDigits: 0 }).format(value);
	if (column.type === "number") return nf(locale, { maximumFractionDigits: 2 }).format(value);
	if (column.type === "percent")
		return nf(locale, { style: "percent", maximumFractionDigits: 1 }).format(value / 100);
	if (column.type === "currency") {
		if (!currency)
			return nf(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(
				value
			);
		return nf(locale, { style: "currency", currency, currencyDisplay: "narrowSymbol" }).format(
			value
		);
	}
	return String(value);
}
