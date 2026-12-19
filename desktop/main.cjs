const { app, BrowserWindow, dialog, ipcMain, net, protocol, shell } = require('electron');
const { modelPage } = require('./asr-models.cjs');
const { modelStorage } = require('./model-storage.cjs');
const { settings, languageEnv, listLanguageModels } = require('./service-settings.cjs');
const { randomUUID } = require('node:crypto');
const { execFile } = require('node:child_process');
const { promisify } = require('node:util');
const { createReadStream, existsSync } = require('node:fs');
const { stat, lstat, readdir, mkdir, realpath, writeFile, unlink } = require('node:fs/promises');
const { resolve, extname, basename, parse, join, delimiter, isAbsolute, dirname } = require('node:path');
const { pathToFileURL } = require('node:url');
const { invokePython, videoWatchdog } = require('./python-process.cjs');
const { componentPaths, configureWindowsRuntime, checkVersion } = require('./runtime-paths.cjs');
const { Readable } = require('node:stream');
const { byteRange } = require('./media-range.cjs');
const { cueId, appendCueIds } = require('./cue-args.cjs');
const { exportPlan, renderExport } = require('./export-output.cjs');
const { batchFileName } = require('./batch-output.cjs');
app.commandLine.appendSwitch('enable-blink-features','AudioVideoTracks');

const root = resolve(__dirname, '..');
const localPython = resolve(root,'.venv',process.platform === 'win32'?'Scripts/python.exe':'bin/python');
if (!process.env.CAPTION_PYTHON && existsSync(localPython)) process.env.CAPTION_PYTHON = localPython;
const localHub = resolve(root,'.cache','huggingface');
if (!process.env.HF_HOME && !app.isPackaged) process.env.HF_HOME = localHub;
const hfHome = process.env.HF_HOME || join(process.env.XDG_CACHE_HOME || join(app.getPath('home'),'.cache'),'huggingface');
const hub = process.env.HF_HUB_CACHE || process.env.HUGGINGFACE_HUB_CACHE || join(hfHome,'hub');
const resources = app.isPackaged ? process.resourcesPath : join(__dirname,'resources');
const packagedWindows=app.isPackaged && process.platform==='win32';
const windowIcon=process.platform==='win32' ? join(resources,'CaptionWorkbench.ico')
  : join(__dirname,'dist','icons','icon_256x256.png');
if(packagedWindows) app.setAppUserModelId('org.captionworkbench.desktop');
const storage=modelStorage({
  packaged:app.isPackaged,exe:process.execPath,portableDir:process.env.PORTABLE_EXECUTABLE_DIR,
  userData:app.getPath('userData'),hfHome,hub,fetchFile:(url,options)=>net.fetch(url,options),
  bundledTiny:app.isPackaged || process.env.CAPTION_MANAGED_RUNTIME==='1'?null:join(resources,'models','faster-whisper-tiny')
});
const {home:componentHome,previous:previousComponents,warning:componentWarning}=componentPaths({
  mode:storage.locations().mode,exe:process.execPath,portableDir:process.env.PORTABLE_EXECUTABLE_DIR,
  userData:app.getPath('userData'),root,developmentHome:process.env.CAPTION_COMPONENT_HOME
});
let mediaTool;
const bundledCli=join(resources,'whisper.cpp',process.platform+'-'+process.arch,'whisper-cli.exe');
function cppRuntime() {
  if(packagedWindows) return existsSync(bundledCli)?{kind:'builtin',path:bundledCli}:null;
  const requested=process.env.CAPTION_WHISPER_CLI;
  const exe=requested || (process.platform==='win32'?'whisper-cli.exe':'whisper-cli');
  if(isAbsolute(exe)) return existsSync(exe)?{kind:'custom',path:exe}:null;
  for(const dir of (process.env.PATH||'').split(delimiter)) {
    if(!isAbsolute(dir)) continue;
    const file=join(dir,exe);
    if(existsSync(file)) return {kind:'custom',path:file};
  }
  return !requested && process.platform==='win32' && existsSync(bundledCli)
    ? {kind:'builtin',path:bundledCli} : null;
}
const index = resolve(__dirname, 'dist', 'index.html');
const trustedPage = pathToFileURL(index).href;
const pick = new Map();
const exported = new Set();
const mediaTypes = {
  '.mp4':'video/mp4', '.m4v':'video/mp4', '.webm':'video/webm', '.mov':'video/quicktime',
  '.mkv':'video/x-matroska', '.avi':'video/x-msvideo', '.ogg':'audio/ogg',
  '.wav':'audio/wav', '.mp3':'audio/mpeg', '.m4a':'audio/mp4', '.flac':'audio/flac',
  '.opus':'audio/ogg',
};
const specs = {
  project: { title:'打开字幕工程', ext:['db','sqlite','sqlite3'] },
  newProject: { title:'保存新字幕工程', ext:['db'], save:true },
  subtitles: { title:'打开字幕文件', ext:['srt','vtt'] },
  script: { title:'打开旁白稿', ext:['txt'] },
  words: { title:'打开词级时间戳', ext:['json'] },
  glossary: { title:'打开术语表', ext:['json','csv'] },
  model: { title:'选择 whisper.cpp 本地模型', ext:['bin','gguf'] },
  modelFolder: { title:'选择 faster-whisper 模型目录', directory:true },
  modelStorage: { title:'选择模型存储位置（两个引擎共用）', directory:true },
  cacheFolder: { title:'选择识别缓存的存储位置', directory:true },
  media: { title:'打开媒体', ext:Object.keys(mediaTypes).map(k => k.slice(1)) },
  batchFolder: { title:'选择批量导出文件夹', directory:true },
};
for (const ext of ['srt','vtt','ass','json','mp4','mkv']) specs['export-' + ext] = {
  title:'导出 ' + ext.toUpperCase(), ext:[ext], save:true
};
protocol.registerSchemesAsPrivileged([{ scheme:'caption-media',
  privileges:{ standard:true, secure:true, stream:true, supportFetchAPI:false } }]);

