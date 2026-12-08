// node --test frappe/analytics/page/insights/builder_shell/chart_options.test.mjs
import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  keys_of,
  place_color,
  read_number,
  retype,
  dropped_words,
  sections_of,
  series_words,
  series_colors,
  set_series,
  stack_why_not,
  tab_type,
  types_of,
  values_of,
  why_not_of,
} from "./chart_options.js";

const NET = { key: "net", label: "Net Sales" };
const COUNT = { key: "invoices", label: "Invoices" };

describe("a change of type (ticket 89's rule, said)", () => {
  test("keeps what the new type draws and names what it left out", () => {
    const options = {
      title: "Paid",
      stacked: "percent",
      series: { invoices: { type: "line", axis: "y2" } },
      reference_lines: [{ value: 5 }],
    };
    const pie = retype("Bar", options, "Donut");
    assert.equal(pie.chart_type, "Donut");
    assert.deepEqual(pie.options, { title: "Paid" });
    assert.deepEqual(pie.dropped, [
      "the stack to 100%",
      "each series' mark and axis",
      "the reference line",
    ]);
    assert.equal(
      dropped_words("Donut", pie.dropped),
      "A Pie does not draw the stack to 100%, each series' mark and axis, the reference line: put aside, back when you pick a type that draws it."
    );
    // a Line keeps the series and lines; its lines do not stack, so the stack goes, said
    const line = retype(
      "Bar",
      { stacked: true, series: { net: { type: "line" } } },
      "Line"
    );
    assert.deepEqual(line.options, { series: { net: { type: "line" } } });
    assert.deepEqual(line.dropped, ["the stack"]);
    // an area keeps its stack
    const area = retype("Bar", { stacked: "percent" }, "Area");
    assert.deepEqual(area, {
      chart_type: "Line",
      options: { stacked: "percent", area: true },
      dropped: [],
    });
    assert.equal(tab_type(area.chart_type, area.options), "Area");
    assert.deepEqual(retype("Line", area.options, "Bar").options, {
      stacked: "percent",
    });
  });

  test("a Row keeps each series' colour and names its mark and axis", () => {
    const row = retype(
      "Bar",
      {
        series: {
          net: { type: "line", axis: "y2", color: "green" },
          invoices: { color: "red" },
          paid: { axis: "y2" },
        },
      },
      "Row"
    );
    assert.deepEqual(row.options, {
      series: { net: { color: "green" }, invoices: { color: "red" } },
    });
    assert.deepEqual(row.dropped, ["each series' mark and axis"]);
    // a series of bars on the one axis loses nothing a Row draws
    assert.deepEqual(
      retype("Bar", { series: { net: { type: "bar", color: "red" } } }, "Row"),
      {
        chart_type: "Row",
        options: { series: { net: { color: "red" } } },
        dropped: [],
      }
    );
  });

  test("says nothing of what holds nothing", () => {
    assert.deepEqual(
      retype("Table", { totals: true, explore: { steps: [] } }, "Bar").dropped,
      []
    );
    assert.deepEqual(retype("Table", { totals: false }, "Bar").dropped, [
      "no total row",
    ]);
  });
});

test("each type shows only its sections (H1)", () => {
  assert.equal(sections_of("Bar").series, true);
  assert.equal(sections_of("Row").series, true);
  assert.equal(sections_of("Donut").reference_lines, false);
  assert.equal(sections_of("Donut").slices, true);
  assert.equal(sections_of("Table").table, true);
  assert.equal(sections_of("Table").axes, false);
  assert.deepEqual(
    Object.values(sections_of("Number")).filter(Boolean),
    [],
    "a Number has only its title"
  );
  assert.ok(keys_of("Line").includes("area"));
  assert.ok(keys_of("Row").includes("series"));
});

