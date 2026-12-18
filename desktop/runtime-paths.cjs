const { join } = require('node:path');
const { existsSync } = require('node:fs');
const vcDlls=Object.keys(require('./vc-redist.json').files);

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

module.exports={configureWindowsRuntime,checkVersion};
