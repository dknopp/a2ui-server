/** The skill's examples are what Claude copies, so each has to render as it stands. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {test} from 'node:test';
import {buildSurface, missingBindings} from '../server/surfaces.ts';

const file = join(import.meta.dirname, '../../skills/show/references/patterns.md');
const examples = [...readFileSync(file, 'utf8').matchAll(/```json\n([\s\S]*?)```/g)].map(match => JSON.parse(match[1]!));

assert.ok(examples.length >= 4);
for (const {surface_id: id, title, components, data} of examples) {
  test(`the ${id} example is valid and fully bound`, () => {
    assert.deepEqual(missingBindings(buildSurface({id, title, components, data})), []);
  });
}
