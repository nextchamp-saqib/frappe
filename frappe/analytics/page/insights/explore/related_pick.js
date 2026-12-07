// A value of related records picked in a list (Group By, Filters, Values): "All of them", or the
// records that meet a condition on one of their own fields (ticket 211), as the field the step
// takes, its new column with it. Shared, so each list makes the same column (ticket 215).
import { translate as __ } from "@framework/ui/utils";
import { condition_kind, filter_of, filter_words } from "../builder_shell/conditions.js";
import { raw_value, related_level } from "../builder_shell/levels.js";
import { related_field } from "../builder_shell/use_field_picker.js";
import { free_related_key } from "./state.js";

/** The list's "Related records" group: "A value of related records…", on to the related lists. */
export function related_group(ex, accept) {
	if (!ex.related?.value?.length) return null;
	return {
		label: __("Related records"),
		items: [
			{
				key: "__related",
				label: __("A value of related records…"),
				icon: "lucide-git-branch",
				hint: String(ex.related.value.length),
				next: () => related_level(ex, accept),
			},
		],
	};
}

/** Whether a pick went through a related value's summary. */
export const is_related_pick = (path) => path.some((p) => p.which_make);

/** The related value a pick through `related_level` names, as a field with its new column under a
 * key no column of `calculated` holds; null when the condition picked holds nothing. */
export function related_pick(path, value, calculated) {
	const last = path[path.length - 1];
	let field;
	if (last?.key === "which:all") field = last.field;
	else {
		const on = [...path].reverse().find((p) => p.which_field)?.which_field;
		const filter =
			on &&
			filter_of(on.fieldname, condition_kind(on), value, raw_value(on), { tree: on.tree });
		if (!filter) return null;
		const words = filter_words(filter, { label_of: () => on.label, field_of: () => on, __ });
		const summary = path.find((p) => p.which_make);
		field = related_field(summary.which_make({ filters: [filter], where_words: words }));
	}
	return related_field(free_related_key(field.new_column, calculated));
}
