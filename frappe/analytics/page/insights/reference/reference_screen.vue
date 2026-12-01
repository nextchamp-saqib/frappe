<script setup>
// frappe-ui's own components, each in the states a screen of Insights is held to (standard 1 of
// the effort's standards): the reference a critic puts beside the product's control. Only in
// developer mode (insights.vue). Every block has `data-ref="<name>"` and an anchor `#ref-<name>`,
// so a script can open one control and shoot it. Sample data, not translated: no person meets it.
import { computed, onMounted, ref } from "vue";
import {
	Alert,
	Badge,
	Button,
	Checkbox,
	Combobox,
	DatePicker,
	DateRangePicker,
	Dialog,
	Dialogs,
	Dropdown,
	ErrorMessage,
	FormControl,
	LoadingIndicator,
	MultiSelect,
	Popover,
	Select,
	Skeleton,
	Switch,
	Tabs,
	TextInput,
	Tooltip,
	dialog as ui_dialog,
} from "frappe-ui";
import { List, ListCell, ListHeader, ListHeaderCellSort, ListRow, ListRows } from "frappe-ui/list";
import { BarChart, ChartContainer, LineChart, NumberCard } from "frappe-ui/charts";

const emit = defineEmits(["title", "actions"]);
onMounted(() => {
	emit("title", "UI reference");
	emit("actions", []);
});

const DOCTYPES = [
	"Sales Invoice",
	"Sales Order",
	"Quotation",
	"Delivery Note",
	"Purchase Invoice",
	"Purchase Order",
	"Purchase Receipt",
	"Material Request",
	"Payment Entry",
	"Journal Entry",
	"Stock Entry",
	"GL Entry",
	"Stock Ledger Entry",
	"Customer",
	"Supplier",
	"Item",
	"Item Group",
	"Item Price",
	"Price List",
	"Warehouse",
	"Company",
	"Cost Center",
	"Project",
	"Task",
	"Timesheet",
	"Employee",
	"Department",
	"Designation",
	"Lead",
	"Opportunity",
	"Contact",
	"Address",
	"Territory",
	"Customer Group",
	"Supplier Group",
	"Sales Person",
	"Sales Partner",
	"Mode of Payment",
	"Bank Account",
	"Account",
	"Fiscal Year",
	"Currency Exchange",
	"Batch",
	"Serial No",
	"Bin",
	"BOM",
	"Work Order",
	"Job Card",
	"Asset",
	"Pricing Rule",
];
const fifty = DOCTYPES.map((d) => ({ label: d, value: d }));
const plain = ["Draft", "Submitted", "Cancelled", "Paid", "Overdue"].map((s) => ({
	label: s,
	value: s,
}));
const grouped = [
	{
		group: "Selling",
		options: ["Sales Invoice", "Sales Order", "Quotation", "Delivery Note"].map((v) => ({
			label: v,
			value: v,
		})),
	},
	{
		group: "Buying",
		options: ["Purchase Invoice", "Purchase Order", "Purchase Receipt"].map((v) => ({
			label: v,
			value: v,
		})),
	},
	{
		group: "Accounts",
		options: ["Payment Entry", "Journal Entry", "GL Entry"].map((v) => ({
			label: v,
			value: v,
			description: "Accounts",
		})),
	},
];
const LONG =
	"Outstanding amount in the company's currency after every advance and credit note is allocated";
const long_labels = [
	{ label: LONG, value: "long1" },
	{
		label: "Grand Total (Company Currency) — the total of every item row, taxes and charges included",
		value: "long2",
	},
	{ label: "Net Total", value: "short" },
];

const combo = ref({
	plain: null,
	grouped: null,
	fifty: null,
	long: null,
	preset: "Sales Order",
	button: "Sales Invoice",
});
const multi = ref({
	plain: [],
	fifty: [],
	preset: ["Sales Invoice", "Sales Order", "Quotation", "Customer"],
});
const select = ref({ plain: "", preset: "Paid" });

const switches = ref({ off: false, on: true });
const checks = ref({ off: false, on: true });

