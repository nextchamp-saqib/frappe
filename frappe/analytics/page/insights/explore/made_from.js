// What a saved chart reads, for About's "Made from": its DocTypes and the Metrics it counts by;
// and, for a chart Explore cannot show as steps, why.

const DOCTYPE = { kind: "Source", icon: "lucide-table" };
const METRIC = { kind: "Metric", icon: "lucide-hash" };

// from Explore's steps: each step that reads a DocType, and each saved number
export function made_from_steps(steps, __) {
	const out = new Map();
	for (const s of steps || []) {
		if (s.source?.type === "DocType") add(out, s.source.name, DOCTYPE, __);
		for (const n of s.numbers || []) if (n.kind === "saved") add(out, n.name, METRIC, __);
	}
	return [...out.values()];
}

// from a query spec (a chart Explore cannot show as steps), through the steps it builds on
export function made_from_spec(spec, __) {
	const out = new Map();
	const walk = (sp) => {
		if (!sp || typeof sp !== "object") return;
		for (const m of sp.metrics || []) {
			for (const part of [m, ...(m?.parts || [])]) {
				if (part?.metric) add(out, part.metric, METRIC, __);
				else if (part?.doctype) add(out, part.doctype, DOCTYPE, __);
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
	if (specs.some((sp) => sp.calculated?.length)) return __("it has a new column");
	if (specs.some((sp) => !plain(sp.filters) || parts(sp).some((p) => !plain(p.filters))))
		return __("a filter matches any of several conditions");
	if (specs.some((sp) => (sp.order_by || []).some((o) => o.values)))
		return __("a group's values are in an order you arranged");
	const doctypes = new Set(
		specs.flatMap((sp) =>
			parts(sp)
				.map((p) => p.doctype)
				.filter(Boolean)
		)
	);
	if (doctypes.size > 1) return __("it reads more than one DocType");
	return __("it combines its numbers in a formula");
}
