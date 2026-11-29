// The open choices of the builder's grammar (ticket 79), each with two or three ideas. The
// words here are the picking page's; `pick` is the designer's, for Saqib to overrule.

export const CHOICES = [
	{
		id: "item",
		title: "An item in a section, and the filter's row",
		ask: "One shape for every item a section holds: a filter, a group, a value, an order. Today a filter puts its field over a box and the other rows are one line (Saqib's note 9, critic 74 #25).",
		ideas: [
			{
				letter: "A",
				name: "One line",
				for: "Every item is one 28px row, the height of frappe-ui's small input: the field, its value in grey at the right, and a × joined to it that is always there.",
				cost: "A long value is cut (its full text is in the editor and the row's label); a filter reads as 'Status · Unpaid', without its verb.",
			},
			{
				letter: "B",
				name: "Label over the value",
				for: "Every item is a label over a control, as a form and today's filter row are: the value has the whole width.",
				cost: "Twice the height: a panel of six items needs to scroll at 900px; a group and a value have no natural label, so their label repeats a word ('Sum of' over 'Grand Total').",
			},
			{
				letter: "C",
				name: "A sentence",
				for: "Every item reads as words with its parts as chips, as Insights' query steps do: 'Status is one of Unpaid, Overdue'; each chip opens its own step.",
				cost: "Rows of different heights and wraps; three targets in one row; the least like frappe-ui's own controls.",
			},
		],
		pick: {
			letter: "A",
			why: "One height and one shape everywhere, the shape of frappe-ui's input and of Insights' chart-panel filter row; the value is still read at a glance, and the verb is in the editor where it is chosen.",
		},
		touches:
			"builder_shell/panel_row.vue (one component for every item, the × no longer hover-only), the four sections that draw rows, filter_menu.vue.",
	},
	{
		id: "picker",
		title: "The picker",
		ask: "Open an item or a + in each idea: they differ once open. One behaviour wherever something is picked: a source, a field, a field of a linked record, a saved metric, an aggregate, an operator and its value. Today's list does not scroll, a search loses its groups, and an item does not open on its current value (notes 2, 4, 15).",
		ideas: [
			{
				letter: "A",
				name: "frappe-ui's Combobox, as it is",
				for: "The field is frappe-ui's Combobox in a popover under the item; a filter's condition sits under it. Nothing of our own to keep polished.",
				cost: "Two controls where Insights has one flow; a Link's fields and Related records have no place (Combobox rows pick and close); the operator is a third control.",
			},
			{
				letter: "B",
				name: "One popover with steps, under the item",
				for: "One surface: field, then (for a filter) the condition, with Back; search keeps its groups and finds a linked record's fields; it opens on the current choice, checked and in view. Insights' dashboard filter works this way.",
				cost: "Our own primitive, built on frappe-ui's Popover, TextInput, ItemListRow and Checkbox, which we must keep as polished as Combobox; it covers the items under it while open.",
			},
			{
				letter: "C",
				name: "The same steps, beside the panel",
				for: "The steps of B, opened to the left of the panel over the result, as round 7's way C (Saqib's pick of 26 Nov): every item stays in sight.",
				cost: "Covers 7% to 23% of the result; opens away from the hand and the eye, unlike every frappe-ui popover (critic 74 #23).",
			},
		],
		pick: {
			letter: "B",
			why: "One flow for every pick, the way Insights' dashboard filter does it, and it opens where frappe-ui's own popovers open. It changes Saqib's pick of 26 Nov (beside the panel): grammar rule P2.",
		},
		touches:
			"builder_shell/list_menu.vue and side_menu.vue give way to one step picker; use_field_picker.js gives its levels; filter_menu.vue, value_picker.vue, related_menu.vue and the Source picker become levels of it.",
	},
	{
		id: "empty",
		title: "Explore with nothing chosen",
		ask: "What a person sees on Explore from the sidebar, before a source is picked. Today: a blank page and an empty grey box (note 1, critic 74 #6).",
		wide: true,
		ideas: [
			{
				letter: "A",
				name: "The source picker, open on the page",
				for: "The page is the picker: search on top, the saved metrics and the DocTypes the person reads most first, every other by its module. One click starts.",
				cost: "A page that is a list; the person who wanted a chart idea gets none.",
			},
			{
				letter: "B",
				name: "Places to start, as Home",
				for: "Cards of the DocTypes most explored, the team's metrics and the person's recent charts, with 'Another DocType' for the rest.",
				cost: "Repeats Home; the long tail is one more click away.",
			},
			{
				letter: "C",
				name: "Questions to start from",
				for: "A few questions in plain words ('Invoices by month, this year') that fill the panel when clicked, with a search for a source.",
				cost: "Someone writes and keeps the questions for each DocType, or they are generated from list views and metrics; a question that fits badly misleads.",
			},
		],
		pick: {
			letter: "A",
			why: "Explore's one job before a source is to pick a source; A puts that where the eye is, at the size of the page, with the metrics first. Home already does B.",
		},
		touches:
			"explore_screen.vue (its state without a source), the step picker inline (not in a popover), source_section.vue.",
	},
	{
		id: "currency",
		title: "A number over two currencies",
		wide: true,
		ask: "SQ03: sales in rupees, though some invoices are in dollars. SQ04: sales of both companies together. Today two currencies are added and a grey 'mixed currencies' is the only sign (critics 74 #4, 75 #23).",
		ideas: [
			{
				letter: "A",
				name: "One number per currency",
				for: "Whatever is summed, each currency is its own number and its own series, on its own axis: '₹ 25.26 Cr · $ 859.4K'.",
				cost: "Every place a number is shown must hold two or more; SQ03's person still gets a dollar number they did not want.",
			},
			{
				letter: "B",
				name: "The company's currency first, split by company",
				for: "'Sum of' offers the company-currency field first and names each ('company currency', 'invoice currency'); a sum across companies of two currencies is split by company.",
				cost: "A sum of a document-currency field over two currencies still needs A's split; the field names must be told apart (critic 74 #11).",
			},
			{
				letter: "C",
				name: "Refuse, and offer the two ways",
				for: "Where a sum would add two currencies, the result says so and offers 'One number per currency' or 'In each company's currency'; each button shows what it leads to.",
				cost: "One more stop on a common path; the first answer is a message, not a number.",
			},
		],
		pick: {
			letter: "B",
			why: "SQ03's right answer is the company-currency sum, and it is the default a person wants; A's split is the rule underneath, for SQ04 and for any field in two currencies. Never one sum of two currencies (standard 4).",
		},
		touches:
			"value_picker.vue (order and hints of the two fields), chart_config.js (series per currency, y2), the engine's currency check, metric_tile.vue and the number card.",
	},
	{
		id: "order",
		title: "An order of the person's choosing, sort and top N",
		wide: true,
		ask: "SQ01: orders by status in the order the process runs. Where do sort and 'top 10' live? Today only a click on a column head sorts, and a grouping always comes back largest first (ticket 77).",
		ideas: [
			{
				letter: "A",
				name: "In the grouping's own editor",
				for: "A click on the grouping opens its order (largest, A to Z, or my order, dragged) and how many to show (all, or the top N with the rest as 'Other'). The order belongs to what it orders.",
				cost: "An order by a value lives in the group, not the value; a second grouping has its own order.",
			},
			{
				letter: "B",
				name: "A section of its own: Order",
				for: "Items 'Count, largest first', 'Status: To Deliver and Bill, To Bill…' and 'Top 10', added like filters, as Insights' Sort and Limit sections.",
				cost: "A fifth section; two places to look for what sets the bars' order; sort and the grouping can disagree.",
			},
			{
				letter: "C",
				name: "On the result itself",
				for: "Sort on the column head (Saqib's 'nothing sits above the table'), drag rows of the table to set the order, top N in the Chart tab.",
				cost: "Only a pointer can drag; the order is not visible in the panel, so the chart cannot be read from its panel (standard 6).",
			},
		],
		pick: {
			letter: "A",
			why: "The order of the bars is a property of the grouping; one click on the item shows it and its top N. The column head still sorts, and writes into the same setting.",
		},
		touches:
			"spec: an order of a group's values (`order_by` today takes a column only), group_by_section.vue, the step picker's editor step, state.js's round trip.",
	},
	{
		id: "several",
		title: "Numbers of several DocTypes on one chart",
		wide: true,
		ask: "SQ02: quotations, orders and invoices each month, side by side. Explore's steps have one source; the builder refuses this today, and the demo's sales funnel cannot be opened (note 13).",
		ideas: [
			{
				letter: "A",
				name: "Each value names its source",
				for: "A value can be 'Count of Sales Order', picked from another DocType in the value picker; each counts by its own date field on the shared month axis.",
				cost: "Filters of one DocType do not apply to another; the panel must say which filters each value takes.",
			},
			{
				letter: "B",
				name: "Sources in layers",
				for: "Source holds several DocTypes, each with its own filters and date field, under one shared Group By.",
				cost: "The panel is three panels deep; a grouping must exist in every source.",
			},
			{
				letter: "C",
				name: "Through saved metrics",
				for: "Values can be saved metrics; each metric knows its DocType, date field and filters, so three metrics make the chart. The value picker already lists metrics.",
				cost: "A number that is not a metric yet must be saved as one first; the metrics' own filters are read on the metric, not here.",
			},
		],
		pick: {
			letter: "C",
			why: "It keeps the grammar as it is: a value is a value, wherever it comes from, and a metric says how it is made. A comes next if C proves too strict.",
		},
		touches:
			"spec: values over several sources (the engine aligns them on the period), values_section.vue, state.js (stops refusing them), the metric's date field.",
	},
	{
		id: "step",
		title: "The second step, told from the first",
		ask: "Grouping a result again (customers in ranges of their invoice count). Today a second Filters, Group By and Values appear with the same headings (critic 74 #10), and the + that adds them has no anchor (note 7).",
		ideas: [
			{
				letter: "A",
				name: "'Then' under the first step",
				for: "A divider names the step and what it works on ('Then, of these 66 customers'); its sections follow, headed as the first. The add control is a labelled row at the foot: 'Group the result again'.",
				cost: "A long panel; both steps scroll together.",
			},
			{
				letter: "B",
				name: "Steps as tabs",
				for: "A switch at the top of the Data tab: '1 · Invoices by customer', '2 · Customers in ranges'. One step at a time, each short.",
				cost: "The first step is out of sight while the second is edited; tabs inside tabs.",
			},
			{
				letter: "C",
				name: "A line of steps",
				for: "A vertical line with a numbered mark per step, the step's sections hanging off it, as Insights' operations.",
				cost: "A new look beside frappe-ui's components; the line takes width from a 19rem panel.",
			},
		],
		pick: {
			letter: "A",
			why: "Both steps stay in sight, the second says what it works on in the person's words, and it adds no new kind of control.",
		},
		touches:
			"step_sections.vue, foot_menu.vue (the anchored add row), the result-filter words.",
	},
	{
		id: "card",
		title: "A card's period and filters, said on the card",
		ask: "On a dashboard each card may cover its own period and filters. Today only one card names its period, and one ignores the dashboard's (critic 75 #1, #5).",
		wide: true,
		ideas: [
			{
				letter: "A",
				name: "A line under the title, always",
				for: "frappe-ui's charts have a subtitle for 'the period the numbers cover': every card says its period there, and any filter of its own.",
				cost: "A line on every card, also when every card says the same.",
			},
			{
				letter: "B",
				name: "Only what differs from the dashboard",
				for: "A card that follows the dashboard says nothing; one that does not wears a badge: 'Last 12 months'.",
				cost: "The reader must know what the dashboard's own period is to read a card; a card printed or shared alone says nothing.",
			},
			{
				letter: "C",
				name: "A foot with a summary",
				for: "'This year · 2 filters' at the card's foot; a click lists them.",
				cost: "The filters themselves are a click away; a hidden filter is the fault being fixed.",
			},
		],
		pick: {
			letter: "A",
			why: "It is frappe-ui's own place for it, and a card always says what it shows, wherever it is seen. The line always names the period, and names a filter only when it is the card's own, so a card that follows the dashboard reads 'This year' and no more.",
		},
		touches:
			"dashboard_card.vue (the subtitle from the spec), use_dashboard.js (which filters reach each card), chart.vue.",
	},
	{
		id: "period",
		title: "The period: a filter, or its own row",
		ask: "Ticket 77: the period comes back from the builder as a filter on the date field, so a dashboard's period is added to it, not put in its place (14 cases). Where does the period live on the panel?",
		ideas: [
			{
				letter: "A",
				name: "The first filter, always there",
				for: "Filters starts with the period on the source's date field ('Posting Date · This year'); it cannot be removed, only set to 'Any time'. It looks as today.",
				cost: "It looks like a filter but is not one: it is the only filter a dashboard replaces.",
			},
			{
				letter: "B",
				name: "A Period section above Filters",
				for: "One row: the date field and the period. A dashboard's period replaces it, and the panel says so.",
				cost: "One more section; a person may still add a date filter under Filters and have two.",
			},
			{
				letter: "C",
				name: "On the date grouping",
				for: "The date grouping holds its grain and its period: 'Posting Date · Month · This year', as Desk's Dashboard Chart pairs Timespan and Time Interval.",
				cost: "A number with no grouping has no grouping to hold it, so it needs A or B anyway.",
			},
		],
		pick: {
			letter: "B",
			why: "The period is the one setting a dashboard takes over, so it gets its own row and its own words; a date filter under Filters is then a plain filter.",
		},
		touches:
			"spec: `time.range` read back as the period, not a filter (state.js, ticket 77's top cause), filters_section.vue, a new period section.",
	},
];
