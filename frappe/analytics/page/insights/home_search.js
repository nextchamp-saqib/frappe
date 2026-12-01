// What home's search box lists: the DocTypes as every list of them finds them (doctype_groups.js
// `find_doctypes`: by a plural, a report's name, the ones the person works with first), and the
// metrics, dashboards and charts the server finds by a part of the name, ranked as a picker ranks
// them (option_list.js, grammar P4). The groups keep one order for every word and every reader:
// what to explore (DocTypes, then metrics, as Explore's landing lists them), then what is made
// from it (dashboards, charts). The highlight starts on the name as typed, so Enter opens it.
import { search_groups, typed_at } from "./builder_shell/option_list.js";

// groups: [{ label, shown?: how many rows it keeps, ranked?, items: [{ key, label, hint?, terms?, ... }] }]
// → the rows in order, each with its group's label
export function home_options(groups, query) {
	return search_groups({ groups, fixed: true }, query).flatMap((g) =>
		g.items.slice(0, g.shown ?? Infinity).map((it) => ({ ...it, group: g.label }))
	);
}

// the row the highlight starts on
export function home_start(options, query) {
	return Math.max(typed_at(options, query), 0);
}

// what the box says it finds: the four groups where the words fit, and on a phone, where the 16px
// box holds about 30 letters and the four are cut (critic 6 #21), the first two groups it lists and
// charts: it said "dashboard or chart" and listed DocTypes and metrics first (critic 7 #28)
export function home_placeholder(narrow, __ = (s) => s) {
	return narrow
		? __("Find a DocType, metric, chart")
		: __("Find a DocType, metric, dashboard or chart");
}
