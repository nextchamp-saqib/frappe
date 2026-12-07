// A year before on the period (choice 31 B): the period's list ends with "Compare with", and a
// step that compares holds `year_before`: "beside" (each value with its value a year before and the
// change on it) or "change" (each value with its change on a year before). The spec holds them as
// values of their own (`offset: year`, `compare: year`), so a chart made by the API of the same
// shape opens here too; one of another shape stays read only. Against N periods of the chart's grain
// instead of a year (`back`: N, the spec's `{"periods": N}`), the same two, named by the grain.
import { key_of } from "./state.js";

const ID = (t, a) => (a ? t.replace(/\{(\d+)\}/g, (_, k) => a[k]) : t);

export const YEAR_BEFORE = ["beside", "change"];

// a saved Metric named on a chart has no key of its own: the spec keys it by its name ("Net Sales"
// is `net_sales`), and what is added after it is keyed after that
export const year_key = (key, back) =>
	back
		? `${key_of(key).slice(0, 50)}_${back}_before`
		: `${key_of(key).slice(0, 52)}_year_before`;
const change_key = (key, back) =>
	back ? `${key_of(key).slice(0, 54)}_vs_${back}` : `${key_of(key).slice(0, 56)}_vs_year`;

// "3 months before", in whole sentences by grain so each is translated as one
const BACK_WORDS = {
	hour: "{0} hours before",
	day: "{0} days before",
	week: "{0} weeks before",
	month: "{0} months before",
	quarter: "{0} quarters before",
	year: "{0} years before",
};

const ONE_BACK = {
	hour: "1 hour before",
	day: "1 day before",
	week: "1 week before",
	month: "1 month before",
	quarter: "1 quarter before",
	year: "1 year before",
};

/** "3 months before": N periods of `grain` back, or "A year before" with no N. */
export function back_words(back, grain, __ = ID) {
	if (!back) return __("A year before");
	if (back === 1) return __(ONE_BACK[grain] || "1 period before");
	return __(BACK_WORDS[grain] || "{0} periods before", [back]);
}

// a value of the period that far before, as a formula names it: its id, "@before" and how far,
// "r@before:3" or "r@before:year", so a formula keeps its own N when the step's changes or goes
export const BEFORE = "@before";
const BEFORE_TOKEN = /@before(?::(\d+|year))?$/;

/** A formula's token for `id`'s value `back` periods before (a year with none). */
export const before_token = (id, back) => `${id}${BEFORE}:${back || "year"}`;

/** `{id, back}` of a token that names a value some periods before, `back` null for a year and
 * undefined for an older token that says no N (the step's); null for any other token. */
export function token_before(v) {
	const m = String(v || "").match(BEFORE_TOKEN);
	if (!m) return null;
	const id = String(v).slice(0, m.index);
	if (m[1] === undefined) return { id, back: undefined };
	return { id, back: m[1] === "year" ? null : Number(m[1]) };
}

/** What `offset` and `compare` hold for a comparison: `year`, or `{ periods: N }`. */
export const against_of = (back) => (back ? { periods: back } : "year");
const same_against = (v, back) =>
	back ? v?.periods === back && Object.keys(v).length === 1 : v === "year";

/** The step's values, each followed by what the comparison adds, as the spec holds them. A value
 * shown another way (a change, a running total) and a formula are not compared, nor a saved Metric
 * that already reads periods before (`reads_before(name)`: a growth is a change already). */
export function with_year_before(
	metrics,
	mode,
	__ = ID,
	{ back = null, grain = "month", reads_before = () => false } = {}
) {
	if (!YEAR_BEFORE.includes(mode)) return metrics;
	const then = back_words(back, grain, __);
	const against = against_of(back);
	const is_base = (m) => compared(m, reads_before);
	const bases = metrics.filter(is_base);
	const one = bases.length === 1;
	const out = [];
	for (const m of metrics) {
		out.push(m);
		if (!is_base(m)) continue;
		const key = m.key || m.metric;
		const name = m.label || m.metric || key;
		if (mode === "beside")
			out.push({
				...m,
				key: year_key(key, back),
				label: back
					? one
						? then
						: __("{0}, {1}", [name, then])
					: one
					? __("A year before")
					: __("{0}, a year before", [name]),
				offset: against,
			});
		out.push({
			...m,
			key: change_key(key, back),
			label:
				mode === "beside"
					? one
						? __("Change")
						: __("{0}: change", [name])
					: back
					? one
						? __("% change on {0}", [then])
						: __("{0}: % change on {1}", [name, then])
					: one
					? __("% change on a year before")
					: __("{0}: % change on a year before", [name]),
			show_as: "percent_change",
			compare: against,
		});
	}
	return out;
}

function compared(m, reads_before) {
	if (m.show_as || m.offset || m.compare || m.formula !== undefined) return false;
	return !(m.metric && reads_before(m.metric));
}

// what a value reads, but for how it is named and shown
const plain = ({ key, label, offset, compare, show_as, ...rest }) => JSON.stringify(rest);

/** `{metrics, mode}`: a spec's values without what a year before added, and which comparison it
 * is, with `back` when it is against N periods before; `{metrics, mode: null}` for a spec with
 * none; null for one that reads another period in a shape the period cannot say (one value
 * compared and not another, a value of the period before). */
export function year_before_of(metrics = [], reads_before = () => false) {
	const added = metrics.filter((m) => m.offset || m.compare);
	if (!added.length) return { metrics, mode: null };
	const first = added[0].offset || added[0].compare;
	const back = Number.isInteger(first?.periods) ? first.periods : null;
	const bases = metrics.filter((m) => !added.includes(m));
	const year = added.filter((m) => same_against(m.offset, back) && !m.show_as && !m.compare);
	const change = added.filter(
		(m) => same_against(m.compare, back) && m.show_as === "percent_change" && !m.offset
	);
	if (year.length + change.length !== added.length) return null;
	const mode = year.length ? "beside" : "change";
	const compared_ = bases.filter((m) => compared(m, reads_before));
	// a value's partner reads the same; of two values that read the same, the one keyed after it
	const partner = (list, b, key) => {
		const same = list.filter((m) => plain(m) === plain(b));
		return same.length > 1 ? same.filter((m) => m.key === key(b.key || b.metric)) : same;
	};
	for (const b of compared_) {
		if (partner(change, b, (k) => change_key(k, back)).length !== 1) return null;
		if (mode === "beside" && partner(year, b, (k) => year_key(k, back)).length !== 1)
			return null;
	}
	if (
		change.length !== compared_.length ||
		year.length !== (mode === "beside" ? compared_.length : 0)
	)
		return null;
	return back ? { metrics: bases, mode, back } : { metrics: bases, mode };
}
