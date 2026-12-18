const test=require('node:test');
const assert=require('node:assert/strict');
const {join,resolve}=require('node:path');
const {readFileSync}=require('node:fs');
const {mkdir,mkdtemp,readdir,rm,writeFile}=require('node:fs/promises');
const {tmpdir}=require('node:os');
const {componentPaths,configureWindowsRuntime,checkVersion}=require('../runtime-paths.cjs');
const {checkConfig}=require('../windows-runtime.cjs');
const {build,version}=require('../package.json');

test('both Windows builds ship the application icon used by the installer and uninstaller',()=>{
  const icon=build.win.icon;
  assert.equal(build.nsis.installerIcon,icon);
  assert.equal(build.nsis.uninstallerIcon,icon);
  for(const config of [build,require('../portable-zip.cjs')]) {
    assert.equal(config.win.icon,icon);
    assert.ok(config.win.extraResources.some(resource=>resource.from===icon && resource.to==='CaptionWorkbench.ico'));
  }
  const ico=readFileSync(resolve(__dirname,'..',icon));
  assert.equal(ico.readUInt16LE(2),1);
  const sizes=new Set();
  for(let i=0;i<ico.readUInt16LE(4);i++) {
    const entry=6+16*i;
    assert.equal(ico[entry],ico[entry+1]);
    assert.ok(ico.readUInt32LE(entry+12)+ico.readUInt32LE(entry+8)<=ico.length);
    sizes.add(ico[entry]||256);
  }
  for(const size of [16,32,48,64,128,256]) assert.ok(sizes.has(size));
});

test('installed components prefer the executable directory and remember the old profile location',async t=>{
  const root=await mkdtemp(join(tmpdir(),'caption-runtime-'));
  t.after(()=>rm(root,{recursive:true,force:true}));
  const exe=join(root,'字幕工作台','caption.exe'),userData=join(root,'profile');
  const home=join(root,'字幕工作台','components'),previous=join(userData,'components');
  const config={mode:'installed',exe,userData,developmentHome:join(root,'other')};
  assert.deepEqual(componentPaths(config),{home,previous});
  assert.deepEqual(await readdir(home),[]);
  await mkdir(join(root,'blocked'));
  await writeFile(join(root,'blocked','components'),'not a directory');
  const fallback=componentPaths({...config,exe:join(root,'blocked','caption.exe')});
  assert.equal(fallback.home,previous);
  assert.match(fallback.warning,/不可写/);
  assert.equal(fallback.previous,undefined);
});

test('portable and development components keep their own locations without importing user data',()=>{
  const root=resolve('project'),exe=join(root,'app','caption.exe'),portableDir=join(root,'portable');
  assert.deepEqual(componentPaths({mode:'portable',exe}),{home:join(root,'app','components')});
  assert.deepEqual(componentPaths({mode:'portable',exe,portableDir}),{home:join(portableDir,'components')});
  assert.deepEqual(componentPaths({mode:'development',root}),{home:join(root,'.cache','components')});
  const developmentHome=join(root,'custom');
  assert.deepEqual(componentPaths({mode:'development',root,developmentHome}),{home:developmentHome});
});

test('packaged Windows engine and media tools ignore development paths',()=>{
  const env={CAPTION_PYTHON:'stale',CAPTION_FFMPEG:'stale',CAPTION_WHISPER_CLI:'stale',PYTHONPATH:'old',PYTHONHOME:'old'};
  const resources=resolve('测试 目录','resources');
  configureWindowsRuntime(resources,env,()=>true);
  assert.deepEqual(env,{
    CAPTION_PYTHON:join(resources,'runtime','python','python.exe'),
    CAPTION_MANAGED_RUNTIME:'1',
    CAPTION_WHISPER_CLI:join(resources,'whisper.cpp','win32-x64','whisper-cli.exe'),
  });
  assert.throws(()=>configureWindowsRuntime(resources,{},f=>!f.endsWith('components.json')),/components[.]json/);
  assert.equal(build.beforePack,undefined);
  assert.ok(build.extraResources.every(item=>!item.to.includes('tiny')));
});

