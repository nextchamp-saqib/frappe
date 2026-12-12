// A result (columns and rows as the engine gives them) as the result list takes it (ResultList):
// each column's type, and each row an object by column key. A period reads as the chart's axis
// reads it ("Nov 2026", "29 Nov, 14:00"), an empty group as its column names it ("Not assigned"),
// a document status and a Check in words. Amounts stay numbers: the list writes them in their
// currency's own format.
import { against_cut, period_label, value_cut } from "../chart/chart_config.js";
import { is_docstatus, value_words } from "../field_words.js";

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);
// the name the engine gives a step's period column (spec.py PERIOD)
const PERIOD = "period";
// the key a row's currency is put under, for an amount read in each company's currency
const currency_key_of = (c) => `${c.name}:currency`;
// the key a period's own date is put under, the part of its label never cut ("Nov 2026" of
// "Nov 2026 (to date)")
const date_key_of = (c) => `${c.name}:date`;
// a saved result's period column says its grain whatever its name (`Dataset Column` grain)
const is_period = (c) =>
	c.kind === "time" || (c.kind !== "metric" && (c.name === PERIOD || Boolean(c.interval)));

function type_of(c) {
	if (is_docstatus(c)) return "text";
	if (c.kind === "time" || c.kind === "group") return "text";
	if (is_period(c)) return "text";
	// the earliest or latest of a date is a day, not a number
	if (["Date", "Datetime"].includes(c.fieldtype)) return "date";
	// a metric says its format ("Number", "Currency", "Percent") beside its fieldtype
	const format = c.format === "Currency" || c.format === "Percent" ? c.format : c.fieldtype;
	if (format === "Currency") return "currency";
	if (format === "Percent") return "percent";
	if (format === "Int") return "count";
	if (["Float", "Duration"].includes(format) || c.kind === "metric") return "number";
	return "text";
}

/** The one name of a grouping by a currency that keeps amounts apart (critic 6 #15), wherever it
 * is said: Group By, Order, Show, the next step's header and a table's head. "Currency of Net
 * Sales" names the values whose currency it is, so two such groupings (a company's currency, a
 * party's) never read alike. Null for any other column: a grouping by the company that says a
 * currency keeps its own name, as its values are companies. A later step's rows carry no `kind`:
 * a value is told by the currency it reads. Named by what the spec keeps apart (`currency_apart`),
 * not by the currencies a reader's rows hold, so every reader reads one name (critic 7 #7). */
export function currency_group_label(c, columns, __ = ID) {
	if (!keeps_currencies_apart(c)) return null;
	const whose = columns
		.filter(
			(m) =>
				!keeps_currencies_apart(m) &&
				m.currency_field &&
				group_key(m.currency_field) === group_key(c.name)
		)
		.map((m) => m.label || m.name);
	return whose.length ? __("Currency of {0}", [whose.join(", ")]) : null;
}

/** Each grouping of `columns` that keeps currencies apart, by its name as a step names it
 * (`company.default_currency`, or `company_default_currency` in a later step's rows), to its
 * one name (`currency_group_label`). */
export function currency_group_labels(columns = [], __ = ID) {
	const out = new Map();
	for (const c of columns) {
		const label = currency_group_label(c, columns, __);
		if (label) out.set(group_key(c.name), label);
	}
	return out;
}
// a grouping the spec keeps currencies apart by, also where a reader's rows hold one currency
export const keeps_currencies_apart = (c) => Boolean(c?.currency_group || c?.currency_apart);
export const group_key = (name) => String(name).replace(/[^A-Za-z0-9]+/g, "_");

/** The list's columns. */
export function list_columns(columns, { __ = ID, partial = null } = {}) {
	return columns.map((c) => {
		const type = type_of(c);
		const out = { key: c.name, label: c.label || c.name, type };
		// a period's date is never cut, only its note (critic 6 #17). An ID is never cut either,
		// but a Link's value is an ID only when it reads as a code ("ACC-SINV-2026-01395"): a
		// Customer named by its full name is a name. The list tells them apart by the values
		// (list_fit.js `whole_kind`), so a Link carries no mark of its own here
		if (is_period(c)) out.keep_key = date_key_of(c);
		if (keeps_currencies_apart(c))
			out.label = currency_group_label(c, columns, __) || out.label;
		if (type === "currency") {
			if (c.currency_field) out.currency_key = c.currency_field;
			else if (c.currency_by) out.currency_key = currency_key_of(c);
			else if (c.currency) out.currency = c.currency;
		}
		// a metric's Decimals: "50.0%" at 1, not "50%" (critic 6 #22, result_format.js)
		if (Number.isInteger(c.precision)) out.precision = c.precision;
		// a value a year before says which period it is: "66 in Nov 2025" (31 B)
		if ((c.offset === "year" || c.offset?.periods) && columns.some(is_period))
			out.suffix_key = `${c.name}\u0000when`;
		// a value whose own age rule ends inside a period says the day, beside it (ticket 220, N4)
		if (partial?.values?.[c.name] && columns.some(is_period))
			out.suffix_key = `${c.name}\u0000when`;
		// a change in the running period says the days it is against: "vs 1–12 Nov" (R491)
		if (c.against_days && columns.some(is_period)) out.suffix_key = `${c.name}\u0000when`;
		// a change on a year before is green or red as the value says which way is better, as a
		// number card's change is; neither when it does not say
		if (c.compare && c.show_as && c.good_direction) out.good_direction = c.good_direction;
		// an added change has nothing to compare with in its first period
		if (c.show_as) out.blank = "—";
		else if (c.kind === "group" || c.kind === "time")
			out.blank = c.empty_label || __("Not Set");
		return out;
	});
}

