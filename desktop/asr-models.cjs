const { createHash } = require('node:crypto');
const { createReadStream, createWriteStream } = require('node:fs');
const fs = require('node:fs/promises');
const { stat, mkdir, realpath, rename, unlink, mkdtemp, rmdir, lstat } = fs;
const { dirname, join } = require('node:path');
const { Transform } = require('node:stream');
const { pipeline } = require('node:stream/promises');
const catalog = require('./asr-catalog.json');

const cpp = require('./whisper-cpp-catalog.json');
const translations = require(join(__dirname,'..','caption_workbench','translation-models.json'));
const FASTER = 'faster-whisper', CPP = 'whisper.cpp', TRANSLATION = 'translation';
const names = engine => Object.keys(engine===TRANSLATION?translations:catalog);

function definition(name, engine) {
  if(engine===TRANSLATION) {
    if(typeof name!=='string'||!Object.hasOwn(translations,name)) throw Error('不支持此离线翻译包');
    const {entry,size,sha256}=translations[name];
    return {entry,files:{[entry]:[size,sha256]},downloadUrl:'https://argos-net.com/v1/'+entry};
  }
  if (typeof name !== 'string' || !Object.hasOwn(catalog, name)) throw Error('不支持此识别模型');
  if (engine===FASTER) return {...catalog[name],repo:'Systran/faster-whisper-'+name,entry:name};
  const entry = 'ggml-'+name+'.bin';
  if (engine!==CPP || !Object.hasOwn(cpp.files,entry)) throw Error('不支持此识别引擎');
  return {revision:cpp.revision, files:{[entry]:cpp.files[entry]}, repo:'ggerganov/whisper.cpp',entry};
}
function sizeOf(files) {
  return Object.values(files).reduce((sum,[size])=>sum+size,0);
}
function modelUrl(host,repo,revision,file) {
  // ModelScope mirrors the faster-whisper repositories on its master branch.
  // Files are still verified against the size and digest pinned in asr-catalog.json.
  return host==='modelscope'
    ?'https://modelscope.cn/models/'+repo+'/resolve/master/'+file
    :'https://'+host+'/'+repo+'/resolve/'+revision+'/'+file;
}
function fileHash(size,digest) {
  // The Hub publishes SHA-256 for LFS objects and Git blob IDs for small files.
  return digest.length===64 ? createHash('sha256') : createHash('sha1').update('blob '+size+'\0');
}
function modelPage(name,engine) {
  const {repo,revision,entry,downloadUrl}=definition(name,engine);
  if(downloadUrl) return downloadUrl;
  const suffix=engine===CPP ? 'blob/'+revision+'/'+entry : 'tree/'+revision;
  return 'https://huggingface.co/'+repo+'/'+suffix;
}
async function complete(path, files) {
  try {
    for (const [file,[size]] of Object.entries(files)) {
      const entry = await stat(join(path,file));
      if (!entry.isFile() || entry.size !== size) return false;
    }
    return true;
  } catch { return false; }
}

async function exists(path) {
  try {await lstat(path);return true} catch(error) {
    if(error.code==='ENOENT') return false;
    throw error;
  }
}

