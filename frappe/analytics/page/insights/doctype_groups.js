// The DocTypes a person picks from: the ones they use most first (grammar P4), and the words a
// search finds each by. Every list of DocTypes groups them with levels.js `source_level`.
import { by_use, rank_item, stem_ok } from "./builder_shell/option_list.js";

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

/** Where each DocType the person works with stands among them (get_sources' `often`, then
 * `used`), most first: a row's `used`, which a search ranks by (option_list.js `by_use`). */
export function use_order(sources) {
	const order = new Map();
	for (const name of [...(sources?.often || []), ...(sources?.used || [])])
		if (!order.has(name)) order.set(name, order.size);
	return order;
}

/** Home's search over the DocTypes (get_sources' `doctypes`, `often` and `used`): those a search
 * finds, the name as typed first, then those whose name holds the words, then those whose
 * description does; in each, the ones the person works with first, then as close as the words
 * are, then by name (option_list.js `by_use`, the order of every list of DocTypes searched).
 * "invoice": Sales Invoice and Purchase Invoice, not Invoice Discounting, which nobody here uses
 * (critic 5 B-4). */
export function find_doctypes(sources, query) {
	const q = String(query || "")
		.trim()
		.toLowerCase();
	if (!q) return [];
	const order = use_order(sources);
	const rows = (sources?.doctypes || []).map((d) => ({
		d,
		it: { label: d.label || d.name, ...doctype_words(d), used: order.get(d.name) },
	}));
	const stem = stem_ok(
		rows.map((x) => x.it),
		q
	);
	return rows
		.map((x) => ({ ...x, r: rank_item(x.it, q, stem) }))
		.filter((x) => x.r >= 0)
		.sort(by_use)
		.map((x) => x.d);
}
