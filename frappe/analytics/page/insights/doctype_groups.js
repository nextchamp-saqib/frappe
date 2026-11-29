// The DocTypes a person picks from, as a picker's groups: the ones they use most first, then
// every other by name (grammar P4). The framework's own DocTypes are not offered first.

const SYSTEM = new Set([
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

/** `doctypes` as get_sources gives them ({name, label, module, visits}); `key` makes a row's key. */
export function doctype_groups(doctypes, { __ = (s) => s, key = (d) => d.name, hint = "" } = {}) {
	const often = doctypes.filter((d) => d.visits && !SYSTEM.has(d.module)).slice(0, 8);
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
