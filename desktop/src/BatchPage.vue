<script setup lang="ts">
import { computed, ref } from 'vue'
import { Layers, ArrowLeft, Plus, X, LoaderCircle, CheckCircle2, CircleAlert, Check, FolderOpen,
  Settings, SpellCheck, Languages, Square, Play, ListVideo, Clock3, FileText } from 'lucide-vue-next'
import { bridge } from './bridge'
import { batch, batchFormat, batchProblem, batchPlanStages, w, prefs, languages, models, sourceNames, readyModels, catalog, translator,
  translationModes, translationHint, target, sourceLanguage, runtimeInfo, missingCli, needsEngine, locked, chooseBatchFiles, dropBatch,
  removeBatchItem, clearBatch, chooseBatchFolder, startBatch, cancelBatch, openLlmSettings, showModal, report, closeBatch,
  clock, type BatchItem, type BatchPhase, type BatchStatus } from './workbench'
import OptimizationFields from './OptimizationFields.vue'
import TargetLanguage from './TargetLanguage.vue'
import PunctuationToggle from './PunctuationToggle.vue'

const dragging=ref(false)
let dragDepth=0
const model=computed(()=>catalog.value[w.model])
const setupHint=computed(()=>{
  if(missingCli.value) return '缺少 whisper-cli，请在「设置 → 识别模型」查看安装说明'
  if(needsEngine.value) return '缺少 faster-whisper 引擎，请先安装后再批量识别'
  const custom=w.engine==='whisper.cpp'?w.modelFile:w.modelFolder
  if(!custom&&model.value&&!model.value.ready) return '请先下载所选识别模型：'+models[w.model]
  if(runtimeInfo.value?.groups.media.source==='missing') return '请先安装 FFmpeg 与 FFprobe'
  return ''
})
const pendingCount=computed(()=>batch.items.filter(item=>item.status!=='done').length)
const doneCount=computed(()=>batch.items.filter(item=>item.status==='done').length)
const waitingCount=computed(()=>batch.items.filter(item=>item.status==='pending').length)
const failedCount=computed(()=>batch.items.filter(item=>item.status==='failed').length)
const cancelledCount=computed(()=>batch.items.filter(item=>item.status==='cancelled').length)
const untouched=computed(()=>batch.items.length>0&&batch.items.every(item=>item.status==='pending'))
const startLabel=computed(()=>{
  if(untouched.value) return `开始批量处理（${batch.items.length} 个）`
  if(waitingCount.value>0) return `继续处理剩余（${pendingCount.value} 个）`
  if(failedCount.value>0&&!cancelledCount.value) return `重试失败项（${pendingCount.value} 个）`
  return `继续处理（${pendingCount.value} 个）`
})
const activeIndex=computed(()=>batch.items.findIndex(item=>item.status==='active')+1)
const currentItem=computed(()=>batch.items.find(item=>item.status==='active'))
const liveStages=computed(()=>batchPlanStages())
const hasNotices=computed(()=>!!(batch.error||batch.summary||setupHint.value||(batchProblem.value&&batch.items.length)))
const statusLabels:Record<BatchStatus,string>={pending:'等待处理',active:'处理中',done:'已完成',failed:'失败',cancelled:'已取消'}
function statusLabel(status:BatchStatus) { return statusLabels[status] }
function stagesFor(item:BatchItem) { return item.plan.length?item.plan:liveStages.value }
function stageState(item:BatchItem,key:BatchPhase) {
  if(item.done.includes(key)) return 'done'
  if(item.status==='active'&&item.phase===key) return 'active'
  if(item.status==='failed'&&item.phase===key) return 'failed'
  if(item.status==='cancelled'&&item.phase===key) return 'cancelled'
  if(item.status==='done') return 'skipped'
  return 'pending'
}
function itemPercent(item:BatchItem) {
  const stages=stagesFor(item)
  if(!stages.length) return 0
  let complete=stages.filter(stage=>item.done.includes(stage.key)).length
  if(item.status==='active'&&item.phase&&stages.some(stage=>stage.key===item.phase))
    complete+=Math.max(0,Math.min(1,item.progress||0))
  return Math.max(0,Math.min(1,complete/stages.length))
}
const overallPercent=computed(()=>batch.items.length
  ?batch.items.reduce((sum,item)=>sum+itemPercent(item),0)/batch.items.length:0)
