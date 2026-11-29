// A formula over a row's fields (choice 17, ticket 100): the chips a person puts in the box, how
// they read back, and how they are kept as the new-column kinds of spec part 1 (ticket 93: if,
// days_between, first_set, arithmetic, text). There is no free expression in the spec: a formula
// is kept only when it reads as those kinds, and is refused in words when it does not.
//
// A token is one of
//   { f: path }  a field, or a field of a linked record ("customer.territory.parent_territory")
//   { c: key }   another new column
//   { fn: name } a function, followed by "(": if, days_between, first_set, first_word, lower,
//                upper, today
//   { p: "(" | ")" | "," }   { op: "+" | "-" | "*" | "/" }   { cmp: "=" | "!=" | ">" | "<" |
//   ">=" | "<=" }   { lg: "and" | "or" }   { n: "14" }   { s: "Direct" }
//
// `nest`: a function inside a function is kept as more than one column, each feeding the next,
// marked `part_of` the column the person made (idea A). Without it, the inner part must be a
// column of its own first, and the refusal says so (ideas B and C).

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

export const FUNCTIONS = {
	if: { label: "if", words: "if (condition, then, …, else)" },
	days_between: { label: "days between", words: "days between (from, to)" },
	first_set: { label: "first set", words: "first set (field, …, else)" },
	first_word: { label: "first word", words: "first word (text)" },
	lower: { label: "lower", words: "lower (text)" },
	upper: { label: "upper", words: "upper (text)" },
	today: { label: "today", words: "today ()" },
};
export const SIGNS = { "+": "+", "-": "−", "*": "×", "/": "÷" };
export const CMP = { "=": "=", "!=": "≠", ">": ">", "<": "<", ">=": "≥", "<=": "≤" };
const NUMBER = ["Currency", "Float", "Int", "Percent"];
const DATE = ["Date", "Datetime"];
export const MAX_DEPTH = 3;

export function type_of_field(fl) {
	if (!fl) return null;
	if (NUMBER.includes(fl.fieldtype)) return "number";
	if (DATE.includes(fl.fieldtype)) return "date";
	return "text";
}

// ---- reading the chips

/** The chips as a tree; { error } in words when they are not a formula yet. */
export function parse(tokens, __ = ID) {
	let k = 0;
	const peek = () => tokens[k];
	const fail = (msg, a) => {
		throw new Error(__(msg, a));
	};
	function logic() {
		const first = compare();
		const items = [first];
		let op = null;
		while (peek()?.lg) {
			const now = tokens[k++].lg;
			if (op && op !== now) fail("Put brackets around the part joined by {0}.", [now]);
			op = now;
			items.push(compare());
		}
		return items.length > 1 ? { t: "logic", op, items } : first;
	}
	function compare() {
		const a = sum();
		if (peek()?.cmp) {
			const op = tokens[k++].cmp;
			return { t: "cmp", op, a, b: sum() };
		}
		return a;
	}
	function sum() {
		let x = product();
		while (peek()?.op === "+" || peek()?.op === "-") {
			const op = tokens[k++].op;
			x = { t: "bin", op, a: x, b: product() };
		}
		return x;
	}
	function product() {
		let x = unary();
		while (peek()?.op === "*" || peek()?.op === "/") {
			const op = tokens[k++].op;
			x = { t: "bin", op, a: x, b: unary() };
		}
		return x;
	}
	function unary() {
		if (peek()?.op === "-") {
			k++;
			return { t: "bin", op: "*", a: { t: "num", v: -1 }, b: unary() };
		}
		return atom();
	}
	function atom() {
		const t = tokens[k++];
		if (!t) fail("The formula stops too soon: add a field, a word or a number.");
		if (t.n !== undefined) return { t: "num", v: Number(t.n) };
		if (t.s !== undefined) return { t: "str", v: t.s };
		if (t.f) return { t: "field", path: t.f };
		if (t.c) return { t: "col", key: t.c };
		if (t.fn) {
			if (tokens[k]?.p !== "(")
				fail("{0} needs brackets after it.", [FUNCTIONS[t.fn].label]);
			k++;
			const args = [];
			if (tokens[k]?.p === ")") k++;
			else {
				for (;;) {
					args.push(logic());
					const next = tokens[k++];
					if (next?.p === ")") break;
					if (next?.p !== ",")
						fail("Close the brackets of {0}, or put a comma between its parts.", [
							FUNCTIONS[t.fn].label,
						]);
				}
			}
			if (t.fn === "today") return { t: "today" };
			return { t: "call", fn: t.fn, args };
		}
		if (t.p === "(") {
			const x = logic();
			if (tokens[k++]?.p !== ")") fail("A bracket is not closed.");
			return x;
		}
		if (t.p === ")") fail("A bracket closes that was not opened.");
		if (t.p === ",") fail("A comma goes between the parts of a function.");
		if (t.op) fail("{0} needs something before it.", [SIGNS[t.op]]);
		if (t.cmp) fail("{0} needs something before it.", [CMP[t.cmp]]);
		if (t.lg) fail('"{0}" joins two conditions.', [t.lg]);
		fail("This part cannot be read.");
	}
	if (!tokens.length) return { error: __("Add a field to start.") };
	try {
		const tree = logic();
		if (k < tokens.length) {
			const t = tokens[k];
			if (t.p === ")") return { error: __("A bracket closes that was not opened.") };
			return { error: __("Put a sign between two parts.") };
		}
		return { tree };
	} catch (e) {
		return { error: e.message };
	}
}

