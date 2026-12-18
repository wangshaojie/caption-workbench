const { test } = require('node:test');
const assert = require('node:assert/strict');
const { cueId, cueIds, appendCueIds } = require('../cue-args.cjs');

test('one chosen line and a whole batch reach the command line the same way', () => {
  assert.deepEqual(appendCueIds([], { id: 'abc' }), ['--id=abc']);
  assert.deepEqual(appendCueIds([], { ids: ['a', 'b', 'c'] }), ['--id=a', '--id=b', '--id=c']);
  assert.deepEqual(appendCueIds([], { id: 'a', ids: ['b'] }), ['--id=a', '--id=b']);
  assert.deepEqual(appendCueIds([], {}), []);
  assert.deepEqual(appendCueIds([], { ids: [] }), []);
});

test('an invalid cue id never reaches the command line', () => {
  for (const bad of ['', 'a b', 'a;rm -rf', 'x'.repeat(81), 42, null, undefined]) {
    assert.throws(() => cueId(bad), /字幕 ID 不合法/, `expected ${bad} to be rejected`);
  }
  assert.throws(() => cueIds({ ids: ['ok', 'not ok'] }), /字幕 ID 不合法/);
});
