import { test } from 'node:test';
import assert from 'node:assert/strict';
import { reviewBatch, reviewPollDelay } from '../src/lib/bulk-review.ts';

const targets = [
  { kind: 'findings', id: 'one', name: 'one.txt', version: 0, finding_ids: ['a', 'b'] },
  { kind: 'findings', id: 'two', name: 'two.txt', version: 1, finding_ids: ['c'] },
  { kind: 'findings', id: 'three', name: 'three.txt', version: 1, finding_ids: ['d'] },
];
const apiError = (status, message) => Object.assign(new Error(message), { status });

test('checks quick jobs promptly and backs off for slower jobs', () => {
  assert.deepEqual(Array.from({ length: 7 }, (_, attempt) => reviewPollDelay(attempt)), [150, 250, 400, 600, 800, 1000, 1000]);
});

test('uses each snapshot and waits for verification before starting the next', async () => {
  const events = [];
  const result = await reviewBatch(targets, async (target) => { events.push(`submit:${target.id}:${target.finding_ids.join(',')}`); },
    async (target) => { events.push(`verified:${target.id}`); return target.id === 'two' ? 'HITL_PENDING' : 'AWAITING_APPROVAL'; },
    () => false, () => {});
  assert.deepEqual(events, ['submit:one:a,b', 'verified:one', 'submit:two:c', 'verified:two', 'submit:three:d', 'verified:three']);
  assert.equal(result.submitted, 3);
  assert.equal(result.issues.length, 1);
  assert.equal(result.issues[0].id, 'two');
  assert.equal(result.stopped, false);
});

test('skips changed records without changing their findings', async () => {
  const sent = [];
  const result = await reviewBatch(targets, async (target) => {
    sent.push(target.id);
    if (target.id === 'two') throw apiError(409, 'Pending findings changed');
  }, async () => 'AWAITING_APPROVAL', () => false, () => {});
  assert.deepEqual(sent, ['one', 'two', 'three']);
  assert.equal(result.submitted, 2);
  assert.equal(result.issues[0].id, 'two');
});

test('stops after cancellation or loss of authentication', async () => {
  let cancel = false;
  const cancelled = await reviewBatch(targets, async () => { cancel = true; }, async () => null, () => cancel, () => {});
  assert.equal(cancelled.submitted, 1);
  assert.equal(cancelled.attempted, 1);
  assert.equal(cancelled.stopped, true);
  let calls = 0;
  const expired = await reviewBatch(targets, async () => { calls++; throw apiError(403, 'step-up authentication required'); }, async () => 'AWAITING_APPROVAL', () => false, () => {});
  assert.equal(calls, 1);
  assert.equal(expired.stopReason, 'step-up authentication required');
  assert.equal(expired.stopped, true);
});

test('reports an uncertain processing result and does not submit further records', async () => {
  let calls = 0;
  const result = await reviewBatch(targets, async () => { calls++; }, async () => { throw new Error('Connection lost'); }, () => false, () => {});
  assert.equal(calls, 1);
  assert.equal(result.submitted, 1);
  assert.match(result.issues[0].message, /submitted.*status is unknown/);
  assert.equal(result.stopped, true);
});
