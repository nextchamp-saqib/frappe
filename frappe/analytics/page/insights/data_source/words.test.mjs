import { test } from "node:test";
import assert from "node:assert/strict";

import {
  account_words,
  default_port,
  missing,
  outcome_theme,
  read_failure,
  settings_of,
} from "./words.js";

test("the port follows the type", () => {
  assert.equal(default_port("MariaDB"), 3306);
  assert.equal(default_port("Postgres"), 5432);
});

test("the account's three states", () => {
  assert.deepEqual(account_words(false), {
    theme: "green",
    text: "Can only read",
  });
  assert.equal(account_words(true).theme, "amber");
  assert.equal(account_words(null).text, "Not known");
  assert.equal(outcome_theme({ ok: true, can_write: true }), "amber");
  assert.equal(outcome_theme({ ok: true, can_write: null }), "gray");
  assert.equal(outcome_theme({ ok: false }), "red");
});

test("what is missing before a test, and a change found", () => {
  const s = { host: "db", database_name: "d", username: "u", port: "3306" };
  assert.equal(missing(s), "Give its password");
  assert.equal(missing(s, { saved: true }), "");
  assert.equal(
    missing({ ...s, port: "33a" }, { saved: true }),
    "Its port is a number"
  );
  assert.equal(settings_of({ ...s, port: 3306 }), settings_of(s));
  assert.notEqual(settings_of({ ...s, port: 3307 }), settings_of(s));
});

const manager = (exc_type, words) => ({
  exc_type,
  messages: [
    `Dataset <strong>Support Tickets</strong>: Data Source <a href="/desk/insights/data-sources/Ware%20house">Ware &amp; house</a> could not be read: ${words}`,
  ],
});

test("a System Manager gets the reason and the way to the source", () => {
  const f = read_failure(
    manager(
      "SourceUnreachable",
      "nothing answers at <strong>127.0.0.1</strong>, port 1 (the database said: refused)"
    ),
    "Tickets"
  );
  assert.equal(f.message, "Data Source Ware & house did not answer");
  assert.equal(
    f.detail,
    "Nothing answers at 127.0.0.1, port 1 (the database said: refused)"
  );
  assert.deepEqual(f.open, {
    label: "Open Ware & house",
    href: "/desk/insights/data-sources/Ware%20house",
    icon: "lucide-database-zap",
  });
  assert.equal(
    read_failure(manager("SourceLoginRefused", "x"), "T").message,
    "Data Source Ware & house refused its login"
  );
  const off = read_failure(manager("SourceOff", "it is turned off"), "T");
  assert.equal(off.kind, "off");
  assert.equal(off.detail, "Turn it on to read it again.");
});

test("a reader gets one neutral sentence, never the host", () => {
  const e = {
    exc_type: "SourceUnreachable",
    messages: [
      "Dataset <strong>Support Tickets</strong> could not be read just now. A System Manager can see why.",
    ],
  };
  const f = read_failure(e, "Tickets by Priority");
  assert.equal(f.message, "Tickets by Priority could not be read just now");
  assert.equal(f.detail, "A System Manager can see why.");
  assert.equal(f.open, null);
});

test("a slow Dataset offers its page to a System Manager; other failures are not this", () => {
  const f = read_failure(
    {
      exc_type: "DatasetTooSlow",
      messages: [
        'Dataset <a href="/desk/insights/datasets/Orders">Orders</a> ran longer than 15 seconds: group or filter in its query',
      ],
    },
    "Orders by Month"
  );
  assert.equal(f.kind, "slow");
  assert.equal(f.open.label, "Open Dataset Orders");
  assert.equal(
    read_failure({ exc_type: "ValidationError", messages: ["x"] }, "T"),
    null
  );
});
