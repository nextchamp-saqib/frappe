// node --test frappe/analytics/page/insights/builder_shell/option_list.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  checklist_key_action,
  confusable,
  shows_hint,
  flatten,
  key_action,
  page,
  path_parts,
  no_match,
  rank,
  search_groups,
  singulars,
  stems,
  step,
  typed_at,
} from "./option_list.js";
import { focus_back } from "./focus_back.js";

const it = (key, label, extra = {}) => ({ key, label, ...extra });
const LEVEL = {
  groups: [
    {
      label: "Often used",
      items: [
        it("status", "Status"),
        it("customer", "Customer"),
        it("posting_date", "Posting Date"),
      ],
    },
    {
      label: "Sales Invoice",
      items: [
        it("territory", "Territory"),
        it("grand_total", "Grand Total", { hint: "invoice currency" }),
        it("base_grand_total", "Grand Total", { hint: "company currency" }),
        it("customer_name", "Customer Name"),
      ],
    },
  ],
  search_only: [it("customer.territory", "Customer › Territory")],
};
const labels = (groups) =>
  groups.map((g) => [g.label, g.items.map((i) => i.key)]);

describe("search", () => {
  test("no search keeps every group and its order", () => {
    assert.deepEqual(labels(search_groups(LEVEL, "")), [
      ["Often used", ["status", "customer", "posting_date"]],
      [
        "Sales Invoice",
        ["territory", "grand_total", "base_grand_total", "customer_name"],
      ],
    ]);
  });

  test("a search keeps the headings of the groups it leaves rows in", () => {
    assert.deepEqual(labels(search_groups(LEVEL, "cust")), [
      ["Often used", ["customer"]],
      ["Sales Invoice", ["customer_name"]],
      ["Fields of linked records", ["customer.territory"]],
    ]);
  });

  test("a whole name ranks first, and a match inside a word is not offered", () => {
    const level = {
      groups: [
        {
          label: "",
          items: [
            it("a", "Discount Amount"),
            it("b", "Amount"),
            it("c", "Net Amount Due"),
          ],
        },
      ],
    };
    assert.deepEqual(
      search_groups(level, "amount")[0].items.map((i) => i.key),
      ["b", "a", "c"]
    );
    const inside = {
      groups: [
        { label: "", items: [it("a", "Prepaid"), it("b", "Paid Amount")] },
      ],
    };
    assert.deepEqual(
      search_groups(inside, "paid")[0].items.map((i) => i.key),
      ["b"]
    );
  });

  test("a level that can make what was typed offers it last, unless a row has that name", () => {
    const level = {
      groups: [
        { label: "", items: [it("a", "Sales Review"), it("b", "Sales")] },
      ],
      create: (text) => it("new", `Create "${text}"`),
    };
    assert.deepEqual(labels(search_groups(level, "sales re")), [
      ["", ["a"]],
      ["", ["new"]],
    ]);
    assert.deepEqual(labels(search_groups(level, "Q4 Board")), [["", ["new"]]]);
    assert.deepEqual(labels(search_groups(level, " sales ")), [
      ["", ["b", "a"]],
    ]);
    assert.deepEqual(labels(search_groups(level, "")), [["", ["a", "b"]]]);
  });

  test("the row that makes what was typed is marked, so a list of it alone says nothing matched", () => {
    const level = {
      groups: [{ label: "", items: [it("a", "Grand Total")] }],
      create: (text) => it("new", `Make a new column "${text}"…`),
    };
    const none = search_groups(level, "xyzzy");
    assert.equal(none.length, 1);
    assert.equal(none[0].create, true);
    const some = search_groups(level, "grand t");
    assert.deepEqual(
      some.map((g) => !!g.create),
      [false, true]
    );
  });

  test("linked-record rows show only for a search", () => {
    assert.ok(
      !search_groups(LEVEL, "").some(
        (g) => g.label === "Fields of linked records"
      )
    );
    assert.deepEqual(labels(search_groups(LEVEL, "terr")).at(-1), [
      "Fields of linked records",
      ["customer.territory"],
    ]);
  });

  test("case and spaces around the search do not matter", () => {
    assert.deepEqual(labels(search_groups(LEVEL, "  GRAND ")), [
      ["Sales Invoice", ["grand_total", "base_grand_total"]],
    ]);
  });

  test("the group with the closest match comes first", () => {
    const level = {
      groups: [
        {
          label: "Often used",
          items: [{ key: "customer_item_code", label: "Customer's Item Code" }],
        },
        {
          label: "Sales Invoice Item",
          items: [{ key: "item_code", label: "Item Code" }],
        },
      ],
    };
    assert.deepEqual(
      search_groups(level, "item code").map((g) => g.label),
      ["Sales Invoice Item", "Often used"]
    );
  });

  test("a name that starts with the search comes before one that only holds it (111 trip 1)", () => {
    const level = {
      groups: [
        {
          label: "Often used",
          items: [it("u", "Update Outstanding for Self")],
        },
        {
          label: "Sales Invoice",
          items: [it("x", "Is Outstanding"), it("o", "Outstanding Amount")],
        },
      ],
    };
    // ticket 127 (critic 126 #22): a yes-or-no "Is Outstanding" is the field Outstanding, so the
    // word typed whole is its whole name and it leads
    assert.deepEqual(labels(search_groups(level, "outstanding")), [
      ["Sales Invoice", ["x", "o"]],
      ["Often used", ["u"]],
    ]);
  });

  test("the DocType's own field comes first, a linked record's when its name is typed (111 trip 8)", () => {
    const level = {
      groups: [{ label: "Bin", items: [it("company", "Company")] }],
      search_only: [
        it("warehouse.company", "Warehouse › Company"),
        it("company.company_name", "Company › Company"),
      ],
    };
    const keys = (q) =>
      search_groups(level, q).flatMap((g) => g.items.map((i) => i.key));
    assert.deepEqual(keys("company"), [
      "company",
      "warehouse.company",
      "company.company_name",
    ]);
    assert.deepEqual(keys("warehouse company"), ["warehouse.company"]);
    assert.deepEqual(keys("warehouse › company"), ["warehouse.company"]);
    assert.deepEqual(keys("territory"), []);
    // each typed word is a word of its own: "company company" is the linked record's Company
    assert.deepEqual(keys("company company"), ["company.company_name"]);
    assert.deepEqual(
      search_groups(LEVEL, "customer terr").flatMap((g) =>
        g.items.map((i) => i.key)
      ),
      ["customer.territory"]
    );
  });

  test("rank says how a label meets the search", () => {
    assert.equal(rank("Status", "status"), 0);
    assert.equal(rank("Status", "sta"), 1);
    assert.equal(rank("Posting Date", "date"), 2);
    assert.equal(rank("Update", "date"), -1);
    assert.equal(rank("Sales Invoice › Company", "company"), 0);
    assert.equal(
      rank(
        "Items of Sales Invoice",
        "sales invoice item",
        "Sales Invoice Item"
      ),
      3
    );
    assert.equal(rank("Customer", "invoice", "Sales Invoice"), 4);
    assert.equal(rank("Status", "xyz"), -1);
  });

  test("no match names the step's noun and what was typed", () => {
    assert.equal(
      no_match({ noun: "field" }, "terrx"),
      'No field named "terrx"'
    );
    assert.equal(
      no_match({ no_match: (q) => `Nothing for ${q}` }, "zz"),
      "Nothing for zz"
    );
    assert.equal(no_match({ empty: "No values yet" }, ""), "No values yet");
  });
});

