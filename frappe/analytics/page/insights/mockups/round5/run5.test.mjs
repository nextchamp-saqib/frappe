import { test } from "node:test";
import assert from "node:assert/strict";

import { cell, run, type_words } from "./run5.js";

test("a query is refused by what it is, in the order the backend checks", () => {
  assert.deepEqual(run(""), { empty: true });
  assert.deepEqual(run("update `tabToDo` set status = 'Closed'"), {
    refused: "write",
  });
  assert.deepEqual(run("-- close them\ndelete from `tabToDo`"), {
    refused: "write",
  });
  assert.deepEqual(run("with t as (select 1) select * from t"), {
    refused: "with",
  });
  assert.deepEqual(
    run("select * from `tabVersion` v join `tabComment` c on 1"),
    {
      refused: "timeout",
    }
  );
  assert.deepEqual(run("select * from `tabVersion`"), { refused: "row_cap" });
  assert.deepEqual(
    run("select * from `tabVersion` where ref_doctype = 'ToDo'"),
    {
      unknown: true,
    }
  );
});

test("a select gives the rows of the sample it reads", () => {
  assert.deepEqual(run("select name from `tabToDo`"), {
    dataset: "assignments",
  });
  assert.deepEqual(run("SELECT si.name FROM `tabSales Invoice` si"), {
    dataset: "invoices",
  });
  assert.deepEqual(run("select 1"), { unknown: true });
});

test("a column says its type, and a cell its row's currency", () => {
  assert.equal(
    type_words({ fieldtype: "Link", options: "User" }),
    "Link · User"
  );
  assert.equal(type_words({ fieldtype: "Link", options: "" }), "Link");
  assert.equal(type_words({ fieldtype: "Int" }), "Int");
  const net = { fieldname: "net", fieldtype: "Currency", options: "cur" };
  assert.equal(cell(net, { net: 7593.75, cur: "USD" }), "$ 7,593.75");
  assert.equal(cell(net, { net: 471896, cur: "INR" }), "₹ 4,71,896.00");
  assert.equal(
    cell({ fieldname: "d", fieldtype: "Date" }, { d: "2026-12-03" }),
    "03-12-2026"
  );
  assert.equal(cell({ fieldname: "d", fieldtype: "Data" }, { d: null }), "");
});

test("a person on two reader roles is counted once", async () => {
  const { readers_of, limited_of, ROSTER } = await import("./run5.js");
  assert.equal(readers_of(["Projects User"]).length, 12);
  assert.equal(readers_of(["Desk User"]).length, ROSTER.length);
  assert.equal(
    readers_of(["Desk User", "Projects User"]).length,
    ROSTER.length
  );
  assert.equal(readers_of(["Projects User", "Sales User"]).length, 24);
  assert.equal(
    limited_of(readers_of(["Projects User"]), "assignments").length,
    11
  );
  assert.equal(limited_of(readers_of(["Sales User"]), "invoices").length, 3);
  assert.equal(limited_of(readers_of(["Accounts User"]), "invoices").length, 1);
});