describe("a series", () => {
  test("on a Row is told and kept by its colour alone", () => {
    assert.equal(series_words("Row", {}, NET), "Automatic colour");
    const options = set_series("Row", {}, NET, {
      type: "bar",
      axis: "y",
      color: "green",
    });
    assert.deepEqual(options, { series: { net: { color: "green" } } });
    assert.equal(series_words("Row", options, NET), "Green");
  });

  test("says its mark and axis, and stores only what is not the chart's own", () => {
    assert.equal(series_words("Bar", {}, NET), "Bar · left axis");
    const options = set_series("Bar", {}, COUNT, { type: "line", axis: "y2" });
    // on a Bar's right axis a line is the chart's own mark: only the axis is stored
    assert.deepEqual(options, { series: { invoices: { axis: "y2" } } });
    assert.equal(series_words("Bar", options, COUNT), "Line · right axis");
    assert.deepEqual(
      set_series("Bar", {}, COUNT, { type: "bar", axis: "y2" }),
      {
        series: { invoices: { type: "bar", axis: "y2" } },
      }
    );
    assert.deepEqual(
      set_series("Bar", options, COUNT, { type: "bar", axis: "y" }),
      {}
    );
    // an added percent is on the right axis unless the person says otherwise
    const share = {
      key: "share",
      label: "Share",
      show_as: "share_of_total",
      format: "Percent",
      own_axis: "y2",
    };
    assert.equal(series_words("Line", {}, share), "Line · right axis");
    assert.deepEqual(
      set_series("Line", {}, share, { type: "line", axis: "y" }),
      {
        series: { share: { axis: "y" } },
      }
    );
  });

  test("a colour is one of the palette's names, kept when the mark changes (DK19)", () => {
    const green = set_series("Bar", {}, NET, {
      type: "bar",
      axis: "y",
      color: "green",
    });
    assert.deepEqual(green, { series: { net: { color: "green" } } });
    assert.equal(series_words("Bar", green, NET), "Bar · left axis · Green");
    // the editor's mark and axis alone keep the colour; null gives it back to the palette
    const line = set_series("Bar", green, NET, { type: "line", axis: "y" });
    assert.deepEqual(line, {
      series: { net: { type: "line", color: "green" } },
    });
    assert.deepEqual(
      set_series("Bar", line, NET, { type: "bar", axis: "y", color: null }),
      {}
    );
    // a name the palette does not have is not stored
    assert.deepEqual(
      set_series("Bar", {}, NET, { type: "bar", axis: "y", color: "#00ff00" }),
      {}
    );
    assert.deepEqual(
      series_colors()
        .map((c) => c.label)
        .slice(0, 5),
      ["Blue", "Green", "Violet", "Amber", "Red"]
    );
  });

  test("a stack needs two series that stack, and says why not", () => {
    assert.equal(
      stack_why_not("Bar", {}, [NET]),
      "One series: nothing to stack"
    );
    assert.equal(stack_why_not("Bar", {}, [NET], { split: true }), "");
    assert.equal(stack_why_not("Row", {}, [NET], { one_bar: true }), "");
    // an Area's one group is not one bar; values with no group are bars of their own
    assert.match(
      stack_why_not("Area", { area: true }, [NET], { one_bar: true }),
      /One series/
    );
    assert.match(
      stack_why_not("Bar", {}, [NET, COUNT], { grouped: false }),
      /group by a field/
    );
    assert.equal(stack_why_not("Bar", {}, [NET, COUNT]), "");
    assert.match(
      stack_why_not("Bar", {}, [
        { ...NET, unit: "Currency" },
        { ...COUNT, unit: "Number" },
      ]),
      /different units/
    );
    const on_right = { series: { invoices: { type: "line", axis: "y2" } } };
    assert.equal(
      stack_why_not("Bar", on_right, [NET, COUNT]),
      "One series: nothing to stack"
    );
    assert.equal(
      stack_why_not("Line", {}, [NET, COUNT]),
      "Lines do not stack: pick Area to stack"
    );
    assert.equal(stack_why_not("Area", { area: true }, [NET, COUNT]), "");
  });
});

test("values are the result's metric columns", () => {
  assert.deepEqual(
    values_of([
      { name: "period", kind: "time" },
      { name: "net", label: "Net Sales", kind: "metric" },
    ]),
    [
      {
        key: "net",
        label: "Net Sales",
        show_as: undefined,
        format: undefined,
        axis: "y",
        why: null,
        own_axis: "y",
        unit: "Number",
        two_units: false,
        split: false,
      },
    ]
  );
  // split by a group, its groups are the series: no colour of its own is said
  const [split] = values_of([
    { name: "period", kind: "time" },
    { name: "territory", kind: "group" },
    { name: "net", label: "Net Sales", kind: "metric" },
  ]);
  assert.equal(split.split, true);
  assert.equal(
    series_words("Bar", { series: { net: { color: "green" } } }, split),
    "Bar · left axis"
  );
  // UR22: a formula in another unit than the values it reads is on the right axis
  const [billed, rate] = values_of([
    { name: "period", kind: "time" },
    { name: "billed", kind: "metric", format: "Currency" },
    {
      name: "rate",
      kind: "metric",
      format: "Percent",
      formula: "({billed} - {owed}) / {billed} * 100",
    },
  ]);
  assert.equal(series_words("Line", {}, billed), "Line · left axis");
  assert.equal(series_words("Line", {}, rate), "Line · right axis");
});

test("in two units a value moves with its unit, and a third unit's value says it is not drawn", () => {
  const columns = [
    { name: "period", kind: "time" },
    { name: "count", label: "Count", kind: "metric", format: "Number" },
    { name: "net", label: "Net", kind: "metric", format: "Currency" },
    {
      name: "change",
      label: "Net: % change",
      kind: "metric",
      format: "Percent",
      show_as: "percent_change",
    },
  ];
  const [count, net, change] = values_of(columns);
  assert.equal(series_words("Bar", {}, count), "Bar · left axis");
  assert.equal(series_words("Bar", {}, net), "Line · right axis");
  assert.equal(series_words("Bar", {}, change), "Not drawn: a third unit");
  // Net to the left takes the count to the right, and a pick of the count's axis goes
  const options = set_series(
    "Bar",
    { series: { count: { axis: "y", type: "line" } } },
    net,
    { type: "bar", axis: "y" }
  );
  assert.deepEqual(options, {
    series: { count: { type: "line" }, net: { axis: "y" } },
  });
  // amounts over ₹ and $: an axis per currency, and the count not drawn
  const [count3, net3] = values_of(columns, {}, { amounts: ["net"] });
  assert.equal(series_words("Bar", {}, net3), "Bar · per currency");
  assert.equal(series_words("Bar", {}, count3), "Not drawn: a third unit");
  assert.equal(count3.two_units, false);
  const [count2, net2] = values_of(columns, options);
  assert.equal(series_words("Bar", options, net2), "Bar · left axis");
  assert.equal(series_words("Bar", options, count2), "Line · right axis");
  // the same axis again keeps the other values' picks
  assert.deepEqual(
    set_series("Bar", options, net2, { type: "line", axis: "y" }).series.count,
    {
      type: "line",
    }
  );
});