describe("rows that could be confused", () => {
  test("two rows of one label both show their hint", () => {
    assert.deepEqual([...confusable(LEVEL)].sort(), [
      "base_grand_total",
      "grand_total",
    ]);
  });
});

describe("a linked record's field", () => {
  test("the field is kept whole and the record is the part that gives way", () => {
    assert.deepEqual(
      path_parts("Inter Company Invoice Reference › Posting Date"),
      {
        record: "Inter Company Invoice Reference",
        field: "Posting Date",
      }
    );
    assert.deepEqual(path_parts("Customer › Territory › Parent Territory"), {
      record: "Customer › Territory",
      field: "Parent Territory",
    });
    assert.equal(path_parts("Posting Date"), null);
  });
});

describe("the list drawn a window at a time", () => {
  test("headings and rows are lines; rows keep their index in the flat list", () => {
    const rows = flatten(search_groups(LEVEL, ""));
    assert.equal(rows.length, 9);
    assert.deepEqual(rows[0], { kind: "group", label: "Often used", group: 0 });
    assert.equal(rows[4].kind, "group");
    assert.equal(rows[5].index, 3);
  });

  test("thousands of options are all reachable", () => {
    const many = {
      groups: [
        {
          label: "All",
          items: Array.from({ length: 5000 }, (_, k) =>
            it(`f${k}`, `Field ${k}`)
          ),
        },
      ],
    };
    const rows = flatten(search_groups(many, ""));
    assert.equal(rows.length, 5001);
    assert.equal(rows.at(-1).item.key, "f4999");
  });
});

