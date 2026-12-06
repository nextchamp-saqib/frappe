// A year before on the period (choice 31 B): the period's list ends with "Compare with", and a
// step that compares holds `year_before`: "beside" (each value with its value a year before and the
// change on it) or "change" (each value with its change on a year before). The spec holds them as
// values of their own (`offset: year`, `compare: year`), so a chart made by the API of the same
// shape opens here too; one of another shape stays read only.
import { key_of } from "./state.js";

const ID = (t, a) => (a ? t.replace(/\{(\d+)\}/g, (_, k) => a[k]) : t);

export const YEAR_BEFORE = ["beside", "change"];

// a saved Metric named on a chart has no key of its own: the spec keys it by its name ("Net Sales"
// is `net_sales`), and what is added after it is keyed after that
const year_key = (key) => `${key_of(key).slice(0, 52)}_year_before`;
const change_key = (key) => `${key_of(key).slice(0, 56)}_vs_year`;

/** The step's values, each followed by what the comparison adds, as the spec holds them. A value
 * shown another way (a change, a running total) and a formula are not compared. */
export function with_year_before(metrics, mode, __ = ID) {
	if (!YEAR_BEFORE.includes(mode)) return metrics;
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
				key: year_key(key),
				label: one ? __("A year before") : __("{0}, a year before", [name]),
				offset: "year",
			});
		out.push({
			...m,
			key: change_key(key),
			label:
				mode === "beside"
					? one
						? __("Change")
						: __("{0}: change", [name])
					: one
					? __("% change on a year before")
					: __("{0}: % change on a year before", [name]),
			show_as: "percent_change",
			compare: "year",
		});
	}
	return out;
}

function is_base(m) {
	return !m.show_as && !m.offset && !m.compare && m.formula === undefined;
}

// what a value reads, but for how it is named and shown
const plain = ({ key, label, offset, compare, show_as, ...rest }) => JSON.stringify(rest);

/** `{metrics, mode}`: a spec's values without what a year before added, and which comparison it
 * is; `{metrics, mode: null}` for a spec with none; null for one that reads a year before in a
 * shape the period cannot say (one value compared and not another, a value of a period before). */
export function year_before_of(metrics = []) {
	const added = metrics.filter((m) => m.offset || m.compare);
	if (!added.length) return { metrics, mode: null };
	const bases = metrics.filter((m) => !added.includes(m));
	const year = added.filter((m) => m.offset === "year" && !m.show_as && !m.compare);
	const change = added.filter(
		(m) => m.compare === "year" && m.show_as === "percent_change" && !m.offset
	);
	if (year.length + change.length !== added.length) return null;
	const mode = year.length ? "beside" : "change";
	const compared = bases.filter(is_base);
	// a value's partner reads the same; of two values that read the same, the one keyed after it
	const partner = (list, b, key) => {
		const same = list.filter((m) => plain(m) === plain(b));
		return same.length > 1 ? same.filter((m) => m.key === key(b.key || b.metric)) : same;
	};
	for (const b of compared) {
		if (partner(change, b, change_key).length !== 1) return null;
		if (mode === "beside" && partner(year, b, year_key).length !== 1) return null;
	}
	if (
		change.length !== compared.length ||
		year.length !== (mode === "beside" ? compared.length : 0)
	)
		return null;
	return { metrics: bases, mode };
}
