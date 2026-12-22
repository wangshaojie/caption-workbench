import { computed, nextTick, reactive, ref, watch } from 'vue'
import type { RuntimeInfo, RuntimeGroup, Mirror, ModelSource } from './bridge'
import { bridge, type AsrModel, type Engine, type ModelKind, type ModelLocations, type Cue, type Issue, type Job, type Project, type Revision, type Selection, type Service } from './bridge'

export const languages:Record<string,string> = {zh:'中文', en:'英语', ja:'日语', ko:'韩语', fr:'法语', de:'德语', es:'西班牙语', it:'意大利语', pt:'葡萄牙语', ru:'俄语', ar:'阿拉伯语', th:'泰语', vi:'越南语', id:'印尼语'}
export const models:Record<string,string> = {tiny:'Tiny · 最快', base:'Base · 轻量', small:'Small · 均衡', medium:'Medium · 精细', 'large-v3':'Large v3 · 高精度'}
export const baseStyle = {font:'Microsoft YaHei', size:52, color:'#ffffff', stroke:'#000000',
  outline:3, position:'bottom', margin:6, box:false, bold:true}
export const baseTranslationStyle = {...baseStyle, size:46, color:'#ffdf00', outline:4}
export type Output = 'burn'|'soft'|'file'
export type Theme = 'dark'|'light'
export type BilingualOrder = 'target-top'|'source-top'
export type SettingsPage = 'models'|'recognition'|'optimization'|'translation'|'style'|'export'|'appearance'|'cache'|'runtime'
export const correctionSpeeds={
  stable:'稳定 · 每批 6 条，逐批处理',
  balanced:'均衡 · 每批 10 条，最多 6 批并发',
  fast:'极速 · 每批 15 条，最多 8 批并发',
}
export interface Optimization { ai:boolean; clean:boolean; topic:string; terms:string; speed:keyof typeof correctionSpeeds }
const defaultOptimization:Optimization={ai:false,clean:true,topic:'',terms:'',speed:'balanced'}
export const translationSpeeds={
  stable:'稳定 · 每批 6 条，逐批处理',
  balanced:'均衡 · 每批 10 条，最多 6 批并发',
  fast:'极速 · 每批 14 条，最多 8 批并发',
}
// The old model field remembered the last dropdown choice. New profiles default
// to the balanced Small model on both engines.
export const engines:Engine[]=['faster-whisper','whisper.cpp']
export const translationModes={offline:'离线翻译（中英）',llm:'自定义大模型',online:'在线翻译（试用）'}
export type TranslationMode=keyof typeof translationModes
export const packs:Record<string,string>={zh_en:'中文 → 英语',en_zh:'英语 → 中文'}
export const packFor=(lang:string)=>lang==='en'?'zh_en':lang==='zh'?'en_zh':''
export const onlineNotice='将待译字幕逐句发送给 MyMemory，不上传音视频。匿名额度每天 5,000 字符，填写联系邮箱后为 50,000 字符。'
export const validOnlineEmail=(value:string)=>/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value) && value.length<=254
// Deep reasoning models spend most of the request on thinking, which makes a
// long subtitle job slow. The same service often hosts a lighter model.
const slowModels=['minimax-m3','minimax-m4']
export const slowModelHint=(model:string)=>slowModels.some(name=>model.toLowerCase().includes(name))
  ? '当前模型的深度思考会让字幕处理明显变慢。同一服务地址下通常还有更快模型，例如 DeepSeek-Flash。'
  : ''
export const modelKey=(engine:Engine)=>engine==='whisper.cpp'?'cppModel':'defaultModel'
const initial = {theme:'dark' as Theme, defaultModel:'small', cppModel:'small', engine:'faster-whisper' as Engine, device:'cpu', source:'', target:'en',
  translator:'' as TranslationMode|'',autoOnlineTarget:true, myMemoryEmail:'', translationSpeed:'balanced' as keyof typeof translationSpeeds,
  autoOptimize:true, optimization:{...defaultOptimization},
  output:'burn' as Output, softFormat:'mp4', fileFormat:'srt',
  stripPunctuation:false, bilingualOrder:'target-top' as BilingualOrder,
  style:{...baseStyle}, translationStyle:{...baseTranslationStyle}}