/** The day that starts the same period a year before: a week's is 52 weeks before, so it starts
 * on the same weekday, as the engine reads it. */
export function year_before(value, grain) {
	const d = new Date(`${String(value).slice(0, 10)}T00:00:00Z`);
	if (Number.isNaN(d.getTime())) return value;
	if (grain === "week") d.setUTCDate(d.getUTCDate() - 364);
	else {
		const day = d.getUTCDate();
		d.setUTCDate(1);
		d.setUTCFullYear(d.getUTCFullYear() - 1);
		const last = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate();
		d.setUTCDate(Math.min(day, last));
	}
	return d.toISOString().slice(0, 10);
}

/** The day that starts the period `n` periods of `grain` before the one `value` starts, as the
 * engine reads `{"periods": n}`; an hour's key as it is. */
export function periods_before(value, grain, n) {
	const d = new Date(`${String(value).slice(0, 10)}T00:00:00Z`);
	if (Number.isNaN(d.getTime()) || grain === "hour") return value;
	if (grain === "day" || grain === "week")
		d.setUTCDate(d.getUTCDate() - n * (grain === "week" ? 7 : 1));
	else d.setUTCMonth(d.getUTCMonth() - n * { month: 1, quarter: 3, year: 12 }[grain]);
	return d.toISOString().slice(0, 10);
}

/** The list's rows: objects by column key, arrays (a grouped result) read in column order.
 * `partial` is the result's partial buckets: the first and last period say the days they hold,
 * as the chart's axis says them ("Nov 2025 (from 29 Nov)", "Nov 2026 (to date)"). */
export function list_rows(columns, rows, { locale, day = String, partial = null, __ = ID } = {}) {
	const grains = {};
	for (const c of columns) {
		// a later step reads the step before's period as its "period" column, a plain date
		const period = is_period(c);
		// a grain is the spec's to say: values cannot tell weeks a filter left a month apart
		// from months, so a period with none reads as the day its bucket starts
		if (period) grains[c.name] = c.interval || "day";
	}
	return rows.map((r) => {
		const out = Array.isArray(r)
			? Object.fromEntries(columns.map((c, k) => [c.name, r[k]]))
			: { ...r };
		// each company's currency, read before its name is written for the list
		for (const c of columns)
			if (c.currency_by)
				out[currency_key_of(c)] = c.currency_by.currencies[out[c.currency_by.field]];
		for (const c of columns) {
			const v = out[c.name];
			if (v === null || v === undefined || v === "") continue;
			// a document's status and a Check in words (field_words.js, critic 7 #9)
			const words = value_words(c, v, __);
			if (words !== null) out[c.name] = words;
			else if (grains[c.name]) {
				out[c.name] = period_label(v, grains[c.name], {
					locale,
					__,
					partial: c.kind === "time" ? partial : null,
				});
				out[date_key_of(c)] = period_label(v, grains[c.name], { locale, __ });
			} else if (["Date", "Datetime"].includes(c.fieldtype)) out[c.name] = day(v, c);
		}
		// the period a year before, beside a value of it
		const time = columns.find((c) => c.kind === "time" && grains[c.name]);
		const at = time && (Array.isArray(r) ? r[columns.indexOf(time)] : r[time.name]);
		if (at) {
			const grain = grains[time.name];
			// a period cut short is compared with the same days a year before, and says so:
			// "Dec 2026 (to date)" beside "in Dec 2025 (to 6 Dec)"
			const back = (d) =>
				d ? year_before(String(d).slice(0, 10), grain === "week" ? "week" : "day") : d;
			const today = new Date();
			const iso = (d) =>
				`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
					d.getDate()
				).padStart(2, "0")}`;
			const year_partial = partial && {
				first: partial.first && {
					period: back(partial.first.period),
					from: back(partial.first.from),
				},
				last: partial.last && {
					period: back(partial.last.period),
					to: back(partial.last.to || iso(today)),
				},
			};
			for (const c of columns)
				if (c.against_days && out[c.name] != null) {
					const against = against_cut(c, at, { locale, __ });
					if (against)
						out[`${c.name}\u0000when`] = against.trim().replace(/^\((.*)\)$/, "$1");
				} else if (partial?.values?.[c.name] && out[c.name] != null) {
					const cut = value_cut(c.name, at, partial, { locale, __ });
					if (cut) out[`${c.name}\u0000when`] = cut.trim();
				} else if (c.offset?.periods && out[c.name] != null && grain !== "hour")
					out[`${c.name}\u0000when`] = __("in {0}", [
						period_label(periods_before(at, grain, c.offset.periods), grain, {
							locale,
							__,
						}),
					]);
				else if (c.offset === "year" && out[c.name] != null)
					out[`${c.name}\u0000when`] = __("in {0}", [
						period_label(year_before(at, grain), grain, {
							locale,
							__,
							partial: year_partial,
						}),
					]);
		}
		return out;
	});
}
