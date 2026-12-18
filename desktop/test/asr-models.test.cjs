const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const { join } = require('node:path');
const { tmpdir } = require('node:os');
const { modelStore, modelPage } = require('../asr-models.cjs');
const { tiny } = require('../asr-catalog.json');
const cpp = require('../whisper-cpp-catalog.json');

async function setup(t,fetch) {
  const root = await fs.mkdtemp(join(tmpdir(),'caption-models-'));
  t.after(()=>fs.rm(root,{recursive:true,force:true}));
  const hub=join(root,'hub'), base=join(root,'models');
  return {hub,base,store:modelStore(base,hub,fetch)};
}

async function mockFiles(folder, files) {
  await fs.mkdir(folder,{recursive:true});
  for (const [name,[length]] of Object.entries(files)) {
    const file=await fs.open(join(folder,name),'w');
    try { await file.truncate(length); } finally { await file.close(); }
  }
}

test('manual models are discovered only by their own engine and resolve to a directory or file',async t=>{
  const {base,store}=await setup(t,()=>assert.fail('unexpected fetch'));
  const faster=join(base,'faster-whisper','tiny');
  const ggml=join(base,'whisper.cpp','ggml-tiny.bin');
  const cppCatalog=await store.list('whisper.cpp');
  assert.deepEqual(Object.keys(cppCatalog),Object.keys(await store.list()));
  assert.equal(cppCatalog.tiny.entry,'ggml-tiny.bin');
  assert.equal(cppCatalog.tiny.path,ggml);
  assert.equal((await store.list()).tiny.path,faster);
  assert.deepEqual((await store.list())['large-v3'].files,Object.keys(require('../asr-catalog.json')['large-v3'].files));
  await mockFiles(faster,tiny.files);
  assert.equal(await store.find('tiny'),faster);
  assert.equal(await store.find('tiny','whisper.cpp'),null);
  await mockFiles(store.directory('whisper.cpp'),{'ggml-tiny.bin':cpp.files['ggml-tiny.bin']});
  assert.equal(await store.find('tiny','whisper.cpp'),ggml);
  await store.download('tiny',new AbortController().signal,()=>{},'whisper.cpp');
  await fs.truncate(ggml,10);
  assert.equal((await store.list('whisper.cpp')).tiny.source,'incomplete');
  assert.equal(await store.find('tiny'),faster);
  await assert.rejects(store.download('tiny',new AbortController().signal,()=>{},'whisper.cpp'),/移出/);
  assert.equal((await fs.stat(ggml)).size,10);
});

test('legacy faster-whisper downloads are reusable and cannot be used by whisper.cpp',async t=>{
  const {base,store}=await setup(t,()=>assert.fail('network'));
  const legacy=join(base,'faster-whisper-tiny-'+tiny.revision.slice(0,8));
  await mockFiles(legacy,tiny.files);
  assert.equal(await store.find('tiny'),legacy);
  assert.equal(await store.find('tiny','whisper.cpp'),null);
});

test('whisper.cpp uses a pinned GGML file and cleans staging on invalid data', async t=>{
  const {store}=await setup(t,async url=>{
    assert.equal(url,'https://huggingface.co/ggerganov/whisper.cpp/resolve/'+cpp.revision+'/ggml-small.bin');
    return new Response(Buffer.from('invalid'));
  });
  await assert.rejects(store.download('small',new AbortController().signal,()=>{},'whisper.cpp'),/校验失败/);
  assert.deepEqual(await fs.readdir(store.directory('whisper.cpp')),[]);
  assert.equal(await store.find('small','whisper.cpp'),null);
});

test('engine and filename are independently restricted to the model catalogs',async t=>{
  const {store}=await setup(t,()=>assert.fail('network'));
  for (const engine of ['../outside','constructor',null,'whisper.cpp/..']) {
    assert.throws(()=>store.directory(engine),/不支持/);
    assert.throws(()=>modelPage('tiny',engine),/不支持/);
    await assert.rejects(store.list(engine),/不支持/);
    await assert.rejects(store.download('tiny',new AbortController().signal,()=>{},engine),/不支持/);
  }
  await assert.rejects(store.find('../tiny','whisper.cpp'),/不支持/);
  assert.throws(()=>modelPage('https://example.com','faster-whisper'),/不支持/);
  assert.equal(modelPage('tiny','faster-whisper'),'https://huggingface.co/Systran/faster-whisper-tiny/tree/'+tiny.revision);
  assert.equal(modelPage('tiny','whisper.cpp'),'https://huggingface.co/ggerganov/whisper.cpp/blob/'+cpp.revision+'/ggml-tiny.bin');
});

test('an optional developer resource provides Tiny without touching the download directory',async t=>{
  const {base,hub}=await setup(t,()=>assert.fail('network request'));
  const bundle=join(base,'..','resources','models','faster-whisper-tiny');
  const store=modelStore(base,hub,()=>assert.fail('unexpected fetch'),bundle);
  await mockFiles(bundle,tiny.files);
  const catalog=await store.list();
  assert.equal(catalog.tiny.source,'builtin');
  assert.deepEqual(Object.keys(catalog).filter(id=>catalog[id].ready),['tiny']);
  assert.equal(await store.find('tiny'),bundle);
  await store.download('tiny',new AbortController().signal,()=>{});
  await assert.rejects(fs.stat(base),{code:'ENOENT'});
  await fs.truncate(join(bundle,'model.bin'),1);
  assert.equal((await store.list()).tiny.source,'missing');
});

