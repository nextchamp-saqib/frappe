---
name: insights
description: Answer a question about the site's numbers (a total, a trend, a breakdown, a comparison), and make Charts, Metrics and Dashboards in Insights that the user can open and change. Use for any request about counts, sums, averages, charts, metrics, KPIs or dashboards.
---

# Numbers, charts, metrics and dashboards with Insights

Insights counts the site's own records as the user: they see only the numbers their permissions allow. Use its tools, never `execute`, `run_report` or SQL, for a question about numbers.

1. `insights_find`: the saved Metrics and DocTypes; with `doctype`, its fields and Links.
2. `insights_query`: run a spec and read the rows. Always run a spec before you save it.
3. `insights_save_chart`, `insights_save_metric`, `insights_add_to_dashboard`: keep the answer. Each asks the user first.

If a tool says Insights is not enabled for this site, tell the user an administrator can turn it on in System Settings, and stop.

## Before you write a spec

- Look for a saved Metric first (`insights_find` with a word of the question). Use a certified one when it fits: its name is the number people agree on, such as Revenue. Say which metric you used.
- With no metric that fits, count the DocType's rows yourself with an aggregate. Read its fields with `insights_find(doctype=...)`. Never guess a fieldname.
- A name in the question (a firm, a person, a place) is usually a record of a Link field: find the field among the DocType's Links with `insights_find(doctype=...)` and filter it by the record's name.
- "Under" a group of a tree (a DocType whose records nest, such as a Region) is `descendants of (inclusive)`: `["region", "descendants of (inclusive)", "Europe"]` holds for Europe and every group under it, at any depth, also through a Link (`["customer.region", "descendants of (inclusive)", "Europe"]`). Never filter the group's parent field: it holds only the groups directly under it. Never match the group's name with `like`.
- A submitted document has `docstatus` 1, a cancelled one 2. An aggregate of a DocType that can be submitted says in its own filters which documents it counts: `["docstatus", "!=", 2]` (not Cancelled) by default, as Desk's charts and Explore count them, or `["docstatus", "=", 1]` when the person asks for submitted ones only, as saved metrics have. Never leave it out: the spec then counts cancelled documents too. The rows of a child table (a DocType `insights_find` answers with a `parent_doctype`, such as Sales Invoice Item) are counted by their document's status, read through `parent`: `["parent.docstatus", "!=", 2]`, and the aggregate names the document as `parent_doctype`. Never filter a row's own `docstatus`: it can differ from its document's. A value of the document (`parent.grand_total`, `parent.customer.…`, or a new column of only such values) is the same on each of its rows, so a `sum`, an `avg` or a `count` of it over the rows is refused: add it up on the document's own DocType. Its `min`, `max` and `count_distinct`, and grouping or filtering the rows by it, stay.

## The spec, version 1

```json
{
  "version": 1,
  "metrics": [{"metric": "Revenue"}],
  "group_by": ["region"],
  "time": {"interval": "month", "range": {"calendar": "current", "unit": "year"}},
  "filters": [["company", "=", "Acme Ltd"]],
  "order_by": [{"by": "revenue", "order": "desc"}],
  "limit": 10
}
```

Only `version` and `metrics` are required. An unknown key is refused by name.

**A metric** is one of:
- saved: `{"metric": "Revenue"}`. Its key is its name in snake case (`revenue`).
- aggregate: `{"key": "orders", "label": "Orders", "doctype": "Order", "aggregate": "count", "filters": [["docstatus", "=", 1]], "date_field": "order_date"}`. `aggregate` is `count`, `count_distinct`, `sum`, `avg`, `min` or `max`; all but `count` need `field`. `format` is `number`, `currency` or `percent`. A time interval or range needs `date_field`. An amount whose field does not say its currency (a Float, or a Currency field that `describe_source` marks `"says_currency": false`) takes `currency`: a code (`"INR"`), a Link to Currency or a path to one (`"warehouse.company.default_currency"`), or an amount whose currency it shares. Set it only when the person or the field's description says the number is money; a label with "value" or "amount" is not enough.
- formula: `{"key": "avg_order", "label": "Average Order", "formula": "{total} / {orders}", "parts": [<two aggregates with keys total and orders>]}`.