function modelStore(base, hub, fetchFile, bundledTiny, previousBases=[]) {
  function directory(engine) {
    if (![FASTER,CPP,TRANSLATION].includes(engine)) throw Error('不支持此识别引擎');
    return join(base,engine);
  }
  async function locate(name,engine,localOnly=false) {
    const {revision,files,entry} = definition(name,engine);
    const parent = directory(engine);
    const path = join(parent,entry);
    if (engine!==FASTER) {
      if (await complete(parent,files)) return {source:'download',path};
      if (!localOnly) for (const previous of previousBases) {
        const folder=join(previous,engine);
        if (await complete(folder,files)) return {source:'cache',path:join(folder,entry)};
      }
    } else {
      // Keep recognizing bundles, downloads made by older versions and Hub snapshots.
      const legacy='faster-whisper-'+name+'-'+revision.slice(0,8);
      const candidates = [['download',path],['download',join(base,legacy)]];
      if (!localOnly) {
        if (name==='tiny' && bundledTiny) candidates.unshift(['builtin',bundledTiny]);
        for (const previous of previousBases)
          candidates.push(['cache',join(previous,FASTER,entry)],['cache',join(previous,legacy)]);
        candidates.push(['cache',join(hub,'models--Systran--faster-whisper-'+name,'snapshots',revision)]);
      }
      for (const [source,folder] of candidates) {
        if (await complete(folder,files)) return {source,path:folder};
      }
    }
    return {source:await exists(path)?'incomplete':'missing',path:null};
  }
  async function find(name,engine=FASTER) {
    return (await locate(name,engine)).path;
  }
  async function list(engine=FASTER) {
    const items = await Promise.all(names(engine).map(async name=>{
      const {source,path}=await locate(name,engine);
      const {entry,files}=definition(name,engine);
      return [name,{size:sizeOf(files),ready:!!path,source,entry,files:Object.keys(files),
        path:path||join(directory(engine),entry)}];
    }));
    return Object.fromEntries(items);
  }
  async function download(name,signal,progress,engine=FASTER,source='official') {
    const spec=definition(name,engine);
    const location=await locate(name,engine);
    if(location.path) return;
    if(location.source==='incomplete') throw Error('模型文件不完整或版本不符，请先移出原文件再下载');
    if(!['auto','modelscope','mirror','official'].includes(source)) throw Error('不支持的模型下载源');
    // Argos translation packs have a single pinned host and ignore the ASR source choice.
    if(spec.downloadUrl) return install({...spec,host:'argos-net.com'},engine,signal,progress);
    if(source==='modelscope' && engine!==FASTER)
      throw Error('不支持的模型下载源：魔搭 ModelScope 仅提供 faster-whisper 模型，请改用自动或 HF Mirror');
    const choices=source==='auto'?(engine===FASTER?['modelscope','mirror','official']:['mirror','official']):[source];
    const hosts=choices.map(key=>key==='modelscope'?'modelscope':key==='mirror'?'hf-mirror.com':'huggingface.co');
    for(const host of hosts) {
      try {
        return await install({...spec,host},engine,signal,progress);
      } catch(err) {
        if(signal.aborted || host===hosts.at(-1) || err.code || !err.retrySource) throw err;
        progress(0,sizeOf(spec.files));
      }
    }
  }
  async function install(spec,engine,signal,progress,source) {
    signal.throwIfAborted();
    await mkdir(directory(engine),{recursive:true});
    const parent=await realpath(directory(engine));
    const total=sizeOf(spec.files);
    const space=await fs.statfs(parent);
    if(space.bavail*space.bsize<total) throw Error('磁盘空间不足，请腾出空间后重试');
    // Only publish a complete model. Never overwrite a manual installation.
    const folder=await mkdtemp(join(parent,'.partial-'));
    try {
      await transfer(spec,folder,signal,progress,total,source);
      signal.throwIfAborted();
      const target=join(parent,spec.entry);
      if(await exists(target)) throw Error('模型目录已有同名文件，请刷新检查');
      await rename(engine===FASTER?folder:join(folder,spec.entry),target);
    } finally {
      for(const file of Object.keys(spec.files)) await unlink(join(folder,file)).catch(()=>{});
      await rmdir(folder).catch(()=>{});
    }
    if(!await complete(engine===FASTER?join(parent,spec.entry):parent,spec.files)) throw Error('模型文件不完整，请重试');
    progress(total,total);
  }
  async function transfer({repo,revision,files,downloadUrl,host},folder,signal,progress,total,source) {
    let received=0, last=0;
    for (const [file,[size,digest]] of Object.entries(files)) {
      signal.throwIfAborted();
      const url = downloadUrl || modelUrl(host,repo,revision,file);
      const temp = join(folder,file);
      const timeout = new AbortController();
      const stop = AbortSignal.any([signal,timeout.signal]);
      const timer = setTimeout(()=>timeout.abort(),60000);
      try {
        let body;
        if(source) body=createReadStream(join(source,file));
        else {
          const response = await fetchFile(url,{signal:stop,credentials:'omit'});
          if (!response.ok || !response.body) throw Error('模型下载失败（HTTP '+response.status+'），请检查网络后重试');
          body=response.body;
        }
        const hash = fileHash(size,digest);
        let count = 0;
        const meter = new Transform({transform(chunk,_,done) {
          timer.refresh();
          count += chunk.length;
          if (count>size) return done(Error('模型文件大小异常，请重新下载'));
          hash.update(chunk);
          if (Date.now()-last>=150) {
            last=Date.now();
            progress(received+count,total);
          }
          done(null,chunk);
        }});
        await pipeline(body,meter,createWriteStream(temp,{flags:'wx'}),{signal:stop});
        if (count!==size || hash.digest('hex')!==digest) throw Error('模型文件校验失败，请检查 '+file);
        signal.throwIfAborted();
        received+=size;
      } catch (err) {
        if (timeout.signal.aborted) err=Error(source?'模型复制超时，请检查存储设备':'模型下载超时，请检查网络后重试');
        if(!source && !signal.aborted && !['ENOSPC','EACCES','EPERM'].includes(err.code)) {
          const issue=Error(err.message);
          issue.retrySource=true;
          throw issue;
        }
        throw err;
      } finally {clearTimeout(timer)}
    }
  }
  // Migrate only known model files. A cache, manual install or old job may still
  // reference the originals. Never move whole user-selected directories.
  async function migrateFrom(previous,signal,progress) {
    const plan=[];
    for (const engine of [FASTER,CPP,TRANSLATION]) {
      for (const name of names(engine)) {
        signal.throwIfAborted();
        const source=await previous.locate(name,engine);
        if (!source.path || source.source==='builtin') continue;
        const dest=await locate(name,engine,true);
        const spec=definition(name,engine);
        if(dest.source==='incomplete') throw Error('目标目录已有不完整的 '+engine+' '+name+'，请检查文件或更换目录');
        plan.push({engine,name,spec,source:source.path,existing:dest.path});
      }
    }
    const total=plan.reduce((n,item)=>n+sizeOf(item.spec.files),0);
    const needed=plan.reduce((n,item)=>item.existing?n:n+sizeOf(item.spec.files),0);
    const space=await fs.statfs(base);
    if(space.bavail*space.bsize<needed) throw Error('磁盘空间不足，请选择其他模型目录');
    let done=0, copied=0;
    progress(0,total);
    for(const {engine,name,spec,source,existing} of plan) {
      signal.throwIfAborted();
      const folder=path=>engine===FASTER?path:dirname(path);
      if(existing) {
        // Same size alone cannot guarantee that it is safe to reuse a duplicate.
        for(const [file,[size,digest]] of Object.entries(spec.files)) {
          const hash=fileHash(size,digest);
          let last=0;
          for await(const bytes of createReadStream(join(folder(existing),file),{signal})) {
            hash.update(bytes);
            done+=bytes.length;
            if(Date.now()-last>=150) {
              last=Date.now();
              progress(done,total);
            }
          }
          if(hash.digest('hex')!==digest) throw Error('目标目录已有不同的 '+engine+' '+name+'，未覆盖原文件');
          progress(done,total);
        }
      } else {
        await install(spec,engine,signal,bytes=>progress(done+bytes,total),folder(source));
        done+=sizeOf(spec.files);
        copied++;
      }
    }
    return copied;
  }
  return {find,list,download,directory,locate,migrateFrom};
}

module.exports = {modelStore,modelPage};
