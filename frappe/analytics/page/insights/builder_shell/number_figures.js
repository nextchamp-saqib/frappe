// A Number's result as the number card reads it: one figure per currency, never one sum of two
// (grammar U1), and one per value where it has several, side by side on one card; the period the
// figures are of when the result is over time; and, for each value of one figure, its change against
// the period before: a percent, or from nothing the change in the value's own unit.
import { format_period, metric_format, time_grain } from "../chart/chart_config.js";
import {
	formatCurrency,
	formatNumber,
} from "../../../../../ui/src/components/FormLayout/formatNumber.ts";
import { cell_text } from "./result_format.js";

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

const number = (v) => {
	if (v === null || v === undefined || v === "") return null;
	const n = Number(v);
	return Number.isFinite(n) ? n : null;
};

/**
 * @param {Array} columns  the result's columns ({name, kind, currency_field, good_direction, ...})
 * @param {Array} rows     the result's rows, each an array in the columns' order
 * @param {Object} [opts]  { partial: the result's partial buckets, covers: the days the result
 *   read (none: all of them), locale, __ }
 * @returns {{ figures: Array<{value, currency, type, label?, group?}>, period: string, delta: Object|null, bucket,
 *   nothing_yet: string, notes: string[], refused?: string }}
 *   `notes`: what the card does not show (a grouping it adds up over); `refused`: why it shows no
 *   figure (a value that does not add up over a grouping), in words.
 *   `nothing_yet` names the period to date that has nothing yet ("Dec 2026"), else "".
 *   `bucket` is the time value the figures are of (null with no time), for the rows behind them.
 *   `delta` is { value, unit: "%" | " pts" | "", tone: "good" | "bad" | "neutral", caption }, and
 *   `figure` ({ currency, type }) where the change is in the value's unit: from nothing. With
 *   several values each figure of a value that has one carries its own `delta` (no caption), and
 *   the top `delta` is only the period they are compared with, `{ value: null, caption }`.
 */
export function number_figures(columns = [], rows = [], opts = {}) {
	const metrics = columns.filter((c) => c.kind === "metric");
	const none = {
		figures: [],
		period: "",
		delta: null,
		bucket: null,
		nothing_yet: "",
		notes: [],
	};
	if (!metrics.length) return none;
	// a grouping that keeps no currencies apart (a status, a customer) is not shown: a count or a
	// sum adds up over it, and says so; any other value does not add up, and is refused in words
	const __ = opts.__ || ID;
	const name = (c) => c.label || c.name;
	const keeps = new Set(metrics.flatMap((m) => [m.currency_field, m.currency_by?.field]));
	const plain = columns.filter(
		(c) => c.kind === "group" && !c.currency_group && !c.currency_apart && !keeps.has(c.name)
	);
	let notes = [];
	if (plain.length) {
		const groups = plain.map(name).join(", ");
		const not = metrics.filter((m) => !adds_up(m));
		if (not.length)
			return {
				...none,
				refused: __(
					"A number cannot add up {0} over every {1}: show it as a table, or take {1} out of Group By",
					[not.map(name).join(", "), groups]
				),
			};
		notes = [__("A number adds up every group: {0} not shown.", [groups])];
	}
	if (metrics.length === 1) return { ...figures_of(columns, rows, metrics[0], opts), notes };
	// several values: each figure says whose it is as `group`, the value's name, said once over its
	// figures by the card; `label` keeps only what tells two figures of one value apart (its
	// currency, its company), so that part is never the one cut (critic 6 #15). One with nothing
	// to show says so, never left out.
	// Each value of one figure has its own change, as a card of one value has, against the one
	// period before that all of them read: said once, as the card's `delta.caption` with no value.
	const each = metrics.map((m) => figures_of(columns, rows, m, { ...opts, among: true }));
	const figures = each.flatMap((out, k) => {
		const group = metrics[k].label || metrics[k].name;
		if (!out.figures.length) return [{ value: null, type: "number", group }];
		if (out.delta && out.figures.length === 1) {
			const { caption, ...delta } = out.delta;
			return [{ ...out.figures[0], group, delta }];
		}
		return out.figures.map((f) => ({ ...f, group }));
	});
	const at = each.find((out) => out.bucket !== null) || each[0];
	const nothing_yet = each.every((out) => out.nothing_yet) ? at.nothing_yet : "";
	const caption = each.find((out) => out.delta?.caption)?.delta.caption;
	return {
		figures: nothing_yet ? [] : figures,
		period: at.period,
		delta: caption && !nothing_yet ? { value: null, caption } : null,
		bucket: at.bucket,
		nothing_yet,
		notes,
	};
}

