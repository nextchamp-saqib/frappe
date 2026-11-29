// The periods a date filter offers (grammar P6), as the spec's time ranges, and what an item says
// for a range. One list for the period and for a date filter, in the order a person reads them:
// days, months, quarters, years. The fiscal year only where an app says what it is; the hours only
// on a field that holds a time. Kept apart from the components so it is tested.

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

// [key, range]: the key is the words the list shows, the range what the spec holds
const DAYS = [
	["Today", { calendar: "current", unit: "day" }],
	["Yesterday", { calendar: "previous", unit: "day" }],
	["Last 24 hours", { last: 24, unit: "hour" }, "hours"],
	["Last 7 days", { last: 7, unit: "day" }],
	["Last 30 days", { last: 30, unit: "day" }],
	["Last 90 days", { last: 90, unit: "day" }],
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
const ALL = [...DAYS, ...MONTHS, ...QUARTERS, ...YEARS];
export const ANY_TIME = "Any time";
export const BETWEEN = "Between…";

/** The list of periods as the condition step's groups: `fiscal` where the site has a fiscal
 * year, `hours` on a Datetime. */
export function period_groups({ fiscal = false, hours = false } = {}, __ = ID) {
	const keep = ([, , needs]) => !needs || (needs === "fiscal" ? fiscal : hours);
	const items = (list) => list.filter(keep).map(([key]) => ({ key, label: __(key) }));
	return [
		{ label: "", items: [{ key: ANY_TIME, label: __(ANY_TIME) }] },
		{ label: __("Days"), items: items(DAYS) },
		{ label: __("Months"), items: items(MONTHS) },
		{ label: __("Quarters"), items: items(QUARTERS) },
		{ label: __("Years"), items: items(YEARS) },
		{ label: "", items: [{ key: BETWEEN, label: __(BETWEEN) }] },
	];
}

// a span in months, so "the last 1 year" a chart saved from Desk holds is "Last 12 months"
function months(range) {
	const per = { month: 1, quarter: 3, year: 12 }[range.unit];
	return per ? { last: range.last * per, unit: "month", periods: range.periods } : range;
}
const same = (a, b) =>
	["calendar", "last", "unit", "periods"].every((k) => (a[k] ?? null) === (b[k] ?? null));

/** The list's key for a range: a preset's words, `{ between: [from, to] }`, or null for no range
 * and for a range the list does not hold. */
export function period_key(range) {
	if (!range) return ANY_TIME;
	if (range.from && range.to) return { between: [range.from, range.to] };
	const r = range.last ? months(range) : range;
	const hit = ALL.find(([, preset]) => same(preset.last ? months(preset) : preset, r));
	return hit ? hit[0] : null;
}

/** The range a pick of the list means: null for Any time. */
export function range_of_period(value) {
	if (!value || value === ANY_TIME) return null;
	if (value.between) return { from: value.between[0], to: value.between[1] };
	const hit = ALL.find(([key]) => key === value);
	return hit ? { ...hit[1] } : null;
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
	if (range.from) return __("From {0}", [day(range.from)]);
	if (range.to) return __("Up to {0}", [day(range.to)]);
	if (range.last) {
		// whole sentences, so each is translated as one
		const LAST = {
			hour: ["Last hour", "Last {0} hours"],
			day: ["Last day", "Last {0} days"],
			week: ["Last week", "Last {0} weeks"],
			month: ["Last month", "Last {0} months"],
			quarter: ["Last quarter", "Last {0} quarters"],
			year: ["Last year", "Last {0} years"],
			fiscal_year: ["Last fiscal year", "Last {0} fiscal years"],
		}[range.unit] || ["Last {0}", "Last {0}"];
		const words = __(range.last === 1 ? LAST[0] : LAST[1], [range.last]);
		return range.periods === "to_date" ? __("{0} to date", [words]) : words;
	}
	return __(ANY_TIME);
}