function authorize(event) {
  if (!event.senderFrame || event.senderFrame !== event.sender.mainFrame ||
      event.senderFrame.url !== trustedPage) throw Error('不允许的请求来源');
}

function tokenPath(token, ...kinds) {
  const entry = pick.get(token);
  if (!entry || !kinds.includes(entry.kind)) throw Error('请先选择有效文件');
  return entry.path;
}
const projectPath = x => tokenPath(x.project, 'project', 'newProject');
const mediaPath = x => tokenPath(x.media, 'media');
const execFileAsync = promisify(execFile);
const audioChecks = new Map();
ipcMain.handle('caption:audio-signal', async (event, token, track) => {
  authorize(event);
  const owner=event.sender;
  audioChecks.get(owner)?.abort();
  if (token===null) return null;
  if (!mediaTool && process.env.CAPTION_MANAGED_RUNTIME==='1') return null;
  const path=tokenPath(token,'media');
  if (!Number.isSafeInteger(track) || track<0) throw Error('音轨编号无效');
  const check=new AbortController();
  audioChecks.set(owner,check);
  const stop=()=>check.abort();
  owner.once('destroyed',stop);
  try {
    // Trim leading silence in any channel and stop after the first audible frame.
    // An empty result is conclusive only if FFmpeg reached EOF without errors.
    const {stdout}=await execFileAsync(mediaTool || process.env.CAPTION_FFMPEG || 'ffmpeg', [
      '-v','error','-nostdin','-xerror','-protocol_whitelist','file,pipe','-i',path,
      '-map','0:a:'+track,'-vn','-sn','-dn',
      '-af','silenceremove=start_periods=1:detection=peak:start_threshold=-90dB',
      '-frames:a','1','-f','s16le','pipe:1'
    ],{windowsHide:true,encoding:'buffer',signal:check.signal,timeout:60000,env:pythonEnv()});
    return stdout.length>0;
  } catch {
    // A timeout or unsupported filter must not prevent normal transcription.
    return null;
  } finally {
    owner.removeListener('destroyed',stop);
    if (audioChecks.get(owner)===check) audioChecks.delete(owner);
  }
});
function str(v, max=8192) {
  if (typeof v !== 'string' || v.length === 0 || v.length > max || v.includes('\0')) throw Error('文本参数不合法');
  return v;
}
function opt(args, name, v) {
  if (v !== undefined && v !== '' && v !== null) args.push(name + '=' + str(String(v)));
}
function job(v) {
  if (typeof v !== 'string' || !/^[A-Za-z0-9_-]{1,100}$/.test(v)) throw Error('任务 ID 不合法');
  return v;
}
function cue(v) {
  return cueId(v);
}
function pythonEnv() {
  const env = {...process.env, PYTHONUTF8:'1', PYTHONIOENCODING:'utf-8',CAPTION_COMPONENT_HOME:componentHome};
  delete env.CAPTION_LLM_API_KEY;
  return env;
}
const activeTasks={language:new Map(),burn:new Map()};
for (const [name,tasks] of Object.entries(activeTasks)) {
  ipcMain.handle('caption:cancel-'+name,event=>{
    authorize(event);
    return tasks.get(event.sender)?.cancel();
  });
}
async function runPython(args, input, owner, replacing=false) {
  const env = pythonEnv();
  const optimizing=args[0]==='optimize' && args.includes('--ai');
  if ((args[0] === 'language' && args.includes('--provider=llm')) || optimizing)
    Object.assign(env, await languageEnv());
  // Network providers have per-request timeouts. Never kill a healthy long export.
  const timeout = ['burn','language','optimize'].includes(args[0]) ? 0 : 120000;
  const taskType=optimizing?'language':args[0];
  const tasks=activeTasks[taskType];
  let task;
  if(tasks) {
    if(tasks.has(owner)) throw Error('正在处理字幕，请等待完成');
    const marker=join(app.getPath('userData'),'.cancel-'+taskType+'-'+randomUUID());
    // Signal Python between requests, including when pythonw is a venv launcher.
    task={marker,cancel:()=>task.pending??=writeFile(marker,'',{flag:'wx'}),
      onProgress:(done,total,batch,workers)=>{if(!owner.isDestroyed()) owner.send('caption:language-progress',done,total,batch,workers)}};
    task.stop=()=>task.cancel().catch(()=>{});
    owner.once('destroyed',task.stop);
    tasks.set(owner,task);
    env[args[0]==='burn'?'CAPTION_EXPORT_CANCEL':'CAPTION_LANGUAGE_CANCEL']=marker;
    if(args[0]==='burn') {
      task.watchdog=videoWatchdog(()=>{task.stalled=true;task.stop()});
    }
  }
  try {
    const onVideoProgress=args[0]==='burn' ? (ms,finishing)=>{
      task.watchdog.progress(ms,finishing);
      if(!owner.isDestroyed()) owner.send('caption:video-progress',ms,finishing);
    } : undefined;
    const result=response(await invokePython(['-m','caption_workbench',...args], {cwd:root, env, timeout, input,onProgress:task?.onProgress,onVideoProgress}));
    if(replacing && (task?.pending || owner.isDestroyed())) return {code:1,error:'媒体任务已取消'};
    return result;
  } catch (error) {
    if(task?.stalled) return {code:1,error:'视频导出已连续 30 分钟没有进展，已停止，请检查磁盘空间和视频文件'};
    return response(error);
  } finally {
    if(task) {
      owner.removeListener('destroyed',task.stop);
      task.watchdog?.stop();
      tasks.delete(owner);
      if(task.pending) await task.pending.then(()=>unlink(task.marker)).catch(()=>{});
    }
  }
}
function response(output) {
  const raw = output.stdout?.trim() || '';
  let data = raw;
  try { data = JSON.parse(raw); } catch {}
  const code = typeof output.code === 'number' ? output.code : output instanceof Error ? 1 : 0;
  return { code, data, error:output.stderr?.trim() || (code ? output.message : '') || '' };
}

