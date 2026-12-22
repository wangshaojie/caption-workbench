<script setup lang="ts">
import { reactive, ref, onMounted, watch } from 'vue'
import { version as appVersion } from '../package.json'
import { AudioLines, Boxes, Captions, FileVideo, Languages, ListChecks, LoaderCircle, Palette, SpellCheck, ChevronDown } from 'lucide-vue-next'
import OptimizationFields from './OptimizationFields.vue'
import { bridge, type Engine, type StorageChange } from './bridge'
import { w, prefs, languages, locked, models, available, modelSize, modelKey, selectDefault, refreshModels, report, run, showModal, notify, download, termMap } from './workbench'
import LanguageServiceFields from './LanguageServiceFields.vue'
import ModelManager from './ModelManager.vue'
import TranslationModels from './TranslationModels.vue'
import TranslationTest from './TranslationTest.vue'
import { translator, translationModes, onlineNotice, onlineTarget, validOnlineEmail, target, translationSpeeds, slowModelHint } from './workbench'
import TargetLanguage from './TargetLanguage.vue'
import StyleControls from './StyleControls.vue'
import { HardDrive } from 'lucide-vue-next'
import CacheSettings from './CacheSettings.vue'
import RuntimeSettings from './RuntimeSettings.vue'
import { runtimeTask, runtimeNames, runtimeInfo, refreshRuntime } from './workbench'
import { Cpu } from 'lucide-vue-next'
const cacheSettings=ref<InstanceType<typeof CacheSettings>>()
const cacheVisited=ref(w.settingsPage==='cache')
watch(()=>w.settingsPage,id=>{if(id==='cache') cacheVisited.value=true})
defineEmits<{close:[]}>()
const sections=[
  {id:'models',name:'识别模型',icon:Boxes},
  {id:'runtime',name:'运行环境',icon:Cpu},
  {id:'recognition',name:'语音识别',icon:AudioLines},
  {id:'optimization',name:'文本优化',icon:SpellCheck},
  {id:'translation',name:'翻译服务',icon:Languages},
  {id:'style',name:'字幕样式',icon:Captions},
  {id:'export',name:'导出设置',icon:FileVideo},
  {id:'appearance',name:'外观',icon:Palette},
  {id:'cache',name:'存储与缓存',icon:HardDrive},
] as const
const content=ref<HTMLElement>()
const track=ref<'source'|'target'>('source')
const service=reactive({url:w.service.url,model:w.service.model,key:'',clear:false})
const options=reactive({...prefs,translator:translator.value,optimization:{...prefs.optimization},style:{...prefs.style},translationStyle:{...prefs.translationStyle}})
const editLlm=ref(w.configureLlm)
const tab=ref<Engine>(download.id&&download.engine!=='translation'?download.engine:w.engine)
const storage=ref<StorageChange|null>(null)
const migration=reactive({active:false,bytes:0,total:0})
function setDefault(engine:Engine,id:string) {
  options.engine=engine
  options[modelKey(engine)]=id
}
function chooseAvailable() {
  const key=modelKey(options.engine)
  if(!w.catalogs[options.engine][options[key]]?.ready) options[key]=available(options.engine)[0]||'small'
}
onMounted(async()=>{
  if(!runtimeInfo.value) void refreshRuntime().catch(report)
  try {
    await refreshModels()
    chooseAvailable()
  } catch(err) {report(err)}
})
watch(()=>w.settingsPage,()=>{if(content.value) content.value.scrollTop=0})
async function saveSettings() {
  options.myMemoryEmail=options.myMemoryEmail.trim()
  if(options.myMemoryEmail && !validOnlineEmail(options.myMemoryEmail)) {
    w.settingsPage='translation'
    throw Error('请填写有效的 MyMemory 联系邮箱，或留空使用匿名额度')
  }
  try {termMap(options.optimization.terms)}
  catch(err) {w.settingsPage='optimization';throw err}
  if(service.key||service.clear||service.url!==w.service.url||service.model!==w.service.model) {
    try {w.service=await bridge.settings({...service})}
    catch(err) {w.settingsPage='translation';editLlm.value=true;throw err}
  }
  let message='设置已保存'
  try {await cacheSettings.value?.save()}
  catch(err) {w.settingsPage='cache';throw err}
  if(storage.value) {
    const {token,migrate}=storage.value
    const copying=storage.value.path===w.locations?.root
    Object.assign(migration,{active:true,bytes:0,total:0})
    try {
      const copied=await bridge.changeModelStorage(token,migrate,(bytes,total)=>{
        migration.bytes=bytes
        migration.total=total
      })
      if(copied===null) {
        notify('已取消迁移，继续使用原目录。已完成的副本保留在新目录。')
        return
      }
      storage.value=null
      download.failed=download.error=''
      await refreshModels()
      chooseAvailable()
      message=copying?'已复制 '+copied+' 个模型，原文件已保留':
        copied?'模型目录已切换，已复制 '+copied+' 个模型，原文件已保留':'模型目录已切换'
    } catch(err) {
      w.settingsPage='models'
      throw err
    } finally {migration.active=false}
  }
  const changeModel=prefs.engine!==options.engine||prefs.defaultModel!==options.defaultModel||prefs.cppModel!==options.cppModel
  const previousTarget=target.value
  if(prefs.output!==options.output && (w.hasVideo || (!w.media && !w.state))) w.output=options.output
  if(prefs.fileFormat!==options.fileFormat) w.fileFormat=options.fileFormat
  if(prefs.softFormat!==options.softFormat) w.softFormat=options.softFormat
  if(prefs.target!==options.target || prefs.stripPunctuation!==options.stripPunctuation || prefs.bilingualOrder!==options.bilingualOrder || JSON.stringify([prefs.style,prefs.translationStyle])!==
    JSON.stringify([options.style,options.translationStyle])) w.exported=null
  Object.assign(prefs,options)
  if(target.value!==previousTarget) {w.track='source';w.exported=null}
  if(changeModel) {
    w.engine=options.engine
    w[w.engine==='whisper.cpp'?'modelFile':'modelFolder']=null
    selectDefault()
  }
  w.modal=''
  notify(message)
}
</script>
<template>
  <form class="settings-layout" novalidate @submit.prevent="run(saveSettings,'正在保存设置')">
    <nav aria-label="设置分类">
      <button type="button" v-for="section in sections" :key="section.id" :disabled="locked"
        :aria-current="w.settingsPage===section.id?'page':undefined" @click="w.settingsPage=section.id">
        <component :is="section.icon"/>{{section.name}}
        <LoaderCircle v-if="download.id&&section.id===(download.engine==='translation'?'translation':'models')" class="spin"/>
      </button>
    </nav>
    <section ref="content" class="settings-page">
      <fieldset :disabled="locked">
        <div v-if="cacheVisited" v-show="w.settingsPage==='cache'"><CacheSettings ref="cacheSettings"/></div>
        <RuntimeSettings v-if="w.settingsPage==='runtime'"/>
        <ModelManager v-if="w.settingsPage==='models'" v-model:tab="tab" v-model:storage="storage" :defaults="options" @choose="setDefault"/>
        <template v-if="w.settingsPage==='recognition'">
          <h2>语音识别</h2>
          <label class="field">默认识别引擎<select v-model="options.engine" @change="tab=options.engine;chooseAvailable()">
            <option value="faster-whisper">faster-whisper · CTranslate2</option>
            <option value="whisper.cpp">whisper.cpp · GGML</option>
          </select></label>
          <div class="row">
            <label class="field">默认模型<select v-model="options[modelKey(options.engine)]" :disabled="!available(options.engine).length">
              <option v-if="!available(options.engine).length" :value="options[modelKey(options.engine)]">暂无可用模型</option>
              <option v-for="id in available(options.engine)" :value="id">{{models[id]}}</option>
            </select></label>
            <button type="button" class="link" @click="tab=options.engine;w.settingsPage='models'">管理模型</button>
          </div>
          <label class="field">视频语言<select v-model="options.source">
            <option value="">自动检测</option>
            <option v-for="(name,id) in languages" :value="id">{{name}}</option>
          </select></label>
          <p>中文识别结果会自动转为简体。每次生成前也可单独选择视频语言。</p>
          <label class="field">运行设备<select v-if="options.engine==='whisper.cpp' && w.locations?.runtime==='builtin'" disabled><option>CPU · 内置 whisper-cli</option></select><select v-else v-model="options.device">
            <option value="cpu">CPU · 兼容模式</option><option value="cuda">CUDA · NVIDIA 显卡</option>
          </select></label>
          <p v-if="options.engine==='whisper.cpp' && w.locations?.runtime==='builtin'">内置 whisper.cpp 使用 CPU，其他引擎的设备偏好会保留。</p>
          <p v-else>选择 CUDA 前，请确认电脑支持 NVIDIA GPU 加速并已安装所需运行库。</p>
          <button type="button" class="link tasks" @click="showModal('tasks')"><ListChecks/>任务记录与恢复</button>
        </template>
        <template v-if="w.settingsPage==='optimization'">
          <h2>文本优化</h2>
          <OptimizationFields :options="options.optimization" defaults @service="editLlm=true;w.settingsPage='translation'"/>
        </template>
        <div v-show="w.settingsPage==='translation'">
          <h2>翻译服务</h2>
          <p class="translation-guide" v-if="options.translator==='online'">中英互译推荐<b>离线翻译</b>，不限量；术语表或其他语言用<b>自定义大模型</b>；在线翻译免配置，适合试用。</p>
          <div class="tabs translators" role="group" aria-label="默认翻译方式">
            <button v-for="(label,id) in translationModes" :key="id" type="button" :aria-pressed="options.translator===id"
              @click="options.translator=id;editLlm=false;w.error=''">{{label}}</button>
          </div>
          <label class="field target-language">翻译目标语言<TargetLanguage v-model="options.target"
            v-model:automatic="options.autoOnlineTarget" :provider="options.translator" :source="options.source"/></label>
          <div v-if="options.translator==='online'" class="online">
            <b>MyMemory · 无需账号和 API 密钥</b>
            <p v-if="options.autoOnlineTarget">识别后自动切换方向，中文译成英语，英语译成简体中文。其他语言默认译成{{languages[options.target]||options.target}}。</p>
            <p>{{onlineNotice}}私密内容建议用离线翻译。</p>
            <label class="field online-email">联系邮箱（可选）<input v-model.trim="options.myMemoryEmail" type="email" inputmode="email" autocomplete="email" maxlength="254" spellcheck="false" placeholder="留空使用匿名额度"></label>
            <p class="hint">邮箱会随翻译请求发送给 MyMemory，请填写自己的邮箱，可将每日额度提高到 50,000 字符。</p>
            <TranslationTest provider="online" :email="options.myMemoryEmail" :target="options.autoOnlineTarget?onlineTarget(options.source,options.target):options.target"/>
          </div>
          <TranslationModels v-else-if="options.translator==='offline'" :target="options.target" :pending="!!storage" @select="options.target=$event"/>
          <TranslationTest v-if="options.translator==='offline'&&runtimeInfo?.groups.inference.source!=='missing'" provider="offline" :target="options.target"/>
          <div class="extra-service" v-if="options.translator!=='llm'">
            <p>AI 校正、术语表和配音稿需单独配置大模型。</p>
            <button type="button" class="link" :aria-expanded="editLlm" @click="editLlm=!editLlm">
              {{w.service.ready?'大模型设置 · '+w.service.model:'配置大模型'}}<ChevronDown :class="{up:editLlm}"/>
            </button>
          </div>
          <div v-if="options.translator==='llm'||editLlm">
            <LanguageServiceFields :service="service"/>
            <TranslationTest provider="llm" :target="options.target" :service="service" :secondary="options.translator!=='llm'"/>
            <label class="field">翻译速度<select v-model="options.translationSpeed" aria-label="翻译速度">
              <option v-for="(label,id) in translationSpeeds" :key="id" :value="id">{{label}}</option>
            </select></label>
            <p class="hint">并发请求会同时发送给服务商。遇到限流会自动减少并发并等待重试。</p>
            <p class="hint" v-if="slowModelHint(w.service.model)">{{slowModelHint(w.service.model)}}</p>
            <p class="hint">翻译时会向所选服务商发送字幕和上下文，可能产生费用。</p>
            <p>{{w.service.persistent?'服务设置使用系统加密保存在本机。':'系统加密不可用，服务设置仅在本次运行有效。'}}更换地址需重新填写密钥。</p>
          </div>
        </div>
        <StyleControls v-if="w.settingsPage==='style'" v-model:track="track" :styles="options" :disabled="locked"/>
        <template v-if="w.settingsPage==='export'">
          <h2>导出设置</h2>
          <label class="field">默认导出方式<select v-model="options.output">
            <option value="burn">压制字幕到视频 · MP4</option>
            <option value="soft">添加可切换字幕轨</option>
            <option value="file">仅导出字幕文件</option>
          </select></label>
          <label class="field">可切换字幕轨的视频格式<select v-model="options.softFormat">
            <option value="mp4">MP4</option><option value="mkv">MKV</option>
          </select></label>
          <label class="field">单独导出的字幕格式<select v-model="options.fileFormat">
            <option value="srt">SRT · 通用字幕</option><option value="vtt">VTT · 网页字幕</option>
            <option value="ass">ASS · 保留样式</option><option value="json">JSON · 全部轨道</option>
          </select></label>
          <p>导出时仍可更改。只有音频或字幕的工程将默认导出字幕文件。</p>
        </template>
        <template v-if="w.settingsPage==='appearance'">
          <h2>外观</h2>
          <p>选择界面主题，保存设置后生效。</p>
          <div class="theme-options" role="radiogroup" aria-label="界面主题">
            <label class="theme-option" :class="{chosen:options.theme==='dark'}">
              <input type="radio" name="theme" value="dark" v-model="options.theme">
              <span class="theme-preview dark" aria-hidden="true"><i></i><i></i><i></i></span>
              <span class="theme-text"><b>暗金</b><small>深色背景，金色强调（默认）</small></span>
            </label>
            <label class="theme-option" :class="{chosen:options.theme==='light'}">
              <input type="radio" name="theme" value="light" v-model="options.theme">
              <span class="theme-preview light" aria-hidden="true"><i></i><i></i><i></i></span>
              <span class="theme-text"><b>暖白浅色</b><small>暖白背景，青绿强调</small></span>
            </label>
          </div>
        </template>
      </fieldset>
    </section>
    <p class="app-version">当前版本 <span>v{{ appVersion }}</span></p>
    <div class="actions">
      <template v-if="runtimeTask.group">
        <div class="progress" role="status">
          <p>{{runtimeNames[runtimeTask.group]}} · {{runtimeTask.total&&runtimeTask.received===runtimeTask.total?'正在校验和安装':modelSize(runtimeTask.received)+' / '+modelSize(runtimeTask.total)}}</p>
          <progress aria-label="组件安装进度" :value="runtimeTask.received" :max="runtimeTask.total||1"/>
        </div>
        <button type="button" @click="bridge.cancelDownload().catch(report)">取消安装</button>
      </template>
      <template v-else-if="migration.active">
        <div class="progress" role="status">
          <p>{{migration.total?'正在复制和校验模型 · '+modelSize(migration.bytes)+' / '+modelSize(migration.total):'正在检查模型目录…'}}</p>
          <progress v-if="migration.total" aria-label="迁移进度" :max="migration.total" :value="migration.bytes"/>
        </div>
        <button type="button" v-if="storage?.migrate" @click="bridge.cancelDownload().catch(report)">取消迁移</button>
      </template>
      <template v-else>
        <p v-if="w.busy&&w.busy!=='正在处理'" role="status">{{w.busy}}…</p>
        <p v-else-if="storage">保存后切换模型目录</p>
        <button type="button" class="outline" :disabled="locked" @click="$emit('close')">取消</button>
        <button type="submit" class="primary" :disabled="locked">保存设置</button>
      </template>
    </div>
  </form>