const dropdown_groups = [
	{
		group: "Chart",
		options: [
			{ label: "Rename", icon: "lucide-pencil", onClick: () => {} },
			{ label: "Duplicate", icon: "lucide-copy", onClick: () => {} },
			{ label: "Add to dashboard", icon: "lucide-layout-dashboard", onClick: () => {} },
		],
	},
	{
		group: "Export",
		options: [
			{ label: "Download CSV", icon: "lucide-download", onClick: () => {} },
			{ label: "Copy link", icon: "lucide-link", onClick: () => {} },
		],
	},
	{
		group: "Danger",
		hideLabel: true,
		options: [{ label: "Delete", icon: "lucide-trash-2", theme: "red", onClick: () => {} }],
	},
];
const dropdown_sub = [
	{
		label: "Group by",
		icon: "lucide-group",
		submenu: [
			{ label: "Day", onClick: () => {} },
			{ label: "Week", onClick: () => {} },
			{ label: "Month", onClick: () => {}, selected: true },
			{ label: "Quarter", onClick: () => {} },
			{ label: "Year", onClick: () => {} },
		],
	},
	{
		label: "Sort",
		icon: "lucide-arrow-up-down",
		submenu: [
			{ label: "Ascending", onClick: () => {} },
			{ label: "Descending", onClick: () => {} },
		],
	},
	{ label: "Show totals", switch: true, switchValue: true, onClick: () => {} },
	{ label: "Disabled item", icon: "lucide-ban", disabled: true, onClick: () => {} },
];

const tab = ref({ three: "data", many: "t1", subtle: "data" });
const three_tabs = [
	{ value: "data", label: "Data" },
	{ value: "chart", label: "Chart" },
	{ value: "about", label: "About" },
];
const many_tabs = Array.from({ length: 14 }, (_, i) => ({
	value: `t${i + 1}`,
	label: i === 3 ? "A tab with a much longer label" : `Tab ${i + 1}`,
}));

const dialog = ref({ plain: false, long: false });
// frappe-ui's own one-question dialogs, as an app calls them: their size is the standard for a
// confirm, a delete and a name asked for (md, 448); a free dialog's is Dialog's default (lg, 512)
const confirm_ref = () =>
	ui_dialog.confirm({
		title: "Discard your changes?",
		message: "What you changed since you opened this chart is lost.",
		confirmLabel: "Discard",
		onConfirm: () => {},
	});
const danger_ref = () =>
	ui_dialog.danger({
		title: "Delete Net sales by month?",
		message: "It is removed from every dashboard that shows it.",
		confirmLabel: "Delete",
		onConfirm: () => {},
	});
const prompt_ref = () =>
	ui_dialog.prompt({
		title: "Save as Chart",
		fields: [
			{ name: "title", label: "Title", type: "text", defaultValue: "Net sales by month" },
		],
		confirmLabel: "Save",
		onConfirm: () => {},
	});

const text = ref({ plain: "", preset: "Kaveri Traders", error: "12" });
const date = ref({
	plain: "",
	preset: "2026-11-24",
	range: [],
	range_preset: ["2026-10-01", "2026-10-31"],
});

const BUTTON_VARIANTS = ["solid", "subtle", "outline", "ghost"];
const BUTTON_SIZES = ["sm", "md", "lg", "xl", "2xl"];
const BADGE_THEMES = ["gray", "blue", "green", "orange", "red"];
const BADGE_VARIANTS = ["solid", "subtle", "outline", "ghost"];

const CUSTOMERS = [
	"Kaveri Traders",
	"Harbor Supply",
	"Northwind",
	"Ganga Agencies",
	"Bluefin Retail",
	"Sahyadri Foods",
	"Coastal Mart",
	"Deccan Hardware",
];
const rows = CUSTOMERS.map((c, i) => ({
	name: c,
	invoices: 40 + ((i * 37) % 90),
	amount: 125000 + ((i * 91733) % 900000),
	status: ["Paid", "Overdue", "Unpaid"][i % 3],
}));
rows.push({
	name: `${LONG} — a customer name three times the width of its column`,
	invoices: 3,
	amount: 999999999999.99,
	status: "Paid",
});
const selection = ref(new Set());
const active = ref();
const sort = ref({ field: "amount", direction: "desc" });
const sorted_rows = computed(() => {
	const f = sort.value.field;
	const k = sort.value.direction === "desc" ? -1 : 1;
	return [...rows].sort((a, b) => k * (a[f] > b[f] ? 1 : a[f] < b[f] ? -1 : 0));
});
function toggle_sort(field) {
	sort.value =
		sort.value.field === field
			? { field, direction: sort.value.direction === "asc" ? "desc" : "asc" }
			: { field, direction: "asc" };
}
const dir = (f) => (sort.value.field === f ? sort.value.direction : null);
const money = (n) => n.toLocaleString("en-IN", { maximumFractionDigits: 2 });