describe("keys", () => {
  const items = [it("a", "A"), it("b", "B", { disabled: true }), it("c", "C")];

  test("the highlight skips disabled rows and wraps", () => {
    assert.equal(step(items, 0, 1), 2);
    assert.equal(step(items, 2, 1), 0);
    assert.equal(step(items, 0, -1), 2);
    assert.equal(step([], 0, 1), -1);
    assert.equal(step([it("x", "X", { disabled: true })], 0, 1), -1);
  });

  test("critic 6 #26: a row that says why it cannot be picked is a stop, so the keys reach its reason", () => {
    const why = [
      it("a", "A"),
      it("b", "B", { disabled: true, title: "No permission" }),
      it("c", "C"),
    ];
    assert.equal(step(why, 0, 1), 1);
    assert.equal(page(why, 0, 1, 1), 1);
  });

  test("a checklist: Enter or Space ticks the highlighted row, Ctrl or ⌘ Enter applies", () => {
    const row = { has_row: true, depth: 1 };
    assert.equal(
      checklist_key_action({ key: "Enter" }, { ...row, query: "paid" }),
      "pick"
    );
    assert.equal(checklist_key_action({ key: " " }, row), "pick");
    // Space is a letter of the words once something is typed
    assert.equal(
      checklist_key_action({ key: " " }, { ...row, query: "paid" }),
      null
    );
    assert.equal(
      checklist_key_action({ key: "Enter", ctrlKey: true }, row),
      "apply"
    );
    assert.equal(
      checklist_key_action({ key: "Enter", metaKey: true }, row),
      "apply"
    );
    // nothing to tick: Enter applies what is ticked
    assert.equal(
      checklist_key_action({ key: "Enter" }, { has_row: false }),
      "apply"
    );
    assert.equal(checklist_key_action({ key: "ArrowDown" }, row), "down");
    assert.equal(checklist_key_action({ key: "Backspace" }, row), "back");
  });

  test("arrows move, Enter picks, → opens a deeper list, ← and Backspace go back in an empty search", () => {
    assert.equal(key_action({ key: "ArrowDown" }), "down");
    assert.equal(key_action({ key: "ArrowUp" }), "up");
    assert.equal(key_action({ key: "Enter" }), "pick");
    assert.equal(key_action({ key: "PageDown" }), "page_down");
    assert.equal(key_action({ key: "PageUp" }), "page_up");
    assert.equal(
      key_action({ key: "ArrowRight" }, { item: { into: () => ({}) } }),
      "into"
    );
    assert.equal(key_action({ key: "ArrowRight" }, { item: {} }), null);
    assert.equal(key_action({ key: "ArrowLeft" }, { depth: 1 }), "back");
    assert.equal(key_action({ key: "Backspace" }, { depth: 1 }), "back");
  });

  test("in a typed search the arrows and Backspace edit the text", () => {
    assert.equal(
      key_action({ key: "Backspace" }, { depth: 1, query: "st" }),
      null
    );
    assert.equal(
      key_action({ key: "ArrowLeft" }, { depth: 1, query: "st" }),
      null
    );
    assert.equal(
      key_action(
        { key: "ArrowRight" },
        { query: "st", item: { into: () => ({}) } }
      ),
      null
    );
    assert.equal(
      key_action(
        { key: "ArrowRight" },
        { query: "st", at_end: true, item: { into: () => ({}) } }
      ),
      "into"
    );
    assert.equal(key_action({ key: "Home" }, { query: "st" }), null);
  });

  test("the first step has nothing to go back to; modifier keys are left alone", () => {
    assert.equal(key_action({ key: "Backspace" }, { depth: 0 }), null);
    assert.equal(key_action({ key: "ArrowDown", altKey: true }), null);
  });
});

