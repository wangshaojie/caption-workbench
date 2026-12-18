const { existsSync, readFileSync, mkdirSync, mkdtempSync, rmdirSync } = require('node:fs');
const { mkdir, mkdtemp, realpath, rmdir } = require('node:fs/promises');
const { dirname, isAbsolute, join, relative, resolve, sep } = require('node:path');
const { saveSettingsFile } = require('./settings-file.cjs');
const { modelStore } = require('./asr-models.cjs');

function storagePaths({packaged,exe,portableDir,userData,hfHome}) {
  if(!packaged) return {
    mode:'development',defaultRoot:resolve(hfHome,'models'),
    config:join(userData,'dev-model-storage.json')
  };
  // electron-builder portable runs from a temporary directory. ZIP builds
  // instead carry a marker beside the actual executable.
  const portable=portableDir && isAbsolute(portableDir) ? portableDir :
    existsSync(join(dirname(exe),'portable.flag')) ? dirname(exe) : null;
  if(portable) return {
    mode:'portable',defaultRoot:join(portable,'models'),
    config:join(portable,'caption-model-storage.json')
  };
  return {mode:'installed',defaultRoot:join(dirname(exe),'models'),config:join(userData,'model-storage.json')};
}

function within(dir,path) {
  const rel=relative(dir,path);
  return !isAbsolute(rel) && rel!=='..' && !rel.startsWith('..'+sep);
}

function modelStorage(options) {
  const {mode,defaultRoot,config}=storagePaths(options);
  const portable=mode==='portable' && dirname(config);
  const userModels=join(options.userData,'models');
  const createStore=path=>{
    const previous=[];
    if(mode==='installed' && (path===defaultRoot || path===userModels)) {
      if(path===defaultRoot) previous.push(userModels);
      else if(fallback) previous.push(defaultRoot);
      previous.push(join(options.hfHome,'models'));
    }
    return modelStore(path,options.hub,options.fetchFile,options.bundledTiny,previous);
  };
  let root=defaultRoot, warning='';
  try {
    const {directory}=JSON.parse(readFileSync(config,'utf8'));
    if(directory!==undefined) {
      if(typeof directory!=='string' || !directory || directory.includes('\0')) throw Error();
      if(isAbsolute(directory)) root=resolve(directory);
      else if(portable && within(portable,resolve(portable,directory))) root=resolve(portable,directory);
      else throw Error();
    }
  } catch (err) {
    if(err.code!=='ENOENT') warning='无法读取模型目录设置，暂用默认目录。请重新选择目录或恢复默认。';
  }
  // Windows ACLs can deny writes even when the directory exists. Probe once
  // on startup, without changing a saved custom location or requiring elevation.
  let fallback=false;
  if(mode==='installed' && root===defaultRoot) {
    try {
      mkdirSync(root,{recursive:true});
      rmdirSync(mkdtempSync(join(root,'.caption-write-')));
    } catch {
      fallback=true;
      root=userModels;
      warning+='安装目录不可写，暂用用户数据目录。可更改目录或在权限恢复后重试。';
    }
  }
  let store=createStore(root);
  function locations() {
    return {mode,root,defaultRoot,warning,fallback,custom:!fallback && !!relative(defaultRoot,root),
      directories:{'faster-whisper':store.directory('faster-whisper'),'whisper.cpp':store.directory('whisper.cpp'),
        translation:store.directory('translation')}};
  }
  async function change(path,migrate,signal,progress) {
    const next=path===null || !relative(defaultRoot,path) ? defaultRoot : path;
    if(!isAbsolute(next)) throw Error('请选择有效的模型目录');
    signal.throwIfAborted();
    // Probe the selected directory even when no model needs copying.
    await mkdir(next,{recursive:true});
    const probe=await mkdtemp(join(await realpath(next),'.caption-write-'));
    await rmdir(probe);
    const target=createStore(next);
    const copied=migrate ? await target.migrateFrom(store,signal,progress) : 0;
    signal.throwIfAborted();
    let directory;
    if(next!==defaultRoot) directory=portable && within(portable,next) ? relative(portable,next)||'.' : next;
    await mkdir(dirname(config),{recursive:true});
    // Commit only after all requested copies have been verified. Omitting
    // directory keeps the default dynamic after a portable folder is moved.
    await saveSettingsFile(config,JSON.stringify({directory}));
    store=target;
    root=next;
    fallback=false;
    warning='';
    return copied;
  }
  return {get store(){return store},locations,change};
}

module.exports={modelStorage,storagePaths};
