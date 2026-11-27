import { test } from 'node:test';
import assert from 'node:assert/strict';
import { paginate } from '../src/lib/pagination.ts';

test('limits each page while preserving the full result count', () => {
  const records = Array.from({ length: 10924 }, (_, index) => index);
  const first = paginate(records, 0, 50);
  const second = paginate(records, 1, 50);
  assert.equal(first.total, 10924);
  assert.equal(first.items.length, 50);
  assert.equal(first.pages, 219);
  assert.equal(first.items[0], 0);
  assert.equal(second.items[0], 50);
  assert.equal(second.items.at(-1), 99);
});

test('keeps a valid page when the list changes and handles an empty list', () => {
  const last = paginate(Array.from({ length: 53 }, (_, index) => index), 100, 50);
  assert.equal(last.page, 1);
  assert.deepEqual(last.items, [50, 51, 52]);
  const empty = paginate([], 3, 50);
  assert.equal(empty.page, 0);
  assert.equal(empty.total, 0);
  assert.deepEqual(empty.items, []);
});