test('the base runtime excludes optional engines and duplicated front-end libraries',()=>{
  const deps=readFileSync(join(__dirname,'../windows-requirements.txt'),'utf8').trim().split(/\r?\n/);
  assert.deepEqual(deps.map(row=>row.split('==')[0]),['OpenCC','numpy','py3langid']);
  assert.deepEqual(Object.keys(require('../package.json').dependencies||{}),[]);
  const resources=[...build.extraResources,...build.win.extraResources];
  assert.equal(resources.some(item=>/ffmpeg|ffprobe|resources\/models/i.test(item.from)),false);
  const groups=require('../../caption_workbench/components.json');
  assert.deepEqual(Object.keys(groups).sort(),['asr','inference','media']);
  const files=new Set();
  for (const group of Object.values(groups)) {
    assert.ok(group.length);
    for(const row of group) {
      assert.match(row.file,/^[a-zA-Z0-9_.+-]+\.whl$/);
      assert.match(row.path,/^[a-f0-9]{2}\/[a-f0-9]{2}\/[a-f0-9]{60}$/);
      assert.match(row.sha256,/^[a-f0-9]{64}$/);
      assert.ok(Number.isSafeInteger(row.size)&&row.size>0);
      assert.ok(!files.has(row.file));
      files.add(row.file);
    }
  }
});

test('both Windows releases require the eight x64 DLLs beside both executables',async()=>{
  const vc=require('../vc-redist.json');
  const names=['msvcp140.dll','msvcp140_1.dll','msvcp140_2.dll','msvcp140_atomic_wait.dll',
    'msvcp140_codecvt_ids.dll','vcruntime140.dll','vcruntime140_1.dll','vcomp140.dll'];
  assert.deepEqual(Object.keys(vc.files).sort(),names.sort());
  assert.equal(new URL(vc.url).origin,'https://download.visualstudio.microsoft.com');
  assert.match(vc.sha256,/^[0-9a-f]{64}$/);
  assert.ok(vc.url.includes('/'+vc.sha256+'/'));
  const resources=resolve('app','resources');
  for(const name of names) {
    assert.match(vc.files[name],/^[0-9a-f]{64}$/);
    for(const folder of ['runtime/python','whisper.cpp/win32-x64']) {
      const path=join(resources,folder,name);
      assert.throws(()=>configureWindowsRuntime(resources,{},file=>file!==path),err=>err.message.includes(path));
    }
  }
  const {scripts}=require('../package.json');
  for(const key of ['release:installer','release:zip']) {
    assert.match(scripts[key],/npm run prepare:vc && npm run release:check && electron-builder/);
  }
  for(const config of [build,require('../portable-zip.cjs')]) {
    assert.equal(config.afterPack,'./windows-runtime.cjs');
    assert.ok(config.files.includes('vc-redist.json'));
  }
});

test('packaged startup rejects an outdated engine before accepting jobs',async()=>{
  await assert.rejects(checkVersion(async()=>({stdout:'0.2.0'}),version),/不匹配/);
  await checkVersion(async args=>{
    assert.deepEqual(args,['-m','caption_workbench','--version']);
    return {stdout:version+'\r\n'};
  },version);
});

test('both Windows configurations validate without downloading or packaging',async()=>{
  await checkConfig();
  const zip=require('../portable-zip.cjs');
  assert.deepEqual(zip.win.target,['zip']);
  assert.equal(zip.extraFiles[0].to,'portable.flag');
  assert.deepEqual(build.win.target,['nsis']);
  assert.equal(build.extraFiles,undefined);
  assert.equal(require('../package-lock.json').packages[''].version,version);
  for(const name of ['../caption_workbench/__init__.py','../pyproject.toml']) {
    const source=readFileSync(resolve(__dirname,'..',name),'utf8');
    assert.equal(source.match(/^(?:__version__|version)\s*=\s*"([^"]+)"/m)?.[1],version);
  }
  for(const name of build.files.filter(file=>file.endsWith('.cjs'))) {
    const code=readFileSync(resolve(__dirname,'..',name),'utf8');
    for(const match of code.matchAll(/require\(['"]\.\/([^'"]+)['"]\)/g)) {
      assert.ok(build.files.includes(match[1]),name+' requires '+match[1]);
    }
  }
});