describe("focus back", () => {
  function el(attrs = {}, connected = true) {
    return {
      isConnected: connected,
      dataset: attrs,
      focused: false,
      focus() {
        this.focused = true;
      },
    };
  }

  test("goes back to the opener while it is on the page", () => {
    const opener = el();
    assert.equal(focus_back(opener), opener);
    assert.ok(opener.focused);
  });

  test("finds a redrawn opener again by its key", () => {
    const fresh = el({ focusKey: "filter:status" });
    const root = {
      querySelector: (sel) =>
        sel === '[data-focus-key="filter:status"]' ? fresh : null,
    };
    const gone = el({ focusKey: "filter:status" }, false);
    assert.equal(focus_back(gone, { root }), fresh);
    assert.ok(fresh.focused);
  });

  test("an opener that is gone for good gives the focus to the fallback", () => {
    const add = el();
    const root = { querySelector: () => null };
    assert.equal(
      focus_back(el({ focusKey: "x" }, false), { root, fallback: add }),
      add
    );
    assert.ok(add.focused);
  });
});

describe("PageDown and PageUp", () => {
  const rows = Array.from({ length: 25 }, (_, k) => ({
    key: k,
    disabled: k === 10,
  }));
  test("move a page, stop at the ends, and land on a row that can be picked", () => {
    assert.equal(page(rows, 0, 1), 11);
    assert.equal(page(rows, 11, 1), 21);
    assert.equal(page(rows, 21, 1), 24);
    assert.equal(page(rows, 24, -1), 14);
    assert.equal(page(rows, 3, -1), 0);
    assert.equal(page([], 0, 1), -1);
  });
});

test("a row's hint that repeats its group's heading is not shown", () => {
  const level = {
    hints: "always",
    groups: [
      {
        label: "Often explored",
        items: [{ key: "a", label: "Sales Invoice", hint: "Accounts" }],
      },
      {
        label: "Accounts",
        items: [{ key: "b", label: "Account", hint: "Accounts" }],
      },
    ],
  };
  const rows = flatten(level.groups).filter((r) => r.kind === "item");
  const shown = rows.map((r) => shows_hint(r, level, confusable(level)));
  assert.deepEqual(shown, [true, false]);
  // shown only for two rows of one label, unless the level always shows hints
  const plain = { groups: level.groups };
  assert.deepEqual(
    rows.map((r) => shows_hint(r, plain, confusable(plain))),
    [false, false]
  );
});

test("a value found by its field's name: each kind of it, no kind picked first", () => {
  const level = {
    groups: [
      {
        label: "",
        items: [
          { key: "Count", label: "Count of invoices" },
          { key: "Sum", label: "Sum of …" },
        ],
      },
    ],
    search_only: [
      { key: "Sum:grand_total", label: "Sum of Grand Total" },
      { key: "Sum:net_total", label: "Sum of Net Total" },
      { key: "Average:net_total", label: "Average of Net Total" },
      { key: "Count Distinct:customer", label: "Unique count of Customer" },
    ],
    search_only_label: "Of a field",
  };
  const found = search_groups(level, "net total");
  assert.deepEqual(
    found.map((g) => [g.label, g.items.map((i) => i.key)]),
    [["Of a field", ["Sum:net_total", "Average:net_total"]]]
  );
  // not searched, the kinds show and the fields wait for a search
  assert.equal(search_groups(level, "").length, 1);
});