test('automatic source selection tries ModelScope, HF Mirror and official URL but rejects corrupt bytes',async t=>{
  const urls=[];
  const {store}=await setup(t,async url=>{
    urls.push(url);
    return urls.length===1 ? new Response(null,{status:503}) : new Response(Buffer.alloc(tiny.files['config.json'][0]));
  });
  assert.equal((await store.list()).tiny.ready,false);
  await assert.rejects(store.download('tiny',new AbortController().signal,()=>{},'faster-whisper','auto'),/校验失败/);
  const path='/Systran/faster-whisper-tiny/resolve/'+tiny.revision+'/config.json';
  assert.deepEqual(urls,[
    'https://modelscope.cn/models/Systran/faster-whisper-tiny/resolve/master/config.json',
    'https://hf-mirror.com'+path,
    'https://huggingface.co'+path,
  ]);
  assert.equal(await store.find('tiny'),null);
  assert.deepEqual(await fs.readdir(store.directory('faster-whisper')),[]);
});

test('ModelScope is an explicit domestic source for faster-whisper only',async t=>{
  const urls=[];
  const {store}=await setup(t,async url=>{
    urls.push(url);
    return new Response(Buffer.alloc(10));
  });
  const signal=new AbortController().signal;
  await assert.rejects(store.download('tiny',signal,()=>{},'faster-whisper','modelscope'),/校验失败/);
  assert.deepEqual(urls,['https://modelscope.cn/models/Systran/faster-whisper-tiny/resolve/master/config.json']);
  await assert.rejects(store.download('tiny',signal,()=>{},'whisper.cpp','modelscope'),/不支持/);
  assert.equal(urls.length,1);
  urls.length=0;
  await assert.rejects(store.download('small',signal,()=>{},'whisper.cpp','auto'),/校验失败/);
  assert.equal(urls[0],'https://hf-mirror.com/ggerganov/whisper.cpp/resolve/'+cpp.revision+'/ggml-small.bin');
  urls.length=0;
  await assert.rejects(store.download('zh_en',signal,()=>{},'translation','modelscope'),/校验失败/);
  assert.deepEqual(urls,['https://argos-net.com/v1/translate-zh_en-1_9.argosmodel']);
});

test('manual mirror choice, cancellation and invalid sources never trigger fallback',async t=>{
  const requests=[];
  const {store}=await setup(t,async url=>{
    requests.push(new URL(url).host);
    return new Response(Buffer.alloc(10));
  });
  const stop=new AbortController();
  await assert.rejects(store.download('tiny',stop.signal,()=>{},'whisper.cpp','mirror'),/校验失败/);
  await assert.rejects(store.download('tiny',stop.signal,()=>{},'whisper.cpp','unlisted'),/不支持/);
  await assert.rejects(store.download('tiny',stop.signal,()=>stop.abort(),'whisper.cpp','auto'),{name:'AbortError'});
  assert.deepEqual(requests,['hf-mirror.com','hf-mirror.com']);
});

test('only built-in model names can be requested',async t=>{
  const {store}=await setup(t,()=>assert.fail('network request'));
  for(const name of ['../other','constructor','https://example.org/model',null]) {
    await assert.rejects(store.download(name,new AbortController().signal,()=>{}),/不支持/);
  }
});

test('complete cached snapshots work offline and incomplete models are not offered',async t=>{
  const {store,hub}=await setup(t,()=>assert.fail('network request'));
  const snapshot=join(hub,'models--Systran--faster-whisper-tiny','snapshots',tiny.revision);
  await mockFiles(snapshot,tiny.files);
  assert.equal(await store.find('tiny'),snapshot);
  assert.equal((await store.list()).tiny.path,snapshot);
  assert.equal((await store.list()).tiny.source,'cache');
  await store.download('tiny',new AbortController().signal,()=>{});
  await fs.truncate(join(snapshot,'model.bin'),12);
  assert.equal((await store.list()).tiny.ready,false);
});

test('corrupt content of the expected length fails hash validation and is not installed',async t=>{
  const {store,base}=await setup(t,async url=>{
    assert.equal(url,'https://huggingface.co/Systran/faster-whisper-tiny/resolve/'+tiny.revision+'/config.json');
    return new Response(Buffer.alloc(tiny.files['config.json'][0]));
  });
  await assert.rejects(store.download('tiny',new AbortController().signal,()=>{}),/校验失败/);
  assert.equal(await store.find('tiny'),null);
  const entries=await fs.readdir(base,{recursive:true});
  assert.equal(entries.length,1);
});

test('cancellation cleans up incomplete downloads',async t=>{
  const controller=new AbortController();
  const {store,base}=await setup(t,async()=>new Response(Buffer.alloc(100)));
  await assert.rejects(store.download('tiny',controller.signal,()=>controller.abort()),{name:'AbortError'});
  assert.equal(await store.find('tiny'),null);
  assert.equal((await fs.readdir(base,{recursive:true})).length,1);
});

test('translation downloads are restricted to known, checksum-pinned Argos packages',async t=>{
  const urls=[];
  const {store}=await setup(t,async url=>{
    urls.push(url);
    return new Response(Buffer.from('bad'));
  });
  const packs=await store.list('translation');
  assert.deepEqual(Object.keys(packs),['en_zh','zh_en']);
  assert.equal(packs.zh_en.ready,false);
  const expected='https://argos-net.com/v1/translate-zh_en-1_9.argosmodel';
  assert.equal(modelPage('zh_en','translation'),expected);
  const download=name=>store.download(name,new AbortController().signal,()=>{},'translation');
  for(const id of ['tiny','../../outside','constructor',null]) await assert.rejects(download(id),/不支持/);
  await assert.rejects(download('zh_en'),/校验失败/);
  assert.deepEqual(urls,[expected]);
  assert.deepEqual(await fs.readdir(store.directory('translation')),[]);
});
