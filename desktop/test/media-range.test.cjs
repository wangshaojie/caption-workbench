const test = require('node:test');
const assert = require('node:assert/strict');
const { byteRange } = require('../media-range.cjs');
test('whole response with no Range',()=>assert.equal(byteRange(null,80),null));
test('regular, open ended, suffix and clamp',()=>{
  assert.deepEqual(byteRange('bytes=1-25',80),[1,25]);
  assert.deepEqual(byteRange('bytes=10-',80),[10,79]);
  assert.deepEqual(byteRange('bytes=-9',80),[71,79]);
  assert.deepEqual(byteRange('bytes=60-99',80),[60,79]);
});
test('invalid and unsatisfiable ranges',()=>{
  for (const s of ['bytes=80-', 'bytes=-0', 'bytes=2-1', 'bytes=2-3,5-6', 'bytes=-','words=1-2','bytes=0-999999999999999999999']) assert.equal(byteRange(s,80),false,s);
  assert.equal(byteRange('bytes=0-',0),false);
});
