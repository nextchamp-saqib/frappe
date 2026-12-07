// A Query Dataset's inputs (ticket 210): the Datasets its query reads, each by a name of its own,
// the one its SQL says (`from bills b join accounts a ...`). The page names each from its Dataset;
// the server checks them (`datasets.check_inputs`).

/** The name a query reads the Dataset `name` by: lower case, letters, digits and _, not taken. */
export function input_alias(name, taken = []) {
	let alias = String(name || "")
		.toLowerCase()
		.replace(/[^a-z0-9_]+/g, "_")
		.replace(/^_+|_+$/g, "")
		.slice(0, 60);
	if (!alias) alias = "input";
	if (/^[0-9]/.test(alias)) alias = `d_${alias}`;
	const used = new Set(taken);
	let out = alias;
	for (let n = 2; used.has(out); n++) out = `${alias}_${n}`;
	return out;
}

/** "Bills as bills", or "Bills" when its name is its Dataset's own, scrubbed. */
export function input_label(input) {
	return input.alias === input_alias(input.dataset)
		? input.dataset
		: `${input.dataset} as ${input.alias}`;
}

/** What the form says of the roles that read a Query Dataset but not one of its inputs (R232):
 * one line per input, or none. */
export function wider_words(wider, __) {
	return (wider || []).map((w) =>
		__("{0} cannot read {1}: they read this Dataset's rows, not those of {1}.", [
			w.roles.join(", "),
			w.dataset,
		])
	);
}
