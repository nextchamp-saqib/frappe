// What an item that names a value of a field says at its right when the field is an amount: the
// currency that tells it from its twin ("Company Currency", short "Company"; "Invoice Currency",
// short "Invoice", the picker's own word), by field_groups.js's one rule (`currency_twins`), so an item says what its
// picker said (N4, critic 7 #17); an amount with no twin says "amount"; anything else nothing.
import { currency_noun, currency_twins } from "./field_groups.js";

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

/** `{ text, short, more }`, "amount" or "" for the field `fieldname` of `fields`, on `doctype`. */
export function amount_unit(fields, doctype, fieldname, __ = ID) {
	const field = (fields || []).find((f) => f.fieldname === fieldname);
	if (field?.fieldtype !== "Currency") return "";
	const twin = currency_twins(fields, currency_noun(doctype), __).get(fieldname);
	if (!twin) return __("amount");
	const word = __("Currency");
	const short = twin.hint.endsWith(` ${word}`) ? twin.hint.slice(0, -word.length - 1) : "";
	return short ? { text: twin.hint, short, more: 0 } : twin.hint;
}