// ---- keeping it as the spec's kinds

/**
 * The tree as new columns of spec part 1. `ctx` = { key, label, fields: {path: field},
 * columns: [{key, label, type, ...kind}], nest }. Gives { columns: [...], error }: the column the
 * person made is last; a nested formula puts the columns that feed it before it.
 */
export function store(tree, ctx, __ = ID) {
	const made = [];
	let n = 0;
	const field = (path) => ctx.fields[path];
	const col = (key) => made.find((c) => c.key === key) || ctx.columns.find((c) => c.key === key);
	const fail = (msg, a) => {
		throw new Error(__(msg, a));
	};
	const name = (node) => words(node, ctx, __);

	function type_of(node) {
		switch (node.t) {
			case "num":
				return "number";
			case "str":
				return "text";
			case "today":
				return "date";
			case "field":
				return type_of_field(field(node.path));
			case "col":
				return col(node.key)?.type || null;
			case "bin":
				return "number";
			case "cmp":
			case "logic":
				return "bool";
			case "call":
				if (node.fn === "days_between") return "number";
				if (node.fn === "first_set") return type_of(node.args[0]);
				if (node.fn === "if") {
					const outs = branches(node).outs;
					return outs.every((o) => o.t === "num") ? "number" : "text";
				}
				return "text";
		}
		return null;
	}
	function branches(node) {
		const a = node.args;
		const pairs = [];
		for (let k = 0; k + 1 < a.length; k += 2) pairs.push([a[k], a[k + 1]]);
		const otherwise = a.length % 2 ? a[a.length - 1] : null;
		return {
			pairs,
			otherwise,
			outs: [...pairs.map((p) => p[1]), ...(otherwise ? [otherwise] : [])],
		};
	}
	const is_path = (node) => node.t === "field" || node.t === "col";
	const path_of = (node) => (node.t === "field" ? node.path : node.key);

	// a part that must be a path: a field, a column, or (nest) a column made for it
	function as_path(node, depth, why) {
		if (is_path(node)) return path_of(node);
		if (!ctx.nest)
			fail("{0}: make {1} a column of its own first, then use that column here.", [
				why,
				name(node),
			]);
		if (depth >= MAX_DEPTH) fail("A formula goes {0} functions deep at most.", [MAX_DEPTH]);
		return kind(node, depth + 1, true).key;
	}

	function kind(node, depth, inner = false) {
		const key = inner ? `${ctx.key}_${++n}` : ctx.key;
		const label = inner ? __("{0}, part {1}", [ctx.label, n]) : ctx.label;
		const out = { key, label, ...(inner ? { part_of: ctx.key } : {}) };
		if (node.t === "call" && node.fn === "days_between") {
			if (node.args.length !== 2) fail("Days between takes two dates: from, then to.");
			out.days_between = node.args.map((a) => {
				if (a.t === "today") return { today: true };
				if (is_path(a) && type_of(a) !== "date")
					fail("Days between: {0} is not a date.", [name(a)]);
				if (!is_path(a) && type_of(a) !== "date")
					fail("Days between: {0} does not give a date.", [name(a)]);
				return as_path(a, depth, __("Days between takes a date field"));
			});
			if (out.days_between.every((d) => d.today))
				fail("Days between: from and to are both today.");
			out.type = "number";
		} else if (node.t === "call" && node.fn === "first_set") {
			const a = [...node.args];
			let otherwise;
			if (a.length > 1 && (a[a.length - 1].t === "str" || a[a.length - 1].t === "num"))
				otherwise = a.pop();
			if (!a.length || a.length > 5) fail("First set takes one to five fields.");
			const types = a.map(type_of);
			const kinds = new Set(types);
			if (kinds.size > 1) {
				const k2 = types.findIndex((t) => t !== types[0]);
				fail("First set: {0} holds {1} and {2} {3}.", [
					name(a[0]),
					__(
						types[0] === "date"
							? "a date"
							: types[0] === "number"
							? "a number"
							: "text"
					),
					name(a[k2]),
					__(
						types[k2] === "date"
							? "a date"
							: types[k2] === "number"
							? "a number"
							: "text"
					),
				]);
			}
			out.first_set = a.map((x) => as_path(x, depth, __("First set takes fields")));
			if (otherwise) {
				const want = types[0];
				const got = otherwise.t === "num" ? "number" : "text";
				if (want === "date" && got === "text" && !/^\d{4}-\d\d-\d\d$/.test(otherwise.v))
					fail("First set: the last value is text and the fields are dates.");
				if (want !== "date" && got !== want)
					fail("First set: the last value is {0} and the fields hold {1}.", [
						__(got === "number" ? "a number" : "text"),
						__(want === "number" ? "numbers" : "text"),
					]);
				out.else = otherwise.v;
			}
			out.type = types[0];
		} else if (node.t === "call" && ["first_word", "lower", "upper"].includes(node.fn)) {
			// lower(first_word(x)) is one text column: its take and its case
			let x = node;
			const parts = {};
			while (x.t === "call" && ["first_word", "lower", "upper"].includes(x.fn)) {
				if (x.args.length !== 1) fail("{0} takes one text.", [FUNCTIONS[x.fn].label]);
				if (x.fn === "first_word") parts.take = "first_word";
				else if (!parts.case) parts.case = x.fn;
				x = x.args[0];
			}
			if (type_of(x) !== "text")
				fail("{0}: {1} is not text.", [FUNCTIONS[node.fn].label, name(x)]);
			out.text = as_path(x, depth, __("A text function takes a text field"));
			Object.assign(out, parts);
			out.type = "text";
		} else if (node.t === "call" && node.fn === "if") {
			if (node.args.length < 2) fail("If takes a condition and what it gives.");
			const { pairs, otherwise, outs } = branches(node);
			for (const o of outs) {
				if (o.t !== "str" && o.t !== "num")
					fail(
						"If: each branch gives a word or a number. {0} is not one: the spec's if cannot give a field's value.",
						[name(o)]
					);
			}
			const types = new Set(outs.map((o) => o.t));
			if (types.size > 1) fail("If: the branches give text and a number.");
			out.if = pairs.map(([c, then]) => ({ when: when_of(c, depth), then: then.v }));
			if (otherwise) out.else = otherwise.v;
			out.type = types.has("num") ? "number" : "text";
		} else if (node.t === "bin") {
			const refs = [];
			const { text } = arith(node, depth, refs);
			if (!refs.length)
				fail("A formula needs a field: {0} is the same on every row.", [name(node)]);
			out.arithmetic = text;
			out.type = "number";
		} else if (is_path(node)) {
			fail("That is {0} itself: show it in Columns, no formula is needed.", [name(node)]);
		} else if (node.t === "num" || node.t === "str") {
			fail("A formula needs a field: {0} is the same on every row.", [name(node)]);
		} else if (node.t === "cmp" || node.t === "logic") {
			fail(
				'A condition alone is yes or no: put it in an if, as if (condition, "Yes", "No"), or use it as a filter.'
			);
		} else if (node.t === "today") {
			fail("Today is the same on every row: use it in days between.");
		} else fail("This part cannot be read.");
		made.push(out);
		return out;
	}

	// + and − of amounts need one currency (standard 4); × and ÷ by a plain number keep it, and
	// a ratio of two amounts is a plain number. Gives the text kept and the currencies it is in.
	function arith(node, depth, refs) {
		if (node.t === "num") return { text: String(node.v), cur: new Map() };
		if (node.t === "bin") {
			const plus = node.op === "+" || node.op === "-";
			const a = arith(node.a, depth, refs);
			const b = arith(node.b, depth, refs);
			const wrap = (s, side) =>
				side.t === "bin" && (side.op === "+" || side.op === "-") && !plus ? `(${s})` : s;
			const text = `${wrap(a.text, node.a)} ${node.op} ${wrap(b.text, node.b)}`;
			if (!plus)
				return {
					text,
					cur: a.cur.size && b.cur.size ? new Map() : a.cur.size ? a.cur : b.cur,
				};
			const cur = new Map([...a.cur, ...b.cur]);
			if (cur.size > 1) {
				const [x, y] = [...cur.values()];
				fail("Adds amounts of two currencies: {0} is in {1}, {2} in {3}.", [
					x.label,
					x.words,
					y.label,
					y.words,
				]);
			}
			return { text, cur };
		}
		if (type_of(node) !== "number") fail("{0} is not a number.", [name(node)]);
		const path = as_path(node, depth, __("A sum takes number fields"));
		refs.push(path);
		const fl = field(path);
		const cur = new Map();
		if (fl?.fieldtype === "Currency" && fl.currency)
			cur.set(fl.currency, {
				label: fl.label,
				words:
					fl.currency === "company" ? __("the company's") : __("the order's currency"),
			});
		return { text: `{${path}}`, cur };
	}

	// an if's condition as a filter list (v1's leaves; "or" is an any, as spec part 2)
	function when_of(c, depth) {
		if (c.t === "logic") {
			const leaves = c.items.map((x) => when_of(x, depth));
			if (c.op === "and") return leaves.flat();
			return [{ any: leaves.map((l) => (l.length === 1 ? l[0] : { all: l })) }];
		}
		if (c.t !== "cmp")
			fail('If: {0} is not a condition. Compare it, as {0} = "…".', [name(c)]);
		let { a, b, op } = c;
		const lit = (x) => x.t === "str" || x.t === "num";
		if (lit(a) && !lit(b)) {
			[a, b] = [b, a];
			op = { ">": "<", "<": ">", ">=": "<=", "<=": ">=" }[op] || op;
		}
		if (!lit(b))
			fail(
				"If: a condition compares a field with a value. {0} {1} {2} compares two fields: make the difference a column first.",
				[name(a), CMP[op], name(b)]
			);
		if (lit(a)) fail("If: the condition {0} has no field.", [name(c)]);
		const path = as_path(a, depth, __("A condition compares a field"));
		return [[path, op, b.v]];
	}

	try {
		const last = kind(tree, 1);
		return { columns: made, column: last, error: "" };
	} catch (e) {
		return { columns: [], column: null, error: e.message };
	}
}

