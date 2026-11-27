import { test } from 'node:test';
import assert from 'node:assert/strict';
import { processFolderRecord } from '../src/lib/folder-workflow.ts';

function doc(state, version = 1, allowed = true) {
  return { state, current_version: version, can: { approve: allowed }, versions: [{ number: version, sha256: 'a'.repeat(64) }], verification: { issues: [{ severity: 'review' }] } };
}
function fixture(states) {
  const calls = [];
  const api = {
    document: async () => states.shift(),
    findings: async () => [{ id: 'a', review: 'pending' }, { id: 'b', review: 'confirmed' }],
    confirm: async (...args) => { calls.push(['confirm', ...args]); },
    redact: async (...args) => { calls.push(['redact', ...args]); },
    approve: async (...args) => { calls.push(['approve', ...args]); },
    pause: async () => {},
  };
  return { calls, api };
}

test('automatically confirms pending findings, verifies and approves the exact version', async () => {
  const { calls, api } = fixture([doc('PROCESSING', 0), doc('REVIEW_PENDING', 0), doc('PROTECTING', 0), doc('AWAITING_APPROVAL', 2)]);
  const result = await processFolderRecord('doc', api);
  assert.equal(result.approved, true);
  assert.deepEqual(calls, [['confirm', 'doc', 0, ['a']], ['approve', 'doc', 2]]);
});

test('redacts verifier flags and approves only after verification passes', async () => {
  const { calls, api } = fixture([doc('HITL_PENDING', 2), doc('AWAITING_APPROVAL', 3)]);
  const result = await processFolderRecord('doc', api);
  assert.equal(result.approved, true);
  assert.deepEqual(calls, [['redact', 'doc', 2, 'a'.repeat(64)], ['approve', 'doc', 3]]);
});

test('does not approve blocked, still-flagged, or unauthorized records', async () => {
  for (const states of [[doc('QUARANTINED')], [doc('HITL_PENDING'), doc('HITL_PENDING', 2)], [doc('AWAITING_APPROVAL', 1, false)]]) {
    const { calls, api } = fixture(states);
    const result = await processFolderRecord('doc', api);
    assert.equal(result.approved, false);
    assert.equal(calls.some(([action]) => action === 'approve'), false);
  }
});

test('does not approve when checked review fails', async () => {
  const { calls, api } = fixture([doc('REVIEW_PENDING', 0)]);
  api.confirm = async () => { throw new Error('finding changed'); };
  await assert.rejects(processFolderRecord('doc', api), /finding changed/);
  assert.equal(calls.some(([action]) => action === 'approve'), false);
});