test("a saved metric is found by its name, under its own heading, before the fields (critic 4 #6)", () => {
  const level = {
    groups: [
      {
        label: "Certified metrics",
        items: [{ key: "saved:ns", label: "Net Sales" }],
      },
      { label: "", items: [{ key: "Count", label: "Count of invoices" }] },
    ],
    search_only: [
      { key: "saved:sr", label: "Sales Returns", group: "Saved metrics" },
      {
        key: "Count Distinct:sales_partner",
        label: "Unique count of Sales Partner",
      },
    ],
    search_only_label: "Of a field",
  };
  assert.deepEqual(
    search_groups(level, "net sales").map((g) => [
      g.label,
      g.items.map((i) => i.key),
    ]),
    [["Certified metrics", ["saved:ns"]]]
  );
  assert.deepEqual(
    search_groups(level, "sales").map((g) => [
      g.label,
      g.items.map((i) => i.key),
    ]),
    [
      ["Certified metrics", ["saved:ns"]],
      ["Saved metrics", ["saved:sr"]],
      ["Of a field", ["Count Distinct:sales_partner"]],
    ]
  );
});

test("a fixed list keeps its groups in one order among equally close ones, the name as typed leads, and leaves a module unsearched (critic 7 dashboards #18)", () => {
  const level = {
    fixed: true,
    groups: [
      {
        label: "Often explored",
        items: [
          it("si", "Sales Invoice", { hint: "Accounts", hint_searched: false }),
          it("sq", "Supplier Quotation"),
        ],
      },
      {
        label: "Metrics",
        items: [
          it("m:pi", "Purchase Invoices"),
          it("m:pay", "Payments Received"),
        ],
      },
      {
        label: "Accounts",
        items: [
          it("idisc", "Invoice Discounting", {
            hint: "Accounts",
            hint_searched: false,
          }),
          it("pi", "Purchase Invoice", {
            hint: "Accounts",
            hint_searched: false,
          }),
          it("pe", "Payment Entry"),
        ],
      },
      {
        label: "Custom",
        items: [
          it("cs", "Client Script", { hint: "Custom", hint_searched: false }),
        ],
      },
      { label: "Selling", items: [it("q", "Quotation")] },
    ],
  };
  const shape = (q) =>
    search_groups(level, q).map((g) => [g.label, g.items.map((i) => i.key)]);
  assert.deepEqual(shape("invoice"), [
    ["Often explored", ["si"]],
    ["Metrics", ["m:pi"]],
    ["Accounts", ["idisc", "pi"]],
  ]);
  // "purchase" and "payment" leave Metrics where "invoice" does (critic 5 C-25)
  assert.deepEqual(
    shape("payment").map((g) => g[0]),
    ["Metrics", "Accounts"]
  );
  // without the flag the closest match leads, as a field list's does
  assert.equal(
    search_groups({ ...level, fixed: false }, "invoice")[0].label,
    "Accounts"
  );
  assert.deepEqual(search_groups(level, "cust"), []);
  // the name as typed brings its group first; the highlight goes to it
  const rows = search_groups(level, "quotation").flatMap((g) => g.items);
  assert.deepEqual(
    rows.map((i) => i.key),
    ["q", "sq"]
  );
  assert.equal(typed_at(rows, "quotation"), 0);
  assert.equal(typed_at(rows, "quot"), 0);
});

test("a plural typed finds the singular name (critic 5 C-9)", () => {
  const level = {
    groups: [
      {
        label: "Selling",
        items: [
          it("so", "Sales Order"),
          it("pe", "Payment Entry"),
          it("si", "Sales Invoice"),
          it("addr", "Address"),
          it("sle", "Stock Ledger Entry"),
        ],
      },
    ],
  };
  const keys = (q) =>
    search_groups(level, q).flatMap((g) => g.items.map((i) => i.key));
  assert.deepEqual(keys("orders"), ["so"]);
  assert.deepEqual(keys("payments"), ["pe"]);
  assert.deepEqual(keys("invoices"), ["si"]);
  assert.deepEqual(keys("sales orders"), ["so"]);
  assert.deepEqual(keys("addresses"), ["addr"]);
  assert.deepEqual(keys("ledger entries"), ["sle"]);
  assert.deepEqual(singulars("address"), []);
  assert.deepEqual(singulars("xyzzy"), []);
});