// ---- reading back

/** A part of the tree in words, as the chips read: "Customer › Territory = India". */
export function words(node, ctx, __ = ID) {
	const lab = (path) =>
		ctx.fields[path]?.label || ctx.columns?.find((c) => c.key === path)?.label || path;
	switch (node.t) {
		case "num":
			return String(node.v);
		case "str":
			return `"${node.v}"`;
		case "today":
			return __("today");
		case "field":
			return lab(node.path);
		case "col":
			return lab(node.key);
		case "bin":
			return `${words(node.a, ctx, __)} ${SIGNS[node.op]} ${words(node.b, ctx, __)}`;
		case "cmp":
			return `${words(node.a, ctx, __)} ${CMP[node.op]} ${words(node.b, ctx, __)}`;
		case "logic":
			return node.items.map((x) => words(x, ctx, __)).join(` ${node.op} `);
		case "call":
			return `${FUNCTIONS[node.fn].label} (${node.args
				.map((a) => words(a, ctx, __))
				.join(", ")})`;
	}
	return "";
}

/**
 * A kept column back as chips, so the box reopens on what is kept (A1). The columns that are
 * `part_of` it are put back in place; any other column stays a chip of its own.
 */
export function tokens_of(column, columns) {
	const by = (key) => columns.find((c) => c.key === key);
	const ref = (path) => {
		const c = by(path);
		if (c && c.part_of && c.part_of === column.key) return tokens_of(c, columns);
		return c ? [{ c: path }] : [{ f: path }];
	};
	const lit = (v) => (typeof v === "number" ? { n: String(v) } : { s: v });
	const call = (fn, parts) => {
		const out = [{ fn }, { p: "(" }];
		parts.forEach((p, k) => {
			if (k) out.push({ p: "," });
			out.push(...p);
		});
		out.push({ p: ")" });
		return out;
	};
	const leaf = (l) => {
		if (Array.isArray(l)) return [...ref(l[0]), { cmp: l[1] }, lit(l[2])];
		if (l.any) return join(l.any, "or");
		if (l.all) return join(l.all, "and");
		return [];
	};
	const join = (list, lg) => {
		const out = [];
		list.forEach((l, k) => {
			if (k) out.push({ lg });
			const t = leaf(l);
			const bracket = !Array.isArray(l) && list.length > 1;
			out.push(...(bracket ? [{ p: "(" }, ...t, { p: ")" }] : t));
		});
		return out;
	};
	if (column.days_between)
		return call(
			"days_between",
			column.days_between.map((d) =>
				d.today ? [{ fn: "today" }, { p: "(" }, { p: ")" }] : ref(d)
			)
		);
	if (column.first_set)
		return call("first_set", [
			...column.first_set.map(ref),
			...(column.else !== undefined ? [[lit(column.else)]] : []),
		]);
	if (column.text) {
		let t = ref(column.text);
		if (column.take === "first_word") t = call("first_word", [t]);
		if (column.case) t = call(column.case, [t]);
		return t;
	}
	if (column.if)
		return call("if", [
			...column.if.flatMap((b) => [join(b.when, "and"), [lit(b.then)]]),
			...(column.else !== undefined ? [[lit(column.else)]] : []),
		]);
	if (column.arithmetic) {
		const out = [];
		for (const m of column.arithmetic.matchAll(/\{([^}]+)\}|(\d+(?:\.\d+)?)|([-+*/()])/g)) {
			if (m[1]) out.push(...ref(m[1]));
			else if (m[2]) out.push({ n: m[2] });
			else if ("()".includes(m[3])) out.push({ p: m[3] });
			else out.push({ op: m[3] });
		}
		return out;
	}
	return [];
}

