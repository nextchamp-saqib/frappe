# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Time in the engine, as pure functions: the days a time range covers, a fiscal year, a period's
first and last day (or hour), the periods a series fills, and the buckets that hold fewer days
than their period. None of them reads a query; the fiscal year asks the apps' hook."""

import contextlib
import datetime
import functools

import frappe
from frappe import _
from frappe.analytics.spec import AllOf, AnyOf, DateRange, Filter, RollingRange, TimeRange, periods_back
from frappe.analytics.terms import DESK_INTERVALS, as_json_value
from frappe.utils import add_days, add_to_date, get_datetime, get_last_day, getdate, now_datetime
from frappe.utils.dateutils import get_period_beginning, get_period_ending, get_year_ending, get_year_start

HOUR = datetime.timedelta(hours=1)
# an hour's key in a result, as every database's hour is read back
HOUR_FORMAT = "%Y-%m-%d %H:00:00"
# a time series is filled with empty periods only up to this many rows
MAX_FILLED_ROWS = 5000
# a year before on a week's axis: 52 weeks, so each week keeps its weekday
WEEKS_A_YEAR = 52
MONTHS = {"month": 1, "quarter": 3, "year": 12}
# the fewest days a period of each interval holds: a rolling range this long or longer is read in
# whole periods (`whole_periods`), the same on any day of the year
SHORTEST_DAYS = {"day": 1, "week": 7, "month": 28, "quarter": 89, "year": 365}


@contextlib.contextmanager
def periods_kept():
	"""Inside, each period helper below answers a question once (`kept`): a result asks of its few
	periods again for each of its many rows, and each answer otherwise parses its day again and
	reads the site's first day of the week (measured on 124,618 rows: most of a 95 s run). Kept for
	one run only, so a change of the week's first day reads from the next."""
	if getattr(frappe.local, "analytics_periods", None) is not None:
		yield
		return
	frappe.local.analytics_periods = {}
	try:
		yield
	finally:
		frappe.local.analytics_periods = None


def kept(function):
	"""`function`'s answers, kept inside `periods_kept`."""

	@functools.wraps(function)
	def wrapper(*args):
		answers = getattr(frappe.local, "analytics_periods", None)
		if answers is None:
			return function(*args)
		key = (function.__name__, *args)
		try:
			return answers[key]
		except KeyError:
			pass
		except TypeError:
			# a value that cannot be a key: asked anew
			return function(*args)
		answers[key] = answer = function(*args)
		return answer

	return wrapper


def range_bounds(r: TimeRange | None, filters=(), interval: str | None = None):
	"""The first and last day a time range covers; an open end is None. The range alone says them:
	a query's interval only makes buckets in them, and a bucket they cut is partial
	(`partial_periods`). A range of hours covers datetimes: from the start of its first hour to now.
	A rolling range runs from the day `last` units before today ("last 30 days": today and the 30
	days before it, as Desk's timespan); with `periods: "to_date"`, from the start of the unit's
	period `last` - 1 periods before this one ("last 3 months to date": from the first of the month
	two months back); with `periods: "complete"`, the `last` whole periods before the running one
	("last 12 full months" on 8 Dec: 1 Dec to 30 Nov). A fiscal year is the one `fiscal_year` reads
	for the `filters`.

	Read by an `interval` of days or longer, a rolling range at least one such period long starts
	at the start of the period its first day falls in (ticket 221): "last 3 months" by month on 8
	Dec reads 1 Sep to today, three whole months and the running one, so no period on the axis
	holds only some of its days. A shorter one ("last 7 days" by month) keeps its first day, and
	its period says it is cut (`partial_periods`)."""
	if r is None:
		return None, None
	today = getdate()
	if isinstance(r, DateRange):
		return (getdate(r.start) if r.start else None), (getdate(r.end) if r.end else None)
	if isinstance(r, RollingRange):
		to_date = r.periods == "to_date"
		if r.unit == "hour":
			now = now_datetime()
			if r.periods == "complete":
				this_hour = hour_of(now)
				return this_hour - HOUR * r.last, this_hour - datetime.timedelta(microseconds=1)
			return hour_of(now) - HOUR * (r.last - 1 if to_date else r.last), now
		if r.periods == "complete":
			# the running period is left out: the range ends the day before it starts
			current = getdate(get_period_beginning(today, DESK_INTERVALS[r.unit]))
			start = getdate(
				get_period_beginning(add_to_date(current, **span(r.unit, r.last)), DESK_INTERVALS[r.unit])
			)
			return whole_periods(start, today, interval), add_days(current, -1)
		if to_date:
			back = add_to_date(today, **span(r.unit, r.last - 1))
			start = getdate(get_period_beginning(back, DESK_INTERVALS[r.unit]))
		else:
			start = getdate(add_to_date(today, **span(r.unit, r.last)))
		return whole_periods(start, today, interval), today
	if r.unit == "fiscal_year":
		start, end = fiscal_year(today, filters)
		if r.calendar == "previous":
			start, end = fiscal_year(add_days(start, -1), filters)
		return start, end
	desk = DESK_INTERVALS[r.unit]
	day = today if r.calendar == "current" else add_days(get_period_beginning(today, desk), -1)
	return getdate(get_period_beginning(day, desk)), getdate(get_period_ending(day, desk))