function onDragEnter(e:DragEvent) {
  if(batch.running||locked.value) return
  if(!Array.from(e.dataTransfer?.types||[]).includes('Files')) return
  dragDepth++
  dragging.value=true
}
function onDragLeave() {
  dragDepth=Math.max(0,dragDepth-1)
  if(!dragDepth) dragging.value=false
}
function onDrop(e:DragEvent) {
  dragDepth=0
  dragging.value=false
  void dropBatch(e)
}
</script>
<template>
  <div class="batch-page" :class="{dragging}" @dragenter.prevent="onDragEnter" @dragover.prevent @dragleave.prevent="onDragLeave" @drop.prevent="onDrop">
    <header class="batch-head">
      <div class="head-row">
        <div class="head-title">
          <h2><Layers/>批量添加字幕</h2>
          <p>多个视频依次识别、优化并导出到同一文件夹</p>
        </div>
        <div class="head-actions">
          <button type="button" class="outline back" :disabled="batch.running||locked" :title="batch.running?'处理中，请先停止处理':'返回首页'" @click="closeBatch"><ArrowLeft/>返回首页</button>
          <template v-if="batch.running">
            <span class="running-label"><LoaderCircle class="spin"/>正在处理第 {{activeIndex}} / {{batch.items.length}} 个<span v-if="currentItem" class="running-name" :title="currentItem.name">{{currentItem.name}}</span></span>
            <button type="button" class="outline stop" :disabled="batch.stopping" @click="cancelBatch"><Square/>{{batch.stopping?'正在停止…':'停止处理'}}</button>
          </template>
          <button v-else-if="pendingCount>0" type="button" class="primary start" :disabled="!!batchProblem||!!setupHint||locked" @click="startBatch">
            <Play/>{{startLabel}}
          </button>
        </div>
      </div>
      <div v-if="batch.items.length" class="head-overview">
        <div class="counts">
          <span class="count">共 <b>{{batch.items.length}}</b> 个</span>
          <span class="count done"><CheckCircle2/>已完成 <b>{{doneCount}}</b></span>
          <span v-if="failedCount" class="count failed"><CircleAlert/>失败 <b>{{failedCount}}</b></span>
          <span v-if="cancelledCount" class="count cancelled">已取消 <b>{{cancelledCount}}</b></span>
        </div>
        <div class="overall"><progress max="100" :value="Math.round(overallPercent*100)"/><span>{{Math.round(overallPercent*100)}}%</span></div>
      </div>
      <div v-if="hasNotices" class="batch-notices">
        <p v-if="batch.error" class="notice error" role="alert"><CircleAlert/>{{batch.error}}</p>
        <p v-if="setupHint" class="notice warn"><CircleAlert/>{{setupHint}}<button type="button" class="link" @click="showModal('settings','models')">打开设置</button></p>
        <p v-else-if="batchProblem&&batch.items.length" class="notice warn"><CircleAlert/>{{batchProblem}}</p>
        <p v-if="batch.summary" class="notice success" role="status"><CheckCircle2/>{{batch.summary}}</p>
      </div>
    </header>

    <div class="batch-body">
      <section class="batch-main" aria-label="视频队列">
        <div class="queue-head">
          <div class="queue-title"><b>视频队列</b><span v-if="batch.items.length" class="queue-count">{{batch.items.length}} 个</span></div>
          <div class="row">
            <button type="button" class="outline" :disabled="batch.running||locked" @click="chooseBatchFiles"><Plus/>添加视频</button>
            <button v-if="batch.items.length" type="button" class="link" :disabled="batch.running" @click="clearBatch">清空列表</button>
          </div>
        </div>

        <div v-if="!batch.items.length" class="batch-empty" :class="{dragging}">
          <div class="empty-icon"><ListVideo/></div>
          <h3>把多个视频拖到这里</h3>
          <p>或点击下方按钮一次选择多个视频<small>每个视频依次识别字幕、自动优化文本，并按右侧设置输出到同一文件夹</small></p>
          <button type="button" class="primary" :disabled="locked" @click="chooseBatchFiles"><Plus/>选择视频</button>
        </div>

        <ul v-else class="batch-cards">
          <li v-for="(item,index) in batch.items" :key="item.id" class="batch-card" :class="item.status">
            <div class="card-head">
              <span class="card-index">{{String(index+1).padStart(2,'0')}}</span>
              <div class="card-title">
                <b :title="item.name">{{item.name}}</b>
                <div class="card-meta">
                  <span v-if="item.status==='active'" class="stage-text"><LoaderCircle class="spin"/>{{item.stage}}</span>
                  <span v-else-if="item.status==='done'">{{item.message}}</span>
                  <span v-else-if="item.status==='failed'" class="error">{{item.detail||'处理失败'}}</span>
                  <span v-else-if="item.status==='cancelled'">已取消处理，可点击右上角按钮继续</span>
                  <span v-else>等待开始，将按顺序处理</span>
                  <span v-if="item.durationMs" class="duration"><Clock3/>{{clock(item.durationMs)}}</span>
                </div>
              </div>
              <span class="status-badge" :class="item.status">{{statusLabel(item.status)}}</span>
              <button v-if="item.status==='done'&&item.output" type="button" class="link reveal" @click="bridge.reveal(item.output.token).catch(report)"><FolderOpen/>打开位置</button>
              <button type="button" class="icon remove" :disabled="batch.running" :aria-label="'移除 '+item.name" @click="removeBatchItem(item.id)"><X/></button>
            </div>

            <ol class="flow" aria-label="处理流程">
              <li v-for="(stage,si) in stagesFor(item)" :key="stage.key" :class="stageState(item,stage.key)">
                <span class="flow-dot">
                  <Check v-if="stageState(item,stage.key)==='done'"/>
                  <LoaderCircle v-else-if="stageState(item,stage.key)==='active'" class="spin"/>
                  <CircleAlert v-else-if="stageState(item,stage.key)==='failed'"/>
                  <X v-else-if="stageState(item,stage.key)==='cancelled'"/>
                  <span v-else>{{si+1}}</span>
                </span>
                <span class="flow-name">{{stage.label}}</span>
                <i v-if="si<stagesFor(item).length-1" class="flow-line" aria-hidden="true"/>
              </li>
            </ol>

            <div class="card-progress">
              <progress max="100" :value="Math.round(itemPercent(item)*100)"/>
              <span>{{Math.round(itemPercent(item)*100)}}%</span>
            </div>
            <p v-if="item.warning" class="card-warning"><CircleAlert/>{{item.warning}}</p>
          </li>
        </ul>
      </section>

      <aside class="batch-side" aria-label="批量设置">
        <fieldset :disabled="batch.running" class="batch-settings">
          <section class="side-section">
            <h3 class="side-title"><Settings/>识别设置</h3>
            <div class="side-grid">
              <label class="field">视频语言
                <select v-model="prefs.source"><option value="">自动检测</option><option v-for="(name,code) in languages" :key="code" :value="code">{{name}}</option></select>
              </label>
              <label class="field">识别引擎
                <select v-model="w.engine"><option value="faster-whisper">faster-whisper</option><option value="whisper.cpp">whisper.cpp</option></select>
              </label>
            </div>
            <label class="field">识别模型
              <select v-model="w.model" :disabled="!readyModels.length">
                <option v-if="!readyModels.length" :value="w.model">{{model?'暂无可用模型':'正在检查本地模型…'}}</option>
                <option v-for="id in readyModels" :key="id" :value="id">{{models[id]}} · {{sourceNames[catalog[id].source]}}</option>
              </select>
            </label>
          </section>

          <section class="side-section">
            <h3 class="side-title"><SpellCheck/>文本优化</h3>
            <label class="toggle-row">
              <span><b>优化文本并自动覆盖原文</b><small>批量模式下全部优化结果都会写入字幕，包括数字、否定词变化或改动较大的高风险修改</small></span>
              <input type="checkbox" role="switch" aria-label="优化文本并自动覆盖原文" v-model="batch.optimize">
            </label>
            <template v-if="batch.optimize">
              <OptimizationFields :options="batch.optimization" @service="openLlmSettings"/>
              <p class="side-warn"><CircleAlert/>高风险修改不会逐条询问，会直接替换识别文本；可在各工程的「历史」中恢复原文。</p>
            </template>
          </section>

          <section class="side-section">
            <h3 class="side-title"><Languages/>翻译字幕（可选）</h3>
            <label class="toggle-row">
              <span><b>翻译字幕</b><small>{{batch.translate?'翻译后再按导出设置输出译文或双语':'仅输出原文字幕'}}</small></span>
              <input type="checkbox" role="switch" aria-label="翻译字幕" v-model="batch.translate">
            </label>
            <template v-if="batch.translate">
              <div class="side-grid">
                <label class="field">目标语言
                  <TargetLanguage v-model="prefs.target" v-model:automatic="prefs.autoOnlineTarget" :provider="translator" :source="sourceLanguage"/>
                </label>
                <label class="field">翻译方式
                  <select v-model="translator"><option v-for="(label,id) in translationModes" :key="id" :value="id">{{label}}</option></select>
                </label>
              </div>
              <p class="side-hint">{{translationHint}}</p>
              <button type="button" class="link" @click="showModal('settings','translation')"><Settings/>翻译设置</button>
            </template>
          </section>

          <section class="side-section">
            <h3 class="side-title"><FileText/>导出设置</h3>
            <div class="side-grid">
              <label class="field">导出方式
                <select v-model="batch.output">
                  <option value="burn">压制字幕到视频（MP4）</option>
                  <option value="soft">添加可切换字幕轨</option>
                  <option value="file">仅导出字幕文件</option>
                </select>
              </label>
              <label v-if="batch.output==='file'" class="field">字幕格式
                <select v-model="batch.fileFormat">
                  <option value="srt">SRT · 通用字幕</option><option value="vtt">VTT · 网页字幕</option>
                  <option value="ass">ASS · 保留样式</option><option value="json">JSON · 全部轨道</option>
                </select>
              </label>
              <label v-else-if="batch.output==='soft'" class="field">视频格式
                <select v-model="batch.softFormat"><option value="mp4">MP4</option><option value="mkv">MKV</option></select>
              </label>
            </div>
            <label v-if="batchFormat!=='json'" class="field">字幕内容
              <select v-model="batch.track">
                <option value="source">原文</option>
                <option value="target">译文 · {{languages[target]||target}}</option>
                <option value="bilingual">双语 · {{languages[target]||target}} + 原文</option>
              </select>
            </label>
            <PunctuationToggle v-model="batch.stripPunctuation"/>
            <p class="side-hint">压制字幕沿用当前字幕样式；选择译文或双语时会先翻译再导出。</p>
            <div class="field folder-field">
              <div class="between">
                <label>输出文件夹</label>
                <button type="button" class="link" @click="chooseBatchFolder"><FolderOpen/>{{batch.folder?'更换文件夹':'选择文件夹'}}</button>
              </div>
              <div class="folder-box" :class="{missing:!batch.folder}">{{batch.folder?.path||batch.folder?.name||'尚未选择输出文件夹'}}</div>
            </div>
            <label class="row overwrite">
              <input type="checkbox" v-model="batch.overwrite">覆盖输出文件夹中的同名文件
              <small>不勾选时会自动在文件名后加序号，保留已有文件</small>
            </label>
          </section>
        </fieldset>
      </aside>
    </div>
  </div>
