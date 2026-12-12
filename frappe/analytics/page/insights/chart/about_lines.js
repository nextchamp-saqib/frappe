// A chart's description, as its ⓘ by the title says it (choice 39 A, quiet screens rule 2): its
// period and dates, its filters, its currency and rate, how fresh it is. None of it shows unasked.
// What is wrong now, for this chart, and asks the person to act (`result_faults`) is the one thing
// said unasked: an amber line over the chart, an amber ⓘ on a card.
// Pure, so it is tested with `node --test`.
import { against_notes, convert_note, left_out_note, limited_note } from "./chart_config.js";

const ID = (s, a = []) => s.replace(/\{(\d+)\}/g, (_, k) => a[k]);
const said = (__) => (text, args) => (__ || ID)(text, args);
const first_up = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

/** The values of a chart across two sources that a filter did not reach, each `{metric, label,
 * filters, of}`: a filter on a column of the first Dataset only (Tickets' Status) reads every row of
 * the other's value (the engine's `skipped_filters`, reason `other_source`, ticket 239). Filters in
 * `except` (a dashboard's bar, which its card says itself) are left out. */
export function not_filtered(result, env = {}) {
	const leave = new Set(env.except || []);
	const label_of = (key) => (result?.columns || []).find((c) => c.name === key)?.label || key;
	const by = new Map();
	for (const s of result?.skipped_filters || []) {
		if (s.reason !== "other_source" || !s.metric || leave.has(s.filter?.[0])) continue;
		const entry = by.get(s.metric) || {
			metric: s.metric,
			label: label_of(s.metric),
			filters: [],
			of: s.of || "",
		};
		const name = s.label || s.filter?.[0];
		if (name && !entry.filters.includes(name)) entry.filters.push(name);
		by.set(s.metric, entry);
	}
	return [...by.values()];
}

/** What is wrong now with a result, each `{key, label, text, short}`: an amount not converted for a
 * missing rate, rows left out for their currencies, a value a filter did not reach. Rows left out
 * that leave nothing to show are said once, by the empty result in their place. */
export function result_faults(result, env = {}) {
	const out = [];
	const t = said(env.__);
	for (const n of not_filtered(result, env)) {
		const names = n.filters.join(` ${t("and")} `);
		out.push({
			key: `not_filtered:${n.metric}`,
			label: t("Filter"),
			text: t("{0} is not filtered by {1}: only {2} has it.", [n.label, names, n.of]),
			short: t("{0}: every {1}", [n.label, names.toLowerCase()]),
		});
	}
	const convert = convert_note(result?.convert, env);
	if (convert) {
		const to = [...new Set((result.convert || []).map((c) => c.to).filter(Boolean))];
		out.push({
			key: "convert",
			label: said(env.__)("Rate"),
			text: convert,
			short: to.length === 1 ? said(env.__)("Not all in {0}", [to[0]]) : convert,
		});
	}
	if (result?.empty?.cause !== "left_out") {
		const left = left_out_note(result?.left_out, env);
		if (left) {
			const rows = (result.left_out || []).reduce((n, l) => n + (l.rows || 0), 0);
			out.push({
				key: "left_out",
				label: said(env.__)("Left out"),
				text: left,
				short:
					rows === 1
						? said(env.__)("1 row left out")
						: said(env.__)("{0} rows left out", [
								Number(rows).toLocaleString(env.locale || undefined),
						  ]),
			});
		}
	}
	return out;
}

/** What a result says of itself that is not wrong: what the reader's permissions narrow, and
 * periods too many to fill. Behind the ⓘ. */
// a Number on a running period, compared to date, says the days it was against as a change column does
function number_against(result, env) {
	const last = result?.partial?.last;
	const previous = last?.previous;
	if (!previous || (result.columns || []).some((c) => c.against_days)) return "";
	const interval = (result.columns || []).find((c) => c.interval)?.interval;
	if (!interval) return "";
	const days = { period: last.period, interval, against: "previous", ...previous };
	return against_notes([{ against_days: days }], env)[0] || "";
}

export function result_about(result, env = {}) {
	return [
		// a running period's change against the same days before (R491)
		...against_notes(result?.columns, env),
		number_against(result, env),
		limited_note(result?.limited_by, env),
		result?.empty_periods_not_filled
			? said(env.__)("Too many points to fill: a period with no rows shows no value.")
			: "",
	].filter(Boolean);
}

/** The lines of a chart's description, in the order the ⓘ says them, each `{key, label, words}`
 * with `wrong` on what is wrong now. Empty parts are left out.
 * `period`: its name and dates; `filters`: its own conditions, said; `metrics`: `[name, words]` of
 * the saved Metrics it counts by that hold filters; `currency`: "In USD, at each day's rate";
 * `read`: how fresh; `shows`: the first N it shows; `notes`: what else it says of itself;
 * `faults`: `result_faults`' and the screen's own (a Refresh that failed). */
export function about_lines(
	{
		period = "",
		filters = [],
		metrics = [],
		currency = "",
		read = "",
		shows = "",
		notes = [],
		faults = [],
	} = {},
	__ = ID
) {
	const t = said(__);
	const lines = [
		["period", t("Period"), period],
		["filters", t("Filters"), [...new Set(filters.filter(Boolean))].join(` ${t("and")} `)],
		...metrics
			.filter(([, words]) => words)
			.map(([name, words]) => [`metric:${name}`, t("Metric"), `${name}: ${words}`]),
		["currency", t("Currency"), currency],
		["shows", t("Shows"), shows],
		["read", t("Read"), read],
		...notes.filter(Boolean).map((n, k) => [`note:${k}`, t("Note"), n]),
	]
		.filter(([, , words]) => words)
		.map(([key, label, words]) => ({ key, label, words: first_up(String(words).trim()) }));
	const wrong = faults
		.filter((f) => f?.text)
		.map((f) => ({
			key: `wrong:${f.key}`,
			label: f.label || t("Wrong"),
			words: first_up(f.text),
			wrong: true,
		}));
	return [...wrong, ...lines];
}

/** A currency part said after a period (" · in USD, at each day's rate") as its own line. */
export function currency_line(words) {
	return first_up(
		String(words || "")
			.replace(/^\s*·\s*/, "")
			.trim()
	);
}

/** A period with the days it covers, where its name does not say them: "This year: 01-01-2026 to
 * 31-12-2026". `covers` is the result's `{from, to, end}`: its own last day, else (a rolling range
 * has none) the last it reads; `day` writes a day in the site's format. */
export function period_dates(words, covers, day = String, __ = ID) {
	const text = String(words || "");
	const end = covers?.end || covers?.to;
	// a name that says a day or a year already ("Dec 2026", "from 01-12-2025"); "Last 12 months" does not
	if (!text || /\d{4}|\d[-/.]\d/.test(text) || !covers?.from || !end) return text;
	return said(__)("{0}: {1} to {2}", [text, day(covers.from), day(end)]);
}