test("a row is found by its other names: a report's, a field's fieldname (critic 5 C-9, C-31)", () => {
  const fields = {
    groups: [
      {
        label: "Delivery Note",
        items: [
          it("set_posting_time", "Edit Posting Date and Time", {
            field: { fieldname: "set_posting_time", fieldtype: "Check" },
          }),
          it("posting_date", "Date", {
            field: { fieldname: "posting_date", fieldtype: "Date" },
          }),
        ],
      },
    ],
  };
  const keys = (level, q) =>
    search_groups(level, q).flatMap((g) => g.items.map((i) => i.key));
  // the field whose name is the words typed comes before one that holds them in its label
  assert.deepEqual(keys(fields, "posting date"), [
    "posting_date",
    "set_posting_time",
  ]);
  assert.deepEqual(keys(fields, "posting_date")[0], "posting_date");
  // a word of a fieldname finds it after the names that hold the word (critic 6 #24)
  assert.deepEqual(keys(fields, "posting"), [
    "set_posting_time",
    "posting_date",
  ]);
  const doctypes = {
    groups: [
      {
        label: "Accounts",
        items: [
          it("gle", "GL Entry", { aliases: ["General Ledger"] }),
          it("si", "Sales Invoice", { aliases: ["Sales Payment Summary"] }),
          it("pi", "Purchase Invoice", {
            terms: "A bill from a supplier for what you bought",
          }),
        ],
      },
    ],
  };
  assert.deepEqual(keys(doctypes, "general ledger"), ["gle"]);
  assert.deepEqual(keys(doctypes, "general ledgers"), ["gle"]);
  assert.deepEqual(keys(doctypes, "payment"), []);
  assert.deepEqual(keys(doctypes, "bill"), ["pi"]);
});

test("the name as typed ranks above a name that only holds it", () => {
  const level = {
    groups: [
      {
        label: "Fields",
        items: [
          it("pct", "Commission Rate (%)"),
          it("rate", "Commission Rate"),
          it("is", "Is Active"),
          it("date", "Active Date"),
        ],
      },
    ],
  };
  const keys = (q) =>
    search_groups(level, q).flatMap((g) => g.items.map((i) => i.key));
  assert.deepEqual(keys("commission rate"), ["rate", "pct"]);
  assert.deepEqual(keys("active").slice(0, 2), ["is", "date"]);
});

test("a whole word typed ranks above a prefix of a longer one; an Is field reads as its word", () => {
  const months = {
    label: "Months",
    items: [it("m3", "Last 3 months"), it("m6", "Last 6 months")],
  };
  const days = {
    label: "Days",
    items: [it("d30", "Last 30 days"), it("d7", "Last 7 days")],
  };
  const found = search_groups({ groups: [days, months] }, "last 3");
  assert.deepEqual(
    found.map((g) => g.items.map((i) => i.key)),
    [["m3"], ["d30"]]
  );
  const fields = {
    groups: [
      {
        label: "",
        items: [
          it("ra", "Return Against"),
          it("ir", "Is Return (Credit Note)"),
        ],
      },
    ],
  };
  assert.deepEqual(
    search_groups(fields, "return")[0].items.map((i) => i.key),
    ["ir", "ra"]
  );
  assert.equal(rank("Is Return (Credit Note)", "return"), 0);
  assert.equal(rank("Has Batch No", "batch no"), 0);
});

test("a search lists DocTypes as one, in home's order: a table of rows never leads (critic 6 #13)", () => {
  const dt = (key, label, used, extra = {}) =>
    it(key, label, { used, ...extra });
  const table = (key, label, doctype) =>
    it(key, label, {
      hint: "Rows of Sales Invoice",
      hint_searched: false,
      terms: `${doctype} · Sales Invoice`,
    });
  const level = {
    fixed: true,
    groups: [],
    searched: [
      {
        label: "DocTypes",
        by_use: true,
        items: [
          table("t-pay", "Payment Schedule", "Payment Schedule"),
          table("t-items", "Items", "Sales Invoice Item"),
          table("t-tax", "Taxes", "Sales Taxes and Charges"),
          dt("disc", "Invoice Discounting"),
          dt("pos", "POS Invoice"),
          dt("si", "Sales Invoice", 0),
          dt("pi", "Purchase Invoice", 2),
          dt("pe", "Payment Entry", 1),
          dt("pr", "Payment Request"),
        ],
      },
      { label: "Metrics", items: [it("m", "Invoiced Amount")] },
    ],
  };
  const keys = (q) =>
    search_groups(level, q).flatMap((g) => g.items.map((i) => i.key));
  assert.deepEqual(keys("invoices"), [
    "si",
    "pi",
    "disc",
    "pos",
    "t-items",
    "t-pay",
    "t-tax",
    "m",
  ]);
  assert.deepEqual(keys("payment"), ["pe", "pr", "t-pay"]);
  // Enter takes the name a person works with, not the table above it
  const rows = search_groups(level, "payment").flatMap((g) => g.items);
  assert.equal(rows[typed_at(rows, "payment")].key, "pe");
  // with nothing typed, the level's own groups stand
  assert.deepEqual(search_groups(level, ""), []);
});

