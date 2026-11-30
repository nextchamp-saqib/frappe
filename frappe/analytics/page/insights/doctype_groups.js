// The DocTypes a person picks from, as a picker's groups: the ones they use most first, then
// every other by name (grammar P4). The framework's own DocTypes are not offered first.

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

/** The DocTypes a person uses most, one rule for every list of them (critic 125 #28, 126 #28):
 * home's Explore tiles (`often`, the names get_home gives, sources.js), in their order; without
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

/** `doctypes` as get_sources gives them ({name, label, module, visits}), `often` as sources.js
 * adds it; `key` makes a row's key. */
export function doctype_groups(
	doctypes,
	{ __ = (s) => s, key = (d) => d.name, hint = "", often: names = null } = {}
) {
	const often = often_doctypes(doctypes, names);
	const often_names = new Set(often.map((d) => d.name));
	const row = (d) => ({
		key: key(d),
		label: d.label || d.name,
		search: `${d.name} ${d.module || ""}`,
		icon: "lucide-table",
		hint,
	});
	return [
		{ label: __("Often used DocTypes"), items: often.map(row) },
		{
			label: __("Every DocType"),
			items: doctypes
				.filter((d) => !often_names.has(d.name))
				.sort((a, b) => (a.label || a.name).localeCompare(b.label || b.name))
				.map(row),
		},
	].filter((g) => g.items.length);
}