/** Whether each of `currencies` is written with a sign no other of them has ("₹" and "$", not
 * "$" and "$"). */
function signs_differ(currencies, locale) {
	const signs = currencies.map((code) => {
		try {
			return new Intl.NumberFormat(locale || "en-US", {
				style: "currency",
				currency: code,
				currencyDisplay: "narrowSymbol",
			})
				.formatToParts(0)
				.find((p) => p.type === "currency")?.value;
		} catch {
			return null;
		}
	});
	return signs.every(Boolean) && new Set(signs).size === signs.length;
}

/** The grain a snapshot's column read for the period `last` (`at`, `{period: grain}`), or with no
 * period the one grain it read. */
function snapshot_at(metric, last) {
	if (!metric.at) return null;
	if (typeof metric.at === "string") return metric.at;
	return last === null ? null : metric.at[String(last).slice(0, 10)] ?? null;
}

const adds_up = (metric) => ["count", "sum"].includes(String(metric.aggregate).toLowerCase());

function figures_of(
	columns,
	rows,
	metric,
	{ partial = null, covers = null, compare = null, locale, __ = ID, among = false } = {}
) {
	const at = (name) => columns.findIndex((c) => c.name === name);
	const m = at(metric.name);
	const time = columns.find((c) => c.kind === "time");
	const t = time ? at(time.name) : -1;
	const c = metric.currency_field ? at(metric.currency_field) : -1;
	const by = metric.currency_by;
	const b = by ? at(by.field) : -1;
	const fixed = metric_format(metric) === "Currency" ? metric.currency || null : null;
	const currency_of = (row) =>
		c >= 0 ? row[c] || null : b >= 0 ? by.currencies[row[b]] || null : fixed;
	// a value that says no currency beside amounts kept apart, and does not add up (a formula
	// over them, an average, a unique count), is a figure per row of those groups: never added
	// across them (critic 5 C-1). A count or a sum of a plain number adds up as one figure.
	// A value the engine read without some of those groups (`read_without`: they keep other
	// values' currencies apart, critic 6 #15) is the same on each of their rows: taken once.
	const without = new Set(metric.read_without || []);
	const apart =
		c < 0 && b < 0 && !adds_up(metric)
			? columns
					.map((col, k) => (col.currency_group && !without.has(col.name) ? k : -1))
					.filter((k) => k >= 0)
			: [];
	const format = metric_format(metric);
	// the value's own decimals (a metric's Decimals): every figure of it is written with them
	const precision = Number.isInteger(metric.precision) ? { precision: metric.precision } : {};
	const kind =
		format === "Percent" ? "percent" : metric.fieldtype === "Int" ? "count" : "number";

	const times = t >= 0 ? [...new Set(rows.map((r) => r[t]).filter((v) => v != null))] : [];
	times.sort((a, b) => String(a).localeCompare(String(b)));
	// with no row at all, the period the engine says it read (`partial.last`): the card names the
	// period it reads whether or not it found rows (critic 6 #3)
	const last = times.length
		? times[times.length - 1]
		: t >= 0 && !rows.length
		? partial?.last?.period ?? null
		: null;
	const before = times.length > 1 ? times[times.length - 2] : null;
	const grain = time ? time.interval || time_grain(times) : null;

	// the figures of one period (or of all rows when there is no time): one per row of the group
	// that keeps currencies apart, each in its own currency and labelled by the record (a company)
	// or the currency that keeps it apart; never added on the client, which would be wrong for an average
	// the group columns that keep a figure apart: its point, so its rows are its own (a ₹ figure's
	// rows are the ₹ ones, as a bar's are)
	const parts = [...new Set([c, b, ...apart])].filter(
		(k) => k >= 0 && columns[k].kind === "group"
	);
	function sums(when) {
		const by_key = new Map();
		for (const row of rows) {
			if (t >= 0 && row[t] !== when) continue;
			const v = number(row[m]);
			if (v === null) continue;
			const of_apart = apart.map((k) => row[k] ?? "").join(" · ");
			const key = c >= 0 ? row[c] : b >= 0 ? row[b] : apart.length ? of_apart : null;
			const cur = currency_of(row);
			// kept apart by currency, a figure is labelled by its currency, as one kept apart by
			// company is by its company: each card says which way it takes (U1, critic 4 #14)
			const label =
				b >= 0 ? row[b] ?? null : c >= 0 ? row[c] ?? null : apart.length ? of_apart : null;
			if (by_key.has(key)) {
				if (!without.size) by_key.get(key).value += v;
			} else {
				const point = parts.length
					? Object.fromEntries(parts.map((k) => [columns[k].name, row[k] ?? null]))
					: null;
				by_key.set(key, { value: v, currency: cur, label, point });
			}
		}
		let out = [...by_key.values()].sort(
			(x, y) =>
				String(x.currency ?? "").localeCompare(String(y.currency ?? "")) ||
				String(x.label ?? "").localeCompare(String(y.label ?? ""))
		);
		// kept apart by currency, a currency with nothing beside one with an amount is left out
		// (S10: "₹ 3,78,01,108.00", not "INR ₹ 3,78,01,108.00 / USD $ 0.00")
		if (c >= 0 && out.some((f) => f.value)) out = out.filter((f) => f.value);
		// a figure in its currency's sign needs no code over it, unless two signs are alike
		const coded =
			c >= 0 &&
			!signs_differ(
				out.map((f) => f.currency),
				locale
			);
		// one figure needs no label
		return out.map((f) => ({
			value: f.value,
			currency: f.currency,
			type: f.currency ? "currency" : kind,
			...precision,
			...(out.length > 1 && f.label && (c < 0 || coded) ? { label: f.label } : {}),
			...(out.length > 1 && f.point ? { point: f.point } : {}),
		}));
	}

	// a sum, average, lowest or highest of nothing is the card's one empty state, never "₹ 0.00"
	// beside another card's "No data" (T3); a count of 0 is an answer and shows as 0
	// a count says 0; with no aggregate named (a metric over each row of a group), an Int is one
	const counted =
		["count", "count_distinct"].includes(String(metric.aggregate).toLowerCase()) ||
		(!metric.aggregate && metric.fieldtype === "Int");
	const all = sums(last);
	// a 0 the engine read from records (`read_rows`: a sum of 0 over real rows) is an answer: the
	// figure 0, never no figure or "—" beside another value's (critic 7 #1)
	const figures = !counted && !metric.read_rows && all.every((f) => f.value === 0) ? [] : all;
	let period = "";
	// a period to date with nothing in it yet (the first of a month): the card's one empty state,
	// said as that, with no figure and no change (T3, critic 5 #13); the period's plain name
	let nothing_yet = "";
	if (last !== null) {
		period = format_period(last, grain, { locale, __ });
		const iso = String(last).slice(0, 10);
		if (partial?.last && iso === String(partial.last.period).slice(0, 10)) {
			// rows of nothing yet; no row at all is the empty state's own cause, not "yet"
			if (rows.length && all.every((f) => !f.value)) nothing_yet = period;
			period = __("{0} (to date)", [period]);
		}
	}
	// a level reads its period's last month with rows: the card says which, "at Dec 2026" (223)
	const level_at = metric.over_time === "snapshot" ? snapshot_at(metric, last) : null;
	if (level_at) period = __("at {0}", [format_period(level_at, metric.grain, { locale, __ })]);
	// a count of nothing yet beside other values is its 0 and its change, as the engine read it;
	// alone, it is the card's one empty state
	if (nothing_yet && !(among && counted))
		return { figures: [], period, delta: null, bucket: last, nothing_yet };

	// a change only for one figure: two currencies have no one change (U1)
	let delta = null;
	// with no period, a card read over a range is compared with the span just before it (C2)
	const span = t < 0 && compare?.against === "previous";
	if (figures.length === 1 && (last !== null || span)) {
		const now = figures[0].value;
		let then = null;
		let caption = "";
		const is_partial =
			partial?.last &&
			String(last).slice(0, 10) === String(partial.last.period).slice(0, 10);
		if (span || compare?.against === "year" || compare?.against?.periods) {
			// a card whose change is against a year before or N periods before (`options.Number.compare`): the same days
			// then, never the period before; nothing then is no change
			const was = compare.values?.[metric.name];
			then = was === null || was === undefined ? null : number(was);
			caption = __("vs {0}", [day_range(compare, locale, !span)]);
		} else if (is_partial) {
			const previous = partial.last.previous;
			if (previous) {
				then = number(previous.values?.[metric.name]);
				caption = __("vs {0}", [day_range(previous, locale)]);
			}
		} else if (before !== null) {
			const prior = sums(before);
			// a change only between figures of one currency
			then =
				prior.length === 1 && prior[0].currency === figures[0].currency
					? prior[0].value
					: null;
			caption = __("vs {0}", [format_period(before, grain, { locale, __ })]);
		} else if (counted || String(metric.aggregate).toLowerCase() === "sum") {
			// a period before with no rows, inside the days read, had nothing: a count or a sum of 0
			const prior = period_before(last, grain);
			const read = !covers?.from || String(covers.from).slice(0, 10) <= prior;
			if (prior && read) {
				then = 0;
				caption = __("vs {0}", [format_period(prior, grain, { locale, __ })]);
			}
		}
		const pts = format === "Percent";
		// from nothing a percent says nothing: the change is said in the value's unit
		const from_zero = then === 0 && !pts;
		const value =
			then === null
				? null
				: pts || from_zero
				? now - then
				: ((now - then) / Math.abs(then)) * 100;
		if (value !== null) {
			const good = metric.good_direction;
			const up = value > 0;
			const tone =
				!good || value === 0 ? "neutral" : (good === "higher") === up ? "good" : "bad";
			delta = { value, unit: pts ? " pts" : from_zero ? "" : "%", tone, caption };
			if (from_zero)
				delta.figure = {
					currency: figures[0].currency,
					type: figures[0].type,
					...precision,
				};
		}
	}
	return { figures, period, delta, bucket: last, nothing_yet };
}

