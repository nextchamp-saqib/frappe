// node --test frappe/analytics/page/insights/list_fit.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  cut_at_word,
  distinct_width,
  plan_columns,
  plan_tracks,
  read_whole,
  whole_kind,
  mark_of,
} from "./list_fit.js";

// Explore's Sales Invoice list as measured at 14px: a name, a status, a date, an amount, an ID
const INVOICES = [
  { value: 205, head: 112, head_word: 84 }, // Customer Name: "Safeguard Industrial Supplies"
  { value: 46, head: 58 }, // Status: "Unpaid"
  { value: 80, head: 96, figure: true }, // Posting Date
  { value: 92, head: 90, figure: true }, // Grand Total: "$ 50,704.48"
  { value: 150, head: 34, figure: true }, // ID: "ACC-SINV-2026-01395", read whole
];
const used = (p) =>
  p.widths.reduce((a, b) => a + b, 0) + 16 * (p.widths.length - 1) + 24;

describe("a table that has the room", () => {
  test("cuts nothing, and gives what is left to the first text column, not the last", () => {
    const p = plan_columns(INVOICES, 811);
    assert.equal(p.scroll, false);
    assert.deepEqual(p.widths.slice(1), [58, 96, 92, 150]);
    assert.equal(p.grow, 0);
    assert.ok(p.widths[0] >= 205);
    assert.equal(plan_tracks(p)[0], `minmax(${p.widths[0]}px, 1fr)`);
    assert.equal(plan_tracks(p)[4], "150px");
  });
});

describe("a table with less room than its texts", () => {
  test("never cuts a figure or a head: the texts give way, the narrowest made whole first", () => {
    const p = plan_columns(INVOICES, 570);
    assert.equal(p.scroll, false);
    assert.equal(p.widths[2], 96);
    assert.equal(p.widths[3], 92);
    // the status (its head "Status") and the ID are whole, the name takes the rest and is cut,
    // its head after "Customer"
    assert.equal(p.widths[1], 58);
    assert.equal(p.widths[4], 150);
    assert.equal(p.grow, 0);
    assert.ok(p.widths[0] < 205 && p.widths[0] >= 84);
    assert.ok(used(p) <= 570);
  });

  test("leftover room goes to the column that is cut, even when it is not the first", () => {
    const cols = [
      { value: 60, head: 40 }, // a short code, whole
      { value: 70, head: 60, figure: true },
      { value: 300, head: 50 }, // a long remark
    ];
    const p = plan_columns(cols, 400);
    assert.equal(p.widths[0], 60);
    assert.equal(p.grow, 2);
    assert.equal(used(p), 400);
  });

  test("a head is whole before a text is: it is never cut", () => {
    const cols = [
      { value: 200, head: 60 },
      { value: 92, head: 150, figure: true }, // "Outstanding Amount" over "₹ 1,23.00"
    ];
    const tight = plan_columns(cols, 300);
    assert.equal(tight.scroll, false);
    assert.equal(tight.widths[1], 150);
    assert.equal(used(tight), 300);
  });
});

test("a head over narrow figures is cut after a word, never inside one", () => {
  // "Sales Invoices" (110) over counts of three figures; "Sales…" is 60
  const p = plan_columns(
    [
      { value: 300, head: 60 },
      { value: 29, head: 110, head_word: 60, figure: true },
    ],
    200
  );
  assert.equal(p.scroll, false);
  assert.ok(p.widths[1] >= 60);
  assert.equal(used(p), 200);
});

test("a text gives way to its least width before the table scrolls (Total Stock Value at 390)", () => {
  const cols = [
    { value: 80, head: 97, figure: true },
    { value: 90, head: 122, figure: true },
    { value: 140, head: 34 },
  ];
  const p = plan_columns(cols, 346);
  assert.equal(p.scroll, false);
  assert.ok(p.widths[0] >= 80 && p.widths[1] >= 90);
});

