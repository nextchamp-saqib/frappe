// The DocTypes a person picks from: the ones they use most first (grammar P4), and the words a
// search finds each by. Every list of DocTypes groups them with levels.js `source_level`.
import { NAME_RANKS, rank_item } from "./builder_shell/option_list.js";

export const SYSTEM = new Set([
	"Core",
	"Desk",
	"Analytics",
	"Custom",
	"Website",
	"Integrations",
	"Automation",
	"Email",
	"Printing",
	"Social",
	"Contacts",
	"Geo",
	"Workflow",
]);

/** The DocTypes a person uses most, one rule for every list of them:
 * home's Explore tiles (`often`, the names get_sources gives), in their order; without
 * them, the most visited that are not the framework's own. */
export function often_doctypes(doctypes, often = null) {
	if (often?.length) {
		const by_name = new Map(doctypes.map((d) => [d.name, d]));
		return often.map((name) => by_name.get(name)).filter(Boolean);
	}
	return doctypes
		.filter((d) => d.visits > 0 && !SYSTEM.has(d.module))
		.sort((a, b) => b.visits - a.visits)
		.slice(0, 8);
}

/** What a DocType's row is found by beside its label (option_list.js `rank_item`): its name in
 * English and its description ("A bill from a supplier…": "bill" finds Purchase Invoice), and its
 * reports' names typed whole ("General Ledger" finds GL Entry). */
export function doctype_words(d) {
	return {
		terms: [d.name, d.description].filter(Boolean).join(" · "),
		aliases: d.reports || [],
	};
}

// the name as typed (or a report's), a name that holds the words, words only of its description
const tier = (r) => (r <= 1 ? 0 : r < NAME_RANKS ? 1 : 2);

/** Home's search over the DocTypes (get_sources' `doctypes`, `often` and `used`): those a search
 * finds, the name as typed first, then those whose name holds the words, then those whose
 * description does; in each, the ones the person works with first, then as close as the words
 * are, then by name. "invoice": Sales Invoice and Purchase Invoice, not Invoice Discounting,
 * which nobody here uses (critic 5 B-4). */
export function find_doctypes(sources, query) {
	const q = String(query || "")
		.trim()
		.toLowerCase();
	if (!q) return [];
	const order = new Map();
	for (const name of [...(sources?.often || []), ...(sources?.used || [])])
		if (!order.has(name)) order.set(name, order.size);
	return (sources?.doctypes || [])
		.map((d) => {
			const r = rank_item({ label: d.label || d.name, ...doctype_words(d) }, q);
			return { d, r, used: order.has(d.name) ? order.get(d.name) : Infinity };
		})
		.filter((x) => x.r >= 0)
		.sort(
			(a, b) =>
				tier(a.r) - tier(b.r) ||
				a.used - b.used ||
				a.r - b.r ||
				(a.d.label || a.d.name).localeCompare(b.d.label || b.d.name)
		)
		.map((x) => x.d);
}
