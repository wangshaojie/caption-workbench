const { dirname, isAbsolute, join, resolve } = require('node:path');
const { existsSync, mkdirSync, mkdtempSync, rmdirSync } = require('node:fs');
const vcDlls=Object.keys(require('./vc-redist.json').files);

function componentPaths({mode,exe,portableDir,userData,root,developmentHome}) {
  if(mode==='development') return {home:resolve(developmentHome || join(root,'.cache','components'))};
  if(mode==='portable') {
    const directory=portableDir && isAbsolute(portableDir) ? portableDir : dirname(exe);
    return {home:join(directory,'components')};
  }
  const home=join(dirname(exe),'components');
  const previous=join(userData,'components');
  try {
    // Probe the actual component directory. Its ACL can differ from the model directory's.
    mkdirSync(home,{recursive:true});
    rmdirSync(mkdtempSync(join(home,'.caption-write-')));
    return {home,previous};
  } catch {
    return {home:previous,warning:'安装目录不可写，运行组件暂存于当前用户的应用数据目录。'};
  }
}

function configureWindowsRuntime(resources, env, exists=existsSync) {
  const runtime=join(resources,'runtime');
  const python=join(runtime,'python');
  const whisper=join(resources,'whisper.cpp','win32-x64');
  const tools={
    CAPTION_PYTHON:join(python,'python.exe'),
    CAPTION_WHISPER_CLI:join(whisper,'whisper-cli.exe'),
  };
  const required=[...Object.values(tools),join(python,'pythonw.exe'),join(python,'python312._pth'),
    ...[python,whisper].flatMap(dir=>vcDlls.map(file=>join(dir,file))),
    join(python,'caption_workbench','__main__.py'),
    join(python,'caption_workbench','translation-models.json'),
    join(python,'caption_workbench','components.py'),
    join(python,'caption_workbench','components.json')];
  const missing=required.find(file=>!exists(file));
  if(missing) throw Error('找不到内置组件 '+missing);
  delete env.PYTHONHOME;
  delete env.PYTHONPATH;
  delete env.CAPTION_FFMPEG;
  delete env.CAPTION_FFPROBE;
  Object.assign(env,tools,{CAPTION_MANAGED_RUNTIME:'1'});
}

async function checkVersion(invoke, version) {
  const {stdout}=await invoke(['-m','caption_workbench','--version']);
  if(stdout.trim()!==version) throw Error('字幕引擎版本 '+stdout.trim()+' 与桌面端 '+version+' 不匹配');
}

module.exports={componentPaths,configureWindowsRuntime,checkVersion};
