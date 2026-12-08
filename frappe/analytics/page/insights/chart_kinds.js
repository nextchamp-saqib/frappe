// A chart type as every screen names and draws it: its word and its icon.
import { translate as __ } from "@framework/ui/utils";

const WORDS = {
	Number: () => __("Number"),
	Line: () => __("Line"),
	Bar: () => __("Bar"),
	Row: () => __("Row"),
	Donut: () => __("Pie"),
	Funnel: () => __("Funnel"),
	Table: () => __("Table"),
	List: () => __("List"),
};

export const chart_type_word = (type) => WORDS[type]?.() || type;

export const CHART_ICONS = {
	Number: "lucide-hash",
	Line: "lucide-chart-line",
	Bar: "lucide-chart-column",
	Row: "lucide-chart-bar",
	Donut: "lucide-chart-pie",
	Funnel: "lucide-funnel",
	Table: "lucide-table-2",
	List: "lucide-list",
};
