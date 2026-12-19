<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { translator, translationModes, translationHint, canTranscribe, sourceLanguage } from './workbench'
import TargetLanguage from './TargetLanguage.vue'
import { AudioLines, Languages, SlidersHorizontal, ChevronDown, X, ListChecks, Settings, CircleCheck, SpellCheck } from 'lucide-vue-next'
import { w, prefs, models, languages, locked, generating, currentJob, stageLabels, clock, generate, chooseAux, language, jobAction, go, run, showModal, report, readyModels, refreshModels, sourceNames, download, catalog, cpuOnly, missingCli } from './workbench'
import { runtimeInfo,needsEngine,prepareRecognition,runtimeTask,modelSize,showRuntime } from './workbench'
import { bridge } from './bridge'
const expanded=ref(false)
const customKind=computed(()=>w.engine==='whisper.cpp'?'modelFile':'modelFolder')
const custom=computed(()=>w[customKind.value])
const model=computed(()=>catalog.value[w.model])
const missingModel=computed(()=>!custom.value && model.value && !model.value.ready)
const setupSize=computed(()=>(needsEngine.value?runtimeInfo.value?.groups.asr.size||0:0)+(missingModel.value?model.value.size:0))
const setupLabel=computed(()=>{
  if(!missingModel.value) return '安装引擎'
  return (needsEngine.value?'安装引擎和 ':'下载 ')+models[w.model].split(' · ')[0]+' 模型'
})
const installing=computed(()=>{
  if(w.busy!=='正在准备识别') return
  if(runtimeTask.group) return {label:'正在安装引擎',done:runtimeTask.received,total:runtimeTask.total}
  if(download.id) return {label:'正在下载模型',done:download.received,total:model.value?.size||0}
})
const progress=computed(()=>Math.round(100*Number(currentJob.value?.progress||0)))
const stage=computed(()=>currentJob.value?.steps?.find(s=>s.status==='running')?.name||'')
const transcribe=computed(()=>currentJob.value?.steps?.find(s=>s.name==='transcribe'))
const audioProgress=computed(()=>transcribe.value?.status==='running'?Number(transcribe.value.progress||0):0)
const tick=ref(Date.now())
const startedAt=ref(0)
const etaAt=ref(0)
let sampleJob=''
let samples:{t:number;p:number}[]=[]
let timer:number
function resetTracker() {
  sampleJob=''
  samples=[]
  startedAt.value=0
  etaAt.value=0
}
onMounted(()=>{
  timer=window.setInterval(()=>{tick.value=Date.now()},1000)
  void refreshModels().catch(report)
})
onUnmounted(()=>window.clearInterval(timer))
// Estimate the remaining wall time from observed audio-timeline progress.
watch(()=>[currentJob.value?.id,transcribe.value?.status,transcribe.value?.progress] as const,([id,status,p])=>{
  if(!id||status!=='running') { resetTracker(); return }
  if(sampleJob!==id) { resetTracker(); sampleJob=id; startedAt.value=Date.now() }
  const value=Number(p||0)
  if(value<=0) return
  const now=Date.now()
  const last=samples.at(-1)
  if(last && value<=last.p+1e-6) return
  samples.push({t:now,p:value})
  while(samples.length>2 && now-samples[0].t>20000) samples.shift()
  const first=samples[0], end=samples.at(-1)!
  if(end.p>first.p && end.t-first.t>=3000) {
    const rate=(end.p-first.p)/((end.t-first.t)/1000)
    etaAt.value=Date.now()+((1-end.p)/rate)*1000
  }
},{flush:'sync',immediate:true})
const totalMs=computed(()=>{
  const payload=currentJob.value?.payload
  const start=Number(payload?.start_ms), end=Number(payload?.end_ms)
  if(Number.isFinite(start)&&Number.isFinite(end)&&end>start) return end-start
  return w.duration||0
})
const processedMs=computed(()=>Math.max(0,Math.min(totalMs.value,audioProgress.value*totalMs.value)))
const remainingMs=computed(()=>etaAt.value?Math.max(0,Math.ceil((etaAt.value-tick.value)/1000)*1000):0)
const progressText=computed(()=>{
  if(stage.value!=='transcribe') return ''
  const elapsed=startedAt.value?Math.max(0,tick.value-startedAt.value):0
  if(audioProgress.value<=0) return '正在加载模型或识别语音…'+(elapsed?' 已用时 '+clock(elapsed):'')
  const parts=[totalMs.value>0
    ?'已处理音频 '+clock(processedMs.value)+' / '+clock(totalMs.value)
    :'已处理音频 '+Math.round(audioProgress.value*100)+'%']
  parts.push(etaAt.value?(remainingMs.value>0?'预计剩余 '+clock(remainingMs.value):'即将完成'):'已用时 '+clock(elapsed))
  return '正在识别语音 · '+parts.join(' · ')
})
</script>
<template>
  <div class="pane">
    <h2>字幕识别</h2>
    <div class="job" v-if="currentJob">
      <div class="between"><b>{{stageLabels[stage]||({failed:'识别失败',cancelled:'已取消'} as Record<string,string>)[currentJob.status]||'准备识别'}}</b>{{progress}}%</div>
      <progress max="100" :value="progress"/>
      <p v-if="stage==='transcribe'">{{progressText}}</p>
      <p class="error" v-if="currentJob.error">{{currentJob.error}}</p>
      <button v-if="generating" @click="jobAction(currentJob,'cancel')" :disabled="!!w.busy||currentJob.cancel_requested">
        {{currentJob.cancel_requested?'正在取消…':'取消识别'}}
      </button>
    </div>
    <fieldset :disabled="locked">
      <label class="field source-language">视频语言
        <select v-model="prefs.source"><option value="">自动检测</option><option v-for="(name,code) in languages" :value="code">{{name}}</option></select>
        <p v-if="!prefs.source || prefs.source==='zh'">中文识别结果自动转为简体</p>
      </label>
      <div class="field">
        <div class="between">
          <label for="model">识别模型</label>
          <button class="link" @click="showModal('settings')">管理模型</button>
        </div>
        <div class="row" v-if="custom"><button @click="chooseAux(customKind)">{{custom.name}}</button><button @click="w[customKind]=null" aria-label="移除本地模型"><X/></button></div>
        <template v-else>
          <select id="model" v-model="w.model" :disabled="!readyModels.length">
            <option v-if="!readyModels.length" :value="w.model">{{model?'暂无可用模型':'正在检查本地模型…'}}</option>
            <option v-for="id in readyModels" :value="id">{{models[id]}} · {{sourceNames[catalog[id].source]}}</option>
          </select>
          <p v-if="download.id&&download.engine===w.engine">正在下载 {{models[download.id]}}</p>
          <p v-else-if="model?.ready&&!missingCli&&!needsEngine" class="model-ready"><CircleCheck/><span>可离线识别</span>
            <span class="hint" v-if="w.engine==='whisper.cpp'">whisper.cpp · GGML</span>
            <span class="hint" v-else-if="w.model==='tiny'&&(!prefs.source||prefs.source==='zh')">中文错字多可试 Small</span>
          </p>
          <p v-else-if="model?.source==='incomplete'" class="warn">模型文件不完整，请在「管理模型」检查文件。</p>
          <p v-else-if="missingModel">可下载 {{models[w.model]}}，或在「高级设置」选择本地模型。</p>
        </template>
        <p v-if="missingCli" class="warn">缺少 whisper-cli，请在「管理模型」查看安装说明。</p>
        <button v-if="needsEngine" type="button" class="link" @click="showRuntime('asr')">缺少 faster-whisper 引擎 · 查看运行环境</button>
      </div>
      <div class="split">
        <label class="toggle-row">
          <SpellCheck/>
          <span><b>文本优化</b><small>{{prefs.autoOptimize?'识别后自动优化，可在历史中恢复':'保留识别原文'}}</small></span>
          <input type="checkbox" role="switch" aria-label="文本优化" v-model="prefs.autoOptimize">
        </label>
        <button class="link" @click="showModal('settings','optimization')">
          {{prefs.optimization.ai?'AI 校正':'本地整理'}} · 主题与术语
        </button>
        <p v-if="prefs.autoOptimize&&prefs.optimization.ai">AI 校正会单独发送字幕、上下文、主题和术语到自定义大模型，可能产生费用。</p>
      </div>
      <div class="split">
        <label class="toggle-row">
          <Languages/>
          <span><b>翻译字幕</b><small class="translation-note">{{w.translate?'自动翻译并保留原文':'仅生成原文字幕'}}</small></span>
          <input type="checkbox" role="switch" aria-label="翻译字幕" v-model="w.translate" @change="w.track='source'">
        </label>
        <template v-if="w.translate">
          <div class="translation-fields">
            <label class="field">目标语言<TargetLanguage v-model="prefs.target" v-model:automatic="prefs.autoOnlineTarget"
              :provider="translator" :source="sourceLanguage" @change="w.track='source'"/></label>
            <label class="field">翻译方式<select v-model="translator">
              <option v-for="(label,id) in translationModes" :value="id" :key="id">{{label}}</option>
            </select></label>
          </div>
          <p>{{translationHint}}</p>
          <button class="link" @click="showModal('settings','translation')"><Settings/>{{translator==='offline'?'管理翻译包':'翻译设置'}}</button>
          <button class="outline wide" v-if="w.state" @click="run(()=>language('translate'))">翻译现有字幕</button>
        </template>
      </div>
      <div class="split">
        <button class="disclosure" :aria-expanded="expanded" @click="expanded=!expanded"><SlidersHorizontal/>高级设置<ChevronDown :class="{up:expanded}"/></button>
        <template v-if="expanded">
          <label class="field">识别引擎<select v-model="w.engine"><option>faster-whisper</option><option>whisper.cpp</option></select></label>
          <p>当前仅列出 {{w.engine}} 可用的模型，可在「管理模型」下载更多。</p>
          <div class="row">
            <label class="field">运行设备<select v-if="cpuOnly" disabled><option>CPU · 内置</option></select><select v-else v-model="prefs.device"><option value="cpu">CPU</option><option value="cuda">CUDA</option></select></label>
            <label v-if="w.audioTracks>1" class="field">识别音轨<select v-model.number="w.audioTrack">
              <option v-for="n in w.audioTracks" :key="n" :value="n-1">音轨 {{n}}</option>
            </select></label>
          </div>
          <button class="outline wide" v-if="w.engine==='faster-whisper'" @click="chooseAux('modelFolder')">本地模型目录</button>
          <button class="outline wide" v-else @click="chooseAux('modelFile')">选择本地模型文件</button>
          <div class="row"><button class="outline wide" @click="chooseAux('script')">{{w.script?.name||'载入旁白稿（可选）'}}</button><button v-if="w.script" @click="w.script=null" aria-label="移除旁白稿"><X/></button></div>
          <button class="link" @click="showModal('tasks')"><ListChecks/>任务记录与恢复</button>
        </template>
      </div>
    </fieldset>
  </div>
  <footer>
    <button class="link" v-if="w.state" @click="go('style')" :disabled="locked">返回校对与样式</button>
    <template v-if="installing">
      <div class="setup-progress" role="status">
        <span v-if="installing.total&&installing.done===installing.total">正在校验和安装</span>
        <span v-else>{{installing.label}} · {{Math.floor(100*installing.done/(installing.total||1))}}%</span>
        <progress aria-label="识别准备进度" :value="installing.done" :max="installing.total||1"/>
      </div>
      <button class="outline" @click="bridge.cancelDownload().catch(report)">取消下载</button>
    </template>
    <button v-else-if="missingModel&&model.source==='incomplete'&&!generating" class="outline wide" :disabled="locked" @click="showModal('settings')">检查模型文件</button>
    <button v-else-if="setupSize && !missingCli && canTranscribe && (runtimeInfo?.supported||!needsEngine&&runtimeInfo) && !generating" class="primary wide"
      :disabled="locked||!!download.id" @click="run(prepareRecognition,'正在准备识别')">
      {{setupLabel}} · {{modelSize(setupSize)}}
    </button>
    <button v-else class="primary wide" @click="run(()=>generate())" :disabled="locked||!w.media||!canTranscribe||missingCli||needsEngine||(!custom&&!model?.ready)">
      <AudioLines/>{{generating?'正在识别 '+progress+'%':w.busy==='正在翻译字幕'?w.busy:w.state?'重新生成字幕':w.translate?'生成并翻译字幕':'生成字幕'}}
    </button>
  </footer>
