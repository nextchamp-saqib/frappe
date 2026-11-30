import { test } from "node:test";
import assert from "node:assert/strict";

import { short_amount } from "./short_amount.js";

// an Indian site as Desk shortens it: lakh and crore
const host = {
  currency: "INR",
  number_formats: { number_format: "#,##,###.##", currencies: {} },
  format_axis_number: (v, df, doc) =>
    `${doc?.currency === "INR" ? "₹ " : ""}${(v / 1e7).toFixed(2)} Cr`,
};

test("dollars on an Indian site are shortened in millions, never lakh and crore (critic 5 C-16)", () => {
  assert.equal(
    short_amount(10835712.45, { currency: "USD", host, digits: 2 }),
    "$10.84M"
  );
  assert.equal(
    short_amount(366818737.4, { currency: "INR", host, digits: 2 }),
    "₹ 36.68 Cr"
  );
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
    "$10.8M"
  );
  // a currency written in Indian groups keeps the site's own short form
  assert.match(short_amount(1e8, { currency: "NPR", host: own }), /Cr$/);
});

test("rupees on a site in thousands and millions are shortened in lakh and crore", () => {
  const us = {
    currency: "USD",
    number_formats: {
      number_format: "#,###.##",
      currencies: { INR: "#,##,###.##" },
    },
    format_axis_number: () => "Desk",
  };
  assert.match(short_amount(366818737.4, { currency: "INR", host: us }), /Cr/);
  assert.equal(short_amount(1, { currency: "USD", host: us }), "Desk");
});