describe("a table narrower than its figures", () => {
  test("scrolls sideways only then, each text at its own width up to the cap, each head whole", () => {
    // Top 10 at 390: a name and three amounts in a 312px box
    const cols = [
      { value: 180, head: 60 },
      { value: 120, head: 70, figure: true },
      { value: 40, head: 110, figure: true },
      { value: 120, head: 140, figure: true },
    ];
    const p = plan_columns(cols, 312);
    assert.equal(p.scroll, true);
    // the name whole up to half the box: 156
    assert.deepEqual(p.widths, [156, 120, 110, 140]);
    assert.equal(p.total, 156 + 120 + 110 + 140 + 48 + 24);
  });

  test("critic 5 C-15, critic 6 #19: with ten columns the IDs stay whole and the names read whole", () => {
    // a Sales Invoice list of ten columns at 1440 (811px): name, status, ID, two dates,
    // three amounts, a territory and a remark
    const cols = [
      { value: 205, head: 112 }, // Customer Name
      { value: 46, head: 58, figure: true }, // Status: read whole
      { value: 150, head: 34, figure: true }, // ID: read whole
      { value: 80, head: 96, figure: true }, // Posting Date
      { value: 80, head: 90, figure: true }, // Due Date
      { value: 92, head: 90, figure: true }, // Grand Total
      { value: 92, head: 140, figure: true }, // Outstanding Amount
      { value: 92, head: 80, figure: true }, // Net Total
      { value: 90, head: 70 }, // Territory: "Rest Of The World"
      { value: 300, head: 70 }, // Remarks
    ];
    const p = plan_columns(cols, 811);
    assert.equal(p.scroll, true);
    assert.equal(p.widths[2], 150);
    // the table scrolls anyway: a name is whole (it was 128, "Concord Facility…"), a long
    // remark stops at 16rem
    assert.equal(p.widths[0], 205);
    assert.equal(p.widths[8], 90);
    assert.equal(p.widths[9], 256);
    // no head narrower than its words
    cols.forEach((c, i) => assert.ok(p.widths[i] >= c.head, `head ${i}`));
  });

  test("critic 6 #19: at 390 a name stops at half the box, so a second column shows", () => {
    const p = plan_columns(
      [
        { value: 230, head: 112 }, // "Northern Railway Contractors"
        { value: 110, head: 90, figure: true },
        { value: 110, head: 90, figure: true },
        { value: 110, head: 90, figure: true },
      ],
      321
    );
    assert.equal(p.scroll, true);
    assert.equal(p.widths[0], 160);
  });

  test("a text shorter than the least width keeps its own width", () => {
    const p = plan_columns(
      [
        { value: 40, head: 30 },
        { value: 500, head: 30, figure: true },
      ],
      200
    );
    assert.deepEqual(p.widths, [40, 500]);
  });
});

test("an icon before a text is not counted in its least width", () => {
  const p = plan_columns(
    [
      { value: 300, head: 40, extra: 24 },
      { value: 100, head: 40, figure: true },
    ],
    228
  );
  assert.equal(p.scroll, false);
  assert.equal(p.widths[0], 88);
});

test("a column with its own width keeps it", () => {
  const p = plan_columns(
    [
      { value: 300, head: 40 },
      { fixed: 32, value: 0 },
    ],
    1000
  );
  assert.equal(p.widths[1], 32);
  assert.equal(p.grow, 0);
});

test("with every text read whole, the first text grows, not a leading figure", () => {
  const p = plan_columns(
    [
      { value: 30, head: 20, figure: true },
      { value: 90, head: 60, figure: true, lead: true },
      { value: 50, head: 40, figure: true },
    ],
    1000
  );
  assert.equal(p.grow, 1);
});

test("with only figures, a column of its own width (a row number) does not grow", () => {
  const p = plan_columns(
    [
      { fixed: 32, value: 0 },
      { value: 30, head: 60, figure: true },
      { value: 50, head: 60, figure: true },
    ],
    1000
  );
  assert.equal(p.grow, 1);
});

describe("a cut text", () => {
  const width = (t) => t.length * 8; // 8px a letter
  test("ends at a word, never inside one", () => {
    assert.equal(cut_at_word("Jaipur Timber Works", 100, width), "Jaipur…");
    assert.equal(
      cut_at_word("Jaipur Timber Works", 120, width),
      "Jaipur Timber…"
    );
  });
  test("drops a dangling joiner before the ellipsis", () => {
    assert.equal(
      cut_at_word("Om Electricals & Controls", 150, width),
      "Om Electricals…"
    );
  });
  test("a text that fits is not cut, and a first word too long is the cell's to cut", () => {
    assert.equal(cut_at_word("Agra Builders", 200, width), null);
    assert.equal(cut_at_word("ACC-SINV-2026-01395", 80, width), null);
  });
});