const modelDefaultFlag='caption-model-default-v2'
function preferences() {
  try {
    const raw = localStorage.getItem('caption-preferences')
    const saved = JSON.parse(raw || '{}')
    delete saved.model
    if(localStorage.getItem(modelDefaultFlag)!=='1') {
      // Old profiles stored the previous Tiny default as if the user had chosen it.
      if(saved.defaultModel==='tiny') saved.defaultModel='small'
      if(saved.cppModel==='tiny') saved.cppModel='small'
      localStorage.setItem(modelDefaultFlag,'1')
      if(raw) localStorage.setItem('caption-preferences',JSON.stringify(saved))
    }
    if(!engines.includes(saved.engine)) delete saved.engine
    if(!Object.hasOwn(translationModes,saved.translator)) delete saved.translator
    if(saved.theme!=='light' && saved.theme!=='dark') delete saved.theme
    if(saved.bilingualOrder!=='source-top' && saved.bilingualOrder!=='target-top') delete saved.bilingualOrder
    if(typeof saved.myMemoryEmail!=='string') delete saved.myMemoryEmail
    if(!Object.hasOwn(translationSpeeds,saved.translationSpeed)) delete saved.translationSpeed
    if(saved.optimization && !Object.hasOwn(correctionSpeeds,saved.optimization.speed)) delete saved.optimization.speed
    if(saved.autoOnlineTarget===undefined && saved.target && !['zh','en'].includes(saved.target)) saved.autoOnlineTarget=false
    return {...initial, ...saved, optimization:{...defaultOptimization,...saved.optimization}, style:{...baseStyle, ...saved.style},
      translationStyle:{...baseTranslationStyle, ...saved.translationStyle}} as typeof initial
  } catch { return {...initial} }
}
export const prefs = reactive(preferences())
watch(prefs, value => localStorage.setItem('caption-preferences', JSON.stringify(value)))
function applyTheme(theme:Theme) { document.documentElement.dataset.theme=theme }
watch(()=>prefs.theme, applyTheme, {immediate:true})
export const steps = ['import','recognize','style','export'] as const
export type Panel = typeof steps[number] | 'batch'
export type Modal = ''|'settings'|'tasks'|'qc'|'history'|'tools'|'edit'|'pending'|'import'|'optimize'
type FollowUp={lang:string;optimize:boolean;automatic?:boolean}
export const w = reactive({
  panel:'import' as Panel, modal:'' as Modal, busy:'', error:'', notice:'', translationError:'',
  settingsPage:'models' as SettingsPage, model:prefs[modelKey(prefs.engine)],
  catalogs:{'faster-whisper':{},'whisper.cpp':{},translation:{}} as Record<ModelKind,Record<string,AsrModel>>,
  configureLlm:false, detectedLanguage:'',
  locations:null as ModelLocations|null,
  media:null as Selection|null, project:null as Selection|null, state:null as Project|null,
  time:0, duration:0, hasVideo:false, audioTracks:0, selected:'', query:'', seek:null as null|{ms:number,play?:boolean,end?:number},
  reviewFilter:false,
  script:null as Selection|null, glossary:null as Selection|null, modelFolder:null as Selection|null, modelFile:null as Selection|null,
  engine:prefs.engine, audioTrack:0, allAudio:false, translate:false, resume:true, variant:'subtitles',
  service:{url:'',model:'',ready:false,persistent:false,hasKey:false} as Service,
  jobs:[] as Job[], issues:[] as Issue[], revisions:[] as Revision[], pendingLine:0,
  output:prefs.output, softFormat:prefs.softFormat, fileFormat:prefs.fileFormat, track:'source', skipPending:false,
  styleTrack:'source' as 'source'|'target',
  exported:null as Selection|null, checked:false,
  followUp:null as FollowUp|null,
})
export const audioSignal=ref<'none'|'checking'|'silent'|'audible'|'unknown'>('none')
export const canTranscribe=computed(()=>audioSignal.value==='audible'||audioSignal.value==='unknown')
watch([()=>w.media?.token,()=>w.audioTrack],async ([token,track],_,onCleanup)=>{
  let current=true
  onCleanup(()=>{current=false})
  if(!token || !w.audioTracks) {
    if(audioSignal.value==='checking') void bridge.audioSignal(null,0).catch(()=>{})
    audioSignal.value='none'
    return
  }
  audioSignal.value='checking'
  const result=await bridge.audioSignal(token,track).catch(()=>null)
  if(current) audioSignal.value=result===null?'unknown':result?'audible':'silent'
})
export const sourceNames = {builtin:'内置',download:'已下载',cache:'本地缓存',missing:'未下载',incomplete:'文件不完整或版本不符'}
export const modelSize=(bytes:number)=>bytes>=1e9?(bytes/1e9).toFixed(2)+' GB':Math.round(bytes/1e6)+' MB'
export const catalog=computed(()=>w.catalogs[w.engine])
// Existing profiles keep using their saved chat service until the user switches.
export const translator=computed<TranslationMode>({
  get:()=>prefs.translator||(w.service.ready?'llm':'online'),
  set:value=>{prefs.translator=value}
})
function normalizedSource(source:string) {
  const code=source.toLowerCase().split(/[-_]/)[0]
  if(['zh','cmn','yue','chinese'].includes(code)) return 'zh'
  return code==='en'?'en':source
}
export function onlineTarget(source:string,fallback:string) {
  const code=normalizedSource(source)
  return code==='en'?'zh':code==='zh'?'en':fallback
}
export const sourceLanguage=computed(()=>normalizedSource(prefs.source||w.state?.source_language||w.detectedLanguage))
const automatic=computed(()=>translator.value==='online' && prefs.autoOnlineTarget)
export const target=computed(()=>(automatic.value?onlineTarget(sourceLanguage.value,prefs.target):prefs.target).toLowerCase())
export const translationHint=computed(()=>{
  if(translator.value!=='llm' && prefs.source && prefs.source===target.value) return '原文和目标语言相同，请调整语言设置。'
  if(translator.value==='online') return (automatic.value?'中文译成英语，英语译成简体中文。':'')+onlineNotice
  if(translator.value==='llm') return w.service.ready?'将字幕和上下文发给 '+w.service.model+'，可能产生费用。':'请先配置自定义大模型。'
  const id=packFor(prefs.target)
  if(!id) return '离线翻译仅支持中文和英语。'
  return packs[id]+(w.catalogs.translation[id]?.ready?' · 翻译在本机完成。':' · 请先下载离线翻译包。')
})
export const available=(engine:Engine)=>Object.keys(models).filter(id=>w.catalogs[engine][id]?.ready)
export const readyModels=computed(()=>available(w.engine))
export const cpuOnly=computed(()=>w.engine==='whisper.cpp' && w.locations?.runtime==='builtin')
export const missingCli=computed(()=>w.engine==='whisper.cpp' && w.locations?.runtime==='missing')
export function selectDefault() {
  const id=prefs[modelKey(w.engine)]
  w.model=catalog.value[id]?.ready?id:readyModels.value[0]||id
}
watch(()=>w.engine,selectDefault,{flush:'sync'})
export async function refreshModels() {
  // Keep the directory controls available when a removable drive is offline.
  w.locations=await bridge.modelLocations()
  const [faster,cpp,translation]=await Promise.all([bridge.asrModels('faster-whisper'),bridge.asrModels('whisper.cpp'),bridge.asrModels('translation')])
  w.catalogs={'faster-whisper':faster,'whisper.cpp':cpp,translation}
  if(!catalog.value[w.model]?.ready) selectDefault()
}
export const runtimeInfo=ref<RuntimeInfo>()
export const runtimeNames={media:'FFmpeg 与 FFprobe',inference:'离线推理组件',asr:'faster-whisper 引擎'}
export const runtimeTask=reactive({group:'' as RuntimeGroup|'',received:0,total:0,failed:'' as RuntimeGroup|''})
export const waitingMedia=ref<Selection>()
export const runtimeFocus=ref<RuntimeGroup>()
export const componentMirror=ref<Mirror>((localStorage.getItem('component-mirror')||'auto') as Mirror)
export const modelSource=ref<ModelSource>((localStorage.getItem('model-source')||'auto') as ModelSource)
watch(componentMirror,value=>localStorage.setItem('component-mirror',value))
watch(modelSource,value=>localStorage.setItem('model-source',value))
watch(()=>w.modal,modal=>{
  if(modal!=='settings') {waitingMedia.value=undefined;runtimeFocus.value=undefined}
},{flush:'sync'})
let refreshing:Promise<RuntimeInfo>|undefined
export async function refreshRuntime() {
  const request=refreshing??=bridge.runtime().finally(()=>{refreshing=undefined})
  return runtimeInfo.value=await request
}
export function showRuntime(group:RuntimeGroup) {
  runtimeFocus.value=group
  showModal('settings','runtime')
}
async function requireComponent(group:RuntimeGroup) {
  const info=runtimeInfo.value||await refreshRuntime()
  if(info.groups[group].source==='missing') {
    showRuntime(group)
    throw Error('请先安装'+runtimeNames[group])
  }
}
export async function installComponent(group:RuntimeGroup,manual=false) {
  if(download.id||runtimeTask.group) throw Error('请等待当前下载完成')
  Object.assign(runtimeTask,{group,received:0,total:runtimeInfo.value?.groups[group].size||0,failed:''})
  try {
    const data=await bridge.installRuntime(group,componentMirror.value,manual,(received,total)=>{
      Object.assign(runtimeTask,{received,total})
    })
    if(!data) {
      await refreshRuntime()
      notify('已取消安装')
      return false
    }
    runtimeInfo.value=data
    if(data.groups[group].source==='missing') throw Error('未找到完整组件，请重试')
    notify(runtimeNames[group]+'已安装')
  } catch(error) {
    runtimeTask.failed=group
    await refreshRuntime().catch(()=>{})
    throw error
  } finally {runtimeTask.group=''}
  if(group==='media' && waitingMedia.value) {
    const item=waitingMedia.value
    w.modal=''
    await finishImport(item)
  }
  return true
}
export const needsEngine=computed(()=>w.engine==='faster-whisper' && runtimeInfo.value?.groups.asr.source==='missing')
export async function prepareRecognition() {
  const engine=w.engine, model=w.model
  if(needsEngine.value && !await installComponent('asr')) return
  if(!(engine==='whisper.cpp'?w.modelFile:w.modelFolder) && !catalog.value[model]?.ready)
    await downloadModel(engine,model)
  if(catalog.value[model]?.ready) notify('识别已就绪，可以生成字幕')
}
export const download=reactive({id:'', engine:'faster-whisper' as ModelKind, received:0, failed:'', error:''})
export async function downloadModel(engine:ModelKind,id:string) {
  if(download.id || w.catalogs[engine][id]?.ready) return
  Object.assign(download,{engine,id,received:0,failed:'',error:''})
  try {
    const done=await bridge.downloadModel(id,bytes=>download.received=bytes,engine,modelSource.value)
    if(!done) {notify('已取消下载');return}
    await refreshModels()
    if(!w.catalogs[engine][id]?.ready) throw Error('下载的模型不完整，请重试')
    notify((engine==='translation'?packs[id]+' 翻译包':engine+' · '+models[id])+' 下载完成')
  } catch(err) {
    download.failed=id
    download.error=errorMessage(err)
    if(w.modal!=='settings'||w.settingsPage!==(engine==='translation'?'translation':'models')) report(err)
  } finally {download.id=''}
}
export const cues = computed(() => [...(w.state?.cues || [])].sort((a,b)=>a.start_ms-b.start_ms))
// Prefix maxima keep earlier, overlapping captions visible during a seek.
const ends=computed(()=>{
  let end=0
  return cues.value.map(c=>end=Math.max(end,c.end_ms))
})
export function firstAfter(ms:number) {
  const rows=cues.value
  let lo=0,hi=rows.length
  while(lo<hi) {
    const mid=(lo+hi)>>>1
    if(rows[mid].start_ms<=ms) lo=mid+1
    else hi=mid
  }
  return lo
}
export const activeCues=computed(()=>{
  const ms=w.time,rows=cues.value,until=firstAfter(ms),maxEnd=ends.value
  let start=until
  while(start>0 && maxEnd[start-1]>ms) start--
  return rows.slice(start,until).filter(c=>ms<c.end_ms)
})
// The renderer and all export formats use the same Python text transformation.
export const subtitleText=(cue:Cue)=>prefs.stripPunctuation?cue.plain:cue
export const selected = computed(()=>w.state?.cues.find(c=>c.id===w.selected))
// Until translation succeeds, a new video can only display the source track.
let trackAfterTranslation='bilingual'
watch(target,()=>{
  w.translationError=''
  w.exported=null
  if(w.state?.cues.some(c=>!c.translations[target.value]?.trim())) w.track='source'
},{flush:'sync'})
watch([()=>prefs.target,()=>prefs.autoOnlineTarget],()=>{trackAfterTranslation='bilingual'})
export const missing = computed(()=>cues.value.filter(c=>!c.translations[target.value]?.trim()).length)
// A cue is waiting for a check when the target language is marked stale.
export function pendingFor(c:Cue, lang=target.value) {
  const p=c.pending
  if(!p) return false
  return p.translation.includes(lang)||p.dubbing.includes(lang)
}
export const reviewPending = computed(()=>cues.value.filter(c=>pendingFor(c)))
export const currentJob = ref<Job>()
export const generating = computed(()=>!!currentJob.value && !['failed','cancelled'].includes(currentJob.value.status))
export const locked = computed(()=>!!w.busy || generating.value)
export const format = computed(()=>w.output==='burn'?'mp4':w.output==='soft'?w.softFormat:w.fileFormat)
export function canGo(panel:Panel) {
  if(panel==='import'||panel==='batch') return true
  return panel==='recognize'?!!w.media:!!w.state
}
export const jobLabels:Record<string,string> = {queued:'排队中',running:'进行中',succeeded:'已完成',failed:'失败',cancelled:'已取消'}
export const stageLabels:Record<string,string> = {probe:'探测媒体',extract:'提取音频',transcribe:'语音识别',commit:'写入工程'}
export function clock(ms:number, precise=false) {
  const parts = [Math.floor(ms/3600000),Math.floor(ms/60000)%60,Math.floor(ms/1000)%60]
  return parts.slice(parts[0]?0:1).map(n=>String(n).padStart(2,'0')).join(':')+(precise?'.'+String(Math.floor(ms%1000)).padStart(3,'0'):'')
}
export function go(panel:Panel) {
  if(!canGo(panel)) return
  if(panel==='style' && w.track!=='bilingual') w.styleTrack=w.track==='target'?'target':'source'
  w.panel=panel
  w.exported=null
  w.error=w.notice=''
  nextTick(()=>document.querySelector<HTMLElement>('main')?.focus({preventScroll:true}))
}
let timer:number
export function notify(message:string) {
  clearTimeout(timer)
  w.notice=message
  timer=window.setTimeout(()=>{w.notice=''},4000)
}
const errorMessage=(err:unknown)=>String(err instanceof Error?err.message:err).replace(/^Error invoking remote method '[^']+': Error: /,'').trim()
export function report(err:unknown) { w.error=errorMessage(err) }
export async function run(fn:()=>Promise<unknown>, label='正在处理') {
  if(w.busy) return
  w.busy=label
  w.error=w.notice=''
  try { await fn() } catch (e) { report(e) } finally { w.busy='' }
}
const idleLanguageTask={active:false,stopping:false,correcting:false,done:0,total:0,retryBatch:0,workerLimit:0,started:0,estimatedEnd:0}
export const languageTask=reactive({...idleLanguageTask})
function resetLanguageTask(correcting=false) {
  Object.assign(languageTask,idleLanguageTask,{correcting})
}
export const videoExport=reactive({active:false,stopping:false,processedMs:0,totalMs:0,finishing:false,started:0,remainingMs:0})
export async function cancelExport() {
  if(!videoExport.active || videoExport.stopping) return
  videoExport.stopping=true
  try {await bridge.cancelExport()} catch(err){videoExport.stopping=false;report(err)}
}
function updateVideoExport(processedMs:number,finishing:boolean) {
  if(!videoExport.active) return
  const total=videoExport.totalMs
  const elapsed=performance.now()-videoExport.started
  videoExport.processedMs=total?Math.min(processedMs,total):processedMs
  videoExport.finishing=finishing
  videoExport.remainingMs=!finishing && total>processedMs && processedMs>0 && elapsed>=3000
    ? Math.ceil(elapsed*(total-processedMs)/processedMs/1000)*1000 : 0
}
export async function cancelLanguage() {
  languageTask.stopping=true
  try {await bridge.cancelLanguage()} catch(err){languageTask.stopping=false;report(err)}
}
export async function cmd<T>(name:string, args:Record<string,unknown>={}, allowed=[0]):Promise<T> {
  const update=name==='language'||(name==='optimize'&&args.ai)?(done:number,total:number,retryBatch=0,workerLimit=0)=>{
    const now=performance.now()
    if(!languageTask.active) languageTask.started=now
    // Count completed cues across all parallel requests, including time spent retrying.
    languageTask.estimatedEnd=languageTask.correcting && done>0 && done<total && !retryBatch && !workerLimit
      ? now+(now-languageTask.started)*(total-done)/done : 0
    languageTask.done=done
    languageTask.total=total
    languageTask.retryBatch=retryBatch
    languageTask.workerLimit=workerLimit
    languageTask.active=true
  }:name==='burn'?updateVideoExport:undefined
  const r=await bridge.command(name, {project:w.project?.token, ...args},update)
  if (!allowed.includes(r.code)) throw Error(r.error || '操作失败，请重试')
  return r.data as T
}
export function chooseAux(kind:'script'|'glossary'|'modelFolder'|'modelFile') {
  return run(async()=>{
    const f=await bridge.choose(kind==='modelFile'?'model':kind)
    if(f) w[kind]=f
  })
}
export function select(c:Cue, play=false) {
  w.selected=c.id
  w.time=c.start_ms
  w.seek={ms:c.start_ms,play,end:c.end_ms}
}
function reset() {
  w.followUp=null
  w.detectedLanguage=''
  w.project=null
  w.state=null
  w.issues=[]
  w.revisions=[]
  w.pendingLine=0
  w.seek=null
  review.changes=[]
  w.selected=w.query=''
  w.reviewFilter=false
  currentJob.value=undefined
  pending=null
  w.translationError=''
  w.checked=w.skipPending=false
  w.exported=null
  w.track='source'
  w.styleTrack='source'
}
export async function refresh() {
  const data=await cmd<Project>('show')
  w.state=data
  w.exported=null
  w.checked=false
  if(!selected.value) w.selected=cues.value[0]?.id || ''
}
// A reloaded window no longer has the original IPC tokens. Keep only intent,
// never an API key, subtitle text or an executable command.
function rememberFollowUp(todo:FollowUp|null) {
  if(!w.project) return
  const key='caption-followup:'+w.project.name
  if(todo && (todo.optimize||todo.lang))
    localStorage.setItem(key,JSON.stringify({optimize:todo.optimize,lang:todo.lang,automatic:todo.automatic}))
  else localStorage.removeItem(key)
}
function readFollowUp(project:Selection,data:Project):FollowUp|null {
  try {
    const todo=JSON.parse(localStorage.getItem('caption-followup:'+project.name)||'null')
    if(!todo || typeof todo.lang!=='string') return null
    const optimize=todo.optimize===true && data.revision===1
    const requested=todo.automatic && todo.lang ? onlineTarget(data.source_language||'',todo.lang) : todo.lang
    const lang=requested && data.cues.some(c=>!c.locked&&!c.translations[requested]?.trim())?requested:''
    return optimize||lang?{optimize,lang,automatic:todo.automatic===true}:null
  } catch {return null}
}
export function dismissFollowUp() {
  rememberFollowUp(null)
  w.followUp=null
}
async function continueGeneration(todo:FollowUp) {
  if(todo.optimize && cues.value.length && await autoOptimize()==='stopped') {
    // Never start another paid request after the user has stopped correction.
    w.followUp=todo.lang?{...todo,optimize:false}:null
    rememberFollowUp(w.followUp)
    return
  }
  if(!todo.lang) {rememberFollowUp(null);return}
  rememberFollowUp({optimize:false,lang:target.value,automatic:automatic.value})
  await language('translate',false,'subtitles',target.value,true)
}
export function resumeFollowUp() {
  return run(async()=>{
    const todo=w.followUp
    if(!todo) return
    if(todo.lang) {
      await checkTranslation(translator.value,todo.lang)
      if(translator.value==='online') prefs.autoOnlineTarget=!!todo.automatic
      if(!automatic.value) prefs.target=todo.lang
      w.translate=true
    }
    w.followUp=null
    try {await continueGeneration(todo)}
    catch(err) {
      if(w.state && w.project) w.followUp=readFollowUp(w.project,w.state)
      throw err
    }
  })
}
async function enter(project:Selection, generation?:FollowUp) {
  const data=await cmd<Project>('show',{project:project.token,media:w.media?.token})
  if(data.media_matches===false) {
    w.media=null
    w.hasVideo=false
    w.audioTracks=0
    w.time=w.duration=0
  }
  reset()
  w.project=project
  w.state=data
  // An imported SRT may already have translations but no ASR metadata.
  // Restore its display track without making opening an old project depend on detection.
  if(!generation && automatic.value && !sourceLanguage.value && data.cues.some(c=>c.translations.zh||c.translations.en)) {
    w.detectedLanguage=await detectSource().catch(()=>'')
  }
  if(data.media && w.media) w.audioTrack=data.audio_track??0
  if(cues.value.length && !missing.value) w.track='bilingual'
  if(!generation) {
    w.output=w.hasVideo?prefs.output:'file'
    trackAfterTranslation='bilingual'
    w.followUp=readFollowUp(project,data)
  }
  if(cues.value.length) select(cues.value[0])
  go('style')
  if(generation) await continueGeneration(generation)
  if(data.pending.length) notify('有 '+data.pending.length+' 行待校对，请打开质检')
}
export function openProject(type:'project'|'subtitles'|'script',recent?:string) {
  return run(async()=>{
    const f=type==='project' && recent ? await bridge.choose('recentProject',recent) : await bridge.choose(type)
    if(!f) return
    let project=f
    if(type!=='project') {
      const words=type==='script'?await bridge.choose('words'):null
      if(type==='script' && !words) return
      const out=await bridge.choose('newProject', f.token)
      if(!out) return
      await cmd(words?'align':'import',{input:f.token,words:words?.token,project:out.token})
      project=out
    }
    w.modal=''
    await enter(project)
    if(w.state?.media_matches===false) notify('当前视频与工程不匹配，已解除关联。请载入原视频。')
    else if(!w.state?.pending.length) notify(type==='project'?'工程已打开':'工程已导入')
  })
}
export function startNextVideo() {
  if(locked.value || !w.exported) return
  trackAfterTranslation=!missing.value && format.value!=='json'?w.track:'bilingual'
  reset()
  w.media=w.script=null
  w.hasVideo=false
  w.time=w.duration=w.audioTrack=w.audioTracks=0
  go('import')
}
export function dropMedia(e:DragEvent) {
  if(locked.value) return
  const files=e.dataTransfer?.files
  if(!files?.length) return report('请一次拖入一个视频或音频文件')
  if(files.length>1) return void dropBatch(e)
  void importMedia({file:files[0]})
}
export function importMedia({file}:{file?:File}={}) {
  if(locked.value) return
  return run(async()=>{
    const f=file?await bridge.drop(file):await bridge.choose('media')
    if(!f) return
    const info=runtimeInfo.value||await refreshRuntime()
    if(info.groups.media.source==='missing') {
      waitingMedia.value=f
      showRuntime('media')
      return
    }
    await finishImport(f)
  },'正在读取媒体')
}
async function finishImport(f:Selection) {
    const info=await cmd<{duration_ms:number;has_audio:boolean;has_video:boolean;streams:{codec_type:string}[]}>('probe',{media:f.token})
    if(!info.has_video&&!info.has_audio) throw Error('文件中没有可用的音频或视频轨道')
    if(w.media && w.state && !confirm('更换媒体将关闭当前字幕工程。已保存的工程仍可重新打开。继续吗？')) return
    const tracks=info.streams.filter(s=>s.codec_type==='audio').length
    let audioTrack=0
    if(!w.media && w.state?.media) {
      const link=await cmd<{matches:boolean;audio_track:number}>('media-link',{media:f.token})
      if(link.audio_track<tracks) audioTrack=link.audio_track
      if(!link.matches) {
        if(!confirm('所选文件与原视频路径或内容不一致。确认将当前字幕工程重新关联到「'+f.name+'」吗？')) return
        await cmd('media-link',{media:f.token,bind:true,audioTrack})
        await refresh()
      }
    }
    // An empty home page already holds the initial or carried-over settings.
    if(w.media || w.state) {
      trackAfterTranslation='bilingual'
      selectDefault()
      w.output=prefs.output
      w.fileFormat=prefs.fileFormat
      w.softFormat=prefs.softFormat
    }
    if(w.media) {
      reset()
      w.script=null
    }
    w.time=0
    w.duration=info.duration_ms||0
    w.media=f
    w.hasVideo=info.has_video
    w.audioTrack=audioTrack
    w.audioTracks=tracks
    if(!w.hasVideo) w.output='file'
    w.exported=null
    if(w.state) {
      if(selected.value) select(selected.value)
      go('style')
    } else go('recognize')
}
export async function qc(maxCps?:number, translated=false) {
  w.issues=await cmd<Issue[]>('qc',{duration:w.duration||undefined,lang:translated?target.value:'',
    glossary:translated?w.glossary?.token:undefined,maxCps},[0,2])
  w.checked=true
}
export function showModal(name:Modal, page:SettingsPage='models') {
  w.configureLlm=false
  if(name==='settings') w.settingsPage=page
  w.error=w.notice=''
  w.modal=name
  if(name==='history') void run(async()=>{w.revisions=await cmd<Revision[]>('history')})
  if(name==='tasks') {jobPage.index=0;void poll(true)}
}
export function openLlmSettings() {
  showModal('settings','translation')
  w.configureLlm=true
}
export function languageError(err:unknown) {
  // A failed batch can follow several progress lines from the CLI.
  const message=String(err instanceof Error?err.message:err).trim().split(/\r?\n/).pop()?.replace(/^错误：/,'') || ''
  const status=message.match(/^语言服务请求失败（HTTP (\d+)）$/)?.[1]
  if(!status) return message || '语言服务请求失败，请稍后重试'
  const hints:Record<string,string>={
    400:'服务拒绝了请求，请检查模型和接口是否兼容',
    401:'身份验证失败，请检查 API 密钥是否正确或已过期',
    403:'服务拒绝访问，请检查密钥权限、模型授权和账户状态',
    404:'未找到接口或模型，请检查服务地址和模型名称',
    408:'请求超时，请稍后重试',
    422:'服务无法处理本批字幕，请核对字幕内容或模型接口',
    429:'服务限制了请求，未说明具体原因。请检查账户额度或稍后重试'
  }
  const hint=hints[status] || (Number(status)>=500?'语言服务暂时不可用，请稍后重试':'请求失败，请检查服务配置')
  return hint+'（HTTP '+status+'）'
}
export function retryTranslation() {
  return run(()=>language('translate',false,'subtitles',target.value,true))
}
async function detectSource() {
  return (await cmd<{language:string}>('detect-language')).language
}
async function checkTranslation(provider:TranslationMode,lang:string) {
  if(provider==='llm') {
    if(!w.service.ready) {
      openLlmSettings()
      throw Error('请先配置自定义大模型，或选择其他翻译方式')
    }
    return
  }
  if(prefs.source && prefs.source===lang) throw Error('原文和目标语言相同，请调整语言设置')
  if(provider!=='offline') return
  await requireComponent('inference')
  const id=packFor(lang)
  if(!id || (prefs.source && !['zh','en'].includes(prefs.source))) throw Error('离线翻译仅支持中文和英语互译')
  w.catalogs.translation=await bridge.asrModels('translation')
  if(!w.catalogs.translation[id]?.ready) {
    showModal('settings','translation')
    throw Error('请先下载「'+packs[id]+'」离线翻译包')
  }
}
export async function language(mode:'translate'|'correct', only=false, variant='subtitles', lang=target.value, resume=w.resume, ids?:string[]) {
  const translating=mode==='translate' && variant==='subtitles'
  const provider=translating?translator.value:'llm'
  // A batch of chosen lines is a targeted run: its failures must be reported.
  const targeted=only||!!ids?.length
  let translationFailure=''
  w.busy=mode==='correct'?'正在校正字幕':'正在翻译字幕'
  try {
    if(provider==='online' && automatic.value && !sourceLanguage.value) {
      w.detectedLanguage=await detectSource()
      lang=target.value
      if(!targeted && !w.modal) rememberFollowUp({optimize:false,lang,automatic:true})
    }
    await checkTranslation(provider,lang)
    resetLanguageTask(mode==='correct')
    await cmd('language',{mode,id:only?w.selected:undefined,ids,lang,variant,provider,source:provider==='online'?sourceLanguage.value:prefs.source,
      onlineEmail:provider==='online'?prefs.myMemoryEmail:undefined,
      glossary:provider==='llm'?w.glossary?.token:undefined,
      speed:provider==='llm'?prefs.translationSpeed:undefined,
      resume:mode==='translate'&&!targeted&&resume})
  } catch(err) {
    const message=languageTask.stopping?'已停止翻译，已完成的译文会保留。可以继续补齐缺失译文。':languageError(err)
    if(translating && !targeted && !w.modal) {
      translationFailure=message
      w.track='source'
      return
    }
    if(languageTask.stopping){notify(message);return}
    throw Error((mode==='correct'?'校正失败。':'翻译失败。')+message)
  } finally {
    resetLanguageTask()
    await refresh()
    // The alert count depends on the translations saved before the failure.
    if(translationFailure) w.translationError=translationFailure
    // Keep the recognized text available for review even if translation fails.
    if(w.panel==='recognize') go('style')
  }
  if(translating && (!targeted || !missing.value)) w.translationError=''
  if(translating && !missing.value) {
    dismissFollowUp()
    w.track=trackAfterTranslation
    if(w.track==='target') w.styleTrack='target'
    trackAfterTranslation='bilingual'
  }
  notify(mode==='correct'?'校正完成':variant==='dubbing'?'配音稿已生成':missing.value?'仍有 '+missing.value+' 条缺少译文':'翻译完成')
}
// Re-run the translation of every cue the project still marks as unreviewed.
export async function retranslatePending() {
  const lang=target.value
  const ids=reviewPending.value.map(c=>c.id)
  if(!ids.length){notify('没有待复核的字幕');return}
  await language('translate',false,'subtitles',lang,false,ids)
  // A changed translation invalidates the spoken script, so rebuild that too.
  const dubbing=(w.state?.cues||[])
    .filter(c=>ids.includes(c.id)&&(c.pending?.dubbing||[]).includes(lang)).map(c=>c.id)
  if(dubbing.length) await language('translate',false,'dubbing',lang,false,dubbing)
  notify('已重新翻译 '+ids.length+' 条待复核字幕')
}
export function termMap(text:string) {
  const map:Record<string,string>=Object.create(null)
  const seen=new Set<string>()
  for(const [i,row] of text.split(/\r?\n/).entries()) {
    if(!row.trim()) continue
    const parts=row.split(/->|→|=>/).map(v=>v.trim())
    if(parts.length>2||parts.some(v=>!v||v.length>80||v.includes('-->'))||seen.has(parts[0].toLowerCase()))
      throw Error('请检查第 '+(i+1)+' 行术语，每行填写一个名字或一组不重复的「误写 → 正写」')
    map[parts[0]]=parts.at(-1)!
    seen.add(parts[0].toLowerCase())
  }
  if(seen.size>60) throw Error('最多填写 60 个术语，请保留常用词')
  return map
}
function recognitionPrompt(options:Optimization) {
  const parts=[options.topic.trim(),...new Set(Object.values(termMap(options.terms)))].filter(Boolean)
  let text=''
  for(const part of parts) {
    const next=text?text+'，'+part:part
    if(next.length>200) break
    text=next
  }
  return text
}
interface Suggestion {id:string;text:string;warning:string}
interface Proposal {
  revision:number;changes:Suggestion[]
  partial?:{completed:number;total:number;reason:string}
}
function partialMessage(partial:NonNullable<Proposal['partial']>) {
  return '已检查 '+partial.completed+' / '+partial.total+' 条，未完成的字幕保留原文。'+languageError(partial.reason)
}
export const review=reactive({
  options:{...defaultOptimization}, only:false, glossary:null as Selection|null,
  revision:0, changes:[] as (Suggestion & {checked:boolean; original:Cue})[]
})
export function openOptimization({only=false,useService=false}={}) {
  const target=selected.value
  Object.assign(review,{only:only&&!!target&&!target.locked,revision:0,changes:[],glossary:useService?w.glossary:null,
    options:{...prefs.optimization,ai:useService||prefs.optimization.ai}})
  showModal('optimize')
}
async function proposeOptimization({ai,clean,terms,topic,speed}:Optimization, only=false, glossary:Selection|null=null) {
  if(ai&&!w.service.ready) throw Error('请先配置自定义大模型，或选择本地整理')
  if(only&&(!selected.value||selected.value.locked)) throw Error('请先选择未锁定的字幕')
  w.busy=ai?'正在用 AI 校正字幕':'正在本地整理字幕'
  resetLanguageTask(ai)
  try {
    const result=await cmd<Proposal>('optimize',{ai,glossary:glossary?.token,
      data:{clean,topic,speed,terms:termMap(terms),only:only?w.selected:undefined}})
    if(!languageTask.stopping) return result
  } catch(e) {
    if(!languageTask.stopping) throw Error('优化未完成，原文已保留。'+languageError(e))
  } finally {
    resetLanguageTask()
  }
  notify('已停止校正，原文已保留')
  return null
}
async function applyOptimization(revision:number, selectedChanges:Suggestion[]) {
  if(!selectedChanges.length) return
  const changes=Object.fromEntries(selectedChanges.map(c=>[c.id,c.text]))
  await cmd('optimize',{apply:true,data:{revision,changes}})
  await refresh()
  notify('已优化 '+selectedChanges.length+' 条字幕，可在「历史」恢复')
}
async function autoOptimize() {
  // Apply only validated, unflagged suggestions before starting translation.
  const result=await proposeOptimization(prefs.optimization).catch(report)
  if(result===null) return 'stopped'
  if(!result) return
  const accepted=result.changes.filter(c=>!c.warning)
  await applyOptimization(result.revision,accepted)
  const skipped=result.changes.length-accepted.length
  if(result.partial) report('已更新 '+accepted.length+' 条字幕。'+(skipped?'另有 '+skipped+' 条需核对。':'')+partialMessage(result.partial))
  else if(skipped) notify('已优化 '+accepted.length+' 条字幕，另有 '+skipped+' 条需核对，已保留原文')
  else if(!accepted.length) notify('字幕已生成，无需修改')
}
export async function previewOptimization() {
  const result=await proposeOptimization(review.options,review.only,review.glossary)
  if(!result) return
  if(w.state?.revision!==result.revision) throw Error('工程已变更，请重新打开后再优化')
  const lookup=new Map(cues.value.map(c=>[c.id,c]))
  review.revision=result.revision
  review.changes=result.changes.map(item=>({...item,checked:!item.warning,original:lookup.get(item.id)!}))
  if(result.partial) {
    report(partialMessage(result.partial))
    return
  }
  if(!review.changes.length) {
    w.modal=''
    notify('未发现需要修改的未锁定字幕')
  }
}
export async function finishOptimization() {
  await applyOptimization(review.revision,review.changes.filter(c=>c.checked))
  w.modal=''
}

