// The periods a date filter offers (grammar P6), as the spec's time ranges, and what an item says
// for a range. One list for the period and for a date filter, its groups in the order saved
// charts use them (by the year most, then the quarter, the month, the week), so "This year" shows
// without a scroll. The fiscal year only where an app says what it is; the hours only on a field
// that holds a time. Kept apart from the components so it is tested.

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

// [key, range]: the key is the words the list shows, the range what the spec holds
const DAYS = [
	["Today", { calendar: "current", unit: "day" }],
	["Yesterday", { calendar: "previous", unit: "day" }],
	["Last 24 hours", { last: 24, unit: "hour" }, "hours"],
	["Last 7 days", { last: 7, unit: "day" }],
	["Last 30 days", { last: 30, unit: "day" }],
	["Last 90 days", { last: 90, unit: "day" }],
];
const WEEKS = [
	["This week", { calendar: "current", unit: "week" }],
	["Last week", { calendar: "previous", unit: "week" }],
];
const MONTHS = [
	["This month", { calendar: "current", unit: "month" }],
	["Last month", { calendar: "previous", unit: "month" }],
	["Last 3 months", { last: 3, unit: "month" }],
	["Last 6 months", { last: 6, unit: "month" }],
	["Last 6 months to date", { last: 6, unit: "month", periods: "to_date" }],
	["Last 12 months", { last: 12, unit: "month" }],
	// the running month left out (R513)
	["Last 12 full months", { last: 12, unit: "month", periods: "complete" }],
];
const QUARTERS = [
	["This quarter", { calendar: "current", unit: "quarter" }],
	["Last quarter", { calendar: "previous", unit: "quarter" }],
];
const YEARS = [
	["This year", { calendar: "current", unit: "year" }],
	["Last year", { calendar: "previous", unit: "year" }],
	["This fiscal year", { calendar: "current", unit: "fiscal_year" }, "fiscal"],
	["Last fiscal year", { calendar: "previous", unit: "fiscal_year" }, "fiscal"],
];
const ALL = [...DAYS, ...WEEKS, ...MONTHS, ...QUARTERS, ...YEARS];
export const ANY_TIME = "Any time";
// the rows that go on to a step of their own: a number and a unit, one day, or two days
export const LAST = "Last…";
export const BEFORE = "Before…";
export const AFTER = "After…";
export const BETWEEN = "Between…";
// a date filter's, not a period's: a day at least so long before today, `{ ago, unit }` (the spec's
// `[field, "<=", { ago, unit }]`), so "only records at least 30 days old" holds on any day
export const AGO = "At least … ago";
export const AGO_UNITS = ["day", "week", "month", "year"];
// a date filter's, not a period's: whether the field holds a date at all
export const IS_SET = "Is set";
export const NOT_SET = "Is not set";
export const OWN = [LAST, BEFORE, AFTER, BETWEEN];

// the units of "Last…", as the rolling presets have them; the hours only on a time
export const UNITS = ["day", "week", "month", "quarter", "year"];

/** The list of periods as the condition step's groups: `fiscal` where the site has a fiscal
 * year, `hours` on a Datetime, `set` ("At least … ago", "Is set", "Is not set") on a date filter,
 * `ago` ("At least … ago") on the step's own date, where it is a filter beside the period. */
export function period_groups(
	{ fiscal = false, hours = false, set = false, ago = false } = {},
	__ = ID
) {
	const keep = ([, , needs]) => !needs || (needs === "fiscal" ? fiscal : hours);
	const items = (list) => list.filter(keep).map(([key]) => ({ key, label: __(key) }));
	const own = OWN.map((key) => ({ key, label: __(key) }));
	if (set) own.push(...[AGO, IS_SET, NOT_SET].map((key) => ({ key, label: __(key) })));
	else if (ago) own.push({ key: AGO, label: __(AGO) });
	return [
		{ label: "", items: [{ key: ANY_TIME, label: __(ANY_TIME) }] },
		{ label: __("Years"), items: items(YEARS) },
		{ label: __("Quarters"), items: items(QUARTERS) },
		{ label: __("Months"), items: items(MONTHS) },
		// each grain under its own heading, and the rows that take dates under theirs (critic 4 F-17)
		{ label: __("Weeks"), items: items(WEEKS) },
		{ label: __("Days"), items: items(DAYS) },
		{ label: __("Custom"), items: own },
	];
}

// a span in months, so "the last 1 year" a chart saved from Desk holds is "Last 12 months"
function months(range) {
	const per = { month: 1, quarter: 3, year: 12 }[range.unit];
	return per ? { last: range.last * per, unit: "month", periods: range.periods } : range;
}
const same = (a, b) =>
	["calendar", "last", "unit", "periods"].every((k) => (a[k] ?? null) === (b[k] ?? null));