/** What a kept column gives, short, as an item's grey value (grammar I2). */
export function summary(column, ctx, __ = ID) {
	const lab = (p) =>
		(ctx.fields[p]?.label || ctx.columns.find((c) => c.key === p)?.label || p)
			.split(" › ")
			.pop();
	if (column.days_between)
		return __(
			"{0} to {1}",
			column.days_between.map((d) => (d.today ? __("today") : lab(d)))
		);
	if (column.first_set)
		return (
			column.first_set.map(lab).join(__(", else ")) +
			(column.else !== undefined ? __(", else {0}", [column.else]) : "")
		);
	if (column.text)
		return [
			column.take === "first_word"
				? __("first word of {0}", [lab(column.text)])
				: lab(column.text),
			column.case,
		]
			.filter(Boolean)
			.join(", ");
	if (column.if)
		return [...column.if.map((b) => b.then), column.else]
			.filter((x) => x !== undefined)
			.join(__(" or "));
	if (column.arithmetic)
		return column.arithmetic
			.replace(/\{([^}]+)\}/g, (_, p) => lab(p))
			.replace(/ - /g, " − ")
			.replace(/ \* /g, " × ")
			.replace(/ \/ /g, " ÷ ");
	return "";
}

/** In words, how the box's formula is kept: one column, or several that feed each other. */
export function kept_words(columns, __ = ID) {
	const KIND = (c) =>
		c.if
			? "if"
			: c.days_between
			? "days between"
			: c.first_set
			? "first set"
			: c.text
			? "text"
			: "arithmetic";
	if (columns.length === 1) return __("Kept as one column: {0}", [__(KIND(columns[0]))]);
	return __("Kept as {0} columns, each feeding the next: {1}", [
		columns.length,
		columns.map((c) => `${__(KIND(c))}`).join(" → "),
	]);
}

