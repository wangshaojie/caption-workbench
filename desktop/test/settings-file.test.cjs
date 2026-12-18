const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const { join, dirname } = require('node:path');
const { tmpdir } = require('node:os');
const { saveSettingsFile } = require('../settings-file.cjs');

async function profile(t) {
  const dir = await fs.mkdtemp(join(tmpdir(),'caption-settings-'));
  t.after(()=>fs.rm(dir,{recursive:true,force:true}));
  return dir;
}

test('first save and replacement resolve redirected AppData before renaming',async t=>{
  const dir = await profile(t);
  const actual = await fs.realpath(dir);
  const logical = join(dir,'redirected');
  const resolve = fs.realpath;
  t.mock.method(fs,'realpath',async path=>path===logical ? actual : resolve(path));
  const rename = fs.rename;
  t.mock.method(fs,'rename',async (from,to)=>{
    if (dirname(from)!==actual || dirname(to)!==actual)
      throw Object.assign(Error('redirected'),{code:'EXDEV'});
    return rename(from,to);
  });
  for (const bytes of [Buffer.from([0,255,1]),Buffer.from([3,0,42,255])]) {
    await saveSettingsFile(join(logical,'language-service.bin'),bytes);
    assert.deepEqual(await fs.readFile(join(dir,'language-service.bin')),bytes);
    assert.deepEqual(await fs.readdir(dir),['language-service.bin']);
  }
});

test('failed replacement preserves previous settings and cleans only its own temp file',async t=>{
  const dir = await profile(t);
  const target = join(dir,'language-service.bin');
  await fs.writeFile(target,'saved');
  await fs.writeFile(target+'.tmp','previous attempt');
  t.mock.method(fs,'rename',async()=>{throw Object.assign(Error('busy'),{code:'EBUSY'})});
  await assert.rejects(saveSettingsFile(target,Buffer.from('new')),{code:'EBUSY'});
  assert.equal(await fs.readFile(target,'utf8'),'saved');
  assert.equal(await fs.readFile(target+'.tmp','utf8'),'previous attempt');
  assert.equal((await fs.readdir(dir)).length,2);
});

test('parallel saves from different windows cannot reuse one staging file',async t=>{
  const dir = await profile(t);
  const target = join(dir,'language-service.bin');
  const writes = [Buffer.alloc(4096,1),Buffer.alloc(6098,2)];
  await Promise.all(writes.map(data=>saveSettingsFile(target,data)));
  const stored = await fs.readFile(target);
  assert.ok(writes.some(data=>data.equals(stored)));
  assert.deepEqual(await fs.readdir(dir),['language-service.bin']);
});
