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

const formats = new Map();
function nf(locale, options) {
	const key = locale + JSON.stringify(options);
	if (!formats.has(key)) formats.set(key, new Intl.NumberFormat(locale, options));
	return formats.get(key);
}

// null when the cell holds nothing: the table says "empty" in grey
/** A filter's number and day as the panel's items and every subtitle say them, in the site's
 * formats: a whole number without ".00" (I2: "more than 3,00,000"), a day as the site writes
 * dates. One pair for every place a filter is said (critic 4 F-20, F-22). */
export function value_formats(host = {}) {
	return {
		fmt: (n) =>
			cell_text(
				n,
				{ type: Number.isInteger(Number(n)) ? "count" : "number" },
				{},
				host.locale,
				host.number_formats
			),
		day: (d) => (host.format ? host.format(d, { fieldtype: "Date" }) : d),
	};
}

export function cell_text(value, column, row = {}, locale = "en-US", formats = null) {
	if (value === null || value === undefined || value === "") return null;
	const currency =
		column.type === "currency" ? column.currency || row[column.currency_key] : null;
	// the value's own decimals (a metric's Decimals, a field's precision): every cell of it is
	// written with them, as its figure is ("50.0%" under Decimals 1, critic 6 #22)
	const digits = Number.isInteger(column.precision) ? column.precision : null;
	const fixed =
		digits === null ? {} : { minimumFractionDigits: digits, maximumFractionDigits: digits };
	const site = formats && (formats.currencies?.[currency] || formats.number_format);
	if (site && column.type === "count")
		return formatNumber(value, { numberFormat: site, precision: 0 });
	if (site && column.type === "number")
		return formatNumber(value, {
			numberFormat: site,
			...(digits === null ? {} : { precision: digits }),
		});
	if (site && column.type === "currency")
		return formatCurrency(value, { numberFormat: site, currency, precision: digits ?? 2 });
	if (column.type === "count") return nf(locale, { maximumFractionDigits: 0 }).format(value);
	if (column.type === "number")
		return nf(locale, digits === null ? { maximumFractionDigits: 2 } : fixed).format(value);
	if (column.type === "percent")
		return nf(locale, {
			style: "percent",
			...(digits === null ? { maximumFractionDigits: 1 } : fixed),
		}).format(value / 100);
	if (column.type === "currency") {
		if (!currency)
			return nf(locale, {
				minimumFractionDigits: 2,
				maximumFractionDigits: 2,
				...fixed,
			}).format(value);
		return nf(locale, {
			style: "currency",
			currency,
			currencyDisplay: "narrowSymbol",
			...fixed,
		}).format(value);
	}
	return String(value);
}