export type BatchStatus='pending'|'active'|'done'|'failed'|'cancelled'
export type BatchPhase='probe'|'recognize'|'optimize'|'translate'|'export'
export interface BatchStage {key:BatchPhase;label:string}
export interface BatchItem {
  id:number; media:Selection; name:string; status:BatchStatus; stage:string; progress:number;
  detail:string; message:string; warning:string; jobId?:string; project?:Selection; output?:Selection;
  durationMs:number; optimized:number; risky:number; lang:string;
  phase:BatchPhase|''; done:BatchPhase[]; plan:BatchStage[]
}
export const batch=reactive({
  items:[] as BatchItem[], folder:null as Selection|null,
  output:prefs.output as Output, softFormat:prefs.softFormat, fileFormat:prefs.fileFormat,
  track:'source' as 'source'|'target'|'bilingual', stripPunctuation:prefs.stripPunctuation,
  translate:false, optimize:true, optimization:{...prefs.optimization} as Optimization,
  overwrite:false, running:false, stopping:false, current:0, stage:'', summary:'', error:'',
})
let batchSeq=0, batchConfigured=false
const batchDelay=(ms:number)=>new Promise<void>(resolve=>setTimeout(resolve,ms))
function batchCall<T>(name:string,args:Record<string,unknown>={},progress?:((a:number,b:number,c?:number,d?:number)=>void)|((a:number,b:boolean)=>void)):Promise<T>{
  return bridge.command(name,args,progress as any).then(result=>{
    if(result.code!==0) throw Error(result.error||'操作失败，请重试')
    return result.data as T
  })
}
export const batchFormat=computed(()=>batch.output==='burn'?'mp4':batch.output==='soft'?batch.softFormat:batch.fileFormat)
export const batchProblem=computed(()=>{
  if(!batch.items.length) return '请先添加视频'
  if(!batch.folder) return '请选择输出文件夹'
  if(batch.optimize) {
    if(batch.optimization.ai && !w.service.ready) return '请先配置 AI 校正所用的自定义大模型，或改用本地整理'
    try { termMap(batch.optimization.terms) } catch(err) { return errorMessage(err) }
  }
  if(batch.translate) {
    if(translator.value==='llm' && !w.service.ready) return '请先配置翻译所用的自定义大模型，或关闭翻译字幕'
    if(translator.value==='offline') {
      if(!packFor(prefs.target) || (prefs.source && !['zh','en'].includes(prefs.source)))
        return '离线翻译仅支持中文和英语互译'
      if(!w.catalogs.translation[packFor(prefs.target)]?.ready) return '请先下载离线翻译包，或更换翻译方式'
    }
  }
  if(batch.track!=='source' && !batch.translate) return '导出译文或双语前请先开启翻译字幕'
  return ''
})
watch(()=>batch.translate,value=>{ if(!value && batch.track!=='source') batch.track='source' })
watch(()=>batch.track,value=>{ if(value!=='source' && !batch.translate) batch.translate=true })
export function batchPlanStages():BatchStage[] {
  const stages:BatchStage[]=[{key:'probe',label:'读取素材'},{key:'recognize',label:'识别语音'}]
  if(batch.optimize) stages.push({key:'optimize',label:batch.optimization.ai?'AI 校正':'文本优化'})
  if(batch.translate) stages.push({key:'translate',label:'翻译字幕'})
  stages.push({key:'export',label:batch.output==='file'?`导出 ${batch.fileFormat.toUpperCase()}`
    :batch.output==='soft'?`写入 ${batch.softFormat.toUpperCase()}`:'压制视频'})
  return stages
}
export function openBatch() {
  if(!batchConfigured && !batch.running) {
    batchConfigured=true
    Object.assign(batch,{
      output:prefs.output, softFormat:prefs.softFormat, fileFormat:prefs.fileFormat,
      track:'source', stripPunctuation:prefs.stripPunctuation, translate:false,
      optimize:true, optimization:{...prefs.optimization}, overwrite:false,
    })
  }
  go('batch')
  void refreshModels().catch(report)
  void refreshRuntime().catch(report)
}
export function closeBatch() {
  if(batch.running) return
  go('import')
}
export function addBatchMedia(list:Selection[]) {
  let added=0
  for(const media of list) {
    if(!media) continue
    batch.items.push({id:++batchSeq,media,name:media.name,status:'pending',stage:'等待处理',progress:0,
      detail:'',message:'',warning:'',durationMs:0,optimized:0,risky:0,lang:'',phase:'',done:[],plan:[]})
    added++
  }
  if(added) { batch.summary=''; batch.error='' }
  return added
}
export async function chooseBatchFiles() {
  try {
    const files=await bridge.chooseMany('media')
    if(files?.length) addBatchMedia(files)
  } catch(err) { report(err) }
}
export async function dropBatch(e:DragEvent) {
  if(locked.value || batch.running) return
  const files=e.dataTransfer?.files
  if(!files?.length) return
  try {
    const list:Selection[]=[]
    for(const file of Array.from(files)) list.push(await bridge.drop(file))
    addBatchMedia(list)
    if(w.panel!=='batch') openBatch()
  } catch(err) { report(err) }
}
export function removeBatchItem(id:number) {
  if(batch.running) return
  const index=batch.items.findIndex(item=>item.id===id)
  if(index>=0) batch.items.splice(index,1)
}
export function clearBatch() {
  if(batch.running) return
  batch.items=[]
  batch.summary=batch.error=''
}
export async function chooseBatchFolder() {
  try {
    const folder=await bridge.choose('batchFolder')
    if(folder) batch.folder=folder
  } catch(err) { report(err) }
}
export async function cancelBatch() {
  if(!batch.running || batch.stopping) return
  batch.stopping=true
  const item=batch.items.find(item=>item.id===batch.current)
  if(item?.jobId) void batchCall('jobs-cancel',{id:item.jobId}).catch(()=>{})
  if(batch.stage==='optimize'||batch.stage==='translate') void bridge.cancelLanguage().catch(()=>{})
  else if(batch.stage==='export') void bridge.cancelExport().catch(()=>{})
}
interface BatchProposal {revision:number;changes:Suggestion[];partial?:{completed:number;total:number;reason:string}}
function batchOptimize(item:BatchItem,projectToken:string) {
  const options=batch.optimization
  return batchCall<BatchProposal>('optimize',{project:projectToken,ai:options.ai,glossary:w.glossary?.token,
    data:{clean:options.clean,topic:options.topic,speed:options.speed,terms:termMap(options.terms)}},
    options.ai?((done:number,total:number)=>{ item.progress=total?Math.min(1,done/total):0 }):undefined)
}
export async function startBatch() {
  if(batch.running) return
  batch.error=''
  try {
    if(batchProblem.value) throw Error(batchProblem.value)
    if(!batch.items.some(item=>item.status!=='done')) throw Error('所有视频都已处理完成')
    await Promise.all([refreshModels(),refreshRuntime()])
    if(batchProblem.value) throw Error(batchProblem.value)
    const info=runtimeInfo.value
    if(!info) throw Error('无法检查本机运行环境，请稍后重试')
    if(info.groups.media.source==='missing') throw Error('请先安装 FFmpeg 与 FFprobe')
    const cpp=w.engine==='whisper.cpp'
    if(!cpp && info.groups.asr.source==='missing') throw Error('请先安装 faster-whisper 引擎')
    if(missingCli.value) throw Error('未找到 whisper-cli，请检查引擎安装')
    const custom=cpp?w.modelFile:w.modelFolder
    if(!custom && !catalog.value[w.model]?.ready) throw Error('请先在「设置 → 识别模型」下载所选模型')
    if(batch.translate && translator.value==='offline' && !w.catalogs.translation[packFor(prefs.target)]?.ready)
      throw Error('请先下载离线翻译包，或更换翻译方式')
  } catch(err) { batch.error=errorMessage(err); return }
  batch.running=true; batch.stopping=false; batch.summary=''; batch.error=''
  let stopped=false, failed=0, completedNow=0
  const reserved=batch.items.map(item=>item.output?.name).filter((name):name is string=>!!name)
  try {
    for(const item of batch.items) {
      if(item.status==='done') continue
      if(batch.stopping) { stopped=true; break }
      Object.assign(item,{status:'active' as BatchStatus,stage:'探测媒体',progress:0,detail:'',message:'',warning:'',
        optimized:0,risky:0,output:undefined,jobId:undefined,lang:'',phase:'probe' as BatchPhase|'',done:[] as BatchPhase[],
        plan:batchPlanStages()})
      batch.current=item.id; batch.stage='probe'
      try {
        const info=await batchCall<{duration_ms:number;has_video:boolean;has_audio:boolean}>('probe',{media:item.media.token})
        item.durationMs=info.duration_ms||0
        if(!info.has_audio) throw Error('没有可用的音轨，无法识别')
        if(batch.output!=='file' && !info.has_video) throw Error('该文件没有画面，不能导出带字幕视频')
        item.done.push('probe')
        if(batch.stopping) { item.status='cancelled'; item.stage='已取消'; item.phase=''; stopped=true; break }
        const project=await bridge.choose('autoProject',item.media.token)
        if(!project) throw Error('无法创建字幕工程')
        item.project=project
        item.phase='recognize'
        item.stage='排队识别'; item.progress=0; batch.stage='recognize'
        const job=await batchCall<Job>('jobs-add',{project:project.token,media:item.media.token,
          model:w.model,prompt:recognitionPrompt(batch.optimization),language:prefs.source,
          device:cpuOnly.value?'cpu':prefs.device,engine:w.engine,modelFile:w.modelFile?.token,
          modelDir:w.modelFolder?.token,audioTrack:0})
        item.jobId=job.id
        let state=job, cancelSent=false
        while(!['succeeded','failed','cancelled'].includes(state.status)) {
          await batchDelay(600)
          if(batch.stopping && !cancelSent) { cancelSent=true; try { await batchCall('jobs-cancel',{id:job.id}) } catch {} }
          state=await batchCall<Job>('jobs-get',{id:job.id})
          if(state.status==='queued') { item.stage='排队识别'; item.progress=0 }
          else if(state.status==='running') {
            const step=state.steps?.find(step=>step.status==='running')
            item.stage=batch.stopping?'正在取消':stageLabels[step?.name||'']||'识别语音'
            item.progress=typeof state.progress==='number'?Math.max(0,Math.min(1,state.progress)):0
          }
        }
        item.jobId=undefined
        if(state.status==='cancelled' || batch.stopping) { item.status='cancelled'; item.stage='已取消'; stopped=true; break }
        if(state.status!=='succeeded') throw Error(state.error||'识别失败')
        item.progress=1
        const data=await batchCall<Project>('show',{project:project.token,media:item.media.token})
        if(data.media_matches===false) throw Error('工程与视频不匹配，请重新处理')
        item.done.push('recognize')
        const sourceLanguageCode=prefs.source||data.source_language||''
        if(batch.optimize) {
          if(data.cues?.length) {
            item.phase='optimize'
            item.stage=batch.optimization.ai?'AI 校正字幕':'本地整理字幕'; item.progress=0; batch.stage='optimize'
            const result=await batchOptimize(item,project.token)
            if(batch.stopping) { item.status='cancelled'; item.stage='已取消'; stopped=true; break }
            const changes=result.changes||[]
            item.optimized=changes.length
            item.risky=changes.filter(change=>!!change.warning).length
            if(changes.length) await batchCall('optimize',{project:project.token,apply:true,
              data:{revision:result.revision,changes:Object.fromEntries(changes.map(change=>[change.id,change.text]))}})
            if(result.partial) item.warning=partialMessage(result.partial)
            item.progress=1
          }
          item.done.push('optimize')
        }
        let lang=''
        if(batch.translate) {
          item.phase='translate'
          item.stage=translator.value==='llm'?'AI 翻译字幕':translator.value==='offline'?'离线翻译字幕':'在线翻译字幕'
          item.progress=0; batch.stage='translate'
          const source=normalizedSource(sourceLanguageCode)
          lang=translator.value==='online' && prefs.autoOnlineTarget?onlineTarget(source,prefs.target):prefs.target
          if(!lang) throw Error('请选择有效的目标语言')
          item.lang=lang
          await batchCall('language',{project:project.token,mode:'translate',lang,variant:'subtitles',
            provider:translator.value,source:translator.value==='online'?source:prefs.source,
            onlineEmail:translator.value==='online'?prefs.myMemoryEmail:undefined,
            glossary:translator.value==='llm'?w.glossary?.token:undefined,
            speed:translator.value==='llm'?prefs.translationSpeed:undefined,resume:false},
            (done:number,total:number)=>{ item.progress=total?Math.min(1,done/total):0 })
          item.progress=1
          if(batch.stopping) { item.status='cancelled'; item.stage='已取消'; stopped=true; break }
          item.done.push('translate')
        }
        const ext=batchFormat.value
        const stem=item.name.replace(/\.[^.]+$/,'')||item.name
        item.phase='export'
        item.stage='准备导出'; item.progress=0; batch.stage='export'
        const out=await bridge.batchOutput({folder:batch.folder!.token,stem,ext,overwrite:batch.overwrite,reserved})
        reserved.push(out.name)
        const track=batch.output==='file'&&ext==='json'?'source':batch.track
        const exportLang=track==='source'?'':lang||prefs.target
        const style=track==='bilingual'?{source:prefs.style,target:prefs.translationStyle,order:prefs.bilingualOrder}
          :track==='target'?prefs.translationStyle:prefs.style
        if(batch.output==='file') {
          item.stage=`导出 ${ext.toUpperCase()}`
          await batchCall('export',{project:project.token,output:out.token,stripPunctuation:batch.stripPunctuation,
            lang:exportLang,bilingual:track==='bilingual',style:ext==='ass'?JSON.stringify(style):undefined,allowPending:false})
        } else {
          item.stage=batch.output==='soft'?'写入字幕轨':'压制字幕'
          await batchCall('burn',{project:project.token,media:item.media.token,output:out.token,
            stripPunctuation:batch.stripPunctuation,audioTrack:0,allAudio:false,
            lang:exportLang,bilingual:track==='bilingual',soft:batch.output==='soft',
            style:batch.output==='burn'?JSON.stringify(style):undefined,allowPending:false},
            (first:number,second:boolean)=>{ item.progress=item.durationMs?Math.min(1,first/item.durationMs):0; if(second) item.stage='正在完成写入' })
        }
        item.done.push('export'); item.phase=''
        item.progress=1; item.output=out; item.status='done'; item.stage='已完成'
        const notes:string[]=[]
        if(batch.optimize) notes.push(item.optimized?`优化 ${item.optimized} 条${item.risky?`（含 ${item.risky} 条高风险）`:''}`:'无需优化')
        if(batch.translate) notes.push('已翻译 '+lang.toUpperCase())
        notes.push('已导出 '+out.name)
        item.message=notes.join(' · ')
        completedNow++
      } catch(err) {
        if(batch.stopping) { item.status='cancelled'; item.stage='已取消'; stopped=true }
        else { item.status='failed'; item.stage='失败'; item.detail=errorMessage(err); failed++ }
        if(item.jobId) {
          const id=item.jobId; item.jobId=undefined
          try { await batchCall('jobs-cancel',{id}) } catch {}
        }
      }
    }
  } finally {
    batch.running=false; batch.stopping=false; batch.current=0; batch.stage=''
  }
  const total=batch.items.length
  const done=batch.items.filter(item=>item.status==='done').length
  batch.summary=stopped?`已停止处理：已完成 ${done} / ${total} 个`+(failed?`，失败 ${failed} 个`:'')
    :failed?`处理完成：成功 ${done} 个，失败 ${failed} 个`:`全部完成：共 ${done} 个视频`
  if(completedNow) {
    window.dispatchEvent(new Event('caption-batch-updated'))
    notify('批量处理完成：已处理 '+completedNow+' 个视频')
  }
}
let pending: (FollowUp & {id:string;project:Selection;range:boolean})|null=null
export async function generate(range?:{start:number;end:number}) {
  if(!w.media || !canTranscribe.value || generating.value) return
  const cpp=w.engine==='whisper.cpp'
  if(!cpp) await requireComponent('asr')
  await requireComponent('media')
  if(prefs.autoOptimize && !range && prefs.optimization.ai && !w.service.ready) {
    openLlmSettings()
    throw Error('请先配置 AI 校正所用的自定义大模型，或改用本地整理')
  }
  if(w.translate && !range) await checkTranslation(translator.value,target.value)
  await refreshModels()
  if(missingCli.value || (!(cpp?w.modelFile:w.modelFolder) && !catalog.value[w.model]?.ready)) {
    showModal('settings')
    throw Error(missingCli.value?'未找到 whisper-cli，请检查引擎安装':'未找到可用模型，请手动下载或在高级设置中选择本地模型')
  }
  if(range && !(range.start>=0 && range.end>range.start && range.end<=w.duration)) throw Error('请检查重识别时间范围')
  const project=range?w.project:await bridge.choose('autoProject',w.media.token)
  if(!project) return
  const job=await cmd<Job>('jobs-add',{project:project.token,media:w.media.token,script:range?undefined:w.script?.token,
    model:w.model, prompt:recognitionPrompt(prefs.optimization), language:prefs.source, device:cpuOnly.value?'cpu':prefs.device,engine:w.engine,modelFile:w.modelFile?.token,
    modelDir:w.modelFolder?.token,audioTrack:w.audioTrack,...range})
  if(!range) reset()
  w.project=project
  pending={id:job.id,project,lang:w.translate&&!range?target.value:'',automatic:w.translate&&!range&&automatic.value,
    range:!!range,optimize:prefs.autoOptimize&&!range}
  if(!range) rememberFollowUp(pending)
  currentJob.value=job
  go('recognize')
  w.modal=''
}
let polling=false
export const jobPage=reactive({index:0,more:false})
export function turnJobPage(delta:number) {
  if(polling || w.busy) return
  jobPage.index=Math.max(0,jobPage.index+delta)
  void poll(true)
}
function updateCurrentJob(job:Job) {
  if(job.id!==currentJob.value?.id) return
  if(job.status!=='cancelled') {
    currentJob.value=job
    return
  }
  if(pending?.id===job.id) {
    if(!pending.range) {
      rememberFollowUp(null)
      w.project=null
    }
    pending=null
  }
  currentJob.value=undefined
  notify('已取消识别。再次生成字幕将使用当前设置。')
}
export async function poll(force=false) {
  const listing=w.modal==='tasks'
  if(polling || w.busy || (!force&&!generating.value&&!listing)) return
  polling=true
  try {
    const id=currentJob.value?.id
    let active:Job|undefined
    if(listing) {
      const list=await cmd<Job[]>('jobs-list',{offset:jobPage.index*20})
      if(w.busy || w.modal!=='tasks') return
      jobPage.more=list.length>20
      w.jobs=list.slice(0,20)
      active=w.jobs.find(j=>j.id===id)
    }
    if(!id) return
    if(!active && generating.value) active=await cmd<Job>('jobs-get',{id})
    if(!active || w.busy || id!==currentJob.value?.id) return
    updateCurrentJob(active)
    if(!pending || active.id!==pending.id || active.status!=='succeeded') return
    const finished=pending
    pending=null
    currentJob.value=undefined
    if(w.modal==='tasks') w.modal=''
    await run(async()=>{
      if(finished.range) { await refresh();go('style') }
      else await enter(finished.project,finished)
      if(!finished.lang && !finished.optimize && !w.state?.pending.length) notify('字幕已生成，可校对文字和调整样式')
    })
  } catch(e) { report(e) } finally { polling=false }
}
export function jobAction(j:Job, action:'cancel'|'retry'|'run', fromStep?:string) {
  return run(async()=>{
    if(action==='cancel') {
      const result=await cmd<Job>('jobs-cancel',{id:j.id})
      Object.assign(j,result)
      updateCurrentJob(result)
      return
    }
    if(j.cancel_requested || j.status==='cancelled') return
    await requireComponent('media')
    if(j.payload?.engine!=='whisper.cpp') await requireComponent('asr')
    await cmd('jobs-'+action,{id:j.id,fromStep})
    j.status='queued'
    updateCurrentJob(j)
  })
}
export const exportMissing=computed(()=>prefs.stripPunctuation
  ? cues.value.filter(c=>c.plain.source && !c.translations[target.value]?.trim()).length : missing.value)
