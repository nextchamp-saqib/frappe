// The tenth round's sample (ticket 240): the ninth round's invented company, Fernhill Outdoor, and
// its ERP site (sample9.js), as one Data Source's page in each of its states. Every name, host and
// number here is made up.
export { ERP, SITES } from "../round9/sample9.js";

// what is made once the person has picked (the "made" state and after)
export const MADE = ["Customer", "Customer Group", "Territory", "Sales Invoice"];

// who may be given the Datasets to read
export const ROLES = ["Sales Manager", "Sales User", "Accounts User", "Accounts Manager"];

// what the last sync found changed on the far site, and the chart that reads a gone field
export const CHANGES = [
	{ doctype: "Customer", gone: ["Customer Type"], added: ["Tier"] },
	{ doctype: "Sales Invoice", renamed: [["Posting Date", "Invoice Date"]] },
];
export const BROKEN_CHART = "Customers by Type";

export const SYNCED = "05:00";
export const FAILED_AT = "08:10";