def whole_periods(start: datetime.date, today: datetime.date, interval: str | None) -> datetime.date:
	"""A rolling range's first day read by `interval` (`range_bounds`): its period's start when the
	range holds at least as many days as the interval's shortest period."""
	if not interval or interval == "hour" or (today - start).days < SHORTEST_DAYS[interval]:
		return start
	return period_start(interval, start)


def span(unit: str, n: int) -> dict:
	"""`add_to_date`'s arguments for n units back."""
	if unit == "quarter":
		return {"months": -3 * n}
	return {f"{unit}s": -n}


def fiscal_year(day: datetime.date, filters=()) -> tuple[datetime.date, datetime.date]:
	"""The first and last day of the fiscal year `day` falls in. The framework keeps no fiscal year:
	an app answers through the hook `analytics_fiscal_year(date, filters)`, given the query's
	filters as `[field, operator, value]` (so it can read a Company filter); the last app that
	answers wins. With no answer, the calendar year."""
	# a plain filter names a Company; an any of filters names none for sure
	filters = [list(f) for f in filters if not isinstance(f, AnyOf | AllOf)]
	for method in reversed(frappe.get_hooks("analytics_fiscal_year")):
		answer = frappe.get_attr(method)(day, filters)
		if answer:
			start, end = (getdate(d) for d in answer)
			if not start <= getdate(day) <= end:
				frappe.throw(
					_("{0} gave a fiscal year that does not hold {1}").format(method, day),
					title=_("Not a fiscal year"),
				)
			return start, end
	return getdate(get_year_start(day)), getdate(get_year_ending(day))


def moment(value) -> str | None:
	"""A day, or a datetime to the second, as a result says it."""
	if isinstance(value, datetime.datetime):
		value = value.replace(microsecond=0)
	return None if value is None else str(value)


def hour_of(value) -> datetime.datetime:
	"""The start of the hour a datetime falls in."""
	return get_datetime(value).replace(minute=0, second=0, microsecond=0)


def period_key(value, interval: str | None):
	"""A period as a result holds it: a day as `YYYY-MM-DD`, an hour as `YYYY-MM-DD HH:00:00`,
	whatever type the database gave it in."""
	if interval == "hour" and value is not None:
		return hour_of(value).strftime(HOUR_FORMAT)
	return as_json_value(value)


def range_filters(date_field: str, start, end) -> list[Filter]:
	"""A time range's bounds as filters on a date field. A Datetime runs to the end of its last day;
	bounds in hours are datetimes."""
	if start and end:
		return [Filter(date_field, "between", [str(start), str(end)])]
	if start:
		return [Filter(date_field, ">=", str(start))]
	# up to and with the last day, on a Date and on a Datetime
	return [Filter(date_field, "<", str(add_days(end, 1)))]


# a period of an interval


@kept
def period_start(interval: str, value):
	"""The first day (or the hour) of the period `value` falls in."""
	if interval == "hour":
		return hour_of(value)
	return getdate(get_period_beginning(value, DESK_INTERVALS[interval]))


@kept
def period_last(interval: str, start):
	"""The last day of the period that starts at `start`; for an hour, the hour itself."""
	if interval == "hour":
		return start
	if interval == "week":
		return add_days(start, 6)
	return getdate(get_period_ending(start, DESK_INTERVALS[interval]))