const projectDirectory = () => join(app.getPath('userData'), 'projects');
// Only surface projects named by autoProject. Keep paths and file tokens in the main process until selection.
const autoName = /^([^/\\:]+)-\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-[a-f0-9]{8}\.db$/;
ipcMain.handle('caption:recent', async event => {
  authorize(event);
  const dir = projectDirectory();
  if (!existsSync(dir)) return [];
  const recent = [];
  for (const file of await readdir(dir, {withFileTypes:true})) {
    const match = file.isFile() && autoName.exec(file.name);
    if (!match) continue;
    const info = await lstat(join(dir, file.name)).catch(()=>null);
    if (info?.isFile() && info.size) recent.push({name:file.name,title:match[1],modified:info.mtimeMs});
  }
  return recent.sort((a,b)=>b.modified-a.modified).slice(0,4);
});
async function autoProject(source) {
  const media = parse(tokenPath(source, 'media'));
  const stem = Array.from(media.name).slice(0, 36).join('');
  const now = new Date();
  const stamp = new Date(now.getTime() - now.getTimezoneOffset() * 60000)
    .toISOString().slice(0,19).replace('T','_').replaceAll(':','-');
  try {
    await mkdir(projectDirectory(), {recursive:true, mode:0o700});
    const dir = await realpath(projectDirectory());
    // The worker creates this file exclusively after recognition succeeds.
    return registerFile(join(dir, stem + '-' + stamp + '-' + randomUUID().slice(0,8) + '.db'), 'newProject');
  } catch (error) {
    throw Error(error.code === 'ENOSPC' ? '无法自动保存工程，磁盘空间不足' : '无法创建自动保存目录，请检查文件夹权限');
  }
}

