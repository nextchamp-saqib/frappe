import { test } from "node:test";
import assert from "node:assert/strict";

import { short_amount, short_decimals } from "./short_amount.js";

// Desk's formatter as an Indian site writes an amount in full: its sign, a space, the number
const SIGNS = { INR: "₹", USD: "$", SEK: "kr" };
const format = (v, df, doc) => {
  const n = v.toFixed(df.precision ?? 2);
  if (df.fieldtype !== "Currency") return n;
  return doc.currency === "SEK" ? `${n} kr` : `${SIGNS[doc.currency]} ${n}`;
};
const host = {
  currency: "INR",
  number_formats: { number_format: "#,##,###.##", currencies: {} },
  format,
};

test("one short form for every currency: the long form's sign and space, at most two decimals (critic 6 #6)", () => {
  assert.equal(
    short_amount(366818737.4, { currency: "INR", host }),
    "₹ 36.68 Cr"
  );
  // dollars on an Indian site are shortened in millions, never lakh and crore (critic 5 C-16)
  assert.equal(
    short_amount(10835712.45, { currency: "USD", host }),
    "$ 10.84 M"
  );
  // the pie's centre and the card are the same function with the same decimals
  assert.equal(
    short_amount(10835712.45, { currency: "USD", host }),
    short_amount(10835712.45, { currency: "USD", host, digits: 2 })
  );
  // no trailing nought, as Desk's axis
  assert.equal(short_amount(10800000, { currency: "USD", host }), "$ 10.8 M");
});

test("a number under a thousand is not shortened; a plain number has no sign", () => {
  assert.equal(short_amount(512.345, { currency: "INR", host }), "₹ 512.35");
  assert.equal(short_amount(250000, { host }), "2.5 L");
  assert.equal(short_amount(-250000, { currency: "INR", host }), "₹ -2.5 L");
});

test("a sign written after the number stays last", () => {
  assert.equal(short_amount(2500000, { currency: "SEK", host }), "2.5 M kr");
});

test("a currency the site writes in its own groups follows them", () => {
  const own = {
    ...host,
    number_formats: {
      ...host.number_formats,
      currencies: { USD: "#,###.##", NPR: "#,##,###.##" },
    },
  };
  assert.equal(
    short_amount(10835712.45, { currency: "USD", host: own }),
    "$ 10.84 M"
  );
  SIGNS.NPR = "Rs";
  assert.equal(short_amount(1e8, { currency: "NPR", host: own }), "Rs 10 Cr");
});

test("rupees on a site in thousands and millions are shortened in lakh and crore", () => {
  const us = {
    currency: "USD",
    number_formats: {
      number_format: "#,###.##",
      currencies: { INR: "#,##,###.##" },
    },
    format,
  };
  assert.equal(
    short_amount(366818737.4, { currency: "INR", host: us }),
    "₹ 36.68 Cr"
  );
  assert.equal(
    short_amount(366818737.4, { currency: "USD", host: us }),
    "$ 366.82 M"
  );
});

test("without a host, the browser writes the same shape", () => {
  assert.equal(
    short_amount(10835712.45, { currency: "USD", locale: "en-US" }),
    "$ 10.84 M"
  );
  assert.equal(short_amount(1234, { locale: "en-US" }), "1.23 K");
  assert.equal(short_amount(null), "");
});

test("a number that rounds up to the next unit is written in it", () => {
  assert.equal(short_amount(999999, { currency: "USD", host }), "$ 1 M");
  assert.equal(short_amount(9999999, { currency: "INR", host }), "₹ 1 Cr");
  assert.equal(short_amount(999.999, { currency: "INR", host }), "₹ 1 K");
  assert.equal(short_amount(-99999.999, { currency: "INR", host }), "₹ -1 L");
  assert.equal(short_amount(999994, { currency: "USD", host }), "$ 999.99 K");
  assert.equal(short_amount(0, { currency: "USD", host }), "$ 0");
  assert.equal(short_amount(0.4, { host }), "0.4");
});

test("one precision for the figures of one card: the decimals the card asks for (critic 7 #14)", () => {
  // alone, "$ 534.8 K" beside "$ 10.84 M"; on one card both are written to two decimals
  assert.equal(short_amount(534802.79, { currency: "USD", host }), "$ 534.8 K");
  assert.deepEqual(short_decimals(534802.79, { currency: "USD", host }), {
    decimals: 1,
    unit: "K",
  });
  assert.equal(
    short_amount(534802.79, { currency: "USD", host, decimals: 2 }),
    "$ 534.80 K"
  );
  assert.equal(
    short_amount(999999, { currency: "USD", host, decimals: 2 }),
    "$ 1.00 M"
  );
  // a number under a thousand has no unit: the card writes it whole
  assert.deepEqual(short_decimals(66, { host }), { decimals: 0, unit: "" });
  assert.equal(short_decimals(null), null);
});