test("the Series items say what the chart draws: one axis without time or a group, one value split", () => {
  const metrics = [
    { name: "count", label: "Count", kind: "metric", format: "Number" },
    { name: "net", label: "Net", kind: "metric", format: "Currency" },
  ];
  const [count, net] = values_of(metrics);
  assert.equal(series_words("Bar", {}, count), "Bar · left axis");
  assert.equal(series_words("Bar", {}, net), "Not drawn: one axis");
  const row = values_of(
    [{ name: "t", kind: "group" }, ...metrics],
    {},
    { type: "Row" }
  );
  assert.equal(series_words("Row", {}, row[1]), "Not drawn: one axis");
  const split = values_of([
    { name: "period", kind: "time" },
    { name: "territory", kind: "group" },
    ...metrics,
  ]);
  assert.equal(series_words("Bar", {}, split[0]), "Bar · left axis");
  assert.equal(
    series_words("Bar", {}, split[1]),
    "Not drawn: split, one value"
  );
});

test("a typed number reads with its separators", () => {
  assert.equal(read_number("2,50,00,000"), 25000000);
  assert.equal(read_number(" 2.5e7 "), 25000000);
  assert.equal(read_number("a lot"), null);
  assert.equal(read_number(""), null);
});

// spec-next part 11's proofs: each case's options, as the Chart tab writes them, are kept by their
// own type, and chart_config draws each with nothing left unsaid
const PROOFS = {
  DK16: { chart_type: "Row", stacked: "percent" },
  "DK16 pie": { chart_type: "Donut", shape: "half" },
  RV06: { chart_type: "Donut" },
  UR11: { chart_type: "Table" },
  UR36: {
    chart_type: "Bar",
    reference_lines: [{ value: 25000000, label: "Target" }],
  },
  "UR38 area": {
    chart_type: "Line",
    area: true,
    palette: ["#2490EF"],
    y_label: "Net sales",
  },
  "UR38 table": { chart_type: "Table", color_scale: { billed: "sequential" } },
  "RP-C4": {
    chart_type: "Bar",
    series: { paid_share: { type: "line", axis: "y2" } },
  },
  "RP-E3": { chart_type: "Bar", stacked: "percent" },
};
test("the seven Chart cases' options are kept by their type (DK16 … RP-E3)", () => {
  for (const [id, { chart_type, ...options }] of Object.entries(PROOFS)) {
    const picked = tab_type(chart_type, options);
    const kept = retype(chart_type, options, picked);
    assert.deepEqual(kept.options, options, id);
    assert.deepEqual(kept.dropped, [], id);
    for (const key of Object.keys(options))
      assert.ok(keys_of(chart_type).includes(key), `${id} ${key}`);
  }
});

describe("the colour a series takes by its place (ticket 114's review)", () => {
  test("one value the chart's own, several a hue each, none under a named palette", () => {
    assert.equal(place_color({}, [NET], NET), "var(--chart-sequential-1)");
    assert.equal(place_color({ color: "#123456" }, [NET], NET), "#123456");
    assert.equal(
      place_color({}, [NET, COUNT], COUNT),
      "var(--chart-categorical-2)"
    );
    assert.equal(place_color({ palette: "warm" }, [NET, COUNT], NET), null);
  });
});

describe("the types a result can draw (ticket 224)", () => {
  test("values without a group are a Number, a Funnel or a Table; grouped, any but a Funnel", () => {
    assert.deepEqual(types_of("number"), ["Number", "Funnel", "Table"]);
    assert.ok(!types_of("grouped").includes("Funnel"));
    assert.deepEqual(types_of("rows"), ["Table"]);
    assert.match(why_not_of("grouped").Funnel, /without a group/);
    assert.equal(typeof why_not_of("number"), "string");
  });
  test("a Funnel keeps only the options every type keeps", () => {
    const { options, dropped } = retype(
      "Bar",
      { stacked: true, title: "T" },
      "Funnel"
    );
    assert.deepEqual(options, { title: "T" });
    assert.deepEqual(dropped, ["the stack"]);
    assert.deepEqual(sections_of("Funnel"), {
      series: false,
      stack: false,
      reference_lines: false,
      axes: false,
      slices: false,
      table: false,
      labels: false,
    });
  });
});