An aggregate or a formula takes `precision`, its decimal places (0 to 9).

**steps**: a number over another query's result, such as customers by their first invoice. `steps` names each inner query (a spec without `version`), and a metric reads one with `step` in place of `doctype`, its columns as fields: `{"key": "new", "label": "New", "step": "first invoice", "aggregate": "count", "date_field": "first_invoice"}` with `"steps": {"first invoice": {"metrics": [{"key": "first_invoice", "label": "First invoice", "doctype": "Sales Invoice", "aggregate": "min", "field": "posting_date"}], "group_by": ["customer"]}}`.

Any metric can have `show_as`: `change` or `percent_change` (against the period before; needs `time.interval`), `running_total`, `share_of_total`. With `change` or `percent_change`, `"compare": "year"` compares each period with the same period a year before instead.

**A balance**: an aggregate with `"over_time": "to_date"` (a `sum` or a `count` with a `date_field`): each period's value is every row up to that period's end, such as stock on hand from the stock ledger's movements (`sum` of `actual_qty`), an account's balance (`sum` of debit less credit as two metrics in a formula), or customers ever. A period with no rows carries the one before; a Number reads it at the range's end, or today. It takes no filter on its own `date_field` (the period says which periods show, and rows before them still count) and no `running_total` (it already runs). A saved Metric that is a balance says so in `search_metrics` and in its column (`over_time`). A field's value at a past date (invoices overdue at month end) is not a balance: what has two dates is a formula of two balances, opened minus closed.

