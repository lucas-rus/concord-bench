import { test } from "node:test";
import assert from "node:assert/strict";
import { getHealth } from "@/api.js";

test("api module exports getHealth", () => {
  assert.equal(typeof getHealth, "function");
});
