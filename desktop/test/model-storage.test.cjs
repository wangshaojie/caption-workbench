const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { join, dirname } = require('node:path');
const { createHash } = require('node:crypto');
const { modelStorage, storagePaths } = require('../model-storage.cjs');
const catalog = require('../asr-catalog.json');
const cpp = require('../whisper-cpp-catalog.json');

async function setup(t) {
  const root=await fs.mkdtemp(join(tmpdir(),'caption-storage-'));
  t.after(()=>fs.rm(root,{force:true,recursive:true}));
  const userData=join(root,'profile'), hfHome=join(root,'hf'), hub=join(hfHome,'hub');
  return {root,userData,hfHome,hub,exe:join(root,'app','caption.exe'),packaged:false,
    bundledTiny:join(root,'resources','tiny'),fetchFile:()=>assert.fail('unexpected network access')};
}
async function put(path,bytes) {
  await fs.mkdir(dirname(path),{recursive:true});
  await fs.writeFile(path,bytes);
}
function fixture(t,files) {
  const contents={};
  for(const [name,original] of Object.entries(files)) {
    const bytes=Buffer.from(name.repeat(100));
    files[name]=[bytes.length,createHash('sha256').update(bytes).digest('hex')];
    contents[name]=bytes;
    t.after(()=>{files[name]=original});
  }
  return async folder=>{
    for(const [name,bytes] of Object.entries(contents)) await put(join(folder,name),bytes);
  };
}
function ggml(t) {
  const id='ggml-tiny.bin', original=cpp.files[id], bytes=Buffer.alloc(150000,97);
  cpp.files[id]=[bytes.length,createHash('sha256').update(bytes).digest('hex')];
  t.after(()=>{cpp.files[id]=original});
  return folder=>put(join(folder,'whisper.cpp',id),bytes);
}
const signal=()=>new AbortController().signal;
const ignore=()=>{};

test('development, installed, single-file portable and ZIP releases choose independent defaults',async t=>{
  const cfg=await setup(t);
  const portableDir=join(cfg.root,'移动版');
  assert.equal(storagePaths({...cfg,portableDir}).defaultRoot,join(cfg.hfHome,'models'));
  const installed={...cfg,packaged:true};
  assert.equal(storagePaths(installed).defaultRoot,join(dirname(cfg.exe),'models'));
  assert.equal(storagePaths(installed).mode,'installed');
  assert.equal(storagePaths(installed).config,join(cfg.userData,'model-storage.json'));
  assert.equal(storagePaths({...installed,portableDir}).defaultRoot,join(portableDir,'models'));
  const zip=require('../portable-zip.cjs');
  assert.deepEqual(zip.win.target,['zip']);
  assert.equal(require('../package.json').build.extraFiles,undefined);
  const marker=zip.extraFiles[0];
  await put(join(dirname(cfg.exe),marker.to),await fs.readFile(join(__dirname,'..',marker.from)));
  assert.equal(storagePaths(installed).defaultRoot,join(dirname(cfg.exe),'models'));
  assert.equal(storagePaths({...installed,portableDir}).defaultRoot,join(portableDir,'models'));
});

test('installed storage follows the current executable and preserves explicit choices',async t=>{
  const cfg={...await setup(t),packaged:true};
  const current=modelStorage(cfg);
  assert.equal(current.locations().root,join(dirname(cfg.exe),'models'));
  assert.equal(current.locations().fallback,false);
  const custom=join(cfg.root,'我的模型');
  await current.change(custom,false,signal(),ignore);
  cfg.exe=join(cfg.root,'另一个目录','app.exe');
  const reopened=modelStorage(cfg);
  assert.equal(reopened.locations().root,custom);
  await reopened.change(null,false,signal(),ignore);
  assert.equal(modelStorage(cfg).locations().root,join(dirname(cfg.exe),'models'));
});

test('an unwritable install location falls back without replacing the default',async t=>{
  const cfg={...await setup(t),packaged:true};
  const target=join(dirname(cfg.exe),'models');
  await put(target,'not a directory');
  const app=modelStorage(cfg);
  assert.equal(app.locations().fallback,true);
  assert.match(app.locations().warning,/不可写/);
  assert.equal(app.locations().root,join(cfg.userData,'models'));
  assert.equal(app.locations().defaultRoot,target);
  await fs.unlink(target);
  await app.change(null,false,signal(),ignore);
  assert.equal(app.locations().fallback,false);
  assert.equal(app.locations().root,target);
  assert.equal(app.locations().warning,'');
});