</template>
<style scoped>
.batch-page{height:100%;min-height:0;display:flex;flex-direction:column;background:linear-gradient(180deg,#101218 0%,#0c0d11 70%)}
.batch-page.dragging .batch-main{box-shadow:inset 0 0 0 2px #ffc35e66;background:#ffc35e08}
.batch-head{flex:none;display:flex;flex-direction:column;gap:9px;padding:13px var(--pad) 11px;border-bottom:1px solid var(--line-soft);background:linear-gradient(180deg,#ffffff07,transparent)}
.head-row{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
.back{flex:none;padding:.4em .78em;font-size:12.5px;gap:.35em}
.back svg{width:1.05em;height:1.05em}
.head-title{min-width:0}
.head-title h2{display:flex;align-items:center;gap:.5em;font-size:17px;letter-spacing:.03em}
.head-title h2 svg{color:var(--accent)}
.head-title p{margin-top:2px;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.head-actions{display:flex;align-items:center;justify-content:flex-end;gap:10px;flex:0 1 auto;min-width:0;flex-wrap:wrap}
.running-label{display:flex;align-items:center;gap:.45em;font-size:13px;color:var(--text);min-width:0}
.running-label>svg{color:var(--accent)}
.running-name{color:var(--accent-strong);max-width:210px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.stop{border-color:#ff9c9355;color:var(--error)}
.stop:hover:enabled{border-color:#ff9c9399;background:#3a2226;color:#ffd0cb}
.start{min-width:150px}
.head-overview{display:flex;align-items:center;gap:18px;flex-wrap:wrap}
.counts{display:flex;align-items:center;gap:14px;flex-wrap:wrap;font-size:12.5px;color:var(--muted)}
.count{display:inline-flex;align-items:center;gap:.3em}
.count svg{width:1em;height:1em}
.count b{color:var(--text);font-weight:600}
.count.done svg{color:var(--good)}
.count.failed,.count.failed b{color:var(--error)}
.count.cancelled b{color:var(--muted)}
.overall{flex:1;min-width:170px;display:flex;align-items:center;gap:10px}
.overall progress{flex:1;height:6px}
.overall span{font:600 12px var(--mono);color:var(--accent-strong);min-width:3em;text-align:right}
.batch-notices{display:flex;flex-direction:column;gap:5px}
.notice{display:flex;align-items:flex-start;gap:.45em;padding:.42em .68em;border-radius:6px;font-size:12.5px;line-height:1.5}
.notice>svg{width:1em;height:1em;flex:none;margin-top:.22em}
.notice .link{font-size:12.5px;padding:0 .2em;margin-left:.35em}
.notice.warn{color:var(--warn);background:#ffc35e12;border:1px solid #ffc35e2b}
.notice.error{color:var(--error);background:#4f282c80;border:1px solid #91454a80}
.notice.success{color:var(--good);background:#7ee0b212;border:1px solid #7ee0b22e}
.batch-body{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1fr) clamp(345px,29vw,430px)}
.batch-main{min-width:0;min-height:0;overflow-y:auto;padding:15px var(--pad) 26px;display:flex;flex-direction:column;gap:12px;transition:background-color .18s,box-shadow .18s}
.queue-head{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.queue-title{display:flex;align-items:center;gap:.55em}
.queue-title b{font-size:14px;color:var(--ink)}
.queue-count{font:600 11.5px var(--mono);color:var(--accent-strong);padding:.15em .55em;border:1px solid #ffc35e33;border-radius:999px;background:#ffc35e12}
.queue-head .row{gap:.5em}
.batch-empty{margin:22px auto;width:min(100%,580px);display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:9px;padding:44px 30px;border:1px dashed #3b3f48;border-radius:14px;background:#ffffff05;transition:border-color .18s,background .18s}
.batch-empty.dragging,.batch-page.dragging .batch-empty{border-color:var(--accent);background:#ffc35e12}
.empty-icon{width:52px;height:52px;border-radius:14px;display:grid;place-items:center;background:#ffc35e14;border:1px solid #ffc35e2e;color:var(--accent)}
.empty-icon svg{width:26px;height:26px}
.batch-empty h3{font-size:16px;margin:4px 0 0;white-space:normal}
.batch-empty p{margin:0;font-size:13px}
.batch-empty small{font-size:12px}
.batch-empty .primary{margin-top:8px}
.batch-cards{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:10px}
.batch-card{border:1px solid var(--line-soft);border-radius:10px;background:linear-gradient(180deg,#181b21,#14161b);padding:12px 14px 12px;transition:border-color .2s,background .2s}
.batch-card:hover{border-color:#ffffff1a}
.batch-card.active{border-color:#ffc35e4d;background:linear-gradient(180deg,#1c1d20,#15171c);box-shadow:inset 3px 0 0 var(--accent)}
.batch-card.done{border-color:#7ee0b22e}
.batch-card.failed{border-color:#ff9c9340;box-shadow:inset 3px 0 0 var(--error)}
.batch-card.cancelled{opacity:.84}
.card-head{display:flex;align-items:flex-start;gap:10px}
.card-index{font:600 11px var(--mono);color:var(--muted);padding:.22em .45em;border:1px solid var(--line-soft);border-radius:5px;background:#ffffff06;flex:none;margin-top:1px}
.card-title{flex:1;min-width:0}
.card-title>b{display:block;font-weight:500;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.card-meta{display:flex;align-items:center;gap:.5em;flex-wrap:wrap;margin-top:3px;font-size:12.5px;color:var(--muted)}
.card-meta .stage-text{display:inline-flex;align-items:center;gap:.35em;color:var(--accent-strong)}
.card-meta .stage-text svg{width:1em;height:1em}
.card-meta .error{color:var(--error)}
.duration{display:inline-flex;align-items:center;gap:.25em;font:11.5px var(--mono);color:var(--muted)}
.duration svg{width:1em;height:1em}
.status-badge{flex:none;font-size:11.5px;padding:.2em .6em;border-radius:999px;border:1px solid var(--line);background:#ffffff08;color:var(--muted);white-space:nowrap;margin-top:1px}
.status-badge.active{color:var(--on-accent);background:var(--gold);border-color:transparent;font-weight:600}
.status-badge.done{color:var(--good);border-color:#7ee0b240;background:#7ee0b214}
.status-badge.failed{color:var(--error);border-color:#ff9c9340;background:#ff9c9314}
.status-badge.cancelled{color:#b0aaa0;border-color:var(--line);background:#ffffff08}
.reveal{font-size:12px;flex:none;display:inline-flex;align-items:center;gap:.3em;padding:.2em .3em}
.reveal svg{width:1em;height:1em}
.icon{flex:none;padding:4px;border-radius:6px;color:var(--muted)}
.icon:hover:enabled{color:var(--error);background:#ff9c9314}
.flow{list-style:none;display:flex;align-items:center;margin:11px 0 7px;padding:0}
.flow li{flex:1;display:flex;align-items:center;gap:.42em;min-width:0;font-size:12px;color:var(--muted);white-space:nowrap}
.flow li:last-child{flex:none}
.flow-dot{width:20px;height:20px;border-radius:50%;display:grid;place-items:center;flex:none;border:1px solid #3a3e48;background:#0f1115;color:#8b8f98;font:600 10px var(--mono)}
.flow-dot svg{width:12px;height:12px;stroke-width:2.4}
.flow-name{overflow:hidden;text-overflow:ellipsis}
.flow-line{flex:1;height:1px;min-width:14px;margin:0 8px;background:#2c3038;border-radius:1px}
.flow li.done{color:var(--text)}
.flow li.done .flow-dot{border-color:#7ee0b259;background:#7ee0b21c;color:var(--good)}
.flow li.done .flow-line{background:linear-gradient(90deg,#7ee0b280,#7ee0b230)}
.flow li.active{color:var(--accent-strong);font-weight:600}
.flow li.active .flow-dot{border-color:#ffc35e;background:#ffc35e1f;color:var(--accent);box-shadow:0 0 0 3px #ffc35e18}
.flow li.failed{color:var(--error)}
.flow li.failed .flow-dot{border-color:#ff9c9380;background:#ff9c931f;color:var(--error)}
.flow li.cancelled{color:#b0aaa0}
.flow li.cancelled .flow-dot{border-color:#5b5f68;background:#ffffff0a;color:var(--muted)}
.flow li.skipped .flow-dot{border-style:dashed;color:#6f737c}
.card-progress{display:flex;align-items:center;gap:10px}
.card-progress progress{flex:1;height:5px}
.card-progress span{font:600 11.5px var(--mono);color:var(--muted);min-width:2.8em;text-align:right}
.batch-card.active .card-progress span{color:var(--accent-strong)}
.batch-card.done .card-progress span{color:var(--good)}
.card-warning{display:flex;align-items:flex-start;gap:.4em;margin-top:7px;font-size:12px;color:var(--warn)}
.card-warning svg{width:1em;height:1em;flex:none;margin-top:.2em}
.batch-side{min-width:0;min-height:0;overflow-y:auto;border-left:1px solid #ffffff0a;box-shadow:-18px 0 44px #00000038;background:linear-gradient(180deg,#181a21 0,#14161c 170px,#111318 100%);padding:13px var(--pad) 24px}
.batch-settings{display:flex;flex-direction:column}
.side-section{padding:3px 0 13px;border-bottom:1px solid var(--line-soft)}
.side-section:last-child{border-bottom:0;padding-bottom:0}
.side-title{display:flex;align-items:center;gap:.5em;font-size:13.5px;letter-spacing:.03em;margin:0 0 .5em;color:var(--ink)}
.side-title svg{width:1.05em;height:1.05em;color:var(--accent)}
.side-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 .7em}
.batch-side .field{margin:.35em 0;font-size:12.5px;gap:.35em}
.batch-side .field :is(select,input){font-size:13px}
.batch-side :deep(.optimization-fields .tabs){margin:.55em 0}
.batch-side :deep(.optimization-fields p){font-size:12px;line-height:1.5}
.batch-side :deep(.optimization-fields .row){margin:.55em 0;font-size:13px}
.batch-side :deep(.optimization-fields .speed){margin-top:.5em}
.toggle-row{display:flex;align-items:flex-start;gap:.65em;margin:.35em 0;padding:8px 10px;border:1px solid var(--line-soft);border-radius:8px;background:#ffffff04}
.toggle-row>span{flex:1;min-width:0}
.toggle-row b{display:block;font-size:13px;font-weight:500;color:var(--text)}
.toggle-row small{margin-top:1px;font-size:11.5px;line-height:1.45}
.toggle-row input{flex:none;margin-top:2px}
.side-warn{display:flex;align-items:flex-start;gap:.4em;font-size:12px;color:var(--warn);margin:.45em 0 0;line-height:1.5}
.side-warn svg{width:1em;height:1em;flex:none;margin-top:.2em}
.side-hint{font-size:12px;line-height:1.5;color:var(--muted);margin:.5em 0}
.folder-field{margin:.55em 0 .4em}
.folder-field label{font-size:12.5px;font-weight:500}
.folder-box{padding:.45em .65em;border:1px solid var(--line);border-radius:6px;background:var(--well);color:var(--text);font-size:12.5px;overflow-wrap:anywhere}
.folder-box.missing{color:var(--muted)}
.overwrite{align-items:flex-start;flex-wrap:wrap;gap:.25em .5em;font-size:13px}
.overwrite small{flex-basis:100%;margin:0;padding-left:1.65em;font-size:11.5px}
@media(max-width:1000px){
  .batch-body{grid-template-columns:minmax(0,1fr) 330px}
}
@media(max-width:800px){
  .batch-page{height:auto;min-height:calc(100dvh - 100px)}
  .batch-head{padding:11px 12px 10px}
  .batch-main{padding:12px;overflow:visible}
  .batch-side{border-left:0;border-top:1px solid var(--line-soft);overflow:visible;padding:13px 12px 24px;box-shadow:none}
  .batch-body{display:flex;flex-direction:column}
  .head-title p{white-space:normal}
  .head-actions{width:100%;justify-content:flex-end}
  .flow{overflow-x:auto;padding-bottom:3px}
  .flow li{flex:none;gap:.32em;font-size:11px}
  .flow-line{min-width:8px;margin:0 5px}
}
</style>