// ---- working it out on a row, from what is kept

export const TODAY = "2026-11-29";
const day = (v) => Math.round(new Date(v + "T00:00:00Z").getTime() / 864e5);
const is_empty = (v, type) =>
	v === null || v === undefined || v === "" || (type === "number" && v === 0);

/** The value of `key` on a row: a field of the row, or a kept column worked out from its kind. */
export function value_of(key, row, columns, fields) {
	const c = columns.find((x) => x.key === key);
	if (!c) return row[key] ?? null;
	const v = (p) => value_of(p, row, columns, fields);
	if (c.days_between) {
		const [a, b] = c.days_between.map((d) => (d.today ? TODAY : v(d)));
		return a && b ? day(b) - day(a) : null;
	}
	if (c.first_set) {
		for (const p of c.first_set) {
			const x = v(p);
			if (!is_empty(x, c.type)) return x;
		}
		return c.else ?? null;
	}
	if (c.text) {
		let x = String(v(c.text) ?? "").trim();
		if (c.take === "first_word") x = x.split(/\s+/)[0] || "";
		if (c.case === "lower") x = x.toLowerCase();
		if (c.case === "upper") x = x.toUpperCase();
		return x || null;
	}
	if (c.if) {
		const hit = c.if.find((b) => matches(b.when, row, columns, fields));
		return hit ? hit.then : c.else ?? null;
	}
	if (c.arithmetic) {
		const expr = c.arithmetic.replace(/\{([^}]+)\}/g, (_, p) => {
			const x = v(p);
			return x === null || x === undefined || x === "" ? "NaN" : `(${Number(x)})`;
		});
		// the kept text holds only numbers, signs and brackets here
		if (!/^[\d\s.()+\-*/NaN]*$/.test(expr)) return null;
		const x = Function(`"use strict"; return (${expr});`)();
		return Number.isFinite(x) ? Math.round(x * 100) / 100 : null;
	}
	return null;
}

export function matches(when, row, columns, fields) {
	return when.every((l) => {
		if (l.any) return l.any.some((x) => matches([x], row, columns, fields));
		if (l.all) return matches(l.all, row, columns, fields);
		const [p, op, want] = l;
		const got = value_of(p, row, columns, fields);
		const n = typeof want === "number";
		const a = n ? Number(got) : got;
		return {
			"=": a == want,
			"!=": a != want,
			">": a > want,
			"<": a < want,
			">=": a >= want,
			"<=": a <= want,
		}[op];
	});
}
