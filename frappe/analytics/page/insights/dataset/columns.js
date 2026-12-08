// A Dataset's columns as its page says and sets them: a column in DocField's words (fieldname,
// label, fieldtype, options), what a run of its query found, and the picker's levels for its type
// (a Link then its DocType, a Currency then its currency), its label and a role to add as readers.
// No imports, so the node tests read it as it is; `__` is the screen's translate.

const ID = (s, a = []) => String(s).replace(/\{(\d+)\}/g, (_, i) => a[i] ?? "");

// the types a Dataset Column takes (`datasets.FIELDTYPES`), each with what it holds
export const TYPES = [
	{ type: "Data", hint: "text" },
	{ type: "Int", hint: "a whole number" },
	{ type: "Float", hint: "a number" },
	{ type: "Currency", hint: "an amount of money" },
	{ type: "Date", hint: "a day" },
	{ type: "Datetime", hint: "a day and a time" },
	{ type: "Check", hint: "yes or no" },
	{ type: "Link", hint: "a record of a DocType, or a row of a Dataset" },
	{ type: "Select", hint: "one of a few words" },
];
const ICONS = {
	Data: "lucide-type",
	Int: "lucide-hash",
	Float: "lucide-hash",
	Currency: "lucide-hash",
	Date: "lucide-calendar",
	Datetime: "lucide-calendar",
	Check: "lucide-square-check",
	Link: "lucide-link",
	Select: "lucide-list",
};
export const type_icon = (fieldtype) => ICONS[fieldtype] || "lucide-type";
const is_code = (v) => /^[A-Z]{3}$/.test(v || "");

const to_dataset = (c) => c.fieldtype === "Link" && c.link_to === "Dataset";

// each type in a person's words, the same on the Dataset page, its type picker and the Save as
// Dataset dialog
const WORDS = {
	Data: "Text",
	Int: "Whole number",
	Float: "Number",
	Currency: "Amount",
	Date: "Date",
	Datetime: "Date and time",
	Check: "Yes or No",
	Link: "Link",
	Select: "One of a list",
};
const GRAIN_WORDS = {
	day: "Date, by day",
	week: "Date, by week",
	month: "Date, by month",
	quarter: "Date, by quarter",
	year: "Date, by year",
};
export const fieldtype_words = (fieldtype, __ = ID) => __(WORDS[fieldtype] || "Text");

/** What a column is: "Link to User", "Link to Dataset Accounts", "Amount in USD", "Amount, in
 * each row's Currency", "Date, by month"; a Metric's value names it, and a level its period.
 * `columns` the others, for the label of the one an amount's currency is in. */
export function column_meaning(c, __ = ID, columns = []) {
	const label_of = (f) => columns.find((x) => x.fieldname === f)?.label || f;
	let said;
	if (c.fieldtype === "Link")
		said = !c.options
			? __("Link")
			: to_dataset(c)
			? __("Link to Dataset {0}", [c.options])
			: __("Link to {0}", [c.options]);
	else if (c.fieldtype === "Currency")
		said = !c.options
			? __("Amount")
			: is_code(c.options)
			? __("Amount in {0}", [c.options])
			: __("Amount, in each row's {0}", [label_of(c.options)]);
	else if (c.fieldtype === "Date" && GRAIN_WORDS[c.grain]) said = __(GRAIN_WORDS[c.grain]);
	else said = fieldtype_words(c.fieldtype, __);
	if (!c.metric) return said;
	return c.level_date
		? __("{0} · Metric {1}, a level for each {2}", [said, c.metric, label_of(c.level_date)])
		: __("{0} · Metric {1}", [said, c.metric]);
}

/** What an item says a column is (`column_meaning`); the key column says so. */
export function type_words(c, key_column = null, __ = ID, title_column = null, columns = []) {
	const words = column_meaning(c, __, columns);
	if (key_column && c.fieldname === key_column) return __("{0} · key", [words]);
	return key_column && c.fieldname === title_column ? __("{0} · title", [words]) : words;
}

/** The column's tag on its item: its kind alone ("Link", "Amount", "Date"), and whether it is the
 * key or the title; what it links to, its currency or its Metric are `type_words`, on hover. */
export function type_tag(c, key_column = null, __ = ID, title_column = null) {
	const kind = __(
		c.fieldtype === "Date" && GRAIN_WORDS[c.grain] ? "Date" : WORDS[c.fieldtype] || "Text"
	);
	if (key_column && c.fieldname === key_column) return __("{0} · key", [kind]);
	return key_column && c.fieldname === title_column ? __("{0} · title", [kind]) : kind;
}

