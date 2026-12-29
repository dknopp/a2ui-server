import assert from 'node:assert/strict';
import {test} from 'node:test';
import {DataModel} from '@a2ui/web_core';
import {replaceOnChange} from '../web/src/dataModel.ts';

const start = () => replaceOnChange(new DataModel({label: 'two', days: [{day: 'Mon', n: 1}, {day: 'Tue', n: 2}]}));

test('a change inside a list leaves the values handed out earlier alone, so the page sees a difference', () => {
  const changes: Array<[string, unknown]> = [
    ['/days/2', {day: 'Wed', n: 3}],
    ['/days/0/n', 9],
    ['/days/1', undefined],
  ];
  for (const [path, value] of changes) {
    const model = start();
    const days = model.getSignal('/days') as {value: unknown};
    const before = days.value;
    model.set(path, value);
    assert.deepEqual(before, [{day: 'Mon', n: 1}, {day: 'Tue', n: 2}], path);
    assert.notDeepEqual(days.value, before, path);
    assert.deepEqual(model.get('/days'), days.value, path);
  }
});

test('the rest of the data, including what the user typed, stays', () => {
  const model = start();
  model.set('/name', 'typed');
  model.set('/days/0/n', 5);
  assert.deepEqual(model.get('/'), {label: 'two', name: 'typed', days: [{day: 'Mon', n: 5}, {day: 'Tue', n: 2}]});
});

test('a change that cannot be made leaves the data as it was', () => {
  const model = start();
  assert.throws(() => model.set('/label/deeper', 1));
  assert.deepEqual(model.get('/label'), 'two');
});
