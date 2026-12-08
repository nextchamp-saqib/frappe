import { read_from_query } from "../explore/state.js";
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  account_words,
  default_port,
  file_name_of,
  kind_options,
  missing,
  takes,
  outcome_theme,
  failure_actions,
  read_failure,
  settings_of,
} from "./words.js";

test("the port follows the type", () => {
  assert.equal(default_port("MariaDB"), 3306);
  assert.equal(default_port("Postgres"), 5432);
  assert.equal(default_port("ClickHouse"), 8123);
  assert.equal(default_port("DuckDB"), null);
});

test("a DuckDB file needs a file or a name, not both, and no account", () => {
  const s = { database_type: "DuckDB", duckdb_file: "", file_name: "" };
  assert.equal(
    missing(s),
    "Upload its file, or give a name in the analytics folder"
  );
  assert.equal(missing({ ...s, file_name: "billing.duckdb" }), "");
  assert.equal(missing({ ...s, duckdb_file: "/private/files/b.duckdb" }), "");
  assert.equal(
    missing({ ...s, duckdb_file: "/private/files/b.duckdb", file_name: "b" }),
    "Give an uploaded file or a name in the folder, not both"
  );
});

test("a kind this server lacks the extra of is listed, greyed, with what it needs", () => {
  const options = kind_options([
    { name: "MariaDB", missing: null },
    {
      name: "ClickHouse",
      missing: "needs the clickhouse extra: ask the server's admin",
    },
  ]);
  assert.deepEqual(options[0], {
    label: "MariaDB",
    value: "MariaDB",
    disabled: false,
  });
  assert.equal(options[1].disabled, true);
  assert.match(options[1].label, /^ClickHouse: needs the clickhouse extra/);
  assert.equal(takes({ fields: ["duckdb_file", "file_name"] }, "host"), false);
  assert.equal(takes(undefined, "host"), true);
  assert.equal(
    file_name_of("/private/files/Bill%20ing.duckdb"),
    "Bill ing.duckdb"
  );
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

test("a One table Dataset's rows are read from its table, an SQL one's from its query", () => {
  assert.equal(
    read_from_query([{ seconds: 0.4, table: true }]),
    "read from its table now, in 0.4 s"
  );
  assert.equal(
    read_from_query([{ seconds: 0.4 }]),
    "read from its query now, in 0.4 s"
  );
  assert.equal(
    read_from_query([{ seconds: 0.4, file: true }]),
    "read from its file now, in 0.4 s"
  );
});

test("a source turned off offers no Retry to a System Manager, only the way to turn it on", () => {
  const keys = (e) => failure_actions(read_failure(e, "T")).map((a) => a.key);
  assert.deepEqual(keys(manager("SourceOff", "it is turned off")), ["open"]);
  assert.deepEqual(keys(manager("SourceUnreachable", "nothing answers")), [
    "retry",
    "open",
  ]);
  assert.deepEqual(
    keys({ exc_type: "SourceOff", messages: ["T could not be read"] }),
    ["retry"]
  );
});
