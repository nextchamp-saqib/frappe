// The folder a Data Source's DuckDB file and a File Dataset's file are uploaded to: one never saved
// is removed after a day (`datasets.remove_unsaved_uploads`). Asked once a page.
import { call } from "frappe-ui";

let asked = null;
export function uploads_folder() {
	asked ||= call("frappe.analytics.page.insights.api.get_uploads_folder").catch((e) => {
		asked = null;
		throw e;
	});
	return asked;
}
