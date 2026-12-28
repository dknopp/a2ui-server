import assert from 'node:assert/strict';
import {test} from 'node:test';
import {isLocked} from '../web/src/lock.ts';

test('a surface is locked while sending and once answered, but not after a failure or to answer again', () => {
  const open = {id: 'a', waiting: true, pending: 0, answered: false};
  const answered = {...open, answered: true};
  assert.equal(isLocked({status: open}), false);
  assert.equal(isLocked({status: open, sent: 'sending'}), true);
  assert.equal(isLocked({status: open, sent: 'delivered'}), true);
  assert.equal(isLocked({status: answered}), true);
  assert.equal(isLocked({status: open, sent: 'failed'}), false);
  assert.equal(isLocked({status: answered, sent: 'again'}), false);
});
