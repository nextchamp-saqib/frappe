import { test } from "node:test";
import assert from "node:assert/strict";

import {
  account_words,
  default_port,
  failure_words,
  guess_columns,
  test_outcome,
} from "./run6.js";

const source = {
  title: "Helpdesk",
  database_type: "MariaDB",
  host: "db.helpdesk.example.com",
  port: 3306,
  username: "reporting_ro",
};

test("a test says the account's three states, and a refusal for each failure", () => {
  assert.equal(test_outcome("read_only", source).can_write, false);
  assert.equal(test_outcome("can_write", source).can_write, true);
  assert.equal(test_outcome("not_known", source).can_write, null);
  for (const s of ["read_only", "can_write", "not_known"])
    assert.equal(test_outcome(s, source).ok, true);
  assert.equal(test_outcome("can_write", source).theme, "amber");
  const login = test_outcome("login", source);
  assert.equal(login.ok, false);
  assert.match(login.title, /reporting_ro/);
  assert.match(test_outcome("unreached", source).title, /within 5 seconds/);
  assert.match(
    test_outcome("private", source).detail,
    /data_source_allowed_hosts/
  );
  // no host: said before any connection
  assert.match(
    test_outcome("read_only", { ...source, host: " " }).title,
    /no host/
  );
});

test("the account's line follows what the test found", () => {
  assert.equal(account_words(false).theme, "green");
  assert.equal(account_words(true).theme, "amber");
  assert.equal(account_words(null).theme, "gray");
  assert.equal(account_words(undefined).theme, "gray");
});

test("a reader is told the same neutral sentence for every reason; a System Manager the reason", () => {
  const at = {
    source: "Helpdesk",
    label: "Open Tickets",
    host: "db.helpdesk.example.com",
  };
  const reader = ["down", "slow", "login"].map((r) =>
    failure_words(r, { ...at, viewer: "reader" })
  );
  assert.equal(new Set(reader.map((w) => w.message)).size, 1);
  for (const w of reader) {
    assert.doesNotMatch(w.message + w.detail, /example\.com|Helpdesk|login|15/);
    assert.equal(w.reason, null);
  }
  const down = failure_words("down", { ...at, viewer: "manager" });
  assert.match(down.message, /^Data Source Helpdesk did not answer$/);
  assert.match(down.detail, /db\.helpdesk\.example\.com/);
  assert.match(
    failure_words("slow", { ...at, viewer: "manager" }).message,
    /15 seconds/
  );
  assert.match(
    failure_words("login", { ...at, viewer: "manager" }).detail,
    /password/
  );
});

test("a table's columns are typed from the database's own types", () => {
  const cols = guess_columns({
    columns: [
      { name: "id", type: "bigint" },
      { name: "raised_by", type: "varchar", names_of: "User" },
      { name: "placed_at", type: "timestamptz" },
      { name: "total", type: "numeric" },
      { name: "is_first", type: "tinyint(1)" },
      { name: "active", type: "boolean" },
      { name: "meta", type: "jsonb" },
      { name: "shape", type: "geometry" },
    ],
  });
  assert.deepEqual(
    cols.map((c) => c.fieldtype),
    ["Int", "Data", "Datetime", "Float", "Int", "Check", "Data", "Data"]
  );
  // guessed Data; the hint offers Link · User first
  assert.equal(cols[1].names_of, "User");
});

test("a port follows the database type", () => {
  assert.equal(default_port("MariaDB"), 3306);
  assert.equal(default_port("Postgres"), 5432);
});