/** A figure as every number card writes it (a dashboard's card, a metric's page, home's tiles):
 * in its currency, with the site's grouping when `formats` are given, and with its value's own
 * decimals (`precision`, a metric's Decimals) when it has them. "—" for no value. */
export function figure_text(f, { locale, formats = null } = {}) {
	if (f.value === null || f.value === undefined || Number.isNaN(f.value)) return "—";
	const type = f.currency ? "currency" : f.type || "number";
	const digits = f.precision;
	if (!Number.isInteger(digits) || type === "count")
		return cell_text(
			f.value,
			{ type, currency: f.currency || undefined },
			{},
			locale,
			formats
		);
	const site = formats && (formats.currencies?.[f.currency] || formats.number_format);
	if (site && type === "currency")
		return formatCurrency(f.value, {
			numberFormat: site,
			currency: f.currency,
			precision: digits,
		});
	if (site && type === "number")
		return formatNumber(f.value, { numberFormat: site, precision: digits });
	const fixed = { minimumFractionDigits: digits, maximumFractionDigits: digits };
	if (type === "percent")
		return new Intl.NumberFormat(locale || "en-US", { style: "percent", ...fixed }).format(
			f.value / 100
		);
	return new Intl.NumberFormat(locale || "en-US", {
		...(type === "currency"
			? { style: "currency", currency: f.currency, currencyDisplay: "narrowSymbol" }
			: {}),
		...fixed,
	}).format(f.value);
}

