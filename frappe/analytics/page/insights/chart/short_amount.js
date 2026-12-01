// A number shortened for an axis, a doughnut's centre or a figure with no room: "₹ 36.68 Cr",
// "$ 10.84 M". One form for every place that shortens a number (critic 6 #6): Desk's own short
// form (`shorten_number`: at most two decimals, a space, then the unit), its number written as
// the site writes the amount in full, so the sign and its space are the long form's. Lakh and
// crore are for the amounts written in Indian groups; any other currency is shortened in
// thousands, millions and billions, whatever the site's own groups (critic 5 C-16).
const INDIAN = /#,##,###/;

// Desk's number systems (frappe/public/js/frappe/utils/number_systems.js)
const SYSTEMS = {
	indian: [
		[1e7, "Cr"],
		[1e5, "L"],
		[1e3, "K"],
	],
	default: [
		[1e12, "T"],
		[1e9, "B"],
		[1e6, "M"],
		[1e3, "K"],
	],
};

const ID = (s) => s;

/**
 * @param {number} value
 * @param {Object} opts
 *   currency  the amount's currency, or none for a plain number
 *   host      the island's host: `format` (Desk's formatter), `number_formats`, `currency` (the site's)
 *   locale    without a host's formatter, the browser's in this locale
 *   digits    the most decimals of the short form: Desk's two, everywhere
 *   decimals  the decimals to write, whatever the number needs: one precision for the figures
 *             of one card (critic 7 #14, short_decimals)
 *   __        translates a unit ("Cr", "M"), as Desk does
 */
export function short_amount(
	value,
	{ currency = null, host = {}, locale, digits = 2, decimals = null, __ = ID } = {}
) {
	const at = short_plan(value, { currency, host, digits });
	if (!at) return "";
	const { short, unit } = at;
	const places = Number.isInteger(decimals) ? decimals : at.decimals;
	const text = written(short, places, currency, host, locale);
	if (!unit) return text;
	// a sign written after the number ("10.84 kr") stays last: "10.84 M kr"
	const [, number, after] = text.match(/^(.*\d)(\D*)$/) || [null, text, ""];
	return `${number} ${__(unit)}${after}`;
}

/** The decimals the short form of `value` needs ("10.84 M": 2, "534.8 K": 1), and whether it has a
 * unit at all: a number under a thousand is not shortened. */
export function short_decimals(value, { currency = null, host = {}, digits = 2 } = {}) {
	const at = short_plan(value, { currency, host, digits });
	return at ? { decimals: at.decimals, unit: at.unit } : null;
}

function short_plan(value, { currency, host, digits }) {
	const n = Number(value);
	if (value === null || value === "" || !Number.isFinite(n)) return null;
	const formats = host.number_formats;
	const site = formats?.number_format || "";
	// a currency's own groups: its Currency's when the site has them, the site's for its own
	// currency, else thousands and millions; a plain number, the site's
	const groups = currency
		? formats?.currencies?.[currency] || (currency === host.currency ? site : "")
		: site;
	const system = SYSTEMS[INDIAN.test(groups) ? "indian" : "default"];
	const units = [...system, [1, ""]];
	let at = units.findIndex(([d]) => Math.abs(Math.round(n)) >= d);
	if (at < 0) at = units.length - 1;
	// a number that rounds up to the next unit is written in it: 999999 is "1 M", never "1,000 K"
	while (
		at > 0 &&
		Math.abs(Number((n / units[at][0]).toFixed(digits))) * units[at][0] >= units[at - 1][0]
	)
		at--;
	const [divisor, unit] = units[at];
	const short = Number((n / divisor).toFixed(digits));
	const decimals = (String(short).split(".")[1] || "").length;
	return { short, decimals, unit };
}

// the shortened number as the site writes the amount in full: Desk's formatter when there is one
function written(n, decimals, currency, host, locale) {
	if (host.format) {
		const df = currency
			? { fieldtype: "Currency", options: "currency", precision: decimals }
			: { fieldtype: "Float", precision: decimals };
		const text = host.format(n, df, currency ? { currency } : undefined);
		if (text !== undefined && text !== null && text !== "") return String(text).trim();
	}
	const fixed = { minimumFractionDigits: decimals, maximumFractionDigits: decimals };
	try {
		if (!currency) return new Intl.NumberFormat(locale || undefined, fixed).format(n);
		const parts = new Intl.NumberFormat(locale || undefined, {
			style: "currency",
			currency,
			currencyDisplay: "narrowSymbol",
			...fixed,
		}).formatToParts(n);
		// the sign and a space before the number, as Desk writes an amount
		const sign = parts.find((p) => p.type === "currency")?.value || currency;
		const rest = parts
			.filter((p) => p.type !== "currency" && p.type !== "literal")
			.map((p) => p.value)
			.join("");
		return `${sign} ${rest}`;
	} catch {
		return String(n);
	}
}