ipcMain.handle('caption:settings', (event, input) => {
  authorize(event);
  return settings(input);
});
ipcMain.handle('caption:language-models', async (event, input) => {
  authorize(event);
  try { return { models:await listLanguageModels(input) }; }
  catch (error) { return { error:error.message }; }
});
async function translationDirectory(target) {
  const pack=target==='en'?'zh_en':target==='zh'?'en_zh':null;
  const file=pack && await storage.store.find(pack,'translation');
  return file?dirname(file):storage.store.directory('translation');
}
ipcMain.handle('caption:test-translation', async (event,provider,target,draft,email) => {
  authorize(event);
  if(!['online','llm','offline'].includes(provider) || typeof target!=='string' ||
     !/^[a-zA-Z]{2,8}(-[a-zA-Z0-9]{1,8})*$/.test(target) || target.length>64)
    return {error:'请选择有效的翻译方式和目标语言'};
  if(email!==undefined && (typeof email!=='string' || email.length>254 || /[\r\n\0]/.test(email)))
    return {error:'请填写有效的 MyMemory 联系邮箱，或留空使用匿名额度'};
  const env=pythonEnv();
  if(provider==='llm') {
    if(!draft) return {error:'请填写大模型服务设置'};
    try {Object.assign(env,await languageEnv(draft))}
    catch(err) {return {error:err.message}}
  }
  const args=['-m','caption_workbench','test-translation','--provider',provider,'--lang',target];
  if(provider==='online' && email) opt(args,'--email',email);
  if(provider==='offline') args.push('--model-dir',await translationDirectory(target));
  // Only forward structured results. Never echo process diagnostics or request headers.
  const start=performance.now();
  let output;
  try {output=await invokePython(args,{cwd:root,env,timeout:30000})}
  catch(err) {output=err}
  const {data}=response(output);
  if(data && typeof data==='object' && Number.isFinite(data.elapsedMs)) {
    if(typeof data.error==='string') return {error:data.error,elapsedMs:data.elapsedMs};
    if(typeof data.original==='string' && typeof data.translated==='string')
      return {original:data.original,translated:data.translated,elapsedMs:data.elapsedMs};
  }
  return {error:output.killed?'测试超时，请稍后重试':'无法完成翻译测试，请检查本机 Python 环境和翻译组件',
    elapsedMs:Math.round(performance.now()-start)};
});
ipcMain.handle('caption:models', (event,engine) => {
  authorize(event);
  return storage.store.list(engine);
});
ipcMain.handle('caption:model-locations', event => {
  authorize(event);
  return {...storage.locations(),runtime:cppRuntime()?.kind||'missing'};
});
ipcMain.handle('caption:open-model-directory', async (event,engine) => {
  authorize(event);
  const folder=engine===undefined?storage.locations().root:storage.store.directory(engine);
  await mkdir(folder,{recursive:true});
  if(await shell.openPath(await realpath(folder))) throw Error('无法打开模型目录，请检查文件夹权限');
});
ipcMain.handle('caption:open-model-page', (event,engine,name)=>{
  authorize(event);
  // Destinations are pinned in the model catalogs, never supplied by the renderer.
  return shell.openExternal(modelPage(name,engine));
});
let transfer;
async function modelTransfer(owner,operation) {
  if (transfer) throw Error('已有下载或迁移任务，请等待完成');
  const controller=new AbortController();
  const cancel=()=>controller.abort();
  transfer={owner,cancel};
  owner.once('destroyed',cancel);
  try {
    return await operation(controller.signal,(received,total)=>{
      if(!owner.isDestroyed()) owner.send('caption:model-progress',received,total);
    });
  } catch (err) {
    if(controller.signal.aborted) return null;
    if(err.code==='ENOSPC') throw Error('磁盘空间不足，请清理后重试');
    if(['EACCES','EPERM','EROFS'].includes(err.code)) throw Error('无法写入模型目录或设置文件，请检查权限');
    throw err;
  } finally {
    owner.removeListener('destroyed',cancel);
    transfer=undefined;
  }
}
async function components(action, group, mirror, signal, onProgress) {
  const env=pythonEnv();
  const marker=join(app.getPath('userData'),'.cancel-component-'+randomUUID());
  let cancelling;
  const cancel=()=>{cancelling=writeFile(marker,'',{flag:'wx'}).catch(()=>{})};
  if(signal) {
    signal.throwIfAborted();
    env.CAPTION_COMPONENT_CANCEL=marker;
    signal.addEventListener('abort',cancel,{once:true});
  }
  try {
    const args=['-B','-X','utf8','-m','caption_workbench.components',action];
    const reuse=action==='status' && previousComponents && existsSync(previousComponents);
    if(reuse) args.push('--reuse-from',previousComponents);
    if(action!=='status') args.push(group,'--mirror',mirror);
    const {stdout}=await invokePython(args,{cwd:root,env,onProgress,timeout:signal?0:reuse?180000:30000});
    const info=JSON.parse(stdout);
    if(action==='links') return info;
    mediaTool=info.ffmpeg;
    return {...info,warning:componentWarning||info.warning,cpp:cppRuntime()?.kind||'missing'};
  } catch(error) {
    const message=error.stderr?.trim().split(/\r?\n/).pop();
    throw Error(message||'无法检查运行环境，请检查 Python 和组件目录');
  } finally {
    signal?.removeEventListener('abort',cancel);
    if(cancelling) await cancelling.then(()=>unlink(marker)).catch(()=>{});
  }
}
ipcMain.handle('caption:runtime',async(event,action,group,mirror)=>{
  authorize(event);
  if(action==='status') return components('status');
  if(action==='open') {
    const path=join(componentHome,'offline');
    await mkdir(path,{recursive:true});
    if(await shell.openPath(path)) throw Error('无法打开手动安装目录');
    return;
  }
  if(!['media','inference','asr'].includes(group)||!['auto','tsinghua','aliyun','official'].includes(mirror))
    throw Error('无效的组件或下载源');
  if(action==='links') return components(action,group,mirror);
  if(!['install','manual'].includes(action)) throw Error('不支持此组件操作');
  return modelTransfer(event.sender,(signal,progress)=>components(action,group,mirror,signal,progress));
});
ipcMain.handle('caption:change-model-storage', (event,token,migrate)=>{
  authorize(event);
  const folder=token===null?null:tokenPath(token,'modelStorage');
  return modelTransfer(event.sender,async(signal,progress)=>{
    try {return await storage.change(folder,migrate===true,signal,progress)}
    catch(err) {
      if(['ENOTDIR','ENOENT','ENODEV','EBUSY','EIO'].includes(err.code))
        throw Error('无法切换模型目录，请检查存储设备和文件是否可用。原目录设置已保留。');
      throw err;
    }
  });
});
ipcMain.handle('caption:download-model', async (event,name,engine,source) => {
  authorize(event);
  const done=await modelTransfer(event.sender,async(signal,progress)=>{
    try {await storage.store.download(name,signal,progress,engine,source)}
    catch(err) {
      if(err.code || /^(模型|磁盘|下载的|不支持)/.test(err.message)) throw err;
      if(engine==='translation') throw Error('下载失败，请检查能否访问 argos-net.com 或使用手动安装');
      throw Error('下载失败，请检查网络或在「运行环境」切换下载源，也可以在高级设置中选择本地模型目录');
    }
    return true;
  });
  return !!done;
});
ipcMain.handle('caption:cancel-download', event => {
  authorize(event);
  if(transfer?.owner===event.sender) transfer.cancel();
});
async function exportedPath(event, token, ...kinds) {
  authorize(event);
  if (!exported.has(token)) throw Error('文件尚未导出');
  const path=kinds.length ? tokenPath(token,...kinds) : pick.get(token).path;
  const info=await lstat(path).catch(()=>null);
  if (!info?.isFile()) throw Error('找不到导出的文件，请检查文件是否已移动或删除');
  return path;
}
ipcMain.handle('caption:reveal', async (event, token) => {
  shell.showItemInFolder(await exportedPath(event,token));
});
ipcMain.handle('caption:open-video', async (event, token) => {
  const path=await exportedPath(event,token,'export-mp4','export-mkv');
  if (await shell.openPath(path)) throw Error('无法打开视频，请检查默认播放器，或打开所在文件夹');
});
ipcMain.handle('caption:drop', async (event, path) => {
  authorize(event);
  if (!path || !Object.hasOwn(mediaTypes, extname(path).toLowerCase()) || !(await stat(path)).isFile())
    throw Error('请拖入一个本地视频或音频文件');
  return registerFile(path, 'media');
});
ipcMain.handle('caption:choose', async (event, kind, source) => {
  authorize(event);
  if (kind === 'autoProject') return autoProject(source);
  if (kind === 'recentProject') {
    if (typeof source !== 'string' || !autoName.test(source)) throw Error('无效的工程名');
    const path = join(projectDirectory(),source);
    const info = await lstat(path).catch(()=>null);
    if (!info?.isFile() || !info.size) throw Error('工程已移动或删除，请重新打开工程');
    return registerFile(path,'project');
  }
  if (!Object.hasOwn(specs, kind)) throw Error('不支持的文件类别');
  const spec = specs[kind];
  const owner = BrowserWindow.fromWebContents(event.sender);
  const options = { title:spec.title, ...(spec.ext ? { filters:[{ name:spec.ext.join(' / '), extensions:spec.ext }] } : {}) };
  if(kind==='modelStorage') options.defaultPath=storage.locations().root;
  if (kind === 'project' && existsSync(projectDirectory())) {
    options.defaultPath = await realpath(projectDirectory());
    options.filters = [{name:'字幕工程',extensions:['db']},{name:'SQLite 工程',extensions:spec.ext}];
  }
  const base = source && spec.save ? parse(tokenPath(source, 'media','subtitles','project','newProject','script')) : null;
  const defaultPath = spec.save && (base ? join(base.dir,base.name + (kind === 'newProject' ? '-字幕工程.' : '-带字幕.') + spec.ext[0])
    : 'captions.' + spec.ext[0]);
  if(spec.save && process.platform==='linux') options.properties=['showOverwriteConfirmation'];
  const answer = spec.save
    ? await dialog.showSaveDialog(owner, { ...options, defaultPath })
    : await dialog.showOpenDialog(owner, { ...options, properties:[spec.directory ? 'openDirectory' : 'openFile'] });
  let path = answer.filePath || answer.filePaths?.[0];
  if (answer.canceled || !path) return null;
  const addExtension=spec.save && !extname(path);
  if (addExtension) path += '.' + spec.ext[0];
  if (spec.ext && !spec.ext.includes(extname(path).slice(1).toLowerCase())) throw Error('扩展名与所选文件类型不一致');
  let plan;
  if(kind.startsWith('export-')) {
    plan=await exportPlan(path);
    // Normally the OS has already confirmed replacement. A suffix added by
    // the app can name a different file that the dialog did not check.
    if(addExtension && plan.original) {
      const confirm=await dialog.showMessageBox(owner,{type:'question',buttons:['取消','替换'],
        defaultId:0,cancelId:0,message:'“'+basename(path)+'”已存在，是否替换？',detail:path});
      if(confirm.response!==1) return null;
    }
  }
  const selected=registerFile(path, kind);
  if(plan) pick.get(selected.token).exportPlan=plan;
  if(kind==='modelStorage'||kind==='batchFolder') selected.path=path;
  if(kind==='cacheFolder') selected.path=join(path,'caption-workbench-cache');
  return selected;
});
ipcMain.handle('caption:choose-many', async (event, kind) => {
  authorize(event);
  if(kind!=='media') throw Error('不支持的文件类别');
  const spec=specs.media;
  const owner=BrowserWindow.fromWebContents(event.sender);
  const answer=await dialog.showOpenDialog(owner,{title:'批量选择视频或音频',
    filters:[{name:spec.ext.join(' / '),extensions:spec.ext}],properties:['openFile','multiSelections']});
  if(answer.canceled) return [];
  return answer.filePaths.filter(p=>Object.hasOwn(mediaTypes,extname(p).toLowerCase())).map(p=>registerFile(p,'media'));
});
ipcMain.handle('caption:batch-output', async (event, input) => {
  authorize(event);
  if(!input || typeof input!=='object') throw Error('批量导出参数无效');
  const folder=tokenPath(input.folder,'batchFolder');
  const info=await stat(folder).catch(()=>null);
  if(!info?.isDirectory()) throw Error('输出文件夹不存在，请重新选择');
  const reserved=Array.isArray(input.reserved)?input.reserved.filter(name=>typeof name==='string').slice(0,1000):[];
  const name=batchFileName(input.stem,input.ext,{overwrite:input.overwrite===true,reserved,
    exists:candidate=>existsSync(join(folder,candidate))});
  const path=join(folder,name);
  const plan=await exportPlan(path);
  const selected=registerFile(path,'export-'+String(input.ext).toLowerCase());
  pick.get(selected.token).exportPlan=plan;
  return selected;
});
function registerFile(path, kind) {
  const token = randomUUID();
  pick.set(token,{ path, kind });
  return { token, name:basename(path), ...(kind === 'media' ? { url:'caption-media://file/' + token,
    audio:mediaTypes[extname(path).toLowerCase()].startsWith('audio/') } : {}) };
}