test('installed app reuses old user models and can copy them into the installation without re-downloading',async t=>{
  const cfg={...await setup(t),packaged:true};
  const old=join(cfg.userData,'models');
  await fixture(t,catalog.tiny.files)(join(old,'faster-whisper','tiny'));
  await ggml(t)(old);
  const packs=require('../../caption_workbench/translation-models.json');
  const original=packs.zh_en, bytes=Buffer.from('test pack');
  packs.zh_en={...original,size:bytes.length,sha256:createHash('sha256').update(bytes).digest('hex')};
  t.after(()=>{packs.zh_en=original});
  await put(join(old,'translation',original.entry),bytes);
  const app=modelStorage(cfg);
  assert.equal((await app.store.list()).tiny.source,'cache');
  assert.equal((await app.store.list('whisper.cpp')).tiny.source,'cache');
  assert.equal((await app.store.list('whisper.cpp')).tiny.path,join(old,'whisper.cpp','ggml-tiny.bin'));
  assert.equal(await app.store.find('zh_en','translation'),join(old,'translation',original.entry));
  assert.equal(await app.change(null,true,signal(),ignore),3);
  const next=modelStorage(cfg);
  assert.equal((await next.store.list()).tiny.source,'download');
  assert.equal((await next.store.list('whisper.cpp')).tiny.source,'download');
  assert.equal(await next.store.find('zh_en','translation'),join(dirname(cfg.exe),'models','translation',original.entry));
  assert.deepEqual(await fs.readFile(join(old,'translation',original.entry)),bytes);
});

test('portable preferences follow the executable even after relocating a custom subdirectory',async t=>{
  const cfg={...await setup(t),packaged:true};
  cfg.portableDir=join(cfg.root,'portable');
  const storage=modelStorage(cfg);
  await storage.change(join(cfg.portableDir,'data','模型'),false,signal(),ignore);
  const next=join(cfg.root,'relocated');
  await fs.rename(cfg.portableDir,next);
  cfg.portableDir=next;
  const moved=modelStorage(cfg);
  assert.equal(moved.locations().root,join(next,'data','模型'));
  await moved.change(null,false,signal(),ignore);
  assert.equal(modelStorage(cfg).locations().root,join(next,'models'));
  assert.equal(modelStorage(cfg).locations().custom,false);
});

test('migration copies both engines and legacy files, skips bundled Tiny and unrelated files, and survives restart',async t=>{
  const cfg=await setup(t);
  const storage=modelStorage(cfg), source=storage.locations().root, dest=join(cfg.root,'迁移 目录');
  const tiny=fixture(t,catalog.tiny.files), small=fixture(t,catalog.small.files);
  await tiny(cfg.bundledTiny);
  const legacy=join(source,'faster-whisper-small-'+catalog.small.revision.slice(0,8));
  await small(legacy);
  await put(join(legacy,'unrelated'),'user data');
  await ggml(t)(source);
  const progress=[];
  assert.equal(await storage.change(dest,true,signal(),(n,total)=>progress.push([n,total])),2);
  const [n,total]=progress.at(-1);
  assert.ok(total>0 && n===total);
  assert.ok(progress.every(([n],i)=>!i||n>=progress[i-1][0]));
  const reopened=modelStorage(cfg);
  assert.equal(reopened.locations().root,dest);
  assert.equal(await reopened.store.find('tiny'),cfg.bundledTiny);
  assert.equal(await reopened.store.find('small'),join(dest,'faster-whisper','small'));
  assert.equal(await reopened.store.find('tiny','whisper.cpp'),join(dest,'whisper.cpp','ggml-tiny.bin'));
  assert.deepEqual(await fs.readdir(join(dest,'faster-whisper')),['small']);
  await assert.rejects(fs.stat(join(dest,'faster-whisper','small','unrelated')),{code:'ENOENT'});
  assert.equal(await fs.readFile(join(legacy,'unrelated'),'utf8'),'user data');
  assert.equal(await reopened.change(null,true,signal(),ignore),0);
  assert.equal(modelStorage(cfg).locations().root,source);
  assert.equal(await reopened.store.find('small'),legacy);
});