def period_span(interval: str, value):
	"""The first and last moment of the period a date or datetime falls in: days for a day or
	longer, as `DateTrunc` starts them (a week on System Settings' first day), datetimes for an hour."""
	if interval == "hour":
		start = hour_of(value)
		return start, start + HOUR - datetime.timedelta(microseconds=1)
	start = period_start(interval, getdate(value))
	return start, period_last(interval, start)


@kept
def previous_period(interval: str, period: str) -> str:
	"""The key of the period before the one `period` keys."""
	if interval == "hour":
		return period_key(get_datetime(period) - HOUR, "hour")
	day = getdate(period)
	if interval == "day":
		return add_days(day, -1).isoformat()
	if interval == "week":
		return add_days(day, -7).isoformat()
	return get_period_beginning(add_days(day, -1), DESK_INTERVALS[interval]).isoformat()


@kept
def period_before(kind, interval: str, period: str) -> str | None:
	"""The key of the period `kind` before the one `period` keys: the period before (`previous`), N
	periods before (`{"periods": N}`, the number N), or the same period a year before (`year`). A
	year before 29 Feb is 28 Feb; a week's is the week 52 weeks before, on the same weekday, and a
	year's 53rd week (one starting on its 365th day or later) has none."""
	if n := periods_back(kind):
		for _i in range(n):
			period = previous_period(interval, period)
		return period
	if interval == "hour":
		return period_key(add_to_date(get_datetime(period), years=-1), "hour")
	day = getdate(period)
	if interval == "week":
		if (day.timetuple().tm_yday - 1) // 7 == 52:
			return None
		return add_days(day, -WEEKS_A_YEAR * 7).isoformat()
	return getdate(add_to_date(day, years=-1)).isoformat()


@kept
def period_after(kind: str, interval: str, period: str) -> str | None:
	"""The key of the period whose `period_before` is `period`; None when no period's is (29 Feb
	read a year on, a week read into a year's 53rd)."""
	n = periods_back(kind)
	if interval == "hour":
		after = get_datetime(period) + HOUR * n if n else add_to_date(period, years=1)
		after = period_key(after, "hour")
	elif n:
		after = period
		for _i in range(n):
			after = add_days(period_last(interval, getdate(after)), 1).isoformat()
	elif interval == "week":
		after = add_days(getdate(period), WEEKS_A_YEAR * 7).isoformat()
	else:
		after = getdate(add_to_date(getdate(period), years=1)).isoformat()
	return after if period_before(kind, interval, after) == period else None


@kept
def moment_before(kind, interval: str | None, value):
	"""A day, or a datetime, `kind` before: a year (52 weeks on a week's axis, so a week keeps its
	weekday), or one or N periods of the interval (`periods_back`). None stays None."""
	if value is None:
		return None
	if kind == "year" and interval == "week":
		return value - datetime.timedelta(weeks=WEEKS_A_YEAR)
	n = periods_back(kind)
	if kind == "year":
		out = add_to_date(value, years=-1)
	elif interval == "hour":
		return value - HOUR * n
	elif interval in ("day", "week"):
		return value - datetime.timedelta(days=n * (1 if interval == "day" else 7))
	else:
		out = add_to_date(value, months=-MONTHS[interval] * n)
	return out if isinstance(value, datetime.datetime) else getdate(out)


@kept
def end_before(kind, interval: str | None, end):
	"""The last day `kind` before a range's last day: `moment_before`, except that a month's last
	day reads the last day of the month before it (29 Feb a year before 28 Feb 2025; 31 Mar a month
	before 30 Apr), so a whole month is read against a whole month."""
	out = moment_before(kind, interval, end)
	if out is None or isinstance(end, datetime.datetime) or interval in ("hour", "day", "week"):
		return out
	return getdate(get_last_day(out)) if getdate(end) == getdate(get_last_day(end)) else out


@kept
def period_of(interval: str, key):
	"""A result's period key as a date, or the datetime of its hour."""
	return get_datetime(key) if interval == "hour" else getdate(key)


def now(interval: str):
	"""Today, or this hour, in the interval's terms."""
	return hour_of(now_datetime()) if interval == "hour" else getdate()


