const { contextBridge, ipcRenderer, webUtils } = require('electron');
async function withModelProgress(progress,channel,...args) {
  const update=(_,received,total)=>progress(received,total);
  ipcRenderer.on('caption:model-progress',update);
  try {return await ipcRenderer.invoke(channel,...args)}
  finally {ipcRenderer.removeListener('caption:model-progress',update)}
}
contextBridge.exposeInMainWorld('caption', Object.freeze({
  choose: (kind, source) => ipcRenderer.invoke('caption:choose', kind, source),
  chooseMany: kind => ipcRenderer.invoke('caption:choose-many', kind),
  batchOutput: input => ipcRenderer.invoke('caption:batch-output', input),
  recent: () => ipcRenderer.invoke('caption:recent'),
  drop: file => ipcRenderer.invoke('caption:drop', webUtils.getPathForFile(file)),
  audioSignal: (token,track) => ipcRenderer.invoke('caption:audio-signal',token,track),
  reveal: token => ipcRenderer.invoke('caption:reveal', token),
  openVideo: token => ipcRenderer.invoke('caption:open-video', token),
  settings: input => ipcRenderer.invoke('caption:settings', input),
  languageModels: input => ipcRenderer.invoke('caption:language-models', input),
  testTranslation: (provider,target,draft,email)=>ipcRenderer.invoke('caption:test-translation',provider,target,draft,email),
  asrModels: engine => ipcRenderer.invoke('caption:models',engine),
  modelLocations: () => ipcRenderer.invoke('caption:model-locations'),
  openModelDirectory: engine => ipcRenderer.invoke('caption:open-model-directory',engine),
  openModelPage: (engine,name) => ipcRenderer.invoke('caption:open-model-page',engine,name),
  changeModelStorage: (token,migrate,progress)=>withModelProgress(progress,'caption:change-model-storage',token,migrate),
  downloadModel: (name,progress,engine,source)=>withModelProgress(progress,'caption:download-model',name,engine,source),
  runtime: ()=>ipcRenderer.invoke('caption:runtime','status'),
  installRuntime: (group,mirror,manual,progress)=>withModelProgress(progress,'caption:runtime',manual?'manual':'install',group,mirror),
  runtimeLinks: (group,mirror)=>ipcRenderer.invoke('caption:runtime','links',group,mirror),
  openRuntimeFolder: ()=>ipcRenderer.invoke('caption:runtime','open'),
  cancelDownload: () => ipcRenderer.invoke('caption:cancel-download'),
  cancelLanguage: () => ipcRenderer.invoke('caption:cancel-language'),
  cancelExport: () => ipcRenderer.invoke('caption:cancel-burn'),
  command: async (action,input,progress) => {
    const channel=action==='language'||action==='optimize'?'caption:language-progress':action==='burn'?'caption:video-progress':null;
    if(!channel||!progress) return ipcRenderer.invoke('caption:command',action,input);
    const update=(_,done,detail,batch,workers)=>progress(done,detail,batch,workers);
    ipcRenderer.on(channel,update);
    try {return await ipcRenderer.invoke('caption:command',action,input)}
    finally {ipcRenderer.removeListener(channel,update)}
  },
}));