describe("a text read whole, as a figure (ticket 142 F-40)", () => {
  test("an ID, a code and a short status are; a name is not", () => {
    assert.ok(read_whole(["ACC-SINV-2026-01395", "ACC-SINV-2026-01394"]));
    assert.ok(read_whole(["To Deliver", "Unpaid"]));
    assert.ok(!read_whole(["Concord Facility Services", "Agra Builders"]));
    assert.ok(!read_whole([]));
  });
  test("an ID is a code, never cut; a short text is whole only while the table fits", () => {
    assert.equal(whole_kind(["ACC-SINV-2026-01395"]), "code");
    assert.equal(whole_kind(["USD", "INR"]), "code");
    assert.equal(whole_kind(["Kaveri Traders", "Harbor Supply"]), "short");
    assert.equal(whole_kind(["Concord Facility Services"]), null);
    // a Link's values: a code is an ID, a full name is a name
    assert.equal(whole_kind(["CUST-00012", "CUST-00013"]), "code");
    assert.equal(
      whole_kind(["Kaveri Traders Private Limited – Bangalore"]),
      null
    );
  });
});

describe("critic 6: what the critic shot", () => {
  // the box of a table at 390 is 345px
  test("#17: a period's date is never cut, its note gives way (Net Sales by Month at 390)", () => {
    // as measured on the page: Posting Date ("Dec 2026 (to date)"; "Dec 2026…" 78px;
    // "Posting…" 75), Company ("Kaveri Traders", a short text that gives way before the table
    // scrolls), Net Sales; a box of 346px
    const cols = [
      { value: 127, head: 97, head_word: 75, keep: 78 },
      { value: 98, head: 77, head_word: 77 },
      { value: 124, head: 77, head_word: 50, figure: true },
    ];
    const p = plan_columns(cols, 346, { least: 64, ease: 96 });
    assert.equal(p.scroll, false);
    // it was 64: "Dec…" and "Posti…"
    assert.ok(p.widths[0] >= 78);
    assert.ok(p.widths[1] >= 77, "the head Company whole");
    assert.ok(p.widths[2] >= 124);
    assert.equal(used(p), 346);
  });

  test("#19: a Sales Order list of 7 columns at 1440 cuts no head inside a word", () => {
    // Customer Name, Status ("To Deliver and Bill"), Grand Total, Delivery Date, ID,
    // Still to pay, Advance Paid
    const cols = [
      { value: 205, head: 112, head_word: 84 },
      { value: 128, head: 58 },
      { value: 110, head: 90, head_word: 52, figure: true },
      { value: 80, head: 106, head_word: 76, figure: true },
      { value: 150, head: 34, figure: true },
      { value: 60, head: 96, head_word: 52, figure: true },
      { value: 40, head: 104, head_word: 76, figure: true },
    ];
    const p = plan_columns(cols, 811);
    assert.equal(p.scroll, false);
    // "Delivery D…", "Adva…" and "Still t…" before: the texts give way first, and the heads
    // share what is left once each is at its first word
    cols.forEach((c, i) =>
      assert.ok(p.widths[i] >= (c.head_word ?? c.head), `head ${i}`)
    );
    assert.equal(used(p), 811);
  });

  test("#19: at 390 with 3 columns a head is cut after a word, not inside one", () => {
    const cols = [
      { value: 96, head: 78 }, // Territory: "United States"
      { value: 104, head: 150, head_word: 118, figure: true }, // Outstanding Amount
      { value: 36, head: 76, figure: true }, // Currency: "USD", read whole
    ];
    const p = plan_columns(cols, 345);
    assert.equal(p.scroll, false);
    // "Outstanding A…" before; now at least "Outstanding…", the head before the name
    assert.ok(p.widths[1] >= 118);
    assert.ok(p.widths[1] > 118 && p.widths[0] === 78);
  });
});

