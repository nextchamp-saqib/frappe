// What a saved chart reads, for About's "Made from": its DocTypes and the Metrics it counts by;
// and, for a chart Explore cannot show as steps, why.
import { filters_from_spec } from "./state.js";

const DOCTYPE = { kind: "Source", icon: "lucide-table" };
const METRIC = { kind: "Metric", icon: "lucide-hash" };
const DATASET = { kind: "Dataset", icon: "lucide-database" };

// from Explore's steps: each step that reads a DocType, and each saved number
export function made_from_steps(steps, __) {
	const out = new Map();
	for (const s of steps || []) {
		if (s.source?.type === "DocType") add(out, s.source.name, DOCTYPE, __);
		else if (s.source?.type === "Dataset") add(out, s.source.name, DATASET, __);
		for (const n of s.numbers || []) if (n.kind === "saved") add(out, n.name, METRIC, __);
	}
	return [...out.values()];
}

// from a query spec (a chart Explore cannot show as steps), through the steps it builds on
export function made_from_spec(spec, __) {
	const out = new Map();
	const walk = (sp) => {
		if (!sp || typeof sp !== "object") return;
		// a list reads its source's rows
		if (sp.source?.doctype) add(out, sp.source.doctype, DOCTYPE, __);
		else if (sp.source?.dataset) add(out, sp.source.dataset, DATASET, __);
		for (const m of sp.metrics || []) {
			for (const part of [m, ...(m?.parts || [])]) {
				if (part?.metric) add(out, part.metric, METRIC, __);
				else if (part?.doctype) add(out, part.doctype, DOCTYPE, __);
				else if (part?.dataset) add(out, part.dataset, DATASET, __);
			}
		}
		for (const d of Object.values(sp.steps || {})) walk(d);
	};
	walk(spec);
	return [...out.values()];
}

function add(out, label, what, __) {
	const key = `${what.kind}:${label}`;
	if (!out.has(key)) out.set(key, { label, kind: __(what.kind), icon: what.icon });
}

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

/** Why Explore cannot show a saved chart as steps, in the person's words (grammar N3): the first
 * thing it holds that the steps cannot, as steps_from_spec refuses it. */
export function why_fixed(spec, __ = ID) {
	const specs = [];
	const walk = (sp) => {
		if (!sp || typeof sp !== "object") return;
		specs.push(sp);
		for (const d of Object.values(sp.steps || {})) walk(d);
	};
	walk(spec);
	const plain = (filters) => (filters || []).every(Array.isArray);
	const parts = (sp) => (sp.metrics || []).flatMap((m) => [m, ...(m.parts || [])]);
	if (specs.some((sp) => sp.calculated?.length)) return __("it has a column of its own");
	const values = specs.flatMap((sp) => parts(sp));
	const balance = values.find((m) => m.over_time);
	if (balance) return __("{0} is a balance, read up to each period's end", [name(balance)]);
	const before = values.find((m) => m.offset);
	if (before)
		return before.offset === "year"
			? __("{0} is read a year before", [name(before)])
			: before.offset?.periods
			? __("{0} is read {1} periods before", [name(before), before.offset.periods])
			: __("{0} is read a period before", [name(before)]);
	const against = values.find((m) => m.compare);
	if (against)
		return against.compare === "year"
			? __("{0} is a change against a year before", [name(against)])
			: against.compare?.periods
			? __("{0} is a change against {1} periods before", [
					name(against),
					against.compare.periods,
			  ])
			: __("{0} is a change against the period before", [name(against)]);
	if (
		specs.some(
			(sp) => !filters_from_spec(sp.filters) || parts(sp).some((p) => !plain(p.filters))
		)
	)
		return __("a filter matches any of several conditions");
	if (specs.some((sp) => (sp.order_by || []).some((o) => o.values)))
		return __("a group's values are in an order you arranged");
	// a step's result beside a DocType's numbers is the engine's to read (steps_from_spec): name both,
	// so a person sees which two to make apart
	for (const sp of specs) {
		const step = parts(sp).find((p) => p.step);
		const other = parts(sp).find((p) => p.doctype);
		if (step && other)
			return __("it reads {0} from the step “{1}” beside {2} from {3}", [
				step.label || step.key,
				step.step,
				other.label || other.key,
				other.doctype,
			]);
	}
	const formula = specs.flatMap((sp) => sp.metrics || []).find((m) => m.formula);
	if (formula)
		return __("it works out {0} as {1}", [formula.label || formula.key, words(formula)]);
	// a child table's value beside another source has no control (steps_from_spec)
	for (const sp of specs) {
		const all = parts(sp);
		const child = all.find((p) => p.parent_doctype);
		const other = all.find(
			(p) => p !== child && (p.doctype || p.dataset) && !p.parent_doctype
		);
		if (child && other && child.doctype !== other.doctype)
			return __("{0} is a child table read beside {1}", [
				child.doctype,
				other.dataset || other.doctype,
			]);
	}
	// a saved Metric Explore was not given: gone, or not the reader's to read
	if (specs.some((sp) => parts(sp).some((p) => p.metric)))
		return __("it reads a Metric you cannot open");
	return __("it has a shape Explore has no control for");
}

const name = (m) => m.label || m.metric || m.key;

// a formula as a person reads it: "{net_sales} / {customers}" becomes "Net Sales / Customers"
function words(formula) {
	const label = Object.fromEntries(
		(formula.parts || []).map((p) => [p.key, p.label || p.metric || p.key])
	);
	return String(formula.formula).replace(/\{(\w+)\}/g, (_, k) => label[k] || k);
}
