import { test } from 'node:test';
import assert from 'node:assert/strict';
import { approveBatch } from '../src/lib/bulk-approve.ts';

const records = [
  { id: 'one', name: 'one.txt', version: 1 },
  { id: 'two', name: 'two.txt', version: 3 },
  { id: 'three', name: 'three.txt', version: 2 },
];

function apiError(status, message) { return Object.assign(new Error(message), { status }); }

test('keeps version snapshots and reports per-record conflicts without stopping', async () => {
  const sent = [];
  const result = await approveBatch(records, async (record) => {
    sent.push(record);
    if (record.id === 'two') throw apiError(409, 'Document version changed');
  }, () => false, () => {});
  assert.deepEqual(sent, records);
  assert.equal(result.approved, 2);
  assert.equal(result.attempted, 3);
  assert.equal(result.failures[0].id, 'two');
  assert.equal(result.stopped, false);
});

test('stops after the current record when cancelled', async () => {
  let cancelled = false;
  const result = await approveBatch(records, async () => { cancelled = true; }, () => cancelled, () => {});
  assert.equal(result.approved, 1);
  assert.equal(result.attempted, 1);
  assert.equal(result.stopped, true);
});

test('stops on session or connection failures instead of attempting the entire batch', async () => {
  let calls = 0;
  const result = await approveBatch(records, async () => { calls++; throw apiError(401, 'Session expired'); }, () => false, () => {});
  assert.equal(calls, 1);
  assert.equal(result.failures.length, 1);
  assert.equal(result.stopReason, 'Session expired');
  assert.equal(result.stopped, true);
});

test('continues past a two-person approval restriction for one record', async () => {
  const result = await approveBatch(records, async (record) => {
    if (record.id === 'one') throw apiError(403, 'This workspace requires a second person to approve releases.');
  }, () => false, () => {});
  assert.equal(result.approved, 2);
  assert.equal(result.failures.length, 1);
  assert.equal(result.stopped, false);
});