/** The day `n` days after an ISO day ("2026-06-01", -1 → "2026-05-31"); as given if not one. */
export function next_day(iso, n) {
	const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ""));
	if (!m) return iso;
	return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3] + n)).toISOString().slice(0, 10);
}

/** The list's key for a range: a preset's words, `{ between: [from, to] }`, `{ after: from }`,
 * `{ before: to }`, `{ last, unit, to_date }` for a span of one's own (`complete: true` without
 * the running period), or null for a range the list does not hold (a rolling fiscal year). */
export function period_key(range) {
	if (!range) return ANY_TIME;
	if (range.ago) return { ago: range.ago, unit: range.unit };
	if (range.from && range.to) return { between: [range.from, range.to] };
	if (range.from) return { after: next_day(range.from, -1) };
	if (range.to) return { before: next_day(range.to, 1) };
	const r = range.last ? months(range) : range;
	const hit = ALL.find(([, preset]) => same(preset.last ? months(preset) : preset, r));
	if (hit) return hit[0];
	if (range.last && (UNITS.includes(range.unit) || range.unit === "hour")) {
		const own = { last: range.last, unit: range.unit, to_date: range.periods === "to_date" };
		return range.periods === "complete" ? { ...own, complete: true } : own;
	}
	return null;
}

/** The range a pick of the list means: null for Any time. */
export function range_of_period(value) {
	if (!value || value === ANY_TIME) return null;
	if (value.between) return { from: value.between[0], to: value.between[1] };
	// before and after a day leave the day out, as Desk's filters do (critic 5 C-14)
	if (value.after) return { from: next_day(value.after, 1) };
	if (value.before) return { to: next_day(value.before, -1) };
	// not a range: a filter's day before today, said by `period_words` as it is
	if (value.ago) return { ago: value.ago, unit: value.unit };
	if (value.last) {
		const r = { last: value.last, unit: value.unit };
		// to date has no meaning for a day or an hour: the period is the day
		if (value.complete) r.periods = "complete";
		else if (value.to_date && !["day", "hour"].includes(value.unit)) r.periods = "to_date";
		return r;
	}
	const hit = ALL.find(([key]) => key === value);
	return hit ? { ...hit[1] } : null;
}

/** A span typed in the search, "last 8 weeks", "last 45 d": the step's value, or null. A unit is
 * read from its first letters; hours only where the field holds a time. */
export function typed_period(query, { hours = false } = {}) {
	const m = /^last\s+(\d{1,4})\s*([a-z]+)$/i.exec(String(query || "").trim());
	if (!m || +m[1] < 1 || +m[1] > 1000) return null;
	const units = hours ? ["hour", ...UNITS] : UNITS;
	const unit = units.find((u) => u.startsWith(m[2].toLowerCase().replace(/s$/, "") || "-"));
	return unit ? { last: +m[1], unit, to_date: false } : null;
}

/** The list's row a value is on: its preset's words, or the own row of its kind ("Between…" for
 * `{ between }`); Any time for none. */
export function period_row(value) {
	const step = own_step(value);
	if (step)
		return { between: BETWEEN, before: BEFORE, after: AFTER, last: LAST, ago: AGO }[step];
	return value || ANY_TIME;
}

/** The groups with the own row that holds `value` saying it as its hint ("Between…  Oct 2026"):
 * the list opens on it, not on its step. `words(value)` says the value as the item does. */
export function mark_own(groups, value, words) {
	if (!own_step(value)) return groups;
	const key = period_row(value);
	return groups.map((g) => ({
		...g,
		items: g.items.map((i) => (i.key === key ? { ...i, hint: words(value) } : i)),
	}));
}

/** The step a key opens on: "between", "before", "after", "last", or null for a pick of the
 * list. */
export function own_step(value) {
	if (value === BETWEEN || value?.between) return "between";
	if (value === BEFORE || value?.before) return "before";
	if (value === AFTER || value?.after) return "after";
	if (value === LAST || value?.last) return "last";
	if (value === AGO || value?.ago) return "ago";
	return null;
}

/** Two days that cover whole months, as months: "Jan 2025 – Oct 2026", "Jan – Mar 2026", "Oct
 * 2026"; null when
 * they do not start on a month's first day and end on a month's last. */
