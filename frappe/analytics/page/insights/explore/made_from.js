// What a saved chart reads, for About's "Made from": its DocTypes and the Metrics it counts by.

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