/** Why a column cannot be saved as it is, else "": a Link names a DocType, a Currency its currency. */
export function column_problem(c, columns, __ = ID) {
	if (to_dataset(c) && !c.options) return __("Pick the Dataset it links to");
	if (c.fieldtype === "Link" && !c.options) return __("Pick the DocType it links to");
	if (c.fieldtype === "Currency") {
		const holder = columns.some((x) => x.fieldname === c.options && x !== c);
		if (!is_code(c.options) && !holder) return __("Pick its currency");
	}
	return "";
}

/**
 * The columns after a run: each column the query gives, in its order, keeping what was said of a
 * column of the same name (its type, label, options), else typed as the run guessed. A guess that a
 * Data column's values are names of a DocType (`names_of`) rides along as the picker's hint.
 */
export function merge_columns(declared, found) {
	const said = new Map((declared || []).map((c) => [c.fieldname, c]));
	return (found || []).map((g) => {
		const before = said.get(g.fieldname);
		const hint = g.names_of ? { names_of: g.names_of } : {};
		if (before) {
			const { names_of, ...kept } = before;
			return { ...kept, ...hint };
		}
		return {
			fieldname: g.fieldname,
			label: g.label,
			fieldtype: g.fieldtype,
			options: null,
			...hint,
		};
	});
}

/** What is stored of the columns: DocField's words, without the run's hints. */
export function stored_columns(columns) {
	return columns.map((c) => ({
		fieldname: c.fieldname,
		label: c.label || c.fieldname,
		fieldtype: c.fieldtype,
		...(c.fieldtype === "Link" ? { link_to: to_dataset(c) ? "Dataset" : "DocType" } : {}),
		options: c.options || null,
		ignore_user_permissions:
			c.fieldtype === "Link" && !to_dataset(c) && c.ignore_user_permissions ? 1 : 0,
	}));
}

/** The DocTypes whose User Permissions limit a reader's rows: of each Link column that does not
 * ignore them, once each, in the columns' order. */
export function limiting_doctypes(columns) {
	const out = [];
	for (const c of columns || [])
		if (
			c.fieldtype === "Link" &&
			!to_dataset(c) &&
			c.options &&
			!c.ignore_user_permissions &&
			!out.includes(c.options)
		)
			out.push(c.options);
	return out;
}

/** What a Link may name, as a list level of the step picker: the Datasets with a key column
 * first, each a row of another place, then the DocTypes of this site. `datasets` may be absent. */
export function doctype_level(doctypes, __ = ID, datasets = []) {
	const groups = [];
	if (datasets.length)
		groups.push({
			label: __("Datasets"),
			items: datasets.map((d) => ({
				key: `Dataset:${d.name}`,
				label: d.name,
				hint: __("by {0}", [d.key_column]),
				icon: "lucide-database",
				set: { fieldtype: "Link", link_to: "Dataset", options: d.name },
			})),
		});
	groups.push({
		label: datasets.length ? __("DocTypes") : "",
		items: doctypes.map((d) => ({
			key: `DocType:${d.name}`,
			label: d.label || d.name,
			hint: d.module || "",
			icon: "lucide-file-text",
			set: { fieldtype: "Link", link_to: "DocType", options: d.name },
		})),
	});
	return {
		title: __("Link to"),
		placeholder: __("Search Datasets and DocTypes"),
		noun: __("DocType or Dataset"),
		groups,
	};
}

