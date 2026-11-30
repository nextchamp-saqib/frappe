// A number shortened for an axis, a doughnut's centre or a figure with no room: "₹ 36.68 Cr",
// "$10.8M". Lakh and crore are for the amounts written in Indian groups; any other currency is
// shortened in thousands, millions and billions, whatever the site's own groups (critic 5 C-16).
// One function for every place that shortens a number.
const INDIAN = /#,##,###/;

/**
 * @param {number} value
 * @param {Object} opts
 *   currency  the amount's currency, or none for a plain number
 *   host      the island's host: `number_formats`, `currency` (the site's), `format_axis_number`
 *   df        the Desk field the host shortens it as ({fieldtype, options})
 *   locale    without a host, the browser's own short form in this locale
 *   digits    the most decimals of the short form
 */
export function short_amount(value, { currency = null, host = {}, df, locale, digits = 1 } = {}) {
	const formats = host.number_formats;
	const site = formats?.number_format || "";
	// a currency's own groups: its Currency's when the site has them, the site's for its own
	// currency, else thousands and millions
	const own =
		formats?.currencies?.[currency] || (currency && currency === host.currency ? site : "");
	if (currency && site && INDIAN.test(own) !== INDIAN.test(site))
		return intl(value, INDIAN.test(own) ? "en-IN" : "en-US", currency, digits);
	if (host.format_axis_number)
		return String(host.format_axis_number(value, df, currency ? { currency } : undefined));
	return intl(value, locale, currency, digits);
}

function intl(value, locale, currency, digits) {
	try {
		return new Intl.NumberFormat(locale || undefined, {
			notation: "compact",
			maximumFractionDigits: digits,
			...(currency ? { style: "currency", currency, currencyDisplay: "narrowSymbol" } : {}),
		}).format(value);
	} catch {
		return String(value);
	}
}
