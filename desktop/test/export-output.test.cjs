const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {join,dirname,extname}=require('node:path');
const {tmpdir}=require('node:os');
const {exportPlan,renderExport}=require('../export-output.cjs');

async function sample(t) {
  const dir=await fs.mkdtemp(join(tmpdir(),'caption-export-test-'));
  t.after(()=>fs.rm(dir,{recursive:true,force:true}));
  const media=join(dir,'样片.mp4');
  const output=join(dir,'样片 (1)-带字幕.mp4');
  await fs.writeFile(media,'source');
  await fs.writeFile(output,'original');
  return {dir,media,output};
}

test('confirmed replacement stages each export format in the destination directory',async t=>{
  const {dir,media}=await sample(t);
  for(const ext of ['.mp4','.mkv','.ass','.srt','.vtt','.json']) {
    const video=['.mp4','.mkv'].includes(ext);
    const out=join(dir,'完成 (1)'+ext);
    await fs.writeFile(out,'previous');
    const plan=await exportPlan(out);
    const result=await renderExport(plan,video?media:null,async path=>{
      assert.equal(dirname(dirname(path)),await fs.realpath(dir));
      assert.equal(extname(path),ext);
      await fs.writeFile(path,'new',{flag:'wx'});
      assert.equal(await fs.readFile(out,'utf8'),'previous');
      return {code:0,data:video?{output:path}:path};
    });
    assert.equal(video?result.data.output:result.data,plan.target);
    assert.equal(await fs.readFile(out,'utf8'),'new');
  }
  assert.equal(await fs.readFile(media,'utf8'),'source');
  assert.ok(!(await fs.readdir(dir)).some(n=>n.startsWith('.caption-export-')));
});

test('failure, cancellation, empty output and a busy destination preserve the existing file',async t=>{
  const {dir,media,output}=await sample(t);
  const plan=await exportPlan(output);
  for(const code of [1,2]) {
    const result=await renderExport(plan,media,async path=>{
      await fs.writeFile(path,'unfinished');
      return {code,error:'cancelled'};
    });
    assert.equal(result.code,code);
  }
  await assert.rejects(renderExport(plan,media,async()=>{throw Error('failed')}),/failed/);
  await assert.rejects(renderExport(plan,media,async path=>{
    await fs.writeFile(path,'');
    return {code:0};
  }),/有效文件/);
  t.mock.method(fs,'rename',async()=>{throw Object.assign(Error('busy'),{code:'EBUSY'})});
  await assert.rejects(renderExport(plan,media,async path=>{
    await fs.writeFile(path,'new');
    return {code:0};
  }),/原文件已保留/);
  assert.equal(await fs.readFile(output,'utf8'),'original');
  assert.equal((await fs.readdir(dir)).length,2);
});

test('a previous confirmation cannot replace a file changed before or during rendering',async t=>{
  const {media,output}=await sample(t);
  const plan=await exportPlan(output);
  await assert.rejects(renderExport(plan,media,async path=>{
    await fs.writeFile(path,'render');
    await fs.writeFile(output,'another program');
    return {code:0};
  }),/已变动/);
  await assert.rejects(renderExport(plan,media,()=>assert.fail('must not render')),/已变动/);
  assert.equal(await fs.readFile(output,'utf8'),'another program');
});

test('source video, folders and new targets have no replacement permission',async t=>{
  const {dir,media}=await sample(t);
  await assert.rejects(exportPlan(dir),/文件夹/);
  await assert.rejects(renderExport(await exportPlan(media),media,()=>assert.fail('source')),/源视频/);
  const out=join(dir,'new.mp4');
  const plan=await exportPlan(out);
  assert.equal(plan.original,undefined);
  await fs.writeFile(out,'late creation');
  await assert.rejects(renderExport(plan,media,path=>fs.writeFile(path,'new',{flag:'wx'})),{code:'EEXIST'});
  assert.equal(await fs.readFile(out,'utf8'),'late creation');
});
