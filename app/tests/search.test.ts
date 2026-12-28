import assert from 'node:assert/strict';
import {test} from 'node:test';
import {matchesSearch} from '../web/src/search.ts';

test('search ignores case and word order, and an empty search finds everything', () => {
  assert.ok(matchesSearch('Weekly Sales Report', 'report sales'));
  assert.ok(matchesSearch('Weekly Sales Report', 'eek'));
  assert.ok(matchesSearch('Weekly Sales Report', '  '));
  assert.ok(!matchesSearch('Weekly Sales Report', 'sales march'));
});