export const exportProblem=computed(()=>{
  if(!w.state) return '请先生成或导入字幕'
  if(format.value==='json') return ''
  if(!cues.value.length) return '请先为字幕校对时间'
  if(w.output!=='file' && !w.hasVideo) return '请先导入视频，或选择仅导出字幕文件'
  if(w.state.pending.length&&!w.skipPending) return '请先质检或勾选省略待校对行'
  if(w.track!=='source' && exportMissing.value) return '缺少 '+exportMissing.value+' 条译文，请先翻译或选择原文'
  if(prefs.stripPunctuation && !cues.value.some(c=>
    (w.track!=='target' && c.plain.source) || (w.track!=='source' && c.plain.translations[target.value])))
    return '去除标点后没有可导出的字幕，请关闭「去除标点」或补充字幕文字'
  return ''
})
export async function exportFile() {
  if(exportProblem.value) throw Error(exportProblem.value)
  if(w.output!=='file') await requireComponent('media')
  const ext=format.value
  const out=await bridge.choose('export-'+ext,w.media?.token||w.project?.token)
  if(!out) return
  const video=w.output!=='file'
  w.busy=video?'正在导出视频':'正在导出字幕'
  const track=ext==='json'?'source':w.track
  const style=track==='bilingual'?{source:prefs.style, target:prefs.translationStyle, order:prefs.bilingualOrder}
    :track==='target'?prefs.translationStyle:prefs.style
  if(video) Object.assign(videoExport,{active:true,stopping:false,processedMs:0,totalMs:w.duration,finishing:false,started:performance.now(),remainingMs:0})
  try {
    await cmd(video?'burn':'export',{media:w.media?.token,output:out.token,stripPunctuation:prefs.stripPunctuation,
      audioTrack:w.audioTrack,allAudio:w.allAudio&&w.audioTracks>1,
      lang:track==='source'?'':target.value,bilingual:track==='bilingual',soft:w.output==='soft',
      style:w.output==='burn'||ext==='ass'?JSON.stringify(style):undefined,allowPending:w.skipPending})
    w.exported=out
  } catch(err) {
    if(video && videoExport.stopping && errorMessage(err).includes('媒体任务已取消')) notify('已取消视频导出，工程已保留')
    else throw err
  } finally {
    videoExport.active=videoExport.stopping=false
  }
}