const commands = {
  import: x => ['import',projectPath(x),tokenPath(x.input,'subtitles')],
  align: x => ['align',projectPath(x),tokenPath(x.input,'script'),tokenPath(x.words,'words')],
  show: x => ['show',projectPath(x),'--with-plain-text',...(x.media?['--media',mediaPath(x)]:[])],
  'detect-language': x => ['detect-language',projectPath(x)],
  'media-link': x => ['media-link',projectPath(x),mediaPath(x),...(x.bind?['--bind','--audio-track='+String(x.audioTrack)]:[])],
  simplify: x => ['simplify',projectPath(x)],
  qc: x => { const a=['qc',projectPath(x)]; opt(a,'--lang',x.lang); opt(a,'--duration-ms',x.duration); opt(a,'--max-cps',x.maxCps); if(x.glossary&&x.lang) opt(a,'--glossary',tokenPath(x.glossary,'glossary')); return a; },
  history: x => ['history',projectPath(x)],
  restore: x => ['restore',projectPath(x),str(String(x.revision),12)],
  resolve: x => ['resolve',projectPath(x),...[x.line,x.start,x.end].map(y=>str(String(y),16))],
  edit: x => {
    const a=['edit',projectPath(x),cue(x.id)];
    opt(a,'--text',x.text); opt(a,'--lang',x.lang); opt(a,'--start-ms',x.start); opt(a,'--end-ms',x.end);
    if (x.lock === true) a.push('--lock');
    if (x.lock === false) a.push('--unlock');
    if (x.dubbing === true) a.push('--dubbing');
    return a;
  },
  export: (x,output) => {
    const a=['export',projectPath(x),output];
    if (x.stripPunctuation === true) a.push('--strip-punctuation');
    opt(a,'--style',x.style);
    opt(a,'--lang',x.lang);
    if (x.bilingual === true) a.push('--bilingual');
    if (x.allowPending === true) a.push('--allow-pending');
    return a;
  },
};
function jobs(...args) { return ['jobs',resolve(app.getPath('userData'),'caption-jobs.db'),...args]; }
Object.assign(commands, {
  probe: x => ['probe',mediaPath(x)],
  burn: (x,output) => {
    const a = ['burn',projectPath(x),mediaPath(x),output,'--progress'];
    opt(a,'--audio-track',x.audioTrack);
    if(x.allAudio===true) a.push('--all-audio');
    if (x.stripPunctuation === true) a.push('--strip-punctuation');
    opt(a,'--style',x.style);
    opt(a,'--lang',x.lang);
    if (x.bilingual === true) a.push('--bilingual');
    if (x.soft === true) a.push('--soft');
    if (x.allowPending === true) a.push('--allow-pending');
    return a;
  },
  'jobs-list': x => jobs('list','--limit','21','--offset',String(Number.isSafeInteger(x.offset)?x.offset:0)),
  'jobs-cache': x => {
    const a=jobs('cache');
    if(x.directory) opt(a,'--directory',tokenPath(x.directory,'cacheFolder'));
    if(x.reset===true) a.push('--reset');
    opt(a,'--days',x.days);
    if(x.clean===true) a.push('--clean');
    return a;
  },
  'jobs-get': x => jobs('get',job(x.id)),
  'jobs-cancel': x => jobs('cancel',job(x.id)),
  'jobs-retry': x => {
    const a=jobs('retry',job(x.id));
    if (x.fromStep && ['probe','extract','transcribe','commit'].includes(x.fromStep)) a.push('--from-step',x.fromStep);
    return a;
  },
  'jobs-add': x => {
    const a=jobs('add',projectPath(x),mediaPath(x));
    if (x.script) opt(a,'--script',tokenPath(x.script,'script'));
    const useCpp=x.engine==='whisper.cpp';
    opt(a,'--engine',useCpp?'whisper.cpp':'faster-whisper');
    opt(a,'--model',x.model);
    opt(a,'--language',x.language); opt(a,'--device',x.device);
    opt(a,'--audio-track',x.audioTrack);
    if (x.prompt) opt(a,'--initial-prompt',str(x.prompt,300));
    opt(a,'--start-ms',x.start); opt(a,'--end-ms',x.end);
    return a;
  },
  layout: x => { const a=['layout',projectPath(x)]; opt(a,'--width',x.width); opt(a,'--lang',x.lang); return a; },
  optimize: x => {
    const a=['optimize',projectPath(x)];
    if(x.apply===true) a.push('--apply');
    else if(x.ai===true) {
      a.push('--ai');
      if(x.glossary) opt(a,'--glossary',tokenPath(x.glossary,'glossary'));
    }
    return a;
  },
  language: async x => {
    const action=x.mode === 'correct' ? 'correct' : 'translate';
    const provider=x.provider??'llm';
    if(!['llm','online','offline'].includes(provider)) throw Error('不支持此翻译方式');
    const a=['language',projectPath(x),action];
    opt(a,'--provider',provider);
    if(provider!=='llm') opt(a,'--source',x.source);
    if(provider==='online' && typeof x.onlineEmail==='string') opt(a,'--email',x.onlineEmail);
    if(provider==='offline') opt(a,'--model-dir',await translationDirectory(x.lang));
    if (action === 'translate') {
      opt(a,'--lang',x.lang);
      opt(a,'--variant',x.variant === 'dubbing' ? 'dubbing' : 'subtitles');
    }
    appendCueIds(a, x);
    if (x.glossary) opt(a,'--glossary',tokenPath(x.glossary,'glossary'));
    if (action === 'translate' && x.resume === true) a.push('--resume');
    if (x.speed && ['stable','balanced','fast'].includes(x.speed)) opt(a,'--speed',x.speed);
    return a;
  },
});

