import assert from 'node:assert/strict';
import {test} from 'node:test';
import {componentSchemas, componentSummary} from '../server/catalog.ts';
import {buildSurface, missingBindings, updateSurface, type Component} from '../server/surfaces.ts';

const text = (id: string, value: unknown = id): Component => ({id, component: 'Text', text: value});
const column = (id: string, ...children: string[]): Component => ({id, component: 'Column', children});
const build = (components: Component[], data = {}) => buildSurface({id: 'demo', title: 'Demo', components, data});

test('a valid surface keeps its components and data', () => {
  const surface = build([column('root', 'a'), text('a', {'@path': '/name'})], {name: 'Ada'});
  assert.deepEqual(surface.data, {name: 'Ada'});
  assert.equal(surface.revision, 1);
});

for (const [name, components, message] of [
  ['an unknown component', [{id: 'root', component: 'Nope'}], /Unknown component type 'Nope'/],
  ['a missing child', [column('root', 'gone')], /non-existent component 'gone'/],
  ['no root', [text('a')], /Missing root/],
  ['an unattached component', [text('root'), text('b')], /not reachable/],
  ['a repeated id', [column('root', 'a'), text('a'), text('a')], /"a" is used twice/],
  ['a bad lane tone', [{id: 'root', component: 'Board', lanes: [{key: 'a', label: 'A', tone: 'purple'}], items: []}], /tone/],
  ['a bad chart kind', [{id: 'root', component: 'Chart', kind: 'pie3d', title: 'T', data: [], x: 'x', series: [{key: 'y'}]}], /kind/],
] as Array<[string, Component[], RegExp]>) {
  test(`rejects ${name}`, () => assert.throws(() => build(components), message));
}

test('rejects an id that could escape the data folder', () => {
  assert.throws(() => buildSurface({id: '../x', title: 'T', components: [text('root')], data: {}}), /Invalid surface_id/);
});

test('an update replaces components by id, drops unused ones and patches data', () => {
  const before = build([column('root', 'a', 'b'), text('a'), text('b')], {rows: [{n: 1}], old: true});
  const after = updateSurface(before, {
    components: [column('root', 'a', 'c'), text('c')],
    patches: [
      {path: '/rows/0/n', value: 5},
      {path: '/old', value: null},
    ],
  });
  assert.deepEqual(after.components.map(({id}) => id).sort(), ['a', 'c', 'root']);
  assert.deepEqual(after.data, {rows: [{n: 5}]});
  assert.equal(after.revision, 2);
  assert.deepEqual(before.data, {rows: [{n: 1}], old: true});
});

test('an update rejects a new component that nothing refers to', () => {
  assert.throws(() => updateSurface(build([text('root')]), {components: [text('stray')]}), /not reachable/);
});

test('reports absolute bindings that match nothing, but not relative ones', () => {
  const surface = build(
    [
      column('root', 'list', 'bad'),
      {id: 'list', component: 'List', children: {componentId: 'item', path: '/items'}},
      text('item', {'@path': 'name'}),
      text('bad', {'@path': '/typo'}),
    ],
    {items: [{name: 'x'}]},
  );
  assert.deepEqual(missingBindings(surface), ['bad: /typo']);
});

test('the component summary covers the basic catalog and ours', () => {
  const summary = componentSummary();
  assert.match(summary, /^Chart\(kind: line\|area\|bar\|stackedBar\|horizontalBar\|donut, title: DynamicString, data: DynamicValue/m);
  assert.match(summary, /^Table\(.*rows: DynamicValue.*selected\?: DynamicStringList/m);
  assert.match(summary, /^Board\(lanes: \{key: string, label: string, tone\?: neutral\|active\|good\|warning\|critical, folded\?: boolean\}\[\], items: DynamicValue\)/m);
  assert.match(summary, /^Button\(.*action: Action/m);
  assert.throws(() => componentSchemas(['Pie']), /Unknown component\(s\): Pie\. Available: .*Chart/);
});
