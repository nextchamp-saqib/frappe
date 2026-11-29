// The dashboard's period, on the one list of periods (builder_shell/periods.js): each card's own
// (no pick), Any time, a preset every card reads its rows in on its own date field, or two days.
// What is the dashboard's own is the address key: the preset's words in lower case ("this year",
// as old addresses had "This Year"), "any", or "2026-01-01..2026-03-31". Pure, so it is tested.

import {
	ANY_TIME as ANY_WORDS,
	BETWEEN,
	month_span,
	period_groups,
	period_words,
	range_of_period,
} from "../builder_shell/periods.js";

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

export const ANY_TIME = "any";
export { BETWEEN };

const BETWEEN_KEY = /^(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})$/;
const PRESETS = period_groups({ fiscal: true })
	.flatMap((g) => g.items.map((i) => i.key))
	.filter((k) => k !== ANY_WORDS && k !== BETWEEN);

/** The preset's words of an address key, or null. */
export function preset_of(key) {
	return PRESETS.find((p) => p.toLowerCase() === key) || null;
}

/** The address key a stored or picked period reads as; null for none it knows. */
export function period_key(value) {
	if (value === null || value === undefined || value === "") return null;
	const v = String(value).trim();
	if (BETWEEN_KEY.test(v)) return v;
	const k = v.toLowerCase();
	if (k === ANY_TIME || k === ANY_WORDS.toLowerCase()) return ANY_TIME;
	return preset_of(k) ? k : null;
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

export function between_key(from, to) {
	return `${from}..${to}`;
}

/** The time range of spec v1 a period reads as; `any` stays `any`, no pick is null. */
export function range_of(key) {
	key = period_key(key);
	if (!key || key === ANY_TIME) return key;
	const between = BETWEEN_KEY.exec(key);
	if (between) return { from: between[1], to: between[2] };
	return range_of_period(preset_of(key));
}

/** A period as the bar and a card's subtitle say it: "This year", "1 Jan – 31 Mar 2026". */
export function period_label(key, { __ = ID, locale } = {}) {
	key = period_key(key);
	if (!key) return __("Each card's period");
	if (key === ANY_TIME) return __("Any time");
	const between = BETWEEN_KEY.exec(key);
	if (between) return day_span(between[1], between[2], locale);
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

/** "Show by" as the bar says it: "Show by week", or "Each card's interval" beside "Each card's period". */
export function interval_label(key, __ = ID) {
	key = interval_key(key);
	return key ? __("Show by {0}", [__(key)]) : __("Each card's interval");
}
