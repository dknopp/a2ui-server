import assert from 'node:assert/strict';
import {test} from 'node:test';
import {fillLanes} from '../web/src/lanes.ts';

const lanes = [
  {key: 'todo', label: 'To do'},
  {key: 'done', label: 'Done', folded: true},
];
const cardsByLane = (items: Array<Record<string, unknown>>) =>
  fillLanes(lanes, items).map(({lane, cards}) => [lane.label, cards.map(({key}) => key)]);

test('items go to their lanes in order, and an empty lane stays', () => {
  assert.deepEqual(cardsByLane([{key: 'A', lane: 'todo'}, {key: 'B', lane: 'todo'}]), [['To do', ['A', 'B']], ['Done', []]]);
});

test('an item with an unknown or missing lane gets a lane at the end instead of vanishing', () => {
  const items = [{key: 'A', lane: 'qa'}, {key: 'B'}, {key: 'C', lane: 'done'}, {key: 'D', lane: 'constructor'}];
  assert.deepEqual(cardsByLane(items), [['To do', []], ['Done', ['C']], ['Other', ['A', 'B', 'D']]]);
});

test('only http and https addresses become links; the label of any other stays as text', () => {
  const links = [
    {label: 'PR 1', url: 'https://example.com/1'},
    {label: 'Local', url: 'http://localhost:3000/'},
    {label: 'Script', url: 'javascript:alert(1)'},
    {label: 'Hidden', url: ' java\nscript:alert(1)'},
    {label: 'Data', url: 'data:text/html,x'},
    {label: 'Relative', url: '/pull/1'},
    {url: 'https://example.com/2'},
    null,
    'text',
  ];
  assert.deepEqual(fillLanes(lanes, [{lane: 'todo', links}])[0]!.cards[0]!.links, [
    {label: 'PR 1', href: 'https://example.com/1'},
    {label: 'Local', href: 'http://localhost:3000/'},
    {label: 'Script', href: undefined},
    {label: 'Hidden', href: undefined},
    {label: 'Data', href: undefined},
    {label: 'Relative', href: undefined},
    {label: 'https://example.com/2', href: 'https://example.com/2'},
  ]);
});

test('values of the wrong type are left out rather than breaking the board', () => {
  const [card] = fillLanes(lanes, [{key: 7, title: {a: 1}, summary: null, tag: ['x'], links: 'none', lane: 'todo'}])[0]!.cards;
  assert.deepEqual(card, {index: 0, key: '7', title: '', summary: '', tag: '', links: []});
});
