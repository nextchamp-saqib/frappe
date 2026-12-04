// The picker's levels of the fifth round (ticket 179), as builder_shell/step_picker.vue draws them:
// a column's type (a Link then its DocType, a Currency then its currency), and a role to add to a
// Dataset's readers. An item that sets something carries `set`; the choice applies it on `pick`.
import { translate as __ } from "@framework/ui/utils";

import { field_icon } from "../../builder_shell/use_field_picker.js";
import { CURRENCIES, DOCTYPES, ROLES, TYPES } from "./sample5.js";

export function doctype_level() {
	return {
		title: __("Link to"),
		placeholder: __("Search DocTypes"),
		hints: "always",
		groups: [
			{
				label: "",
				items: DOCTYPES.map((d) => ({
					key: `DocType:${d}`,
					label: d,
					icon: "lucide-file-text",
					set: { fieldtype: "Link", options: d },
				})),
			},
		],
	};
}

// a currency for every row, or each row's own from a column that holds it
export function currency_level(columns) {
	const holders = columns.filter(
		(c) => (c.fieldtype === "Link" && c.options === "Currency") || /currency/.test(c.fieldname)
	);
	return {
		title: __("In which currency"),
		placeholder: __("Search currencies"),
		hints: "always",
		groups: [
			{
				label: __("Each row's own, from a column"),
				items: holders.length
					? holders.map((c) => ({
							key: `Column:${c.fieldname}`,
							label: c.fieldname,
							hint: __("a column"),
							icon: "lucide-link",
							set: { fieldtype: "Currency", options: c.fieldname },
					  }))
					: [
							{
								key: "none",
								label: __("No column holds a currency"),
								icon: "lucide-info",
								disabled: true,
							},
					  ],
			},
			{
				label: __("One for every row"),
				items: CURRENCIES.map((c) => ({
					key: `Code:${c.code}`,
					label: c.label,
					hint: c.code,
					icon: "lucide-banknote",
					set: { fieldtype: "Currency", options: c.code },
				})),
			},
		],
	};
}

/** The type of column `c` of `columns`; a column whose first values are a DocType's names says so first. */
export function type_level(c, columns) {
	const groups = [];
	if (c.names_of && !(c.fieldtype === "Link" && c.options === c.names_of))
		groups.push({
			label: __("Its values are names of a DocType"),
			items: [
				{
					key: `Suggest:${c.names_of}`,
					label: `Link · ${c.names_of}`,
					hint: __("its first 100 values"),
					icon: "lucide-sparkles",
					set: { fieldtype: "Link", options: c.names_of },
				},
			],
		});
	groups.push({
		label: groups.length ? __("Every type") : "",
		items: TYPES.map((t) => ({
			key: t.type,
			label: t.type,
			hint: t.hint,
			icon: field_icon({ fieldtype: t.type }),
			set: ["Link", "Currency"].includes(t.type)
				? undefined
				: { fieldtype: t.type, options: "" },
			next:
				t.type === "Link"
					? doctype_level
					: t.type === "Currency"
					? () => currency_level(columns)
					: undefined,
		})),
	});
	return { title: c.fieldname, placeholder: __("Search types"), hints: "always", groups };
}

/** Where the type picker opens on: the column's type, and its DocType or currency. */
export function type_current(c) {
	if (c.fieldtype === "Link") return ["Link", `DocType:${c.options}`];
	if (c.fieldtype === "Currency")
		return [
			"Currency",
			/^[A-Z]{3}$/.test(c.options) ? `Code:${c.options}` : `Column:${c.options}`,
		];
	return [c.fieldtype];
}

/** The roles not yet on the list, each with how many people hold it. `then(role)`: a step after the pick. */
export function role_level(taken, { then = null } = {}) {
	return {
		title: __("Add readers"),
		placeholder: __("Search roles"),
		hints: "always",
		groups: [
			{
				label: "",
				items: ROLES.filter(
					(r) => !taken.includes(r.name) && r.name !== "System Manager"
				).map((r) => ({
					key: r.name,
					label: r.name,
					hint: r.people === 1 ? __("1 person") : __("{0} people", [r.people]),
					icon: "lucide-users",
					role: r.name,
					next: then ? () => then(r.name) : undefined,
				})),
			},
		],
	};
}