describe("critic 6 #17, second round: the sort arrow nobody sees takes no room", () => {
  // heads as their words; the box of a table at 390 is 346px
  const net = {
    value: 133.4,
    head: 59.2,
    head_word: 32.5,
    sort: "shown",
    figure: true,
  };
  test("a head's room is its words and its mark: the arrow when it shows, its gap at rest", () => {
    assert.equal(mark_of({ sort: "shown" }), 18);
    assert.equal(mark_of({ sort: "resting" }), 4);
    assert.equal(mark_of({}), 0);
    const p = plan_columns(
      [
        { value: 300, head: 60 },
        { value: 40, head: 100, sort: "shown", figure: true }, // the column sorted by
      ],
      1000
    );
    assert.equal(p.widths[1], 118);
  });

  test("Sales by Customer Group at 390 fits: no figure cut at the box's edge", () => {
    const cols = [
      { value: 84.2, head: 102.6, head_word: 70.5, sort: "resting" }, // Customer Group
      { value: 98.2, head: 59.4, sort: "resting" }, // Company: "Harbor Supply"
      net,
    ];
    const p = plan_columns(cols, 346, { least: 64, ease: 96 });
    assert.equal(p.scroll, false);
    assert.ok(p.widths[0] >= 75, "Customer… and its gap");
    assert.ok(p.widths[1] >= 64);
    assert.equal(p.widths[2], 134);
    assert.equal(used(p), 346);
  });

  test("Sales by Territory at 390 fits", () => {
    const cols = [
      { value: 123.9, head: 53, sort: "resting" }, // Territory: "Rest Of The World"
      { value: 98.2, head: 59.4, sort: "resting" },
      net,
    ];
    const p = plan_columns(cols, 346, { least: 64, ease: 96 });
    assert.equal(p.scroll, false);
    assert.equal(p.widths[2], 134);
  });

  test("a table that cannot fit with every head after a word and every text at its floor scrolls, its figures whole", () => {
    // Top 10 Customers at 390, sorted by Outstanding Amount
    const cols = [
      { value: 190, head: 60, sort: "resting" }, // Customer
      net,
      { value: 30, head: 90, head_word: 40, sort: "shown", figure: true }, // Sales Invoices
      { value: 120, head: 125, head_word: 84, sort: "shown", figure: true }, // Outstanding Amount
    ];
    const p = plan_columns(cols, 346, { least: 64, ease: 96 });
    assert.equal(p.scroll, true);
    assert.equal(p.widths[1], 134);
    assert.equal(p.widths[2], 108, "Sales Invoices whole, its arrow beside it");
    assert.equal(
      p.widths[3],
      143,
      "Outstanding Amount whole, its arrow beside it"
    );
  });
});

describe("critic 7 #13: a long head over codes gives way before the names", () => {
  // Sales Order by Customer with a currency way, at 1440 (a box of 811px): Customer ("Belgaum
  // Engineering Works"), "Currency of Sum of Grand Total (Company Currency)" over "INR" and "USD",
  // Count, Sum of Grand Total (Company Currency)
  const cols = [
    { value: 214, head: 62, distinct: 150 },
    { value: 34, head: 330, head_word: 70, figure: true, code: true },
    { value: 26, head: 40, figure: true },
    { value: 128, head: 250, head_word: 32, figure: true },
  ];
  test("the names are whole, the code's head is cut after a word", () => {
    const p = plan_columns(cols, 811, { least: 64, ease: 96 });
    assert.equal(p.scroll, false);
    // before: Customer 90px ("Belgaum…" twice) under a whole 330px head
    assert.ok(p.widths[0] >= 214, `names whole, got ${p.widths[0]}`);
    assert.ok(
      p.widths[1] >= 70 && p.widths[1] < 330,
      `code head cut, got ${p.widths[1]}`
    );
    assert.ok(p.widths[3] >= 250, "the figure's head whole");
    assert.equal(used(p), 811);
  });
  test("in a table that scrolls the code's head gives way too (Kaveri at 900)", () => {
    const p = plan_columns(cols, 273, { least: 64, ease: 96, cap: [128, 256] });
    assert.equal(p.scroll, true);
    assert.equal(p.widths[1], 70);
    // the name at its half of the box, less what lets Count end inside it
    assert.equal(p.widths[0], 119);
  });
  test("with room for all, the code's head is whole too", () => {
    const p = plan_columns(cols, 1200, { least: 64, ease: 96 });
    assert.ok(p.widths[1] >= 330);
    assert.ok(p.widths[0] >= 214);
  });
  test("short of room, a name keeps what tells it from its neighbour before others ease", () => {
    const p = plan_columns(
      [
        { value: 214, head: 62, distinct: 150 },
        { value: 200, head: 50 },
      ],
      24 + 16 + 64 + 150 + 30,
      { least: 64, ease: 96 }
    );
    assert.equal(p.widths[0], 150);
  });
});

