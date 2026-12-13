// The dashboard's period, on the one list of periods (builder_shell/periods.js): each card's own
// (no pick), Any time, a preset every card reads its rows in on its own date field, a span of
// one's own, or one day or two. What is the dashboard's own is the address key: the preset's words
// in lower case ("this year", as old addresses had "This Year"), "any", "last 8 weeks", "last 3
// months to date", "2026-01-01..2026-03-31", "..2026-06-30" (up to) or "2026-08-22.." (from).
// Pure, so it is tested.

import {
	AFTER,
	ANY_TIME as ANY_WORDS,
	BEFORE,
	BETWEEN,
	LAST,
	OWN,
	UNITS,
	from_words,
	month_span,
	period_groups,
	period_key as list_key,
	period_words,
	range_of_period,
} from "../builder_shell/periods.js";

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

export const ANY_TIME = "any";
export { AFTER, BEFORE, BETWEEN, LAST };

// one or both ends: "2026-01-01..2026-03-31", "..2026-06-30", "2026-08-22.."
const DAY = "\\d{4}-\\d{2}-\\d{2}";
const BETWEEN_KEY = new RegExp(`^(${DAY})?\\.\\.(${DAY})?$`);
const LAST_KEY = new RegExp(`^last (\\d{1,4})( full)? (${UNITS.join("|")})s?( to date)?$`);
const PRESETS = period_groups({ fiscal: true })
	.flatMap((g) => g.items.map((i) => i.key))
	.filter((k) => k !== ANY_WORDS && !OWN.includes(k));

/** The preset's words of an address key, or null. */
export function preset_of(key) {
	return PRESETS.find((p) => p.toLowerCase() === key) || null;
}

/** The address key a stored or picked period reads as; null for none it knows. */
export function period_key(value) {
	if (value === null || value === undefined || value === "") return null;
	const v = String(value).trim();
	const ends = BETWEEN_KEY.exec(v);
	if (ends && (ends[1] || ends[2])) return v;
	const k = v.toLowerCase();
	if (k === ANY_TIME || k === ANY_WORDS.toLowerCase()) return ANY_TIME;
	if (preset_of(k)) return k;
	const last = LAST_KEY.exec(k);
	if (last && +last[1] >= 1 && +last[1] <= 1000) return last_key(last_value(last));
	return null;
}

function last_value(m) {
	const value = { last: +m[1], unit: m[3], to_date: Boolean(m[4]) };
	return m[2] ? { ...value, to_date: false, complete: true } : value;
}

/** The address key of a span of one's own: "last 8 weeks", "last 3 months to date", "last 3 full
 * months". */
export function last_key({ last, unit, to_date, complete }) {
	const range = range_of_period({ last, unit, to_date, complete });
	const full = range.periods === "complete" ? " full" : "";
	return `last ${last}${full} ${unit}s${range.periods === "to_date" ? " to date" : ""}`;
}

/** The address key of a step's own value: { between }, { before }, { after }, { last, … }. */
export function own_key(value) {
	if (value?.between) return between_key(value.between[0], value.between[1]);
	if (value?.before) return between_key("", value.before);
	if (value?.after) return between_key(value.after, "");
	if (value?.last) return last_key(value);
	return null;
}

/** The step's value of a key of one's own, to open its step on it; null for a preset. */
export function own_value(key) {
	key = period_key(key);
	const ends = key && BETWEEN_KEY.exec(key);
	if (ends) {
		if (ends[1] && ends[2]) return { between: [ends[1], ends[2]] };
		return ends[1] ? { after: ends[1] } : { before: ends[2] };
	}
	const last = key && !preset_of(key) && LAST_KEY.exec(key);
	return last ? last_value(last) : null;
}

/** The period a dashboard opens on: the address's for one visit (`""` there is each card's own),
 * else the one saved with the dashboard. `param` is null when the address names none. */
export function opening_period(param, saved) {
	return param === null || param === undefined ? period_key(saved) : period_key(param);
}

/** What the address says of the period on screen: nothing when it is the saved one, `""` for each
 * card's own over a saved one, else its key. */
export function address_period(now, saved) {
	now = period_key(now);
	saved = period_key(saved);
	if (now === saved) return null;
	return now || "";
}

/** The address key of a period as the dashboard stores it (`time_range`: a range of the spec,
 * "any", or none). A range the list does not hold, a rolling fiscal year, is none. */
export function key_of_range(range) {
	if (!range) return null;
	if (range === ANY_TIME) return ANY_TIME;
	const v = list_key(range);
	if (v && typeof v === "object") return own_key(v);
	return v ? period_key(v) : null;
}

/** A period as `Dashboard.time_range` stores it: the range it reads as (spec.parse_period), or ""
 * for each card's own. */
export function stored_range(key) {
	const r = range_of(key);
	return r ? JSON.stringify(r) : "";
}

export function between_key(from, to) {
	return `${from}..${to}`;
}

/** The time range of spec v1 a period reads as; `any` stays `any`, no pick is null. */
export function range_of(key) {
	key = period_key(key);
	if (!key || key === ANY_TIME) return key;
	return range_of_period(own_value(key) || preset_of(key));
}

/** A period as the bar and a card's subtitle say it: "This year", "1 Jan – 31 Mar 2026". */
export function period_label(key, { __ = ID, locale } = {}) {
	key = period_key(key);
	if (!key) return __("Each card's period");
	if (key === ANY_TIME) return __("Any time");
	const own = own_value(key);
	if (own?.between) return day_span(own.between[0], own.between[1], locale);
	if (own) return range_label(range_of_period(own), { __, locale });
	return __(preset_of(key));
}