</template>
<style scoped>
:global(dialog.preferences){width:min(830px,94vw)}
:global(dialog.preferences .dialog-content){padding:0;display:flex;overflow:hidden}
.settings-layout{width:100%;height:min(594px,80vh);display:grid;grid-template-columns:174px minmax(0,1fr);grid-template-rows:minmax(0,1fr) auto}
nav,.app-version{background:var(--well);border-right:1px solid var(--line)}
nav{padding:16px 10px;display:flex;flex-direction:column;gap:4px;overflow:auto}
.app-version{display:flex;align-items:center;justify-content:center;gap:.6em;border-top:1px solid var(--line)}
.app-version span{font-family:var(--mono);color:var(--text);user-select:all}
nav button{min-height:40px;width:100%;padding:8px 14px;color:var(--text);gap:.8em;justify-content:flex-start}
nav button svg{color:var(--muted)}
nav button[aria-current]{background:var(--hover);color:var(--ink)}
nav button[aria-current] svg{color:var(--accent)}
nav .spin{margin-left:auto;width:1em}
.settings-page{overflow:auto;padding:20px 26px;scrollbar-gutter:stable}
.settings-page :deep(h2){font-size:16px}
.settings-page .field{margin:1.1em 0;display:grid;align-items:center;grid-template-columns:11em minmax(0,1fr)}
.settings-page .target-language{grid-template-columns:7em minmax(0,1fr);margin-bottom:.85em}
.settings-page .row .field{margin:0}
.settings-page .hint{margin-top:.5em}
.settings-page .translators{margin:.65em 0 1.3em}
.translation-guide{margin:.25em 0 .15em;line-height:1.6}
.translation-guide b{color:var(--text);font-weight:600}
.online{padding-top:1.35em;border-top:1px solid var(--line)}
.online p{margin-top:.45em}
.extra-service{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;border-top:1px solid var(--line);margin-top:1.5em;padding-top:1em;gap:.3em}
.extra-service button{max-width:100%;overflow-wrap:anywhere}
.settings-page :deep(.punctuation){margin:.5em 0 0}
.settings-page :deep(.styles){gap:.5em}
.settings-page :deep(.presets button){height:3.2em}
.settings-page :deep(.styles .segments){margin:0}
.settings-page :deep(.styles .presets){margin-block:.15em}
.tasks{margin-top:1.5em}
.theme-options{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:14px}
.theme-option{display:flex;align-items:center;gap:12px;padding:12px;border:1px solid var(--line);border-radius:10px;background:var(--well);cursor:pointer;white-space:normal;text-align:left;justify-content:flex-start}
.theme-option:hover{border-color:var(--accent)}
.theme-option.chosen{border-color:var(--accent);background:var(--tint-soft)}
.theme-option input{flex:none;margin:0}
.theme-preview{width:58px;height:44px;flex:none;border-radius:7px;border:1px solid var(--line);padding:6px;display:flex;flex-direction:column;gap:4px;overflow:hidden}
.theme-preview i{display:block;height:6px;border-radius:3px;flex:none}
.theme-preview.dark{background:#14161b;border-color:#2a2d35}
.theme-preview.dark i:nth-child(1){background:#ffc35e;width:55%}
.theme-preview.dark i:nth-child(2){background:#e8e2d7;width:85%}
.theme-preview.dark i:nth-child(3){background:#2a2d35;width:70%}
.theme-preview.light{background:#fbf9f4;border-color:#d8d1c4}
.theme-preview.light i:nth-child(1){background:#2b7a78;width:55%}
.theme-preview.light i:nth-child(2){background:#34423f;width:85%}
.theme-preview.light i:nth-child(3){background:#d8d1c4;width:70%}
.theme-text{display:flex;flex-direction:column;gap:2px;min-width:0}
.theme-text b{font-weight:600;color:var(--ink)}
.theme-text small{margin:0;font-size:12px}
.actions{border-top:1px solid var(--line);display:flex;align-items:center;justify-content:flex-end;gap:.8em;padding:12px 26px}
.actions button{min-width:6em;min-height:36px}
.actions p,.progress{margin-right:auto}
.progress{flex:1}
@media(max-height:750px){
  .settings-page{padding:14px 22px}
  .actions{padding:10px 22px}
}
@media(max-width:700px){
  .settings-layout{grid-template-columns:128px minmax(0,1fr)}
  nav button{padding:6px}
  .settings-page .field{display:flex;align-items:stretch}
}
</style>
