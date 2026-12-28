import assert from 'node:assert/strict';
import {test} from 'node:test';
import {byListOrder} from '../shared/protocol.ts';
import {clampWidth, DEFAULT_WIDTH, MAX_WIDTH, MIN_WIDTH, parseLayout} from '../web/src/sidebar.ts';

test('a stored layout is used, and anything unreadable gives the default', () => {
  assert.deepEqual(parseLayout('{"width":300,"hidden":true}'), {width: 300, hidden: true});
  for (const stored of [null, '', 'oops', 'null', '7', '{"width":"wide","hidden":"no"}']) {
    assert.deepEqual(parseLayout(stored), {width: DEFAULT_WIDTH, hidden: false});
  }
});

test('the width stays usable', () => {
  assert.equal(clampWidth(-50), MIN_WIDTH);
  assert.equal(clampWidth(5000), MAX_WIDTH);
  assert.equal(parseLayout('{"width":9}').width, MIN_WIDTH);
});

test('pinned surfaces come first and keep their order; the rest are newest first', () => {
  const list = [
    {id: 'old', updatedAt: '1'},
    {id: 'new', updatedAt: '9'},
    {id: 'second', updatedAt: '8', pinnedAt: '5'},
    {id: 'first', updatedAt: '2', pinnedAt: '4'},
  ];
  assert.deepEqual(list.sort(byListOrder).map(({id}) => id), ['first', 'second', 'new', 'old']);
});
