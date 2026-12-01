import test from "node:test";
import assert from "node:assert/strict";
import { PulseClient } from "../src/api.js";

test("PulseClient constructs with baseUrl", () => {
  const client = new PulseClient("http://127.0.0.1:8080");
  assert.equal(client.baseUrl, "http://127.0.0.1:8080");
});
