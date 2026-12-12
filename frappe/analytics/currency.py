# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The amounts of one query: no number adds amounts of several currencies.

Before any number is computed, `Amounts` reads the currencies each amount's rows are in and where
each row says its own (a currency field, or the record whose field says it: `company` of
`company.default_currency`), and decides whether a number would add amounts of several currencies.
Such a number is refused, with the ways to read it apart: one number per currency, or each
record's amounts in its own currency. A reader who may not read an amount's currency is told none,
and offered only the ways their permissions allow. An amount kept apart by the record that says its
currency (one number per company) reads them from its number's rows instead (`reads_from_rows`).

It reads its query through a `Context`: the query's plan and four readers, never its values or its
result.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass, field, replace

import frappe
from frappe import _
from frappe.analytics.calculated import is_calculated
from frappe.analytics.links import PARENT, Links
from frappe.analytics.spec import (
	AggregateMetric,
	FieldGroup,
	Filter,
	FormulaMetric,
	Spec,
	dump,
	is_currency_code,
)
from frappe.analytics.steps import StepSource, column_name
from frappe.analytics.terms import MAX_ROWS
from frappe.utils import comma_and

# why a number is refused (`Amounts.refuse`): it adds amounts of several currencies; the user may not
# read which currency some of them are in; it ranks such amounts against each other
READ, UNREAD, RANKS = "read", "unread", "ranks"
# a way's `leads_to` names at most this many records
MAX_NAMED = 3


@dataclass(frozen=True, slots=True)
class Way:
	"""One way to read a refused number's amounts apart: the query's spec read that way, and the
	steps it reads, with the groups it adds."""

	way: str
	label: str
	leads_to: str
	changes: str
	spec: Spec
	steps: dict
	groups: tuple[str, ...]


def without_other(changes: str) -> str:
	"""A way's changes, when the grouping it adds takes away the rest as one row, which takes one
	grouping (critic 5 C-11): said, so it does not go silently."""
	return _("{0}, and shows no Other: the rest as Other takes one grouping").format(changes)


def currency_head(path: str) -> str:
	"""The part of a currency path a row holds: the currency itself (`currency`), or the record
	whose field says it (`company` of `company.default_currency`, `parent.company` of a child's)."""
	return path.rsplit(".", 1)[0] if "." in path else path


def head_term(links: Links, head: str):
	"""The term of a currency path's head on the query `links` joins, with no check of the field:
	its values are only ever counted, never returned (`Amounts.unread_currencies`)."""
	*hops, fieldname = head.split(".")
	table, _doctype = links.table_of(hops)
	return table[fieldname]


def keeps_apart(path: str | None, keys) -> str | None:
	"""The group among `keys` that keeps an amount's currencies apart: its path itself, or the
	record whose field says it (`company` of `company.default_currency`). None when no group does."""
	if not path:
		return None
	return next((k for k in (path, currency_head(path)) if k in keys), None)


def amount_head(fields, path: str | None) -> str | None:
	"""The Link on an amount's currency path whose record says its currency (`company`), which
	"in each company's currency" groups by. None when the document of the amount's `fields` says
	it: its own currency field, or its parent's."""
	if not path or "." not in path:
		return None
	head = currency_head(path)
	owns = {f.rpartition(".")[0] for f in fields}
	return None if head in {*owns, PARENT} | {f"{o}.{PARENT}" for o in owns} else head


def currency_symbols(currencies) -> dict:
	"""Each currency's symbol, as a person reads it; the codes when two share a symbol."""
	symbols = {c: frappe.db.get_value("Currency", c, "symbol", cache=True) or c for c in currencies}
	if len(set(symbols.values())) < len(symbols):
		return {c: c for c in currencies}
	return symbols


def swap_fields(metric, swaps: dict):
	"""A spec's metric with the field of each aggregate named in `swaps` (by id) swapped."""
	if isinstance(metric, AggregateMetric) and metric.key in swaps:
		return replace(metric, field=swaps[metric.key])
	if isinstance(metric, FormulaMetric) and swaps:
		return replace(metric, parts=tuple(swap_fields(p, swaps) for p in metric.parts))
	return metric


def currency_columns(
	links: Links,
	columns: list[dict],
	shown: Collection[str],
	derived: dict | None = None,
	said: dict | None = None,
) -> list[str]:
	"""Name on each Currency column of the source's own and linked fields, and of its new columns,
	the field its amounts' currency is read from, as `currency_field`, so a USD invoice prints "$" on an INR
	site. Returns those of the fields that are not in `shown`, for the caller to select beside the
	columns. `said` names, by column, the currency a value says of its field (`metric.currency`)."""
	extra = []
	for column in columns:
		if column["fieldtype"] != "Currency" or column.get("related"):
			continue
		path = links.amount_currency_path(column["name"], derived or {}, (said or {}).get(column["name"]))
		if is_currency_code(path):
			column["currency"] = path
		elif path and links.can_read(path):
			column["currency_field"] = path
			if path not in shown and path not in extra:
				extra.append(path)
		elif path:
			# each amount is in its own currency, which the user may not read: none adds up to another
			column["currency_unread"] = True
	return extra


