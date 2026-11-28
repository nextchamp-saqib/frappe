// Copyright (c) 2026, Frappe Technologies and contributors
// License: MIT. See LICENSE

// The Metric form keeps a metric's record: its page in Insights draws it and changes it. Here,
// pickers that follow the source and the formula's completions.

frappe.ui.form.on("Metric", {
	refresh(frm) {
		setup_formula_completions(frm);
		load_source_fields(frm);
		if (!frm.is_new())
			frm.add_custom_button(__("Open its page"), () =>
				frappe.set_route(["insights", "metrics", frm.doc.name])
			);
	},

	document_type(frm) {
		frm.set_value("filters", "[]");
		load_source_fields(frm, true);
	},
	aggregate(frm) {
		set_field_options(frm);
	},
	field(frm) {
		const df = (frm._source_fields || []).find((f) => f.fieldname === frm.doc.field);
		if (df?.fieldtype === "Currency" && frm.doc.format === "Number" && frm.is_new()) {
			frm.set_value("format", "Currency");
		}
	},
	type(frm) {
		setup_formula_completions(frm);
	},
});

// -- pickers

function source_of(frm) {
	const doc = frm.doc;
	if (doc.type !== "Aggregate") return null;
	return doc.document_type ? ["DocType", doc.document_type] : null;
}

async function load_source_fields(frm, changed) {
	const source = source_of(frm);
	frm._source_fields = [];
	if (source) {
		try {
			const r = await call("frappe.analytics.api.describe_source", {
				source: { doctype: source[1] },
			});
			frm._source_fields = r.fields.filter((f) => !f.fieldname.includes("."));
		} catch (e) {
			frm._source_fields = [];
		}
	}
	set_field_options(frm);

	const dates = frm._source_fields.filter((f) => f.is_date);
	set_options(frm, "date_field", dates);
	if (changed) {
		if (!frm._source_fields.some((f) => f.fieldname === frm.doc.field)) {
			frm.set_value("field", "");
		}
		if (!dates.some((f) => f.fieldname === frm.doc.date_field)) {
			const preferred = ["posting_date", "transaction_date", "date", "creation"];
			const pick = preferred.find((p) => dates.some((f) => f.fieldname === p));
			frm.set_value("date_field", pick || dates[0]?.fieldname || "");
		}
	}
}

function set_field_options(frm) {
	const fields = frm._source_fields || [];
	set_options(
		frm,
		"field",
		frm.doc.aggregate === "Count Distinct"
			? fields.filter((f) => f.can_group)
			: fields.filter((f) => f.can_aggregate)
	);
}

function set_options(frm, fieldname, fields) {
	const options = [{ label: "", value: "" }].concat(
		fields.map((f) => ({ label: `${__(f.label)} (${f.fieldname})`, value: f.fieldname }))
	);
	// a saved value the source no longer offers still shows
	const current = frm.doc[fieldname];
	if (current && !options.some((o) => o.value === current)) {
		options.push({ label: current, value: current });
	}
	frm.set_df_property(fieldname, "options", options);
}

// -- formula: type { to pick a metric

let metric_names = null;

function setup_formula_completions(frm) {
	const editor = frm.get_field("formula")?.editor;
	if (!editor || editor._metric_completions) return;
	editor._metric_completions = true;
	metric_names ||= frappe
		.xcall("frappe.analytics.api.search_metrics")
		.then((metrics) => metrics.map((m) => m.name));
	window.ace.config.loadModule("ace/ext/language_tools", () => {
		editor.setOptions({ enableBasicAutocompletion: true, enableLiveAutocompletion: true });
		// this editor only: a name inside braces, spaces and all
		editor.completers = [
			{
				identifierRegexps: [/[^{}]/],
				getCompletions(editor, session, pos, prefix, callback) {
					const before = session.getLine(pos.row).slice(0, pos.column);
					if (before.lastIndexOf("{") <= before.lastIndexOf("}"))
						return callback(null, []);
					metric_names.then((names) =>
						callback(
							null,
							names
								.filter((n) => n !== frm.doc.name)
								.map((n) => ({
									caption: n,
									value: `${n}}`,
									meta: __("metric"),
									score: 1,
								}))
						)
					);
				},
			},
		];
	});
}

// a source the user may not read leaves the pickers empty, with no desk dialog
async function call(method, args) {
	const response = await fetch(`/api/method/${method}`, {
		method: "POST",
		headers: {
			"Content-Type": "application/json",
			Accept: "application/json",
			"X-Frappe-CSRF-Token": frappe.csrf_token,
		},
		body: JSON.stringify(args),
	});
	const data = await response.json().catch(() => ({}));
	if (!response.ok || data.exc_type) {
		let message = data.exc_type || response.statusText;
		try {
			message = JSON.parse(JSON.parse(data._server_messages)[0]).message;
		} catch {
			// keep the exception's name
		}
		throw new Error(frappe.utils.html2text(message));
	}
	return data.message;
}
