# The host gives its number formats

An island writes amounts in a table or a card: "₹ 1,36,93,670.00" and "$ 88,015,761.94" side by side. Desk writes each amount in its currency's own grouping when System Settings has "Use Number Format from Currency" on, and in the site's number format when it is off (`get_number_format`). An island cannot read Desk's `locals` or `frappe.defaults`. `format(value, df, doc)` answers one value at a time as text, so a component that lays out many cells, or a test without Desk, cannot use it.

## Decision

The host context has `number_formats`: `{ number_format, currencies: { code: number_format } }`. `number_format` is the site's. `currencies` holds each enabled currency's format, and only when the site takes the format from the currency; otherwise it is empty. Desk's loader builds it from boot for each island it mounts (`sysdefaults.number_format`, the `:Currency` docs boot loads). An island writes the number with the framework's `formatNumber` and `formatCurrency` (`ui/src/components/FormLayout/formatNumber.ts`). Without the field it falls back to the browser's locale.

## Rejected: `getFormatDefaults()` carries the currencies

`FormLayout`'s defaults read `window.sysdefaults`, which holds no currency's format. To carry them it would need Desk's `locals`, and it would hold them for every app, not only for a host that has them. The host context is where an island already gets what Desk knows.

## Rejected: call `format` per cell

It returns Desk's text, so the island cannot step a long figure down a size or tell a currency's sign apart, and a node test cannot run it.