@dataclass(frozen=True, slots=True)
class Context:
	"""What `Amounts` reads of its query: the plan, and four readers of its sources."""

	# the metrics the spec asks for, and every metric resolved (a formula's parts too), by id
	requested: list
	metrics: dict
	# a formula's parts, resolved
	parts_of: Callable
	group_keys: list
	order_by: tuple
	# the orders that pick which rows a limit keeps (`Spec.rank_by`, else `order_by`)
	rank_by: tuple
	limit: int | None
	interval: str | None
	# the spec as it is saved: a way is made of it
	stored: Spec
	steps: dict
	derived: dict
	# a metric's `DocTypeRead`
	read: Callable
	# a metric on a step: the step's source and the filters on its rows
	step_plan: Callable
	# the period and the groups a DocType metric is read by, made by a query's terms
	groups: Callable
	# an earlier step's result, by its name
	load_step: Callable


@dataclass(slots=True)
class Amounts:
	"""The currencies of one query's amounts, read by `read_currencies` and `keep_apart` before any
	number is computed. An amount read from its rows (`from_rows`) has its currencies when its
	number is computed (`read_from_rows`), and `group_apart` runs again after; then they are only
	read."""

	c: Context
	# a Currency amount's currencies, by its id
	currencies: dict = field(default_factory=dict)
	# where each row of an amount says its currency (`terms.currency_path`), read or not; on an
	# earlier step, its column that says it, or that names the record whose currency it is
	amount_paths: dict = field(default_factory=dict)
	# the amounts whose path on a step names a record, not a currency (`currency_by`)
	head_paths: set = field(default_factory=set)
	# each value of an amount's path's head (`currency_head`) and the currency it says, when read
	head_currencies: dict = field(default_factory=dict)
	# Currency metrics whose currency field the user may not read: no currency is said
	currency_unread: set = field(default_factory=set)
	# the currencies of amounts the user may not read the currency of: only ever counted
	unread_by: dict = field(default_factory=dict)
	# the spec's groups that keep apart the currencies of an amount that spans several: its path,
	# or the record that says it. Within each currency a number is ranked, limited and shared
	currency_groups: tuple = ()
	# the groups the spec keeps an amount's currencies apart by, also where its rows hold one
	# currency: a screen leaves such a group out of a name when it holds one value
	apart_groups: set = field(default_factory=set)
	# a group by the record that says the currency is ranked and shared by that currency
	group_currencies: dict = field(default_factory=dict)
	# a number would add amounts of several currencies: why, by the id of the metric refused
	refusals: dict = field(default_factory=dict)
	# the amounts whose currencies are read from the rows their number groups (`from_rows`), by
	# id: their path
	from_rows: dict = field(default_factory=dict)
	ways: tuple = ()

	def read_currencies(self):
		"""The currencies of every amount, before any number is computed: a step refused for adding
		amounts of several currencies refuses what reads it, and a formula adds no amounts of
		different currencies the user may not read."""
		for metric in self.c.metrics.values():
			if isinstance(metric, AggregateMetric):
				if metric.step and (source := self.c.step_plan(metric)[0]).result.get("refused"):
					self.refuse(metric, source)
				self.resolve_currency(metric)
		for metric in self.c.metrics.values():
			if isinstance(metric, FormulaMetric):
				self.refuse_unread_mix(metric)

	def keep_apart(self):
		"""Which of the spec's groups keep the amounts' currencies apart, then the numbers refused:
		ranked or shared across currencies the user may not read, or adding amounts that no group
		keeps apart (`one_group_keeps_all_apart`)."""
		self.group_apart()
		self.refuse_unread_across()
		for metric in self.c.requested:
			if not self.one_group_keeps_all_apart(metric):
				self.refuse(metric, READ)
		if self.refusals and self.from_rows:
			# no number is computed: the columns of a refused result say the currencies read first
			for metric in [m for m in self.c.requested if m.key in self.from_rows]:
				del self.from_rows[metric.key]
				self.scan_currencies(metric, self.c.read(metric), self.amount_paths[metric.key])
			self.group_apart()

	def group_apart(self):
		"""The groups that keep apart an amount's currencies, and each group's currencies: read again
		once the amounts read from their rows (`from_rows`) are computed."""
		found, apart = {}, set()
		for m in self.c.requested:
			for p in self.leaf_parts(m):
				if not (key := keeps_apart(self.amount_paths.get(p.key), self.c.group_keys)):
					continue
				apart.add(key)
				if len(self.currencies.get(p.key) or self.unread_by.get(p.key) or ()) > 1:
					found.setdefault(key, {}).update(self.head_currencies.get(p.key) or {})
		self.currency_groups = tuple(k for k in self.c.group_keys if k in found)
		self.apart_groups = apart
		self.group_currencies = found

	def one_group_keeps_all_apart(self, metric) -> bool:
		"""The rule that lets a number of amounts in several currencies stand: each row of it is in
		one currency. An amount in several currencies needs a group of the spec that keeps them
		apart, by the currency itself or by the record that says it (one number per company); a
		formula's amounts are each in one currency on a row only when one such group keeps them
		all apart."""
		keys = {
			keeps_apart(self.amount_paths.get(p.key), self.c.group_keys) for p in self.mixed_leaves(metric)
		}
		return None not in keys and not (isinstance(metric, FormulaMetric) and len(keys) > 1)

	def currencies_of(self, metric) -> set[str] | None:
		"""The currencies a Currency metric's rows are in; None when its source does not say (a
		formula: its parts')."""
		if isinstance(metric, FormulaMetric):
			out = None
			for part in self.c.parts_of(metric):
				part_currencies = self.currencies_of(part)
				if part_currencies is not None:
					out = (out or set()) | part_currencies
			return out
		return self.currencies.get(metric.key)

	def in_site_currency(self, metric) -> bool:
		"""Whether an amount that no field or spec says the currency of reads a Currency field whose
		options say nothing, which Desk prints in the site's currency
		(`frappe.model.meta.get_field_currency`). Any other such amount, a Float shown as an
		amount, a new column or a formula of plain numbers, is in a currency no one knows."""
		for part in self.leaf_parts(metric):
			if part.step or not part.field or part.field in self.c.derived:
				continue
			links = self.c.read(part).links
			if links.fieldtype_of(part.field, {}) == "Currency" and not links.currency_path_of(
				part.field, {}
			):
				return True
		return False

	def currency_unknown(self, metric) -> bool:
		"""Whether some of a metric's amounts are in a currency the user may not read."""
		if isinstance(metric, FormulaMetric):
			return any(self.currency_unknown(part) for part in self.c.parts_of(metric))
		return metric.key in self.currency_unread

	def refuse_unread_mix(self, formula):
		"""A formula adds no amounts in different currencies, also when the user may not read
		which currency some of them are in."""
		if not self.currency_unknown(formula):
			return
		seen, unknown = set(), False
		for part in self.leaf_parts(formula):
			if part.key in self.unread_by:
				seen |= self.unread_by[part.key]
			elif part.key in self.currency_unread:
				unknown = True
			else:
				seen |= self.currencies.get(part.key) or set()
		if len(seen) > 1 or (unknown and seen):
			self.refuse(formula, UNREAD)

	def unread_currencies_of(self, metric) -> set[str]:
		"""The currencies of a metric's amounts that the user may not read the currency of."""
		return set().union(*(self.unread_by.get(p.key, ()) for p in self.leaf_parts(metric)))

	def leaf_parts(self, metric) -> list:
		if isinstance(metric, FormulaMetric):
			return [leaf for part in self.c.parts_of(metric) for leaf in self.leaf_parts(part)]
		return [metric]

	def refuse(self, metric, why):
		"""Note that `metric` would add amounts of several currencies: the result is refused
		(`refusal`), and no number is computed."""
		self.refusals.setdefault(metric.key, why)

	def refuse_unread_across(self):
		"""Numbers each in one currency the user may not read, of several currencies, are not ranked
		against each other or added into a share's total, unless a group keeps them apart."""
		ranked = {o.by for o in self.c.rank_by} if self.c.limit else set()
		for metric in self.c.requested:
			if len(self.unread_currencies_of(metric)) < 2 or self.kept_apart(metric):
				continue
			if metric.key in ranked:
				self.refuse(metric, RANKS)
			# a running total along time adds within each group; one along the rows adds across them
			elif metric.show_as == "share_of_total" or (
				metric.show_as == "running_total" and not self.c.interval
			):
				self.refuse(metric, UNREAD)

	def is_mixed(self, metric) -> bool:
		# whatever a formula prints as, a part of ₹ and a part of $ are not added, divided or compared
		currencies = self.currencies_of(metric)
		return bool(currencies and len(currencies) > 1)

	def currency_leaves(self, metric) -> list:
		"""A metric's amounts that say their currencies."""
		return [p for p in self.leaf_parts(metric) if p.format == "currency" and self.currencies.get(p.key)]

	def mixed_leaves(self, metric) -> list:
		"""The amounts of a metric that span currencies: each such amount, or every amount of a
		formula whose amounts are in different currencies."""
		leaves = self.currency_leaves(metric)
		if self.is_mixed(metric) and isinstance(metric, FormulaMetric):
			return leaves
		return [p for p in leaves if len(self.currencies[p.key]) > 1]

	def kept_apart(self, metric) -> bool:
		"""Whether the spec's groups keep apart the currencies of every amount of a metric."""
		return all(
			keeps_apart(self.amount_paths.get(p.key), self.c.group_keys)
			for p in self.leaf_parts(metric)
			if p.format == "currency"
		)

	def refusal(self, with_ways: bool = True) -> dict:
		"""What a refused result says, and its ways: each a whole spec that reads the amounts apart,
		what it leads to and what it changes. A reader who may not read an amount's currency is
		told no currency, and offered only the ways their permissions allow. Without `with_ways`,
		for a query no person reads, none: its spec can hold the engine's own conditions."""
		metrics = [
			m
			for m in self.c.requested
			if m.key in self.refusals or any(p.key in self.refusals for p in self.leaf_parts(m))
		]
		whys = set(self.refusals.values())
		sources = {w for w in whys if isinstance(w, StepSource)}
		if sources:
			# an earlier step is refused: its ways, with each later step grouped by what they add
			source = next(iter(sources))
			one = len({s.name for s in sources}) == 1 and whys == sources
			self.ways = self.step_ways(source) if one and with_ways else ()
			out = {**source.result["refused"], "metrics": [m.key for m in metrics]}
			out["ways"] = [self.dump_way(w) for w in self.ways]
			return out
		unread = bool(whys & {UNREAD, RANKS}) or any(self.currency_unknown(m) for m in metrics)
		self.ways = self.currency_ways(metrics, unread) if with_ways else ()
		label = metrics[0].label if len(metrics) == 1 else comma_and([m.label for m in metrics], False)
		out = {"reason": "several_currencies", "metrics": [m.key for m in metrics]}
		one = len(metrics) == 1
		if RANKS in whys:
			out["says"] = (
				_(
					"{0} ranks amounts in more than one currency, and you may not read the field that says which."
				)
				if one
				else _(
					"{0} rank amounts in more than one currency, and you may not read the field that says which."
				)
			).format(label)
		elif unread:
			out["says"] = (
				_(
					"{0} adds amounts in more than one currency, and you may not read the field that says which."
				)
				if one
				else _(
					"{0} add amounts in more than one currency, and you may not read the field that says which."
				)
			).format(label)
		else:
			currencies = sorted(set().union(*(self.currencies_of(m) or () for m in metrics)))
			symbols = currency_symbols(currencies)
			out["says"] = (_("{0} adds amounts in {1}.") if one else _("{0} add amounts in {1}.")).format(
				label, comma_and([symbols[c] for c in currencies], False)
			)
			out["currencies"] = currencies
			if not self.ways:
				out["says"] += " " + self.filter_hint(metrics)
		out["ways"] = [self.dump_way(w) for w in self.ways]
		return out

	def filter_hint(self, metrics) -> str:
		"""What to do when no way applies: filter to one record that says the currency, or to one."""
		for metric in metrics:
			for p in self.mixed_leaves(metric):
				if not p.step and (head := amount_head(self.fields_of(p), self.amount_paths.get(p.key))):
					label = self.c.read(p).links.column(head)["label"]
					return _("Filter to one {0} or one currency.").format(label.lower())
		return _("Filter to one currency.")

	def currency_ways(self, metrics, unread: bool) -> tuple:
		"""The ways to read the amounts of `metrics` apart (`per_currency_way`, `per_record_way`),
		each offered only when it applies to every amount and every metric can be grouped by it."""
		need = []
		for metric in metrics:
			for p in self.leaf_parts(metric):
				if p.format == "currency" and not keeps_apart(
					self.amount_paths.get(p.key), self.c.group_keys
				):
					if p not in need:
						need.append(p)
		if any(p.key not in self.amount_paths for p in need):
			# an amount whose rows do not say their currency cannot be read apart
			return ()
		ways = (self.per_currency_way(metrics, need, unread), self.per_record_way(metrics, need, unread))
		return tuple(w for w in ways if w)

	def may_read_currencies(self, need, unread: bool) -> bool:
		"""What a reader must read to be offered one number per currency: the field that says each
		amount's currency. A reader who may not read it (`unread`) is offered only the way in each
		record's currency, when they may read that record, and is told no currency there either."""
		return not unread and all(
			p.key not in self.head_paths
			and (p.step or self.c.read(p).links.can_read(self.amount_paths[p.key]))
			for p in need
		)

	def per_currency_way(self, metrics, need, unread: bool) -> Way | None:
		"""One number per currency: grouped by each amount's currency path."""
		paths = list(dict.fromkeys(self.amount_paths[p.key] for p in need))
		if not (
			self.may_read_currencies(need, unread)
			and self.can_group_all(paths)
			and self.one_per_row(metrics, self.amount_paths)
		):
			return None
		currencies = sorted(set().union(*(self.currencies.get(p.key) or () for p in need)))
		symbols = [currency_symbols(currencies)[c] for c in currencies]
		leads_to = (
			_("A number in {0} and a number in {1}").format(*symbols)
			if len(symbols) == 2
			else _("A number in each of {0}").format(comma_and(symbols, False))
		)
		return self.way("per_currency", _("One number per currency"), leads_to, paths, {})

	def per_record_way(self, metrics, need, unread: bool) -> Way | None:
		"""In each record's currency: grouped by the Link on the path whose record says it (a
		Company), an amount in its document's own currency read as its twin `base_` field."""
		heads = [self.head_way(p) for p in need]
		if not need or not all(heads):
			return None
		groups = list(dict.fromkeys(h["head"] for h in heads))
		swaps = {p.key: h["twin"] for p, h in zip(need, heads, strict=True) if h["twin"]}
		by = {p.key: h["head"] for p, h in zip(need, heads, strict=True)}
		if not (self.can_group_all(groups) and self.one_per_row(metrics, by)):
			return None
		first = heads[0]
		# a reader who may not read the head's currency is not told it here either
		if unread or not (need[0].step or self.c.read(need[0]).links.can_read(first["path"])):
			leads_to = _("A number for each {0}").format(first["label"].lower())
		else:
			leads_to = self.head_leads_to(need[0], first)
		label = _("In each {0}'s currency").format(first["label"].lower())
		return self.way("per_company", label, leads_to, groups, swaps)

	def one_per_row(self, metrics, group_of: dict) -> bool:
		"""Whether a way's groups leave each row of every formula in one currency: all its amounts
		grouped by the same path or record (`group_of`, by amount id; kept apart by the spec else)."""
		for metric in metrics:
			if not isinstance(metric, FormulaMetric):
				continue
			keys = {
				group_of.get(p.key) or keeps_apart(self.amount_paths.get(p.key), self.c.group_keys)
				for p in self.currency_leaves(metric)
			}
			if len(keys) > 1:
				return False
		return True

	def head_way(self, metric) -> dict | None:
		"""How an amount is kept apart by the record that says its currency: the Link on its path to
		group by, and its twin `base_` field when its own document says its currency. None when it
		has neither, or the user may not read them."""
		path = self.amount_paths[metric.key]
		if metric.step:
			if metric.key not in self.head_paths:
				return None
			column = self.c.load_step(metric.step).columns[path]
			return {"head": path, "twin": None, "label": column.label or path, "path": path}
		links = self.c.read(metric).links
		twin = None
		head = amount_head(self.fields_of(metric), path)
		if head is None:
			twin = self.twin_of(metric, links)
			if not twin:
				return None
			path = links.currency_path_of(twin, {})
			head = amount_head([twin], path)
			if head is None or not links.can_read(twin):
				return None
		if not links.can_read(head):
			return None
		return {"head": head, "twin": twin, "label": links.column(head)["label"], "path": path}

	def fields_of(self, metric) -> list[str]:
		"""The fields an aggregate's amount is read from: its field, or those of its new column."""
		made = self.c.derived.get(metric.field)
		return list(made.names()) if is_calculated(made) else [metric.field]

	def twin_of(self, metric, links) -> str | None:
		"""An amount's twin in its company's currency: `base_<field>` beside it, as the builder pairs
		them (`currency_twins`). Only an amount the spec itself holds can be swapped for it."""
		field = metric.field
		# a currency the spec says is the amount's own, not its company's
		if (
			not field
			or metric.currency
			or field in self.c.derived
			or metric.key not in self.editable_amounts()
		):
			return None
		prefix, dot, last = field.rpartition(".")
		if last.startswith("base_"):
			return None
		twin = f"{prefix}{dot}base_{last}"
		if not links.has(twin) or links.fieldtype_of(twin, {}) != "Currency":
			return None
		return twin

	def editable_amounts(self) -> set[str]:
		"""The ids of the aggregates the spec holds itself, not through a saved Metric."""
		out = set()
		for m in self.c.stored.metrics:
			if isinstance(m, AggregateMetric):
				out.add(m.key)
			elif isinstance(m, FormulaMetric):
				out |= {p.key for p in m.parts if isinstance(p, AggregateMetric)}
		return out

	def head_leads_to(self, metric, head: dict) -> str:
		""" "Kaveri Traders in ₹, Harbor Supply in $": each record of the head and its currency."""
		of_head = self.head_currencies.get(metric.key)
		if of_head is None:
			read = self.c.read(metric)
			field = head["twin"] or metric.field
			amounts = [Filter(field, "!=", 0)] if metric.aggregate == "sum" else []
			terms = read.new_terms()
			keys = read.query(
				[head_term(terms.links, head["head"])], [*read.filters, *amounts], terms=terms, distinct=True
			)
			of_head = self.currency_by_key(head["path"], keys, read.links)
		symbols = currency_symbols(set(of_head.values()))
		named = [
			_("{0} in {1}").format(name, symbols[currency]) for name, currency in sorted(of_head.items())
		]
		if len(named) > MAX_NAMED:
			named = [*named[:MAX_NAMED], _("{0} more").format(len(named) - MAX_NAMED)]
		return ", ".join(named)

	def can_group_all(self, groups) -> bool:
		return all(
			self.source_has(m, g)
			for m in self.c.metrics.values()
			if isinstance(m, AggregateMetric)
			for g in groups
		)

	def way(self, way: str, label: str, leads_to: str, groups, swaps: dict) -> "Way":
		"""A way as a whole spec: the saved spec grouped also by `groups`, its amounts swapped."""
		spec = self.c.stored
		have = {g.key for g in spec.group_by}
		group_by = (*spec.group_by, *(FieldGroup(g) for g in groups if g not in have))
		metrics = tuple(swap_fields(m, swaps) for m in spec.metrics)
		labels = [self.group_label(g) for g in groups]
		changes = _("Groups by {0}").format(comma_and(labels, False))
		for key, twin in swaps.items():
			metric = self.c.metrics[key]
			links = self.c.read(metric).links
			twin_label, own_label = links.column(twin)["label"], links.column(metric.field)["label"]
			if twin_label == own_label:
				# ERPNext labels an amount and its twin alike: say the twin by what it is in
				changes = _("{0}, and reads {1} in the {2}'s currency").format(
					changes, own_label, labels[0].lower()
				)
			else:
				changes = _("{0}, and reads {1} in place of {2}").format(changes, twin_label, own_label)
		other = spec.other and len(group_by) == len(spec.group_by)
		if spec.other and not other:
			changes = without_other(changes)
		return Way(
			way,
			label,
			leads_to,
			changes,
			replace(spec, group_by=group_by, metrics=metrics, other=other),
			self.c.steps,
			tuple(groups),
		)

	def group_label(self, key: str) -> str:
		for metric in self.c.metrics.values():
			if not isinstance(metric, AggregateMetric) or not self.source_has(metric, key):
				continue
			if metric.step:
				column = self.c.load_step(metric.step).columns[key]
				return column.label or key
			return self.c.read(metric).links.column(key)["path_label"]
		return key

	def step_ways(self, source) -> tuple:
		"""The ways of a refused earlier step, each one press for both steps: the earlier step read
		that way, and this one grouped also by the columns it adds."""
		out = []
		for w in source.ways:
			groups = tuple(column_name(g) for g in w.groups)
			others = [
				m for m in self.c.metrics.values() if isinstance(m, AggregateMetric) and m.step != source.name
			]
			if not all(self.source_has(m, g) for m in others for g in groups):
				continue
			have = {g.key for g in self.c.stored.group_by}
			group_by = (*self.c.stored.group_by, *(FieldGroup(g) for g in groups if g not in have))
			steps = {**w.steps, source.name: w.spec}
			stored = self.c.stored
			other = stored.other and len(group_by) == len(stored.group_by)
			changes = without_other(w.changes) if stored.other and not other else w.changes
			spec = replace(stored, group_by=group_by, other=other)
			out.append(replace(w, changes=changes, spec=spec, steps=steps, groups=groups))
		return tuple(out)

	def dump_way(self, w) -> dict:
		return {
			"way": w.way,
			"label": w.label,
			"leads_to": w.leads_to,
			"changes": w.changes,
			"spec": dump(replace(w.spec, steps=w.steps)),
		}

	def currency_source(self, metric) -> dict:
		"""How each row of an amount kept apart by currency says its currency: the column that holds
		it (`currency_field`), or the column of the record whose currency it is (`currency_by`, each
		of its values and its currency). Empty when no one column says it."""
		out = {}
		for p in self.currency_leaves(metric):
			path = self.amount_paths.get(p.key)
			key = keeps_apart(path, self.c.group_keys)
			if key and key == path and p.key not in self.head_paths:
				mine = {"currency_field": key}
			elif key and key in (path, currency_head(path)) and p.key in self.head_currencies:
				mine = {"currency_by": {"field": key, "currencies": self.head_currencies[p.key]}}
			else:
				return {}
			if not out:
				out = mine
			elif "currency_by" in out and "currency_by" in mine and out["currency_by"]["field"] == key:
				out["currency_by"]["currencies"] = {
					**out["currency_by"]["currencies"],
					**mine["currency_by"]["currencies"],
				}
			elif out != mine:
				return {}
		return out

	def source_has(self, metric, path: str) -> bool:
		if metric.step:
			return path in self.c.load_step(metric.step).columns
		return self.c.read(metric).links.has(path)

	def resolve_currency(self, metric):
		"""The currencies a Currency metric's rows are in, and where each row says its own, before any
		number is computed. Amounts in a currency field the user may not read are added only when
		they are all in one currency, and that currency is not said."""
		if metric.format != "currency" or metric.key in self.currencies or metric.key in self.currency_unread:
			return
		if metric.step:
			source, _on_result = self.c.step_plan(metric)
			parts = [metric.field]
			if metric.field not in source.result_columns:
				from frappe.analytics.datasets import amount_parts, as_it_is, named_currency

				# a saved arithmetic of amounts is in their currency (ticket 220, C1)
				parts = amount_parts(source.result_columns, self.c.derived, metric.field, metric.label)
				if not parts:
					return
				code = named_currency(self.c.derived, metric.field)
				if code and not any(as_it_is(p) in source.columns for p in parts):
					# or in the one it names, its formula's (R479); converted rows are in theirs
					self.currencies[metric.key] = {code}
					return
			inner = source.result_columns[parts[0]]
			if inner.get("currency_unread"):
				if parts[0] in source.unread_mixed:
					# its rows are in several currencies no column says: a number of them adds them
					self.refuse(metric, UNREAD)
					return
				# the step's amounts are in a currency the user may not read: none is said here either
				self.currency_unread.add(metric.key)
				return
			if not (metric.aggregate == "sum" and parts == [metric.field]):
				# a sum of its own field reads its currencies with its filters (`step_currencies`),
				# where only its amounts count; anything else takes what the column lists
				source.ensure_currencies(parts)
			self.currencies[metric.key] = {
				c
				for part in parts
				for c in (
					source.result_columns[part].get("currencies")
					or (
						[source.result_columns[part]["currency"]]
						if source.result_columns[part].get("currency")
						else []
					)
				)
			}
			by_name = {c["name"]: name for name, c in source.result_columns.items()}
			if inner.get("currency_field"):
				# the step's rows are each in one currency: the column that says which, or a path to
				# it through a Link (a Dataset's `company.default_currency`)
				field = inner["currency_field"]
				holder = by_name.get(field) or (field if field.split(".")[0] in source.columns else None)
				self.amount_paths[metric.key] = holder
				if holder and len(self.currencies[metric.key]) != 1:
					# which currencies the rows read are in (a converted step's column says one already)
					self.step_currencies(metric, source, parts, holder)
			elif by := inner.get("currency_by"):
				# or the column of the record whose currency each row is in
				self.amount_paths[metric.key] = by_name.get(by["field"])
				self.head_paths.add(metric.key)
				self.head_currencies[metric.key] = by["currencies"]
			return
		read = self.c.read(metric)
		# or where the spec says it is read, as a Currency field's options would
		path = read.links.amount_currency_path(metric.field, self.c.derived, metric.currency)
		if not path:
			return
		if is_currency_code(path):
			# always in one currency: no row says it, and nothing keeps it apart
			self.currencies[metric.key] = {path}
			return
		self.amount_paths[metric.key] = path
		head = currency_head(path)
		if self.reads_from_rows(metric, read, path, head):
			self.from_rows[metric.key] = path
			return
		self.scan_currencies(metric, read, path)

	def step_currencies(self, metric, source, parts, holder: str):
		"""The currencies of a step's amounts whose rows each say their own, of the rows its number
		reads (its filters, the spec's, its period), as `scan_currencies` reads a DocType's: a
		Dataset filtered to one company is in that company's currency. A path through a Link
		(`company.default_currency`) also gives each record's currency, which a group by the
		record keeps apart."""
		from frappe.analytics.steps import StepQuery

		_source, on_result = self.c.step_plan(metric)
		query = StepQuery(source, self.c.derived, metric)
		# a sum is in the currencies of the amounts it adds: a zero amount adds none
		amounts = (
			[Filter(metric.field, "!=", 0)] if metric.aggregate == "sum" and parts == [metric.field] else []
		)

		def distinct(terms, filters):
			q = query.select(*terms).distinct()
			for condition in query.conditions(filters):
				q = q.where(condition)
			return source.run(q)

		# a step that carries the path as its own column (`company.default_currency`) has no head
		head = currency_head(holder)
		if head.split(".")[0] not in source.columns:
			head = holder
		if head != holder:
			pairs = distinct([query.term(head).as_("h"), query.term(holder).as_("c")], on_result)
			self.head_currencies[metric.key] = {r.h: r.c for r in pairs if r.h is not None and r.c}
		found = distinct([query.term(holder).as_("c")], [*on_result, *amounts])
		read = {r.c for r in found if r.c}
		# it narrows what the step's columns say, when they say any, never widens it
		self.currencies[metric.key] = (
			(self.currencies[metric.key] & read) if self.currencies[metric.key] else read
		)

	def scan_currencies(self, metric, read, path: str):
		"""The currencies of an amount on a DocType, read by a query of their own before its number."""
		head = currency_head(path)
		# a sum is in the currencies of the amounts it adds: a zero amount adds none
		amounts = [Filter(metric.field, "!=", 0)] if metric.aggregate == "sum" else []
		if read.links.can_read(head):
			terms = read.new_terms()
			keys = read.query(
				[head_term(terms.links, head)], [*read.filters, *amounts], terms=terms, distinct=True
			)
			if head != path and keeps_apart(path, self.c.group_keys) == head:
				# kept apart by the head: each row's currency is its head's (`currency_by`), a row of
				# zero amounts too, which adds no currency (critic 6 #41)
				currencies = set(self.currency_by_key(path, keys, read.links).values())
				terms = read.new_terms()
				every = read.query([head_term(terms.links, head)], read.filters, terms=terms, distinct=True)
				of_head = self.currency_by_key(path, every, read.links)
			else:
				of_head, currencies = None, self.doctype_currencies(path, keys, read.links)
			# amounts of several currencies are kept apart by the path, which the user must read
			if len(currencies) < 2 or read.links.can_read(path):
				self.currencies[metric.key] = currencies
				if of_head is not None:
					self.head_currencies[metric.key] = of_head
				return
		currencies = self.unread_currencies(metric, read, path, amounts)
		if currencies is None:
			self.refuse(metric, UNREAD)
			return
		# each number in one currency, which the user may not read: it stands, and no currency is said
		self.currency_unread.add(metric.key)
		self.unread_by[metric.key] = currencies

	def reads_from_rows(self, metric, read, path: str, head: str) -> bool:
		"""Whether an amount kept apart by the record that says its currency (one number per
		company) reads its currencies from the rows its number groups, which name each record:
		then no query of its own reads them first. Not a formula's part: whether a formula adds
		amounts of several currencies is decided before any number is computed."""
		return (
			head != path
			and keeps_apart(path, self.c.group_keys) == head
			and metric in self.c.requested
			and "." not in metric.field
			and metric.field not in self.c.derived
			and read.links.can_read(head)
			and read.links.can_read(path)
			and not any(
				metric in self.leaf_parts(f) for f in self.c.metrics.values() if isinstance(f, FormulaMetric)
			)
		)

	def read_from_rows(self, metric, heads, links, every=()):
		"""The currencies of an amount read from its rows (`reads_from_rows`): those of the records
		its rows with an amount name. Each record its rows name (`every`) says the currency of its
		row, a row of zero amounts too: $ 0, not a 0 of no currency (critic 6 #41)."""
		path = self.from_rows[metric.key]
		of_head = self.currency_by_key(path, sorted(set(heads) | set(every)), links)
		self.currencies[metric.key] = {of_head[h] for h in set(heads) if h in of_head}
		self.head_currencies[metric.key] = of_head

	def unread_currencies(self, metric, read, path, amounts) -> set[str] | None:
		"""The currencies of amounts whose currency field the user may not read, when each number
		the query gives adds amounts of one currency; None when one adds several, or when they
		cannot be counted. The field is
		selected as a term: it is counted here and never returned."""
		terms = read.new_terms()
		fields, group_by, extra_groups = self.c.groups(metric, read, terms)
		try:
			field = head_term(terms.links, currency_head(path))
		except frappe.PermissionError:
			# the path passes a DocType the user may not read, which the framework does not join:
			# its currencies cannot be counted, so no number of them stands
			frappe.clear_last_message()
			return None
		rows = (
			read.query(
				[*fields, field.as_("_head")],
				[*read.filters, *amounts],
				terms=terms,
				group_by=group_by,
				extra_groups=[*extra_groups, field],
			)
			.limit(MAX_ROWS + 1)
			.run(as_dict=True)
		)
		of_head = self.currency_by_key(path, [r["_head"] for r in rows if r["_head"]], read.links)
		by_number = {}
		for r in rows:
			if currency := of_head.get(r["_head"]):
				by_number.setdefault(tuple(v for k, v in r.items() if k != "_head"), set()).add(currency)
		if any(len(c) > 1 for c in by_number.values()):
			return None
		return set().union(*by_number.values())

	def currency_by_key(self, path: str, heads, links) -> dict:
		"""Each value of the path's head (`currency_head`), and the currency it says: `heads` is a
		list of them, or a query that selects them. The currency is read without the linked
		record's permissions, as `frappe.model.meta.get_field_currency` reads it to format an
		amount: it is a currency code of a record the user's own rows name."""
		if isinstance(heads, list) and not heads:
			return {}
		if "." not in path:
			return {h: h for h in heads}
		head, field = path.rsplit(".", 1)
		table = frappe.qb.DocType(links.link_target(head))
		pairs = frappe.qb.from_(table).select(table.name, table[field]).where(table.name.isin(heads))
		return {name: currency for name, currency in pairs.run() if currency}

	def doctype_currencies(self, path: str, keys, links) -> set[str]:
		"""The currencies of the rows `keys` selects (the distinct values of the path's head): the
		field itself, or the currency field of the record it links to, read as the framework's
		formatter reads it, without the record's permissions (it shows only a currency code)."""
		if "." not in path:
			return {c for c in keys.limit(MAX_ROWS + 1).run(pluck=True) if c}
		head, field = path.rsplit(".", 1)
		table = frappe.qb.DocType(links.link_target(head))
		currencies = frappe.qb.from_(table).select(table[field]).distinct().where(table.name.isin(keys))
		return {c for c in currencies.run(pluck=True) if c}

	def currency_of_row(self, row, groups: tuple | None = None) -> tuple:
		"""The currencies of a row, by the groups that keep them apart (or by `groups` of them):
		amounts add up only within one. A record whose currency is not known to the user stands for
		its own."""
		start = 1 if self.c.interval else 0
		return tuple(
			self.group_currencies[k].get(v, v)
			for k in (self.currency_groups if groups is None else groups)
			for v in [row[start + self.c.group_keys.index(k)]]
		)

	def groups_apart(self, metric) -> tuple:
		"""The groups that keep apart the currencies of `metric`'s own amounts: a number is ranked
		against the others of its own currency, whatever currency another value of its row is in.
		Every such group when it has no amount of its own (a count)."""
		keys = {keeps_apart(self.amount_paths.get(p.key), self.c.group_keys) for p in self.leaf_parts(metric)}
		return tuple(k for k in self.currency_groups if k in keys) or self.currency_groups