const months = [
	"2025-12",
	"2026-01",
	"2026-02",
	"2026-03",
	"2026-04",
	"2026-05",
	"2026-06",
	"2026-07",
	"2026-08",
	"2026-09",
	"2026-10",
	"2026-11",
];
const series = months.map((m, i) => ({
	month: `${m}-01`,
	sales: 1800000 + ((i * 523411) % 1400000),
	returns: 90000 + ((i * 31337) % 80000),
}));

const SECTIONS = [
	["combobox", "Combobox"],
	["multiselect", "MultiSelect"],
	["dropdown", "Dropdown"],
	["popover", "Popover"],
	["select", "Select"],
	["tabs", "Tabs"],
	["dialog", "Dialog"],
	["button", "Button"],
	["textinput", "FormControl and TextInput"],
	["datepicker", "DatePicker"],
	["switch", "Switch and Checkbox"],
	["badge", "Badge"],
	["tooltip", "Tooltip"],
	["list", "List"],
	["numbercard", "NumberCard"],
	["chartcard", "ChartCard"],
	["alert", "Alert and ErrorMessage"],
	["loading", "LoadingIndicator and Skeleton"],
	["empty", "Empty states"],
];
</script>

<template>
	<div class="h-full overflow-y-auto bg-surface-base" data-ref="root">
		<div class="mx-auto flex max-w-5xl flex-col gap-10 px-6 py-6">
			<nav class="flex flex-wrap gap-x-3 gap-y-1 text-sm text-ink-gray-6" data-ref="index">
				<a
					v-for="[id, label] in SECTIONS"
					:key="id"
					:href="`#ref-${id}`"
					class="hover:text-ink-gray-9 hover:underline"
					>{{ label }}</a
				>
			</nav>

			<section id="ref-combobox" data-ref="combobox" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Combobox</h2>
				<div class="grid grid-cols-2 gap-6">
					<div data-ref="combobox-plain" class="w-72">
						<Combobox
							v-model="combo.plain"
							label="Plain, five options"
							:options="plain"
							placeholder="Pick a status"
						/>
					</div>
					<div data-ref="combobox-grouped" class="w-72">
						<Combobox
							v-model="combo.grouped"
							label="Grouped"
							:options="grouped"
							placeholder="Pick a DocType"
						/>
					</div>
					<div data-ref="combobox-fifty" class="w-72">
						<Combobox
							v-model="combo.fifty"
							label="Fifty options"
							:options="fifty"
							placeholder="Pick a DocType"
						/>
					</div>
					<div data-ref="combobox-long" class="w-72">
						<Combobox
							v-model="combo.long"
							label="Long labels"
							:options="long_labels"
							placeholder="Pick a field"
						/>
					</div>
					<div data-ref="combobox-preset" class="w-72">
						<Combobox
							v-model="combo.preset"
							label="Opened on a value"
							:options="fifty"
						/>
					</div>
					<div data-ref="combobox-button" class="w-72">
						<Combobox
							v-model="combo.button"
							trigger="button"
							label="Button trigger, fifty"
							:options="fifty"
						/>
					</div>
					<div data-ref="combobox-disabled" class="w-72">
						<Combobox
							label="Disabled"
							:options="plain"
							disabled
							placeholder="Pick a status"
						/>
					</div>
				</div>
			</section>

			<section id="ref-multiselect" data-ref="multiselect" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">MultiSelect</h2>
				<div class="grid grid-cols-2 gap-6">
					<div data-ref="multiselect-plain" class="w-72">
						<MultiSelect
							v-model="multi.plain"
							label="Plain"
							:options="plain"
							placeholder="Pick statuses"
						/>
					</div>
					<div data-ref="multiselect-fifty" class="w-72">
						<MultiSelect
							v-model="multi.fifty"
							label="Fifty options"
							:options="fifty"
							placeholder="Pick DocTypes"
						/>
					</div>
					<div data-ref="multiselect-preset" class="w-72">
						<MultiSelect v-model="multi.preset" label="Four chosen" :options="fifty" />
					</div>
					<div data-ref="multiselect-disabled" class="w-72">
						<MultiSelect
							label="Disabled"
							:options="plain"
							disabled
							placeholder="Pick statuses"
						/>
					</div>
				</div>
			</section>

			<section id="ref-dropdown" data-ref="dropdown" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Dropdown</h2>
				<div class="flex gap-6">
					<div data-ref="dropdown-groups">
						<Dropdown
							:button="{ label: 'With groups', iconRight: 'lucide-chevron-down' }"
							:options="dropdown_groups"
						/>
					</div>
					<div data-ref="dropdown-submenu">
						<Dropdown
							:button="{ label: 'With submenus', iconRight: 'lucide-chevron-down' }"
							:options="dropdown_sub"
						/>
					</div>
					<div data-ref="dropdown-icon">
						<Dropdown
							:button="{
								icon: 'lucide-ellipsis',
								variant: 'ghost',
								'aria-label': 'More',
							}"
							:options="dropdown_groups"
							align="end"
						/>
					</div>
				</div>
			</section>

			<section id="ref-popover" data-ref="popover" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Popover</h2>
				<div data-ref="popover-plain">
					<Popover>
						<template #trigger
							><Button label="Open a popover" icon-right="lucide-chevron-down"
						/></template>
						<template #default="{ close }">
							<div class="flex w-72 flex-col gap-3 p-3">
								<TextInput placeholder="Search" />
								<p class="text-p-sm text-ink-gray-6">
									A popover holds any content. It closes on Escape and on a click
									outside.
								</p>
								<div class="flex justify-end">
									<Button variant="solid" label="Done" @click="close" />
								</div>
							</div>
						</template>
					</Popover>
				</div>
			</section>

			<section id="ref-select" data-ref="select" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Select</h2>
				<div class="grid grid-cols-3 gap-6">
					<div data-ref="select-plain">
						<Select
							v-model="select.plain"
							label="Plain"
							:options="plain"
							placeholder="Pick a status"
						/>
					</div>
					<div data-ref="select-preset">
						<Select v-model="select.preset" label="With a value" :options="plain" />
					</div>
					<div data-ref="select-disabled">
						<Select
							label="Disabled"
							:options="plain"
							disabled
							placeholder="Pick a status"
						/>
					</div>
				</div>
			</section>

			<section id="ref-tabs" data-ref="tabs" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Tabs</h2>
				<div data-ref="tabs-three" class="w-80 rounded border border-outline-gray-1">
					<Tabs v-model="tab.three" :tabs="three_tabs">
						<template #tab-panel="{ tab: t }"
							><div class="p-4 text-p-sm text-ink-gray-7">
								{{ t.label }} panel
							</div></template
						>
					</Tabs>
				</div>
				<div data-ref="tabs-many" class="w-[36rem] rounded border border-outline-gray-1">
					<Tabs v-model="tab.many" :tabs="many_tabs">
						<template #tab-panel="{ tab: t }"
							><div class="p-4 text-p-sm text-ink-gray-7">
								{{ t.label }} panel
							</div></template
						>
					</Tabs>
				</div>
				<div data-ref="tabs-subtle" class="w-80">
					<Tabs v-model="tab.subtle" :tabs="three_tabs" variant="subtle">
						<template #tab-panel="{ tab: t }"
							><div class="p-4 text-p-sm text-ink-gray-7">
								{{ t.label }} panel
							</div></template
						>
					</Tabs>
				</div>
			</section>

			<section id="ref-dialog" data-ref="dialog" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Dialog</h2>
				<div class="flex gap-3">
					<Button
						data-ref="dialog-plain"
						label="Open a dialog"
						@click="dialog.plain = true"
					/>
					<Button
						data-ref="dialog-long"
						label="Open a long dialog"
						@click="dialog.long = true"
					/>
					<Button
						data-ref="dialog-confirm"
						label="dialog.confirm"
						@click="confirm_ref"
					/>
					<Button data-ref="dialog-danger" label="dialog.danger" @click="danger_ref" />
					<Button data-ref="dialog-prompt" label="dialog.prompt" @click="prompt_ref" />
				</div>
				<!-- the imperative dialogs' host: the island's mount renders no FrappeUIProvider -->
				<Dialogs />
				<!-- Dialog lays its actions in the order given, at the right; frappe-ui's own playground
				     gives Cancel then the main button, and dialog.confirm and dialog.prompt draw the
				     main button rightmost (critic 6 #23) -->
				<Dialog
					v-model:open="dialog.plain"
					title="Save chart"
					:actions="[
						{ label: 'Cancel', onClick: ({ close }) => close() },
						{ label: 'Save', variant: 'solid', onClick: ({ close }) => close() },
					]"
				>
					<div class="flex flex-col gap-3">
						<FormControl label="Title" model-value="Net sales by month" />
						<FormControl
							type="textarea"
							label="Description"
							placeholder="What this chart shows"
						/>
					</div>
				</Dialog>
				<Dialog v-model:open="dialog.long" title="A dialog with more than fits" size="lg">
					<div class="flex flex-col gap-2">
						<p v-for="d in DOCTYPES" :key="d" class="text-p-base text-ink-gray-7">
							{{ d }}
						</p>
					</div>
				</Dialog>
			</section>

			<section id="ref-button" data-ref="button" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Button</h2>
				<div data-ref="button-variants" class="flex flex-col gap-3">
					<div
						v-for="v in BUTTON_VARIANTS"
						:key="v"
						class="flex flex-wrap items-center gap-3"
					>
						<span class="w-16 text-sm text-ink-gray-5">{{ v }}</span>
						<Button
							v-for="s in BUTTON_SIZES"
							:key="s"
							:variant="v"
							:size="s"
							:label="s"
						/>
						<Button :variant="v" theme="red" label="red" />
						<Button :variant="v" icon-left="lucide-plus" label="Icon" />
						<Button :variant="v" icon="lucide-settings" aria-label="Settings" />
						<Button :variant="v" loading label="Loading" />
						<Button :variant="v" disabled label="Disabled" />
					</div>
				</div>
			</section>

			<section id="ref-textinput" data-ref="textinput" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">FormControl and TextInput</h2>
				<div class="grid grid-cols-2 gap-6">
					<div data-ref="textinput-plain">
						<TextInput v-model="text.plain" placeholder="Search" />
					</div>
					<div data-ref="textinput-prefix">
						<TextInput v-model="text.plain" placeholder="Search with an icon">
							<template #prefix
								><span class="lucide-search size-4 text-ink-gray-5"
							/></template>
						</TextInput>
					</div>
					<div data-ref="formcontrol-label">
						<FormControl
							v-model="text.preset"
							label="Company"
							description="The company the rows belong to"
						/>
					</div>
					<div data-ref="formcontrol-error">
						<FormControl
							v-model="text.error"
							label="Limit"
							error="Enter a number from 50 to 10,000"
						/>
					</div>
					<div data-ref="formcontrol-disabled">
						<FormControl label="Disabled" model-value="Read only" disabled />
					</div>
					<div data-ref="formcontrol-select">
						<FormControl
							type="select"
							label="Select"
							:options="plain"
							model-value="Paid"
						/>
					</div>
					<div data-ref="formcontrol-textarea">
						<FormControl
							type="textarea"
							label="Textarea"
							placeholder="A longer note"
						/>
					</div>
					<div data-ref="formcontrol-sizes" class="flex items-center gap-2">
						<TextInput
							v-for="s in ['sm', 'md', 'lg', 'xl']"
							:key="s"
							:size="s"
							:placeholder="s"
							class="w-20"
						/>
					</div>
				</div>
			</section>

			<section id="ref-datepicker" data-ref="datepicker" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">DatePicker</h2>
				<div class="grid grid-cols-2 gap-6">
					<div data-ref="datepicker-plain" class="w-64">
						<DatePicker v-model="date.plain" label="Date" placeholder="Pick a date" />
					</div>
					<div data-ref="datepicker-preset" class="w-64">
						<DatePicker v-model="date.preset" label="With a value" />
					</div>
					<div data-ref="daterange-plain" class="w-72">
						<DateRangePicker v-model="date.range" label="Range" />
					</div>
					<div data-ref="daterange-preset" class="w-72">
						<DateRangePicker v-model="date.range_preset" label="Range with a value" />
					</div>
				</div>
			</section>

			<section id="ref-switch" data-ref="switch" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Switch and Checkbox</h2>
				<div class="grid w-[32rem] grid-cols-2 gap-4">
					<div data-ref="switch-off">
						<Switch
							v-model="switches.off"
							label="Show totals"
							description="A row under the table"
						/>
					</div>
					<div data-ref="switch-on">
						<Switch v-model="switches.on" label="Stack the bars" />
					</div>
					<div data-ref="switch-disabled">
						<Switch :model-value="true" label="Disabled" disabled />
					</div>
					<div data-ref="checkbox-off">
						<Checkbox v-model="checks.off" label="Include drafts" />
					</div>
					<div data-ref="checkbox-on">
						<Checkbox
							v-model="checks.on"
							label="Include cancelled"
							description="Cancelled documents count as zero"
						/>
					</div>
					<div data-ref="checkbox-indeterminate">
						<Checkbox :model-value="false" indeterminate label="Some rows" />
					</div>
					<div data-ref="checkbox-disabled">
						<Checkbox :model-value="true" disabled label="Disabled" />
					</div>
				</div>
			</section>

			<section id="ref-badge" data-ref="badge" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Badge</h2>
				<div data-ref="badge-all" class="flex flex-col gap-2">
					<div v-for="v in BADGE_VARIANTS" :key="v" class="flex items-center gap-2">
						<span class="w-16 text-sm text-ink-gray-5">{{ v }}</span>
						<Badge
							v-for="t in BADGE_THEMES"
							:key="t"
							:variant="v"
							:theme="t"
							:label="t"
						/>
						<Badge :variant="v" size="lg" label="lg" />
					</div>
				</div>
			</section>

			<section id="ref-tooltip" data-ref="tooltip" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Tooltip</h2>
				<div class="flex gap-4">
					<div data-ref="tooltip-plain">
						<Tooltip text="Refresh the result"
							><Button icon="lucide-refresh-cw" aria-label="Refresh"
						/></Tooltip>
					</div>
					<div data-ref="tooltip-long">
						<Tooltip :text="LONG"><Button label="Long tooltip" /></Tooltip>
					</div>
				</div>
			</section>

			<section id="ref-list" data-ref="list" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">List</h2>
				<!-- frappe-ui's own stories, as they draw them (src/molecules/list/stories): the standard
				     the island's table (list_table.vue) is held to -->
				<div data-ref="list-story-columns">
					<List
						v-model:active="active"
						class="w-full list-row-px-3"
						:columns="['minmax(0,1fr)', '7rem', '10rem']"
						:row-height="56"
					>
						<ListHeader>
							<ListHeaderCellSort
								:direction="dir('name')"
								@click="toggle_sort('name')"
								>Customer</ListHeaderCellSort
							>
							<ListHeaderCellSort
								:direction="dir('invoices')"
								align="end"
								@click="toggle_sort('invoices')"
								>Invoices</ListHeaderCellSort
							>
							<ListHeaderCellSort
								:direction="dir('amount')"
								align="end"
								@click="toggle_sort('amount')"
								>Amount</ListHeaderCellSort
							>
						</ListHeader>
						<ListRows
							:items="sorted_rows"
							:item-key="(r) => r.name"
							v-slot="{ item, value }"
						>
							<ListRow :value="value">
								<ListCell>
									<span class="truncate text-base text-ink-gray-8">{{
										item.name
									}}</span>
								</ListCell>
								<ListCell class="justify-end">
									<span class="text-base text-ink-gray-7">{{
										item.invoices
									}}</span>
								</ListCell>
								<ListCell class="justify-end">
									<span class="text-base text-ink-gray-6">{{
										money(item.amount)
									}}</span>
								</ListCell>
							</ListRow>
						</ListRows>
					</List>
				</div>
				<div
					data-ref="list-story-virtual"
					class="h-72 w-full overflow-y-auto rounded-4 border"
				>
					<List :columns="['minmax(0,1fr)', '6rem']" :row-height="44" class="px-2">
						<ListRows :items="sorted_rows" :item-key="(r) => r.name" v-slot="{ item }">
							<ListRow>
								<ListCell>
									<span class="truncate text-base text-ink-gray-8">{{
										item.name
									}}</span>
								</ListCell>
								<ListCell class="justify-end">
									<span class="text-sm text-ink-gray-5">{{ item.status }}</span>
								</ListCell>
							</ListRow>
						</ListRows>
					</List>
				</div>
				<!-- a table of records with selection, drawn as the stories draw one line of text: 44px rows
				     (Virtual), the first column ink-gray-8 and the rest ink-gray-7 (Columns), numbers at the
				     end with `align`. Without `row-height` frappe-ui's rows are as tall as their text (21px),
				     which no story draws -->
				<div data-ref="list-table" class="rounded border border-outline-gray-1">
					<List
						v-model:selection="selection"
						v-model:active="active"
						class="w-full list-row-px-3"
						:columns="['minmax(0,1fr)', '7rem', '10rem', '7rem']"
						:row-height="44"
						selectable
					>
						<ListHeader>
							<ListHeaderCellSort
								:direction="dir('name')"
								@click="toggle_sort('name')"
								>Customer</ListHeaderCellSort
							>
							<ListHeaderCellSort
								:direction="dir('invoices')"
								align="end"
								@click="toggle_sort('invoices')"
								>Invoices</ListHeaderCellSort
							>
							<ListHeaderCellSort
								:direction="dir('amount')"
								align="end"
								@click="toggle_sort('amount')"
								>Amount</ListHeaderCellSort
							>
							<ListHeaderCellSort
								:direction="dir('status')"
								@click="toggle_sort('status')"
								>Status</ListHeaderCellSort
							>
						</ListHeader>
						<ListRows
							:items="sorted_rows"
							:item-key="(r) => r.name"
							v-slot="{ item, value }"
						>
							<ListRow :value="value">
								<ListCell>
									<span class="truncate text-base text-ink-gray-8">{{
										item.name
									}}</span>
								</ListCell>
								<ListCell
									class="justify-end text-base tabular-nums text-ink-gray-7"
									>{{ item.invoices }}</ListCell
								>
								<ListCell
									class="justify-end text-base tabular-nums text-ink-gray-7"
									>{{ money(item.amount) }}</ListCell
								>
								<ListCell
									><Badge
										:theme="
											{ Paid: 'green', Overdue: 'red', Unpaid: 'orange' }[
												item.status
											]
										"
										:label="item.status"
								/></ListCell>
							</ListRow>
						</ListRows>
					</List>
				</div>
				<div data-ref="list-empty" class="rounded border border-outline-gray-1">
					<List class="w-full list-row-px-3" :columns="['minmax(0,1fr)', '10rem']">
						<ListHeader>
							<ListHeaderCellSort :direction="null">Customer</ListHeaderCellSort>
							<ListHeaderCellSort :direction="null" align="end"
								>Amount</ListHeaderCellSort
							>
						</ListHeader>
						<ListRows :items="[]" v-slot="{ item, value }">
							<ListRow :value="value"
								><ListCell>{{ item }}</ListCell></ListRow
							>
						</ListRows>
					</List>
					<p class="px-3 py-2 text-p-sm text-ink-gray-5">
						List with no rows: frappe-ui's List draws no empty state of its own; the
						caller draws one.
					</p>
				</div>
			</section>

			<section id="ref-numbercard" data-ref="numbercard" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">NumberCard</h2>
				<div class="grid grid-cols-3 gap-4">
					<div data-ref="numbercard-plain">
						<NumberCard title="Net sales" :value="2924214.6" prefix="₹ " />
					</div>
					<div data-ref="numbercard-delta">
						<NumberCard
							title="Net sales, this month"
							:value="2924214.6"
							prefix="₹ "
							:delta="12.4"
							delta-suffix="%"
							delta-caption="vs last month"
						/>
					</div>
					<div data-ref="numbercard-sparkline">
						<NumberCard
							title="Invoices"
							:value="1688"
							:delta="-3.1"
							delta-suffix="%"
							:sparkline="{ data: series.map((s) => s.sales) }"
						/>
					</div>
					<div data-ref="numbercard-twelve">
						<NumberCard
							title="A number with twelve digits"
							:value="999999999999.99"
							prefix="₹ "
						/>
					</div>
					<div data-ref="numbercard-long"><NumberCard :title="LONG" :value="42" /></div>
					<div data-ref="numbercard-null">
						<NumberCard title="No value" :value="null" />
					</div>
					<div data-ref="numbercard-loading">
						<NumberCard title="Loading" :value="null" loading />
					</div>
					<div data-ref="numbercard-error">
						<NumberCard
							title="Failed"
							:value="null"
							error="You do not have permission to read Sales Invoice"
						/>
					</div>
				</div>
			</section>

			<section id="ref-chartcard" data-ref="chartcard" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">ChartCard</h2>
				<div class="grid grid-cols-2 gap-4">
					<div data-ref="chartcard-bar" class="h-72">
						<BarChart
							title="Net sales by month"
							subtitle="Kaveri Traders"
							:data="series"
							x="month"
							:x-axis="{ type: 'time', timeGrain: 'month' }"
							y="sales"
						/>
					</div>
					<div data-ref="chartcard-line" class="h-72">
						<LineChart
							title="Sales and returns"
							:data="series"
							x="month"
							:x-axis="{ type: 'time', timeGrain: 'month' }"
							:y="['sales', 'returns']"
						/>
					</div>
					<div data-ref="chartcard-loading" class="h-72">
						<BarChart title="Loading" :data="[]" x="month" y="sales" loading />
					</div>
					<div data-ref="chartcard-error" class="h-72">
						<BarChart
							title="Failed"
							:data="[]"
							x="month"
							y="sales"
							error="The query took longer than 30 seconds"
						/>
					</div>
					<div data-ref="chartcard-empty" class="h-72">
						<BarChart title="No rows" :data="[]" x="month" y="sales" />
					</div>
				</div>
			</section>

			<section id="ref-alert" data-ref="alert" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Alert and ErrorMessage</h2>
				<div class="flex flex-col gap-3">
					<div
						v-for="t in ['gray', 'blue', 'green', 'yellow', 'red']"
						:key="t"
						:data-ref="`alert-${t}`"
					>
						<Alert
							:theme="t"
							:title="`A ${t} alert`"
							description="One line that says what happened and what to do next."
						/>
					</div>
					<div data-ref="alert-actions">
						<Alert
							theme="yellow"
							title="This chart reads a deleted field"
							description="Pick another field, or remove the step."
							:primary-action="{ label: 'Pick a field' }"
							dismissible
						/>
					</div>
					<div data-ref="errormessage-string">
						<ErrorMessage message="You do not have permission to read Sales Invoice" />
					</div>
					<div data-ref="errormessage-error">
						<ErrorMessage
							:message="new Error('The query took longer than 30 seconds')"
						/>
					</div>
				</div>
			</section>

			<section id="ref-loading" data-ref="loading" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">LoadingIndicator and Skeleton</h2>
				<div class="flex items-center gap-6">
					<div data-ref="loadingindicator">
						<LoadingIndicator class="size-5 text-ink-gray-5" />
					</div>
					<div data-ref="skeleton" class="flex w-80 flex-col gap-2">
						<Skeleton class="h-4 w-1/2 rounded" />
						<Skeleton class="h-4 w-full rounded" />
						<Skeleton class="h-24 w-full rounded" />
					</div>
				</div>
			</section>

			<section id="ref-empty" data-ref="empty" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">Empty states</h2>
				<p class="text-p-sm text-ink-gray-6">
					frappe-ui has no EmptyState component. Its own empty states: a chart with no
					rows (ChartContainer's <code>empty</code>), a Combobox search with no match
					(type into "Plain, five options" above), and Desk's Notifications page draws a
					dashed box with an icon tile.
				</p>
				<div class="grid grid-cols-2 gap-4">
					<div
						data-ref="empty-chartcontainer"
						class="h-56 rounded-4 border border-outline-gray-1 bg-surface-elevation-2 px-4 py-3"
					>
						<ChartContainer title="Chart with no rows" empty />
					</div>
					<div
						data-ref="empty-box"
						class="flex flex-col items-center justify-center rounded-4 border border-dashed border-outline-gray-2 px-6 py-12 text-center"
					>
						<div class="grid size-10 place-items-center rounded-4 bg-surface-gray-2">
							<span class="lucide-inbox size-5 text-ink-gray-5" />
						</div>
						<div class="mt-3 text-base-medium text-ink-gray-8">No notifications</div>
						<div class="mt-1 max-w-md text-p-base text-ink-gray-5">
							Desk's pattern, as its Notifications page draws it.
						</div>
					</div>
				</div>
			</section>
		</div>
	</div>
</template>