const WEEKDAYS = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"];

/** The period a Number over time reads, from its spec's `time` alone (grammar U10), in the words
 * its figure's period says when it has a result ("Dec 2026 (to date)"): for a card whose result
 * failed or has not come. The last period its range reaches, up to today; with no range, today's.
 * "" when the spec alone cannot tell (no interval, an hour, a fiscal year, a range not begun).
 * `first_day` is the site's first day of the week (System Settings), Sunday when unset. */
export function period_of_spec(
	time,
	{ today = new Date(), first_day = null, locale, __ = ID } = {}
) {
	const grain = time?.interval;
	if (!["day", "week", "month", "quarter", "year"].includes(grain)) return "";
	const day = (d) => new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()));
	// the site's day ("YYYY-MM-DD", dates.js `today`), else a Date's own day
	const now =
		typeof today === "string"
			? new Date(`${today.slice(0, 10)}T00:00:00Z`)
			: day(new Date(Date.UTC(today.getFullYear(), today.getMonth(), today.getDate())));
	const week_start = Math.max(0, WEEKDAYS.indexOf(String(first_day || "sunday").toLowerCase()));
	const start_of = (d, unit) => {
		const x = day(d);
		if (unit === "week") x.setUTCDate(x.getUTCDate() - ((x.getUTCDay() - week_start + 7) % 7));
		else if (unit === "month") x.setUTCDate(1);
		else if (unit === "quarter") x.setUTCMonth(Math.floor(x.getUTCMonth() / 3) * 3, 1);
		else if (unit === "year") x.setUTCMonth(0, 1);
		return x;
	};
	const end_of = (start, unit) => {
		const x = new Date(start);
		if (unit === "day") return x;
		if (unit === "week") x.setUTCDate(x.getUTCDate() + 6);
		else {
			x.setUTCMonth(x.getUTCMonth() + { month: 1, quarter: 3, year: 12 }[unit], 1);
			x.setUTCDate(0);
		}
		return x;
	};
	const r = time.range || null;
	let end = now;
	if (r?.calendar === "previous") {
		if (!["day", "week", "month", "quarter", "year"].includes(r.unit)) return "";
		end = new Date(start_of(now, r.unit));
		end.setUTCDate(end.getUTCDate() - 1);
	} else if (r?.calendar && r.calendar !== "current") return "";
	else if (r?.calendar === "current" && r.unit === "fiscal_year") return "";
	else if (r?.from || r?.to) {
		const from = r.from ? new Date(`${String(r.from).slice(0, 10)}T00:00:00Z`) : null;
		const to = r.to ? new Date(`${String(r.to).slice(0, 10)}T00:00:00Z`) : null;
		if (from && from > now) return "";
		if (to && to < now) end = to;
	}
	const start = start_of(end, grain);
	const period = format_period(start.toISOString().slice(0, 10), grain, { locale, __ });
	return end < end_of(start, grain) ? __("{0} (to date)", [period]) : period;
}

