// Whether a page offers Ship with an app (`standard.js` `standard_menu`): the server says so
// (`get_permissions`' `make_standard`), and is asked only in developer mode, where it may.
import { ref, watch } from "vue";
import { call } from "frappe-ui";

/** `{may, ask}`: `may` is `get_permissions`' answer for the document `name()` names (null while
 * there is none, or outside developer mode); `ask` asks again, once it is shipped. */
export function use_ship(host, doctype, name) {
	const may = ref(null);
	async function ask() {
		const n = name();
		may.value = null;
		if (!host.developer_mode || !n) return;
		const p = await call("frappe.analytics.page.insights.api.get_permissions", {
			doctype,
			name: n,
		}).catch(() => null);
		if (n === name()) may.value = p;
	}
	watch(name, ask, { immediate: true });
	return { may, ask };
}