**A year before**: a saved metric or an aggregate with `"offset": "year"` is its value over the range a year before, shown at each period (the same days for a period still running; 29 Feb reads 28 Feb; a year's 53rd week has none; before the first row, none, not 0). `"offset": "previous"` is the period before (needs `time.interval`). Label it, such as "Net Sales · a year before". Its column says `offset`.

**group_by**: fieldnames, or a path through a Link (`customer.region`), as text. At most 5. An object is only for ranges or `each`, below. A number in ranges: `{"field": "amount", "key": "size", "ranges": [{"label": "Small", "to": 1000}, {"label": "Large", "from": 1000}]}`. Both ends are in a range, and a value takes the first range it falls in.
Assigned To and Tags (Desk's list columns `_assign` and `_user_tags`): `{"field": "_assign", "each": true, "key": "assigned_to", "label": "Assigned To"}`. A record counts for each member it holds, so one with two assignees is in both groups, and records with none are in one group of `null` ("Not assigned", "No tags"). Only `count`, `sum`, `min` and `max` work with it, and no `share_of_total`; the groups add up to more than the records (`multiplies` on the column), so never give their total.

**filters**: `[field, operator, value]`, three items. Operators: `=`, `!=`, `<`, `>`, `<=`, `>=`, `in`, `not in` (a list), `like`, `not like`, `is` (`"set"` or `"not set"`), `between` (two values), `descendants of (inclusive)` (a group of a tree and every group under it).
"Either of these": `{"any": [<filter>, <filter>]}` holds when one of its filters holds. Inside an `any`, `{"all": [<filter>, ...]}` holds when each does. The spec's own filters and a metric's `filters` take them; an `any` is never inside another `any`.

**calculated**: new columns on the rows, made from the DocType's fields, at most 20. Each has a `key`, a `label` and one kind. Use its key as a field anywhere: in `group_by`, in `filters`, as an aggregate's `field` or `date_field`, in `order_by`. A column may read the columns before it.
- `{"key": "channel", "label": "Channel", "if": [{"when": [["segment", "=", "Retail"]], "then": "Shop"}], "else": "Direct"}`: the first `when` (a list of filters, all must hold) that holds gives its `then`. Without `else` the rest are Not set. The values are all text or all numbers.
- `{"key": "days_late", "label": "Days late", "days_between": ["due_date", "paid_on"]}`: whole days from the first date to the second; `{"today": true}` for today. A date that is not set leaves it Not set.
- `{"key": "contact", "label": "Contact", "first_set": ["contact_email", "owner"], "else": "None"}`: the first of its fields (one kind: all text, all numbers or all dates) that is set. A number field counts 0 as not set.
- `{"key": "tax", "label": "Tax", "arithmetic": "{total} - {net_total}", "format": "currency"}`: `+ - * /` and brackets over number fields and numbers. An empty own field is 0; a division by 0 is Not set. Two amounts in different currencies are refused: use amounts of one currency, or say the result's currency with `currency`, as on a value.
- `{"key": "city", "label": "City", "text": "full_name", "take": "first_word", "case": "lower"}`: a text field trimmed; `take` and `case` (`lower`, `upper`) are optional.

A new column is made on a DocType's rows, never on a step's. Explore shows each in its Columns section, where the user can change it, and offers it as a field in every list of fields.

**time**: `interval` is `hour`, `day`, `week`, `month`, `quarter` or `year`; the result has a `period` column. `range` is one of:
- this or the last calendar period: `{"calendar": "current", "unit": "year"}`, `{"calendar": "previous", "unit": "quarter"}`
- this or the last fiscal year: `{"calendar": "current", "unit": "fiscal_year"}`. An app on the site says when it starts, and may read a filter's company to say it; with no such app it is the calendar year. A fiscal year is never `last`, and never an interval.
- rolling up to today: `{"last": 12, "unit": "month"}`, today less 12 months. With `"periods": "to_date"` it is this period to date and the ones before it: `{"last": 6, "unit": "month", "periods": "to_date"}` runs from the 1st of the month five before this one.
- dates: `{"from": "2026-01-01", "to": "2026-03-31"}`

An `hour` interval, or `{"last": 24, "unit": "hour"}`, needs a Datetime `date_field` (`creation`, not a Date field). Hours are in the site's time zone, which the period column names in `time_zone`: say it.

There is no `timespan` key: a period is always `time.range`.

**order_by** names a metric's key, a group's field or `period`. **limit** with order_by gives a top N. A group's values in an order the user gives (a process's steps, not A to Z): `{"by": "status", "values": ["Draft", "Approved", "Done"]}`. Those come first, in that order, the others after them; `null` is the Not set group. Only a group takes `values`, never a number, `period` or a group in ranges. **other**: `true` with a `limit` adds one more row, "Other", for the groups past the limit: each number is the rest's own (a count, sum or average of the rest's records, never a sum of the shown rows' averages). It takes one group besides `period` and refuses a group in ranges, `each`, and a number with `show_as`. Over an `interval`, the limit takes the first groups over the whole period, and Other is the rest in each period. A result with it says `"other": true`. Only the last step takes it: a step another reads cannot (its Other row would be read as a group). To filter groups by a number and show the first N of what is left, put `limit` and `other` on the step that filters, reading a count or a sum with `sum` (a minimum `min`, a maximum `max`), so Other adds up the rest's groups; an average or a unique count of the rest cannot be read from groups.

**A list of records** (chart type `List`): not a spec but a rows query: `{"version": 1, "source": {"doctype": "Order"}, "columns": ["name", "customer", "delivery_date"], "filters": [...], "order_by": [{"by": "delivery_date", "order": "asc"}]}`. It takes `calculated` too: a date by its period is `{"key": "order_month", "label": "Month", "period": "order_date", "interval": "month"}`, only in a list. `date_field` with `"time": {"range": ...}` gives its period, and `limit` the most rows it shows. A list has no `time.interval`. Run it with `insights_query` and `chart_type` `List`; save it with `insights_save_chart` and `chart_type` `List`. Explore opens it as a list not grouped, its columns in order in its Columns section, and saves it back as a list.

## How to say common questions

- "How much this year": a metric and `time.range` `{"calendar": "current", "unit": "year"}`, chart type Number.
- "Trend by month": `time.interval` `month` with a range, chart type Line.
- "The orders to deliver", "list the invoices that ...": a list of records, chart type List.
- "By region", "top 10 customers": `group_by`, `order_by` desc, `limit` (and `other` for "the rest as one"), chart type Bar (Row for long names, Donut for a few shares). Over one period, give `time.range` only: an `interval` adds a period column, splitting each group.
- "Compared with last year": a Number (no `show_as`) with `time.interval` `year` and `compare_to_date` true on `insights_query` gives this year to today against last year to the same day (in `partial.last.previous`). This month against the same month last year: `time.interval` `month`, `compare_to_date` true and `compare` `"year"` (in `compare`); save it with the Number's option `{"compare": "year"}`. Per period: the value beside itself with `"offset": "year"`, or `show_as` `percent_change` with `"compare": "year"`. Say which you used.
- "Stock on hand by month", "balance at each month end", "how many customers we have had": a balance (`over_time` `to_date`), chart type Line or a Number.
- Amounts in different currencies never add up. A number over rows in more than one currency comes back with no rows and `refused`: what it `says`, and `ways`, each with a `label`, what it `leads_to` and a whole `spec`. In a way's answer the column with `currency_group` keeps the currencies apart, and the amount's column says each row's currency by `currency_column`, the column of the row that holds its code.

## Answer

- Give the number or the few rows that answer the question, the metric and filters you used, and the period with its dates. If `limited_by` is in the result, say the user's permissions limit the numbers to the records it names, or, for an entry with `rule`, to the records of that DocType they can read (and `limited_by_note`, when it is there). If `empty_periods_not_filled` is in it, periods with no rows are left out: a missing period has no rows, so its count or sum is 0.
- If the result has `refused` for several currencies, run the spec of its first way, as every screen shows it: one number per currency (or each company's, where the person may not read the currencies). Give the numbers with their currencies, and say they are in several currencies. Take another way only when the person's words say it ("per company"). Save the spec the person asked for, not the way's: every screen reads it one number per currency. Never add currencies and never convert them.
- Link what opens it: `explore` from `insights_query` for a spec not saved, `link` for what you saved. Explore opens every spec; one it cannot change yet it shows read only and says why. Write links as Markdown, such as `[Revenue by month](/desk/insights/charts/abc123)`.

## Keep it

- "Save it", "make a chart": `insights_save_chart` with a title a person would search for, and the chart type you would draw.
- "Make a metric", or a number they will reuse: `insights_save_metric` with the metric as a spec holds it, without `key`, `label` and `show_as` (`precision` for its decimal places; a formula's `parts` are saved Metrics), then use it as `{"metric": "<name>"}`. Only some roles may save a Metric. If it is refused, tell the user, and offer a chart instead.
- A dashboard: save each chart, then `insights_add_to_dashboard` with all their names; `create` true for a new one. Ask for its name if they gave none. "Last 30 days", "by week" for the whole dashboard: `time_range` (a spec's `time.range`, or `"any"`) and `time_interval`, which every card then shows.
- How it is drawn: `insights_save_chart`'s `options`, by chart type. A count beside amounts on a second axis as a line: Bar with `{"series": {"<value key>": {"type": "line", "axis": "y2"}}}`. A value in a colour of its own: `{"series": {"<value key>": {"color": "green"}}}`, one of blue, green, violet, amber, red, or light_ before one of them (no other colour; a series split by a group takes the palette's). Shares of each period: `{"stacked": "percent"}` (Bar, Row, or Line with `"area": true`). Each status as a part of one bar: Row, one group, no interval, `{"stacked": "percent"}`. A target: `{"reference_lines": [{"value": 25000000, "label": "Target"}]}`. A half ring: Donut with `{"shape": "half"}`. A table's colour scale: Table with `{"color_scale": {"<value key>": "sequential"}}`; `{"totals": false}` hides its total row. A pie always has a hole.

## What Insights cannot do yet

Say so plainly and offer the nearest thing it can do. Do not work around it with `execute`, reports or SQL.

- Numbers from two DocTypes joined other than through a Link field; a query over another query's result, beyond a spec's `steps`; a union of DocTypes.
- SQL, scripts, other databases, uploaded files.
- Pivot tables; funnel, Sankey, map and heatmap charts.
- Forecasts and targets; alerts and scheduled emails of a chart.
- Each month against the same month of last year, side by side.

A permission error means the user may not read that data. Tell them, name the DocType, and point them to an administrator. Never widen their access.
