import { FlowAPIError } from "@flow/ui-core/client.js";
import { __ } from "@flow/ui-core/translate.js";
import { call as frappeCall, upload } from "frappe-ui";
import { reactive } from "vue";

import { RESTART, retrying, unreachable } from "./retry.js";

// Whether Flow's server answered the last request, for a chat that says so at its box.
export const server = reactive({ down: false });

// what a chat reads to open: safe to ask again, whether or not the server saw the request
const READS = ["boot", "list_sessions", "session"].map((name) => `frappe.flow.api.${name}`);

// Every request the page makes goes through here, so a Frappe failure reaches the
// store as the FlowAPIError its toasts expect, with the server's message as text.
export async function call(method, args = {}) {
	try {
		// a flow server that is down saw nothing of the call, so it is safe to send again
		const answer = await retrying(() => frappeCall(method, args), {
			retriable: (error) => {
				server.down = error?.exc_type === "FlowServerDown";
				return server.down || (READS.includes(method) && unreachable(error));
			},
			within: RESTART,
		});
		server.down = false;
		return answer;
	} catch (error) {
		throw toApiError(error);
	}
}

export async function uploadFile(file) {
	try {
		return await upload(file, { private: true });
	} catch (error) {
		throw toApiError(error);
	}
}

// an image sent with a message of the chat
export async function sentImage(session, image) {
	const query = new URLSearchParams({ session, image });
	const response = await fetch(`/api/method/frappe.flow.api.sent_image?${query}`);
	if (!response.ok) throw new FlowAPIError(response.status, response.statusText);
	return response.blob();
}

export function deleteFile(name) {
	return call("frappe.client.delete", { doctype: "File", name });
}

export function toApiError(error) {
	if (error instanceof FlowAPIError) return error;
	const message = error?.messages?.find(Boolean) ?? error?.message ?? __("Request failed");
	return new FlowAPIError(error?.status ?? 0, stripTags(message), error);
}

// Frappe messages may carry markup (<code>…</code>); toasts show plain text.
function stripTags(text) {
	return String(text).replace(/<[^>]+>/g, "");
}