test("a word typed as another form of a name finds it: quote, Quotation (critic 6 #43)", () => {
  const level = {
    groups: [
      {
        label: "Selling",
        items: [
          it("q", "Quotation"),
          it("tc", "Terms and Conditions", {
            terms: "Terms to quote on a sales document",
          }),
          it("rate", "Rate"),
          it("ratio", "Ratio"),
        ],
      },
    ],
  };
  const keys = (q) =>
    search_groups(level, q).flatMap((g) => g.items.map((i) => i.key));
  // the name ranks above a description that holds the word itself
  assert.deepEqual(keys("quote"), ["q", "tc"]);
  assert.deepEqual(keys("quotes"), ["q", "tc"]);
  // a short word keeps its "e": "rate" is not Ratio
  assert.deepEqual(keys("rate"), ["rate"]);
  // a stem only where no name holds the words as typed: "state" lists Statement, not Status
  const states = {
    groups: [
      { label: "", items: [it("st", "Status"), it("bs", "Bank Statement")] },
    ],
  };
  const found = search_groups(states, "state").flatMap((g) =>
    g.items.map((i) => i.key)
  );
  assert.deepEqual(found, ["bs"]);
  assert.equal(
    typed_at([it("st", "Status"), it("bs", "Bank Statement")], "state"),
    1
  );
  assert.deepEqual(stems("quote"), ["quot"]);
  assert.deepEqual(stems("sales invoice"), ["sales invoic"]);
  assert.deepEqual(stems("date"), []);
  assert.deepEqual(stems("fee"), []);
});

test("a record's date is found by each name ERPNext gives one (critic 6 #24)", () => {
  const field = (fieldname, label) =>
    it(fieldname, label, { field: { fieldname, fieldtype: "Date" } });
  const level = {
    groups: [
      {
        label: "Sales Order",
        items: [
          field("delivery_date", "Delivery Date"),
          field("transaction_date", "Date"),
        ],
      },
    ],
  };
  const keys = (q) =>
    search_groups(level, q).flatMap((g) => g.items.map((i) => i.key));
  assert.deepEqual(keys("posting date"), ["transaction_date"]);
  assert.deepEqual(keys("transaction date"), ["transaction_date"]);
  assert.deepEqual(keys("transaction"), ["transaction_date"]);
  assert.deepEqual(keys("date")[0], "transaction_date");
  const dn = {
    groups: [{ label: "", items: [field("posting_date", "Date")] }],
  };
  assert.deepEqual(
    search_groups(dn, "transaction date").flatMap((g) =>
      g.items.map((i) => i.key)
    ),
    ["posting_date"]
  );
});

test("a word's other form finds only a name that holds that form whole (ticket 164 review)", () => {
  const level = {
    groups: [
      {
        label: "",
        items: [
          it("notes", "Notes"),
          it("phone", "Phone Number"),
          it("serial_no", "Serial No"),
          it("days", "Number of Days"),
        ],
      },
    ],
  };
  const keys = (q) =>
    search_groups(level, q).flatMap((g) => g.items.map((i) => i.key));
  assert.deepEqual(keys("number"), ["days", "phone", "serial_no"]);
  assert.ok(keys("no").indexOf("notes") < keys("no").indexOf("days"));
});