/** The first day of the period before the one that starts on `iso`, as the result writes it. */
function period_before(iso, grain) {
	const d = new Date(`${String(iso).slice(0, 10)}T00:00:00Z`);
	if (Number.isNaN(d.getTime())) return null;
	const months = { month: 1, quarter: 3, year: 12 }[grain];
	if (months) d.setUTCMonth(d.getUTCMonth() - months);
	else if (grain === "week") d.setUTCDate(d.getUTCDate() - 7);
	else if (grain === "day") d.setUTCDate(d.getUTCDate() - 1);
	else return null;
	return d.toISOString().slice(0, 10);
}

function day_range(range, locale, with_year = false) {
	const d = (v) => (v ? new Date(`${String(v).slice(0, 10)}T00:00:00`) : null);
	const from = d(range.from);
	const to = d(range.to);
	// a year before says its year: "1–29 Feb 2024" is not this February; with no first day, its last
	if (with_year && to) {
		const days = from
			? day_range(range, locale)
			: new Intl.DateTimeFormat(locale, { day: "numeric", month: "short" }).format(to);
		return `${days} ${to.getFullYear()}`;
	}
	if (!from || !to) return "";
	const month = new Intl.DateTimeFormat(locale, { month: "short" }).format(to);
	// one day is said once: "1 Nov", never "1–1 Nov" (critic 8 FH4)
	if (from.getTime() === to.getTime()) return `${from.getDate()} ${month}`;
	if (from.getMonth() === to.getMonth() && from.getFullYear() === to.getFullYear())
		return `${from.getDate()}–${to.getDate()} ${month}`;
	const day = (x) =>
		new Intl.DateTimeFormat(locale, { day: "numeric", month: "short" }).format(x);
	return `${day(from)} – ${day(to)}`;
}

/** Whether a result has anything to show: a value that is set and not nought. A count of 0, a sum
 * of no rows and a series of empty periods are all "no rows", said in one empty state (T3, N7),
 * never drawn as "0", "—" or bare axes. A nought the engine read from records (`read_rows`: a sum
 * of 0 over real rows, Received − Paid where each payment nets to 0) is an answer, and shows.
 * A result with no values (a list) has rows or not. */
export function has_values(columns = [], rows = []) {
	const at = columns.map((c, k) => (c.kind === "metric" ? k : -1)).filter((k) => k >= 0);
	if (!at.length) return rows.length > 0;
	return rows.some((row) =>
		at.some((k) => {
			const v = Array.isArray(row) ? row[k] : row[columns[k].name];
			if (v === null || v === undefined || v === "") return false;
			return Number(v) !== 0 || Boolean(columns[k].read_rows);
		})
	);
}