describe("distinct_width: the least width at which no two names read alike", () => {
  const w = (t) => t.length * 7;
  test("two names sharing a first word need their second", () => {
    const names = [
      "Belgaum Electricals",
      "Belgaum Engineering Works",
      "Agra Builders",
    ];
    const room = distinct_width(names, w);
    const cuts = names.map((v) => cut_at_word(v, room, w) ?? v);
    assert.equal(new Set(cuts).size, 3, cuts.join(" | "));
    // one word less does not tell them apart
    assert.equal(
      cut_at_word("Belgaum Electricals", room - 1, w) ?? "",
      "Belgaum…"
    );
  });
  test("names that differ by their first word need nothing past it", () => {
    assert.equal(
      distinct_width(["Agra Builders", "Kaveri Traders"], w),
      w("Agra…")
    );
    assert.equal(distinct_width(["One"], w), 0);
  });
});

describe("critic 7, dashboards #14: no column stands across the box's edge when a table scrolls", () => {
  const left = (p, k) =>
    12 + p.widths.slice(0, k).reduce((a, b) => a + b, 0) + 16 * k;
  test("(a) Top 10 Customers at 390: Net Sales and its figures end inside the box", () => {
    // as measured: a box of 312px; the names at half the box (156) put Net Sales' end at 318
    const cols = [
      { value: 222, head: 66 }, // Customer: "Safeguard Industrial Supplies"
      { value: 134, head: 59, sort: "shown", figure: true }, // Net Sales
      { value: 32, head: 100, head_word: 46, figure: true }, // Sales Invoices
      { value: 128, head: 147, head_word: 96, figure: true }, // Outstanding Amount
    ];
    const p = plan_columns(cols, 312, { least: 64, ease: 96, cap: [128, 256] });
    assert.equal(p.scroll, true);
    assert.ok(left(p, 2) - 16 <= 312, `Net Sales ends at ${left(p, 2) - 16}`);
    assert.equal(p.widths[0], 150);
    // with the 40px fade over the edge, the figures end before it: 162's second look, where
    // "₹ 3,39,63,296.7" lay under the fade
    const s = plan_columns(cols, 312, {
      least: 64,
      ease: 96,
      cap: [128, 256],
      shade: 40,
    });
    assert.ok(
      left(s, 2) - 16 <= 312 - 40,
      `under the fade: ${left(s, 2) - 16}`
    );
    assert.equal(s.widths[0], 110);
  });
  test("(b) a metric's rows at 390: the date ends inside the box", () => {
    // a box of 346px: Customer Name, Status ("Unpaid", read whole), Posting Date, Net Total, ID
    const cols = [
      { value: 190, head: 104, head_word: 75 },
      { value: 46, head: 44, figure: true },
      { value: 80, head: 98, head_word: 58, figure: true },
      { value: 70, head: 207, head_word: 32, figure: true },
      { value: 150, head: 20, figure: true },
    ];
    const p = plan_columns(cols, 346, { least: 64, ease: 96, cap: [128, 256] });
    assert.equal(p.scroll, true);
    assert.ok(left(p, 3) - 16 <= 346, `the date ends at ${left(p, 3) - 16}`);
    assert.ok(p.widths[0] >= 75);
  });
  test("(c) View rows at 1440: after an ID, the first text gives way so no figure shows as its sign", () => {
    // as measured: a box of 865px; ID, Customer Name, Net Total, Posting Date, Payment Due Date,
    // Grand Total (whose "₹" stood alone at the edge), Status, Customer, ...
    const cols = [
      { value: 158, head: 20, figure: true, code: true },
      { value: 240, head: 110, head_word: 75 },
      { value: 110, head: 189, head_word: 32, figure: true },
      { value: 80, head: 97, head_word: 54, figure: true },
      { value: 80, head: 115, head_word: 63, figure: true },
      { value: 111, head: 80, head_word: 45, figure: true },
      { value: 46, head: 44, figure: true },
      { value: 240, head: 66 },
      { value: 36, head: 180, head_word: 60, figure: true, code: true }, // Default Currency
      { value: 36, head: 190, head_word: 44, figure: true, code: true }, // Party Account Currency
    ];
    const p = plan_columns(cols, 865, { least: 64, ease: 96, cap: [128, 256] });
    assert.equal(p.scroll, true);
    // every column that starts inside the box ends inside it
    let x = 12;
    for (const w of p.widths) {
      if (x >= 865) break;
      assert.ok(x + w <= 865, `a column from ${x} to ${x + w}`);
      x += w + 16;
    }
    assert.ok(p.widths[1] >= 75);
  });
  test("(d) a half-width card: the names ease before the heads grow past their first word", () => {
    // Top 10 Customers in a card half of 1440 (a box of about 500px): every name was "Jaipur…"
    // (64px) while "Sales Invoices" and "Outstanding Amount" took their whole heads
    const cols = [
      { value: 222, head: 66 },
      { value: 134, head: 59, sort: "shown", figure: true },
      { value: 32, head: 100, head_word: 46, figure: true },
      { value: 128, head: 147, head_word: 96, figure: true },
    ];
    const p = plan_columns(cols, 500, { least: 64, ease: 96, cap: [128, 256] });
    assert.equal(p.scroll, false);
    assert.ok(p.widths[0] >= 96, `names at ${p.widths[0]}`);
    assert.ok(p.widths[2] >= 46 && p.widths[3] >= 128);
    assert.equal(used(p), 500);
  });
  test("a first text never goes under its head's first word for it", () => {
    const p = plan_columns(
      [
        { value: 222, head: 120, head_word: 110 },
        { value: 200, head: 50, figure: true },
      ],
      312,
      { least: 64, ease: 96, cap: [128, 256] }
    );
    assert.ok(p.widths[0] >= 110);
  });
});