/** A Currency's currency: each row's own from a column that holds it, or one for every row. */
export function currency_level(c, columns, currencies, __ = ID) {
	const holders = columns.filter(
		(x) =>
			x !== c &&
			((x.fieldtype === "Link" && x.options === "Currency") ||
				(x.fieldtype === "Data" && /currency/.test(x.fieldname)))
	);
	return {
		title: __("In which currency"),
		placeholder: __("Search currencies"),
		noun: __("currency"),
		groups: [
			{
				label: __("Each row's own, from a column"),
				items: holders.length
					? holders.map((x) => ({
							key: `Column:${x.fieldname}`,
							label: x.label || x.fieldname,
							hint: x.fieldname,
							icon: "lucide-link",
							set: { fieldtype: "Currency", options: x.fieldname },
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
				items: currencies.map((x) => ({
					key: `Code:${x.name}`,
					label: x.currency_name || x.name,
					hint: x.name,
					icon: "lucide-banknote",
					set: { fieldtype: "Currency", options: x.name },
				})),
			},
		],
	};
}

/**
 * The picker of column `c`: its label first, then where its first values are names of a DocType,
 * "Link to <DocType>" offered, then every type (a Link goes on to its DocType, a Currency to its
 * currency). `lists` holds the DocTypes and currencies, or a loader of them (`() => level`).
 */
export function type_level(
	c,
	columns,
	{ doctypes, currencies, label_editor, key_column = null, title_column = null },
	__ = ID
) {
	const is_key = key_column === c.fieldname;
	const is_title = title_column === c.fieldname;
	const groups = [
		{
			label: "",
			items: [
				{
					key: "Label",
					label: __("Label"),
					hint: c.label || c.fieldname,
					icon: "lucide-pencil",
					next: () => label_editor(c),
				},
				{
					key: "Key",
					label: is_key ? __("Not its key column") : __("Its key column"),
					hint: is_key
						? __("no Link can point at it then")
						: __("names one row: Links of other Datasets point at it"),
					icon: "lucide-key-round",
					key_column: is_key ? null : c.fieldname,
				},
				// what a Link to one of its rows shows in place of the key: a name, not P01
				...(key_column && !is_key
					? [
							{
								key: "Title",
								label: is_title
									? __("Not its title column")
									: __("Its title column"),
								hint: is_title
									? __("a Link to a row shows its key then")
									: __("a Link to a row shows it in place of the key"),
								icon: "lucide-type",
								title_column: is_title ? null : c.fieldname,
							},
					  ]
					: []),
			],
		},
	];
	if (c.names_of && !(c.fieldtype === "Link" && c.options === c.names_of))
		groups.push({
			label: __("Its values are names of a DocType"),
			items: [
				{
					key: `Suggest:${c.names_of}`,
					label: __("Link to {0}", [c.names_of]),
					hint: __("its first 100 values"),
					icon: "lucide-sparkles",
					set: { fieldtype: "Link", link_to: "DocType", options: c.names_of },
				},
			],
		});
	groups.push({
		label: __("Type"),
		items: TYPES.map((t) => ({
			key: t.type,
			label: fieldtype_words(t.type, __),
			hint: __(t.hint),
			icon: type_icon(t.type),
			set: ["Link", "Currency"].includes(t.type)
				? undefined
				: { fieldtype: t.type, options: null },
			next:
				t.type === "Link"
					? () => doctypes()
					: t.type === "Currency"
					? () => currencies()
					: undefined,
		})),
	});
	return {
		title: c.label || c.fieldname,
		placeholder: __("Search types"),
		noun: __("type"),
		hints: "always",
		top_first: true,
		groups,
	};
}

/** Where the type picker opens on: the column's type, and its DocType or currency. */
export function type_current(c) {
	if (c.fieldtype === "Link")
		return ["Link", `${to_dataset(c) ? "Dataset" : "DocType"}:${c.options}`];
	if (c.fieldtype === "Currency")
		return ["Currency", is_code(c.options) ? `Code:${c.options}` : `Column:${c.options}`];
	return [c.fieldtype];
}

/** The roles not yet among the readers, each with how many people hold it. */
export function role_level(roles, taken, __ = ID) {
	const people = (n) => (n === 1 ? __("1 person") : __("{0} people", [n]));
	return {
		title: __("Add readers"),
		placeholder: __("Search roles"),
		noun: __("role"),
		hints: "always",
		groups: [
			{
				label: "",
				items: roles
					.filter((r) => !taken.includes(r.name))
					.map((r) => ({
						key: r.name,
						label: r.name,
						hint: people(r.people),
						icon: "lucide-users",
						role: r.name,
					})),
			},
		],
	};
}

/** "Sales Invoice and Company", "ToDo, Comment and User": the DocTypes a query reads. */
export function and_list(names, __ = ID) {
	if (names.length < 2) return names.join("");
	return __("{0} and {1}", [names.slice(0, -1).join(", "), names[names.length - 1]]);
}

/**
 * The one line under the readers (choice 26 A), always. Where a Link column limits them (`limits`,
 * its DocTypes), a reader sees the rows their User Permissions on those allow; else every reader
 * sees every row, and the User Permissions of the DocTypes the query reads do not limit them here.
 * How many rows there are is the table's footer's to say.
 */
export function readers_line({ roles, reads, limits = [] }, __ = ID) {
	if (limits.length) {
		const on = and_list(limits, __);
		if (!roles.length)
			return __(
				"Only System Managers read it. A reader you add sees the rows their User Permissions on {0} allow.",
				[on]
			);
		return __("Each reader sees the rows their User Permissions on {0} allow.", [on]);
	}
	const where = reads.length ? and_list(reads, __) : "";
	if (!roles.length)
		return where
			? __(
					"Only System Managers read it. A reader you add sees every row it gives: User Permissions on {0} do not apply here.",
					[where]
			  )
			: __(
					"Only System Managers read it. A reader you add sees every row it gives: User Permissions do not apply here."
			  );
	return where
		? __("Each reader sees every row: User Permissions on {0} do not apply here.", [where])
		: __("Each reader sees every row: User Permissions do not apply here.");
}
