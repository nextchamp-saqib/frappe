// What the seventh round's mockups compute (ticket 194), kept apart from Vue so the node tests can
// read it: a balance from a ledger's movements (each month shows everything up to its end), "open
// at month end" as opened so far less closed so far, and a month against the same month a year
// before, said as a person reads it.

/** Each month's level from its movements and what stood before the first month. */
export function running(moves, opening = 0) {
	let at = opening;
	return moves.map((m) => (at += m));
}

/** Open at each month's end: what was open before, plus opened so far, less closed so far. */
export function open_at_end(opened, closed, opening = 0) {
	const so_far_opened = running(opened);
	const so_far_closed = running(closed);
	return so_far_opened.map((o, i) => opening + o - so_far_closed[i]);
}

/**
 * The change of `now` against `before`, as a Number card writes it: a percent to one decimal, its
 * tone from which way is better. No value before (the month before the first row): no change,
 * never 0 or infinity.
 */
export function change(now, before, better = "Higher") {
	if (before === null || before === undefined || before === 0 || now === null) return null;
	const value = Math.round(((now - before) / Math.abs(before)) * 1000) / 10;
	const tone =
		!value || !better ? "neutral" : value > 0 === (better === "Higher") ? "good" : "bad";
	return { value, unit: "%", tone };
}

/** The change written with its sign, as a table cell or a tooltip says it: "+12.5%", "−3%". */
export function change_text(c) {
	if (!c) return "";
	const sign = c.value > 0 ? "+" : c.value < 0 ? "−" : "";
	return `${sign}${Math.abs(c.value).toLocaleString("en-US")}%`;
}

const MONTHS = [
	"Jan",
	"Feb",
	"Mar",
	"Apr",
	"May",
	"Jun",
	"Jul",
	"Aug",
	"Sep",
	"Oct",
	"Nov",
	"Dec",
];

/** The twelve months that end with `last` ({ year, month: 0..11 }), oldest first: "Dec 2025". */
export function months(last = { year: 2026, month: 10 }, n = 12) {
	const out = [];
	for (let i = n - 1; i >= 0; i--) {
		const k = last.year * 12 + last.month - i;
		out.push({ year: Math.floor(k / 12), month: k % 12 });
	}
	return out;
}
export const month_label = (m, { short = false } = {}) =>
	short ? MONTHS[m.month] : `${MONTHS[m.month]} ${m.year}`;
export const year_before = (m) => ({ year: m.year - 1, month: m.month });

/**
 * One row per month: this year's figure, the same month a year before, and the change against
 * it, for a chart's table and its tooltip.
 */
export function year_rows(ms, now, before, better = "Higher") {
	return ms.map((m, i) => ({
		month: month_label(m, { short: true }),
		label: month_label(m),
		before_label: month_label(year_before(m)),
		now: now[i],
		before: before[i] ?? null,
		change: change(now[i], before[i], better),
	}));
}
