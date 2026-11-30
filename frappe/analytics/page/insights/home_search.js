// What home's search box lists: the server finds by a part of the name, and the rows are ranked as
// a picker ranks them (option_list.js, grammar P4): the name as typed, then a name that starts
// with it, then a word that starts with it, then a word of its hint or of its description. The
// group with the closest match comes first, so Enter opens the name as typed.
import { search_groups } from "./builder_shell/option_list.js";

// groups: [{ label, shown?: how many rows it keeps, items: [{ key, label, hint?, terms?, ... }] }]
// → the rows in order, each with its group's label
export function home_options(groups, query) {
	return search_groups({ groups }, query).flatMap((g) =>
		g.items.slice(0, g.shown ?? Infinity).map((it) => ({ ...it, group: g.label }))
	);
}
