// An app's standard Metric, Chart, Dataset or Dashboard, which a site cannot change. Its page says
// whose it is where a read-only one says who can change it (`who_can_change` answers `standard`,
// the app's title), and offers Duplicate when the reader may make one: the copy is the site's own.
import { chart_href, dashboard_href, dataset_href, metric_href } from "./explore_link.js";

const HREF = {
	Chart: chart_href,
	Dashboard: dashboard_href,
	Dataset: dataset_href,
	Metric: metric_href,
};

/** The line a reader of a standard one is shown, from `who_can_change`'s answer; "" for any other. */
export function standard_note(changers, __) {
	if (!changers?.standard) return "";
	return changers.can_duplicate
		? __("From {0}. Duplicate it to change it.", [changers.standard])
		: __("From {0}. Read only.", [changers.standard]);
}

/** Where a copy that `duplicate` made opens. */
export const copy_href = (doctype, name) => HREF[doctype](name);