/** A spec's own time range (a card's period when the bar has none) as a reader names it. */
export function range_label(range, { __ = ID, locale } = {}) {
	if (!range || range === ANY_TIME) return __("Any time");
	if (range.from && range.to) return day_span(range.from, range.to, locale);
	return period_words(range, { __, day: (d) => day_span(d, null, locale) });
}

/** The picker's groups: each card's own first, then the one list, fiscal lines where the site has
 * a fiscal year. */
export function picker_groups({ fiscal = false } = {}, __ = ID) {
	return [{ label: "", items: [{ key: null, label: __("Each card's period") }] }].concat(
		period_groups({ fiscal }, __)
	);
}

/** `range_label` with the first day a result read by periods reads (`from_words`). */
export function read_label(range, covers, { __ = ID, locale } = {}) {
	return from_words(range_label(range, { __, locale }), range, covers, {
		__,
		day: (d) => day_span(d, null, locale),
	});
}

function day_span(from, to, locale) {
	const months = from && to ? month_span(from, to, locale) : null;
	if (months) return months;
	const d = (v) => (v ? new Date(`${v}T00:00:00`) : null);
	const a = d(from);
	const b = d(to);
	const full = (x) =>
		new Intl.DateTimeFormat(locale, {
			day: "numeric",
			month: "short",
			year: "numeric",
		}).format(x);
	if (!b) return a ? full(a) : "…";
	if (!a) return full(b);
	if (a.getFullYear() !== b.getFullYear()) return `${full(a)} – ${full(b)}`;
	const short = new Intl.DateTimeFormat(locale, { day: "numeric", month: "short" }).format(a);
	return `${short} – ${full(b)}`;
}

// -- What every number card's change is against (32 B): "year", the same days a year before;
// "previous", the period before; "periods:N", N periods of each card's interval before (2 to 24);
// none, each card's own. The dashboard keeps it in its filters (`{"periods": N}` for N); the
// address's `compare` overrides it for one visit, as `timespan` does the period ("own" over a
// saved one).

const COMPARES = ["year", "previous"];
export const MAX_PERIODS_BACK = 24;
function compare_key(v) {
	// as the server keeps it: N, or { periods: N }
	if (typeof v === "number") v = `periods:${v}`;
	else if (v && typeof v === "object") v = `periods:${v.periods}`;
	if (COMPARES.includes(v)) return v;
	const n = periods_back(v);
	return n ? `periods:${n}` : null;
}

/** N of "periods:N", from 2 to 24; else null. */
export function periods_back(v) {
	const m = /^periods:(\d+)$/.exec(typeof v === "string" ? v : "");
	const n = m ? Number(m[1]) : null;
	return n >= 2 && n <= MAX_PERIODS_BACK ? n : null;
}

/** What the cards compare with when the dashboard opens: the address's, else the saved one. */
export function opening_compare(param, saved) {
	return compare_key(param === null || param === undefined ? saved : param);
}

/** What a card asks for: the dashboard's, or "own" when every card keeps its own. N periods before
 * is asked as the server reads it, `{"periods": N}`. */
export function card_compare(now) {
	const key = compare_key(now);
	const n = periods_back(key);
	return n ? JSON.stringify({ periods: n }) : key || "own";
}

/** What the address says of it: nothing when it is the saved one. */
export function address_compare(now, saved) {
	now = compare_key(now);
	saved = compare_key(saved);
	if (now === saved) return null;
	return now || "own";
}

/** What Save keeps: "year", "previous" or `{ periods: N }`, or nothing for each card's own. */
export function stored_compare(now) {
	const key = compare_key(now);
	const n = periods_back(key);
	return n ? { periods: n } : key;
}

// -- "Show by": the interval every card over time reads in, or each card's own (no pick). The
// dashboard's `time_interval` is what it opens on; the address's `interval` overrides it for one
// visit, as `timespan` does the period.

export const INTERVALS = ["hour", "day", "week", "month", "quarter", "year"];

/** The interval a stored or picked value reads as, in lower case; null for each card's own. */
export function interval_key(value) {
	const v = String(value ?? "")
		.trim()
		.toLowerCase();
	return INTERVALS.includes(v) ? v : null;
}

/** The interval a dashboard opens on: the address's for one visit (`""` there is each card's
 * own), else its saved one. `param` is null when the address names none. */
export function opening_interval(param, saved) {
	return interval_key(param === null || param === undefined ? saved : param);
}

/** What the address says of the interval on screen: nothing when it is the saved one, `""` for
 * each card's own over a saved one, else its key. */
export function address_interval(now, saved) {
	now = interval_key(now);
	saved = interval_key(saved);
	if (now === saved) return null;
	return now || "";
}

/** The interval as the Dashboard's `time_interval` field stores it: "Week", or "" for none. */
export function stored_interval(key) {
	key = interval_key(key);
	return key ? key[0].toUpperCase() + key.slice(1) : "";
}

/** "Show by" as the bar says it, one name at rest and picked (D1): "Show by week", "Show by: each
 * card's own". */
export function interval_label(key, __ = ID) {
	key = interval_key(key);
	return key ? __("Show by {0}", [__(key)]) : __("Show by: each card's own");
}
