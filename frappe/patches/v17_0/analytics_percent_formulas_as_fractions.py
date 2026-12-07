import json
import re

import frappe

# "* 100" as a factor of the whole formula: last, first, or before its one division
_END = re.compile(r"\s*\*\s*100(\.0*)?\s*$")
_START = re.compile(r"^\s*100(\.0*)?\s*\*\s*")
_MIDDLE = re.compile(r"\s*\*\s*100(\.0*)?\s*/")


def execute():
	"""A formula shown as Percent now shows its fraction as a percent (0.2018 reads 20.18%), so one
	that multiplied by 100 itself would read 100 times larger: take its "* 100" out, or, where it is
	not a factor of the whole, divide the whole by 100. A formula of values already in percent
	points keeps its points and is left as it is."""
	formats = {
		name: (json.loads(spec or "{}") or {}).get("format")
		for name, spec in frappe.get_all("Metric", fields=["name", "spec"], as_list=True)
	}
	for doctype, fields in (("Metric", ("spec",)), ("Chart", ("spec", "options"))):
		for row in frappe.get_all(doctype, fields=["name", *fields]):
			changed = {}
			# the Explore panel's formula that keeps no format of its own was guessed Percent from its
			# "* 100": it is changed where the spec's formula of that label was
			labels = set()
			for field in fields:
				value = json.loads(row[field]) if row[field] else None
				if value is not None and convert(value, formats, labels):
					changed[field] = json.dumps(value, indent=1, sort_keys=field == "spec")
			if changed:
				frappe.db.set_value(doctype, row.name, changed, update_modified=False)


def convert(value, formats: dict, labels: set, siblings: dict | None = None) -> bool:
	"""Make each formula shown as Percent in `value` give a fraction, in place: a spec's `formula`,
	or the Explore panel's `tokens`. True when one changed; a spec formula's label is added to
	`labels`. `siblings` are the formats of the values a formula beside them may name."""
	changed = False
	if isinstance(value, dict):
		if isinstance(value.get("formula"), str):
			if value.get("format") == "percent" and not _parts_in_percent(value, formats, siblings or {}):
				text = without_times_100(value["formula"]) or _over_100(value["formula"])
				if text is not None:
					value["formula"], changed = text, True
					labels.add(value.get("label") or FORMULA_LABEL)
		elif value.get("kind") == "formula" and isinstance(value.get("tokens"), list):
			said = value.get("format")
			guessed = not said and (value.get("label") or FORMULA_LABEL) in labels
			named = [t.get("v") for t in value["tokens"] if isinstance(t, dict) and t.get("v")]
			if (said == "percent" or guessed) and not any(
				(siblings or {}).get(v) == "percent" for v in named
			):
				tokens = tokens_without_times_100(value["tokens"]) or _tokens_over_100(value["tokens"])
				if tokens is not None:
					value["tokens"], value["format"], changed = tokens, "percent", True
		for k, v in value.items():
			changed = convert(v, formats, labels, _siblings(k, v, formats) or siblings) or changed
	elif isinstance(value, list):
		for v in value:
			changed = convert(v, formats, labels, siblings) or changed
	return changed


# the label a formula without one is shown under, as the Explore panel names it
FORMULA_LABEL = "Formula"


def _siblings(key, value, formats: dict) -> dict | None:
	"""The formats of a spec's metrics by key, or of an Explore step's numbers by id."""
	if not isinstance(value, list) or key not in ("metrics", "numbers"):
		return None
	out = {}
	for m in value:
		if isinstance(m, dict):
			out[m.get("key") or m.get("id")] = m.get("format") or formats.get(
				m.get("metric") or m.get("name")
			)
	return out


def _parts_in_percent(formula: dict, formats: dict, siblings: dict) -> bool:
	"""Whether the formula names a value in percent points: one shown as Percent, a saved Metric
	that is, or an aggregate of a Percent field."""
	own = set()
	for p in formula.get("parts") or ():
		if not isinstance(p, dict):
			continue
		own.add(p.get("key"))
		if (p.get("format") or formats.get(p.get("metric"))) == "percent" or _of_percent_field(p):
			return True
	# a chart's formula may name the chart's other values
	refs = set(re.findall(r"\{([^}]*)\}", formula["formula"])) - own
	return any(siblings.get(ref) == "percent" for ref in refs)


def _of_percent_field(part: dict) -> bool:
	doctype, field = part.get("doctype"), part.get("field")
	if not doctype or not field or "." in field or not frappe.db.exists("DocType", doctype):
		return False
	df = frappe.get_meta(doctype).get_field(field)
	return bool(df and df.fieldtype == "Percent")


_HUNDRED = re.compile(r"(?<![\w.])100(\.0*)?(?![\w.])")


def _over_100(text: str) -> str | None:
	"""A formula with a 100 that is not a factor of the whole, divided by 100: its figure stays."""
	return f"({text}) / 100" if _HUNDRED.search(re.sub(r"\{[^}]*\}", "x", text)) else None


def _tokens_over_100(tokens: list) -> list | None:
	if not any(isinstance(t, dict) and t.get("n") is not None and float(t["n"]) == 100 for t in tokens):
		return None
	return [{"p": "("}, *tokens, {"p": ")"}, {"op": "/"}, {"n": "100"}]


def _top_level_sum(text: str) -> bool:
	"""Whether the formula adds or takes away outside brackets: then * 100 is not a factor of it."""
	depth = 0
	prev = ""
	for ch in re.sub(r"\{[^}]*\}", "x", text):
		if ch == "(":
			depth += 1
		elif ch == ")":
			depth -= 1
		elif ch in "+-" and depth == 0 and prev not in ("", "*", "/", "(", "^"):
			return True
		if not ch.isspace():
			prev = ch
	return False


def without_times_100(text: str) -> str | None:
	if _top_level_sum(text) or text.count("100") != 1:
		return None
	for pattern, by in ((_END, ""), (_START, ""), (_MIDDLE, " /")):
		if pattern.search(text):
			return pattern.sub(by, text, count=1)
	return None


def tokens_without_times_100(tokens: list) -> list | None:
	def is_100(t):
		return isinstance(t, dict) and t.get("n") is not None and float(t["n"]) == 100

	def op(t, o):
		return isinstance(t, dict) and t.get("op") == o

	depth = 0
	for t in tokens:
		depth += 1 if isinstance(t, dict) and t.get("p") == "(" else 0
		depth -= 1 if isinstance(t, dict) and t.get("p") == ")" else 0
		if depth == 0 and (op(t, "+") or op(t, "-")) and t is not tokens[0]:
			return None
	hundreds = [i for i, t in enumerate(tokens) if is_100(t)]
	if len(hundreds) != 1:
		return None
	i = hundreds[0]
	if i == len(tokens) - 1 and i > 0 and op(tokens[i - 1], "*"):
		return tokens[: i - 1]
	if i == 0 and len(tokens) > 1 and op(tokens[1], "*"):
		return tokens[2:]
	if 0 < i < len(tokens) - 1 and op(tokens[i - 1], "*") and op(tokens[i + 1], "/"):
		return tokens[: i - 1] + tokens[i + 1 :]
	return None
