import assert from "node:assert/strict";
import { test } from "node:test";

import { delete_words } from "./delete_words.js";

test("Delete names the maker of a dashboard the person did not make", () => {
  assert.equal(
    delete_words("Administrator"),
    "Administrator made it, and it goes for everyone who opens it. Its charts are kept. This cannot be undone."
  );
  assert.equal(delete_words(""), "Its charts are kept. This cannot be undone.");
});
