// What each head of the result's table offers (grammar S5, choice 18 C): sort by it, filter by it,
// group these rows again. Each item does what the panel's own step does: a sort writes the step's
// sort, which the Order item says; a filter opens the Filters section's step on that field, or a
// value's own Keep only… (choice 41 B); "Group these rows again" adds the next step's grouping.
// As frappe-ui Dropdown options.

import { is_numeric } from "../builder_shell/result_format.js";
import { order_said } from "../field_words.js";
import { orders_of } from "./state.js";

// the list's type of a date or datetime column (result_columns.js)
const DATES = new Set(["date"]);

const fill = (t, a = []) => String(t).replace(/\{(\d+)\}/g, (_, i) => a[i] ?? "");

/**
 * `column` is the table's `{key, label, type}`, with its step's `field` when the caller has it (a
 * document's status is sorted in its own order, said in its words: "Draft first", critic 7 #32). `at` says what the step is:
 *   kind      "grouped" | "number" | "rows"
 *   values    the step's value keys (a value's head)
 *   period    the period column's key, when a date is grouped by its grain
 *   sort      the step's sort
 *   next      "" when a step after it can be made, else why not
 * `act` holds the panel's steps: sort(by, order), filter(column), group_again().
 */
export function head_options(column, at, act, __ = fill) {
	const key = column.key;
	const is_value = at.values.includes(key);
	const is_period = key === at.period;
	// the order on this column, wherever it stands among the step's orders
	const own = orders_of(at.sort).find((o) => o.by === key);
	const now = own && !own.values?.length ? own.order || "desc" : null;
	const sort = (order, label, icon) => ({
		label,
		icon,
		selected: now === order,
		onClick: () => act.sort(key, order),
	});
	const out = [];
	if (!is_period || at.kind === "rows")
		out.push({
			group: __("Sort"),
			options: DATES.has(column.type)
				? [
						// a date is ordered in time's words, a value of dates too (critic 4 F-31)
						sort("asc", __("Oldest first"), "lucide-calendar-arrow-up"),
						sort("desc", __("Newest first"), "lucide-calendar-arrow-down"),
				  ]
				: is_value || is_numeric(column)
				? [
						// as the Order section's row says it (ticket 230)
						sort("desc", __("High to low"), "lucide-arrow-down-wide-narrow"),
						sort("asc", __("Low to high"), "lucide-arrow-up-narrow-wide"),
				  ]
				: [
						sort(
							"asc",
							order_said(column.field || { fieldname: key }, "asc", __) ||
								__("A to Z"),
							"lucide-arrow-down-a-z"
						),
						sort(
							"desc",
							order_said(column.field || { fieldname: key }, "desc", __) ||
								__("Z to A"),
							"lucide-arrow-down-z-a"
						),
				  ],
		});
	const work = [];
	if (is_value) {
		// a value of a grouped result is filtered in the step after it (127's row)
		work.push({
			label: __("Filter by {0}…", [column.label]),
			icon: "lucide-filter",
			disabled: Boolean(at.next),
			description: at.next || undefined,
			onClick: () => act.filter(key),
		});
	} else {
		work.push({
			label: __("Filter by {0}…", [column.label]),
			icon: "lucide-filter",
			onClick: () => act.filter(key),
		});
	}
	if (at.kind !== "rows")
		work.push({
			label: __("Group these rows again…"),
			icon: "lucide-corner-down-right",
			disabled: Boolean(at.next),
			description: at.next || undefined,
			onClick: () => act.group_again(),
		});
	out.push({ group: __("Work on the result"), options: work });
	return out;
}