function launchJob(id) {
  const args=['-m','caption_workbench',...jobs('run',job(id))];
  // Even resumed legacy jobs with a model name must never download in the worker.
  const env={...pythonEnv(),HF_HUB_OFFLINE:'1'};
  const runtime=cppRuntime();
  if(runtime) env.CAPTION_WHISPER_CLI=runtime.path;
  return invokePython(args, {cwd:root, env, worker:true});
}
ipcMain.handle('caption:command', async (event, action, input) => {
  authorize(event);
  if ((!Object.hasOwn(commands,action) && action !== 'jobs-run') || !input || typeof input !== 'object') throw Error('不支持的命令');
  if (action === 'jobs-run') {
    const id=job(input.id);
    const existing=await runPython(jobs('get',id));
    if (existing.code) return existing;
    await launchJob(id);
    return existing;
  }
  if (action==='jobs-add') {
    if(!['faster-whisper','whisper.cpp'].includes(input.engine)) throw Error('不支持此识别引擎');
    const cpp=input.engine==='whisper.cpp';
    if(cpp && !cppRuntime()) throw Error('未找到 whisper-cli，请在「设置 → 识别模型 → whisper.cpp」查看安装说明');
    const token=cpp?input.modelFile:input.modelDir;
    const model=token ? tokenPath(token,cpp?'model':'modelFolder') : await storage.store.find(input.model,input.engine);
    if (!model) throw Error('请在「设置 → 识别模型」下载所选模型，或选择已可用的模型');
    input={...input,model};
  }
  if(action==='burn' || action==='export') {
    const video=action==='burn';
    const types=video?['mp4','mkv']:['srt','vtt','ass','json'];
    tokenPath(input.output,...types.map(ext=>'export-'+ext));
    const selection=pick.get(input.output);
    const plan=selection.exportPlan;
    if(!plan) throw Error('请重新选择保存位置');
    delete selection.exportPlan;
    const result=await renderExport(plan,video?mediaPath(input):null,
      output=>runPython(commands[action](input,output),undefined,event.sender,!!plan.original));
    if(!result.code) exported.add(input.output);
    return result;
  }
  const body=action==='optimize' ? str(JSON.stringify(input.data),32*1024*1024) : undefined;
  const result=await runPython(await commands[action](input),body,event.sender);
  if (!result.code && (action === 'jobs-add' || action === 'jobs-retry')) {
    const id = action === 'jobs-add' ? result.data?.id : input.id;
    try { await launchJob(id); }
    catch (e) { return { ...result, code:1, error:'已保存任务，但无法启动 Worker：' + e.message }; }
  }
  return result;
});