</template>
<style scoped>
.setup-progress{flex:1;display:grid;gap:5px;min-width:0}
.setup-progress progress{width:100%}
.model-ready{display:inline-flex;align-items:center;gap:.4em;color:var(--good);width:fit-content;padding:.28em .65em;border:1px solid #7ee0b23d;border-radius:999px;background:#7ee0b20f}
.model-ready .hint{border-left-color:#ffffff1f}
.translation-fields{display:grid;grid-template-columns:minmax(0,1fr) minmax(135px,1.15fr);gap:.7em}
.translation-fields .field{margin:.85em 0 .6em}
.source-language{display:grid;grid-template-columns:5.4em minmax(0,1fr);align-items:center}
.source-language p{grid-column:1/-1}
.hint{color:var(--muted);border-left:1px solid var(--control);padding-left:.6em;margin-left:.2em}
@media(max-height:780px){
  .pane .field{margin:.7em 0;gap:.4em}
  .pane .split{padding:.8em 0}
  .pane .field+.split{margin-top:.8em}
  .pane .link{padding-block:.25em}
}
@media(max-height:690px){
  .pane{padding-block:10px}
  .pane .field{margin:.5em 0}
  .pane .field select{padding-block:.35em}
  .pane .split{padding:.65em 0}
  .pane .toggle-row small{margin-top:0}
  .pane .translation-note{display:inline;margin-left:.65em;font-size:12px}
  .pane .field+.split{margin-top:.5em}
  .pane .split:last-child{padding-bottom:0}
}
</style>
