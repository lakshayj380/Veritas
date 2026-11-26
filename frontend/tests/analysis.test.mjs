import { test } from "node:test";
import assert from "node:assert/strict";
import { processingStages } from "../src/lib/analysis.ts";

const document = (overrides = {}) => ({ state: "RECEIVED", summary: {}, current_version: 0, verification: null, ...overrides });
const states = (doc) => processingStages(doc).map((stage) => stage.state);

test("does not invent individual progress while the server is scanning", () => {
  const stages = processingStages(document({ state: "PROCESSING" }));
  assert.deepEqual(stages.map((s) => s.state), ["done", "pending", "pending", "pending", "pending"]);
  assert.equal(stages[1].detail, "Stage not reported");
  assert.equal(stages[2].detail, "Stage not reported");
});

test("reflects review, combined protection and available verification", () => {
  const summary = { total: 2 };
  assert.deepEqual(states(document({ state: "REVIEW_PENDING", summary })), ["done", "done", "done", "waiting", "pending"]);
  assert.deepEqual(states(document({ state: "PROTECTING", summary })), ["done", "done", "done", "active", "pending"]);
  assert.deepEqual(states(document({ state: "AWAITING_APPROVAL", summary, current_version: 1, verification: { outcome: "PASSED_REQUIRED_CHECKS" } })), ["done", "done", "done", "done", "done"]);
});

test("reports failures without marking missing results complete", () => {
  assert.deepEqual(states(document({ state: "QUARANTINED" })), ["done", "pending", "pending", "pending", "pending"]);
  assert.deepEqual(states(document({ state: "VERIFICATION_INCOMPLETE", summary: { total: 0 } })), ["done", "done", "done", "pending", "pending"]);
  assert.deepEqual(states(document({ state: "QUARANTINED", summary: { total: 1 }, current_version: 1, verification: { outcome: "LEAK_DETECTED" } })), ["done", "done", "done", "done", "failed"]);
});