app.whenReady().then(async () => {
  if(packagedWindows) {
    try {
      configureWindowsRuntime(resources,process.env);
      await checkVersion(args=>invokePython(args,{cwd:resources,env:pythonEnv(),timeout:15000}),app.getVersion());
    } catch(error) {
      dialog.showErrorBox('字幕工作台无法启动',error.message+'\n请重新解压完整程序或重新安装。');
      app.quit();
      return;
    }
  }
  protocol.handle('caption-media', async req => {
    try {
      const u=new URL(req.url);
      if (u.hostname !== 'file' || u.search || u.hash || !['HEAD','GET'].includes(req.method)) return new Response(null,{status:404});
      const f=pick.get(u.pathname.slice(1));
      if (!f || f.kind !== 'media') return new Response(null,{status:404});
      const info=await stat(f.path);
      if (!info.isFile()) return new Response(null,{status:404});
      const range=byteRange(req.headers.get('range'),info.size);
      const headers=new Headers({'Content-Type':mediaTypes[extname(f.path).toLowerCase()],
        'Accept-Ranges':'bytes','Cache-Control':'no-store'});
      if (range === false) {
        headers.set('Content-Range','bytes */' + info.size);
        return new Response(null,{ status:416,headers });
      }
      if (range) headers.set('Content-Range','bytes '+range[0]+'-'+range[1]+'/'+info.size);
      headers.set('Content-Length', String(range ? range[1]-range[0]+1 : info.size));
      const status=range ? 206 : 200;
      if (!info.size || req.method === 'HEAD') return new Response(null,{status,headers});
      const stream=createReadStream(f.path,range ? {start:range[0],end:range[1]} : {});
      return new Response(Readable.toWeb(stream),{status,headers});
    } catch { return new Response(null,{status:404}); }
  });
  function makeWindow() {
    const win=new BrowserWindow({width:1380,height:900,minWidth:850,minHeight:660,
      icon:windowIcon,autoHideMenuBar:true, backgroundColor:'#17181b',webPreferences:{preload:resolve(__dirname,'preload.cjs'),
      contextIsolation:true,nodeIntegration:false,sandbox:true,webSecurity:true}});
    win.webContents.setWindowOpenHandler(()=>({action:'deny'}));
    win.webContents.on('will-navigate',e=>e.preventDefault());
    win.webContents.on('will-attach-webview',e=>e.preventDefault());
    win.webContents.session.setPermissionRequestHandler((_w,_p,cb)=>cb(false));
    win.loadFile(index);
  }
  makeWindow();
  if(existsSync(join(app.getPath('userData'),'caption-jobs.db'))) {
    void runPython(jobs('cache','--expired')).catch(()=>{});
  }
  app.on('activate',()=>{ if (!BrowserWindow.getAllWindows().length) makeWindow(); });
});
app.on('window-all-closed',()=>{ if (process.platform !== 'darwin') app.quit(); });
