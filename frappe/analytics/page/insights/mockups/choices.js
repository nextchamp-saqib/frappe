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

	// ---- the fourth round (ticket 138): five things wait for a drawing before they are built
	{
		id: "currency_said",
		round: 4,
		title: "Where a number says its currency",
		ask: "The spec has `currency` on a value, on an arithmetic new column and on a Metric (ticket 136): a currency code ('INR'), a path of Links to a Currency ('warehouse.company.default_currency'), or an amount whose currency the number shares ('base_net_total'). No screen sets it. Bin's Stock Value is a Float: summed by Warehouse it adds ₹ of Kaveri Traders and $ of Kaveri Traders Inc. as one plain number. Three places: that value, a new column Qty × Rate, and the Metric 'Stock Value'.",
		ideas: [
			{
				letter: "A",
				name: "A row in the value's list, only where the field does not say it",
				for: "The value's list (A1b) gains 'Its currency…' under 'This value', and the new column's editor and the Metric's panel the same row. It shows only for a number whose field does not say its currency (a Float, a Currency field without options). One step lists the three forms in a person's words: each row in its own record's currency (the Links that reach a Currency, found for them: 'Warehouse › Company's currency'), one currency for every row (₹, $, …), or the currency of an amount of the same row. The item then says it ('Stock Value · each warehouse's company').",
				cost: "Found only by a person who knows the number is money and opens the value: until then a sum over ₹ and $ shows as one plain number, with nothing to say it may be wrong. One more row in the value's list (drawn with its first group only).",
			},
			{
				letter: "B",
				name: "'Show as' on every value: Number, Percent, Amount in…",
				for: "One control for a value's unit, the same as the new column's 'Show as' (ticket 131), on every value, a new column and a Metric. 'Amount in…' goes on to the three forms.",
				cost: "Shown on every value, also where the field already says its currency (then off, with why: 'Grand Total says its currency: the invoice's'); a rare setting shown always. Not drawn here, as no case's field says its currency. A percent in the same list is a later step, drawn off.",
			},
			{
				letter: "C",
				name: "The result asks, where it matters",
				for: "When a number's field does not say its currency and the rows reach two companies of different currencies, a line over the result says so, in the refusal's own shape: 'Stock Value may be money: these warehouses are of 2 companies, in ₹ and $.' Its buttons are the paths found ('Each warehouse's company's currency') and 'It is a plain number'. A pick writes the key and the result refuses or shows as U1 says. Found by the person who sees the number, at that moment.",
				cost: "The engine guesses: a Link to Company in reach is a hint, not proof, and a count of items would be asked too until 'a plain number' is said (written as `format: \"number\"`, no new key). Only the path forms are offered there; a code or an amount needs the value's list anyway. On the Metric only the invoice's currency is offered, in every idea: its invoices are in ₹ and $, so a code would relabel them, and its refusal has one way, as a custom Float has no company-currency twin (U1 offers a way only where it applies).",
			},
		],
		pick: {
			letter: "A",
			why: "A rare setting not shown always, in the list a person already opens to change a value; C's line as a shortcut to it where the rows reach two currencies, as choice 18 took A with C as a shortcut. B shows a control on every value for a setting few need.",
		},
		touches:
			"A: values_section.vue (a row in the value's list), new_column_editor.vue ('Its currency' grows the two other forms), metric_panel.vue; a level of currency forms in builder_shell/levels.js, fed by a list of the Links that reach a Currency (a small API reading the meta). C adds a hint in the result (the engine says `currency_unsaid` when a Link to Company reaches two currencies). Spec: none new; `currency` (ticket 136); C's 'plain number' is `format: \"number\"`.",
	},
	{
		id: "pivot",
		round: 4,
		title: "A pivot, rows by columns, and its totals",
		ask: "The largest display gap of the real charts: 82 builder-made pivots, none covered (coverage.md, 30 Nov). A step grouped by Customer and Month is the same result in every idea; the ideas differ in where the person says Month goes across, and where the total row and the total column are switched on. Net Sales by Customer by Month, last 6 months. The second case is in the invoice's currency: Gulf Fasteners LLC is billed in $, so the sum is refused (U1), and 'One number per currency' gives a row per customer and currency and a total row per currency. Try it at 390: the table scrolls sideways.",
		wide: true,
		ideas: [
			{
				letter: "A",
				name: "Group By says Down and Across",
				for: "As Insights' Table has Rows and Columns: the groupings are under 'Down' and 'Across', and a grouping's own list ends with 'Down, a row each' and 'Across, a column each'. What goes across is said where the groupings are. Totals are the Chart tab's Totals, as the total row is today.",
				cost: "Group By has two parts for a table and one for a chart: a chart's second grouping is its split, so Across would mean nothing there and is hidden; the Data tab then reads differently by chart type.",
			},
			{
				letter: "B",
				name: "The Chart tab of a Table says what goes across",
				for: "Data asks the question (by Customer, by Month); the Chart tab says how the table lays it out, as a split says how a chart draws it (H1: a type shows its own sections). A Layout section with two items: Across (Month, Customer, or nothing) and Totals (row, column, both, none). Nothing new on the Data tab.",
				cost: "One more section on the Chart tab, shown for a table of two groupings only; a person looking in Group By for 'columns' does not find it there.",
			},
			{
				letter: "C",
				name: "From the result's heads",
				for: "Each head of the table is already a menu (S5's shortcut, built by ticket 130; its sort, filter and group-again rows are left out here): a grouping's head gains 'Spread across, a column each', a month's 'Add a total column' and 'Add a total row'. The person acts on the table where they read it. The Chart tab reads back what was done.",
				cost: "Found only by opening a head; a chart has no heads; turning it back is in the menu of a head that moved. A third way to the same setting.",
			},
		],
		pick: {
			letter: "B",
			why: "Group By stays one list on every chart type, and the table's layout sits with the table's other options (its total row, its colour scale), where Insights also puts it (its Table options). C can come later as a shortcut from the heads that writes the same two keys.",
		},
		touches:
			"list_table.vue draws it as is (columns made from the result; the foot row already takes a line per currency); chart_tab.vue (a Layout section for a Table of two groupings); chart_config.js (a Table's columns from `across`, a column limit with a line saying the rest is not shown); result_view.vue. Spec: two new keys, `options.Table.across` (the grouping read across) and `options.Table.total_column` (bool), with KEY_VERSIONS entries; `options.Table.totals` stays the total row. The engine is untouched. Not in any idea: a pinned first column at 390 (list_table has none; Insights pins).",
	},
	{
		id: "compare_several",
		round: 4,
		title: "A Number card of several values, each against the period before",
		ask: "RP-D3 and RP-D5 stop here: four numbers for last week, each against the week before. The numbers are right (ticket 131); a card of several values shows no change. A card of one value shows its change today, under its figure, from the same result (the step's last period and the one before). Invoices 3 (as the week before), Paid 3 (+200%), Paid share 100% (+66.7 pts), Days to pay 20 (−20%, where fewer is better). See it at 390 too.",
		ideas: [
			{
				letter: "A",
				name: "Each figure with its own change under it",
				for: "A card of four reads as four cards of one: the label, the figure, the arrow and the change, and 'vs week of 16 Nov' once for all. The shape a person already knows from one value's card. At 390 it wraps two by two.",
				cost: "An arrow under each figure, in its own colour or grey; a figure and its change need two lines, so a card of five values is tall.",
			},
			{
				letter: "B",
				name: "A row each: the label, the figure, its change",
				for: "The values read down as a short list, the change at the right of each row: four values or eight fit the same card, and the eye runs down one column of changes. Fits a phone.",
				cost: "Not the shape of one value's card: the figure is smaller (text-xl), and a card of two values looks like a table, not a number.",
			},
			{
				letter: "C",
				name: "Both weeks, and the change",
				for: "A small table: This week, Week before, Change. The change can be checked by eye, and 'Paid share' says its points against a percent, so nothing is read wrong.",
				cost: "The most to read; the figures are smallest; on a dashboard a card of numbers becomes a table card, and a table chart already does this.",
			},
		],
		pick: {
			letter: "A",
			why: "It is one value's card, repeated: nothing new to learn, and number_card.vue already lays several figures side by side; each gains the delta line it draws for one. B when a card has more than four values could follow.",
		},
		touches:
			"builder_shell/number_card.vue (a delta per figure: `figures[k].delta`), chart_config.js number_config (a change for every metric, not the first only), metric_tile.vue unchanged. Spec: none new; `time.interval` with a range already gives the two periods; each value's `good_direction` colours its arrow.",
	},
	{
		id: "check_names",
		number: "22a",
		round: 4,
		title: "Small editors: the names of a Check's two groups",
		ask: "Grouped by a Check (Is Return), 'Yes and No, named…' opens the ranges editor today, with rows 0 to 0 and 1 to 1. Name them 'Sales' and 'Returns'.",
		ideas: [
			{
				letter: "A",
				name: "Two names, Yes and No",
				for: "An editor of two rows: 'Yes is called' and 'No is called', each a text input with Yes or No as its placeholder. Nothing about ranges.",
				cost: "One more editor to keep; a Select field's values (Draft, Paid…) get no names this way.",
			},
			{
				letter: "B",
				name: "A name for any group's value",
				for: "The group's list ends with 'Name its values…': a row per value the result has (Yes, No; or Draft, Paid, Overdue…), each with a name to type. A Check is one case of a general thing.",
				cost: "A new key (a group's `names`: value to name), for a need the cases show only for a Check; a long list of values is a long editor.",
			},
			{
				letter: "C",
				name: "The ranges editor, said in a Check's words",
				for: "The editor of today, its rows fixed at Yes and No: From and To go, the rows read 'Yes' and 'No', and the name is the only thing to type. Stored as today.",
				cost: "Still the ranges editor underneath: its 'Add a range' and ×, hidden here, must be kept out for a Check only.",
			},
		],
		pick: {
			letter: "A",
			why: "Two inputs for two names is all the job asks; stored as the two ranges it is today (1 to 1 'Returns', 0 to 0 'Sales'), so nothing changes in the spec. B waits until a case names a Select's values.",
		},
		touches:
			"A, C: group_by_section.vue (the Check's 'Yes and No, named…' opens a names editor in place of ranges_editor.vue). B: a names editor for any group, and a spec key `names` on a group (a KEY_VERSIONS entry). Spec, A and C: none new.",
	},
	{
		id: "my_order_long",
		number: "22b",
		round: 4,
		title: "Small editors: My order for a long list",
		ask: "My order is frappe-ui's Tree, flat and draggable, with Alt+↑ and Alt+↓ (ticket 130). For 24 customers it has no grip to see, no search, and a value at the end takes 23 moves. Put Jaipur Timber Works and Sunrise Cables first.",
		ideas: [
			{
				letter: "A",
				name: "The Tree, with a grip, a search and the highlight that follows",
				for: "Today's list, finished: a grip on each row, a search on top that narrows the rows (a move then moves among those shown), and after a move the highlight stays on the moved row, in view.",
				cost: "Still one move at a time: the 24th to the top is 23 presses or a long drag past the list's edge.",
			},
			{
				letter: "B",
				name: "Move to the top, by search",
				for: "A search on top; a found row has 'To the top' (Enter), and the moved row goes to the top of the list. The rest keep their order. A few values that matter go first in a few keys, without a drag: the last one first.",
				cost: "Only 'to the top', so values are placed last-first; a value placed in the middle still needs a drag or Alt+↑; the row's button is one more target per row.",
			},
			{
				letter: "C",
				name: "Mine first, the rest after",
				for: "Two parts: 'In my order', the values the person placed, and 'The rest, A to Z', which the spec already puts after the listed values. A search adds a value to 'mine'; × gives it back to the rest. A long list needs only its few placed.",
				cost: "Two lists to understand; a value not placed moves when its name changes (A to Z), which a person who wanted every place fixed must know.",
			},
		],
		pick: {
			letter: "C",
			why: "It is what the spec stores (the values listed, then the rest A to Z), so the editor shows what is kept; for 24 customers the job is two adds, not 40 moves. A is the smaller change if the long list is rare.",
		},
		touches:
			"explore/order_section.vue (My order's editor). C: two lists on frappe-ui's Tree and the step picker's search. Spec: none new; `order_by` with `values` (spec part 3), the rest after them.",
	},
	{
		id: "show_popovers",
		number: "22c",
		round: 4,
		title: "Small editors: the Show and Slices popovers",
		ask: "Show (the Order section) and Slices (the Chart tab of a pie) are one setting and open one editor today: a TabButtons All / The first, a number, 'The rest as one row, Other', Apply. It has no head and no key hints, opens with blank height above it at 390, and 'All' needs Apply. Open Show and Slices; set the first 5 with Other; then All.",
		ideas: [
			{
				letter: "A",
				name: "A list, as every picker",
				for: "The picker's own list (P1): 'All', 'The first 5', 'The first 10', 'The first 20', 'Another number…'. A pick applies and closes; the search names the step ('Show…'); the foot has the keys. 'The rest as Other' is a row of its own under them that turns on and off.",
				cost: "A switch in a list is not a pick: it is drawn as a check row ('✓ The rest as one row, Other'), which no other list has.",
			},
			{
				letter: "B",
				name: "The editor, with a head and keys",
				for: "Today's editor kept, finished: a head with its name ('Show'), the key hints at its foot, as tall as it is, and 'All' applies at a click; Apply only for a number.",
				cost: "An editor's head at the first step is new in the step picker (only later steps have one); two ways to apply in one editor.",
			},
			{
				letter: "C",
				name: "frappe-ui's Dropdown",
				for: "frappe-ui's own menu: the numbers as items, the current one marked as frappe-ui marks it (a highlight, no check), 'Another number' a submenu of more, and Other as its switch item, which keeps the menu open. Its keys, focus and look are frappe-ui's.",
				cost: "The only setting of the panel that opens a menu, not the picker (N7: one picker); a number not in the menu cannot be typed: a Dropdown has no input.",
			},
		],
		pick: {
			letter: "A",
			why: "One picker behaviour (P1, P5): a pick applies, the head and the keys come with it, and its height is its list's. Saqib's 'fewer clicks for the common change': All, 5, 10 and 20 are one click.",
		},
		touches:
			"explore/show_editor.vue gives way to a list level (builder_shell/levels.js), with 'Another number…' as an editor step; chart_tab.vue's Slices opens the same level. A check row in option_list.vue for 'The rest as Other'. Spec: none new (`limit`, `other`).",
	},
	// ---- the fifth round (ticket 179): the Dataset screens, before any is built
	{
		id: "dataset_write",
		number: "24",
		round: 5,
		wide: true,
		title: "Where Datasets live, and how one is written",
		ask: "A Dataset is a named table of rows that a SQL query gives, for when the rows a person needs are not one DocType's: a count joined from two tables, a union, a figure only SQL can make. Once saved, it is explored and charted like a DocType. A System Manager writes it: the query, then each column's type (a Link column names the DocType its values are records of, which is the one place a join is defined; a Currency column names its currency), then the roles that may read it. The sample is a Dataset over two framework DocTypes, ToDo and Comment, and a saved one over sales invoices. Try a new one from empty ('Type the sample query', then Run), the wrong guess (assigned_to holds Users and is guessed Data), a saved one, the four refusals, and 390. Not drawn in any idea: a column's label, made from its name as the backend makes it (assigned_to → Assigned To), and changed on the Desk form until a page offers it.",
		ideas: [
			{
				letter: "A",
				name: "A page like a Metric's",
				for: "The query and its rows at the left, a panel at the right with Columns, Readers and Description, as a Metric's page has its result left and its parts right. A column is an item: its type at the right, a click opens the type picker (a Link goes on to its DocType, a Currency to its currency). Everything is on one screen, made of the parts Explore and a Metric already use.",
				cost: "A wrong guess is spotted by reading the panel against the result, two places apart. Nine columns or more scroll the panel. At 390 the panel goes under the rows.",
			},
			{
				letter: "B",
				name: "Three steps: Query, Columns, Readers",
				for: "One step at a time, in the order the work is done. Columns is a table of a row a column with its first values beside its type, so a wrong guess shows next to the values that prove it. A first run goes on to Columns by itself.",
				cost: "A saved one is reopened at Query, and a change to its readers is two clicks away. Three tabs for what is often one change. A wizard where Desk's forms and Explore have none.",
			},
			{
				letter: "C",
				name: "The result is the editor",
				for: "Each head of the result says its column's name and type, and its menu sets the type, as a result's head already offers sort and filter (S5). The type is read beside the values. Readers are a frappe-ui MultiSelect over the query; the description is in the ⋯ menu.",
				cost: "A head is cut on narrow columns ('assigned_to · Link · User'), and a menu on a head is found only by opening it. A Link or Currency goes from the menu to a picker: two surfaces. The description is hidden.",
			},
		],
		pick: {
			letter: "A",
			why: "The familiar page: a Metric's layout, the panel's items and its type picker, with nothing new to learn and no step to go back to. B's first values beside a type are the best help for a wrong guess: A takes them as the type picker's hint where a column's first values are a DocType's names ('Link · User, every one of the first 100').",
		},
		touches:
			"A new page `page/insights/dataset/` (dataset_screen.vue on the Metric page's layout: builder_shell's Section and Item, picker_popover with a types level and the DocType list, list_table.vue for the rows), a Datasets list beside metrics_list.vue under Definitions, and the router. Server: a `run` method that runs an unsaved query under the same guards as a save and gives the first rows, the columns with their guessed types, the row count and the time; a check of the first 100 values of a Data column against a few DocTypes' names, for the Link hint. The Desk form stays for what the page does not show. Spec: none (a Dataset is its own document).",
	},
	{
		id: "dataset_explore",
		number: "25",
		round: 5,
		wide: true,
		title: "A Dataset as a thing to explore",
		ask: "To a person exploring, a Dataset is one more thing whose rows they can count, group and chart, next to the DocTypes they know. Three things differ, and only three: its rows are read from its query each time it opens (not kept), a row is not a document so it does not open one, and it is read only by the roles its writer listed. A Link column works as a Link field does: its DocType's fields are one step away (Assigned To › Full Name). The ideas differ in where Home and Explore's source picker put Datasets, and in how Explore says what differs. See it as a reader (Meera, a Projects User), as a person without the role (Ravi: the same lock as a DocType's), and with a query that now fails.",
		ideas: [
			{
				letter: "A",
				name: "A group of their own, as Metrics have",
				for: "The picker lists 'Datasets' after 'Often explored', as it lists Metrics; on Home a Dataset is a card among the DocTypes, by use, its line saying 'Dataset · 1,284 rows'. In Explore the rows' foot says they were read from its query now, and how long it took. The word is said where it is met, once.",
				cost: "A person meets a new word. A Dataset over ToDo is not found by searching 'todo' unless its name or description says it.",
			},
			{
				letter: "B",
				name: "No group: beside the DocType it reads",
				for: "Nothing to learn: a Dataset is listed under the module of the first table its query reads, beside that DocType ('Open Assignments, reads ToDo'), and in 'Often explored' when used. Its icon alone tells it apart. Explore says what differs only in the source's About (ⓘ).",
				cost: "A query over three tables sits by the first; a Dataset of a Data Source (later) has no DocType to sit beside. A person is told the rows are read each time, and why a row does not open, only if they open About.",
			},
			{
				letter: "C",
				name: "A place of their own",
				for: "Home has a 'Datasets' row of cards under Explore, with one line of what they are; the picker ends with 'Datasets…', a step into them. Explore of one opens with a line saying the three differences. A System Manager sees every Dataset there.",
				cost: "One more row on Home and a step in the picker for a few tables; a person must know a Dataset is not a DocType to find it. A line over every Dataset's result.",
			},
		],
		pick: {
			letter: "A",
			why: "As Metrics are offered today: a group in the same picker and a card on Home among the DocTypes, by use; the person meets the word where they see it, and nothing else changes. B hides the reason a row does not open; C puts a separate place in front of a few tables. A takes C's honesty in one short foot line, not a banner.",
		},
		touches:
			"builder_shell/levels.js `source_level` (a Datasets group fed by `get_sources`, which ticket 178 gives a reader), home.vue (a Dataset card among the often explored: the use counts take a Dataset), explore/state.js (a Dataset step as a source: its columns as fields, a Link column's DocType fields through `describe_source`), result_view.vue (the foot line, no row link for a Dataset), result_state.vue (the lock and the failed query as they are). Spec: the `dataset` key of decision 4 B; nothing new.",
	},
	{
		id: "dataset_readers",
		number: "26",
		round: 5,
		wide: true,
		title: "Who reads a Dataset, said honestly",
		ask: "A Dataset's role list is its only gate. A reader with one of its roles reads every row its query gives, and what limits that person on the DocTypes the query reads does not apply: a DocType's own rules (ToDo shows a person only their own ToDos) and User Permissions (a Sales User limited to one Company). An empty list means System Manager only. The ideas differ in when the writer is told this, as they add a role, and in whether a reader is told anything. Add a role to Open Assignments (over ToDo) and to Submitted Invoices, then see what a reader sees.",
		ideas: [
			{
				letter: "A",
				name: "A line beside the roles, always",
				for: "Under Readers one grey line says it in the Dataset's own terms ('Each reader sees all 1,284 rows. On ToDo most people see only their own ToDos: that limit does not apply here'). Adding a role is one pick. A reader is told nothing: the rows are what the writer chose.",
				cost: "A line read once and then not seen. It says 'most people' without saying who; the writer must know their site's permissions to weigh it.",
			},
			{
				letter: "B",
				name: "A step when a role is added",
				for: "Picking a role opens a step in the same picker: how many people hold it, and what they will see that they do not see on the DocType ('On ToDo, 11 of them see only the ToDos assigned to them or by them; here they see everyone's'), then 'Add as readers'. The item then says '12 people · all rows'. A reader is told in the source's About.",
				cost: "One more click for every role added; a step that says the same thing each time is soon clicked through. Counting who sees less on a DocType runs a permission check per person (capped, said 'about' above a few hundred).",
			},
			{
				letter: "C",
				name: "Who, by name",
				for: "Under the roles: how many people read it and how many of them see fewer rows on the DocType; 'See who' lists each person, their role, what they see on the DocType and here. Nothing stands between the writer and a pick. A reader sees one line over the rows.",
				cost: "The same per-person check as B, for every reader, each time the page opens. A list of people where most writers want a yes or no. The reader's line is on every view.",
			},
		],
		pick: {
			letter: "A",
			why: "Saqib does not want complexity pushed to the person: A says the one rule in the Dataset's own terms, where the roles are, without a step or a list, and a reader is not burdened with how a writer chose. B's count of who sees less is the honest number; it can join A's line later ('11 of the 12 see only their own on ToDo') once the per-person check is measured cheap.",
		},
		touches:
			"The Dataset page's Readers section (choice 24's panel): A adds a line from what the query reads (its tables, from Link columns and the FROM; a DocType with a permission query or User Permissions in use is named). B and C need a server method that counts, for a role's people, who has a permission query condition or User Permissions on those DocTypes (frappe.permissions; capped). C's list is a Dialog with the island's table; the reader's line goes in result_view.vue. No spec change; no stored key.",
	},
	// ---- the sixth round (ticket 185): the Data Source screens, before any is built
	{
		id: "source_connect",
		number: "27",
		round: 6,
		wide: true,
		title: "Where Data Sources live, and how one is connected",
		ask: "A Data Source is another database this site reads: a support system's MariaDB, a web shop's Postgres. A System Manager gives its type, host, port, database, an account and its password, tests the connection and saves it; Datasets then read their rows from it. Nobody else sees it: a reader of a Dataset meets its name at most. The password is kept and never shown again, to anyone; it can only be replaced. The ideas differ in where this happens. Try each case: none yet, a new one (fill the fields, pick what the far side does on a test above the frame, then Test Connection), saved ones (reopen Helpdesk, or Web Shop whose last test failed; Delete is refused while Datasets read it), and what someone who is not a System Manager sees.",
		ideas: [
			{
				letter: "A",
				name: "A page of its own, under Definitions",
				for: "Definitions › Data Sources, beside Metrics and Datasets: a list like theirs, and a page laid out as a Dataset's, the fields at the left and a panel at the right with the last test (when, what failed, what the account may do) and the Datasets that read it, ending with 'New Dataset on it'. Test Connection is in the head, as on the Desk form. Familiar: it is the same family as the pages beside it.",
				cost: "A sidebar item for a thing a site makes once or twice, shown to System Managers only. A new page and a list to build and keep polished.",
			},
			{
				letter: "B",
				name: "A dialog from the Datasets list",
				for: "No place of its own: the Datasets list's More menu has 'Data Sources…', a dialog that lists them with 'New Data Source…' at the end; a source opens in the same dialog with its last test, its fields, Test Connection and Save. A rare thing is reached where it is used, and nothing is added to the sidebar.",
				cost: "Found only through a More menu. A dialog holds the whole form, so it is tall. Which Datasets read a source is a sentence, not a list to open.",
			},
			{
				letter: "C",
				name: "Met only when a Dataset needs it",
				for: "The Dataset page's 'Reads' menu lists this site's database and the saved sources, then 'Connect another database…', which turns the page into the connection's step (Test Connection, then 'Connect and use it'). A saved source is changed from the same menu ('Helpdesk's connection…'). A System Manager meets the connection's fields only when a Dataset needs another database.",
				cost: "No list of sources anywhere: one with no Dataset yet is out of sight. Changing a connection starts from a Dataset that reads it. Deleting one is a step inside a Dataset's page.",
			},
		],
		pick: {
			letter: "A",
			why: "The same family as the Datasets and Metrics beside it: a list, a page laid out as a Dataset's, the last test and the Datasets on it in the panel, where a failed test is read again later and a delete is refused with its reasons. It is shown to System Managers only, so nobody else meets it. B hides a source behind a More menu and puts a tall form in a dialog; C leaves a source with no Dataset out of sight.",
		},
		touches:
			"A: a page `page/insights/data_source/` (the form of frappe-ui FormControl and Password, the panel's Connection and Datasets sections of builder_shell's Section and Item), a list beside datasets_list.vue on record_list.vue, a sidebar item shown to System Managers, and the router. B: a dialog on datasets_list.vue. C: a Reads menu and a step on dataset_screen.vue. Server, every idea: the DocType and `test_connection` (ticket 184) as they are; a method that tells the page which Datasets read a source; a save that refuses a private address with the guard's words. Spec: none.",
	},
	{
		id: "source_dataset",
		number: "28",
		round: 6,
		wide: true,
		title: "A Dataset on a Data Source",
		ask: "A Dataset reads either this site's database or a Data Source, and holds either SQL in that database's own dialect (MariaDB's or Postgres's, run there as written) or one table, read whole. Its columns are found from what it reads and typed as guessed; the writer confirms them as on any Dataset page, and a Link column is where a join is defined, once (raised_by holds email addresses that are names of User on this site). A reader of the Dataset sees the source's name at most: never its host, its account, its table or its SQL. The ideas differ in how a writer gets to a Dataset on a source. Try a table (pick tickets, then fix raised_by from the hint at the top of its type list), SQL on a source ('Type the sample query', then Run), the source down while writing, and what a reader sees. In every idea, a table over 100,000 rows (sla_events) is refused with a way to SQL.",
		ideas: [
			{
				letter: "A",
				name: "Reads and kind at the top of the Dataset page",
				for: "The Dataset page as it is built, with one row at its top: Reads (this site's database or a source), the kind (One table or SQL), and for a table a picker of the source's tables with their row counts. Everything else is the page Saqib picked in 24 A: the rows, the Columns panel with its type picker, Readers.",
				cost: "Three controls before the rows on a page that had one box. A table is picked by name, its columns seen only once it is read.",
			},
			{
				letter: "B",
				name: "Begin by browsing",
				for: "New Dataset opens a browser: the databases, a database's tables with their row counts, a table's columns with the type each will be read as; 'Make a Dataset of tickets' opens the Dataset page on it. 'Write SQL instead…' ends the tables list. A writer sees what is there before choosing.",
				cost: "A step before every new Dataset, also those on this site's database. The browser is a screen of its own to build. Changing a saved Dataset's table goes back to it.",
			},
			{
				letter: "C",
				name: "From the source's own page",
				for: "The source's page (27 A's, with a Tables tab added beside Connection) lists each table with its rows and columns, and 'Make a Dataset'; 'New SQL Dataset on Helpdesk' ends the list. A System Manager who just connected a database finds what to do next on the same page.",
				cost: "Needs 27 A's page. A writer who starts from the Datasets list has no way to a source's table there. Two places make a Dataset.",
			},
		],
		pick: {
			letter: "A",
			why: "One Dataset page for every Dataset, the one picked in 24 A, with where its rows come from said at its top: a Dataset on another database is not a different thing to learn. B's best part, a table's row count before it is picked, is in A's table picker; C's Tables list can join 27 A's page later as 'New Dataset on it' does.",
		},
		touches:
			"dataset/dataset_screen.vue: a top row (a Reads Dropdown of Data Sources for a System Manager, TabButtons for the kind, a table picker on builder_shell/picker_popover.vue fed by `get_tables` with row counts); the SQL box's line names the source and its dialect (sql_box.vue takes it as a prop). Server: `get_tables` gains each table's row count (information_schema's estimate); the rest is ticket 184's (`run_dataset_query` with `data_source`, `kind`, `table`). B: a browser screen; C: a Tables tab on 27 A's page. Spec: none.",
	},
	{
		id: "source_fails",
		number: "29",
		round: 6,
		wide: true,
		title: "When a Data Source fails, where a number is read",
		ask: "A Dataset on a Data Source is read live, so a card, a chart or Explore of it fails when the other database is down (nothing answers within 5 s), slow (its query passes the 15 s limit), or now refuses its login (its password was changed there). A reader is told one neutral sentence, the same for every reason: no host, no account, no database's words. A System Manager is told the reason and given one way to fix it: the source, or the Dataset whose query is slow. Cards on this site's own data are read as always. The ideas differ in where this is said and where Retry is. Try each place, each reason, and each viewer; Retry reads again (and fails again: the source is still down).",
		ideas: [
			{
				letter: "A",
				name: "In each card, as any failure is",
				for: "The failed state every card, chart and result has today (frappe-ui's chart card error): the card's own sentence in red with Retry in it, and for a System Manager the reason and 'Open Helpdesk'. Nothing new: a source that fails is one more reason a card fails.",
				cost: "A dashboard with five cards on one source says it five times, in red, to a reader who can do nothing about it.",
			},
			{
				letter: "B",
				name: "One note for the page",
				for: "One Alert at the top of the dashboard, chart or Explore names what could not be read, with Retry (and for a System Manager the reason and the way to fix it); the cards that read the source say only 'Could not be read just now', quietly. Said once however many cards read it.",
				cost: "A new place for a failure, apart from the card it concerns. A note for one card on a long dashboard sits far from it. The page must gather its cards' failures by source.",
			},
			{
				letter: "C",
				name: "Quiet in place, why on asking",
				for: "The card says 'Not available just now', quietly, nothing more; 'Why?' opens the reason (the neutral sentence for a reader, the cause and the way for a System Manager). Retry is the card's Refresh in its More menu and the page's own refresh at the top, which exist today.",
				cost: "A System Manager must ask to learn the cause. Retry is not where the failure is said. A reader may wait for a card that will not come back soon.",
			},
		],
		pick: {
			letter: "A",
			why: "The familiar thing: a card that cannot be read already says so this way, with Retry where the failure is, so a Data Source adds a reason and not a new place. The backend remembers a failed source for the rest of the request, so the cards fail fast and say the same sentence. B's single note is the better answer for a dashboard of many cards on one source; it can be added later if such dashboards are common.",
		},
		touches:
			"A: nothing new on the cards: builder_shell/result_state.vue and number_card.vue show the backend's sentence (ticket 184's `say_source_failed`), with a second button for a System Manager from a flag the error carries (the source's or the Dataset's name). B: an Alert on dashboard_screen.vue, chart and Explore pages, fed by the cards' failures grouped by source; the cards' waiting state. C: a 'Why?' Popover on the card and result, and Refresh in the card's menu. Server: the error says which source or Dataset failed, apart from its words, so the page can offer the way. Spec: none.",
	},
	// the seventh round (ticket 194): a number that is a level, and the same month a year before.
	// Plain words only on the page: no spec key, option name or engine word.
	{
		id: "balance_said",
		number: "30",
		round: 7,
		wide: true,
		title: "Saying a number is a level, not a total",
		ask: "Some numbers add up what happened in each month, like sales or sign-ups; others are a level that each month carries on from the last, like stock on hand, a bank balance or members today. Whoever defines such a number says once which kind it is, and everyone who picks it after gets the right line without knowing the difference.",
		try: "Try each example above the frame (stock in a warehouse; a club's members, who join and leave; a help desk's tickets, opened and closed) and switch how each month reads. Then see it picked in Explore (the + of Values), on a chart, and what it refuses (click the value, then the + of Filters, and hover the grey rows).",
		ideas: [
			{
				letter: "A",
				name: "A row of its own, under Date",
				for: "The page asks it in plain sight: 'Each month shows: in the month, or at month end'. Nobody defining a number can miss it.",
				cost: "One more row on every number's page, though most never need it. Members and open tickets need a formula of two parts ('joined so far − left so far'): the person must see that themselves.",
			},
			{
				letter: "B",
				name: "Pick the kind first, by its examples",
				for: "Three cards at the top, each with everyday examples: what happens in a month, a level, what is open at a month's end. Members and open tickets ask only when a thing starts and ends; no formula to think of.",
				cost: "Every number's page starts with a question most people answer with the first card. Three kinds to read before the first click.",
			},
			{
				letter: "C",
				name: "Inside the Date row",
				for: "Nothing new on the page: the Date row's own list says how each month reads (in the month, at month end, or open at month end for things that start and end). Once set, the row says it ('Opened to Closed · at month end').",
				cost: "A person must open the Date row to learn the choice exists. Two choices that are not dates live in a list of dates.",
			},
		],
		pick: {
			letter: "C",
			why: "The common path gains nothing: a number of sales looks as it does today, and the few who define a level find it where they already say how the number reads over time. Open tickets and members come without a formula. Where it is picked, on a chart and what it refuses read the same in every idea: 'at month end' beside its name, and the two things it cannot do (a running total, a filter on its own date) greyed with the reason; the number beside it that adds up each month ('Stock moved') can do both.",
		},
	},
	{
		id: "year_chart",
		number: "31",
		round: 7,
		wide: true,
		title: "A year before, on a chart",
		ask: "A chart by month can show this year's months beside the same months last year, like this December's new members next to last December's. Or it can show only the difference: up 12% on last year.",
		try: "Pick an example, then ask for last year where the idea puts it: the value's list (A: click the value in Values), the period (B: click the date in Filters), or the Chart tab (C). Pick both ways, beside it and the change; hover the chart; switch the type to Bar or Table on the Chart tab.",
		ideas: [
			{
				letter: "A",
				name: "On the value",
				for: "Where 'Change' and '% change' already are: the value's list gains 'A year before', and Change asks 'against the month before, or the same month a year before'. Each value can have its own.",
				cost: "Three clicks deep for the change on a year before. A chart of three values asked for last year three times.",
			},
			{
				letter: "B",
				name: "On the period",
				for: "As a shop's or a web analytics' date picker does: the period's list ends with 'Compare with: a year before', beside it or as the change. One click, for every value on the chart; Filters then shows 'Last year' under the period, removed by its ×.",
				cost: "Every value on the chart gets its year before, never only one. A period that is not a date range ('Any time') has nothing to compare.",
			},
			{
				letter: "C",
				name: "A chart option",
				for: "The Chart tab, where how a chart looks is set, gains 'Compare with'. The data stays as it was; only the drawing changes.",
				cost: "A person looking for it among the data does not find it; one who switches the chart to a table may wonder where last year's column comes from.",
			},
		],
		pick: {
			letter: "B",
			why: "The familiar thing: comparing with last year is a choice people make on a date picker in the tools they know, and it is one click. The chart then reads the same in each idea: two lines, this year's and a dashed grey 'A year before', or bars of the change; the table under it gains a column for each, with the month a year before named in it.",
		},
	},
	{
		id: "year_number",
		number: "32",
		round: 7,
		wide: true,
		title: "A year before, on a number card",
		ask: "A number card shows how it changed since the period before: this month's new members, up 12% on the same days last month. For things that come in seasons you want this month against the same days last year instead.",
		try: "Pick a site, then switch to a year before where the idea puts it: from a card's More menu (A: Edit chart, then the Chart tab; C: the two choices at its foot), or the dashboard's period (B). Hover a change to see the days it is against (the card's own tooltip, as today).",
		ideas: [
			{
				letter: "A",
				name: "Per card, on its Chart tab",
				for: "Each card chooses on its own page, where its other looks are set. The card's period line says 'vs a year before' when it does; nothing grows.",
				cost: "Four clicks and a page away for each card. A dashboard of six cards that all want last year takes six edits.",
			},
			{
				letter: "B",
				name: "Once, on the dashboard's period",
				for: "One choice beside the period every card already reads: 'This month · vs a year before'. Every card follows; the cards are unchanged, their tooltips name the days.",
				cost: "All cards or none: one card cannot compare with last year while the rest compare with last month.",
			},
			{
				letter: "C",
				name: "Per card, from its menu",
				for: "Right on the dashboard: a card's More menu says what its change is against, the period before or the same days a year before, the current one marked. No page to open; the card's period line says it.",
				cost: "Each card still on its own. A choice that saves the card sits in a menu people use to open and explore.",
			},
		],
		pick: {
			letter: "B",
			why: "Defined once and fewer clicks: a dashboard compares with last year as a whole, the way its period is set as a whole, and the bar says it once instead of every card. It matches the pick for a chart (31 B): last year is always asked for on the period. A card that alone wants another comparison can be added later from its menu (C).",
		},
	},
	// the eighth round (ticket 229): what the six quiet-screen rules leave open. Plain words only;
	// every idea obeys the rules itself: short labels, explanation behind a click, nothing twice, a
	// dash for nothing.
	{
		id: "explore_cards",
		number: "33",
		round: 8,
		wide: true,
		title: "Home: the Explore cards",
		ask: "The home page starts with the things a person can open and look into, like Sales Invoice or Ticket. Today every card repeats the same icon and a grey line such as '1,000+ rows', so the eye reads the same thing twenty times before it finds a name.",
		try: "Switch the example site above each frame; click a name or the Explore heading; in A, hover a name. The way to all follows 34's pick.",
		ideas: [
			{
				letter: "A",
				name: "Names only",
				for: "Eight quiet tiles, each just a name, like bookmarks in a browser bar. Only a Dataset carries a small mark, as the one kind that differs. How many rows: on hover.",
				cost: "A person who wants to know which is the big one must hover. Two tiles with the same name are told apart only by the mark.",
			},
			{
				letter: "B",
				name: "A list, as Desk draws one",
				for: "Name, kind and rows in columns, said once in the head, the way every other list in Desk looks.",
				cost: "Taller than tiles for eight names, and the kind and rows columns are read by few. The top of home looks like a report, not a start.",
			},
			{
				letter: "C",
				name: "Grouped by kind",
				for: "'DocTypes' and 'Datasets' said once as small headings, the names under each as buttons. Like the folders of a file picker.",
				cost: "Two short groups where one list would do; a site with one Dataset gets a heading for one button. The buttons wrap to uneven rows.",
			},
		],
		pick: {
			letter: "A",
			why: "The familiar thing (bookmarks, a recent-files row): the names are what a person looks for, and nothing else is said for every card. The row count is wanted rarely, so it waits for a hover. In every idea home shows the eight opened most, and the rest are one click away by the heading.",
		},
	},
	{
		id: "see_all",
		number: "34",
		round: 8,
		wide: true,
		title: "Home: the way to all of them, and New",
		ask: "Each home section shows a few dashboards, charts or metrics, and a person sometimes wants all of them or a new one. Today the Dashboards heading has two buttons that look different, 'All dashboards' and 'New Dashboard'; this is one pattern for every section.",
		try: "Switch the example site; click the way to all and the way to a new one in each section.",
		ideas: [
			{
				letter: "A",
				name: "The heading is the link",
				for: "'Dashboards ›': the heading itself opens all of them, as section titles do in app stores and on phones. A quiet + at the row's right makes a new one.",
				cost: "A heading that is a link is found by those who try it; the › is the only hint. The + says what it makes only on hover.",
			},
			{
				letter: "B",
				name: "'All 11' beside the heading, New as the last tile",
				for: "The count says there are more and is itself the link. A new one is made from the end of the list, where it would appear, like 'Another DocType' today.",
				cost: "A dashed tile in every section, even for people who never make one. No count shows where all of them already show.",
			},
			{
				letter: "C",
				name: "The sidebar is the way",
				for: "Nothing to click by the heading: '4 of 11' says there are more, and the sidebar's Dashboards, Charts and Metrics already open them all. New is the page's one button, top right.",
				cost: "A person must know the sidebar holds the list. Only one kind of New has a button; a new chart or metric starts elsewhere.",
			},
		],
		pick: {
			letter: "A",
			why: "Quiet and familiar: one link and one small + per section, the same in every section, and nothing new to read. B's count is worth keeping as the link's hover.",
		},
	},
	{
		id: "metric_card",
		number: "35",
		round: 8,
		wide: true,
		title: "Home: a Metric card",
		ask: "A Metric card shows one number a team tracks, such as this month's sales or the tickets open now. Today one card can carry two numbers (one per currency), a grey 'Dec 2026 (to date)' and a whole sentence when there is nothing yet.",
		try: "Switch the example site and hover each card. In every idea the section says 'This month' once, two currencies show as one figure, and nothing yet is a dash.",
		ideas: [
			{
				letter: "A",
				name: "The number alone",
				for: "Just the name and the figure: the calmest card. Whether it went up or down: on hover.",
				cost: "A drop of a third is not seen until someone hovers; the card says nothing about its direction.",
			},
			{
				letter: "B",
				name: "The number and its change",
				for: "The figure and '+8.4%' beside it, green when better, red when worse, as stock and bank apps show it. The days compared: on hover.",
				cost: "Still two numbers in a card, though one is small and coloured. A change on a few days early in the month swings wildly.",
			},
			{
				letter: "C",
				name: "The number and its line",
				for: "The figure and a small line of its twelve months under it: the direction is seen, not read. The exact change: on hover.",
				cost: "A line without numbers can mislead (it starts at the lowest month, not at zero). The cards grow a little taller.",
			},
		],
		pick: {
			letter: "C",
			why: "One number to read, and the direction seen at a glance without a second number, as Stripe's and many bank apps' home cards do. A keeps it quieter but hides a drop; B is the familiar choice if the line feels like too much.",
		},
	},
	{
		id: "reads",
		number: "36",
		round: 8,
		wide: true,
		title: "Metric page: how the number reads over time",
		ask: "A Metric says where its rows come from, what is counted or added, by which date, and how each month reads. Most numbers add up what happened in the month, like tickets opened; some carry on from the month before, like stock on hand; and some rows already state the month's level, like a monthly bill.",
		try: "Pick an example; open each row on the right (and in B the three buttons over the chart) and switch how a month reads. The line redraws; a wrong choice looks wrong. Hover a choice for its everyday example.",
		ideas: [
			{
				letter: "A",
				name: "Four rows: Source, Value, Date, Each month",
				for: "One plain noun per row, like a form. How a month reads is its own row: 'Month's total', 'Balance at month end' or 'Latest in month'.",
				cost: "A fourth row on every Metric, though most never change it from 'Month's total'.",
			},
			{
				letter: "B",
				name: "Three buttons over the chart",
				for: "Source, Value and Date on the right; 'Total · Balance · Latest' over the chart, which redraws as one is pressed. A person picks by seeing which line looks right.",
				cost: "A setting of the Metric sits on the chart, where people expect a view that is not saved. Three short words need their hover to be understood the first time.",
			},
			{
				letter: "C",
				name: "Inside the Date row",
				for: "Three rows only. The Date row's list ends with how a month reads ('Adds up', 'Carries over', 'As of month end'), and the row then says it after the date. Nothing new on the common path.",
				cost: "A person must open the Date row to find the choice. Today's design, with shorter words.",
			},
		],
		pick: {
			letter: "A",
			why: "The familiar thing: a form whose labels are one word each, and the choice in plain sight under the date. B is the most fun to use but saves a definition from a view; C hides it. The three ideas also try three sets of words: pick the words apart from the layout if another set reads better.",
		},
	},
	{
		id: "order_by",
		number: "37",
		round: 8,
		wide: true,
		title: "The order picker, by one column or two",
		ask: "A chart's rows can be put in order: the customers with the most revenue first, or regions A to Z and, within each region, the biggest customers first. Today each column is listed twice ('Largest first', 'Smallest first') and only one order is kept.",
		try: "Pick an example. Order by one column, flip it, then add a second column and see the rows within the first column's ties reorder. The table's heads show the arrows.",
		ideas: [
			{
				letter: "A",
				name: "Pick the column, then flip it",
				for: "Each column once in the list. The row then carries its direction as a button ('High to low'): one click flips it. + again adds a second column; the rows are numbered 1, 2.",
				cost: "Changing the column means opening the row; the direction button makes each row a little busier.",
			},
			{
				letter: "B",
				name: "One list, arrows at each row's end",
				for: "Every column once, with ↓ and ↑ at its end: one click picks the column and its direction. A second arrow adds a second column, numbered.",
				cost: "Small targets; what the arrows mean for words or dates is said only on hover.",
			},
			{
				letter: "C",
				name: "A sort panel, as spreadsheets have",
				for: "One panel with a row per order: 'by Region, A to Z', 'then Revenue, High to low', and 'Then by' to add. The way Google Sheets, Airtable and Notion sort.",
				cost: "Three controls per row and one more click to open the panel. More than most need for one column.",
			},
		],
		pick: {
			letter: "A",
			why: "Fewer clicks for the common change: the column once, and its direction is a toggle on the row. A second column is just + again. C is the familiar spreadsheet pattern if two-column orders turn out to be common.",
		},
	},
	{
		id: "show_rows",
		number: "38",
		round: 8,
		wide: true,
		title: "The Show picker: how many rows, and the rest",
		ask: "A chart can show only the top few, such as the five biggest customers, or the bottom few, with everything else added up as one bar called Others. Today it is a tab 'All | The first', a box and a switch with a sentence.",
		try: "Pick an example and change what shows. Watch the Others bar appear and go.",
		ideas: [
			{
				letter: "A",
				name: "A list of the usual ones",
				for: "All, Top 5, Top 10, Top 20, Bottom 5, Bottom 10, and 'Rest as Others' ticked at the foot. One click for the common choice, as most BI tools do.",
				cost: "Another number (Top 7) needs one more way in, not drawn here. Ticking Others closes the list.",
			},
			{
				letter: "B",
				name: "One row of controls",
				for: "'All · Top · Bottom', the number, and an Others box, in one line; the chart follows as they change. Any number.",
				cost: "Three controls to read for a choice most make once; a typed number is slower than a click.",
			},
			{
				letter: "C",
				name: "Inside the order",
				for: "No Show of its own: the order says it ('High to low · first 10'). The top few are the first few of an order, so they live together.",
				cost: "Found only by those who open the order. A chart with no order cannot be cut.",
			},
		],
		pick: {
			letter: "A",
			why: "The usual choices one click away, in the same list look as every other picker; nothing to read. B's typed number can be added to A's list later as 'Other number'.",
		},
	},
	{
		id: "chart_about",
		number: "39",
		round: 8,
		wide: true,
		title: "Where a chart's description lives",
		ask: "A chart's fine print (its dates, the Metric's own filters, its currency and rate, when it was read) is wanted by someone who comes to it for the first time or after a long time. Today it is written above every chart and repeated on the period filter; it should wait behind a click and show unasked only when something is wrong now.",
		try: "Switch where (the chart's page, Explore, a dashboard) and switch 'Something wrong' on. Open the description where the idea puts it.",
		ideas: [
			{
				letter: "A",
				name: "An info button",
				for: "An ⓘ by the page's title (moved there from the chart page's toolbar) and by each card's title opens the fine print. The same button everywhere; it turns amber when something is wrong.",
				cost: "One more button by every card's title. The period itself is not seen until it is opened.",
			},
			{
				letter: "B",
				name: "The period's name is the click",
				for: "Under the title a short grey 'Last 12 months ⌄' says the one thing most want, and opens the rest. No new button.",
				cost: "Still a line of words under every chart. A chart with no period has nothing to click.",
			},
			{
				letter: "C",
				name: "An About tab, and About in a card's menu",
				for: "On the chart's page an About tab beside Data and Chart; on a dashboard, About in the card's More menu opens it in a dialog. Nothing on the chart at all.",
				cost: "Two clicks on a dashboard, and a dialog over it. Hard to find for the very person it is for.",
			},
		],
		pick: {
			letter: "A",
			why: "One familiar place, the same on a page, in Explore and on a card, and the button already exists on the chart page. When something is wrong, one amber line over the chart (a short mark on a card) says it in every idea.",
		},
	},
	{
		id: "section_empty",
		number: "40",
		round: 8,
		wide: true,
		title: "An empty section in the builder",
		ask: "A new chart starts with its sections empty: Columns, Filters, Group By, Values, Order. Today each empty one says a grey sentence, which helps the first time and is noise every time after.",
		try: "Pick an example; add an item to a section with its + (or C's row) and take it away with ×.",
		ideas: [
			{
				letter: "A",
				name: "A dash",
				for: "A muted '—' under the heading, the same mark as any value that is not there.",
				cost: "Five dashes on a new chart. A dash does not say what adding one would do.",
			},
			{
				letter: "B",
				name: "Nothing",
				for: "The heading and its + only: an empty section is one line, and the panel is short and calm.",
				cost: "Nothing says what an empty Order or Filters means (time's order; all rows); the + is the only invitation.",
			},
			{
				letter: "C",
				name: "A quiet row that adds",
				for: "'+ Filter' in grey where the items would be: the row is the button, a bigger target than a small +. The heading's + comes back once there is one.",
				cost: "A word per empty section again, though short. Two ways to add, depending on whether the section is empty.",
			},
		],
		pick: {
			letter: "B",
			why: "Quiet until needed: the heading already names the section and the + is the way in, so an empty one needs nothing more. What an empty Order or Filters means can live in the chart's description.",
		},
	},
	{
		id: "value_condition",
		number: "41",
		round: 8,
		wide: true,
		title: "A condition on a value",
		ask: "Sometimes a person wants only the groups whose total passes a line, such as customers with revenue above 1,00,000 this year. Today it is added from Filters, in the same list as filters on rows such as 'Status is Paid', and people do not expect it there.",
		try: "Pick an example and keep only the totals above a line where the idea puts it: Filters' + (A), the value in Values (B), or the column's head in the table (C). Type any amount. Then take it off.",
		ideas: [
			{
				letter: "A",
				name: "In Filters, told apart",
				for: "Filters' + lists Rows and Totals in two groups; a condition on a total sits after the row filters, under a hairline, with the value's own icon.",
				cost: "Still two kinds of filter in one section; the difference is a line and an icon.",
			},
			{
				letter: "B",
				name: "On the value",
				for: "The value's list ends with 'Keep only…': above or below, and an amount. The value's row then says '> 1,00,000'. It sits where people think of it: on revenue.",
				cost: "A person who looks for it in Filters does not find it. Two values each with their own condition are read on two rows.",
			},
			{
				letter: "C",
				name: "On the result's column",
				for: "The value's column head in the table opens 'Keep only…', as a spreadsheet's column filter does; a chip over the result says it and takes it off.",
				cost: "Found by those who click a column head. A chart (not a table) needs its own way in.",
			},
		],
		pick: {
			letter: "B",
			why: "It is a choice about the value, so it sits on the value, and Filters stays only for rows, so nobody is surprised. Looker and Metabase keep it apart from row filters too.",
		},
	},
	{
		id: "number_period",
		number: "42",
		round: 8,
		wide: true,
		title: "A Number that needs a period to work out",
		ask: "Some single figures are worked out from several months: growth over the last three months, compounded, shows as one number like '+1.2% a month'. Today such a Number shows a Group By of month, which a single figure otherwise never has.",
		try: "Pick an example and change the span (3, 6 or 12 months) where the idea puts it. Hover B's locked month.",
		ideas: [
			{
				letter: "A",
				name: "The span on the value",
				for: "No Group By. The value says 'over 3 months' and its list changes it, as a value says 'Sum of'. The figure says its months under it.",
				cost: "The span is a property of the value, apart from the period filter, so a page can show 'This year' and 'over 3 months' at once.",
			},
			{
				letter: "B",
				name: "The months kept, locked",
				for: "Group By stays with its month, quiet and locked, and says why on hover. Nothing is hidden; what works it out is in sight.",
				cost: "A row that cannot be changed, on a chart that does not show months: the surprise is explained, not removed.",
			},
			{
				letter: "C",
				name: "The span is the period",
				for: "No Group By. The period in Filters ('Last 3 months') is what the figure grows over: change it there, as for any Number.",
				cost: "The period now means two things on this chart; 'This year' grows over up to twelve months whatever the person meant.",
			},
		],
		pick: {
			letter: "A",
			why: "Said once, where the figure is defined, and no row a Number does not need. C is simpler but makes the period mean something else on this one kind of value.",
		},
	},
	{
		id: "site_place",
		number: "43",
		round: 9,
		wide: true,
		title: "Where the list of DocTypes lives",
		ask: "Once a Frappe site is connected, the person comes back to pick what to read from it, again and again; the connection itself is set once. Today the list sits under the connection form, below the fold. Like a phone's Wi-Fi page: the network you are on is one line at the top, the things you do with it are below.",
		try: "A: open Edit on the folded line. B: switch the tabs. C: go through the three steps.",
		ideas: [
			{
				letter: "A",
				name: "The form folds",
				for: "Once the site answers, the form shrinks to one line (type, host, 'Can only read', Edit) and the list comes first. Nothing moves to a new place.",
				cost: "A new source still shows the whole form first; the fold is one more state to learn.",
			},
			{
				letter: "B",
				name: "Two tabs",
				for: "DocTypes and Connection, as tabs on the source's page; DocTypes opens first once the site answers.",
				cost: "A tab hides the form; a wrong password is found only on the other tab.",
			},
			{
				letter: "C",
				name: "Add a site, step by step",
				for: "Connect, Pick, Done: one thing per screen, with Back and Next. The source's own page stays for later changes.",
				cost: "Two places to pick DocTypes (the steps, then the page). More screens to build.",
			},
		],
		pick: {
			letter: "A",
			why: "The page people already know, with the part they come back for on top. B hides problems; C is good for a first time but doubles the place to pick.",
		},
	},
	{
		id: "site_pick_by",
		number: "44",
		round: 9,
		wide: true,
		title: "How to find what to pick",
		ask: "An ERP site has 400 or more DocTypes; a person wants the twenty they need. Today they are listed by app and module, as the site's own Desk groups them. Like a supermarket: aisles by department, an A to Z index, or a shelf of 'for a picnic'.",
		try: "Search, and tick a group's box.",
		ideas: [
			{
				letter: "A",
				name: "By module",
				for: "Selling, Accounts, Stock, each with its DocTypes, as the far site's own sidebar groups them (today).",
				cost: "A person who does not know which module holds Sales Invoice (Accounts) has to search.",
			},
			{
				letter: "B",
				name: "By DocType, A to Z",
				for: "One list, the search finds any. No grouping to learn.",
				cost: "No way to take a whole area at once; 400 rows to scroll without a search.",
			},
			{
				letter: "C",
				name: "By what to look at",
				for: "Sales, Money in, Stock, People: a few plain words, each a short list across modules; a DocType can sit under two. The search still finds any.",
				cost: "Someone has to choose the words and keep them for every app; a DocType under no word is found only by search.",
			},
		],
		pick: {
			letter: "A",
			why: "The far site's own grouping, so what a person knows from that site is true here, and nothing to keep up. C reads best but needs a list per app that someone maintains.",
		},
	},
	{
		id: "site_module_tick",
		number: "45",
		round: 9,
		wide: true,
		title: "What a tick on a module takes",
		ask: "A tick on a module picks its DocTypes in one go. Today it leaves their item tables out: Stock gives Delivery Note without its items. Like ticking 'Photos' to back up: do the albums inside come too?",
		try: "Tick Stock and read the button's count.",
		ideas: [
			{
				letter: "A",
				name: "The DocTypes only",
				for: "The module's own DocTypes; item tables stay to be ticked under each (today). Fewer Datasets, each one asked for.",
				cost: "A chart of items delivered needs a second tick, and the person has to know the items are apart.",
			},
			{
				letter: "B",
				name: "With their item tables",
				for: "The module's DocTypes and every item table under them: Stock makes 6, not 4.",
				cost: "More Datasets than people expect, some never used (Item Barcode).",
			},
		],
		pick: {
			letter: "B",
			why: "A module means everything in it; an item table is part of its document, and leaving it out surprises. Two ideas are enough: this is a yes or no.",
		},
	},
	{
		id: "site_linked",
		number: "46",
		round: 9,
		wide: true,
		title: "The records a pick links to",
		ask: "A Sales Invoice names a Customer and a Company; a chart by the customer's group needs Customer picked too. Today one line says '3 linked DocTypes' with the names on hover, and 'Pick them too'. Like a recipe that needs flour you do not have: the shop can list it, ask, or add it to the basket.",
		try: "Tick or untick a DocType; take the linked ones in each way.",
		ideas: [
			{
				letter: "A",
				name: "A count and 'Pick them too'",
				for: "One quiet line, the names on hover, one click takes them all (today).",
				cost: "The names are hidden until hovered; all or none.",
			},
			{
				letter: "B",
				name: "Listed to tick",
				for: "A small grey box under the list's head: 'Linked' and each name with its own tick.",
				cost: "A box of names on every pick; more to read.",
			},
			{
				letter: "C",
				name: "Taken along",
				for: "Linked records come with the pick, shown as chips 'With Customer, Company, Cost Center', each with × to leave it out.",
				cost: "Datasets made that were not ticked; the count on the button grows by itself.",
			},
		],
		pick: {
			letter: "C",
			why: "A chart by customer group is the usual next step, and it needs Customer; taking it along saves a dead end, and × keeps the say. A is the quiet fallback.",
		},
	},
	{
		id: "site_children",
		number: "47",
		round: 9,
		wide: true,
		title: "How child tables show",
		ask: "A Sales Order has its items and its payment schedule as child tables. Today they show under their parent whenever it is picked, which crowds a search. Like folders in a file browser: always open, open on a click, or not shown at all.",
		try: "Tick Sales Order and Delivery Note; open B's '+ 2'.",
		ideas: [
			{
				letter: "A",
				name: "Always under the parent",
				for: "Each child table is a row under its parent, ticked on its own (today).",
				cost: "Long lists; a search for 'item' shows a dozen children.",
			},
			{
				letter: "B",
				name: "On demand",
				for: "A quiet '+ 2' by the parent opens its child tables. Closed until asked.",
				cost: "One click to see them; a person may not know they are there.",
			},
			{
				letter: "C",
				name: "Never listed",
				for: "Picking Sales Order makes its child tables too; the row says 'with Sales Order Item, Payment Schedule'.",
				cost: "No way to leave one out; Datasets made that no chart reads.",
			},
		],
		pick: {
			letter: "B",
			why: "Calm by default and nothing hidden for good; with 45 B a module's tick still takes them all. C is simplest but cannot leave one out.",
		},
	},
	{
		id: "site_after",
		number: "48",
		round: 9,
		wide: true,
		title: "After the Datasets are made",
		ask: "Making Datasets is not the end: only a System Manager can read them until roles are given, and the next thing is usually a chart. Today nothing says either. Like a shared folder just made: it says who can see it and offers Share.",
		try: "Grant a role in each idea.",
		ideas: [
			{
				letter: "A",
				name: "One line on the same page",
				for: "The rows say their Dataset; one quiet line over the list says '4 Datasets · Read by System Manager', with Grant roles and Open in Explore.",
				cost: "The line stays until the person leaves; the roles are granted elsewhere.",
			},
			{
				letter: "B",
				name: "A small dialog",
				for: "The Datasets made, 'Read by' with a + for roles right there, and Open in Explore. Done in one place.",
				cost: "A dialog to close every time; it is gone when the person comes back.",
			},
			{
				letter: "C",
				name: "The Datasets list",
				for: "The Datasets list opens, filtered to this source, the new ones ticked, 'Grant roles to 4' at the top.",
				cost: "The person leaves the source's page; a list view for four rows.",
			},
		],
		pick: {
			letter: "A",
			why: "Says the two facts once, where the person is, and offers both next steps without a dialog. B is the fallback if granting roles must happen right away.",
		},
	},
	{
		id: "site_link",
		number: "49",
		round: 9,
		wide: true,
		title: "A link between two sites",
		ask: "The support site's customers are mostly the ERP's customers under the same names; a chart of tickets by customer group needs that link. Where is it set, and how is '362 of 380 match' shown? Like matching two contact lists: you want to know how many matched before you merge.",
		try: "Hover the match; in C, link them from the warning.",
		ideas: [
			{
				letter: "A",
				name: "On the Dataset's column",
				for: "The ticket Dataset's Customer column is a Link to Customer (ERP), with '362 of 380 match' under it; the ones that do not on hover (today).",
				cost: "Found only by someone who opens the Dataset; the match is read when the link is saved.",
			},
			{
				letter: "B",
				name: "On the Data Source page",
				for: "'Links to other sources' on the support site's page: one row per link and a short bar for its match.",
				cost: "A second place for something a column already holds.",
			},
			{
				letter: "C",
				name: "Asked when a chart needs it",
				for: "Explore says the two do not meet, one amber line, and 'Link them' shows the match before saving.",
				cost: "A person meets it only by trying; a link made in a chart changes the Dataset for everyone.",
			},
		],
		pick: {
			letter: "C",
			why: "It comes up at the moment it is needed, with the match in sight, and it is saved where A keeps it (the column); A stays the place to change it later.",
		},
	},
	{
		id: "site_other_value",
		number: "50",
		round: 9,
		wide: true,
		title: "A value of another Dataset in Explore",
		ask: "Tickets of the support site beside net sales of the ERP, by customer group, is the usual question across two sites. Today the second value must be a saved Metric ('A metric…'). Like adding a column from another sheet: name a saved range, or point at the sheet and the column.",
		try: "Add Net Sales in each idea; Not Set has tickets and no sales, so it shows a dash.",
		ideas: [
			{
				letter: "A",
				name: "A saved Metric only",
				for: "'A metric…' lists the Metrics of other sources (today). One way, and the Metric is reused.",
				cost: "Someone must save the Metric first, on the other Dataset's page.",
			},
			{
				letter: "B",
				name: "Of another Dataset…",
				for: "The value list ends with 'Of another Dataset…': pick Sales Invoice (ERP), then Sum of Net Total. The value says its Dataset.",
				cost: "One more level in the value list; a value made here is not saved for others.",
			},
			{
				letter: "C",
				name: "A second source",
				for: "Source takes a second Dataset with its +; each value's list names the source it reads.",
				cost: "Two sources in one panel, with filters that may apply to one or both: more to explain.",
			},
		],
		pick: {
			letter: "B",
			why: "The same list a person already uses for values, one step deeper, and no detour to save a Metric. C is the larger change and raises questions about filters.",
		},
	},
	{
		id: "site_page",
		number: "51",
		round: 10,
		wide: true,
		title: "The page of a Frappe site as a source",
		ask: "A person connects a Frappe site once, picks what to bring from it, then comes back to see what is there, who reads it, and what went wrong. Each design below is the whole page in all five states, with one main button in each. Like a bank account in an app: opening it is a few steps, and after that the page is about what is in it.",
		try: "Click through the states above each design, or use its buttons: Test and Save, tick a module, Make, and give readers.",
		ideas: [
			{
				letter: "A",
				name: "A Desk form",
				for: "It works like every Desk document: the main button is at the top right (in the warning, when a sync broke a chart), the page's sections change order as the source moves on, and the connection settles into a side column. Child tables sit under their DocType in the tree; a module's tick takes them. Linked DocTypes come along, each with × to leave it out.",
				cost: "The main button is at the top right, far from the form it acts on, as in Desk. The body changes between states: the Datasets take the place of the tree once they are made.",
			},
			{
				letter: "B",
				name: "A catalog",
				for: "Two panes: what the site has at the left (the tree while picking, the Datasets after), and at the right what to do now, with its one button at the bottom: make what is ticked, open Explore, open the broken chart. Child tables are made with their parent; linked DocTypes are offered with their own ticks. Readers are asked when you make Datasets.",
				cost: "A new source is a different page (one card) from a connected one. The right pane says again what is ticked in the tree. The connection is behind a menu once it works.",
			},
			{
				letter: "C",
				name: "A checklist, then an overview",
				for: "Setup is three steps, each with its own button. After setup the page lists the Datasets and is quiet unless something is wrong. More DocTypes are picked in a dialog with the same tree.",
				cost: "Two looks for one page (setting up and set up). The tree is in a dialog after setup, so you cannot see what is made and what is picked side by side.",
			},
		],
		pick: {
			letter: "A",
			why: "It is the page people already know from every Desk document: one look in every state, and the main button at the top right unless a sync broke a chart. B looks like two products, a card and then a catalog. C is quieter once set up, but it is two pages in one and hides the tree in a dialog afterwards.",
		},
	},
];
