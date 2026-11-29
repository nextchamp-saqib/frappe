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

	// ---- the second round (ticket 84): the screens the spec's next parts need (mvp/spec-next.md)
	{
		id: "column",
		round: 2,
		wide: true,
		title: "A new column",
		ask: "Spec part 1: a column each row works out, of five kinds: a label by conditions, the days between two dates, the first value that is set, arithmetic on each row, a word of a text. UR18 groups orders by 'Partner or Direct', UR16 averages the days to delivery; UR25's 'Domestic or Export' and UR17's tax are one + away. Make one, open it again, change it, and use it as a group, a filter or a value: the table works it out on eight sample orders.",
		ideas: [
			{
				letter: "A",
				name: "A section of its own, each kind a step of the picker",
				for: "New columns sit under Source, one item each, saying what they give ('Sales Partner, else Direct'). The + asks what the column holds, then shows that kind's few parts and what it gives on four orders. Every picker then lists the new columns first.",
				cost: "A fifth section; five small editors to keep as polished as the picker; what the five kinds cannot say (a date plus 30 days) waits for a sixth kind.",
			},
			{
				letter: "B",
				name: "Made where it is used",
				for: "No section: each picker ends with 'New column…', and the column made there is used there at once. Its item shows what it gives; a click opens its editor.",
				cost: "No one place lists the columns: one used as a group and a value is changed from either, and a column that nothing uses any more has nowhere to be seen.",
			},
			{
				letter: "C",
				name: "A formula box, as Insights has",
				for: "The section of A, but the + opens a dialog with a formula, a name and a type, as Insights' 'Create Column'. Anyone who writes spreadsheet formulas is at home.",
				cost: "It reopens only as text; a typo is found after typing; function names to learn; the spec's typed kinds must read the text back, or the spec takes free expressions (part 1's rejected alternative).",
			},
		],
		pick: {
			letter: "A",
			why: "The column is a field of the source, so it has one place, beside the source, and is then picked like any field. The kinds keep every column openable as parts, not text (standard 6), and the preview shows what it gives before it is used. C is drawn for comparison: it is quicker to type and slower to read back.",
		},
		touches:
			"spec part 1 (`calculated`), a new_columns section, the step picker's editor step (grammar P8), every field level (a 'New columns' group), state.js's round trip.",
	},
	{
		id: "any",
		round: 2,
		title: "Any of these: a filter joined by 'or'",
		ask: "Spec part 2. UR14: Kaveri Traders' invoices that are overdue, or that owe more than a lakh. The Company filter must still hold: 'Company is Kaveri Traders and (Overdue or owing > 1 L)'. The number at the top is worked out from the filters as they stand.",
		ideas: [
			{
				letter: "A",
				name: "A group in Filters: 'Any of these'",
				for: "A filter's condition step has 'Or…' at its foot; it wraps that filter and the next into a framed group headed 'Any of these', with its own add row. The other filters stay 'and'.",
				cost: "A second shape in Filters (a frame around items); a group in a group is not offered, which the spec allows.",
			},
			{
				letter: "B",
				name: "All or any, for the whole section",
				for: "One switch at the top of Filters: 'All of these' or 'Any of these', as many tools have. Nothing new to learn in the items.",
				cost: "It cannot say UR14: 'any' also loosens Company, so the number counts other companies' invoices. Mixed and/or needs a group anyway.",
			},
			{
				letter: "C",
				name: "'and' or 'or' between the rows",
				for: "A small word between each two filters; a click turns 'and' into 'or', and the rows it joins are bracketed by a line at their left.",
				cost: "Which binds first is a question every reader must answer ('a and b or c'); a word between rows is a small target; reordering a row changes the meaning.",
			},
		],
		pick: {
			letter: "A",
			why: "It says UR14 exactly, reads at a glance (the frame is the brackets), and keeps every item in its one shape. The 'Or…' starts from the filter the person is already in.",
		},
		touches:
			"spec part 2 (`{any: [...]}`), filters_section.vue (a group item and its add row), the condition step's foot, state.js's round trip.",
	},
	{
		id: "list",
		round: 2,
		wide: true,
		title: "A saved list of records",
		ask: "Spec part 8. RV08: the orders still to deliver, the columns the person wants, oldest delivery first; RP-A3 shows an order's date by its month. Explore's rows are saved as a chart of type List, and the list is then a card on a dashboard.",
		ideas: [
			{
				letter: "A",
				name: "Not grouped is a list: Columns in place of Values",
				for: "With nothing in Group By the result is the rows; Values gives way to Columns (each an item: reorder, a date by its month), and Save says 'Save as list'. The card shows the first rows and pages.",
				cost: "The panel changes shape when the last grouping goes; a person who wanted a count of all rows adds a value and gets a number, not a list.",
			},
			{
				letter: "B",
				name: "List is a chart type",
				for: "The Chart tab's type picker has List beside Bar and Table; picking it swaps Group By and Values for Columns. The choice of a list is made where a chart's look is.",
				cost: "A type that changes the Data tab, unlike every other type; a grouping made before is put aside, and must be said to be.",
			},
			{
				letter: "C",
				name: "Report View keeps the list; the card links to it",
				for: "A list stays Desk's own: Save opens Report View with the filters and columns, saved as a report. The dashboard shows a number card, '42 orders to deliver', that opens it.",
				cost: "No column past a child table, no new column, no month of a date; the list is not on the dashboard, only its count.",
			},
		],
		pick: {
			letter: "A",
			why: "Grammar S3 already says 'Not grouped: one row per order', so a list is what Explore shows anyway; A only lets it be saved and gives its columns the item shape. The card is a real list where the reader is.",
		},
		touches:
			"spec part 8 (`chart_type: List`, a Rows with columns by interval), group_by and values sections (Columns when not grouped), the Save menu, dashboard_card.vue (a list card that pages), get_chart_data.",
	},
	{
		id: "formula",
		round: 2,
		wide: true,
		title: "A formula over the chart's values",
		ask: "Spec part 10. UR22: collection rate each month, (billed − owed) ÷ billed × 100; UR17: the tax charged, billed less net. A value names the chart's other values. Rename a value, or remove one the formula uses, and see what happens.",
		ideas: [
			{
				letter: "A",
				name: "Values as chips in the formula",
				for: "A value of kind Formula: its editor is one line where the other values are chips (click one, or type its name and Enter) between + − × ÷ and brackets. A renamed value is renamed in the formula.",
				cost: "A small editor of our own (chips in a line), to keep as polished as a text input, keys included.",
			},
			{
				letter: "B",
				name: "A text formula with the values' names",
				for: "The formula is plain text, '(Billed − Owed) / Billed × 100', with the values' names offered as the person types, as a spreadsheet does.",
				cost: "A name with an operator in it needs quotes; a rename breaks the text unless it is stored over keys and re-written; a typo is found after typing.",
			},
			{
				letter: "C",
				name: "Ready-made shapes",
				for: "No formula to write: pick a shape ('A as a share of B', 'A less B', 'A ÷ B') and the values for A and B. Every formula reads in words.",
				cost: "Only the listed shapes: UR22 is 'Billed less Owed, as a share of Billed', one shape more; a formula of three values needs two steps.",
			},
		],
		pick: {
			letter: "A",
			why: "A formula is made of the chart's own values, so it shows them as the items they are; a chip cannot be misspelt, follows a rename, and a removal asks first (A4). Typing a name and Enter keeps it as fast as B.",
		},
		touches:
			"values_section.vue (a Formula value and its editor step), the chips editor (a new primitive on frappe-ui's TextInput and Badge), state.js (stops refusing a formula), chart_config.js (a formula on y2 when its unit differs).",
	},
	{
		id: "bar",
		round: 2,
		wide: true,
		title: "The dashboard's bar",
		ask: "Spec part 9. UR40: one customer and one period reach every card, though Sales Invoice calls the customer 'Customer' and Payment Entry 'Party'. DK18: the reader shows the quarter by week, not by month. A card the customer or the week does not reach says so. Change the bar's period, interval and customer.",
		ideas: [
			{
				letter: "A",
				name: "A row of buttons; a skipped filter in the card's subtitle",
				for: "Period, 'Show by' and Customer are frappe-ui Buttons over the cards; each opens the step picker. A card says what it skipped after its period ('not by week'), with the reason in its tooltip. 'Where Customer applies' lists the field each card's DocType is filtered by (Payment Entry: Party, when Party Type is Customer).",
				cost: "A subtitle that grows on the cards a filter misses; the reader must read the cards to learn what the bar reached.",
			},
			{
				letter: "B",
				name: "A sentence",
				for: "The bar reads 'Last 3 months, by week, for Agra Builders': each part a chip that opens its step. A card that a part misses wears a grey badge, 'every customer'.",
				cost: "A sentence grows awkward past three filters; a chip in a sentence is a new control beside frappe-ui's buttons.",
			},
			{
				letter: "C",
				name: "The bar says how far each filter reaches",
				for: "Each filter in the bar counts the cards it reaches ('Customer · 3 of 4 cards'); a card it misses is dimmed while the filter is open. The cards themselves stay clean.",
				cost: "The card printed or shared alone does not say what it skipped; dimming is a state nobody sees once the bar is closed.",
			},
		],
		pick: {
			letter: "A",
			why: "It uses frappe-ui's buttons and the subtitle rule U4 already set (a card says its period, always), so a skipped filter is said in the same place, on the card, wherever the card is seen.",
		},
		touches:
			"spec part 9 (the interval request, `match: record`), dashboard filter bar, dashboard_card.vue (subtitle from skipped_filters), the filter's edit dialog (a field per DocType), use_dashboard.js.",
	},
	{
		id: "chart_tab",
		round: 2,
		wide: true,
		title: "The Chart tab",
		ask: "Spec part 11. Paid and unpaid each month with the count of invoices: a series as bar, line or area and on the right axis (RP-C4), stacked or to 100% (RP-E3), a target line (UR36), a pie (DK16), a table's totals and colour scale (UR11, UR38). The options the cases need, without a wall of settings. The chart is frappe-ui's, redrawn as you change them.",
		ideas: [
			{
				letter: "A",
				name: "Sections by type; each option an item",
				for: "The type is a row of icons; under it only the sections that type uses: Series (one item per value: 'Bar · left'), Stack, Reference lines (+), or for a table Totals and Colour scale. Each item opens its few choices, as a filter does.",
				cost: "A click to see a series' settings; the panel changes as the type changes.",
			},
			{
				letter: "B",
				name: "On the chart itself",
				for: "The tab keeps only the type and title. A click on a series in the legend sets its mark and axis; '+ Line' on the axis adds a target; a table's head holds its totals and colours.",
				cost: "A setting is found only by knowing where to click; the panel no longer says how the chart is drawn (standard 6); targets on a small card.",
			},
			{
				letter: "C",
				name: "Shapes first, details under",
				for: "A gallery of named shapes made from the chart's values ('Stacked bars and a line', 'Bars to 100%', 'Pie of the period'); one click sets them all, and a short Adjust list follows.",
				cost: "Thumbnails to draw and keep; a combination outside the gallery needs Adjust anyway, so there are two ways to one setting.",
			},
		],
		pick: {
			letter: "A",
			why: "Every option is an item, opened and changed the way a filter is, so the Chart tab adds no new grammar; showing only the type's sections keeps it short. frappe-ui's charts already draw every option (series type and axis, stacked and normalized, reference lines), so nothing here is drawn by us.",
		},
		touches:
			"spec part 11 (`Chart.options`, a strict reader), chart_tab.vue (sections by type), chart_config.js (series, stacked, referenceLines from options), the table's totals and colour scale.",
	},

	// ---- the third round (ticket 100): Saqib's picks of 29 Nov asked for three drawings
	{
		id: "group_editor",
		round: 3,
		wide: true,
		title: "The group's editor, and where order and top N live",
		ask: "Choice 5 again. Saqib: 'in A, the group by item need to open the group by editor, it opening order picker is weird'. In every idea a click on a group opens the group's own editor, on its field. The ideas differ in where the order (largest, A to Z, my order) and the top N with Other live. Try both cases: SQ01, the statuses in the process's order, and a top 10 of customers. The Chart tab holds the card's description and the switch for its period line (his answer to choice 8).",
		ideas: [
			{
				letter: "A",
				name: "In the group's editor, under the field",
				for: "One place for everything about a grouping: its field, then its order, then how many show and whether the rest are Other. The item says it back: 'my order', 'largest first · top 10, Other'. SQ01 is the editor's My order list; the top 10 is two choices in the same editor.",
				cost: "The editor is taller (320px with My order's list). A person who looks for the order on the result does not find it there; a click on a column head would have to write into this editor (U2).",
			},
			{
				letter: "B",
				name: "On the result's column head",
				for: "The group's editor holds only the field. The order and how many are a small menu on the result's column head, where a list or a spreadsheet keeps them; the item still says them.",
				cost: "A chart has no column heads, so the result needs a table under it, or the menu has no home on a bar chart and on a card. The setting lives away from the panel that holds every other setting (standard 6).",
			},
			{
				letter: "C",
				name: "An Order section, under Values",
				for: "The group's editor holds only the field. Order and Show are two items of their own section, each opened as a filter is, so both are seen without a click.",
				cost: "A section for two settings that most charts leave as they are; with two groupings it must say which grouping each order is for. One more section on a 19rem panel.",
			},
		],
		pick: {
			letter: "A",
			why: "It is Saqib's words: the group opens its own editor, and the order and the top N are part of the grouping, so they sit under its field. Nothing new on the panel. B's column-head menu can come later as a shortcut that writes into the same setting (U2), not as a second home.",
		},
		touches:
			"group_by_section.vue (the item opens an editor step, not the field list), a group editor step on builder_shell/editor_step.vue (field, order, show), state.js (order_by with values, limit and Other on the grouping), item_summary.js group_summary (its order and top N). Spec: nothing new (part 3 and limit exist; 'Other' needs a `limit_other` flag or the rest computed by the screen: not in the spec yet).",
	},
	{
		id: "columns",
		round: 3,
		wide: true,
		title: "One Columns section, and a formula box over a row's fields",
		ask: "Choices 10 and 12 as one. Saqib: 'formula box (like 13's) but what if the new column need a field from another related table, and isn't this similar to 12's column section? if yes, then a single \"column\" section is fine after source'. One Columns section after Source holds a list's shown columns and the new columns a formula makes; switch the result between a list and grouped. The box is choice 13's chips over fields: + Field… opens the step picker, a linked record's field too (UR25: Customer › Territory › Parent Territory); the functions are the kinds the engine has (ticket 93). Each idea keeps a formula in those kinds and says how, under the box. Open a case's formula from the row above the frame, or type one.",
		ideas: [
			{
				letter: "A",
				name: "One line, functions inside functions",
				for: 'Any formula the kinds can hold, as one line: if (days between (Date, Delivery Date) > 14, "Late", "On time"). It is kept as two columns, the first feeding the second, and reopens as the line it was. In a list the new columns sit among the shown ones, where the person puts them; grouped, the section lists the new columns only.',
				cost: "The spec needs one key: `part_of` on a column that feeds another, so the screen shows one item and reopens one line (a KEY_VERSIONS entry). Up to 3 deep. A long line wraps in a 320px box.",
			},
			{
				letter: "B",
				name: "One function a column",
				for: "Each column is one function over fields and other new columns, so it is kept as exactly one of the engine's kinds and the spec needs nothing new. To nest, a person makes the inner column first and uses its chip: Late or on time over Days to delivery. The section keeps new columns at its end, under 'New columns'.",
				cost: "A formula inside a formula is refused with what to do ('make days between (Date, Delivery Date) a column of its own first'). A column that only feeds another shows in the list too.",
			},
			{
				letter: "C",
				name: "A formula, and an if as condition rows",
				for: "Numbers, dates and words are typed as in A; 'Words by conditions' makes an if as rows: a field, how it compares, a value, 'and'/'or' between rows (as 11C), and the word it gives. Kept as one if with its conditions as the spec's filters, any-of for 'or'.",
				cost: "Two ways to write an if in one box. A condition on a computed value (days between > 14) needs that value as a column first. A condition row is the filter's grammar drawn again inside the editor (the step picker cannot open a condition step from an editor yet).",
			},
		],
		pick: {
			letter: "A",
			why: "It is the box Saqib asked for: one line, like 13's, with fields reached through the picker, and a formula is written as a person thinks it. The kinds stay the only thing the engine runs, so nothing in the engine changes; the cost is one key in the spec, `part_of`, to keep a nested formula one item. B is the fallback with no spec change.",
		},
		touches:
			"a Columns section after Source (explore/columns_section.vue grows the new columns; values_section.vue gives way in a list as L1), a formula box editor step (a chips line on builder_shell's editor step, the functions, + Field… through pick_field), a reader from chips to the kinds and back (round3/row_formula.js is the drawing of it), every field level (a 'New columns' group). Spec: A adds `part_of` (B and C nothing). builder_shell/step_picker.vue: → into a Link's fields inside an editor's field step loses the editor's question; fixed when this is built (round3/fields3.js says how).",
	},
	{
		id: "second_step",
		round: 3,
		wide: true,
		title: "The way to a second step",
		ask: "Saqib on choice 7: 'A is fine but \"then of N customers\" would need extra query, a split is fine, but i don't like the \"+ group again\" because it would be a rarely done action shown always'. The divider names the step by what it works on, without a count. The ideas differ in where 'Filter the result' and 'Group the result again' live before a second step exists: not shown always, and still found by the person who needs it. UR30: invoices by customer and month; then only the months over ₹ 10 L; then those months counted per customer (RP-D1 is the same path by week).",
		ideas: [
			{
				letter: "A",
				name: "In the pickers a person already opens",
				for: "Filters' + lists the fields, then 'The result's values' (Sum of Net Total: more than ₹ 10 L filters the result). Group By's + ends with 'Group the result again…', as it ends with Related records. The person who wants it is already in that list.",
				cost: "A result filter and a row filter start in one list, told apart by their group heading; the person who does not open a + never learns the second step exists.",
			},
			{
				letter: "B",
				name: "A ⋯ menu on the Values heading",
				for: "One small button beside Values' +, with a tooltip: 'Work on the result: filter it, group it again'. Both ways in one place, next to what they work on.",
				cost: "A menu that says nothing until opened; a ⋯ on one section and not the others breaks the one-control-per-section rule (N7).",
			},
			{
				letter: "C",
				name: "On the result's column heads",
				for: "Each head of the result is a menu: sort it, filter by it ('only months over ₹ 10 L'), group these rows again. The person who looks at the numbers acts on them where they are.",
				cost: "Found only by clicking a head; a chart has no heads (the table under it, or the legend, would carry them). The panel shows the second step only after it is made.",
			},
		],
		pick: {
			letter: "A",
			why: "It adds no control: the way to a second step is one more group in pickers that exist (P4), the shape Related records already has. Filters and Group By are where a person goes with 'only the big months' and 'count them per customer'. C can come later as a shortcut from the result, writing the same step.",
		},
		touches:
			"explore_screen.vue (the foot's two buttons go), filters_section.vue and group_by_section.vue (a last group in their root level that starts the next step), step_sections.vue (the divider without a count, already 'Then, of the result …'), use_explore.js add_after.",
	},
];