def period_bounds(interval: str | None, bounds):
	"""A time range's bounds (`range_bounds`) in the interval's own terms: datetimes of hours for an
	hour (a day's end is its last hour), else days. An open end is None."""
	start, end = bounds
	if interval != "hour":
		return (getdate(start) if start else None), (getdate(end) if end else None)
	if start is not None and not isinstance(start, datetime.datetime):
		start = get_datetime(start)
	if end is not None and not isinstance(end, datetime.datetime):
		end = get_datetime(end) + datetime.timedelta(hours=23)
	return (hour_of(start) if start else None), (hour_of(end) if end else None)


def fill_periods(keys: set, interval: str, bounds, grouped: bool) -> bool:
	"""Add to `keys` the periods with no rows, each for every group combination the keys hold (one,
	without groups): every period of the bounds, up to today's period or the last with rows, else
	every period between the first and the last with rows. False, and nothing added, when that would
	pass MAX_FILLED_ROWS."""
	seen = sorted(period_of(interval, k[0]) for k in keys if k and k[0])
	start, end = period_bounds(interval, bounds)
	if end is not None or start is not None:
		# a range that runs on past today stops at today's period, or at the last period with
		# rows (a due date can be ahead): a period that has not come is not a period of nothing
		last = max(now(interval), seen[-1]) if seen else now(interval)
		end = min(end, last) if end else last
	start = start or (seen[0] if seen else None)
	end = end or (seen[-1] if seen else None)
	if not start or not end:
		return True
	groups = {k[1:] for k in keys} if grouped else {()}
	if not groups:
		return True

	if interval == "hour":
		start = hour_of(start)
	elif interval == "week" and seen:
		# weeks start where the database's truncation started them
		start = getdate(start) - datetime.timedelta(days=(getdate(start) - seen[0]).days % 7)
	else:
		start = period_start(interval, start)
	periods = []
	while start <= end:
		periods.append(period_key(start, interval))
		if len(periods) * len(groups) > MAX_FILLED_ROWS:
			return False
		if interval == "hour":
			start += HOUR
		elif interval == "week" and seen:
			start = add_days(start, 7)
		else:
			start = add_days(period_last(interval, start), 1)
	for period in periods:
		for group in groups:
			keys.add((period, *group))
	return True


def partial_periods(interval: str | None, bounds, keys) -> dict | None:
	"""Buckets of a time series that hold fewer days than their period: the last one when the
	period runs on past today (in progress) or past the range's end, the first when the range
	starts inside it."""
	if not interval:
		return None
	periods = sorted({k[0] for k in keys if k and k[0]})
	if not periods:
		return None
	if interval == "hour":
		return partial_hours(bounds, periods)
	desk = DESK_INTERVALS[interval]
	start, end = period_bounds(interval, bounds)
	today = getdate()
	end = min(end, today) if end else today
	out = {}
	last = getdate(periods[-1])
	if last <= end < getdate(get_period_ending(last, desk)):
		# a range that starts inside the bucket (today, of this month) covers only its own days
		out["last"] = {"period": periods[-1], "from": str(max(last, start or last)), "to": str(end)}
	first = getdate(periods[0])
	if start and first < start <= getdate(get_period_ending(first, desk)):
		out["first"] = {"period": periods[0], "from": str(start)}
	return out or None


def same_days_before(interval: str, period: str, to: str) -> tuple[datetime.date, datetime.date]:
	"""The days of the period before `period` that match its days up to `to`, for a like-for-like
	change of a bucket in progress."""
	desk = DESK_INTERVALS[interval]
	last = getdate(period)
	start = getdate(get_period_beginning(add_days(last, -1), desk))
	end = min(
		getdate(add_days(start, (getdate(to) - last).days)),
		getdate(get_period_ending(start, desk)),
	)
	return start, end


def partial_hours(bounds, periods) -> dict | None:
	"""The hour in progress, and a first hour the range starts inside. An hour's number is not
	compared to date: the Number card reads days."""
	start, end = bounds
	now_ = now_datetime()
	end = min(get_datetime(end), now_) if end and isinstance(end, datetime.datetime) else now_
	out = {}
	last = get_datetime(periods[-1])
	if last <= end < last + HOUR:
		out["last"] = {"period": periods[-1], "from": periods[-1], "to": moment(end)}
	first = get_datetime(periods[0])
	if isinstance(start, datetime.datetime) and first < start < first + HOUR:
		out["first"] = {"period": periods[0], "from": moment(start)}
	return out or None
