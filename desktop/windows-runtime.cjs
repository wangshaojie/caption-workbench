const {execFileSync} = require('node:child_process');
const {access} = require('node:fs/promises');
const {join, resolve} = require('node:path');
const {build} = require('./package.json');

function auditPython(...options) {
  const python=process.env.CAPTION_PYTHON || resolve(__dirname,'../.venv/Scripts/python.exe');
  const args=['-I','-B','-X','utf8',join(__dirname,'windows_runtime.py'),...options];
  execFileSync(python,args,{cwd:__dirname,windowsHide:true,stdio:'inherit',env:{
    ...process.env,HF_HUB_OFFLINE:'1',HF_HUB_DISABLE_TELEMETRY:'1'
  }});
}

async function checkConfig() {
  const {validateConfiguration}=require('app-builder-lib/out/util/config/config.js');
  for(const config of [build,require('./portable-zip.cjs')]) {
    await validateConfiguration(config,{isEnabled:false});
    for(const icon of [config.win.icon,config.nsis.installerIcon,config.nsis.uninstallerIcon]) {
      await access(resolve(__dirname,icon));
    }
    for(const file of [config.afterPack,config.afterAllArtifactBuild,config.nsis.include,...config.files,
        ...(config.extraFiles||[]).map(x=>x.from),...config.extraResources.map(x=>x.from)]) {
      if(!file.includes('*') && !file.startsWith('resources/')) await access(resolve(__dirname,file));
    }
  }
}

async function check() {
  await checkConfig();
  if(process.platform!=='win32' || process.arch!=='x64') throw Error('需要 Windows x64 环境');
  const folder=join(__dirname,'resources','whisper.cpp','win32-x64');
  for(const file of ['whisper-cli.exe','whisper.dll','ggml.dll','ggml-base.dll','ggml-cpu-x64.dll','LICENSE.txt'])
    await access(join(folder,file));
  console.log('两份轻量版 Windows 配置和 whisper.cpp 校验通过');
  auditPython();
  console.log('本地输入检查完成，未生成发布文件。');
}

// This hook is the only caller allowed to supply an output directory.
module.exports=async context=>{
  if(context.electronPlatformName!=='win32') return;
  auditPython('--output',join(context.appOutDir,'resources','runtime'));
};
module.exports.checkConfig=checkConfig;
if(require.main===module) {
  if(process.argv.length!==3 || !['--check','--prepare-vc'].includes(process.argv[2]))
    throw Error('请使用 npm run release:check 或 npm run prepare:vc');
  const action=process.argv[2]==='--prepare-vc' ? async()=>auditPython('--prepare-vc') : check;
  action().catch(error=>{console.error(error.message);process.exitCode=1});
}