export function month_span(from, to, locale) {
	const at = (v) => /^(\d{4})-(\d{2})-(\d{2})$/.exec(v || "");
	const a = at(from);
	const b = at(to);
	if (!a || !b || a[3] !== "01") return null;
	const end = new Date(Date.UTC(+b[1], +b[2], 0)).getUTCDate();
	if (+b[3] !== end) return null;
	const month = (y, m) =>
		new Intl.DateTimeFormat(locale, {
			month: "short",
			year: "numeric",
			timeZone: "UTC",
		}).format(new Date(Date.UTC(+y, +m - 1, 1)));
	const last = month(b[1], b[2]);
	if (a[1] === b[1] && a[2] === b[2]) return last;
	// in one year the year is said once: "Jan – Mar 2026"
	const first =
		a[1] === b[1]
			? new Intl.DateTimeFormat(locale, { month: "short", timeZone: "UTC" }).format(
					new Date(Date.UTC(+a[1], +a[2] - 1, 1))
			  )
			: month(a[1], a[2]);
	return `${first} – ${last}`;
}

/** What the item says for a range: the preset's words, the two days (whole months as months), or
 * "Last 5 weeks". */
export function period_words(range, { day = (d) => d, __ = ID, locale } = {}) {
	const key = period_key(range);
	if (typeof key === "string") return __(key);
	if (key?.between)
		return (
			month_span(...key.between, locale) ||
			__("{0} to {1}", [day(key.between[0]), day(key.between[1])])
		);
	if (range.ago) return ago_words(range, __);
	// in the picker's words: the day after which, or before which, the range runs
	if (range.from) return __("After {0}", [day(next_day(range.from, -1))]);
	if (range.to) return __("Before {0}", [day(next_day(range.to, 1))]);
	if (range.last) {
		// whole sentences, so each is translated as one. One of a unit keeps its number: "Last
		// week" is the calendar's week before this one, a list's row of its own (N4)
		const WORDS = {
			hour: ["Last 1 hour", "Last {0} hours"],
			day: ["Last 1 day", "Last {0} days"],
			week: ["Last 1 week", "Last {0} weeks"],
			month: ["Last 1 month", "Last {0} months"],
			quarter: ["Last 1 quarter", "Last {0} quarters"],
			year: ["Last 1 year", "Last {0} years"],
			fiscal_year: ["Last 1 fiscal year", "Last {0} fiscal years"],
		}[range.unit] || ["Last {0}", "Last {0}"];
		if (range.periods === "complete") {
			const FULL = {
				hour: ["Last 1 full hour", "Last {0} full hours"],
				day: ["Last 1 full day", "Last {0} full days"],
				week: ["Last 1 full week", "Last {0} full weeks"],
				month: ["Last 1 full month", "Last {0} full months"],
				quarter: ["Last 1 full quarter", "Last {0} full quarters"],
				year: ["Last 1 full year", "Last {0} full years"],
			}[range.unit] || ["Last {0}", "Last {0}"];
			return __(range.last === 1 ? FULL[0] : FULL[1], [range.last]);
		}
		const words = __(range.last === 1 ? WORDS[0] : WORDS[1], [range.last]);
		return range.periods === "to_date" ? __("{0} to date", [words]) : words;
	}
	return __(ANY_TIME);
}

/** A rolling range's words with the first day its result reads when the result is read by periods
 * ("Last 3 months, from 1 Sep 2026"): by month it starts at its first month's start (ticket 221),
 * so the words say the days the numbers count. `covers` is the result's. */
export function from_words(words, range, covers, { __ = ID, day = (d) => d } = {}) {
	if (!range?.last || range.unit === "hour" || !covers?.from) return words;
	// a range read by periods starts at a period's start; "Last 6 months" with no periods starts
	// on a day of the month the words do not say: both say their first day, so two cards of one
	// range that read different days say so (ticket 221); "Last 30 days" says it already
	const by_periods = covers.interval && covers.interval !== "hour";
	if (!by_periods && range.unit === "day") return words;
	return __("{0}, from {1}", [words, day(String(covers.from).slice(0, 10))]);
}

/** "At least 30 days ago": a filter's day before today (`{ ago, unit }`), in whole sentences so each
 * is translated as one; `api.condition_words` says the same. */
export function ago_words({ ago, unit }, __ = ID, op = "<=") {
	const SPAN = {
		day: ["1 day", "{0} days"],
		week: ["1 week", "{0} weeks"],
		month: ["1 month", "{0} months"],
		year: ["1 year", "{0} years"],
	}[unit] || ["{0}", "{0}"];
	const span = __(ago === 1 ? SPAN[0] : SPAN[1], [ago]);
	const SAID = {
		"<": "More than {0} ago",
		">": "Less than {0} ago",
		">=": "At most {0} ago",
	};
	return __(SAID[op] || "At least {0} ago", [span]);
}
