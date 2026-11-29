// The step picker's field lists for the third round (ticket 100), on Sales Order's sample fields
// (sample_next.js). A Link goes on to its record's fields, and one further (UR25: Customer ›
// Territory › Parent Territory); a search finds those paths from the first list too (P4).
//
// A Link row goes on by `next`, not by → (`into`): step_picker drops an editor's question when
// → opens a Link's fields (`push(it.into(), it)` carries no `resolve`), so a field picked there
// would close the picker instead of going back to the editor. The Link itself is the first row
// of its own list. Building choice 17 fixes this in builder_shell/step_picker.vue.
import { SALES_ORDER_FIELDS, SO } from "../sample_next.js";

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);
const LINKED = {
	customer: ["customer.territory"],
	"customer.territory": ["customer.territory.parent_territory"],
};
const short = (path) => SO[path].label.split(" › ").pop();

function row(path, __, accept, label = null) {
	const fl = SO[path];
	const out = { key: path, path, label: label || short(path), icon: fl.icon, field: fl };
	if (LINKED[path]) out.next = () => link_level(path, __, accept);
	if (accept && !accept(fl) && !out.next) out.disabled = true;
	return out;
}
function link_level(path, __, accept) {
	const fl = SO[path];
	return {
		title: fl.label,
		placeholder: __("Search the fields of {0}", [short(path)]),
		groups: [
			{
				label: __("The link"),
				items: [
					{ ...row(path, __, accept), next: undefined, hint: __("the link itself") },
				],
			},
			{ label: short(path), items: LINKED[path].map((p) => row(p, __, accept)) },
		].map((g) => ({ ...g, items: g.items.filter((i) => !i.disabled) })),
	};
}

/**
 * The fields of Sales Order as a list level: the new columns first, then the often used, then
 * every other; linked records' fields by search. `accept(field)` keeps only what fits a part.
 */
export function field_level(
	columns = [],
	{ __ = ID, accept = null, title = "", exclude = "" } = {}
) {
	const ok = (f) => !accept || accept(f);
	const made = columns
		.filter(
			(c) =>
				!c.part_of &&
				c.key !== exclude &&
				ok({
					fieldtype: c.type === "number" ? "Float" : c.type === "date" ? "Date" : "Data",
				})
		)
		.map((c) => ({
			key: c.key,
			path: c.key,
			label: c.label,
			icon: "lucide-square-function",
			hint: __("new column"),
		}));
	const own = SALES_ORDER_FIELDS.map((f) => row(f.fieldname, __, accept)).filter(
		(i) => !i.disabled
	);
	const groups = [
		{ label: __("New columns"), items: made },
		{ label: __("Often used"), items: own.filter((i) => i.field.common) },
		{ label: __("Every other field"), items: own.filter((i) => !i.field.common) },
	].filter((g) => g.items.length);
	const linked = Object.values(LINKED)
		.flat()
		.filter((p) => ok(SO[p]))
		.map((p) => ({ ...row(p, __, accept, SO[p].label), next: undefined }));
	return {
		title: title || __("Pick a field"),
		placeholder: __("Search the fields of Sales Order"),
		groups,
		search_only: linked,
	};
}

export { SO };