test('installed app imports old models and Hub snapshots only on request',async t=>{
  const cfg={...await setup(t),packaged:true};
  const storage=modelStorage(cfg), dest=join(cfg.root,'new');
  await ggml(t)(join(cfg.hfHome,'models'));
  await fixture(t,catalog.small.files)(join(cfg.hub,'models--Systran--faster-whisper-small','snapshots',catalog.small.revision));
  assert.equal((await storage.store.list('whisper.cpp')).tiny.source,'cache');
  assert.equal((await storage.store.list()).small.source,'cache');
  await storage.change(dest,false,signal(),ignore);
  assert.deepEqual(await fs.readdir(dest),[]);
  assert.equal(await storage.store.find('tiny','whisper.cpp'),null);
  await storage.change(null,false,signal(),ignore);
  assert.equal(await storage.change(dest,true,signal(),ignore),2);
  assert.equal((await storage.store.list()).small.source,'download');
  assert.equal((await storage.store.list('whisper.cpp')).tiny.source,'download');
});

test('migration never overwrites incomplete or same-size conflicting destination files',async t=>{
  const cfg=await setup(t), storage=modelStorage(cfg);
  const dest=join(cfg.root,'other'), file=join(dest,'whisper.cpp','ggml-tiny.bin');
  await ggml(t)(storage.locations().root);
  for(const bytes of [Buffer.from('mine'),Buffer.alloc(150000,98)]) {
    await put(file,bytes);
    await assert.rejects(storage.change(dest,true,signal(),ignore),/目标目录/);
    assert.deepEqual(await fs.readFile(file),bytes);
    assert.equal(storage.locations().custom,false);
    assert.equal(modelStorage(cfg).locations().custom,false);
  }
});

test('cancellation, source corruption, full disk and preference write failure keep the old root',async t=>{
  const cfg=await setup(t), storage=modelStorage(cfg);
  const old=join(cfg.root,'old'), dest=join(cfg.root,'new');
  await storage.change(old,false,signal(),ignore);
  await ggml(t)(old);
  const controller=new AbortController();
  await assert.rejects(storage.change(dest,true,controller.signal,n=>{if(n) controller.abort()}),{name:'AbortError'});
  assert.deepEqual(await fs.readdir(join(dest,'whisper.cpp')),[]);
  const space=t.mock.method(fs,'statfs',async()=>({bavail:0,bsize:4096}));
  await assert.rejects(storage.change(dest,true,signal(),ignore),/空间不足/);
  space.mock.restore();
  await put(join(old,'whisper.cpp','ggml-tiny.bin'),Buffer.alloc(150000,100));
  await assert.rejects(storage.change(dest,true,signal(),ignore),/校验失败/);
  assert.deepEqual(await fs.readdir(join(dest,'whisper.cpp')),[]);
  t.mock.method(fs,'rename',async()=>{throw Object.assign(Error('busy'),{code:'EBUSY'})});
  await assert.rejects(storage.change(dest,false,signal(),ignore),{code:'EBUSY'});
  assert.equal(storage.locations().root,old);
  assert.equal(modelStorage(cfg).locations().root,old);
});

test('invalid portable config cannot escape its folder with a relative path and can be reset',async t=>{
  const cfg={...await setup(t),packaged:true};
  cfg.portableDir=join(cfg.root,'portable');
  await put(storagePaths(cfg).config,JSON.stringify({directory:'../outside'}));
  const storage=modelStorage(cfg);
  assert.ok(storage.locations().warning);
  assert.equal(storage.locations().root,storagePaths(cfg).defaultRoot);
  await storage.change(null,false,signal(),ignore);
  assert.equal(modelStorage(cfg).locations().warning,'');
});

test('manual translation packs move with the model root, isolated from ASR',async t=>{
  const cfg=await setup(t);
  const packs=require('../../caption_workbench/translation-models.json');
  const original=packs.en_zh;
  const data=Buffer.from('translation model');
  packs.en_zh={...original,size:data.length,sha256:createHash('sha256').update(data).digest('hex')};
  t.after(()=>{packs.en_zh=original});
  const storage=modelStorage(cfg);
  const dir=storage.locations().directories.translation;
  await put(join(dir,original.entry),data);
  assert.equal((await storage.store.list('translation')).en_zh.ready,true);
  assert.ok(!Object.hasOwn(await storage.store.list(),'en_zh'));
  const dest=join(cfg.root,'new');
  assert.equal(await storage.change(dest,true,signal(),ignore),1);
  assert.deepEqual(await fs.readFile(join(dest,'translation',original.entry)),data);
  assert.deepEqual(await fs.readFile(join(dir,original.entry)),data);
});