describe("critic 7 #15, second round: a row's name keeps its first two words", () => {
  // Explore's Sales Invoice list at 900 with Desk's sidebar open (a box of 609px, 477px at 768):
  // every customer was cut to its first word ("Agra…", "Om…", "Goa…")
  const names = [{ ...INVOICES[0], name: 150 }, ...INVOICES.slice(1)];
  for (const room of [609, 477]) {
    test(`at ${room}px the names keep two words and the table scrolls`, () => {
      const p = plan_columns(names, room, {
        least: 64,
        ease: 96,
        cap: [128, 256],
      });
      assert.equal(p.scroll, true);
      assert.ok(
        p.widths[0] >= Math.min(150, Math.floor(room / 3)),
        `names at ${p.widths[0]}`
      );
    });
  }
  test("before, the same table fitted by cutting names to a word", () => {
    const p = plan_columns(INVOICES, 609, {
      least: 64,
      ease: 96,
      cap: [128, 256],
    });
    assert.equal(p.scroll, false);
    assert.ok(p.widths[0] < 150);
  });
  test("a name's two words never take more than a third of the box", () => {
    const p = plan_columns(
      [
        { value: 400, head: 60, name: 300 },
        { value: 60, head: 40, figure: true },
      ],
      390,
      { least: 64, ease: 96, cap: [128, 256] }
    );
    assert.equal(p.scroll, false);
    assert.ok(p.widths[0] >= 130);
  });
  test("three columns at 346 still fit: Sales by Customer Group and by Territory as Kaveri at 390", () => {
    for (const first of [
      { value: 82, head: 66, head_word: 66, name: 82 }, // Customer Group: "Commercial"
      { value: 120, head: 52, name: 60 }, // Territory: "Rest Of The World", two words "Rest Of…"
    ]) {
      const p = plan_columns(
        [
          first,
          { value: 74, head: 60, figure: true },
          { value: 134, head: 90, figure: true },
        ],
        346,
        { least: 64, ease: 96, cap: [128, 256] }
      );
      assert.equal(p.scroll, false, JSON.stringify(p.widths));
      assert.ok(p.widths[0] >= first.name);
    }
  });
});

test("the row's name is read whole before a cheaper text (Columns at 1024, ticket 219)", () => {
  // Columns: "Active Days in First 14", its source, what it does, Used by (11rem)
  const cols = [
    { value: 170, head: 40, name: 100, extra: 24 },
    { value: 100, head: 50 },
    { value: 330, head: 90 },
    { fixed: 176, value: 0 },
  ];
  const p = plan_columns(cols, 592);
  assert.equal(p.scroll, false);
  assert.equal(p.widths[0], 170);
  assert.ok(p.widths[2] < 330);
});

test("the row's name takes what room there is before the other texts share it (ticket 219)", () => {
  // the description's values read alike until late (`distinct`): it no longer takes the room first
  const cols = [
    { value: 190, head: 40, name: 100, extra: 24 },
    { value: 100, head: 50 },
    { value: 330, head: 90, distinct: 184 },
    { fixed: 176, value: 0 },
  ];
  // room for the name whole, not for the name and the source
  const p = plan_columns(cols, 592);
  assert.equal(p.widths[0], 190);
});
